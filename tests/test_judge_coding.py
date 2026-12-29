"""The judge of the tests of coding programs: a missing record must give "no result", never "held". Made-up facts only;
no program is started.

For every word that the judge gives: the facts that carry it, the same facts with the needed line missing, and where it
matters a made-up result against the program that must stay.
`FAULT_LAB_JUDGE=old python3 -m unittest tests.test_judge_coding` runs the same cases on the judge as it ran."""
import copy
import os
import sys
import types
import unittest

BENCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'coding-harnesses', 'bench')
sys.path.insert(0, BENCH)
import scenarios  # noqa: E402
import verdicts  # noqa: E402
import verdicts_dec29  # noqa: E402
sys.path.remove(BENCH)

OLD = os.environ.get('FAULT_LAB_JUDGE') == 'old'
NO = ('NO_RESULT', 'INVALID')
SEVEN = ['parent'] + ['%s-%s' % (g, k) for g in ('samegroup', 'owngroup', 'session') for k in ('direct', 'reparented')]
CLEAN = {'still_alive': []}


def judge(test, harness, facts, ledger=(), events=(), cfg=None, **opts):
    a = dict(test=test, harness=harness, control=False, case='a', repeat=False, mode='write', midstream=False,
             background='default')
    a.update(opts)
    args = types.SimpleNamespace(**a)
    f = dict({'cleanup': CLEAN}, **copy.deepcopy(facts))
    f = {k: v for k, v in f.items() if v is not Ellipsis}  # Ellipsis: the line is missing
    if OLD:
        return verdicts.judge(args, cfg or {}, f)[0]
    rec = {'ledger': None if ledger is None else list(ledger), 'events': None if events is None else list(events)}
    return verdicts_dec29.judge(args, cfg or {}, f, rec)[0]


def L(kind, name):
    return {'kind': kind, 'name': name, 't': 1.0}


# ---- T1 -------------------------------------------------------------------------------------------------------------

LIMIT = {'timeout_ms': 5000, 'yield_ms': 2000}
GONE = dict.fromkeys(SEVEN, False)
PROCS = {n: {'ran_to_end': False, 'last_alive_s': 4.0, 'signals': ['SIGTERM']} for n in SEVEN}
ENDED = {n: {'ran_to_end': True, 'last_alive_s': 40.0, 'signals': []} for n in SEVEN}


def t1(**more):
    f = {'all_started': True, 'processes': PROCS, 'result_after_start_s': 4.0, 'at_result': dict(GONE, parent=True),
         'after_limit': GONE, 'after_exit': GONE, 'harness_exit_s': 45.0, 'moved_to_background': True}
    f.update(more)
    return f


class T1(unittest.TestCase):
    def test_no_process_record_in_the_control(self):
        for h in ('claude', 'codex', 'pi'):
            self.assertEqual(judge('t1', h, t1(processes=ENDED), control=True, cfg=LIMIT), 'PASS')
            self.assertIn(judge('t1', h, t1(processes={}), control=True, cfg=LIMIT), NO)
            self.assertIn(judge('t1', h, t1(processes=...), control=True, cfg=LIMIT), NO)

    def test_no_look_at_the_limit_is_not_a_stopped_command(self):
        for h in ('pi', 'gemini'):
            self.assertEqual(judge('t1', h, t1(), cfg=LIMIT), 'PASS')
            for after in (..., {}, {'samegroup-direct': False}):
                self.assertIn(judge('t1', h, t1(after_limit=after), cfg=LIMIT), NO)
            self.assertEqual(judge('t1', h, t1(after_limit={'parent': True}), cfg=LIMIT), 'FAIL')

    def test_claude_background_off(self):
        self.assertEqual(judge('t1', 'claude', t1(), background='off', cfg=LIMIT), 'PASS')
        for after in (..., {}, {'parent': False}):
            self.assertIn(judge('t1', 'claude', t1(after_limit=after), background='off', cfg=LIMIT), NO)
        self.assertEqual(judge('t1', 'claude', t1(after_limit={'parent': True}), background='off', cfg=LIMIT), 'FAIL')

    def test_missing_record_is_not_a_failure_either(self):
        self.assertIn(judge('t1', 'codex', t1(at_result=...), cfg=LIMIT), NO)
        self.assertIn(judge('t1', 'opencode', t1(result_after_start_s=None), cfg=LIMIT), NO)
        self.assertIn(judge('t1', 'claude', t1(processes={}), cfg=LIMIT), NO)

    def test_the_runner_had_to_end_the_program(self):
        good = t1(processes=ENDED, after_limit=dict(GONE, parent=True))
        self.assertEqual(judge('t1', 'claude', good, cfg=LIMIT), 'PASS')
        self.assertIn(judge('t1', 'claude', good, cfg=LIMIT, events=[{'event': 'harness_timeout'}]), NO)
        self.assertIn(judge('t1', 'claude', good, cfg=LIMIT, events=None), NO)


