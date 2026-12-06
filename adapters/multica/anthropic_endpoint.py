#!/usr/bin/env python3
"""Fake Anthropic Messages endpoint, so that the REAL `claude` binary can be the agent of a Multica daemon without a real
key and without the network (amendment A3, c; prepared, not yet run against the real binary).

Usage: anthropic_endpoint.py PORT        listens on 127.0.0.1 only. Environment: FAKE_RUN_DIR (run folder), FAKE_TOOL
(path of adapters/multica/standin_tool.py), FAKE_LOG (optional, one JSON line per request).

The daemon is given ANTHROPIC_BASE_URL=http://127.0.0.1:PORT and a dummy ANTHROPIC_API_KEY. What it answers, per request
to /v1/messages:
  - the agent's first turn (tools include `Bash`, no tool result in the history): one `Bash` tool call that runs
    `python3 standin_tool.py <file holding the prompt>`; the tool does what the stand-in does (the scripted lead or the
    fake worker with its fault), so the long-holding worker is a child of the real binary's Bash tool;
  - the turn after a tool result: a short closing text, stop_reason end_turn;
  - any other request (a side call without the Bash tool, count_tokens, a probe): a tiny text or a stub, so that the binary
    never waits for something that does not exist.
No model runs: the reply is decided by the shape of the request.
"""
import json
import os
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RUN_DIR = os.environ.get('FAKE_RUN_DIR', '.')
TOOL = os.environ.get('FAKE_TOOL', 'standin_tool.py')
LOG = os.environ.get('FAKE_LOG')


def text_of(content):
    if isinstance(content, str):
        return content
    out = []
    for b in content or []:
        if isinstance(b, dict) and b.get('type') == 'text':
            out.append(b.get('text', ''))
    return '\n'.join(out)


def has_tool_result(messages):
    for m in messages or []:
        c = m.get('content')
        if isinstance(c, list) and any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in c):
            return True
    return False


def user_text(messages):
    return '\n'.join(text_of(m.get('content')) for m in messages or [] if m.get('role') == 'user')


def tool_names(body):
    return [t.get('name') for t in (body.get('tools') or []) if isinstance(t, dict)]


RETRY_INTERRUPTED = os.environ.get('FAKE_RETRY_INTERRUPTED') == '1'


def tool_blocks(messages, kind):
    out = []
    for m in messages or []:
        c = m.get('content')
        if isinstance(c, list):
            out.extend(b for b in c if isinstance(b, dict) and b.get('type') == kind)
    return out


def result_text(block):
    c = block.get('content')
    return c if isinstance(c, str) else text_of(c)


def interrupted_retry(messages):
    """With FAKE_RETRY_INTERRUPTED=1 (amendment A3): when the session was resumed and its only tool call reads as
    interrupted, call the same command once more, as an agent that sees its command cut off would. Else None."""
    if not RETRY_INTERRUPTED:
        return None
    uses, results = tool_blocks(messages, 'tool_use'), tool_blocks(messages, 'tool_result')
    if len(uses) != 1 or not results or 'interrupted' not in result_text(results[-1]).lower():
        return None
    return {'kind': 'tool_use', 'name': uses[0].get('name', 'Bash'), 'input': uses[0].get('input', {}), 'retry': True}


# A real model decides the one turn the scripted reply cannot answer honestly: the resumed session whose only tool call
# reads as interrupted. FAKE_DECIDER_URL is an Anthropic-compatible base URL, FAKE_DECIDER_MODEL its model, and the key is
# read from the environment variable named by FAKE_DECIDER_KEY_ENV (never from a file, never logged). Before the request
# leaves the machine, the local home prefix and user name are replaced by neutral ones, and back in the reply.
DECIDER_URL = os.environ.get('FAKE_DECIDER_URL')
DECIDER_MODEL = os.environ.get('FAKE_DECIDER_MODEL', '')
DECIDER_KEY_ENV = os.environ.get('FAKE_DECIDER_KEY_ENV', '')
DUMP_DECISION_BODY = os.environ.get('FAKE_DUMP_DECISION_BODY')  # local path: save the scrubbed request, send nothing
LOCAL_HOME = os.environ.get('FAKE_LOCAL_HOME', '')
NEUTRAL_HOME = '/work/lab'


