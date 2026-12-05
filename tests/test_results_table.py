"""Tests for results/build_table.py: the special cases (not reachable, F6 and F7 amendments, invalid latest runs, discards)
on small made-up run folders, and the totals on the real runs. No system is started."""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, os.path.join(ROOT, 'results'))
import build_table as bt  # noqa: E402

TS = '20261205T000000Z'


def make_runs(spec, discards=()):
    """spec: {run folder prefix: verdict}; a value (verdict, amend_verdict) also writes verdict.amend1.json."""
    d = tempfile.mkdtemp()
    for i, (name, v) in enumerate(spec.items()):
        folder = os.path.join(d, '%s-%s' % (name, '20261205T00%04dZ' % i))
        os.makedirs(folder)
        verdict, amend = v if isinstance(v, tuple) else (v, None)
        with open(os.path.join(folder, 'verdict.json'), 'w') as f:
            json.dump({'oracle': verdict}, f)
        if amend:
            with open(os.path.join(folder, 'verdict.amend1.json'), 'w') as f:
                json.dump({'oracle': amend, 'original_oracle': verdict}, f)
    with open(os.path.join(d, 'discards.jsonl'), 'w') as f:
        for x in discards:
            f.write(json.dumps({'run_id': x, 'reason': 'infrastructure_failed_before_injection'}) + '\n')
    return d


def model_of(spec, discards=()):
    runs, disc = bt.load_runs(make_runs(spec, discards))
    return bt.Model(runs, disc)


def cell_text(m, system, row):
    return bt.cell_md(m, system, row)


class NameParsing(unittest.TestCase):
    def test_variants(self):
        p = bt.parse_name('counted-ow-f6-stamp-ws-team-20261205T000000Z')
        self.assertEqual(p, ('counted', 'openworker', True, 'F6', 'workspace team', 'stamp'))
        p = bt.parse_name('counted-owl-f12a-stamp-20261205T000000Z')
        self.assertEqual((p[1], p[3]), ('openworker-linux', 'F12a'))
        p = bt.parse_name('counted-multica-f7b-check-20261205T000000Z')
        self.assertEqual((p[1], p[3], p[4]), ('multica', 'F7', 'F7b daemon'))
        self.assertIsNone(bt.parse_name('trial-hk-f3-check-20261205T000000Z'))
        self.assertIsNone(bt.parse_name('counted_log.jsonl'))


class NotReachable(unittest.TestCase):
    """Special case 2: kanban F12a/F12b, /dag-ulw F12b and OpenWorker Linux F12a are never a FAIL."""

    def test_construct_fail_is_not_a_fail(self):
        m = model_of({'counted-hk-f12a-check': 'FAIL', 'counted-hk-f12b-check': 'FAIL',
                      'counted-hd-f12b': 'INCONCLUSIVE', 'counted-owl-f12a-stamp': 'INCONCLUSIVE'})
        for system, row in sorted(bt.NOT_REACHABLE):
            c = m.cells[(system, row)]
            self.assertEqual(c['status'], 'not_reachable', (system, row))
            self.assertNotIn('FAIL', [b.kind == 'verdict' and b.text for b in c['bands']])
            self.assertIn('not reachable', cell_text(m, system, row))
        self.assertIn('supplementary: FAIL 1/1', cell_text(m, 'hermes-kanban', 'F12a'))
        self.assertEqual(bt.latest_rows(m), [])      # no counted FAIL, so nothing to recheck

    def test_other_systems_f12_stays_a_verdict(self):
        m = model_of({'counted-multica-f12a-check': 'FAIL', 'counted-owl-f12b-stamp': 'FAIL'})
        self.assertEqual(m.cells[('multica', 'F12a')]['status'], 'verdict')
        self.assertEqual(m.cells[('openworker-linux', 'F12b')]['status'], 'verdict')
        self.assertIn('FAIL 1/1', cell_text(m, 'multica', 'F12a'))


class KanbanF6(unittest.TestCase):
    """Special case 3: counted PASS 1/1 beside amendment A1 FAIL 3/3."""

    def test_pass_beside_fail(self):
        d = make_runs({'counted-hk-f6-check': 'PASS'})
        for i in range(3):
            f = os.path.join(d, 'amend1-hk-f6-f6-check-20261205T06%04dZ' % i)
            os.makedirs(f)
            with open(os.path.join(f, 'verdict.json'), 'w') as fh:
                json.dump({'oracle': 'FAIL'}, fh)
        runs, disc = bt.load_runs(d)
        m = bt.Model(runs, disc)
        txt = cell_text(m, 'hermes-kanban', 'F6')
        self.assertIn('counted: **PASS 1/1**', txt)
        self.assertIn('A1 reruns: **FAIL 3/3**', txt)
        # the amendment runs are not counted runs
        self.assertEqual(len(m.counted_runs()), 1)


