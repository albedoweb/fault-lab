"""Tests for records/build.py and records/compare.py: published totals, every run folder converted, the same words as
results/build_table.py, private records left out, nothing pooled. No system is started."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, ROOT)
from records import build, compare  # noqa: E402

bt = build.bt
RUNS = os.path.join(ROOT, 'runs')


def make_run(root, name, verdict='PASS', visibility=None, version='v1.0.0', fault='F1', variant='check',
             round_no=None):
    folder = os.path.join(root, name)
    os.makedirs(folder)
    rj = {'system': 'hermes-kanban', 'fault': fault, 'variant': variant, 'label': name.rsplit('-', 3)[0],
          'started_utc': '2026-12-20T00:00:00+00:00', 'platform': 'macos',
          'versions': {'hermes_version': 'Hermes Agent %s (x)' % version, 'hermes_commit': 'abc'}}
    if visibility:
        rj['visibility'] = visibility
    if round_no:
        rj['round'] = round_no
    with open(os.path.join(folder, 'run.json'), 'w') as f:
        json.dump(rj, f)
    with open(os.path.join(folder, 'verdict.json'), 'w') as f:
        json.dump({'oracle': verdict}, f)


def rec(verdict, version, cls='counted', option='', broken=(), fault='F1'):
    return {'system': 's', 'version': version, 'class': cls, 'verdict': verdict, 'fault': fault, 'reviewer': None,
            'option': option, 'platform': 'macos', 'construct': False, 'params': {}, 'invariants_failed': list(broken)}


class RoundOne(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records, cls.skipped = build.convert(RUNS, 1)
        cls.every = build.convert(RUNS)[0]

    def test_published_totals(self):
        self.assertEqual(build.totals(self.records), {
            'runs': 161, 'cells': 125, 'not_reachable': 4,
            'verdicts': {'FAIL': 43, 'INCONCLUSIVE': 1, 'UNENFORCED*': 8, 'UNENFORCED': 16, 'REFUSED_OK': 15,
                         'ENFORCED': 5, 'PASS': 69}})

    def test_every_run_folder_is_converted(self):
        folders = [n for n in os.listdir(RUNS) if os.path.isdir(os.path.join(RUNS, n))]
        self.assertEqual(self.skipped, [])
        self.assertEqual(sorted(r['run_id'] for r in self.every), sorted(folders))

    def test_same_words_as_build_table(self):
        by_id = {r['run_id']: r for r in self.every}
        for run in bt.load_runs(RUNS)[0]:
            r = by_id[run.run_id]
            self.assertEqual(r['verdict'], run.verdict, run.run_id)
            self.assertEqual(r['reviewer'] or '', run.reviewer, run.run_id)
            option = r['option']
            if run.system == 'multica' and r['fault'] in ('F7a', 'F7b'):
                self.assertTrue(run.option.startswith(r['fault']), run.run_id)
            else:
                self.assertEqual(option, run.option, run.run_id)

    def test_committed_file_is_current_and_public(self):
        with open(os.path.join(ROOT, 'records', 'round1.jsonl')) as f:
            self.assertEqual(f.read(), build.dumps(build.public_only(self.records)))
        self.assertEqual(build.dumps(self.records), build.dumps(build.convert(RUNS, 1)[0]))

    def test_null_values_have_a_reason(self):
        for r in self.records:
            for k in ('version', 'reviewer', 'platform', 'date_utc', 'harness_commit'):
                if r[k] is None:
                    self.assertIn(k, r['null_reasons'], r['run_id'])
            for k, v in r['commits'].items():
                if v is None:
                    self.assertIn('commits.' + k, r['null_reasons'], r['run_id'])


class Published(unittest.TestCase):
    def test_list_publishes_only_what_it_names_and_never_security(self):
        rs = [{'run_id': 'a', 'fault': 'F1', 'visibility': 'private'}, {'run_id': 'b', 'fault': 'F2', 'visibility': 'private'}]
        self.assertEqual([r['run_id'] for r in build.public_only(build.publish(rs, {'a'}))], ['a'])
        for f in ('F13a', 'F14', 'F20', 'F25'):
            with self.assertRaises(SystemExit):
                build.publish([{'run_id': 'c', 'fault': f, 'visibility': 'private'}], {'c'})


class Private(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.runs = os.path.join(self.tmp, 'runs')
        make_run(self.runs, 'counted-hk-f1-check-20261220T000001Z', visibility='public')
        make_run(self.runs, 'counted-hk-f1-check-20261220T000002Z', visibility='private')
        make_run(self.runs, 'counted-hk-f1-check-20261220T000003Z', visibility='Public ')  # unknown word
        make_run(self.runs, 'counted-hk-f1-check-20261220T000004Z')

    def ids(self, *args):
        out = os.path.join(self.tmp, 'out.jsonl')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(build.main(['--runs', self.runs, '--out', out] + list(args)), 0)
        return [r['run_id'][-2] for r in compare.load([out])]

    def test_private_left_out_by_default(self):
        self.assertEqual(self.ids(), ['1', '4'])

    def test_later_round_needs_an_explicit_public(self):
        make_run(self.runs, 'trial-pc-hk-f1-check-20261220T000007Z', round_no=2)
        make_run(self.runs, 'trial-pc-hk-f1-check-20261220T000008Z', visibility='public', round_no=2)
        self.assertEqual(self.ids('--round', '2'), ['8'])
        self.assertEqual(self.ids(), ['1', '4'])

    def test_private_list_and_include(self):
        listing = os.path.join(self.tmp, 'private.txt')
        with open(listing, 'w') as f:
            f.write('counted-hk-f1-check-20261220T000001Z\n')
        self.assertEqual(self.ids('--private-list', listing), ['4'])
        self.assertEqual(self.ids('--include-private'), ['1', '2', '3', '4'])

    def test_private_never_written_into_the_repository(self):
        quiet = contextlib.redirect_stderr(io.StringIO())
        with quiet, self.assertRaises(SystemExit):
            build.main(['--runs', self.runs, '--include-private'])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            build.main(['--runs', self.runs, '--include-private', '--out', os.path.join(ROOT, 'records', 'x.jsonl')])

    def test_unknown_label_is_listed_not_guessed(self):
        make_run(self.runs, 'mystery-hk-f1-check-20261220T000005Z')
        _, skipped = build.convert(self.runs)
        self.assertEqual([n for n, _ in skipped], ['mystery-hk-f1-check-20261220T000005Z'])


class RoundTwo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = build.convert(RUNS, 2)[0]

    def test_labels_are_trials_of_round_two(self):
        prefixes = ('r2-mul-pinned-', 'trial-pm-', 'trial-pc-')
        for prefix in prefixes:
            mine = [r for r in self.records if r['run_id'].startswith(prefix)]
            self.assertTrue(mine, prefix)
            self.assertLessEqual({r['class'] for r in mine}, {'trial', 'supplementary'}, prefix)
        self.assertFalse([r for r in build.convert(RUNS, 1)[0] if r['run_id'].startswith(prefixes)])

    def test_round_two_runs_record_oracle_version_and_visibility(self):
        for r in self.records:
            with open(os.path.join(RUNS, r['run_id'], 'run.json')) as f:
                rj = json.load(f)
            self.assertTrue(rj.get('oracle_version'), r['run_id'])
            self.assertIn(rj.get('visibility'), ('private', 'public'), r['run_id'])

    def test_cli_resume_variant_is_supplementary(self):
        cli = [r for r in self.records if r['system'] == 'puppetmaster' and r['run_id'].startswith('trial-pm-puppetmaster-f7-cli')]
        self.assertTrue(cli)
        self.assertEqual({r['class'] for r in cli}, {'supplementary'})


    def test_counted_cells_of_one_fault_are_not_pooled(self):
        """Every registered round-2 cell (its label) has its own (system, fault, reviewer, option, params)."""
        keys = {}
        for r in self.records:
            if r['run_id'].startswith('counted-r2.'):
                k = (r['system'], r['fault'], r['reviewer'], r['option'], json.dumps(r['params'], sort_keys=True))
                keys.setdefault(k, set()).add(r['label'])
        self.assertTrue(keys)
        self.assertEqual([v for v in keys.values() if len(v) > 1], [])


class Compare(unittest.TestCase):
    def rows(self, records, versions=('v1', 'v2'), **kw):
        return compare.table(records, 's', list(versions) if versions else None, **kw)[1]

    def test_change_is_marked(self):
        (_, _, change), = self.rows([rec('FAIL', 'v1'), rec('PASS', 'v2')])
        self.assertEqual(change, '**FAIL -> PASS**')

    def test_classes_are_counted_apart_and_named(self):
        (_, cells, change), = self.rows([rec('FAIL', 'v1'), rec('PASS', 'v2', 'supplementary')])
        self.assertEqual(change, '**FAIL -> PASS** [counted vs supplementary]')
        self.assertEqual(compare.entry_text({'counted': [rec('PASS', 'v1')], 'amendment': [rec('FAIL', 'v1')]}),
                         'counted: PASS 1/1; amendment: FAIL 1/1')

    def test_variants_are_not_pooled_and_no_data_shows(self):
        rows = self.rows([rec('FAIL', 'v1'), rec('PASS', 'v2', option='other')])
        self.assertEqual([c for _, _, c in rows], ['no data', 'no data'])
        self.assertIn('| no data |', compare.render('s', ['v1', 'v2'], rows))

    def test_discarded_and_trials(self):
        records = [rec('PASS', 'v1'), rec('FAIL', 'v1', 'discarded'), rec('FAIL', 'v1', 'trial'), rec('PASS', 'v2')]
        (_, cells, change), = self.rows(records)
        self.assertEqual((compare.entry_text(cells['v1']), change), ('counted: PASS 1/1', 'same'))
        (_, cells, _), = self.rows(records, trials=True)
        self.assertIn('trial: FAIL 1/1', compare.entry_text(cells['v1']))

    def test_fixed_invariant_under_the_same_word(self):
        (_, _, change), = self.rows([rec('FAIL', 'v1', broken=('I3', 'I7')), rec('FAIL', 'v2', broken=('I3',))])
        self.assertEqual(change, '**FAIL, no longer broken: I7**')

    def test_round_one_example(self):
        records = compare.load([os.path.join(ROOT, 'records', 'round1.jsonl')])
        _, rows = compare.table(records, 'multica', ['v0.11.1', 'v0.14.1'])
        changes = {k[0]: c for k, _, c in rows if k[1] == 'check' and not k[2]}
        self.assertIn('no longer broken: I7', changes['F7b'])
        self.assertEqual(changes['F3'], 'no data')


if __name__ == '__main__':
    unittest.main()