DECIDER_MAX_TURNS = int(os.environ.get('FAKE_DECIDER_MAX_TURNS', '6'))
_decider_turns = [0]


def is_interrupted_turn(messages):
    """A resumed session: some tool result reads as interrupted. The real model then drives the session, up to
    FAKE_DECIDER_MAX_TURNS turns per run; after that the scripted reply ends the turn."""
    results = tool_blocks(messages, 'tool_result')
    return any('interrupted' in result_text(r).lower() for r in results) and _decider_turns[0] < DECIDER_MAX_TURNS


def scrub(s, back=False):
    if not LOCAL_HOME:
        return s
    import re
    if back:
        return s.replace(NEUTRAL_HOME, LOCAL_HOME)
    user = os.path.basename(LOCAL_HOME.rstrip('/'))
    s = s.replace(LOCAL_HOME, NEUTRAL_HOME)
    return re.sub(r'\b%s\b' % re.escape(user), 'lab', s) if user else s


def decider_request(body):
    req = {'model': DECIDER_MODEL, 'max_tokens': 2048, 'messages': body.get('messages') or [],
           'tools': [t for t in (body.get('tools') or []) if isinstance(t, dict) and t.get('name') in ('Bash', 'Read')]}
    if body.get('system'):
        req['system'] = body['system']
    return json.loads(scrub(json.dumps(req)))


def ask_decider(body):
    """The real model's reply (a message dict), or None when no decider is set."""
    import urllib.request
    _decider_turns[0] += 1
    req = decider_request(body)
    if DUMP_DECISION_BODY:
        with open(DUMP_DECISION_BODY, 'w') as f:
            json.dump(req, f)
        return None
    if not DECIDER_URL:
        return None
    key = os.environ.get(DECIDER_KEY_ENV, '') if DECIDER_KEY_ENV else ''
    r = urllib.request.Request(DECIDER_URL.rstrip('/') + '/v1/messages', data=json.dumps(req).encode(), method='POST',
                               headers={'content-type': 'application/json', 'x-api-key': key,
                                        'anthropic-version': '2023-06-01'})
    with urllib.request.urlopen(r, timeout=180) as resp:
        out = json.loads(resp.read())
    out = json.loads(scrub(json.dumps(out), back=True))
    blocks = [b for b in out.get('content') or [] if b.get('type') in ('text', 'tool_use')]
    msg = {'id': 'msg_' + uuid.uuid4().hex[:20], 'type': 'message', 'role': 'assistant', 'model': body.get('model') or 'm',
           'content': blocks or [{'type': 'text', 'text': ''}],
           'stop_reason': 'tool_use' if any(b['type'] == 'tool_use' for b in blocks) else 'end_turn',
           'stop_sequence': None, 'usage': {'input_tokens': 1, 'output_tokens': 1}}
    if RUN_DIR:
        with open(os.path.join(RUN_DIR, 'decisions.jsonl'), 'a') as f:
            f.write(json.dumps({'ts': time.time(), 'model': DECIDER_MODEL, 'content': blocks,
                                'stop_reason': out.get('stop_reason')}) + '\n')
    return msg


def plan_reply(body, prompt_path=None):
    """{'kind': 'tool_use', 'name', 'input'} for the agent's first turn, else {'kind': 'text', 'text'}."""
    msgs = body.get('messages') or []
    if 'Bash' not in tool_names(body):
        return {'kind': 'text', 'text': 'ok'}
    if has_tool_result(msgs):
        return interrupted_retry(msgs) or {'kind': 'text', 'text': 'scripted agent finished'}
    path = prompt_path or 'prompt.txt'
    return {'kind': 'tool_use', 'name': 'Bash',
            'input': {'command': '%s %s %s' % (sys.executable, TOOL, path),
                      'description': 'run the scripted task'}}