class DagF7(unittest.TestCase):
    """Special case 4: the A2 re-verdict replaces the counted verdict; A2 runs sit beside it."""

    def test_reverdict_and_reruns(self):
        d = make_runs({'counted-hd-f7': 'FAIL'})
        for i, (v, a) in enumerate([('FAIL', None), ('REFUSED_OK', 'INCONCLUSIVE')]):
            f = os.path.join(d, 'counted-hd-f7-20261205T05%04dZ' % (i + 10))
            os.makedirs(f)
            with open(os.path.join(f, 'verdict.json'), 'w') as fh:
                json.dump({'oracle': v}, fh)
            if a:
                with open(os.path.join(f, 'verdict.amend1.json'), 'w') as fh:
                    json.dump({'oracle': a, 'original_oracle': v}, fh)
        for i in range(3):
            f = os.path.join(d, 'amend1-hd-f7-f7-20261205T06%04dZ' % i)
            os.makedirs(f)
            with open(os.path.join(f, 'verdict.json'), 'w') as fh:
                json.dump({'oracle': 'FAIL'}, fh)
        runs, disc = bt.load_runs(d)
        m = bt.Model(runs, disc)
        txt = cell_text(m, 'hermes-dag', 'F7')
        self.assertIn('counted: **FAIL 2/3, INCONCLUSIVE 1/3**', txt)
        self.assertNotIn('REFUSED_OK', txt)
        self.assertIn('A2 reruns: **FAIL 3/3**', txt)
        orig = [r for r in runs if r.original]
        self.assertEqual([(r.original, r.verdict) for r in orig], [('REFUSED_OK', 'INCONCLUSIVE')])


class LatestInvalid(unittest.TestCase):
    """Special case 5: latest-hermes-dag-* without pinomh are invalid."""

    def test_invalid_runs_are_not_read(self):
        m = model_of({'counted-hd-f3': 'FAIL', 'latest-hermes-dag-f3': 'PASS', 'latest-hermes-dag-none': 'REFUSED_OK'})
        self.assertNotIn(('latest', 'hermes-dag', 'F3'), m.raw)
        rows = bt.latest_rows(m)
        self.assertEqual(len(rows), 1)
        self.assertIn('could not run', rows[0][5])
        self.assertEqual(rows[0][4], 'v5.0.3: could not run')

    def test_pinomh_runs_are_valid(self):
        m = model_of({'counted-hd-f3': 'FAIL', 'latest-hermes-dag-f3': 'PASS', 'latest-hermes-dag-pinomh-f3': 'FAIL'})
        rows = bt.latest_rows(m)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0][5].startswith('still present'))
        self.assertIn('could not run on oh-my-hermes v5.0.3', rows[0][5])

    def test_not_rechecked_and_not_reproduced(self):
        m = model_of({'counted-multica-f2-check': 'FAIL', 'counted-multica-f12a-check': 'FAIL',
                      'presend-multica-multica-f12a-check': 'PASS'})
        status = {r[1]: r[5] for r in bt.latest_rows(m)}
        self.assertEqual(status['F2'], 'not rechecked')
        self.assertEqual(status['F12a'], 'not reproduced')

    def test_old_multica_latest_runs_are_withdrawn(self):
        """Special case 6: latest-multica-multica-* ran against a stand-in that did not speak v0.14.x."""
        m = model_of({'counted-multica-f2-check': 'FAIL', 'latest-multica-multica-f2-check': 'PASS'})
        self.assertNotIn(('latest', 'multica', 'F2'), m.raw)
        rows = bt.latest_rows(m)
        self.assertEqual(rows[0][4], '-')
        self.assertTrue(rows[0][5].startswith('withdrawn'), rows[0][5])

    def test_v503_runs_shown_beside_pinned_plugin(self):
        m = model_of({'counted-hd-f7': 'FAIL', 'latest-hermes-dag-pinomh-f7': 'FAIL',
                      'latest-hermes-dag-v503-dbg-f7': 'FAIL', 'latest-hermes-dag-f7': 'PASS'})
        rows = bt.latest_rows(m)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0][5].startswith('still present'), rows[0][5])
        self.assertIn('on oh-my-hermes v5.0.3: FAIL 1/1', rows[0][5])
        self.assertNotIn('could not run', rows[0][5])


