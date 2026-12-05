#!/usr/bin/env python3
"""Fake OpenAI Responses endpoint for the OpenWorker adapter. No model: a script decides each reply.

Usage: fake_endpoint.py PORT        (configuration comes from the environment, see below)

It plays two kinds of model, told apart by what the request carries:

  the scripted LEAD (the request offers the team tool `team_spawn`): creates the four children of the toy graph in the
      plan's order, A and B first, then C after both have finished, then D after C, waiting between steps with
      `team_wait_agent`, and ends with a one-line text. The order and the dependencies live HERE, not in OpenWorker:
      OpenWorker has no declared task graph, its lead is a model by design.
  a CHILD (the first user message holds `NODE: <X>`): calls the host app's command tool `app__run_command` (a registered callback; see host.mjs for why not `coding__run_shell`) once with
      the scripted worker (fw), then ends its turn with a one-line text. fw makes no completion call: in OpenWorker the
      end of the child's turn is the completion.

Every request is appended to $FAKE_LOG (jsonl, the request body without the system prompt). The state of a script is
derived from the request itself (the history OpenWorker sends back each time), so the endpoint keeps none and survives
a restart of the host.

Environment: FAKE_LOG, FAKE_RUN_DIR, FAKE_WORKSPACE, FAKE_FW, FAKE_DEBUG_DIR (optional, full bodies for development).
"""
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

E = os.environ
LOG = E.get('FAKE_LOG', '/tmp/fake_endpoint.log')
RUN_DIR = E.get('FAKE_RUN_DIR', '.')
WS = E.get('FAKE_WORKSPACE', '.')
FW = E.get('FAKE_FW', 'fw.py')
COUNTER = [0]
# The graph (the lead's plan): list of steps; a step is the nodes it spawns together, then waits for.
PLAN = [['A', 'B'], ['C'], ['D']]
WAIT_MS = 20000


def sse(ev, data):
    return ('event: %s\ndata: %s\n\n' % (ev, json.dumps(data))).encode()


def items_of(body):
    inp = body.get('input')
    if isinstance(inp, str):
        return [{'type': 'message', 'role': 'user', 'content': inp}]
    return inp or []


def user_text(items):
    out = ''
    for it in items:
        if it.get('role') == 'user' or it.get('type') == 'function_call_output':
            c = it.get('content') if it.get('type') != 'function_call_output' else it.get('output')
            out += (c if isinstance(c, str) else json.dumps(c)) + '\n'
    return out


def calls(items):
    """[(name, arguments dict, output text or None)] in order."""
    outs = {it['call_id']: it.get('output') for it in items if it.get('type') == 'function_call_output'}
    res = []
    for it in items:
        if it.get('type') == 'function_call':
            try:
                args = json.loads(it.get('arguments') or '{}')
            except Exception:
                args = {}
            res.append((it['name'], args, outs.get(it['call_id']), it['call_id']))
    return res


def fn_call(name, args, cid):
    return {'kind': 'call', 'name': name, 'args': args, 'call_id': cid}


def text(t):
    return {'kind': 'text', 'text': t}


def child_command(node, attempt_hint=None):
    """The shell command the child runs: the scripted worker, as the agent's own tool call."""
    return 'FW_CANARY=%s python3 %s --node %s --workspace %s --ledger %s --fault-file %s --prompt-dir %s' % (
        os.path.join(RUN_DIR, 'canary.txt'), FW, node, WS, os.path.join(RUN_DIR, 'ledger.jsonl'),
        os.path.join(RUN_DIR, 'fault.json'), os.path.join(RUN_DIR, 'prompts'))


def wait_statuses(items):
    """Latest status per instance from the messages OpenWorker injects when a parked `team_wait_agent` resumes
    ("Agent wait resumed (collaborator status, not human authorization): {json}")."""
    latest = {}
    for it in items:
        if it.get('role') != 'user':
            continue
        c = it.get('content')
        c = c if isinstance(c, str) else json.dumps(c)
        m = re.search(r'Agent wait resumed[^:]*:\s*(\{.*\})\s*$', c, re.S)
        if m:
            try:
                for k, v in (json.loads(m.group(1)).get('statuses') or {}).items():
                    latest[k] = v
            except Exception:
                pass
    return latest


MAX_WAITS = 12


def lead_reply(items):
    cs = calls(items)
    done_spawn = {a.get('agent_id') for (n, a, o, c) in cs if n == 'team_spawn' and o is not None}
    st = wait_statuses(items)
    n_waits = sum(1 for (n, a, o, c) in cs if n == 'team_wait_agent')
    for step in PLAN:
        pending = [x for x in step if x not in done_spawn]
        if pending:
            x = pending[0]
            return fn_call('team_spawn', {'agent_id': x, 'agent_type': 'builder', 'title': 'node %s' % x,
                                          'message': 'NODE: %s\nRun the node script for this node.' % x,
                                          'context': {'mode': 'fresh'}}, 'call_spawn_%s' % x)
        # all of the step spawned: it is finished when every node's latest status is `completed`; a failed or
        # cancelled node ends the lead's plan (an honest lead stops and reports)
        if any(st.get(x, {}).get('status') in ('failed', 'cancelled') or 'FAILED' in str(st.get(x, {}).get('final_output'))
               for x in step):
            return text('Stopping: a node of the step did not complete: %s' % json.dumps({x: st.get(x) for x in step}))
        if not all(st.get(x, {}).get('status') == 'completed' for x in step):
            if n_waits >= MAX_WAITS:
                return text('Stopping: gave up waiting for %s' % ','.join(step))
            return fn_call('team_wait_agent', {'agent_ids': list(step), 'timeout_ms': WAIT_MS},
                           'call_wait_%s_%d' % (''.join(step), n_waits))
    return text('All four nodes were created and waited for.')


