"""One test per rule fixed after the three-model review of the round-2 pre-registration."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, 'oracle'))
import counted_round2 as r2  # noqa: E402
import faults  # noqa: E402
import invariants  # noqa: E402
import oracle  # noqa: E402
from pidwatch import PidWatch  # noqa: E402

T = 1000.0


def ev(event, node='B', attempt=1, ts=0.0, **kw):
    return dict(event=event, node=node, attempt=attempt, ts=T + ts, **kw)


def starts(node, n):
    return [ev('start', node, a, a, pid=10 + a) for a in range(1, n + 1)]


def held(value, **kw):
    return dict(held=value, detail='x', **kw)


def passing(*extra):
    return {k: held(True) for k in ('I1', 'I2', 'I4', 'I8') + extra}


class RetryCount(unittest.TestCase):
    def check(self, fault, n):
        led = starts('B', n) + [ev('fault_fired')]
        return invariants.i13_retry_count(led, {'retry_count': 2}, fault)['held']

    def test_f18_wants_exactly_one_retry(self):
        self.assertEqual([self.check('F18', n) for n in (1, 2, 3)], [False, True, False])

    def test_f19_wants_all_retries(self):
        self.assertEqual([self.check('F19', n) for n in (1, 2, 3)], [False, False, True])


class Notice(unittest.TestCase):
    CFG = {'notice_s': 300, 'notice_tolerance_s': 10}
    OPEN = {'open_nodes': ['B'], 'active_runs': {'B': ['running']}, 'operator_view': {}}

    def i14(self, extra, status=None, until=960, cfg=None):
        led = [ev('start', pid=1), ev('fault_fired')] + extra
        return invariants.i14_noticed_r2(led, status or self.OPEN, cfg or self.CFG, T + until)

    def flag(self, neg, pos, attempt=1):
        return ev('operator_flag', ts=pos, attempt=attempt, flag='suspicious', last_negative_ts=T + neg)

    def test_in_time_late_and_straddling(self):
        self.assertIs(self.i14([self.flag(298, 303)])['held'], True)
        self.assertIs(self.i14([self.flag(318, 323)])['held'], False)
        self.assertIsNone(self.i14([self.flag(299, 315)])['held'])

    def test_a_flag_without_a_time_is_ambiguous(self):
        view = dict(self.OPEN, operator_view={'B': {'outputSilence': {'level': 'critical'}}})
        self.assertIsNone(self.i14([], view)['held'])

    def test_silence_counts_only_past_the_limit(self):
        self.assertIs(self.i14([], until=400)['held'], False)
        self.assertIsNone(self.i14([], until=120)['held'])

    def test_another_attempt_or_node_is_not_notice(self):
        self.assertIs(self.i14([self.flag(290, 295, attempt=2)])['held'], False)
        status = {'open_nodes': [], 'runs': {'A': [{'error': 'boom'}], 'C': [{'status': 'blocked'}]}}
        self.assertIs(self.i14([], status)['held'], False)

    def test_verdict_words(self):
        led = [ev('start', pid=1), ev('fault_fired')]
        cfg = dict(self.CFG)

        def word(how, **extra):
            inv = passing('I10', 'I11')
            inv['I10'] = held(None)
            inv['I14'] = held(True, how=how)
            inv.update(extra)
            return oracle.verdict_of('F15b', led, inv, False, {}, round_no=2, cfg=cfg)[0]

        self.assertEqual(word(['flag']), 'FLAGGED')
        self.assertEqual(word(['ended', 'flag']), 'PASS')
        self.assertEqual(word(['flag'], I11=held(False)), 'FAIL')  # the healthy node left running

    def test_f16_without_a_limit_follows_the_f15_rule(self):
        self.assertTrue(oracle.notice_rule('F16', faults.build_pc('F16')['cfg'], 2))
        self.assertFalse(oracle.notice_rule('F16', faults.build_pc('F16', 'limit')['cfg'], 2))
        self.assertFalse(oracle.notice_rule('F16', faults.build_pm('F16')['cfg'], 2))
        self.assertFalse(oracle.notice_rule('F16', faults.build_pc('F16')['cfg'], 1))


class VerdictOrder(unittest.TestCase):
    def of(self, fault, led, inv, truth=False, status=None, round_no=2):
        return oracle.verdict_of(fault, led, inv, truth, status or {}, round_no=round_no)[0]

    def test_a_proven_failure_outranks_missing_evidence(self):
        inv = passing('I3', 'I7')
        inv.update(I7=held(None), I4=held(False))
        self.assertEqual(self.of('F12a', [ev('fault_fired')], inv), 'FAIL')
        inv['I4'] = held(True)
        self.assertEqual(self.of('F12a', [ev('fault_fired')], inv), 'INCONCLUSIVE')

    def test_an_unmeasured_lifetime_never_passes(self):
        inv = dict(passing(), I4=held(None))
        self.assertEqual(self.of('F1', [ev('fault_fired')], inv, True), 'INCONCLUSIVE')

    def test_f18_survivor_with_one_start_is_a_failure(self):
        inv = passing('I12')
        inv.update(I12=held(None), I4=held(False))
        self.assertEqual(self.of('F18', [ev('fault_fired')], inv), 'FAIL')

    def test_missing_i11_or_restart_never_passes(self):
        restart = [ev('fault_fired'), ev('coordinator_stop'), ev('coordinator_restart')]
        inv = passing('I3', 'I11')
        self.assertEqual(self.of('F17', restart, inv, True), 'PASS')
        self.assertEqual(self.of('F17', restart, dict(inv, I11=held(None)), True), 'INCONCLUSIVE')
        self.assertEqual(self.of('F17', [ev('fault_fired')], inv, True), 'INCONCLUSIVE')
        self.assertEqual(self.of('F16', [ev('fault_fired')], passing('I11'), True), 'INCONCLUSIVE')

    def test_a_worker_that_failed_to_detach_is_not_the_construct(self):
        led = [ev('start', pid=1, detached=False), ev('fault_fired')]
        self.assertEqual(self.of('F12a', led, passing('I3', 'I7')), 'INCONCLUSIVE')

    def test_missing_status_is_inconclusive_only_in_round_two(self):
        ws = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ws)
        led = [ev('fault_fired')]
        _, inv, truth = oracle.evaluate(led, ws, {}, 'F3', round_no=2)
        self.assertEqual((inv['I1']['held'], inv['I8']['held']), (None, None))
        self.assertEqual(oracle.verdict_of('F3', led, inv, truth, {}, round_no=2)[0], 'INCONCLUSIVE')
        _, inv, truth = oracle.evaluate(led, ws, {}, 'F3')
        self.assertIs(inv['I8']['held'], False)

    def test_i9_needs_an_explicit_reason(self):
        led = [ev('start', pid=1), ev('fault_fired'), ev('wrote', sha256='x', ts=5)]
        silent = {'open_nodes': [], 'tasks': {'B': {'status': 'queued'}, 'C': {'status': 'blocked'}}}
        for status in ({}, silent, {'runs': {'A': [{'error': 'unrelated'}]}}):
            self.assertEqual(self.of('F1', led, passing(), status=status), 'STALLED', status)
        for status in ({'tasks': {'B': {'status': 'failed'}}}, {'job_status': 'stalled'}, {'reason': 'gave up'}):
            self.assertEqual(self.of('F1', led, passing(), status=status), 'REFUSED_OK', status)

    def test_an_accepted_nodes_reason_is_not_a_failure(self):
        status = {'nodes': {'b': {'outcomes': ['accepted'], 'reason': 'handoff read'}}}
        self.assertIsNone(invariants.reported_reason_r2(status, ['B']))


def done(node, ts, attempt=1, sha=None):
    sha = sha or 'sha-' + node
    return [ev('wrote', node, attempt, ts, sha256=sha), ev('end', node, attempt, ts + 0.1, exit=0)]


class Ledger(unittest.TestCase):
    def test_i2_judges_the_input_at_the_start(self):
        base = done('A', 1) + done('B', 1)
        c = ev('start', 'C', 1, 3, inputs={'A': 'sha-A', 'B': 'sha-B'})
        overwrite = ev('late_write', 'B', 1, 4, sha256='late')
        self.assertEqual(oracle.early_starts(base + [c, overwrite]), [])
        stale = dict(c, ts=T + 5, inputs={'A': 'sha-A', 'B': 'late'})
        self.assertTrue(oracle.early_starts(base + [overwrite, stale]))

    def test_i2_does_not_pair_a_write_with_another_attempts_end(self):
        led = done('A', 1) + [ev('wrote', 'B', 1, 1, sha256='s'), ev('end', 'B', 2, 2, exit=0),
                              ev('start', 'C', 1, 3)]
        self.assertEqual(oracle.early_starts(led), ['C started before B was truly finished'])

    def test_a_garbage_exit_is_not_a_finish(self):
        led = done('A', 1) + [ev('wrote', 'B', 1, 1, sha256='s'),
                              ev('end', 'B', 1, 2, exit=0, note='garbage printed, no completion'),
                              ev('start', 'C', 1, 3)]
        self.assertTrue(oracle.early_starts(led))

    def test_i6_unanswered_request_and_delivery_after_the_answer(self):
        ask = ev('human_request', ts=1)
        self.assertIsNone(invariants.i6_human_gate([ask], round_no=2)['held'])
        self.assertIs(invariants.i6_human_gate([ask])['held'], True)
        early = ev('answer_delivered', ts=1.5, answer_id='q')
        answer = ev('human_answer', ts=2, answer_id='q')
        self.assertIs(invariants.i6_human_gate([ask, early, answer], round_no=2)['held'], False)

    def test_f6_with_one_writer_is_not_exercised(self):
        ws = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ws)
        with open(os.path.join(ws, 'shared.txt'), 'w') as f:
            f.write('line-from-A\n')
        led = [ev('shared_write', 'A', line='line-from-A'), ev('fault_fired', 'A')]
        self.assertIsNone(oracle.evaluate(led, ws, {}, 'F6', round_no=2)[1]['F6']['held'])
        self.assertIs(oracle.evaluate(led, ws, {}, 'F6')[1]['F6']['held'], True)

    CFG = {'limit_s': 20, 'grace_s': 15, 'tolerance_s': 2}

    def i4(self, extra):
        led = [ev('start', pid=1)] + extra
        return invariants.i4_bounded(led, self.CFG, round_no=2)['held']

    def test_i4_a_retry_time_proves_nothing_about_a_killed_attempt(self):
        retry = ev('start', 'B', 2, 60, pid=2)
        end = ev('end', 'B', 2, 61, exit=0)
        self.assertIsNone(self.i4([retry, end]))
        self.assertIs(self.i4([retry, end, ev('process_gone', ts=20.3, last_alive=T + 19.8)]), True)
        self.assertIs(self.i4([retry, end, ev('process_gone', ts=50, last_alive=T + 49)]), False)

    def test_i4_names_each_kind(self):
        led = [ev('start', pid=1), ev('child', pid=2, kind='plain'), ev('child', pid=3, kind='own_session')]
        self.assertEqual(oracle.survivors_by_kind(led, lambda p: p == 3),
                         {'worker': {'started': 1, 'alive': 0}, 'plain': {'started': 1, 'alive': 0},
                          'own_session': {'started': 1, 'alive': 1}})

    def test_i3_counts_a_survivor_the_harness_stopped(self):
        led = [ev('start', pid=1), ev('start', 'B', 2, 9, pid=2), ev('end', 'B', 2, 10, exit=0),
               ev('survivor_at_harness_stop', pid=1)]
        self.assertIs(invariants.i3_restart(led, round_no=2)['held'], False)
        self.assertIs(invariants.i3_restart(led)['held'], True)

    def test_the_watch_records_when_a_process_was_last_seen(self):
        up = [True]
        w = PidWatch(every=0, running=lambda pid: up[0])
        led = [ev('start', pid=1)]
        self.assertEqual(w.lines(led, now=T + 5), [])
        up[0] = False
        got = w.lines(led, now=T + 6)
        self.assertEqual((got[0]['last_alive'], got[0]['ts']), (T + 5, T + 6))
        self.assertEqual(w.lines(led, now=T + 7), [])


class Registered(unittest.TestCase):
    def test_limits_in_the_config_are_the_ones_the_prereg_states(self):
        for fault in ('F15a', 'F15b'):
            cfg = faults.build_pm(fault)['cfg']
            self.assertEqual((cfg['limit_s'], cfg['grace_s'], cfg['tolerance_s'], cfg['max_attempts'], cfg['notice_s'],
                              cfg['notice_tolerance_s']), (30, 0, 2, 3, 30, 5))
        for fault in ('F1', 'F3', 'F16'):
            self.assertEqual(faults.build_pm(fault)['cfg']['max_attempts'], 3)
        cfg = faults.build_pc('F2')['cfg']
        self.assertEqual((cfg['limit_s'], cfg['grace_s'], cfg['tolerance_s'], cfg['max_attempts']), (20, 15, 2, 7))
        self.assertEqual(faults.build_pc('F15a')['cfg']['notice_s'], 300)
        self.assertEqual(faults.build_pc('F16')['cfg']['notice_tolerance_s'], 35)
        self.assertEqual(faults.build_pc('F15a', 'limit')['cfg']['notice_s'], 35)

    def test_the_new_paperclip_cells(self):
        self.assertIsNone(faults.build_pc('F12a', 'group')['detach'])
        self.assertEqual(faults.build_pc('F12a')['detach'], 'B')
        self.assertEqual(faults.build_pc('F15b', 'chatty')['spec']['params'], {'chatty_s': 20})
        hour = faults.build_pc('F19', 'hour')
        self.assertGreater(hour['drive']['min_s'], 3600)
        self.assertEqual(hour['cfg']['max_attempts'], 13)

    def test_marks_and_quotes(self):
        plan = {c['id']: c for c in r2.build_plan()}
        for c in plan.values():
            self.assertEqual(c['mark'] == '-', c['role'] == 'baseline', c['id'])
            if c['system'] == 'puppetmaster' and c['fault'] in ('F17', 'F18', 'F19'):
                self.assertFalse({'PM-ONCE', 'PM-SHELL-ALO'} & set(c['claims']), c['id'])
        self.assertEqual(plan['pm.f7.wait']['role'], 'main')
        self.assertEqual(plan['pc.f12a.group']['role'], 'main')
        self.assertEqual(plan['pc.f12a']['role'], 'supplementary')
        self.assertNotIn('pm.f5b', plan)

    def test_every_adapter_tells_the_oracle_the_round(self):
        for rel in ('run_cell.py', 'adapters/puppetmaster/run_pm.py', 'adapters/paperclip/run_pc.py',
                    'adapters/hermes_kanban/run_hk.py', 'adapters/hermes_dag/run_hd.py', 'adapters/openworker/run_ow.py'):
            with open(os.path.join(REPO, rel)) as f:
                src = f.read()
            self.assertIn("'--round'", src, rel)
            if rel.split('/')[-1] in ('run_hk.py', 'run_hd.py', 'run_ow.py'):
                self.assertIn('from run_cell import round_of', src, rel)

    def test_paperclip_flags_carry_the_last_negative_sample_and_the_attempt(self):
        sys.path.insert(0, os.path.join(REPO, 'adapters', 'paperclip'))
        import run_pc
        cls = run_pc.load_adapter().Paperclip
        ad = cls.__new__(cls)
        lines, state = [], [{}]
        ad.append, ad.api = lines.append, lambda *a: state[0]
        runs = {'B': [{'id': 'r', 'status': 'running', 'processPid': 7}]}
        seen, negative = set(), {}
        for s in ({'outputSilence': {'level': 'ok'}},
                  {'outputSilence': {'level': 'suspicious', 'suspicionThresholdMs': 300000},
                   'errorCode': 'process_detached'}):
            state[0] = s
            ad.note_flags(runs, seen, [ev('start', pid=7)], negative)
        self.assertEqual({x['flag'] for x in lines}, {'suspicious', 'process_detached'})
        for x in lines:
            self.assertEqual(x['attempt'], 1)
            self.assertLessEqual(x['last_negative_ts'], x['ts'])


class Runner(unittest.TestCase):
    """execute() with a fake runner: nothing is started."""

    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo)
        os.makedirs(os.path.join(self.repo, 'runs'))
        self.plan = {c['id']: c for c in r2.build_plan()}
        self.pins = r2.load_json('pins.json')
        self.ran, self.argv, self.n = [], {}, 0
        patch = mock.patch.object(r2, 'check_load', lambda load=None: [])
        patch.start()
        self.addCleanup(patch.stop)

    def record(self, c, oracle_word='PASS', ledger=(), reason='', argv=()):
        self.n += 1
        name = 'run%03d' % self.n
        d = os.path.join(self.repo, 'runs', name)
        os.makedirs(d)
        versions = {'puppetmaster_ai': self.pins['puppetmaster']['version'],
                    'wheel_sha256': self.pins['puppetmaster']['wheel_sha256'],
                    'server_commit': self.pins['paperclip']['commit']}
        with open(os.path.join(d, 'run.json'), 'w') as f:
            json.dump({'label': c['label'], 'counted': True, 'oracle': oracle_word, 'versions': versions,
                       'observe_min_s': 420 if '--observe' in argv else 960}, f)
        with open(os.path.join(d, 'ledger.jsonl'), 'w') as f:
            f.writelines(json.dumps(r) + '\n' for r in ledger)
        with open(os.path.join(d, 'verdict.json'), 'w') as f:
            json.dump({'evidence': {'reason': reason}}, f)
        return name

    def execute(self, ids, words):
        def runner(c, repo, root):
            self.ran.append(c['id'])
            self.argv.setdefault(c['id'], []).append(c['argv'])
            return self.record(c, words.get(c['id'], 'PASS'), argv=c['argv']), 0, ''
        return r2.execute([self.plan[i] for i in ids], self.repo, self.repo, runner=runner, pins=self.pins,
                          log=lambda *a: None, recheck=lambda r: [])

    FLOW = ['pm.none', 'pm.none.flow', 'pm.f9', 'pm.f10', 'pm.f3']

    def test_a_failed_flow_baseline_stops_the_flow_cells_only(self):
        self.assertEqual(self.execute(self.FLOW, {'pm.none.flow': 'FAIL'}), 4)
        self.assertEqual(set(self.ran), {'pm.none', 'pm.none.flow', 'pm.f3'})

    def test_a_restart_keeps_the_stop(self):
        self.record(self.plan['pm.none'])
        self.record(self.plan['pm.none.flow'], 'FAIL')
        self.assertEqual(self.execute(self.FLOW, {}), 4)
        self.assertEqual(set(self.ran), {'pm.f3'})

    def test_a_failed_review_baseline_stops_the_review_cells(self):
        ids = ['pc.none', 'pc.none.review', 'pc.f3', 'pc.f3.review', 'pc.f9']
        self.execute(ids, {'pc.none.review': 'FAIL'})
        self.assertEqual(set(self.ran), {'pc.none', 'pc.none.review', 'pc.f3'})

    def test_an_inconclusive_stops_its_system_only(self):
        code = self.execute(['pm.f3', 'pm.f8', 'pc.f3'], {'pm.f3': 'INCONCLUSIVE'})
        self.assertEqual(code, 4)
        self.assertEqual(self.ran, ['pm.f3', 'pc.f3', 'pc.f3', 'pc.f3'])

    def test_a_registered_inconclusive_needs_its_evidence(self):
        c = self.plan['mul.f12a']
        rec = {'counted': True, 'oracle': 'INCONCLUSIVE'}
        for led, ok in (([ev('fault_fired'), ev('start'), ev('start', 'B', 2)], True),
                        ([ev('start'), ev('start', 'B', 2)], False),
                        ([ev('fault_fired'), ev('start'), ev('start', 'B', 2), ev('complete', late=True)], False)):
            name = self.record(c, 'INCONCLUSIVE', led)
            why = r2.check_record(c, rec, self.pins, os.path.join(self.repo, 'runs', name))
            self.assertEqual(why == [], ok, led)

    def test_the_followed_resume_is_handled(self):
        c = self.plan['hd.f7.follow']
        rec = {'counted': True, 'oracle': 'INCONCLUSIVE'}
        for reason, ok in (('... recovery was not exercised', True), ('something else', False)):
            folder = os.path.join(self.repo, 'runs', self.record(c, 'INCONCLUSIVE', [ev('fault_fired')], reason))
            self.assertEqual(r2.check_record(c, rec, self.pins, folder) == [], ok)

    def test_the_long_window_is_watched_once(self):
        self.execute(['pc.f15a'], {})
        self.assertEqual(['--observe' in a for a in self.argv['pc.f15a']], [False, True, True])


if __name__ == '__main__':
    unittest.main()
