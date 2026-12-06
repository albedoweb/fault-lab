"""Tests for the liveness invariant I9, the STALLED verdict word and results/liveness_scan.py."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'oracle'))
sys.path.insert(0, os.path.join(ROOT, 'fw'))
sys.path.insert(0, os.path.join(ROOT, 'results'))
import invariants as inv  # noqa: E402
import oracle  # noqa: E402
import liveness_scan as ls  # noqa: E402

TIMEOUT = {'log': [{'event': 'start_host'}, {'event': 'timeout', 'timeout_s': 150}]}
LED = [{'event': 'start', 'node': 'B', 'attempt': 1, 'ts': 1, 'pid': 5},
       {'event': 'fault_fired', 'node': 'B', 'ts': 2},
       {'event': 'coordinator_restart', 'ts': 3}]
STUCK_STATUS = {'members': {'B': {'error': None, 'last_outcome': 'interrupted'}}, 'team': {'failures': {}, 'stopped': False}}


class I9(unittest.TestCase):
    def test_timeout_no_progress_no_reason_is_stalled(self):
        r = inv.i9_liveness(LED, STUCK_STATUS, TIMEOUT)
        self.assertFalse(r['held'])
        self.assertIn('stalled, no reason reported', r['detail'])

    def test_a_reported_reason_holds(self):
        st = {'members': {'B': {'error': 'engine lost'}}}
        self.assertTrue(inv.i9_liveness(LED, st, TIMEOUT)['held'])
        self.assertTrue(inv.i9_liveness(LED, {'issues': {'B': {'status': 'failed'}}}, TIMEOUT)['held'])
        self.assertTrue(inv.i9_liveness(LED, {'team': {'stopped': True}}, TIMEOUT)['held'])

    def test_work_after_the_disturbance_holds(self):
        led = LED + [{'event': 'start', 'node': 'B', 'attempt': 2, 'ts': 4, 'pid': 6}]
        self.assertTrue(inv.i9_liveness(led, STUCK_STATUS, TIMEOUT)['held'])

    def test_no_timeout_record_is_not_tested(self):
        self.assertIsNone(inv.i9_liveness(LED, STUCK_STATUS, {'log': [{'event': 'host_exit'}]})['held'])
        self.assertIsNone(inv.i9_liveness(LED, STUCK_STATUS, None)['held'])

    def test_null_and_empty_fields_are_not_a_reason(self):
        self.assertIsNone(inv.reported_reason({'a': {'error': None, 'failures': {}, 'stopped': False, 'state': 'running'}}))


class StalledVerdict(unittest.TestCase):
    INV = {k: {'held': True, 'detail': 'none'} for k in ('I1', 'I2', 'I3', 'I4', 'I7', 'I8')}

    def verdict(self, status, driver, truth_done=False):
        return oracle.verdict_of('F7', LED, dict(self.INV, I3={'held': True, 'detail': 'x'}), truth_done, status, [], driver)

    def test_stalled_instead_of_refused_ok(self):
        self.assertEqual(self.verdict(STUCK_STATUS, TIMEOUT)[0], 'STALLED')

    def test_refused_ok_when_the_system_reported_a_reason(self):
        self.assertEqual(self.verdict({'members': {'B': {'error': 'boom'}}}, TIMEOUT)[0], 'REFUSED_OK')

    def test_refused_ok_without_a_watch_record(self):
        self.assertEqual(self.verdict(STUCK_STATUS, None)[0], 'REFUSED_OK')

    def test_a_finished_graph_is_pass(self):
        self.assertEqual(self.verdict(STUCK_STATUS, TIMEOUT, truth_done=True)[0], 'PASS')

    def test_i9_is_recorded_in_the_invariants(self):
        inv_d = dict(self.INV)
        oracle.verdict_of('F7', LED, inv_d, False, STUCK_STATUS, [], TIMEOUT)
        self.assertFalse(inv_d['I9']['held'])


class Scan(unittest.TestCase):
    def folder(self, verdict, driver, status):
        d = tempfile.mkdtemp()
        for name, doc in (('verdict.json', {'oracle': verdict, 'status_text': 't'}), ('driver.json', driver),
                          ('status.json', status)):
            if doc is not None:
                with open(os.path.join(d, name), 'w') as f:
                    json.dump(doc, f)
        with open(os.path.join(d, 'ledger.jsonl'), 'w') as f:
            for r in LED:
                f.write(json.dumps(r) + '\n')
        return d

    def test_only_refused_ok_runs_are_read(self):
        rows = ls.scan([self.folder('REFUSED_OK', TIMEOUT, STUCK_STATUS), self.folder('PASS', TIMEOUT, STUCK_STATUS),
                        self.folder('REFUSED_OK', None, STUCK_STATUS)])
        self.assertEqual([r['held'] for r in rows], [False, None])

    def test_render_names_the_stalled_run(self):
        text = ls.render([{'run': 'x1', 'held': False, 'detail': 'stalled, no reason reported', 'status_text': 't'}])
        self.assertIn('`x1`', text)
        self.assertIn('Would read STALLED: **1**', text)


if __name__ == '__main__':
    unittest.main()
