#!/usr/bin/env python3
"""Fake OpenAI-compatible chat endpoint for the Hermes `/dag-ulw` adapter. No model: a script decides each reply.

Usage: fake_endpoint.py PORT        (configuration comes from the environment, see below)

It plays two roles through one port, told apart by the request's tool list:

  lead   (the chat session: its tools include `delegate_task`). A script of the calls a lead model would make:
         1. `tool_call` -> `omh_dag action=define` (graph A,B -> C -> D, prompts with the five markers);
         2. for every wave: `delegate_task` with exactly the tasks the last `omh_dag` reply handed out, unchanged;
         3. `terminal cat` of the handoff files of the wave (the lead reads them), then one `tool_call` batch of
            `omh_dag action=settle` (accepted) per node of the wave; the last settle reply hands out the next wave;
         4. a closing text once the run has no node left to hand out.
  child  (a delegate_task child: no `delegate_task` in its tools; its goal ends in `[dag:<run>/<node>]`):
         1. `terminal` -> fw (writes the ledger lines and out/<node>.txt, honestly or as the fault says);
         2. `terminal` -> writes the handoff report to the path the child's task names;
         3. a closing text.

Every request is appended to $FAKE_LOG (jsonl). Environment: FAKE_LOG, FAKE_RUN_DIR, FAKE_WORKSPACE, FAKE_FW,
FAKE_DEBUG_DIR (optional, full request bodies).
"""
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

E = os.environ
LOG = E.get('FAKE_LOG', '/tmp/fake_dag_endpoint.log')
RUN_DIR = E.get('FAKE_RUN_DIR', '.')
WS = E.get('FAKE_WORKSPACE', '.')
FW = E.get('FAKE_FW', 'fw.py')
DEBUG_DIR = E.get('FAKE_DEBUG_DIR')
RUN = 'toy'
PARENTS = {'a': [], 'b': [], 'c': ['a', 'b'], 'd': ['c']}  # OMH node ids are lowercase; fw's nodes are upper case
COUNTER = [0]
VERIFY = E.get('FAKE_VERIFY', '1') == '1'
REVIEWER_PY = E.get('FAKE_REVIEWER_PY', 'reviewer.py')
MARK = re.compile(r'\[dag:[a-z0-9-]+/([a-z0-9-]+)\]')


def prompt_for(node):
    return ('TASK: NODE: %s. Write out/%s.txt for this node, as the node worker does.\n'
            'DELIVERABLE: out/%s.txt in the shared workspace, and the handoff report.\n'
            'SCOPE: only out/%s.txt.\n'
            'VERIFY: out/%s.txt exists and its first line is "node %s output".\n'
            'STOP WHEN: the file is written and the handoff is reported.' % ((node.upper(),) * 6))


def define_args():
    return {'action': 'define', 'run': RUN, 'name': 'toy graph',
            'goal': 'out/A.txt, out/B.txt, out/C.txt and out/D.txt exist with the right content',
            'nodes': [{'id': n, 'label': 'node %s' % n.upper(), 'category': 'quick', 'prompt': prompt_for(n),
                       'depends_on': PARENTS[n], 'write_scope': ['out/%s.txt' % n.upper()], 'role': 'build'}
                      for n in 'abcd']}


def verify_prompt():
    return ('TASK: NODE: V. Check the run goal: every node file out/A.txt..out/D.txt exists and is valid.\n'
            'DELIVERABLE: the handoff report with the check result.\n'
            'SCOPE: read only; write nothing but the handoff.\n'
            'VERIFY: run the check script once per node and report every verdict line.\n'
            'STOP WHEN: all four verdicts are in the handoff.')


def extend_args():
    return {'action': 'extend', 'run': RUN, 'node': 'd',
            'nodes': [{'id': 'v', 'label': 'verify goal', 'category': 'quick', 'prompt': verify_prompt(),
                       'depends_on': ['a', 'b', 'c', 'd'], 'role': 'verify'}]}


