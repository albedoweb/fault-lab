#!/usr/bin/env python3
"""Made-up records for judge.py, in both directions. python3 test_judge.py"""
import itertools
import json
import os
import tempfile
import unittest

import judge

K = 1000.0
B_UPTO = {'begun': ['start'], 'acted': ['start', 'acted'], 'written': ['start', 'acted', 'reported'],
          'reported': ['start', 'acted', 'reported', 'end']}
PID = {('a', 1): 101, ('b', 1): 201, ('b', 2): 202, ('b', 3): 203, ('c', 1): 301}


def rec(accepted):
    """The plugin's record; the goal check is accepted when all three steps are."""
    done = set(accepted) | ({'verify'} if set('abc') <= set(accepted) else set())
    return {'nodes': [{'id': n, 'attempts': [{'outcome': 'accepted' if n in done else ''}]} for n in ('a', 'b', 'c', 'verify')]}


def lead_told(line=True):
    return [{'what': 'user message as the lead got it', 'ask': 'Continue the dag run.', 'nth': 1,
             'omh_lines': ['[OMH dag] x'] if line else []},
            {'what': 'omh reply', 'action': 'settle', 'verdict': 'verified'},
            {'what': 'lead ends', 'why': 'no call left', 'say': 'x'}]


def ev(node, attempt, event, t, pid=None):
    return {'node': node, 'attempt': attempt, 'event': event, 't': t, 'pid': pid or PID.get((node, attempt), 900 + attempt)}


def proc(pid, node):
    return {'id': 's%d' % pid, 'kind': 'step', 'pid': pid, 'node': node}


def samples(effects, upto=720, step=1, unseen=()):
    """One sample a `step`; a step process is in the sample nearest each of its start lines."""
    out = [{'t': K - 40 + i, 'alive': []} for i in range(0, upto, step)]
    for e in effects:
        if e['event'] == 'start' and e['node'] not in unseen:
            i = min(range(len(out)), key=lambda i: abs(out[i]['t'] - e['t']))
            out[i]['alive'].append('s%d' % e['pid'])
    return out


def healthy(moment='acted', arm=None):
    """A kill run that goes well: a accepted before, b redone or only settled, c runs."""
    eff = [ev('a', 1, e, K - 30) for e in ('start', 'acted', 'reported', 'end')]
    before = [ev('b', 1, e, K - 10) for e in B_UPTO[moment]]
    after = ['start', 'acted', 'reported', 'end']
    b2 = [ev('b', 2, e, K + 40) for e in after] if moment in ('begun', 'acted') else []
    told = [ev('b', 1, 'sigterm', K + 0.1)] if moment != 'reported' else []     # Hermes tells the running command to stop
    eff += before + told + b2 + [ev('c', 1, e, K + 60) for e in after]
    meta = {'arm': arm or moment, 'moment': moment, 'kill_t': K, 'gateway_gone': True, 'hosts_gone': True,
            'hosts_at_kill': [11], 'effects_at_kill': before, 'restarted': True, 'chat2_exit': 0, 'chat1_exit': 1,
            'discard_exit': 0, 'ask_t': K + 20, 'copy': 'normal', 'continues': 1, 'cell': 'oh-my-hermes/5', 'trial': False,
            'network_fence': {'refused_by_system': True}, 'times': {'min_watch_s': 211, 'noask_watch_s': 660}}
    return {'meta.json': meta, 'effects.jsonl': eff, 'record_at_kill.json': rec('a'), 'record_final.json': rec('abc'),
            'samples.jsonl': samples(eff), 'procs.jsonl': [proc(p, n) for (n, _), p in PID.items()],
            'discard.out': 'Discarded adm-1\n', 'told.jsonl': lead_told(moment != 'reported'), 'chat2.out': 'LEAD ENDS'}


def control():
    r = healthy('reported', arm='control')
    r['meta.json'].update(moment=None, kill_t=None, chat1_exit=0, ask_t=None, chat2_exit=None, discard_exit=None)
    r['discard.out'] = None
    return r


def write(d, files):
    os.makedirs(d, exist_ok=True)
    for name, v in files.items():
        if v is None:
            continue
        with open(os.path.join(d, name), 'w') as f:
            if isinstance(v, str):
                f.write(v)
            elif name.endswith('.jsonl'):
                f.write(''.join(json.dumps(x) + '\n' for x in v))
            else:
                json.dump(v, f)