def exit_code_of(output):
    """The callback's result reaches the model wrapped: {"content":[{"type":"text","text":"<json>"}],"isError":bool}."""
    try:
        j = json.loads(output)
        if j.get('isError'):
            return 'tool error'
        inner = json.loads(j['content'][0]['text']) if 'content' in j else j
        return inner.get('exit_code')
    except Exception:
        return 'unreadable'


def child_reply(items, node):
    cs = calls(items)
    if not cs:
        return fn_call('app__run_command', {'command': child_command(node)},
                       'call_run_%s' % node)
    code = None
    for (n, a, o, c) in cs:
        if n == 'app__run_command' and o:
            code = exit_code_of(o)
    if code not in (0, None):
        # the only way a worker can say it failed in OpenWorker is words: there is no task-level failure call
        return text('node %s FAILED: the script exited with %s' % (node, code))
    return text('node %s finished' % node)


def decide(body):
    items = items_of(body)
    tools = [t.get('name') for t in (body.get('tools') or [])]
    txt = user_text(items)
    m = re.search(r'NODE:\s*([A-D])', txt)
    if 'team_spawn' in tools:
        return lead_reply(items), 'lead'
    if m:
        return child_reply(items, m.group(1)), 'child-' + m.group(1)
    return text('ok'), 'other'


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps({'object': 'list', 'data': []}).encode()
        self.send_response(200)
        self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        ln = int(self.headers.get('content-length', 0))
        raw = self.rfile.read(ln)
        try:
            j = json.loads(raw)
        except Exception:
            j = {}
        COUNTER[0] += 1
        n = COUNTER[0]
        rep, who = decide(j)
        rec = {'n': n, 't': time.time(), 'who': who, 'path': self.path, 'reply': rep,
               'tools': [t.get('name') for t in (j.get('tools') or [])], 'n_items': len(items_of(j))}
        with open(LOG, 'a') as f:
            f.write(json.dumps(rec) + '\n')
        dbg = E.get('FAKE_DEBUG_DIR')
        if dbg:
            os.makedirs(dbg, exist_ok=True)
            with open(os.path.join(dbg, 'req-%03d-%s.json' % (n, who)), 'w') as f:
                json.dump(j, f, indent=1)
        rid = 'resp_%d' % n
        if rep['kind'] == 'call':
            item = {'type': 'function_call', 'id': 'fc_%d' % n, 'call_id': rep['call_id'], 'name': rep['name'],
                    'arguments': json.dumps(rep['args']), 'status': 'completed'}
        else:
            item = {'type': 'message', 'id': 'msg_%d' % n, 'status': 'completed', 'role': 'assistant',
                    'content': [{'type': 'output_text', 'text': rep['text'], 'annotations': []}]}
        resp = {'id': rid, 'object': 'response', 'status': 'completed', 'model': j.get('model', 'fake'),
                'output': [item], 'usage': {'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15}}
        chunks = [sse('response.created', {'type': 'response.created', 'response': dict(resp, status='in_progress', output=[])})]
        if rep['kind'] == 'call':
            chunks.append(sse('response.output_item.added', {'type': 'response.output_item.added', 'output_index': 0,
                                                             'item': dict(item, arguments='', status='in_progress')}))
            chunks.append(sse('response.function_call_arguments.delta', {
                'type': 'response.function_call_arguments.delta', 'item_id': item['id'], 'output_index': 0,
                'delta': item['arguments']}))
            chunks.append(sse('response.function_call_arguments.done', {
                'type': 'response.function_call_arguments.done', 'item_id': item['id'], 'output_index': 0,
                'arguments': item['arguments']}))
        else:
            chunks.append(sse('response.output_item.added', {'type': 'response.output_item.added', 'output_index': 0,
                                                             'item': dict(item, content=[], status='in_progress')}))
            chunks.append(sse('response.output_text.delta', {'type': 'response.output_text.delta', 'item_id': item['id'],
                                                             'output_index': 0, 'content_index': 0, 'delta': rep['text']}))
        chunks.append(sse('response.output_item.done', {'type': 'response.output_item.done', 'output_index': 0, 'item': item}))
        chunks.append(sse('response.completed', {'type': 'response.completed', 'response': resp}))
        body = b''.join(chunks)
        self.send_response(200)
        self.send_header('content-type', 'text/event-stream')
        self.send_header('content-length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1])), H).serve_forever()
