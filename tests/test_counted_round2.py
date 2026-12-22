import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import counted_round2 as r2  # noqa: E402
import faults  # noqa: E402
import run_cell  # noqa: E402

PREREG = os.path.join(REPO, 'prereg', 'round2')


def read(name):
    with open(os.path.join(PREREG, name)) as f:
        return f.read()


class Plan(unittest.TestCase):
    def setUp(self):
        self.plan = r2.build_plan()
        self.seen = r2.load_json('seen.json')

    def test_cells_md_is_the_plan_the_runner_uses(self):
        self.assertEqual(read('cells.md'), r2.cells_markdown(self.plan))

    def test_the_totals_in_the_prereg_are_the_plan(self):
        runs = sum(c['runs'] for c in self.plan)
        hours = sum(t['seconds'] for t in r2.totals(self.plan, self.seen).values()) / 3600
        self.assertIn('**%d cells, %d runs, about %.1f hours**' % (len(self.plan), runs, hours), read('PREREG.md'))

    def test_every_quote_in_the_prereg_is_a_checked_claim(self):
        flat = lambda t: ' '.join(t.replace('**', '').split())
        quotes = [flat(c['quote']) for c in r2.load_json('claims.json')['claims'].values()]
        text = read('PREREG.md')
        section = text[text.index('### Shared workspace'):text.index('## 4.')] + text[text.index('## 6.'):text.index('## 7.')]
        found = re.findall(r'"([^"]{12,})"', re.sub(r'`[^`]*`', lambda m: '' if '"' in m.group() else m.group(), flat(section))) + re.findall(r'`((?:const |cwd = |requested = )[^`]+)`', section)
        self.assertGreater(len(found), 8)
        for q in found:
            if q in ('No claim found', 'no claim found'):
                continue
            self.assertTrue(any(flat(q).rstrip('.') in x for x in quotes), q)

    def test_every_main_cell_runs_three_times_and_the_rest_as_registered(self):
        want = {'main': 3, 'option': 3, 'baseline': 1, 'supplementary': 1}
        for c in self.plan:
            self.assertEqual(c['runs'], want[c['role']], c['id'])

    def test_one_main_cell_per_fault_and_system(self):
        keys = [(c['system'], c['fault']) for c in self.plan if c['role'] == 'main']
        self.assertEqual(len(keys), len(set(keys)))
        for system, faults_of, na in (('puppetmaster', faults.ORDER_PM, {'F5b'}), ('paperclip', faults.ORDER_PC, set())):
            self.assertEqual({f for s, f in keys if s == system}, set(faults_of) - na, system)

    def test_labels_are_unique_and_mark_round_two(self):
        labels = [c['label'] for c in self.plan]
        self.assertEqual(len(labels), len(set(labels)))
        for a in labels:
            self.assertTrue(a.startswith('counted-r2.'))
            self.assertEqual(run_cell.round_of(a), 2)

    def test_runs_done_counts_by_the_recorded_label(self):
        repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, repo)
        for name, label in (('counted-r2.pm.f18.key-x-1', 'counted-r2.pm.f18.key'),
                            ('counted-r2.pm.f18.key-retry-x-2', 'counted-r2.pm.f18.key-retry')):
            os.makedirs(os.path.join(repo, 'runs', name))
            with open(os.path.join(repo, 'runs', name, 'run.json'), 'w') as f:
                json.dump({'label': label}, f)
        self.assertEqual(r2.runs_done(repo, {'label': 'counted-r2.pm.f18.key'}), ['counted-r2.pm.f18.key-x-1'])

    def test_every_cell_builds_and_has_an_estimate(self):
        for c in self.plan:
            self.assertIsNotNone(r2.estimate(c, self.seen), c['id'])
            if c['system'] in ('puppetmaster', 'paperclip'):
                faults.build(c['fault'], c['system'], c['variant'] or None)

    def test_cited_claims_exist_and_every_claim_is_cited(self):
        claims = r2.load_json('claims.json')
        known = set(claims['claims']) | set(claims['none_found'])
        cited = {x for c in self.plan for x in c['claims']}
        self.assertEqual(cited - known, set())
        self.assertEqual(known - cited, set())

    def test_seen_runs_exist(self):
        for rows in self.seen.values():
            for r in rows:
                self.assertTrue(os.path.exists(os.path.join(REPO, 'runs', r['run'], r['file'])), r['run'])

    def test_pins_match_the_adapters(self):
        pins = r2.load_json('pins.json')
        sys.path.insert(0, os.path.join(REPO, 'adapters', 'paperclip'))
        import run_pc
        pc = run_pc.load_adapter()
        self.assertEqual((pins['paperclip']['version'], pins['paperclip']['commit'], pins['paperclip']['integrity']),
                         (pc.VERSION, pc.COMMIT, pc.INTEGRITY))
        self.assertEqual(pins['reruns']['multica']['commit'], r2.MULTICA_COMMIT)

    def test_dry_run_lists_every_run(self):
        out = r2.dry_run(self.plan, self.seen)
        self.assertEqual(len(re.findall(r'\brun \d+/\d+\b', out)), sum(c['runs'] for c in self.plan))


