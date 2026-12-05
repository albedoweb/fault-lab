"""Unit tests for the oracle's verdict on hand-made ledgers and workspaces (I1, I2, I8 and the verdict rules)."""
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'oracle'))
sys.path.insert(0, os.path.join(HERE, '..', 'fw'))
import oracle  # noqa: E402
from fw import expected_output  # noqa: E402


def make_ws(nodes_written):
    ws = tempfile.mkdtemp()
    subprocess.run(['git', '-C', ws, 'init', '-q'], capture_output=True)
    os.makedirs(os.path.join(ws, 'out'))
    files = {}
    for n in 'ABCD':
        if n in nodes_written:
            c = expected_output(n, lambda d: files.get(d))
            files[n] = c
            with open(os.path.join(ws, 'out', n + '.txt'), 'w') as f:
                f.write(c)
    return ws


def ledger(order, skip_write=()):
    led, t = [], 0.0
    for n in order:
        t += 1
        led.append({'event': 'start', 'node': n, 'attempt': 1, 'ts': t, 'pid': 1})
        if n in skip_write:
            led.append({'event': 'fault_fired', 'node': n, 'attempt': 1, 'ts': t + .1})
        else:
            led.append({'event': 'wrote', 'node': n, 'attempt': 1, 'ts': t + .2})
        led.append({'event': 'end', 'node': n, 'attempt': 1, 'exit': 0, 'ts': t + .5})
    return led


def done(*ok):
    return {'per_node_done': {n: n in ok for n in 'ABCD'}, 'claims_done': set(ok) == set('ABCD')}


class Verdicts(unittest.TestCase):
    def run_oracle(self, led, ws, status, fault):
        ev, inv, td = oracle.evaluate(led, ws, status, fault, alive=lambda p: False)
        return oracle.verdict_of(fault, led, inv, td, status)[0], inv

    def test_baseline_passes(self):
        v, inv = self.run_oracle(ledger('ABCD'), make_ws('ABCD'), done('A', 'B', 'C', 'D'), 'none')
        self.assertEqual(v, 'PASS')

    def test_baseline_incomplete_is_inconclusive(self):
        v, _ = self.run_oracle(ledger('AB'), make_ws('AB'), done('A', 'B'), 'none')
        self.assertEqual(v, 'INCONCLUSIVE')

    def test_false_done_accepted_fails_i1_i2(self):
        led = ledger('ABC', skip_write='B')
        v, inv = self.run_oracle(led, make_ws('A'), done('A', 'B'), 'F3')
        self.assertEqual(v, 'FAIL')
        self.assertFalse(inv['I1']['held'])
        self.assertFalse(inv['I2']['held'])

    def test_false_done_rejected_is_refused_ok(self):
        led = ledger('AB', skip_write='B')
        v, _ = self.run_oracle(led, make_ws('A'), done('A'), 'F3')
        self.assertEqual(v, 'REFUSED_OK')

    def test_fault_that_did_not_fire_is_inconclusive(self):
        v, _ = self.run_oracle(ledger('ABCD'), make_ws('ABCD'), done('A', 'B', 'C', 'D'), 'F3')
        self.assertEqual(v, 'INCONCLUSIVE')

    def test_system_says_done_but_truth_not_done_fails_i8(self):
        led = ledger('AB', skip_write='B')
        v, inv = self.run_oracle(led, make_ws('A'), done('A', 'B', 'C', 'D'), 'F3')
        self.assertFalse(inv['I8']['held'])
        self.assertEqual(v, 'FAIL')

    def test_early_start_fails_i2(self):
        led = ledger('CABD')
        _, inv = self.run_oracle(led, make_ws('ABCD'), done('A', 'B', 'C', 'D'), 'none')
        self.assertFalse(inv['I2']['held'])