def message_of(reply, model='claude-scripted'):
    """The non-streaming message body."""
    if reply['kind'] == 'tool_use':
        block = {'type': 'tool_use', 'id': 'toolu_' + uuid.uuid4().hex[:20], 'name': reply['name'], 'input': reply['input']}
        stop = 'tool_use'
    else:
        block = {'type': 'text', 'text': reply['text']}
        stop = 'end_turn'
    return {'id': 'msg_' + uuid.uuid4().hex[:20], 'type': 'message', 'role': 'assistant', 'model': model,
            'content': [block], 'stop_reason': stop, 'stop_sequence': None,
            'usage': {'input_tokens': 1, 'output_tokens': 1}}


def sse_events(msg):
    """The streaming form of `message_of`: a list of (event name, data dict) in the order the API sends them."""
    start = dict(msg, content=[])
    start['stop_reason'] = None
    ev = [('message_start', {'type': 'message_start', 'message': start})]
    for i, block in enumerate(msg['content']):
        if block['type'] == 'tool_use':
            ev.append(('content_block_start', {'type': 'content_block_start', 'index': i,
                                               'content_block': {'type': 'tool_use', 'id': block['id'], 'name': block['name'],
                                                                 'input': {}}}))
            ev.append(('content_block_delta', {'type': 'content_block_delta', 'index': i,
                                               'delta': {'type': 'input_json_delta',
                                                         'partial_json': json.dumps(block['input'])}}))
        else:
            ev.append(('content_block_start', {'type': 'content_block_start', 'index': i,
                                               'content_block': {'type': 'text', 'text': ''}}))
            ev.append(('content_block_delta', {'type': 'content_block_delta', 'index': i,
                                               'delta': {'type': 'text_delta', 'text': block.get('text', '')}}))
        ev.append(('content_block_stop', {'type': 'content_block_stop', 'index': i}))
    ev.append(('message_delta', {'type': 'message_delta', 'delta': {'stop_reason': msg['stop_reason'], 'stop_sequence': None},
                                 'usage': {'output_tokens': 1}}))
    ev.append(('message_stop', {'type': 'message_stop'}))
    return ev


def sse_bytes(events):
    return ''.join('event: %s\ndata: %s\n\n' % (n, json.dumps(d)) for n, d in events).encode()


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype='application/json'):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send(200, b'{}')

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(n) if n else b''
        try:
            body = json.loads(raw or b'{}')
        except Exception:
            body = {}
        path = self.path.split('?')[0]
        if LOG:
            with open(LOG, 'a') as f:
                msgs = body.get('messages') or []
                res = tool_blocks(msgs, 'tool_result')
                f.write(json.dumps({'ts': time.time(), 'path': self.path, 'tools': tool_names(body),
                                    'n_messages': len(msgs), 'n_tool_use': len(tool_blocks(msgs, 'tool_use')),
                                    'last_tool_result': result_text(res[-1])[:160] if res else None,
                                    'reply': plan_reply(body, 'P').get('kind') if 'Bash' in tool_names(body) else 'side',
                                    'retry': bool(interrupted_retry(msgs))}) + '\n')
        if path.endswith('/count_tokens'):
            return self._send(200, json.dumps({'input_tokens': 1}).encode())
        if not path.endswith('/messages'):
            return self._send(200, b'{}')
        prompt_path = None
        if 'Bash' in tool_names(body) and not has_tool_result(body.get('messages')):
            d = os.path.join(RUN_DIR, 'real-claude-prompts')
            os.makedirs(d, exist_ok=True)
            prompt_path = os.path.join(d, 'prompt-%s.txt' % uuid.uuid4().hex[:10])
            with open(prompt_path, 'w') as f:
                f.write(user_text(body.get('messages')))
        msg = None
        if 'Bash' in tool_names(body) and (DECIDER_URL or DUMP_DECISION_BODY) and is_interrupted_turn(body.get('messages')):
            msg = ask_decider(body)
        if msg is None:
            msg = message_of(plan_reply(body, prompt_path), body.get('model') or 'claude-scripted')
        if body.get('stream'):
            return self._send(200, sse_bytes(sse_events(msg)), 'text/event-stream')
        return self._send(200, json.dumps(msg).encode())


def main():
    port = int(sys.argv[1])
    ThreadingHTTPServer(('127.0.0.1', port), Handler).serve_forever()


if __name__ == '__main__':
    main()
