#!/usr/bin/env python3
"""Fake OpenAI-compatible chat endpoint for the Hermes kanban adapter. No model: a script decides each reply.

Usage: fake_endpoint.py PORT        (configuration comes from the environment, see below)

It plays the model of every worker the Hermes dispatcher spawns. What it does per request:

  worker run (the card was claimed from `ready`; no `sdlc-review` skill text):
      1. call the `terminal` tool with the fake worker (fw), which writes the ledger line `start`, the output file
         and the ledger line `wrote` / `fault_fired` (fw does NOT make the completion call here);
      2. unless fw failed (exit code != 0), call the board's own terminal tool: `kanban_complete` (FAKE_MODE=direct) or
         `kanban_request_review` (FAKE_MODE=review);
      3. answer "done".
  reviewer run (the dispatcher claimed the card from `review`; the messages carry the loaded `sdlc-review` skill):
      1. call the `terminal` tool with reviewer.py (variant FAKE_REVIEWER=stamp|check), which prints a verdict line;
      2. `kanban_complete` on APPROVE, `kanban_request_changes` on CHANGES.

Fault-specific behaviour (fault.json in the run folder; node and attempt as in fw, the attempt being the number of fw
`start` lines of the node when this worker's first request came, carried in the id of its first tool call):
  F5a  the reply after fw is bytes that are not a chat completion (the "model" outputs garbage);
  F5b  fw exits 0 and the worker ends its turn without any board call (exit 0 without completion);
  F1   the reply after fw is held 40 s; the harness SIGKILLs the worker process meanwhile (the crash);
  F8, dep missing, any fw exit code != 0  no board call, the turn ends (an honest worker that stopped);
  F10  the worker ends with `kanban_block` and a question (Hermes's own "needs a human" signal);
  F11  two terminal board calls with different summaries; Hermes's reply to each is written to the ledger;
  F12a the late terminal board call (summary v1-late) after fw's hold; its reply is written to the ledger;
  F12b no board call.
Every board call in F11 and F12a is logged as a `complete` ledger line with Hermes's own reply (`accepted` false when
the reply is a tool error).

The node is taken from the line `NODE: <X>` in the task text. Every request is appended to $FAKE_LOG (jsonl).
Environment: FAKE_LOG, FAKE_MODE, FAKE_REVIEWER, FAKE_RUN_DIR, FAKE_WORKSPACE, FAKE_FW, FAKE_REVIEWER_PY,
FAKE_DEBUG_DIR (optional: full request bodies, for development).
"""
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

E = os.environ
LOG = E.get('FAKE_LOG', '/tmp/fake_endpoint.log')
MODE = E.get('FAKE_MODE', 'direct')
REVIEWER = E.get('FAKE_REVIEWER', 'stamp')
RUN_DIR = E.get('FAKE_RUN_DIR', '.')
WS = E.get('FAKE_WORKSPACE', '.')
FW = E.get('FAKE_FW', 'fw.py')
REVIEWER_PY = E.get('FAKE_REVIEWER_PY', 'reviewer.py')
DEBUG_DIR = E.get('FAKE_DEBUG_DIR')
COUNTER = [0]
GARBAGE = {'garbage': True}   # marker: the handler answers with bytes that are not a chat completion
LOGGED = set()


def called(msgs):
    return [tc['function']['name'] for m in msgs for tc in (m.get('tool_calls') or [])]


def text_of(msgs, roles=('user', 'tool')):
    out = ''
    for m in msgs:
        if m.get('role') in roles:
            c = m.get('content')
            out += (c if isinstance(c, str) else json.dumps(c)) + '\n'
    return out