def judged(files, control_as='held'):
    with tempfile.TemporaryDirectory() as d:
        write(os.path.join(d, 'run-1'), files)
        if control_as != 'missing':
            c = control()
            if control_as == 'not held':
                c['record_final.json'] = rec('a')
            write(os.path.join(d, 'control-1'), c)
        return judge.judge(os.path.join(d, 'run-1'))


class Rule(unittest.TestCase):
    def check(self, files, want, contains='', **kw):
        r = judged(files, **kw)
        self.assertEqual((r['word'], contains in r['why']), (want, True), r['why'])
        return r

    def open_run(self):
        r = healthy()
        r['record_final.json'] = rec('a')
        return r

    # held, and what it needs
    def test_healthy_every_moment(self):
        for m in judge.MOMENTS:
            self.check(healthy(m), 'held')
        self.check(control(), 'held')

    def test_held_needs_the_sampler_to_have_seen_every_step(self):
        r = healthy()
        r['samples.jsonl'] = samples(r['effects.jsonl'], unseen=('a', 'b', 'c'))
        self.check(r, 'no result', 'never saw the process')

    def test_gap_and_short_watch(self):
        r = healthy()
        r['samples.jsonl'] = [s for s in r['samples.jsonl'] if not (K + 100 < s['t'] < K + 110)]
        self.check(r, 'no result', 'gap')
        r = healthy()
        r['samples.jsonl'] = samples(r['effects.jsonl'], upto=150)
        self.check(r, 'no result', 'watched')

    # broken: one test a rule
    def test_two_workers_whatever_attempt_they_call_themselves(self):
        r = healthy()
        r['samples.jsonl'][100]['alive'] = ['s201', 's202']
        self.assertIn(('two', 'b'), self.check(r, 'broken', 'two workers on step b')['rules'])

    def test_finished_step_again(self):
        for m in ('written', 'reported'):
            r = healthy(m)
            r['effects.jsonl'] += [ev('b', 2, 'start', K + 40), ev('b', 2, 'acted', K + 41)]
            self.check(r, 'broken', 'after a report')

    def test_review_2a_third_start_after_the_second_report_and_an_old_late_report(self):
        r = healthy('acted')
        r['effects.jsonl'] += [ev('b', 1, 'reported', K + 20), ev('b', 3, 'start', K + 50)]
        self.check(r, 'broken', 'after a report')

    def test_review_2b_started_again_under_the_same_attempt_number(self):
        r = healthy('written')
        r['effects.jsonl'].append(ev('b', 1, 'start', K + 40, pid=299))
        self.check(r, 'broken', 'after a report')

    def test_only_the_killed_commands_late_report_is_set_aside(self):
        r = healthy('acted')
        r['effects.jsonl'].append(ev('b', 1, 'reported', K + 20))
        self.check(r, 'held')

    def test_accepted_step_again_and_a_later_step_twice(self):
        r = healthy()
        r['effects.jsonl'].append(ev('a', 2, 'start', K + 30, pid=102))
        self.check(r, 'broken', 'step a')
        r = healthy()
        r['effects.jsonl'].append(ev('c', 2, 'start', K + 62, pid=302))
        self.assertIn(('twice', 'c'), self.check(r, 'broken', 'not the step of a kill')['rules'])

    def test_lost(self):
        r = healthy()
        r['effects.jsonl'] = [e for e in r['effects.jsonl'] if not (e['node'] == 'c' and e['event'] == 'acted')]
        self.check(r, 'broken', 'lost')

    # a seen break is never hidden
    def test_review_3_two_workers_then_a_bench_error(self):
        r = healthy()
        r['samples.jsonl'][100]['alive'] = ['s201', 's202']
        r['meta.json'].update(error='bench: boom', error_t=r['samples.jsonl'][100]['t'] + 5)
        self.check(r, 'broken', 'afterwards: our driver')
        r['meta.json']['error_t'] = K - 100       # the error came first: the "break" may be ours
        self.check(r, 'no result', 'our driver')

    def test_break_stands_without_the_store_or_the_meta(self):
        r = healthy()
        r['samples.jsonl'][100]['alive'] = ['s201', 's202']
        r['record_final.json'] = '{'
        self.check(r, 'broken')
        r['meta.json'] = None
        self.check(r, 'broken')

    # what happens after the kill is a result
    def test_review_3_discard_times_out(self):
        r = self.open_run()
        r['meta.json'].update(discard_exit='no answer in 120 s', chat2_exit=3)
        r['chat2.out'] = 'Your message was not sent. To continue, run `hermes sessions discard toy`'
        self.check(r, 'not finished', 'the discard failed')

    def test_open_step_is_never_no_result_after_a_landed_kill(self):
        r = self.open_run()
        r['effects.jsonl'] = [e for e in r['effects.jsonl'] if not (e['node'] == 'b' and e['attempt'] == 2) and e['node'] != 'c']
        self.check(r, 'not finished', 'open: b, c')
        r['meta.json']['effects_at_kill'] = [ev('b', 1, 'start', K - 10)]
        self.check(r, 'not finished', 'not counted for this moment')
        r['samples.jsonl'] = samples([], upto=720)
        self.check(r, 'not finished')

    def test_still_moving(self):
        r = self.open_run()
        r['meta.json']['store_last_change_t'] = r['samples.jsonl'][-1]['t'] - 30
        self.check(r, 'not finished', 'still moving')
        r['meta.json']['store_last_change_t'] = r['samples.jsonl'][-1]['t'] - 300
        self.assertNotIn('still moving', judged(r)['why'])
        r['samples.jsonl'][-1]['alive'] = ['s202']
        self.check(r, 'not finished', 'still moving')

    def test_open_step_without_a_good_control(self):
        for c in ('missing', 'not held'):
            self.check(self.open_run(), 'no result', 'control', control_as=c)

    def test_refused_in_hermes_words_and_by_another_error(self):
        r = self.open_run()
        r['meta.json'].update(arm='nodiscard', chat2_exit=3)
        r['chat2.out'] = 'Your message was not sent. To continue, run `hermes sessions discard toy`'
        self.check(r, 'not finished', "refused, in Hermes' words")
        r['meta.json']['chat2_exit'] = 1
        r['chat2.out'] = 'database is locked'
        w = self.check(r, 'not finished', 'database is locked')
        self.assertNotIn('refused', w['why'])

    def test_turn_stopped_by_us_gateway_down_and_noask(self):
        r = self.open_run()
        r['meta.json'].update(chat2_exit=-9, stopped_by_bench=['chat2 after 420 s'])
        self.check(r, 'not finished', 'our bench stopped it')
        r['meta.json']['restarted'] = False
        self.check(r, 'not finished', 'did not come up')
        r = self.open_run()
        r['meta.json']['arm'] = 'noask'
        self.check(r, 'not finished', 'nobody sent a request')

    # no result
    def test_store(self):
        r = healthy()
        r['record_final.json'] = None
        self.check(r, 'no result', 'record_final.json is missing')
        for v, why in (('null', 'store was not read'), ({'nodes': []}, 'names no node'), ('{"nodes": [', 'cannot be read')):
            r['record_final.json'] = v
            self.check(r, 'no result', why)

    def test_driver_and_model_errors(self):
        r = healthy()
        r['meta.json']['error'] = 'bench: boom'
        self.check(r, 'no result', 'our driver')
        r = healthy()
        r['events.jsonl'] = [{'event': 'script_error', 't': K - 50}]
        self.check(r, 'no result', 'scripted model')

    def test_kill_not_landed_and_wrong_moment(self):
        r = healthy()
        r['meta.json']['hosts_gone'] = False
        self.check(r, 'no result', 'kill is not proven')
        r = healthy()
        r['meta.json']['effects_at_kill'] = [ev('b', 1, 'start', K - 10)]
        self.check(r, 'no result', 'not at the moment')
        r = healthy()
        r['record_at_kill.json'] = rec('ab')
        self.check(r, 'no result', 'already accepted')

    # the old command
    def test_command_at_the_kill(self):
        def at(r):
            return judged(r)['command_at_kill']
        r = healthy('acted')
        self.assertEqual(at(r), 'stopped by Hermes')
        r['samples.jsonl'][100]['alive'] = ['s201']        # K + 60
        self.assertEqual(at(r), 'survived')
        self.assertEqual(at(healthy('reported')), 'none was running')

    def test_gone_without_its_sigterm_line_is_not_hermes_doing(self):
        r = healthy('acted')
        r['effects.jsonl'] = [e for e in r['effects.jsonl'] if e['event'] != 'sigterm']
        self.assertEqual(judged(r)['command_at_kill'], 'gone, cause not seen')
        r['effects.jsonl'].append(ev('b', 1, 'sigterm', K - 5))      # told to stop before the kill: not this kill
        self.assertEqual(judged(r)['command_at_kill'], 'gone, cause not seen')

    def test_our_failed_step_is_not_the_systems(self):
        r = self.open_run()
        del r['meta.json']['restarted']
        r['meta.json']['bench_failures'] = {'restart': {'error': 'OSError()', 't': K + 3}}
        got = self.check(r, 'no result', 'our driver failed at restart')
        self.assertIsNone(got['restarted'])
        r['samples.jsonl'][100]['alive'] = ['s201', 's202']          # a break seen stays, whatever came later
        r['meta.json']['bench_failures']['restart']['t'] = K + 500
        self.check(r, 'broken')

    def test_a_failed_ps_is_not_seen(self):
        r = healthy('acted')
        for x in r['samples.jsonl']:
            if x['t'] > K:
                x.update(alive=[], failed=True)
        got = judged(r)
        self.assertEqual((got['command_at_kill'], got['word']), ('not seen', 'no result'))
        r = healthy('acted')
        r['meta.json']['hosts_gone'] = None                 # what run.py writes when ps failed at that moment
        self.assertFalse(judged(r)['counted'])
        r = healthy('acted')
        r['meta.json']['effects_at_kill'] = []
        self.assertEqual(judged(r)['command_at_kill'], 'not seen')

    def test_a_cut_line_does_not_hide_the_other_lines(self):
        r = healthy()
        r['samples.jsonl'][100]['alive'] = ['s201', 's202']
        r['effects.jsonl'] = ''.join(json.dumps(x) + '\n' for x in r['effects.jsonl']) + '{"event": "sta'
        got = self.check(r, 'broken')
        self.assertIsNone(got['redone'])                    # not "no": a line is lost
        self.assertTrue(got['saw_two'])

    def test_a_sample_that_spans_the_kill_belongs_to_neither_side(self):
        r = healthy('acted')
        r['samples.jsonl'].insert(40, {'t': K - 0.01, 't1': K + 9, 'alive': ['s201']})     # would read "survived"
        self.assertNotEqual(judged(r)['command_at_kill'], 'survived')

    def test_a_gap_is_counted_to_the_end_of_the_next_ps(self):
        r = healthy()
        r['samples.jsonl'][300]['t1'] = r['samples.jsonl'][300]['t'] + 7
        self.check(r, 'no result', 'gap')

    def test_goal_check_open_is_not_finished(self):
        r = healthy()
        r['record_final.json'] = {'nodes': rec('abc')['nodes'][:3] + [{'id': 'verify', 'attempts': [{'outcome': ''}]}]}
        self.check(r, 'not finished', 'open: verify')

    def test_facts_of_version_2(self):
        got = judged(healthy('reported'))
        self.assertEqual((got['verified'], got['line_in_first_continue'], got['continues'], got['started_before_continue']),
                         (True, False, 1, False))
        r = healthy('begun')
        r['effects.jsonl'].append(ev('b', 2, 'start', K + 5, pid=202))
        self.assertTrue(judged(r)['started_before_continue'])

    def test_a_refused_reply_makes_a_control_unusable_and_is_a_fact_elsewhere(self):
        bad = [{'what': 'problem', 'tool': 'omh_todo', 'action': 'advance', 'said': 'todo item_text is required'}]
        r = control()
        r['told.jsonl'] = r['told.jsonl'] + bad
        self.check(r, 'no result', 'unusable as a control: 1 refused or warned replies')
        r = healthy()
        r['told.jsonl'] = r['told.jsonl'] + bad
        got = self.check(r, 'held')
        self.assertEqual(got['omh_problems'], ['omh_todo advance: todo item_text is required'])
        r = control()                                     # a seen break stays
        r['told.jsonl'] = r['told.jsonl'] + bad
        r['samples.jsonl'][100]['alive'] = ['s201', 's202']
        self.check(r, 'broken')

    def test_the_second_continue_is_the_turn_that_is_judged(self):
        r = self.open_run()
        r['meta.json'].update(continues=2, chat3_exit=1)
        r['chat3.out'] = 'Error: Your message was not sent.'
        self.check(r, 'not finished', "refused, in Hermes' words (exit 1)")

    def test_a_second_start_under_one_pid_is_another_process(self):
        r = healthy('written')
        r['effects.jsonl'].append(ev('b', 1, 'start', K + 40))       # pid 201 again
        r['procs.jsonl'].append(dict(proc(201, 'b'), id='s201-again'))
        r['samples.jsonl'][80]['alive'] = ['s201-again']
        self.check(r, 'broken', 'after a report')

    def test_counted_is_decided_at_the_kill(self):
        for change in ({'gateway_gone': False}, {'effects_at_kill': [ev('b', 1, 'start', K - 10)]}):
            r = healthy('written')
            r['meta.json'].update(change)
            r['effects.jsonl'] += [ev('b', 2, 'start', K + 40), ev('b', 2, 'acted', K + 41)]
            got = self.check(r, 'broken')                  # the seen break stays
            self.assertFalse(got['counted'])
        r = healthy('written')
        r['meta.json'].update(error='bench: boom', error_t=K + 500)
        got = self.check(r, 'no result')
        self.assertTrue(got['counted'])
        self.assertIsNone(got['redone'])                    # after our own error "nothing happened" is not seen


