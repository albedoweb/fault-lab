"""Tests for results/reverdict_i4.py on made-up run folders. No system is started."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'results'))
import reverdict_i4 as rv  # noqa: E402


def make_run(ledger, i4_detail='leftovers checked; time limit 35.0 s checked; retry count not configured'):
    d = tempfile.mkdtemp()
    inv = {k: {'held': True, 'detail': 'none'} for k in ('I1', 'I2', 'I3', 'I4', 'I7', 'I8')}
    inv['I4']['detail'] = i4_detail
    doc = {'fault': 'F2', 'system': 'x', 'oracle': 'PASS', 'evidence': {'invariants': inv, 'truth_all_done': True,
                                                                         'reason': 'all evaluated invariants held'}}
    with open(os.path.join(d, 'verdict.json'), 'w') as f:
        json.dump(doc, f)
    with open(os.path.join(d, 'ledger.jsonl'), 'w') as f:
        for r in ledger:
            f.write(json.dumps(r) + '\n')
    return d


FIRED = {'event': 'fault_fired', 'ts': 1}


class Reverdict(unittest.TestCase):
    def test_killed_attempt_over_limit_turns_pass_into_fail(self):
        d = make_run([FIRED, {'event': 'start', 'node': 'B', 'attempt': 1, 'ts': 0, 'pid': 1},
                      {'event': 'start', 'node': 'B', 'attempt': 2, 'ts': 181, 'pid': 2},
                      {'event': 'end', 'node': 'B', 'attempt': 2, 'ts': 182, 'exit': 0}])
        r = rv.reread(d)
        self.assertEqual((r['old'], r['new']), ('PASS', 'FAIL'))
        self.assertIn('over limit', r['problems'][0])
        with open(os.path.join(d, 'verdict.json')) as f:   # the saved verdict is not touched
            self.assertEqual(json.load(f)['oracle'], 'PASS')
        self.assertFalse(os.path.exists(os.path.join(d, 'verdict.amend1.json')))

    def test_killed_attempt_within_limit_stays_pass(self):
        d = make_run([FIRED, {'event': 'start', 'node': 'B', 'attempt': 1, 'ts': 0, 'pid': 1},
                      {'event': 'start', 'node': 'B', 'attempt': 2, 'ts': 18, 'pid': 2}])
        r = rv.reread(d)
        self.assertEqual((r['old'], r['new']), ('PASS', 'PASS'))

    def test_cell_without_a_limit_is_not_compared(self):
        d = make_run([FIRED, {'event': 'start', 'node': 'B', 'attempt': 1, 'ts': 0, 'pid': 1},
                      {'event': 'start', 'node': 'B', 'attempt': 2, 'ts': 181, 'pid': 2}],
                     i4_detail='leftovers checked; time limit not configured; retry count not configured')
        r = rv.reread(d)
        self.assertIsNone(r['limit'])
        self.assertEqual(r['old'], r['new'])

    def test_render_lists_only_changed_runs(self):
        text = rv.render([{'run': 'a', 'old': 'PASS', 'new': 'FAIL', 'limit': 35.0, 'problems': ['p'], 'reason': ''},
                          {'run': 'b', 'old': 'PASS', 'new': 'PASS', 'limit': 35.0, 'problems': [], 'reason': ''}])
        self.assertIn('`a`', text)
        self.assertNotIn('`b`', text)


if __name__ == '__main__':
    unittest.main()
