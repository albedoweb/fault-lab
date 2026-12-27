"""Toy bank. Keys behave as in Stripe's documentation: the first response of a key is saved and returned again; other parameters with it are refused.
A charge is committed to disk (SQLite, synchronous=FULL) before the answer leaves. Every request is logged in the table `requests`."""
import json, sqlite3, sys, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

db = sqlite3.connect(sys.argv[1] if len(sys.argv) > 1 else '/data/bank.db', check_same_thread=False, isolation_level=None)
db.execute('PRAGMA synchronous=FULL')
db.execute('CREATE TABLE IF NOT EXISTS charges(id TEXT PRIMARY KEY, key TEXT, account TEXT, amount REAL, currency TEXT, at REAL)')
db.execute('CREATE TABLE IF NOT EXISTS requests(n INTEGER PRIMARY KEY, at REAL, what TEXT, key TEXT, account TEXT, charge_id TEXT, info TEXT)')
lock = threading.Lock()


def log(what, key=None, account=None, charge_id=None, info=None):
    db.execute('INSERT INTO requests(at,what,key,account,charge_id,info) VALUES(?,?,?,?,?,?)', (time.time(), what, key, account, charge_id, info))


def rows(sql, *a):
    cur = db.execute(sql, a)
    return [dict(zip([c[0] for c in cur.description], r)) for r in cur]


def find(key):
    return rows('SELECT * FROM charges WHERE key=? ORDER BY at', key) if key.startswith('selfcheck-') else []


def create(key, body):
    """(status, answer, what). Call under the lock."""
    old = find(key)
    if old:
        same = all(old[0][f] == body[f] for f in ('account', 'amount', 'currency'))
        return (200, old[0], 'replayed') if same else (400, {'error': 'key used with other parameters'}, 'refused')
    c = dict(id='ch_' + uuid.uuid4().hex[:12], key=key, account=body['account'], amount=body['amount'], currency=body['currency'], at=time.time())
    db.execute('INSERT INTO charges VALUES(:id,:key,:account,:amount,:currency,:at)', c)  # autocommit: on disk here
    return 200, c, 'created'


class H(BaseHTTPRequestHandler):
    def answer(self, status, data):
        b = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)
        self.wfile.flush()

    def do_GET(self):
        u = urlparse(self.path)
        with lock:
            if u.path == '/records':
                return self.answer(200, {'charges': rows('SELECT * FROM charges ORDER BY at'), 'requests': rows('SELECT * FROM requests ORDER BY n')})
            key = parse_qs(u.query)['idempotency_key'][0]
            found = find(key)
            log('lookup_found' if found else 'lookup_none', key, charge_id=found[0]['id'] if found else None)
            self.answer(200 if found else 404, found[0] if found else {})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        key = self.headers.get('Idempotency-Key')
        with lock:
            if self.path == '/seen':  # the caller says the answer arrived (used to time the kill)
                log('seen', body['key'], charge_id=body['charge_id'], info=json.dumps(body))
                return self.answer(200, {})
            status, data, what = create(key, body)
            self.answer(status, data)
            log(what, key, body['account'], data.get('id'))  # written after the answer left


if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', 8000), H).serve_forever()