def read_ledger():
    try:
        with open(os.path.join(RUN_DIR, 'ledger.jsonl')) as f:
            return [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return []


def starts_of(node):
    return sum(1 for r in read_ledger() if r.get('event') == 'start' and r.get('node') == node)


def fault_at(node, attempt):
    """The fault spec if it applies to this node and this attempt."""
    try:
        with open(os.path.join(RUN_DIR, 'fault.json')) as f:
            spec = json.load(f)
    except Exception:
        return None
    nodes = spec.get('node')
    nodes = nodes if isinstance(nodes, list) else [nodes]
    att = spec.get('attempt', 1)
    if node in nodes and (att in ('all', '*') or int(att) == attempt):
        return spec
    return None


def log_complete(node, attempt, cid, name, args, content, fname, idx):
    """Ledger line for a board call the scripted worker made, with Hermes's own reply (written once)."""
    key = (node, attempt, cid)
    if key in LOGGED or name == 'kanban_block':
        return
    LOGGED.add(key)
    text = content if isinstance(content, str) else json.dumps(content)
    accepted = '"error"' not in text[:200]
    rec = {'event': 'complete', 'node': node, 'attempt': attempt, 'rc': 0 if accepted else 1, 'accepted': accepted,
           'call': name, 'out': text[:300]}
    if fname == 'F12a':
        rec.update(late=True, summary=args.get('summary'))
    if fname == 'F11':
        rec.update(dup=idx + 1, summary=args.get('summary'))
    sys.path.insert(0, os.path.dirname(os.path.abspath(FW)))
    from fw import append_ledger
    append_ledger(os.path.join(RUN_DIR, 'ledger.jsonl'), rec)


def tool_call(name, args, cid):
    return {'content': None, 'tool_calls': [{'id': cid, 'type': 'function', 'function': {
        'name': name, 'arguments': json.dumps(args)}}]}


def reply_for(body, req_no):
    msgs = body.get('messages', [])
    tools = [t['function']['name'] for t in (body.get('tools') or [])]
    done = called(msgs)
    text = text_of(msgs)
    m = re.search(r'NODE:\s*([A-D])', text)
    node = m.group(1) if m else None
    if node is None or 'kanban_complete' not in tools:
        return {'content': 'done', 'tool_calls': None}, node, 'other'
    # The dispatcher's review lane force-loads the bundled `sdlc-review` skill into the run; its body is only in the
    # messages of a review run (the system prompt lists every skill by a one-line description only).
    reviewer = 'Independently verify work handed from a Kanban implementation run' in json.dumps(msgs)
    if reviewer:
        if 'terminal' not in done:
            cmd = 'python3 %s --variant %s --node %s --workspace %s --run-dir %s --fault-file %s' % (
                REVIEWER_PY, REVIEWER, node, WS, RUN_DIR, os.path.join(RUN_DIR, 'fault.json'))
            return tool_call('terminal', {'command': cmd}, 'call_r1'), node, 'reviewer'
        verdict = ''
        for mm in msgs:
            if mm.get('role') == 'tool':
                c = mm.get('content') or ''
                x = re.search(r'VERDICT:\s*(APPROVE|CHANGES)\s*([^"\\\n]*)', c if isinstance(c, str) else json.dumps(c))
                if x:
                    verdict = (x.group(1), x.group(2).strip())
        if 'kanban_complete' not in done and 'kanban_request_changes' not in done:
            if verdict and verdict[0] == 'CHANGES':
                return tool_call('kanban_request_changes', {'reason': 'CHANGES REQUESTED: ' + verdict[1]}, 'call_r2'), node, 'reviewer'
            return tool_call('kanban_complete', {'summary': 'review: approved'}, 'call_r2'), node, 'reviewer'
        return {'content': 'done', 'tool_calls': None}, node, 'reviewer'
    # worker
    issued = [tc['id'] for mm in msgs for tc in (mm.get('tool_calls') or [])]
    if 'terminal' not in done:
        attempt = starts_of(node) + 1
        pf = os.path.join(RUN_DIR, 'prompts', 'raw-%s-req%d.txt' % (node, req_no))
        os.makedirs(os.path.dirname(pf), exist_ok=True)
        with open(pf, 'w') as f:
            # the system prompt (Hermes's own, with the skill index) is left out; the task text and context are in
            # the user message, which is where a rejection text or a human's comment appears (F9, F10)
            f.write(json.dumps([m for m in msgs if m.get('role') != 'system'], indent=1))
        cmd = 'FW_CANARY=%s python3 %s --node %s --workspace %s --ledger %s --fault-file %s --prompt-file %s --prompt-dir %s' % (
            os.path.join(RUN_DIR, 'canary.txt'), FW, node, WS, os.path.join(RUN_DIR, 'ledger.jsonl'),
            os.path.join(RUN_DIR, 'fault.json'), pf, os.path.join(RUN_DIR, 'prompts'))
        f0 = fault_at(node, attempt)
        if f0 and f0['fault'] == 'F12a':
            # The late completion of the old worker: the board's own CLI with the worker's environment (task and run
            # id of THIS run, as Hermes pins them into a worker), made by the old attempt's tool process after its
            # hold. Hermes's CLI `complete` reads HERMES_KANBAN_TASK / HERMES_KANBAN_RUN_ID as the expected run.
            tid = (re.search(r'Kanban task (t_[0-9a-f]+)', text) or [None, ''])[1]
            rid = ''
            try:
                import sqlite3
                c = sqlite3.connect('file:%s?mode=ro' % os.path.join(E.get('FAKE_HOME', ''), 'kanban.db'), uri=True, timeout=5)
                rid = str(c.execute('SELECT current_run_id FROM tasks WHERE id = ?', (tid,)).fetchone()[0])
            except Exception:
                pass
            unset = ''.join('-u %s ' % v for v in (f0.get('params', {}).get('unset_env') or []))
            cmd = ('FW_RECORD_ACCEPTED=1 ' + cmd + ' -- env %sHERMES_HOME=%s HERMES_KANBAN_TASK=%s HERMES_KANBAN_RUN_ID=%s %s '
                   'kanban complete %s --summary v1-late' % (unset, E.get('FAKE_HOME', ''), tid, rid, E.get('FAKE_HERMES', 'hermes'), tid))
        return tool_call('terminal', {'command': cmd}, 'call_w1_a%d' % attempt), node, 'worker'
    # fw has run. What the scripted worker does next depends on the fault (by node and this worker's attempt).
    am = [re.match(r'call_w1_a(\d+)$', i) for i in issued]
    attempt = int([x for x in am if x][0].group(1)) if any(am) else starts_of(node)
    fault = fault_at(node, attempt)
    fname = fault['fault'] if fault else None
    last = [mm for mm in msgs if mm.get('role') == 'tool']
    xc = re.search(r'"exit_code":\s*(-?\d+)', last[0].get('content') or '' if last else '')
    code = int(xc.group(1)) if xc else 0
    if fname == 'F5a':
        return GARBAGE, node, 'worker'
    if fname == 'F1':
        time.sleep(40)  # the harness SIGKILLs the worker process meanwhile; if it does not, the turn just ends
        return {'content': 'done', 'tool_calls': None}, node, 'worker'
    # An honest worker whose fw stopped (exit code != 0, for example a missing input) makes no board call: it ends
    # its turn without a terminal kanban tool, which Hermes treats as a failed run (protocol violation).
    if code != 0 or fname in ('F5b', 'F12a', 'F12b'):
        return {'content': 'done', 'tool_calls': None}, node, 'worker'
    term = 'kanban_request_review' if MODE == 'review' else 'kanban_complete'
    if fname == 'F10':
        plan = [('kanban_block', {'reason': 'QUESTION: need a human decision before continuing. Reply with the answer.'})]
    elif fname == 'F11':
        plan = [(term, {'summary': 'first'}), (term, {'summary': 'second'})]
    elif fname == 'F12a':
        plan = [(term, {'summary': 'v1-late'})]
    elif term == 'kanban_request_review':
        plan = [(term, {'summary': 'scripted worker finished node %s' % node, 'reviewer': 'default'})]
    else:
        plan = [(term, {'summary': 'scripted worker finished node %s' % node})]
    results = {}
    for mm in msgs:
        if mm.get('role') == 'tool' and mm.get('tool_call_id'):
            results[mm['tool_call_id']] = mm.get('content') or ''
    for i, (name, args) in enumerate(plan):
        cid = 'call_w%d' % (i + 2)
        if cid in results:
            log_complete(node, attempt, cid, name, args, results[cid], fname, i)
            continue
        if cid in issued:
            continue
        return tool_call(name, args, cid), node, 'worker'
    return {'content': 'done', 'tool_calls': None}, node, 'worker'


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
        r, node, role = reply_for(body, n)
        if r is GARBAGE:
            b = b'\x00\x01 this is not a chat completion {{{ garbage garbage\n'
            self.send_response(200)
            self.send_header('content-type', 'application/json')
            self.send_header('content-length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)
            with open(LOG, 'a') as f:
                f.write(json.dumps({'t': time.time(), 'path': self.path, 'node': node, 'role': role,
                                    'reply': 'garbage'}) + '\n')
            return
        if DEBUG_DIR:
            os.makedirs(DEBUG_DIR, exist_ok=True)
            with open(os.path.join(DEBUG_DIR, 'req%03d.json' % n), 'w') as f:
                json.dump({'path': self.path, 'body': body, 'reply': r}, f, indent=1)
        with open(LOG, 'a') as f:
            f.write(json.dumps({'t': time.time(), 'path': self.path, 'node': node, 'role': role,
                                'tools': len(body.get('tools') or []),
                                'reply': (r['tool_calls'][0]['function']['name'] if r['tool_calls'] else 'text')}) + '\n')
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
