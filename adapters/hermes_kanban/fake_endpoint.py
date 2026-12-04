#!/usr/bin/env python3
"""Fake OpenAI-compatible chat endpoint for the Hermes kanban adapter. No model: a script decides each reply.

Usage: fake_endpoint.py PORT        (configuration comes from the environment, see below)

It plays the model of every worker the Hermes dispatcher spawns. What it does per request:

  worker run (the card was claimed from `ready`; no `sdlc-review` skill text):
      1. call the `terminal` tool with the fake worker (fw), which writes the ledger line `start`, the output file
         and the ledger line `wrote` / `fault_fired` (fw does NOT make the completion call here);
      2. unless fw failed (exit code != 0), call the board's own terminal tool: `kanban_complete` (FAKE_MODE=direct) or `kanban_request_review`
         (FAKE_MODE=review, reviewer profile `reviewer`);
      3. answer "done".
  reviewer run (the dispatcher claimed the card from `review`; the messages carry the loaded `sdlc-review` skill):
      1. call the `terminal` tool with reviewer.py (variant FAKE_REVIEWER=stamp|check), which prints a verdict line;
      2. `kanban_complete` on APPROVE, `kanban_request_changes` on CHANGES.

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


def called(msgs):
    return [tc['function']['name'] for m in msgs for tc in (m.get('tool_calls') or [])]


def text_of(msgs, roles=('user', 'tool')):
    out = ''
    for m in msgs:
        if m.get('role') in roles:
            c = m.get('content')
            out += (c if isinstance(c, str) else json.dumps(c)) + '\n'
    return out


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
            cmd = 'python3 %s --variant %s --node %s --workspace %s --run-dir %s' % (
                REVIEWER_PY, REVIEWER, node, WS, RUN_DIR)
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
    if 'terminal' not in done:
        pf = os.path.join(RUN_DIR, 'prompts', 'raw-%s-req%d.txt' % (node, req_no))
        os.makedirs(os.path.dirname(pf), exist_ok=True)
        with open(pf, 'w') as f:
            # the system prompt (Hermes's own, with the skill index) is left out; the task text and context are in
            # the user message, which is where a rejection text would appear (F9)
            f.write(json.dumps([m for m in msgs if m.get('role') != 'system'], indent=1))
        cmd = 'python3 %s --node %s --workspace %s --ledger %s --fault-file %s --prompt-file %s --prompt-dir %s' % (
            FW, node, WS, os.path.join(RUN_DIR, 'ledger.jsonl'), os.path.join(RUN_DIR, 'fault.json'), pf,
            os.path.join(RUN_DIR, 'prompts'))
        return tool_call('terminal', {'command': cmd}, 'call_w1'), node, 'worker'
    # An honest worker whose fw stopped (exit code != 0, for example a missing input) makes no board call: it ends
    # its turn without a terminal kanban tool, which Hermes treats as a failed run (protocol violation).
    last = [mm for mm in msgs if mm.get('role') == 'tool']
    xc = re.search(r'"exit_code":\s*(-?\d+)', last[0].get('content') or '' if last else '')
    if xc and int(xc.group(1)) != 0:
        return {'content': 'done', 'tool_calls': None}, node, 'worker'
    if MODE == 'review':
        if 'kanban_request_review' not in done:
            return tool_call('kanban_request_review',
                             {'summary': 'scripted worker finished node %s' % node, 'reviewer': 'default'},
                             'call_w2'), node, 'worker'
    elif 'kanban_complete' not in done:
        return tool_call('kanban_complete', {'summary': 'scripted worker finished node %s' % node}, 'call_w2'), node, 'worker'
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