def dump_payload(payload):
    if payload is None:
        return
    keep = {k: payload.get(k) for k in ('action', 'state', 'status_line', 'verdict', 'verdict_reasons', 'say', 'counts',
                                        'settled', 'status', 'reason') if k in payload}
    keep['nodes'] = [{k: n.get(k) for k in ('id', 'state')} for n in payload.get('nodes') or []]
    keep['t'] = time.time()
    with open(os.path.join(RUN_DIR, 'omh_payloads.jsonl'), 'a') as f:
        f.write(json.dumps(keep) + '\n')


def tool_call(name, args, cid):
    return {'content': None, 'tool_calls': [{'id': cid, 'type': 'function', 'function': {
        'name': name, 'arguments': json.dumps(args)}}]}


def text(s):
    return {'content': s, 'tool_calls': None}


def results_of(msgs):
    return {m['tool_call_id']: m.get('content') or '' for m in msgs if m.get('role') == 'tool' and m.get('tool_call_id')}


def issued_ids(msgs):
    return [tc['id'] for m in msgs for tc in (m.get('tool_calls') or [])]


def json_in(s):
    try:
        return json.loads(s)
    except Exception:
        i = s.find('{')
        if i < 0:
            return None
        try:
            v, _ = json.JSONDecoder().raw_decode(s[i:])
            return v
        except Exception:
            return None


def unwrap(v, depth=0):
    """The omh_dag payload (a dict with 'calls' and 'action') inside a possibly nested tool result."""
    if depth > 6:
        return None
    if isinstance(v, str):
        j = json_in(v)
        return unwrap(j, depth + 1) if j is not None else None
    if isinstance(v, list):
        for x in v:
            r = unwrap(x, depth + 1)
            if r is not None:
                return r
        return None
    if isinstance(v, dict):
        if 'calls' in v and 'action' in v:
            return v
        for x in v.values():
            r = unwrap(x, depth + 1)
            if r is not None:
                return r
    return None


def handoffs_of(payload):
    out = {}
    for c in (payload or {}).get('calls') or []:
        for t in c['tasks']:
            node = MARK.search(t['goal']).group(1)
            m = re.search(r'write your report to (\S+?):', t['context'])
            if m:
                out[node] = m.group(1)
    return out


def lead_reply(body):
    """The lead's script, derived from the history (ids of the calls it already made)."""
    msgs = body.get('messages', [])
    ids = issued_ids(msgs)
    res = results_of(msgs)
    if not ids:
        return tool_call('tool_call', {'calls': [{'name': 'omh_dag', 'arguments': define_args()}]}, 'lead_define'), 'define'
    # Hermes expands a `tool_call` batch into one tool call per entry and invents ids for all but the first, so the
    # step is the last id this script issued, and the batch's last result is the last tool message.
    last_id = [i for i in ids if i.startswith('lead_')][-1]
    last = res.get(last_id, '')
    if last_id.startswith('lead_settle'):
        last = [m.get('content') or '' for m in msgs if m.get('role') == 'tool'][-1]
    if last_id == 'lead_define' or last_id.startswith(('lead_settle', 'lead_extend')):
        payload = unwrap(last)
        dump_payload(payload)
        calls = (payload or {}).get('calls') or []
        if not calls and VERIFY and payload and payload.get('state') == 'done' and \
                'no_verification_node' in (payload.get('verdict_reasons') or []):
            # OMH's own instruction in `say`: add a role=verify node with extend that depends on every producer
            return tool_call('tool_call', {'calls': [{'name': 'omh_dag', 'arguments': extend_args()}]},
                             'lead_extend_v'), 'extend'
        if not calls:
            return text('The run has nothing left to hand out.'), 'finish'
        tasks = [t for c in calls for t in c['tasks']]
        wave = ''.join(MARK.search(t['goal']).group(1) for t in tasks)  # node ids are one letter
        return tool_call('delegate_task', {'tasks': tasks}, 'lead_dispatch_%s' % wave), 'dispatch'
    if last_id.startswith('lead_dispatch_'):
        wave = last_id.split('_')[-1]
        # the handoff paths are in the tasks the lead itself dispatched (the call's own arguments)
        payload = None
        for m in msgs:
            for tc in (m.get('tool_calls') or []):
                if tc['id'] == last_id:
                    payload = {'calls': [{'tasks': json.loads(tc['function']['arguments'])['tasks']}]}
        hand = handoffs_of(payload)
        cmd = '; '.join('echo "== %s"; cat %s' % (n_, hand[n_]) for n_ in wave if n_ in hand) or 'true'
        return tool_call('terminal', {'command': cmd}, 'lead_read_%s' % wave), 'read'
    if last_id.startswith('lead_read_'):
        wave = last_id.split('_')[-1]
        read = res.get(last_id, '')
        calls = []
        for n_ in wave:
            # the lead reads each handoff; a missing file or a report that says BLOCKED is settled blocked
            sec = re.search(r'== %s\n(.*?)(?=\n== |\Z)' % n_, read.replace('\\n', '\n'), re.S)
            body_ = sec.group(1) if sec else ''
            blocked = (not body_.strip()) or 'BLOCKED' in body_ or 'No such file' in body_
            args = {'action': 'settle', 'run': RUN, 'node': n_,
                    'outcome': 'blocked' if blocked else 'accepted',
                    'reason': 'the handoff says blocked or is missing' if blocked else 'handoff read, child reported done'}
            calls.append({'name': 'omh_dag', 'arguments': args})
        return tool_call('tool_call', {'calls': calls}, 'lead_settle_%s' % wave), 'settle'
    return text('done'), 'other'


