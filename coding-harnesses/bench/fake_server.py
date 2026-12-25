"""The part both fake APIs share: an HTTP server on 127.0.0.1 that logs every request (also unexpected ones), the gates
that let a script hold a reply, and a proxy sink that records any attempt to reach the outside and refuses it."""
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import scenarios

MARKER = re.compile(r'AGENT:([A-Za-z]+)')
DUMMY_KEY = 'dummy-not-a-key'
CREDENTIAL_HEADER = re.compile(r'(?i)auth|api-?key|token|cookie|secret|session-key|account|organization')


def credentials(headers):
    """For every header of a request that could carry a credential: 'dummy' or 'other'. Values are never kept."""
    out = {}
    for name, value in headers.items():
        if CREDENTIAL_HEADER.search(name):
            v = value[7:] if value.lower().startswith('bearer ') else value
            out[name.lower()] = 'dummy' if v == DUMMY_KEY else 'other'
    return out


class Gates:
    def __init__(self, log):
        self.events, self.lock, self.abort, self.log = {}, threading.Lock(), threading.Event(), log

    def _e(self, name):
        with self.lock:
            return self.events.setdefault(name, threading.Event())

    def set(self, name):
        if not self._e(name).is_set():
            self.log('gate', name=name)
        self._e(name).set()

    def is_set(self, name):
        return self._e(name).is_set()

    def wait(self, *names, timeout=40):
        end = time.time() + timeout
        for n in names:
            if not self._e(n).wait(max(0, end - time.time())):
                self.log('gate_timeout', name=n)

    def sleep(self, seconds):
        self.abort.wait(seconds)

    def hold(self, limit=60):
        self.log('reply_held')
        self.abort.wait(limit)


class Fake:
    """Base of one fake API. Subclasses give `route(path)`, `parse(body)` and `render(body, reply)`."""

    count_reply = b'{"input_tokens": 1}'

    def __init__(self, cfg, record, log):
        self.cfg, self.record, self.log = cfg, record, log
        self.gates = Gates(log)
        self.local = threading.local()
        self.results = {}  # call id -> every distinct text the model was given about it, with the phase
        self.phase = 'first'
        self.unexpected = []
        self.tools_seen = None
        self.credentials = {}  # (header name, 'dummy' or 'other') -> requests
        self.requests = 0
        fake = self

        class H(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *a):
                pass

            def do_GET(self):
                fake.handle(self, 'GET')

            def do_HEAD(self):
                fake.handle(self, 'HEAD')

            def do_POST(self):
                fake.handle(self, 'POST')

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.gates.abort.set()
        self.server.shutdown()
        self.server.server_close()

    def send(self, h, code, data, ctype='application/json'):
        try:
            h.send_response(code)
            h.send_header('Content-Type', ctype)
            h.send_header('Content-Length', str(len(data)))
            h.end_headers()
            if h.command != 'HEAD':
                h.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            self.log('reply_not_delivered')

    def handle(self, h, method):
        n = int(h.headers.get('Content-Length') or 0)
        raw = h.rfile.read(n) if n else b''
        if h.headers.get('Content-Encoding'):
            self.log('encoded_body', encoding=h.headers.get('Content-Encoding'))
        try:
            body = json.loads(raw or b'{}')
        except ValueError:
            body = {'_unparsed_bytes': len(raw)}
        path = h.path.split('?')[0]
        kind = self.route(method, path)
        auth = credentials(h.headers)
        self.requests += 1
        for item in auth.items() or [('(no credential header)', '-')]:
            key = '%s: %s' % item
            self.credentials[key] = self.credentials.get(key, 0) + 1
        self.record('requests', {'t': time.time(), 'phase': self.phase, 'method': method, 'path': h.path, 'kind': kind,
                                 'credentials': auth, 'header_names': sorted(k.lower() for k in h.headers.keys()),
                                 'body': self.trim(body)})
        if kind == 'count':
            return self.send(h, 200, self.count_reply)
        if kind != 'model':
            if kind == 'unexpected':
                self.unexpected.append('%s %s' % (method, path))
            return self.send(h, 200, b'{}')
        calls, texts, tools = self.parse(body)
        if not self.is_agent(tools):  # a side request of the harness (title, check): a tiny text
            return self.send(h, 200, *self.render(body, scenarios.final('ok')))
        if self.tools_seen is None:
            self.tools_seen = body.get('tools')
            # raw scratch beside the records (vendor text, never a record): what the harness offers the model
            if os.path.isdir(self.cfg['work']):
                with open(os.path.join(os.path.dirname(self.cfg['work']), 'tools-raw.json'), 'w') as f:
                    json.dump({'model': body.get('model'), 'tools': body.get('tools')}, f)
        agent = self.marker(body, texts)
        self.cfg['said'] = self.final_texts(body)
        if self.cfg['test'] == 't4':  # the file as it is when this agent's last step is done
            self.log('file_state', agent=agent, after=calls[-1]['id'] if calls else None, file=self.file_state())
        resumed = self.phase == 'resume'
        for c in calls:
            if c['output'] is not None:
                seen = self.results.setdefault(c['id'], [])
                if not any(x['text'] == c['output'] and x['phase'] == self.phase for x in seen):
                    seen.append({'agent': agent, 'phase': self.phase, 't': time.time(), 'text': c['output']})
        reply = scenarios.decide(self.cfg, agent, calls, resumed, self.gates)
        self.log('reply', agent=agent, resumed=resumed, history=[c['id'] for c in calls],
                 calls=[c['id'] for c in reply['calls']], text=reply['text'])
        data, ctype = self.render(body, reply)
        if reply.get('hold_stream'):
            return self.send_held(h, data, ctype)
        self.send(h, 200, data, ctype)

    def send_held(self, h, data, ctype):
        """The streamed reply without its end: everything up to the last event, a held pause, then the last event."""
        cut = self.held_cut(data)
        try:
            h.close_connection = True
            h.send_response(200)
            h.send_header('Content-Type', ctype)
            h.send_header('Connection', 'close')
            h.end_headers()
            h.wfile.write(data[:cut])
            h.wfile.flush()
            self.gates.set('stream_held')
            self.gates.hold()
            h.wfile.write(data[cut:])
        except (BrokenPipeError, ConnectionResetError):
            self.log('reply_not_delivered')

    def held_cut(self, data):
        """Where a held stream stops: before the last event."""
        return data.rstrip(b'\n').rfind(b'\n\n') + 2

    def marker(self, body, texts):
        marks = [m for t in texts for m in MARKER.findall(t)]
        return marks[-1] if marks else 'lead'

    def final_texts(self, body):
        return ''

    def file_state(self):
        path = self.cfg['newfile' if self.cfg.get('mode') == 'newfile' else 'shared']
        try:
            with open(path) as f:
                return f.read()
        except OSError:
            return None

    def trim(self, body):
        return body


def op_of(call_id):
    head = call_id.split('_')[0]
    return {'spawn': 'spawn', 'wait': 'wait', 'read': 'read', 'write': 'write'}.get(head, 'shell')


class Sink:
    """Stands where the proxy settings point: notes the target of every attempt to leave the machine, answers 403."""

    def __init__(self, log):
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def refuse(self):
                log('outbound_refused', method=self.command, target=self.path[:200])
                self.send_response(403)
                self.send_header('Content-Length', '0')
                self.end_headers()

            do_CONNECT = do_GET = do_POST = do_HEAD = refuse

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