class OperatorFlags(unittest.TestCase):
    def test_the_first_sight_of_each_level_is_logged_once(self):
        sys.path.insert(0, os.path.join(REPO, 'adapters', 'paperclip'))
        import run_pc
        ad = run_pc.load_adapter().Paperclip.__new__(run_pc.load_adapter().Paperclip)
        lines, level = [], ['ok']
        ad.append = lines.append
        ad.api = lambda *a: {'outputSilence': {'level': level[0], 'suspicionThresholdMs': 300000,
                                               'criticalThresholdMs': 900000}}
        seen, runs = set(), {'B': [{'id': 'r', 'status': 'running'}], 'A': [{'id': 'q', 'status': 'succeeded'}]}
        for lv in ('ok', 'suspicious', 'suspicious', 'critical'):
            level[0] = lv
            ad.note_flags(runs, seen)
        self.assertEqual([(x['node'], x['flag'], x['threshold_s']) for x in lines],
                         [('B', 'suspicious', 300.0), ('B', 'critical', 900.0)])


class Sanitize(unittest.TestCase):
    def test_home_login_and_host_are_replaced(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        with open(os.path.join(d, 'run.json'), 'w') as f:
            f.write('/h/someone/x owner someone on box.local')
        r2.sanitize_folder(d, '/h/someone', 'someone', 'box.local')
        with open(os.path.join(d, 'run.json')) as f:
            self.assertEqual(f.read(), '~/x owner USER on HOST')


class Refusals(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo)
        for a in (['init', '-q'], ['-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-q',
                                   '--allow-empty', '-m', 'x']):
            subprocess.run(['git', '-C', self.repo] + a, check=True)

    def why(self, **kw):
        args = dict(test_cmd=['true'], busy=lambda p: False, load=1.0)
        args.update(kw)
        return ' | '.join(r2.preflight(self.repo, self.repo, ['paperclip'], **args))

    def test_no_tag_load_ports_and_dirty_tree_are_refused(self):
        self.assertIn('tag prereg-r2 does not exist', self.why())
        self.assertIn('load', self.why(load=25.0))
        self.assertIn('port(s) taken: 18310', self.why(busy=lambda p: p == 18310))
        with open(os.path.join(self.repo, 'x'), 'w') as f:
            f.write('x')
        self.assertIn('not clean', self.why())

    def test_wrong_version_is_refused(self):
        self.assertTrue(r2.check_versions(self.repo, ['paperclip', 'puppetmaster', 'multica']))

    def test_record_checks(self):
        cell = next(c for c in r2.build_plan() if c['id'] == 'pc.f3')
        pins = r2.load_json('pins.json')
        rec = {'counted': True, 'oracle': 'FAIL', 'versions': {'server_commit': pins['paperclip']['commit']}}
        self.assertEqual(r2.check_record(cell, rec, pins), [])
        self.assertTrue(r2.check_record(cell, dict(rec, versions={'server_commit': 'other'}), pins))
        self.assertTrue(r2.check_record(cell, dict(rec, oracle='INCONCLUSIVE'), pins))


if __name__ == '__main__':
    unittest.main()