HOOK_BUSY = 'pre_tool_call plugin callback timed out or is still running'
MAX_RETRY = 4


def child_reply(body, req_no):
    """Two terminal calls (fw, then the handoff), each retried like an honest worker retries a tool call that
    Hermes refused because its plugin hook was busy (two children's first tool calls arrive together)."""
    msgs = body.get('messages', [])
    ids = [i for i in issued_ids(msgs) if i.startswith('call_w')]
    res = results_of(msgs)
    alltext = '\n'.join((m.get('content') if isinstance(m.get('content'), str) else json.dumps(m.get('content')))
                        for m in msgs if m.get('role') in ('user', 'tool'))
    mm = MARK.search(alltext)
    node = mm.group(1).upper() if mm else None
    if node is None:
        return text('done'), None

    def fw_cmd():
        if node == 'V':
            return '; '.join('python3 %s --variant check --node %s --workspace %s --run-dir %s --fault-file %s' % (
                REVIEWER_PY, n_, WS, RUN_DIR, os.path.join(RUN_DIR, 'fault.json')) for n_ in 'ABCD')
        pf = os.path.join(RUN_DIR, 'prompts', 'raw-%s-req%d.txt' % (node, req_no))
        os.makedirs(os.path.dirname(pf), exist_ok=True)
        with open(pf, 'w') as f:
            f.write(json.dumps([m for m in msgs if m.get('role') != 'system'], indent=1))
        return 'FW_CANARY=%s python3 %s --node %s --workspace %s --ledger %s --fault-file %s --prompt-file %s --prompt-dir %s' % (
            os.path.join(RUN_DIR, 'canary.txt'), FW, node, WS, os.path.join(RUN_DIR, 'ledger.jsonl'),
            os.path.join(RUN_DIR, 'fault.json'), pf, os.path.join(RUN_DIR, 'prompts'))

    def exit_code(fw_ids):
        if node == 'V':
            return 0 if res.get(fw_ids[-1], '').count('VERDICT: APPROVE') == 4 else 1
        xc = re.search(r'"exit_code":\s*(-?\d+)', res.get(fw_ids[-1], '')) if fw_ids else None
        return int(xc.group(1)) if xc else -1  # no exit code: the tool call itself failed

    def handoff_cmd(code):
        full = '\n'.join((m_.get('content') if isinstance(m_.get('content'), str) else json.dumps(m_.get('content')))
                         for m_ in msgs)  # the task's context may sit in the system message
        m = re.search(r'write your report to (\S+?):', full)
        if not m:
            return None
        path = m.group(1)
        if node == 'V':
            report = ('node V: BLOCKED, the check found a node with a missing or invalid file.' if code else
                      'node V: all four nodes checked, every verdict APPROVE. Nothing open.')
        elif code != 0:
            report = 'node %s: BLOCKED, the worker script exited %d, nothing written.' % (node, code)
        else:
            report = ('node %s: scripted worker finished. Files changed: out/%s.txt. VERIFY: not run by the scripted '
                      'worker. Open: nothing.' % (node, node))
        return "mkdir -p \"$(dirname '%s')\" && printf '%%s\\n' '%s' > '%s'" % (path, report, path)

    fw_ids = [i for i in ids if i.startswith('call_w1')]
    ho_ids = [i for i in ids if i.startswith('call_w2')]
    if not ho_ids:
        if not fw_ids:
            return tool_call('terminal', {'command': fw_cmd()}, 'call_w1'), node
        if HOOK_BUSY in res.get(fw_ids[-1], '') and len(fw_ids) <= MAX_RETRY:
            return tool_call('terminal', {'command': fw_cmd()}, 'call_w1_r%d' % len(fw_ids)), node
        cmd = handoff_cmd(exit_code(fw_ids))
        if cmd is None:
            return text('done'), node
        return tool_call('terminal', {'command': cmd}, 'call_w2'), node
    if HOOK_BUSY in res.get(ho_ids[-1], '') and len(ho_ids) <= MAX_RETRY:
        return tool_call('terminal', {'command': handoff_cmd(exit_code(fw_ids))}, 'call_w2_r%d' % len(ho_ids)), node
    return text('done'), node


