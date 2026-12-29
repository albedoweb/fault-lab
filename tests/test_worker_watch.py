"""The worker watch: every adapter runs oracle/pidwatch.WorkerWatch beside its drive loop, so that the ledger says
when each worker process died. Real short-lived processes; no system under test."""
import ast
import glob
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'oracle'))
sys.path.insert(0, os.path.join(ROOT, 'fw'))
import pidwatch  # noqa: E402
from fw import append_ledger  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.ledger = os.path.join(d.name, 'ledger.jsonl')
        self.procs = []
        self.addCleanup(self._reap)

    def _reap(self):
        for p in self.procs:
            p.kill()
            p.wait()

    def worker(self, node='B', attempt=1, ts=None):
        p = subprocess.Popen(['sleep', '30'])
        self.procs.append(p)
        rec = {'event': 'start', 'node': node, 'attempt': attempt, 'pid': p.pid}
        if ts:
            rec['ts'] = ts
        append_ledger(self.ledger, rec)
        return p

    def watch(self, **kw):
        w = pidwatch.WorkerWatch(self.ledger, **kw)
        self.addCleanup(w.stop)
        return w

    def rows(self, event=None):
        with open(self.ledger) as f:
            rows = [json.loads(x) for x in f]  # every line is a whole record
        return [r for r in rows if event is None or r['event'] == event]


class Drive(Case):
    def test_death_is_seen_while_the_drive_loop_blocks(self):
        p, w = self.worker(), self.watch()
        w.start()
        time.sleep(0.6)
        subprocess.Popen(['sh', '-c', 'sleep 0.5; kill -9 %d' % p.pid]).wait()  # the drive loop is inside this call
        killed = time.time()
        time.sleep(1.5)                                                         # and then inside this one
        gone = self.rows('process_gone')
        self.assertEqual([(r['node'], r['attempt']) for r in gone], [('B', 1)])
        self.assertLess(abs(gone[0]['ts'] - killed), 1.0)
        self.assertLessEqual(gone[0]['last_alive'], gone[0]['ts'])
        self.assertLess(killed - gone[0]['last_alive'], 1.0)
        w.stop()
        self.assertEqual(len(self.rows('process_gone')), 1)
        self.assertEqual(w.record(), {'worker_watch': True, 'worker_watch_interval_s': pidwatch.EVERY})

    def test_stop_before_cleanup_leaves_the_cleanup_unrecorded(self):
        p, w = self.worker(), self.watch()
        w.start()
        time.sleep(0.6)
        w.stop()
        self.assertFalse(w.thread.is_alive())
        p.kill()  # the harness's own cleanup
        p.wait()
        time.sleep(0.6)
        w.stop()
        w.start()
        self.assertEqual(self.rows('process_gone'), [])
        self.assertEqual([(r['node'], r['attempt'], r['pid']) for r in self.rows('survivor_at_harness_stop')],
                         [('B', 1, p.pid)])

    def test_survivor_line_already_there_is_reused(self):
        p, w = self.worker(), self.watch()
        append_ledger(self.ledger, {'event': 'survivor_at_harness_stop', 'node': 'B', 'attempt': 1, 'pid': p.pid})
        w.start()
        w.stop()
        self.assertEqual(len(self.rows('survivor_at_harness_stop')), 1)

    def test_stop_without_start_does_nothing_and_a_later_start_works(self):
        self.worker()
        w = self.watch()
        w.stop()
        self.assertIs(w.record()['worker_watch'], False)
        self.assertEqual(len(self.rows()), 1)
        w.start()
        w.stop()
        self.assertIs(w.record()['worker_watch'], True)

    def test_reused_number_is_not_the_worker(self):
        self.worker(ts=time.time() - 100)  # the process with this number began long after the attempt's `start` line
        w = self.watch()
        w.start()
        w.stop()
        self.assertEqual(len(self.rows('process_gone')), 1)
        self.assertEqual(self.rows('survivor_at_harness_stop'), [])

    def test_number_reused_between_two_looks(self):
        now = [1000]
        w = pidwatch.PidWatch(every=0, probe=lambda pids: {5: now[0]})
        led = [{'event': 'start', 'node': 'B', 'attempt': 1, 'pid': 5, 'ts': 1000.5}]
        self.assertEqual(w.lines(led, now=1001), [])
        now[0] = 1010
        self.assertEqual([(r['last_alive'], r['ts']) for r in w.lines(led, now=1011)], [(1001, 1011)])

    def test_ended_attempt_gets_no_line(self):
        p, w = self.worker(), self.watch()
        append_ledger(self.ledger, {'event': 'end', 'node': 'B', 'attempt': 1, 'exit': 0})
        w.start()
        p.kill()
        p.wait()
        time.sleep(0.6)
        w.stop()
        self.assertEqual([r['event'] for r in self.rows()], ['start', 'end'])

    def test_unreadable_process_table_is_said(self):
        def probe(pids):
            raise pidwatch.Unavailable('no container')
        self.worker()
        w = self.watch(probe=probe)
        w.start()
        time.sleep(0.6)
        w.stop()
        self.assertEqual([r['reason'] for r in self.rows('watch_unavailable')], ['no container'])
        self.assertEqual(self.rows('process_gone'), [])
        self.assertIs(w.record()['worker_watch'], False)
        self.assertEqual(w.record()['worker_watch_unavailable'], ['no container'])

    def test_stopping_host_gets_its_answer_after_the_last_look(self):
        p, stop, said = self.worker(), [False], []
        w = self.watch(stopping=lambda: stop[0], on_stopped=lambda: said.append(len(self.rows())))
        w.start()
        time.sleep(0.4)
        stop[0] = True
        time.sleep(0.8)
        self.assertEqual(said, [2])  # the survivor line was written before the answer
        p.kill()  # the engine's shutdown
        p.wait()
        time.sleep(0.5)
        w.stop()
        self.assertEqual(self.rows('process_gone'), [])
        self.assertEqual(said, [2])

    def test_zombie_and_ps_errors(self):
        r = subprocess.CompletedProcess([], 0, ' 7 Z    Mon Dec 28 10:00:00 2026\n 8 S    Mon Dec 28 10:00:00 2026\n', '')
        self.assertEqual(list(pidwatch.parse_ps(r)), [8])
        self.assertEqual(pidwatch.parse_ps(subprocess.CompletedProcess([], 1, '', '')), {})
        with self.assertRaises(pidwatch.Unavailable):
            pidwatch.parse_ps(subprocess.CompletedProcess([], 1, '', 'Error: No such container'))