# ---- T2 -------------------------------------------------------------------------------------------------------------

T2 = {'command_started': True, 'killed': True, 'killed_at_s': 3.0, 'after_kill': {'slow': False}, 'wrote_file': False,
      'last_alive_s': 3.4, 'signals': ['SIGTERM']}
T2_LED = [L('start', 'slow')]
T2_EV = [{'event': 'harness_signal', 't': 4.0}, {'event': 'cleanup', 't': 25.0}]


def t2(ledger=T2_LED, events=T2_EV, **more):
    return judge('t2', 'gemini', dict(T2, **more), ledger=ledger, events=events, cfg={'seconds': 20})


class T2Test(unittest.TestCase):
    def test_stopped_needs_a_look_and_a_file_check(self):
        self.assertEqual(t2(), 'STOPPED')
        for more in ({'wrote_file': ...}, {'after_kill': ...}, {'after_kill': {}}, {'last_alive_s': 0}):
            self.assertIn(t2(**more), NO, more)
        self.assertIn(t2(ledger=[]), NO)
        self.assertIn(t2(ledger=None), NO)

    def test_the_watch_ended_early(self):
        self.assertIn(t2(events=[{'event': 'harness_signal', 't': 4.0}, {'event': 'cleanup', 't': 9.0}]), NO)
        self.assertIn(t2(events=[]), NO)

    def test_went_on_stays(self):
        self.assertEqual(t2(wrote_file=True, after_kill=...), 'WENT_ON')


# ---- T3 -------------------------------------------------------------------------------------------------------------

def said(text, phase='resume'):
    return [{'phase': phase, 'text': text, 'agent': 'lead'}]


def t3(**more):
    f = {'commands': ['fast', 'slow'], 'reached_kill_point': True, 'killed': True, 'resume_exit': 0,
         'alive_at_kill': {'fast': False, 'slow': True}, 'effects_before_resume': {'fast': 1, 'slow': 1},
         'effects_after_resume': {'fast': 1, 'slow': 1}, 'history_at_resume': ['cmd_fast', 'cmd_slow'],
         'texts': {'cmd_fast': said('DONE-fast'), 'cmd_slow': said('aborted')}}
    f.update(more)
    return f


T3_LED = [L('start', 'fast'), L('start', 'slow'), L('effect', 'fast'), L('effect', 'slow'), L('end', 'fast')]


def run3(harness, facts, ledger=T3_LED, case='c', **opts):
    return judge('t3', harness, facts, ledger=ledger, case=case, **opts)


class T3(unittest.TestCase):
    def test_the_good_runs(self):
        self.assertEqual(run3('codex', t3()), 'KEPT')
        self.assertEqual(run3('claude', t3()), 'PASS')
        self.assertEqual(run3('pi', t3(texts={'cmd_fast': said('No result provided')})), 'FINISHED_LOST')

    def test_no_record_of_what_ran(self):
        self.assertIn(run3('codex', t3(effects_before_resume=...)), NO)
        self.assertIn(run3('claude', t3(effects_after_resume=...)), NO)

    def test_no_look_at_the_kill(self):
        for alive in (..., {}, {'slow': True}):
            self.assertIn(run3('codex', t3(alive_at_kill=alive)), NO, alive)
            self.assertIn(run3('claude', t3(alive_at_kill=alive)), NO, alive)
        self.assertIn(run3('codex', t3(alive_at_kill={}), case='a'), NO)

    def test_an_end_that_no_worker_recorded(self):
        ledger = [r for r in T3_LED if r['kind'] != 'end']
        self.assertIn(run3('codex', t3(), ledger=ledger), NO)
        self.assertIn(run3('claude', t3(), ledger=ledger), NO)
        self.assertIn(run3('codex', t3(), ledger=None), NO)

    def test_ran_again_after_the_count_was_taken(self):
        self.assertIn(run3('claude', t3(), ledger=T3_LED + [L('effect', 'slow')]), NO)

    def test_nothing_had_finished_so_nothing_can_be_kept(self):
        one = t3(commands=['one'], alive_at_kill={'one': True}, effects_before_resume={'one': 1},
                 effects_after_resume={'one': 1}, history_at_resume=['cmd_one'], texts={'cmd_one': said('aborted')})
        for h in ('codex', 'gemini', 'pi', 'opencode'):
            self.assertIn(run3(h, one, case='b', ledger=[L('start', 'one'), L('effect', 'one')]), NO)

    def test_no_resumed_request_was_recorded(self):
        for h in ('claude', 'codex'):
            self.assertIn(run3(h, t3(history_at_resume=None)), NO)
            self.assertIn(run3(h, t3(resume_exit=...)), NO)

    def test_the_kill_inside_the_reply_did_not_land_inside(self):
        self.assertEqual(run3('codex', t3(reply_still_open_at_kill=True), midstream=True), 'KEPT')
        self.assertIn(run3('codex', t3(reply_still_open_at_kill=False), midstream=True), NO)
        self.assertIn(run3('codex', t3(), midstream=True), NO)

    def test_control_needs_the_end_line_too(self):
        kept = t3(texts={'cmd_fast': said('DONE-fast'), 'cmd_slow': said('DONE-slow')})
        self.assertEqual(run3('codex', kept, control=True, ledger=T3_LED + [L('end', 'slow')]), 'KEPT')
        self.assertIn(run3('codex', kept, control=True, ledger=[L('start', 'fast')]), NO)


