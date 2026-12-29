"""After the harness's own kill the record says whether the pid is gone; if it is not, the run is unusable. Only
processes started here are killed."""
import json
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
for d in ('fw', os.path.join('adapters', 'multica'), os.path.join('adapters', 'hermes_kanban')):
    sys.path.append(os.path.join(ROOT, d))
import killed  # noqa: E402


def load(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mc = load('killed_test_multica', 'adapters/multica/adapter.py')
hk = load('killed_test_hk', 'adapters/hermes_kanban/adapter.py')


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = t.name
        self.ledger = os.path.join(self.dir, 'ledger.jsonl')
        self.put({'event': 'start', 'node': 'B', 'attempt': 1, 'ts': 0, 'pid': 0})

    def put(self, rec):
        with open(self.ledger, 'a') as f:
            f.write(json.dumps(rec) + '\n')

    def records(self):
        with open(self.ledger) as f:
            return [json.loads(x) for x in f]

    def of(self, event):
        return [r for r in self.records() if r['event'] == event]

    def sleeper(self):
        p = subprocess.Popen(['sleep', '60'], start_new_session=True)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p


class Helper(Base):
    def test_a_killed_process_is_recorded_gone(self):
        for alive in (mc._alive, hk._alive):
            p = self.sleeper()
            os.kill(p.pid, signal.SIGKILL)
            self.assertTrue(killed.landed(self.ledger, 'x', p.pid, alive))
            r = self.of('kill_check')[-1]
            self.assertEqual((r['pid'], r['gone']), (p.pid, True))
            self.assertIn('ts', r)
        self.assertEqual(killed.error(self.records()), '')

    def test_a_pid_that_stays_alive_is_a_harness_error(self):
        self.assertFalse(killed.landed(self.ledger, 'x', 4242, lambda pid: True, wait_s=0.1))
        self.assertFalse(self.of('kill_check')[0]['gone'])
        self.assertIn('4242 still alive', killed.error(self.records()))

    def test_a_refused_process_list_is_not_gone(self):
        self.assertFalse(killed.landed(self.ledger, 'x', 4242, lambda pid: False, wait_s=0.1))
        self.assertFalse(self.of('kill_check'))
        self.assertIn('cannot see processes', killed.error(self.records()))


class Multica(Base):
    def drive(self, stays):
        ad = object.__new__(mc.Multica)
        ad.watch = mock.Mock()  # the worker watch: test_worker_watch.py
        ad.run_dir = ad.workspace = self.dir
        p = self.sleeper()
        ad.procs = [{'name': 'server', 'pid': p.pid, 'pgid': p.pid}]
        ad.create_lead_agent = lambda: None
        ad.cli_json = lambda *a: {'id': 'i', 'identifier': 'I'}
        ad.cli_run = lambda *a: mock.Mock(returncode=0)
        ad.children = lambda pid: {'A': {'status': 'done', 'id': 'a'}}
        self.restarts = []
        ad.restart_coordinator = self.restarts.append
        with mock.patch.object(mc, '_alive', (lambda pid: True) if stays else mc._alive), \
                mock.patch.object(mc.os, 'killpg', (lambda *a: None) if stays else os.killpg), \
                mock.patch.object(ad, 'kill_coordinator', (lambda w: ad.procs[0]) if stays else ad.kill_coordinator):
            return ad.drive(self.records, fault={'fault': 'F7a', 'params': {'coordinator': 'server'}}, timeout=1.5)[2]

    def test_landed(self):
        self.drive(stays=False)
        self.assertTrue(self.of('kill_check')[0]['gone'])
        self.assertEqual(len(self.of('fault_fired')), 1)
        self.assertEqual(self.restarts, ['server'])

    def test_not_landed_is_not_a_fault(self):
        log = self.drive(stays=True)
        self.assertEqual(log[-1]['reason'], 'harness_error')
        self.assertEqual((self.of('fault_fired'), self.restarts), ([], []))
        self.assertTrue(killed.error(self.records()))


class Kanban(Base):
    def adapter(self):
        ad = object.__new__(hk.HermesKanban)
        ad.watch = mock.Mock()
        ad.run_dir = ad.home = self.dir
        ad.ids, ad.seen_pids = {'B': 't'}, {}
        with sqlite3.connect(os.path.join(self.dir, 'kanban.db')) as c:
            c.execute('CREATE TABLE tasks (id, status)')
            c.execute('CREATE TABLE task_events (id INTEGER, kind, payload)')
            c.execute("INSERT INTO tasks VALUES ('t', 'running')")
        ad.note_worker_pids = lambda: None
        return ad

    def test_gateway_kill_records_the_gateway_and_b_worker(self):
        ad, gateway, worker = self.adapter(), self.sleeper(), self.sleeper()
        ad.worker_pid_of = lambda n: worker.pid

        def kill_gateway(sig):
            os.killpg(gateway.pid, sig)
            gateway.wait()
            return {'pid': gateway.pid, 'pgid': gateway.pid}
        ad.kill_gateway = kill_gateway
        ad.start_gateway = lambda: os.kill(worker.pid, signal.SIGKILL)  # ends later, by our own test
        ad.drive(self.records, fault={'fault': 'F7'}, restart_gateway=True, timeout=1.5)
        seen = [(r['what'], r['gone']) for r in self.of('kill_check')]
        self.assertEqual(seen, [('gateway', True), ('worker-B', False), ('worker-B', True)])
        self.assertEqual(killed.error(self.records()), '')

    def test_worker_that_stays_alive_ends_the_run(self):
        ad = self.adapter()
        ad.worker_pid_of = lambda n: 4242
        self.put({'event': 'fault_fired', 'node': 'B', 'ts': 0})
        sent = []
        with mock.patch.object(hk, '_alive', lambda pid: True), \
                mock.patch.object(hk.os, 'kill', lambda *a: sent.append(a)), \
                mock.patch('time.sleep'), mock.patch.object(killed, 'time', mock.Mock(time=iter(range(0, 100, 3)).__next__)):
            log = ad.drive(self.records, fault={'fault': 'F1'}, kill_worker_of='B', timeout=30)
        self.assertEqual(sent, [(4242, signal.SIGKILL)])
        self.assertEqual(log[-1]['reason'], 'harness_error')
        self.assertIn('4242', killed.error(self.records()))


if __name__ == '__main__':
    unittest.main()
