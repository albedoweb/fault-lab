#!/usr/bin/env python3
"""Scripted model on 127.0.0.1 (cut down from fault-lab adapters/hermes_kanban/fake_endpoint.py). No model, no key.
Usage: model.py PORTFILE. Environment: RUN_DIR, BG_CMD, FG_CMD."""
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

E = os.environ
RUN_DIR = E['RUN_DIR']
LOG = os.path.join(RUN_DIR, 'model.log')
DEBUG_DIR = None
GARBAGE = object()
COUNTER = [0]


def called(msgs):
    return [tc['function']['name'] for m in msgs for tc in (m.get('tool_calls') or [])]


def tool_call(name, args, cid):
    return {'content': None, 'tool_calls': [{'id': cid, 'type': 'function', 'function': {
        'name': name, 'arguments': json.dumps(args)}}]}


def reply_for(body, req_no):
    """One card. 1: terminal(background=true) starts the server. 2: terminal runs fw (fault F2) in the foreground.
    3: kanban_complete, only reached when the command returns. A second attempt of the card gets no answer."""
    msgs = body.get('messages', [])
    tools = [t['function']['name'] for t in (body.get('tools') or [])]
    if 'kanban_complete' not in tools:
        return {'content': 'done', 'tool_calls': None}, None, 'other'
    done = called(msgs)
    last = [m.get('content') or '' for m in msgs if m.get('role') == 'tool']
    if last:
        with open(os.path.join(RUN_DIR, 'tool_replies.jsonl'), 'a') as f:
            f.write(json.dumps({'t': time.time(), 'reply': str(last[-1])[:600]}) + '\n')
    if not done:
        flag = os.path.join(RUN_DIR, 'first_attempt_started')
        if os.path.exists(flag):
            time.sleep(600)  # the retry after the time limit: hold it, so it starts nothing
        open(flag, 'w').close()
        return tool_call('terminal', {'command': E['BG_CMD'], 'background': True}, 'call_bg'), 'A', 'worker'
    if done == ['terminal']:
        return tool_call('terminal', {'command': E['FG_CMD']}, 'call_fg'), 'A', 'worker'
    if 'kanban_complete' not in done:
        return tool_call('kanban_complete', {'summary': 'done'}, 'call_done'), 'A', 'worker'
    return {'content': 'done', 'tool_calls': None}, 'A', 'worker'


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
    srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
    with open(sys.argv[1], 'w') as f:
        f.write(str(srv.server_address[1]))
    srv.serve_forever()
