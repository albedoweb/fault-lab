"""Tests for the Paperclip adapter: the version refusal, the job it builds, the completion call, the state mapping and
the cell plans. Pure functions and temporary files only: no Paperclip, no network."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, ROOT)
AD = os.path.join(ROOT, 'adapters', 'paperclip')


def load(name, fname):
    spec = importlib.util.spec_from_file_location(name, os.path.join(AD, fname))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ad = load('pc_adapter_tests', 'adapter.py')
complete = load('pc_complete_tests', 'complete.py')
import faults  # noqa: E402


def install(root, version=ad.VERSION, integrity=None):
    lock = {'packages': {}}
    for name, want in ad.INTEGRITY.items():
        d = os.path.join(root, 'node_modules', name)
        os.makedirs(d)
        with open(os.path.join(d, 'package.json'), 'w') as f:
            json.dump({'version': version}, f)
        lock['packages']['node_modules/' + name] = {'integrity': integrity or want}
    with open(os.path.join(root, 'package-lock.json'), 'w') as f:
        json.dump(lock, f)


class VersionCheck(unittest.TestCase):
    def test_pinned_build_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            install(d)
            self.assertEqual(set(ad.check_install(d).values()), {ad.VERSION})

    def test_other_version_refused(self):
        with tempfile.TemporaryDirectory() as d:
            install(d, version='2026.1220.0')
            with self.assertRaisesRegex(RuntimeError, 'refusing'):
                ad.check_install(d)

    def test_same_version_other_bytes_refused(self):
        with tempfile.TemporaryDirectory() as d:
            install(d, integrity='sha512-other')
            with self.assertRaisesRegex(RuntimeError, 'integrity'):
                ad.check_install(d)

    def test_nothing_installed_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(RuntimeError):
                ad.check_install(d)


class Instance(unittest.TestCase):
    def test_config_is_loopback_quiet_and_inside_the_run(self):
        cfg = ad.build_config('/x/pc', 1, 2)
        self.assertEqual(cfg['server']['host'], '127.0.0.1')
        self.assertFalse(cfg['telemetry']['enabled'])
        for path in (cfg['database']['embeddedPostgresDataDir'], cfg['secrets']['localEncrypted']['keyFilePath'],
                     cfg['storage']['localDisk']['baseDir']):
            self.assertTrue(path.startswith('/x/pc/'), path)

    def test_server_environment_inherits_nothing(self):
        os.environ['FAKE_API_KEY_FOR_TEST'] = 'x'
        self.addCleanup(os.environ.pop, 'FAKE_API_KEY_FOR_TEST')
        env = ad.server_env('/x', '/lab', 1)
        self.assertNotIn('FAKE_API_KEY_FOR_TEST', env)
        self.assertEqual(env['PAPERCLIP_TELEMETRY_DISABLED'], '1')
        self.assertEqual(env['PAPERCLIP_ANNOUNCEMENTS_ENABLED'], 'false')
        self.assertTrue(env['HOME'].startswith('/x/'))
        self.assertNotIn(os.path.expanduser('~') + '/.local/bin', env['PATH'].split(':'))

    def test_agent_runs_fw_with_the_completion_call(self):
        c = ad.agent_config('B', '/r', '/r/ws', True, 20, python='py')
        self.assertEqual(c['timeoutSec'], 20)
        self.assertEqual(c['args'][0], ad.WORKER)
        self.assertEqual(c['args'][c['args'].index('--node') + 1], 'B')
        self.assertIn('--fault-file', c['args'])
        self.assertNotIn('--detach', c['args'])
        self.assertEqual(c['args'][-2:], ['py', ad.COMPLETE])
        self.assertIn('--detach', ad.agent_config('B', '/r', '/r/ws', True, detach=True)['args'])
        self.assertNotIn('timeoutSec', ad.agent_config('B', '/r', '/r/ws', False))


class Completion(unittest.TestCase):
    ENV = {'PAPERCLIP_API_KEY': 'k', 'PAPERCLIP_API_URL': 'u', 'PAPERCLIP_RUN_ID': 'r1'}

    def api(self, rows, status='done'):
        calls = []

        def api(env, method, path, body=None):
            calls.append((method, path, body))
            if path == '/api/agents/me':
                return {'id': 'me', 'companyId': 'co'}
            return rows if method == 'GET' else {'status': status}
        return api, calls

    def test_finds_the_issue_of_this_run_and_marks_it_done(self):
        api, calls = self.api([{'id': 'i1', 'checkoutRunId': 'other'}, {'id': 'i2', 'checkoutRunId': 'r1'}])
        self.assertEqual(complete.complete(self.ENV, api)[0], 0)
        self.assertEqual(calls[-1][:2], ('PATCH', '/api/issues/i2'))

    def test_task_id_from_the_environment_wins(self):
        api, calls = self.api([])
        complete.complete(dict(self.ENV, PAPERCLIP_TASK_ID='t'), api)
        self.assertEqual(len(calls), 1)

    def test_no_issue_or_no_change_is_an_error(self):
        api, _ = self.api([])
        self.assertEqual(complete.complete(self.ENV, api)[0], 1)
        api, _ = self.api([{'id': 'i'}], status='in_progress')
        self.assertEqual(complete.complete(self.ENV, api)[0], 1)


class StatusMapping(unittest.TestCase):
    def test_only_done_counts_a_succeeded_run_does_not(self):
        issues = {n: {'identifier': n, 'status': 'done'} for n in ad.NODES}
        issues['B']['status'] = 'in_review'
        runs = {'B': [{'id': '1', 'status': 'succeeded', 'createdAt': '1'}]}
        s = ad.map_status(issues, runs)
        self.assertFalse(s['claims_done'])
        self.assertFalse(s['per_node_done']['B'])
        self.assertTrue(s['handed_to_review']['B'])
        self.assertEqual(s['runs']['B'][0]['status'], 'succeeded')

    def test_process_helpers(self):
        table = ' 10 10 1 server\n 11 11 10 child\n 12 11 11 grandchild\n 13 13 1 other\n'
        self.assertEqual(set(ad.descendants(table, 10)), {11, 12})
        lsof = ('HEADER\nnode 1 u 1u IPv4 0x1 0t0 TCP 127.0.0.1:5->127.0.0.1:6 (ESTABLISHED)\n'
                'node 1 u 2u IPv4 0x2 0t0 TCP 192.0.2.1:5->198.51.100.2:443 (ESTABLISHED)\n'
                'node 1 u 3u IPv6 0x3 0t0 TCP [::1]:7 (LISTEN)\n')
        self.assertEqual(ad.remote_endpoints(lsof), ['192.0.2.1:5->198.51.100.2:443'])


class Plans(unittest.TestCase):
    def test_baseline_sets_nothing(self):
        p = faults.build('none', 'paperclip')
        self.assertIsNone(p['spec'])
        self.assertEqual(p['lowered'], {})

    def test_f2_lowers_only_the_timeout_and_records_it(self):
        p = faults.build('F2', 'paperclip')
        self.assertEqual(p['lowered'], {'timeoutSec': 20})
        self.assertEqual((p['cfg']['limit_s'], p['cfg']['grace_s']), (20, ad.DEFAULTS['process_graceSec']))

    def test_f1_and_unwired_cells(self):
        self.assertEqual(faults.build('F1', 'paperclip')['lowered'], {})
        with self.assertRaises(ValueError):
            faults.build('F13a', 'paperclip')
        with self.assertRaises(ValueError):
            faults.build('F1', 'paperclip', 'limit')


class Round2Cells(unittest.TestCase):
    def test_every_cell_and_variant_builds_and_records_what_it_lowers(self):
        for f in faults.ORDER_PC:
            for v in [''] + faults.PC_VARIANTS.get(f, []):
                p = faults.build(f, 'paperclip', v)
                self.assertEqual(p['spec']['fault'], f)
                if p['lowered']:
                    self.assertEqual(p['cfg']['limit_s'], p['lowered']['timeoutSec'])
        self.assertEqual(faults.build('F16', 'paperclip')['lowered'], {})
        self.assertEqual(faults.build('F16', 'paperclip', 'limit')['lowered'], {'timeoutSec': 20})

    def test_a_notice_wake_is_not_a_start_but_other_wakes_are(self):
        worker = load('pc_worker_tests', 'worker.py')
        self.assertTrue(worker.is_notice('issue_blocker_stalled', ['T-1']))
        self.assertFalse(worker.is_notice('issue_blocker_stalled', []))
        for reason in ('issue_blockers_resolved', 'issue_assigned', None):
            self.assertFalse(worker.is_notice(reason, ['T-1']), reason)

    def test_review_stage_and_decision(self):
        reviewer = load('pc_reviewer_tests', 'reviewer.py')
        self.assertEqual(ad.review_policy('r')['stages'][0]['participants'], [{'type': 'agent', 'agentId': 'r'}])
        self.assertEqual(reviewer.decide(0, 'check B: ok')['status'], 'done')
        back = reviewer.decide(1, 'REJ-F9-x: rejected, do it again\nVERDICT: FAIL')
        self.assertEqual(back['status'], 'in_progress')
        self.assertIn('REJ-F9-x', back['comment'])
        self.assertEqual(reviewer.node_of({'title': 'node B'}), 'B')

    def test_completion_uses_the_issue_read_at_the_start_and_accepts_a_review_handover(self):
        calls = []

        def api(env, method, path, body=None):
            calls.append(path)
            return {'status': 'in_review'}
        self.assertEqual(complete.complete({'FW_ISSUE_ID': 'i9'}, api)[0], 0)
        self.assertEqual(calls, ['/api/issues/i9'])

    def test_system_end_only_for_an_attempt_without_an_end_line(self):
        led = [{'event': 'start', 'node': 'B', 'attempt': 1, 'pid': 7, 'ppid': 6},
               {'event': 'start', 'node': 'A', 'attempt': 1, 'pid': 8, 'ppid': 1},
               {'event': 'end', 'node': 'A', 'attempt': 1}]
        runs = {'B': [{'processPid': 6, 'finishedAt': '2026-12-21T00:00:10.000Z'}],
                'A': [{'processPid': 8, 'finishedAt': '2026-12-21T00:00:10.000Z'}]}
        out = ad.system_ends(led, runs)
        self.assertEqual([(e['node'], e['attempt']) for e in out], [('B', 1)])

    def test_open_nodes_in_the_status(self):
        issues = {n: {'status': 'done'} for n in ad.NODES}
        issues['B']['status'] = 'in_progress'
        s = ad.map_status(issues, {'C': [{'id': '1', 'status': 'running'}]})
        self.assertEqual(s['open_nodes'], ['B', 'C'])


if __name__ == '__main__':
    unittest.main()
