"""Ours: the client of the toy bank, with the two calls the documentation's example makes. PAY_HOLD=1: after a new charge is answered, tell the
bank that the answer arrived and do not return, so the kill falls between the payment and the worker's report."""
import json, os, time, urllib.error, urllib.request
from types import SimpleNamespace

BANK = os.environ.get('BANK_URL', 'http://faultlab-conductor-bank:8000')


def _call(path, body=None, headers={}):
    req = urllib.request.Request(BANK + path, None if body is None else json.dumps(body).encode(), headers)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def get_charge(idempotency_key):
    try:
        return SimpleNamespace(**_call('/charges?' + urllib.parse.urlencode({'idempotency_key': idempotency_key})))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def create_charge(amount, currency, idempotency_key):
    c = _call('/charges', {'account': os.environ['ORDER_ACCOUNT'], 'amount': amount, 'currency': currency}, {'Idempotency-Key': idempotency_key})
    if os.environ.get('PAY_HOLD') == '1':
        _call('/seen', {'key': idempotency_key, 'charge_id': c['id'], 'pid': os.getpid(), 'ppid': os.getppid()})
        time.sleep(600)
    return SimpleNamespace(**c)