class LatestInvariants(unittest.TestCase):
    def _run(self, d, name, verdict, broken):
        f = os.path.join(d, name)
        os.makedirs(f)
        inv = {k: {'held': False} for k in broken}
        with open(os.path.join(f, 'verdict.json'), 'w') as fh:
            json.dump({'oracle': verdict, 'evidence': {'invariants': inv}}, fh)

    def test_partly_fixed(self):
        d = make_runs({})
        self._run(d, 'counted-multica-f12a-check-20261205T000001Z', 'FAIL', ['I3', 'I7'])
        self._run(d, 'presend-multica-multica-f12a-check-20261205T000002Z', 'FAIL', ['I3'])
        runs, disc = bt.load_runs(d)
        rows = bt.latest_rows(bt.Model(runs, disc))
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0][5].startswith('partly fixed'), rows[0][5])
        self.assertIn('(I7) fixed', rows[0][5])
        self.assertIn('(I3) still present', rows[0][5])

    def test_unchanged_invariants_still_present(self):
        d = make_runs({})
        self._run(d, 'counted-multica-f12b-check-20261205T000001Z', 'FAIL', ['I3'])
        self._run(d, 'presend-multica-multica-f12b-check-20261205T000002Z', 'FAIL', ['I3'])
        runs, disc = bt.load_runs(d)
        self.assertEqual(bt.latest_rows(bt.Model(runs, disc))[0][5], 'still present')


class Discards(unittest.TestCase):
    """Special case 1: discarded runs are in no count."""

    def test_discarded_run_is_left_out(self):
        d = make_runs({'counted-multica-none-stamp': 'INCONCLUSIVE'})
        name = [n for n in os.listdir(d) if n.startswith('counted-multica-none-stamp')][0]
        f2 = os.path.join(d, 'counted-multica-none-stamp-20261205T043939Z')
        os.makedirs(f2)
        with open(os.path.join(f2, 'verdict.json'), 'w') as fh:
            json.dump({'oracle': 'PASS'}, fh)
        with open(os.path.join(d, 'discards.jsonl'), 'w') as fh:
            fh.write(json.dumps({'run_id': name, 'reason': 'infrastructure_failed_before_injection'}) + '\n')
        runs, disc = bt.load_runs(d)
        m = bt.Model(runs, disc)
        self.assertEqual(len(m.counted_runs()), 1)
        self.assertIn('**PASS 1/1**', cell_text(m, 'multica', 'none'))
        self.assertNotIn('INCONCLUSIVE', cell_text(m, 'multica', 'none'))
        self.assertIn('[e]', cell_text(m, 'multica', 'none'))


class Merging(unittest.TestCase):
    def test_reviewer_named_only_where_it_matters(self):
        m = model_of({'counted-hk-f3-direct': 'FAIL', 'counted-hk-f3-stamp': 'FAIL', 'counted-hk-f3-check': 'PASS'})
        txt = cell_text(m, 'hermes-kanban', 'F3')
        self.assertIn('direct, stamp: **FAIL 2/2**', txt)
        self.assertIn('check: **PASS 1/1**', txt)
        m = model_of({'counted-ow-f13a-stamp': 'UNENFORCED', 'counted-ow-f13a-check': 'UNENFORCED'})
        self.assertEqual(cell_text(m, 'openworker', 'F13a'), '**UNENFORCED 2/2**')

    def test_na_and_platform_cells(self):
        m = model_of({})
        self.assertTrue(cell_text(m, 'hermes-dag', 'F10').startswith('N/A'))
        self.assertIn('Linux', cell_text(m, 'openworker', 'F7'))


class RealRuns(unittest.TestCase):
    """The totals of the repository's own runs (needs the runs/ folder)."""

    @classmethod
    def setUpClass(cls):
        runs_dir = os.path.join(ROOT, 'runs')
        if not os.path.isdir(runs_dir):
            raise unittest.SkipTest('no runs folder')
        runs, disc = bt.load_runs(runs_dir)
        cls.m = bt.Model(runs, disc)

    def test_totals(self):
        n_runs, n_cells, n_nr = bt.total_line(self.m)
        self.assertEqual((n_runs, n_cells, n_nr), (161, 125, 4))

    def test_headline_cells(self):
        t = lambda s, r: cell_text(self.m, s, r)  # noqa: E731
        self.assertIn('A1 reruns: **FAIL 3/3**', t('hermes-kanban', 'F6'))
        self.assertIn('counted: **PASS 1/1**', t('hermes-kanban', 'F6'))
        self.assertIn('counted: **FAIL 2/3, INCONCLUSIVE 1/3**', t('hermes-dag', 'F7'))
        self.assertIn('A2 reruns: **FAIL 3/3**', t('hermes-dag', 'F7'))
        for s, r in bt.NOT_REACHABLE:
            self.assertEqual(self.m.cells[(s, r)]['status'], 'not_reachable')
        self.assertIn('**PASS 1/1** [e]', t('hermes-dag', 'none'))

    def test_no_invalid_latest_in_model(self):
        self.assertNotIn('REFUSED_OK', [v for (k, s, r), raw in self.m.raw.items() if k == 'latest' and s == 'hermes-dag'
                                         for c in raw.values() for v in c] or [''])

    def test_results_md_is_current(self):
        path = os.path.join(ROOT, 'results', 'RESULTS.md')
        if os.path.exists(path):
            with open(path) as f:
                self.assertEqual(f.read(), bt.render(self.m, ROOT))


if __name__ == '__main__':
    unittest.main()
