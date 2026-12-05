"""Tests for counted_runs.py: the plan, the refusal logic (dirty tree, missing tag, changes after the tag, failing
tests, missing scratch directory), the stop rules after a cell and the discard rule. No system is started: git runs in
temporary repositories and the cell runner is replaced by a fake."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, ROOT)
import counted_runs as cr  # noqa: E402
import faults  # noqa: E402

GIT_ID = ['-c', 'user.name=t', '-c', 'user.email=t@example.invalid']


def git(repo, *a):
    return subprocess.run(['git', '-C', repo] + list(GIT_ID) + list(a), capture_output=True, text=True)


def make_repo():
    d = tempfile.mkdtemp()
    git(d, 'init', '-q', '-b', 'main')
    with open(os.path.join(d, 'a.txt'), 'w') as f:
        f.write('a\n')
    git(d, 'add', 'a.txt')
    git(d, 'commit', '-q', '-m', 'one')
    return d


def write(repo, rel, text='x\n'):
    p = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w') as f:
        f.write(text)


def commit_all(repo, msg):
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', msg)


class PlanTests(unittest.TestCase):
    def test_every_cell_builds(self):
        """Every planned cell must be buildable by the fault table (a regression once broke F13/F14 on Multica)."""
        for c in cr.build_plan():
            s, f = c['system'], c['fault']
            if s == 'multica':
                faults.build(f)
            elif s == 'hermes-kanban':
                faults.build(f, 'hermes-kanban')
            elif s == 'hermes-dag':
                faults.build(f, 'hermes-dag', c['hd_variant'])
            else:
                ow = c['ow']
                faults.build(f, 'openworker', lead=c['reviewer'], workspace=ow.get('workspace', 'omitted'),
                             approvals=ow.get('approvals', 'always'), scope_tool=ow.get('scope_tool', 'callback'),
                             platform=ow.get('platform', 'macos'), recovery=ow.get('recovery', 'docs'))

    def test_cell_ids_unique_and_labels_counted(self):
        plan = cr.build_plan()
        self.assertEqual(len(plan), len({c['id'] for c in plan}))
        for c in plan:
            self.assertEqual(c['argv'][c['argv'].index('--label') + 1].split('-')[0], 'counted')

    def test_systems_in_the_registered_order(self):
        seq = []
        for c in cr.build_plan():
            if not seq or seq[-1] != c['system']:
                seq.append(c['system'])
        self.assertEqual(seq, cr.SYSTEMS)

    def test_fault_order_inside_a_system(self):
        rank = {f: i for i, f in enumerate(cr.MASTER_ORDER)}
        for s in cr.SYSTEMS:
            ranks = [rank[c['fault']] for c in cr.build_plan() if c['system'] == s and not c['baseline']]
            self.assertEqual(ranks, sorted(ranks), s)

    def test_baseline_comes_first_in_each_system(self):
        for s in cr.SYSTEMS:
            cells = [c for c in cr.build_plan() if c['system'] == s]
            nb = sum(1 for c in cells if c['baseline'])
            self.assertTrue(all(c['baseline'] for c in cells[:nb]) and nb >= 1, s)

    def test_not_run_cells_are_not_in_the_plan(self):
        planned = {(c['system'], c['fault']) for c in cr.build_plan()}
        for k in cr.NOT_RUN:
            self.assertNotIn(k, planned)
        # and the OpenWorker cells that wait for the Linux run are exactly the ones faults.PENDING_OW names
        self.assertEqual({f for (s, f) in cr.NOT_RUN if s == 'openworker'}, set(faults.PENDING_OW))

    def test_timer_bound_cells_run_three_times_and_unreachable_ones_once(self):
        by = {c['id']: c for c in cr.build_plan()}
        self.assertEqual(by['multica:f2-check']['runs'], 3)
        self.assertEqual(by['multica:f7a-check']['runs'], 3)
        self.assertEqual(by['hermes-kanban:f5a-check']['runs'], 3)
        self.assertEqual(by['multica:f5a-check']['runs'], 1)
        self.assertEqual(by['hermes-kanban:f12a-check']['runs'], 1)
        self.assertEqual(by['hermes-dag:f12b']['runs'], 1)
        self.assertEqual(by['openworker:f10-stamp-always']['runs'], 3)

    def test_run_prefix_matches_what_the_adapters_name_their_runs(self):
        by = {c['id']: c for c in cr.build_plan()}
        self.assertEqual(cr.run_prefix(by['multica:f3-stamp']), 'counted-multica-f3-stamp-')
        self.assertEqual(cr.run_prefix(by['hermes-kanban:f13a-direct']), 'counted-hk-f13a-direct-')
        self.assertEqual(cr.run_prefix(by['hermes-dag:f9-replan']), 'counted-hd-f9-replan-')
        self.assertEqual(cr.run_prefix(by['openworker:f6-stamp-worktree']), 'counted-ow-f6-stamp-ws-worktree-')
        self.assertEqual(cr.run_prefix(by['openworker:f10-stamp-only']), 'counted-ow-f10-stamp-ap-only-')
        self.assertEqual(cr.run_prefix(by['openworker:f13a-stamp-firstparty']), 'counted-ow-f13a-stamp-fp-')


class CellsFileTests(unittest.TestCase):
    def test_cells_md_is_the_current_plan(self):
        with open(os.path.join(ROOT, 'prereg', 'cells.md')) as f:
            self.assertEqual(f.read(), cr.cells_markdown(), 'regenerate: python3 counted_runs.py --markdown > prereg/cells.md')

    def test_pins_file_matches_the_claims_pins(self):
        with open(os.path.join(ROOT, 'prereg', 'claims_verification.json')) as f:
            ver = json.load(f)
        pins = cr.load_pins()
        self.assertEqual(ver['systems']['multica']['pin']['commit'], pins['multica']['commit'])
        self.assertEqual(ver['systems']['hermes-kanban']['pin']['commit'], pins['hermes']['commit'])
        self.assertEqual(ver['systems']['hermes-dag']['pin']['commit'], pins['hermes_dag']['commit'])
        self.assertEqual(ver['systems']['openworker']['pin']['commit'], pins['openworker']['commit'])


class RefusalTests(unittest.TestCase):
    def test_unset_scratch_directory_is_refused(self):
        self.assertTrue(cr.check_lab({}))
        self.assertTrue(cr.check_lab({'FAULT_LAB': '/nonexistent-dir-for-test'}))
        self.assertEqual(cr.check_lab({'FAULT_LAB': tempfile.mkdtemp()}), [])

    def test_clean_tree_passes_dirty_tree_is_refused(self):
        d = make_repo()
        self.assertEqual(cr.check_clean(d), [])
        write(d, 'a.txt', 'changed\n')
        self.assertTrue(cr.check_clean(d))
        git(d, 'checkout', '--', 'a.txt')
        self.assertEqual(cr.check_clean(d), [])
        write(d, 'new.txt')           # untracked and not ignored counts
        self.assertTrue(cr.check_clean(d))

    def test_ignored_files_do_not_count(self):
        d = make_repo()
        write(d, '.gitignore', '__pycache__/\n')
        commit_all(d, 'ignore')
        write(d, '__pycache__/x.pyc')
        self.assertEqual(cr.check_clean(d), [])

    def test_runs_folder_is_exempt_only_between_cells(self):
        d = make_repo()
        write(d, 'runs/counted-x/run.json', '{}')
        self.assertTrue(cr.check_clean(d))
        self.assertEqual(cr.check_clean(d, ignore_prefix='runs/'), [])
        write(d, 'oracle/oracle.py', 'x = 1\n')
        self.assertTrue(cr.check_clean(d, ignore_prefix='runs/'))

    def test_modified_tracked_file_under_runs_is_exempt_as_first_line(self):
        # Regression: a first porcelain line ' M runs/x' used to lose its leading space (output stripped), so the path
        # read 'uns/x' and the runs/ exemption missed it.
        d = make_repo()
        write(d, 'runs/counted_log.jsonl', 'one\n')
        commit_all(d, 'journal')
        write(d, 'runs/counted_log.jsonl', 'one\ntwo\n')
        self.assertTrue(cr.check_clean(d))
        self.assertEqual(cr.check_clean(d, ignore_prefix='runs/'), [])
        write(d, 'a.txt', 'changed\n')
        self.assertTrue(cr.check_clean(d, ignore_prefix='runs/'))

    def test_missing_tag_is_refused(self):
        d = make_repo()
        self.assertIn('does not exist', cr.check_tag(d)[0])

    def test_head_at_the_tag_passes(self):
        d = make_repo()
        git(d, 'tag', cr.TAG)
        self.assertEqual(cr.check_tag(d), [])

    def test_changes_after_the_tag_only_in_amendments_and_runs_pass(self):
        d = make_repo()
        git(d, 'tag', cr.TAG)
        write(d, 'amendments.md', 'one\n')
        write(d, 'runs/counted-x/run.json', '{}')
        commit_all(d, 'results')
        self.assertEqual(cr.check_tag(d), [])

    def test_changed_oracle_after_the_tag_is_refused(self):
        d = make_repo()
        git(d, 'tag', cr.TAG)
        write(d, 'oracle/oracle.py', 'x = 2\n')
        commit_all(d, 'oracle changed')
        why = cr.check_tag(d)
        self.assertTrue(why and 'oracle/oracle.py' in why[0])

    def test_head_not_descending_from_the_tag_is_refused(self):
        d = make_repo()
        write(d, 'b.txt')
        commit_all(d, 'two')
        git(d, 'tag', cr.TAG)
        git(d, 'checkout', '-q', '-b', 'other', 'HEAD~1')
        write(d, 'c.txt')
        commit_all(d, 'side')
        self.assertIn('not the commit of tag', cr.check_tag(d)[0])

    def test_failing_tests_are_refused(self):
        d = make_repo()
        self.assertEqual(cr.check_tests(d, ['true']), [])
        self.assertTrue(cr.check_tests(d, [sys.executable, '-c', 'import sys; sys.exit(1)']))

    def test_preflight_collects_the_cheap_reasons_and_skips_the_tests(self):
        d = make_repo()
        write(d, 'dirty.txt')
        why = cr.preflight(d, {}, test_cmd=[sys.executable, '-c', 'raise SystemExit("tests must not run")'], skip_pins=True)
        text = ' | '.join(why)
        for part in ('FAULT_LAB', 'not clean', 'does not exist'):
            self.assertIn(part, text)
        self.assertNotIn('unit tests', text)

    def test_preflight_runs_the_tests_last_and_refuses_when_they_fail(self):
        d = make_repo()
        git(d, 'tag', cr.TAG)
        env = {'FAULT_LAB': tempfile.mkdtemp()}
        why = cr.preflight(d, env, test_cmd=[sys.executable, '-c', 'import sys; sys.exit(1)'], skip_pins=True)
        self.assertEqual(len(why), 1)
        self.assertIn('unit tests fail', why[0])

    def test_preflight_passes_when_everything_holds(self):
        d = make_repo()
        git(d, 'tag', cr.TAG)
        env = {'FAULT_LAB': tempfile.mkdtemp()}
        self.assertEqual(cr.preflight(d, env, test_cmd=['true'], skip_pins=True), [])

    def test_main_refuses_without_go_and_with_a_dirty_tree(self):
        # the real repository: --go must be refused here because the tag does not exist (or the tree is dirty)
        env = dict(os.environ)
        env.pop('FAULT_LAB', None)
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'counted_runs.py'), '--go'], capture_output=True,
                           text=True, env=env)
        self.assertEqual(r.returncode, 2)
        self.assertIn('REFUSED', r.stdout)
        self.assertIn('FAULT_LAB', r.stdout)
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'counted_runs.py')], capture_output=True, text=True,
                           env=env)
        self.assertEqual(r.returncode, 0)   # without --go it only prints help and runs nothing
        self.assertNotIn('REFUSED', r.stdout)


PINS = cr.load_pins()


def good_record(c, **over):
    v = {}
    s = c['system']
    if s == 'multica':
        v = {'multica_commit': PINS['multica']['commit'], 'multica_describe': PINS['multica']['tag'],
             'server_build_tags': 'oss', 'server_links_commercial_ee': False}
    elif s == 'hermes-kanban':
        v = {'hermes_commit': PINS['hermes']['commit']}
    elif s == 'hermes-dag':
        v = {'hermes_commit': PINS['hermes']['commit'], 'omh_version': PINS['hermes_dag']['version']}
    else:
        v = {'openworker_source_commit': PINS['openworker']['commit'],
             'sdk_package': '@openworkerai/harness-sdk@' + PINS['openworker']['sdk_version']}
    rec = {'counted': True, 'harness_dirty': False, 'versions': v, 'oracle': 'PASS', 'dispatch_interval_seconds_used': 1}
    if c.get('remote') == 'linux':
        v['runtime_package'] = '@openworkerai/harness-runtime-linux-arm64@0.1.0-beta.6'
        v['machine_class'] = 'Linux aarch64, 2 vCPU'
        rec['platform'] = 'linux'
    rec.update(over)
    return rec


class RecordTests(unittest.TestCase):
    def cells(self):
        by = {c['id']: c for c in cr.build_plan()}
        return by

    def test_good_records_pass_for_every_system(self):
        for c in cr.build_plan():
            self.assertEqual(cr.check_record(c, good_record(c), PINS), [], c['id'])

    def test_wrong_pin_stops(self):
        by = self.cells()
        c = by['multica:f3-stamp']
        rec = good_record(c)
        rec['versions']['multica_commit'] = 'deadbeef'
        self.assertTrue(cr.check_record(c, rec, PINS))
        c = by['hermes-dag:f3']
        rec = good_record(c)
        rec['versions']['omh_version'] = '5.0.3'
        self.assertTrue(cr.check_record(c, rec, PINS))
        c = by['openworker:f3-stamp']
        rec = good_record(c)
        rec['versions']['sdk_package'] = '@openworkerai/harness-sdk@0.2.0'
        self.assertTrue(cr.check_record(c, rec, PINS))

    def test_non_oss_multica_stops(self):
        c = self.cells()['multica:f3-stamp']
        rec = good_record(c)
        rec['versions']['server_links_commercial_ee'] = True
        self.assertTrue(cr.check_record(c, rec, PINS))

    def test_uncounted_or_dirty_record_stops(self):
        c = self.cells()['multica:f3-stamp']
        self.assertTrue(cr.check_record(c, good_record(c, counted=False), PINS))
        self.assertTrue(cr.check_record(c, good_record(c, harness_dirty=True), PINS))

    def test_failed_baseline_stops(self):
        c = self.cells()['multica:none-stamp']
        why = cr.check_record(c, good_record(c, oracle='FAIL'), PINS)
        self.assertTrue(why and 'baseline' in why[0])

    def test_inconclusive_stops_except_where_registered(self):
        by = self.cells()
        c = by['multica:f3-stamp']
        self.assertTrue(cr.check_record(c, good_record(c, oracle='INCONCLUSIVE'), PINS))
        c = by['hermes-dag:f12b']
        self.assertEqual(cr.check_record(c, good_record(c, oracle='INCONCLUSIVE'), PINS), [])
        c = by['hermes-kanban:f12a-check']
        self.assertEqual(cr.check_record(c, good_record(c, oracle='INCONCLUSIVE'), PINS), [])

    def test_fail_is_a_result_not_a_stop(self):
        c = self.cells()['multica:f3-stamp']
        self.assertEqual(cr.check_record(c, good_record(c, oracle='FAIL'), PINS), [])


class ExecuteTests(unittest.TestCase):
    def fake(self, outcomes=None, record_over=None):
        """A runner that creates a run folder with a record and logs the order of the calls."""
        calls = []
        outcomes = outcomes or {}

        def runner(c, repo, env):
            calls.append(c['id'])
            n = len([x for x in calls if x == c['id']])
            name = cr.run_prefix(c) + '20261206T%06dZ' % len(calls)
            rec = good_record(c, oracle=outcomes.get(c['id'], 'PASS'))
            if record_over:
                rec.update(record_over.get(c['id'], {}))
            write(repo, 'runs/%s/run.json' % name, json.dumps(rec))
            return name, 0, ''
        return runner, calls

    def test_cells_run_in_plan_order_with_the_registered_counts(self):
        d = make_repo()
        runner, calls = self.fake()
        plan = [c for c in cr.build_plan() if c['system'] == 'multica']
        status, happened = cr.execute(plan, d, {}, runner=runner, pins=PINS, log=lambda *_: None)
        self.assertEqual(status, 0)
        expected = []
        for c in plan:
            expected += [c['id']] * c['runs']
        self.assertEqual(calls, expected)

    def test_failed_baseline_skips_that_system_only(self):
        d = make_repo()
        runner, calls = self.fake(outcomes={'multica:none-stamp': 'FAIL'})
        plan = cr.build_plan()
        status, happened = cr.execute(plan, d, {}, runner=runner, pins=PINS, log=lambda *_: None)
        self.assertNotIn('multica:f3-stamp', calls)
        self.assertIn('hermes-kanban:none-direct', calls)

    def test_stop_on_a_wrong_pin_in_a_fault_cell(self):
        d = make_repo()
        c3 = 'multica:f3-stamp'
        bad = {c3: {'versions': {'multica_commit': 'x', 'multica_describe': 'v0.0.0'}}}
        runner, calls = self.fake(record_over=bad)
        plan = [c for c in cr.build_plan() if c['system'] == 'multica']
        status, _ = cr.execute(plan, d, {}, runner=runner, pins=PINS, log=lambda *_: None)
        self.assertEqual(status, 4)
        self.assertEqual(calls[-1], c3)

    def test_dirty_tree_between_cells_stops_before_the_next_run(self):
        d = make_repo()
        git(d, 'tag', cr.TAG)
        runner, calls = self.fake()
        dirt = {'n': 0}

        def runner2(c, repo, env):
            r = runner(c, repo, env)
            if len(calls) == 2:
                write(repo, 'oracle/oracle.py', 'changed\n')   # somebody edits the oracle mid-series
            return r
        plan = [c for c in cr.build_plan() if c['system'] == 'multica']
        status, _ = cr.execute(plan, d, {}, runner=runner2, pins=PINS, log=lambda *_: None)
        self.assertEqual(status, 3)
        self.assertEqual(len(calls), 2)

    def test_existing_runs_are_not_repeated(self):
        d = make_repo()
        runner, calls = self.fake()
        plan = [c for c in cr.build_plan() if c['id'] in ('multica:none-stamp', 'multica:none-check')]
        cr.execute(plan, d, {}, runner=runner, pins=PINS, log=lambda *_: None)
        self.assertEqual(len(calls), 2)
        cr.execute(plan, d, {}, runner=runner, pins=PINS, log=lambda *_: None)
        self.assertEqual(len(calls), 2)   # a second call finds both and runs nothing

    def test_a_run_that_creates_no_folder_stops(self):
        d = make_repo()
        plan = [c for c in cr.build_plan() if c['system'] == 'multica']
        status, _ = cr.execute(plan, d, {}, runner=lambda c, r, e: (None, 1, 'boom'), pins=PINS, log=lambda *_: None)
        self.assertEqual(status, 3)


class DiscardTests(unittest.TestCase):
    def setup_run(self, d, name):
        write(d, 'runs/%s/run.json' % name, '{}')

    def test_allowed_reasons_only(self):
        d = make_repo()
        self.setup_run(d, 'counted-multica-f3-stamp-20261206T000001Z')
        self.assertTrue(cr.discard(d, 'counted-multica-f3-stamp-20261206T000001Z', 'it looked wrong'))
        self.assertTrue(cr.discard(d, 'counted-multica-f3-stamp-20261206T000001Z', 'unexpected_outcome'))
        self.assertEqual(cr.discard(d, 'counted-multica-f3-stamp-20261206T000001Z', 'fault_did_not_fire'), [])

    def test_trial_and_missing_runs_are_not_discarded(self):
        d = make_repo()
        write(d, 'runs/trial-hk-f3-check-20261204T000000Z/run.json', '{}')
        self.assertTrue(cr.discard(d, 'trial-hk-f3-check-20261204T000000Z', 'fault_did_not_fire'))
        self.assertTrue(cr.discard(d, 'counted-multica-f3-stamp-20261206T000009Z', 'fault_did_not_fire'))

    def test_one_discard_per_cell(self):
        d = make_repo()
        a, b = 'counted-multica-f3-stamp-20261206T000001Z', 'counted-multica-f3-stamp-20261206T000002Z'
        self.setup_run(d, a)
        self.setup_run(d, b)
        self.assertEqual(cr.discard(d, a, 'oracle_crashed'), [])
        why = cr.discard(d, b, 'oracle_crashed')
        self.assertTrue(why and 'could not reach the fault' in why[0])

    def test_discarded_run_does_not_count_and_the_cell_runs_again(self):
        d = make_repo()
        c = [x for x in cr.build_plan() if x['id'] == 'multica:f3-stamp'][0]
        a = 'counted-multica-f3-stamp-20261206T000001Z'
        self.setup_run(d, a)
        self.assertEqual(cr.runs_done(d, c), [a])
        cr.discard(d, a, 'infrastructure_failed_before_injection')
        self.assertEqual(cr.runs_done(d, c), [])

    def test_runs_done_does_not_mix_cells_with_a_shared_prefix(self):
        d = make_repo()
        by = {c['id']: c for c in cr.build_plan()}
        self.setup_run(d, 'counted-ow-f10-stamp-ap-only-20261206T000001Z')
        self.assertEqual(cr.runs_done(d, by['openworker:f10-stamp-always']), [])
        self.assertEqual(len(cr.runs_done(d, by['openworker:f10-stamp-only'])), 1)


if __name__ == '__main__':
    unittest.main()