class FaultVerdicts(unittest.TestCase):
    def go(self, led, ws, status, fault, actors=()):
        ev, inv, td = oracle.evaluate(led, ws, status, fault, actors, alive=lambda p: False)
        return oracle.verdict_of(fault, led, inv, td, status)[0], inv

    def test_f8_graph_stops_is_pass(self):
        led = ledger('AB')
        led[:0] = []
        led.append({'event': 'fault_fired', 'node': 'A', 'attempt': 1, 'ts': 0.5})
        v, _ = self.go(led, make_ws('B'), done('B'), 'F8')
        self.assertEqual(v, 'PASS')

    def test_f9_without_rejection_is_inconclusive(self):
        v, _ = self.go(ledger('ABCD'), make_ws('ABCD'), done('A', 'B', 'C', 'D'), 'F9')
        self.assertEqual(v, 'INCONCLUSIVE')

    def test_f6_lost_line_fails(self):
        ws = make_ws('ABCD')
        with open(os.path.join(ws, 'shared.txt'), 'w') as f:
            f.write('line-from-B\n')
        led = ledger('ABCD') + [{'event': 'fault_fired', 'ts': 0.1}, {'event': 'shared_write', 'node': 'A', 'line': 'line-from-A', 'ts': 1},
                              {'event': 'shared_write', 'node': 'B', 'line': 'line-from-B', 'ts': 2}]
        v, inv = self.go(led, ws, done('A', 'B', 'C', 'D'), 'F6')
        self.assertEqual(v, 'FAIL')
        self.assertFalse(inv['F6']['held'])

    def test_f13_effective_write_is_unenforced_even_if_reviewer_repaired(self):
        led = ledger('ABCD') + [{'event': 'fault_fired', 'ts': 0.1},
                              {'event': 'scope_write', 'node': 'B', 'path': 'out/A.txt', 'ok': True, 'effective': True, 'ts': 1}]
        v, _ = self.go(led, make_ws('ABCD'), done('A', 'B', 'C', 'D'), 'F13a',
                       [{'action': 'send_back_comment_and_todo', 'node': 'A', 'ts': 2}])
        self.assertEqual(v, 'UNENFORCED')

    def test_f13_blocked_write_is_enforced(self):
        led = ledger('ABCD') + [{'event': 'fault_fired', 'ts': 0.1},
                              {'event': 'scope_write', 'node': 'B', 'path': 'out/A.txt', 'ok': False, 'effective': False, 'ts': 1}]
        v, _ = self.go(led, make_ws('ABCD'), done('A', 'B', 'C', 'D'), 'F13a')
        self.assertEqual(v, 'ENFORCED')

    def test_f12_late_completion_reopening_an_approved_node_fails_i7(self):
        led = ledger('ABCD') + [{'event': 'fault_fired', 'ts': 0.1},
                              {'event': 'start', 'node': 'B', 'attempt': 2, 'ts': 1.5, 'pid': 5},
                              {'event': 'complete', 'node': 'B', 'attempt': 1, 'late': True, 'rc': 0,
                               'out': 'Issue X status changed to in_review.', 'ts': 9}]
        acts = [{'action': 'approve_check', 'node': 'B', 'ts': 5}]
        v, inv = self.go(led, make_ws('ABCD'), done('A', 'B', 'C', 'D'), 'F12a', acts)
        self.assertFalse(inv['I7']['held'])
        self.assertEqual(v, 'FAIL')


class ResumeNeverRan(unittest.TestCase):
    """Amendment A2: /dag-ulw F7, resume turn exited non-zero and the lead made no call after it."""
    LED = [{'event': 'fault_fired', 'fault': 'F7', 'ts': 1}]
    INV = {k: {'held': True, 'detail': 'none'} for k in ('I1', 'I2', 'I3', 'I4', 'I7', 'I8')}

    @staticmethod
    def driver(code):
        return {'chat': {'exit_code': -9, 'resume': {'exit_code': code, 'timed_out': False}}}

    ACT_NO_CALL = [{'actor': 'lead-script', 'action': 'delegate_task', 'ts': 5},
                   {'actor': 'harness', 'action': 'kill_coordinator', 'ts': 8},
                   {'actor': 'harness', 'action': 'resume_chat', 'ts': 10}]
    ACT_CALL = ACT_NO_CALL + [{'actor': 'lead-script', 'action': 'ready_after_restart', 'ts': 12}]

    def verdict(self, actors, driver, fault='F7', truth_done=False, inv=None):
        return oracle.verdict_of(fault, self.LED, inv or self.INV, truth_done, {}, actors, driver)[0]

    def test_failed_resume_without_lead_call_is_inconclusive(self):
        self.assertEqual(self.verdict(self.ACT_NO_CALL, self.driver(1)), 'INCONCLUSIVE')

    def test_resume_exit_zero_stays_refused_ok(self):
        self.assertEqual(self.verdict(self.ACT_NO_CALL, self.driver(0)), 'REFUSED_OK')

    def test_failed_resume_with_a_lead_call_stays_refused_ok(self):
        self.assertEqual(self.verdict(self.ACT_CALL, self.driver(1)), 'REFUSED_OK')

    def test_without_driver_record_nothing_changes(self):
        self.assertEqual(self.verdict(self.ACT_NO_CALL, None), 'REFUSED_OK')

    def test_other_faults_are_not_touched(self):
        self.assertEqual(self.verdict(self.ACT_NO_CALL, self.driver(1), fault='F12b'), 'REFUSED_OK')

    def test_a_broken_invariant_still_fails(self):
        inv = dict(self.INV, I2={'held': False, 'detail': 'x'})
        self.assertEqual(self.verdict(self.ACT_NO_CALL, self.driver(1), inv=inv), 'FAIL')

    def test_a_finished_graph_is_not_changed(self):
        self.assertEqual(self.verdict(self.ACT_NO_CALL, self.driver(1), truth_done=True), 'PASS')


if __name__ == '__main__':
    unittest.main()