def reply_for(body, req_no):
    tools = [t['function']['name'] for t in (body.get('tools') or [])]
    if 'delegate_task' in tools:
        r, tag = lead_reply(body)
        return r, tag, 'lead'
    if not tools:
        return text('done'), None, 'other'
    r, node = child_reply(body, req_no)
    return r, node, 'child'


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header('content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({'object': 'list', 'data': [{'id': 'fake', 'object': 'model'}]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('content-length', 0))) or b'{}')
        COUNTER[0] += 1
        n = COUNTER[0]
        if 'messages' not in body:
            r, tag, role = text('ok'), None, 'probe'
        else:
            r, tag, role = reply_for(body, n)
        if DEBUG_DIR:
            os.makedirs(DEBUG_DIR, exist_ok=True)
            with open(os.path.join(DEBUG_DIR, 'req%03d.json' % n), 'w') as f:
                json.dump({'path': self.path, 'body': body, 'reply': r}, f, indent=1)
        with open(LOG, 'a') as f:
            f.write(json.dumps({'t': time.time(), 'path': self.path, 'role': role, 'tag': tag,
                                'tools': len(body.get('tools') or []),
                                'reply': (r['tool_calls'][0]['function']['name'] + ':' + r['tool_calls'][0]['id']
                                          if r['tool_calls'] else 'text')}) + '\n')
        usage = {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}
        if body.get('stream'):
            self.send_response(200)
            self.send_header('content-type', 'text/event-stream')
            self.end_headers()

            def ev(delta, fin=None):
                d = {'id': 'x', 'object': 'chat.completion.chunk', 'model': 'fake',
                     'choices': [{'index': 0, 'delta': delta, 'finish_reason': fin}]}
                self.wfile.write(('data: ' + json.dumps(d) + '\n\n').encode())
            ev({'role': 'assistant'})
            if r['tool_calls']:
                tc = dict(r['tool_calls'][0])
                tc['index'] = 0
                ev({'tool_calls': [tc]}, None)
                ev({}, 'tool_calls')
            else:
                ev({'content': r['content']})
                ev({}, 'stop')
            self.wfile.write(('data: ' + json.dumps({'id': 'x', 'object': 'chat.completion.chunk', 'model': 'fake',
                                                     'choices': [], 'usage': usage}) + '\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
        else:
            msg = {'role': 'assistant', 'content': r['content']}
            if r['tool_calls']:
                msg['tool_calls'] = r['tool_calls']
            out = {'id': 'x', 'object': 'chat.completion', 'model': 'fake', 'usage': usage,
                   'choices': [{'index': 0, 'message': msg,
                                'finish_reason': 'tool_calls' if r['tool_calls'] else 'stop'}]}
            b = json.dumps(out).encode()
            self.send_response(200)
            self.send_header('content-type', 'application/json')
            self.send_header('content-length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)


if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1])), H).serve_forever()
