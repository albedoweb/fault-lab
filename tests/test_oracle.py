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


if __name__ == '__main__':
    unittest.main()