def _calls(tree):
    """Dotted names of the calls in a module, with their line numbers."""
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            x, parts = n.func, []
            while isinstance(x, ast.Attribute):
                parts.append(x.attr)
                x = x.value
            if isinstance(x, ast.Name):
                parts.append(x.id)
            out.append(('.'.join(reversed(parts)), n.lineno))
    return out


def _parse(path):
    with open(path) as f:
        return _calls(ast.parse(f.read()))


class EveryAdapter(unittest.TestCase):
    """A new adapter cannot forget the watch."""

    def dirs(self):
        out = [d for d in sorted(glob.glob(os.path.join(ROOT, 'adapters', '*'))) if glob.glob(os.path.join(d, '*.py'))]
        self.assertGreaterEqual(len(out), 6)
        return out

    def test_adapter_makes_and_starts_the_shared_watch(self):
        for d in self.dirs():
            with self.subTest(adapter=os.path.basename(d)):
                names = [n for n, _ in _parse(os.path.join(d, 'adapter.py'))]
                self.assertIn('pidwatch.WorkerWatch', names)
                self.assertIn('self.watch.start', names)
                self.assertNotIn('pidwatch.PidWatch', names, 'no watch of its own inside the drive loop')

    def test_runner_stops_it_before_cleanup_and_records_it(self):
        for d in self.dirs():
            runners = glob.glob(os.path.join(d, 'run_*.py')) or [os.path.join(ROOT, 'run_cell.py')]
            for path in runners:
                with self.subTest(runner=os.path.relpath(path, ROOT)):
                    calls = _parse(path)
                    at = lambda name: [line for n, line in calls if n.split('.')[-len(name.split('.')):] == name.split('.')]
                    self.assertTrue(at('ad.watch.stop') and at('ad.watch.record'))
                    for other in at('reap_recorded') + at('ad.stop_services'):
                        self.assertLess(min(at('ad.watch.stop')), other)


if __name__ == '__main__':
    unittest.main()
