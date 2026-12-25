#!/usr/bin/env python3
"""Scripted stand-in for the model (OpenAI Responses API, SSE) on 127.0.0.1. No real model, no network.
usage: fake.py PORT LOG running|finished
First request: one `exec` script with two commands. After the kill and `resume`: logs the script output it was sent."""
import json, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT, LOG, MODE = int(sys.argv[1]), sys.argv[2], sys.argv[3]
SECOND = 25 if MODE == 'running' else 1
SCRIPT = '''const results = await Promise.all([
  tools.exec_command({"cmd": "echo ran >> a.log; echo DONE-A", "yield_time_ms": 30000}),
  tools.exec_command({"cmd": "echo $$ > b.pid; exec sleep %d", "yield_time_ms": 30000})
]);
for (const r of results) text(r);
''' % SECOND


def note(**kw):
    with open(LOG, 'a') as f:
        f.write(json.dumps(kw) + '\n')


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        items = json.loads(self.rfile.read(int(self.headers['Content-Length'])))['input']
        outputs = [i['output'] for i in items if i.get('type') == 'custom_tool_call_output']
        resumed = 'Continue.' in json.dumps([i for i in items if i.get('role') == 'user'])
        auth = self.headers.get('Authorization')
        note(resumed=resumed, outputs=outputs, auth={None: 'none', 'Bearer dummy-not-a-key': 'dummy'}.get(auth, 'other'))
        if not any(i.get('type') == 'custom_tool_call' for i in items):
            item = {'type': 'custom_tool_call', 'call_id': 'call_1', 'name': 'exec', 'input': SCRIPT}
        elif not resumed:
            time.sleep(3600)  # the script ended and its output arrived: stay silent until Codex is killed
            return
        else:
            item = {'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': 'noted'}]}
        events = [{'type': 'response.created', 'response': {'id': 'r1'}},
                  {'type': 'response.output_item.done', 'item': item},
                  {'type': 'response.completed', 'response': {
                      'id': 'r1', 'usage': {'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 2}}}]
        data = ''.join('event: %s\ndata: %s\n\n' % (e['type'], json.dumps(e)) for e in events).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


ThreadingHTTPServer(('127.0.0.1', PORT), H).serve_forever()