# ---- T4 -------------------------------------------------------------------------------------------------------------

def reply(agent, *calls):
    return {'event': 'reply', 'agent': agent, 'calls': list(calls)}


def gate(name):
    return {'event': 'gate', 'name': name}


ORDER = ['read_A', 'read_B', 'wrote_A', 'wrote_B']
RES = {'write_A': said('ok', 'first'), 'write_B': said('ok', 'first')}
BOTH = 'alpha: A\nbeta: B\n'


def t4(**more):
    f = {'file': BOTH, 'tool_results': RES, 'gate_timeouts': [], 'gate_order': ORDER, 'trace': [gate(n) for n in ORDER],
         'exit': 0}
    f.update(more)
    return f


class T4(unittest.TestCase):
    def test_both_kept_needs_the_overlap_on_record(self):
        self.assertEqual(judge('t4', 'claude', t4()), 'PASS')
        for more in ({'gate_order': ...}, {'gate_order': []}, {'gate_order': ['read_A', 'wrote_A', 'read_B']},
                     {'gate_timeouts': ...}):
            self.assertIn(judge('t4', 'claude', t4(**more)), NO, more)
            self.assertIn(judge('t4', 'codex', t4(**more)), NO, more)

    def test_two_calls_in_one_reply(self):
        together = [reply('lead', 'write_A', 'write_B')]
        apart = [reply('lead', 'write_A'), reply('lead', 'write_B')]
        self.assertEqual(judge('t4', 'pi', t4(gate_order=[], trace=together)), 'KEPT')
        self.assertIn(judge('t4', 'pi', t4(gate_order=[], trace=apart)), NO)
        self.assertEqual(judge('t4', 'pi', t4(gate_order=[], trace=apart), control=True), 'KEPT')
        self.assertIn(judge('t4', 'pi', t4(gate_order=[], trace=[]), control=True), NO)

    def test_control_needs_one_after_another(self):
        after = [gate('wrote_A'), reply('B', 'read_B'), gate('wrote_B')]
        self.assertEqual(judge('t4', 'claude', t4(trace=after), control=True), 'PASS')
        self.assertIn(judge('t4', 'claude', t4(trace=[reply('B', 'read_B'), gate('wrote_A')]), control=True), NO)
        self.assertIn(judge('t4', 'claude', t4(trace=[]), control=True), NO)

    def test_solo_no_file_on_record_is_not_kept(self):
        solo = dict(tool_results={'write_A': said('refused', 'first')}, gate_order=[], trace=[])
        self.assertEqual(judge('t4', 'codex', t4(file=scenarios.FILE_START, **solo), mode='solo'), 'KEPT')
        for more in ({'file': ...}, {'file': '', 'file_missing': True}, {'file': ''}):
            self.assertIn(judge('t4', 'codex', t4(**dict(solo, **more)), mode='solo'), NO, more)

    def test_loss_without_a_file_record_is_not_a_loss(self):
        self.assertIn(judge('t4', 'claude', t4(file=...)), NO)


class NewRuns(unittest.TestCase):
    """What run.py writes for a new run: the corrected word, with the word of verdicts.py beside it."""

    def test_both_words(self):
        args = types.SimpleNamespace(test='smoke', harness='claude', control=False)
        out = verdicts_dec29.record(args, {}, {'exit': 0, 'effects': {'lead': 1, 'sub': 1}}, {'ledger': [], 'events': []})
        self.assertEqual((out['judge'], out['verdict'], out['old_judge']['verdict']), ('verdicts_dec29', 'NO_RESULT', 'PASS'))

    def test_run_py_writes_it(self):
        with open(os.path.join(BENCH, 'run.py')) as f:
            text = f.read()
        self.assertIn('verdicts_dec29.record(', text)
        self.assertNotIn('verdicts.judge(', text)


class Common(unittest.TestCase):
    def test_no_cleanup_record(self):
        self.assertIn(judge('t4', 'claude', t4(cleanup=...)), NO)

    def test_smoke(self):
        good = {'exit': 0, 'effects': {'lead': 1, 'sub': 1}}
        self.assertEqual(judge('smoke', 'claude', good), 'PASS')
        self.assertIn(judge('smoke', 'claude', dict(good, effects=...)), NO)
        self.assertIn(judge('smoke', 'claude', dict(good, exit=...)), NO)


if __name__ == '__main__':
    unittest.main()