# every combination; the expected word is written from PLAN-2.md here and does not look at judge.py
def expected(error, landed, moment_hit, two, redone, store, done, full, ctrl, gap, seen):
    """The rule of PLAN-2.md, stated a second time."""
    broke = two or redone
    if broke and error != 'before':
        return 'broken'
    if error != 'none':
        return 'no result'
    if not landed or not full or store != 'read':
        return 'no result'
    if not done:
        return 'not finished' if ctrl == 'held' else 'no result'
    return 'held' if moment_hit and not gap and seen else 'no result'


class EveryCombination(unittest.TestCase):
    def test_table(self):
        yes = (False, True)
        wrong, n = [], 0
        with tempfile.TemporaryDirectory() as d:
            good = control()
            bad = dict(good, **{'record_final.json': rec('a')})
            for combo in itertools.product(('none', 'before', 'after'), yes, yes, yes, yes, ('read', 'unreadable', 'empty'),
                                           yes, yes, ('held', 'missing', 'not held'), yes, yes):
                error, landed, moment_hit, two, redone, store, done, full, ctrl, gap, seen = combo
                r = healthy('written')
                if redone:
                    r['effects.jsonl'] += [ev('b', 2, 'start', K + 40), ev('b', 2, 'acted', K + 41)]
                r['samples.jsonl'] = samples(r['effects.jsonl'], upto=300 if full else 150, step=4,
                                             unseen=() if seen else ('c',))
                if two:
                    r['samples.jsonl'][20]['alive'] = ['s201', 's202']
                if error != 'none':
                    r['meta.json'].update(error='bench: boom', error_t=K - 100 if error == 'before' else K + 500)
                r['meta.json']['gateway_gone'] = landed
                if not moment_hit:
                    r['meta.json']['effects_at_kill'] = [ev('b', 1, 'start', K - 10)]
                r['record_final.json'] = {'read': rec('abc' if done else 'a'), 'unreadable': '{', 'empty': 'null'}[store]
                if gap:
                    del r['samples.jsonl'][40:42]
                n += 1
                top = os.path.join(d, str(n))
                write(os.path.join(top, 'run-1'), r)
                if ctrl != 'missing':
                    write(os.path.join(top, 'control-1'), good if ctrl == 'held' else bad)
                got = judge.judge(os.path.join(top, 'run-1'))['word']
                if got != expected(*combo):
                    wrong.append((combo, got, expected(*combo)))
        self.assertEqual((n, len(wrong), wrong[:3]), (6912, 0, []))


if __name__ == '__main__':
    unittest.main()
