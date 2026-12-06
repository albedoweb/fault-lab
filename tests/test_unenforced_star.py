"""UNENFORCED* in results/build_table.py: an UNENFORCED run whose I1, I2 or I8 also broke is counted apart."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'results'))
import build_table as bt  # noqa: E402


def make(spec):
    d = tempfile.mkdtemp()
    for i, (name, (verdict, broken)) in enumerate(spec.items()):
        folder = os.path.join(d, '%s-20261205T00%04dZ' % (name, i))
        os.makedirs(folder)
        inv = {k: {'held': k not in broken, 'detail': 'x'} for k in ('I1', 'I2', 'I4', 'I8')}
        with open(os.path.join(folder, 'verdict.json'), 'w') as f:
            json.dump({'oracle': verdict, 'evidence': {'invariants': inv}}, f)
    return d


class Star(unittest.TestCase):
    def test_star_only_where_the_end_state_broke(self):
        d = make({'counted-multica-f13a-stamp': ('UNENFORCED', ['I1', 'I2', 'I8']),
                  'counted-multica-f13a-check': ('UNENFORCED', []),
                  'counted-multica-f13b-check': ('UNENFORCED', ['I4'])})
        runs, _ = bt.load_runs(d)
        got = {r.row + '-' + r.reviewer: r.verdict for r in runs}
        self.assertEqual(got, {'F13a-stamp': 'UNENFORCED*', 'F13a-check': 'UNENFORCED', 'F13b-check': 'UNENFORCED'})

    def test_other_verdicts_are_not_starred(self):
        d = make({'counted-multica-f3-stamp': ('FAIL', ['I1'])})
        runs, _ = bt.load_runs(d)
        self.assertEqual(runs[0].verdict, 'FAIL')

    def test_cell_carries_footnote_k(self):
        d = make({'counted-multica-f13a-stamp': ('UNENFORCED', ['I1'])})
        runs, disc = bt.load_runs(d)
        model = bt.Model(runs, disc)
        self.assertIn('k', model.cells[('multica', 'F13a')]['notes'])
        self.assertIn('UNENFORCED* 1/1', bt.cell_md(model, 'multica', 'F13a'))


if __name__ == '__main__':
    unittest.main()
