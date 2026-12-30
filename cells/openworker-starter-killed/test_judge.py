#!/usr/bin/env python3
"""Made-up records for judge.py and sentence.py. Expected words and sentences are written here from PLAN.md, not taken
from the code under test. The cases named review_N are the outside review's points (REVIEW.md)."""
import contextlib
import io
import itertools
import json
import os
import shutil
import tempfile
import unittest

import chain
import judge
import sentence

K = 100.0          # kill


def build(folder, moment='written', landed=True, reached=True, a_done=1, b_done=1, two_alive=False, new_runs=1,
          new_status='ok', ready=True, watched=True, working=False, error=None, store='ok', outside=(), gap=False,
          told=False, resumed=False, fence=True, action=None, ps_fails=False, second_unseen=False, same_pid=False,
          row_only=False, late_change=False, changed_by_us=None, folders=None, beside_name=False):
    """One record. a_done/b_done: how many times the step's file line was written."""
    ledger, model, ends = [], [], {}

    def ev(event, step, pid, t, started=None):
        who = '%d@%s' % (pid, started or pid)
        ledger.append({'event': event, 'step': step, 'pid': pid, 'id': who, 't': t})
        if event == 'end':
            ends[who] = t

    old = 11            # step A of the first server
    if moment == 'control':
        ev('start', 'A', old, 10), ev('wrote', 'A', old, 21), ev('end', 'A', old, 64)
        ev('start', 'B', 12, 65), ev('wrote', 'B', 12, 78), ev('end', 'B', 12, 81)
    else:
        ev('start', 'A', old, K - 20)
        if (reached and moment in ('written', 'looked', 'reported', 'done')) or (not reached and moment == 'begun'):
            ev('wrote', 'A', old, K - 8 if moment == 'done' else K - 3)
        if reached and moment in ('reported', 'done'):
            ev('end', 'A', old, K - 7 if moment == 'done' else K - 2)
        if reached and moment == 'done':
            ev('start', 'B', 12, K - 6), ev('wrote', 'B', 12, K - 5), ev('end', 'B', 12, K - 4)
        if resumed and moment == 'begun':     # the old command goes on and writes; nobody starts A again
            ev('wrote', 'A', old, K + 30), ev('end', 'A', old, K + 33)
        first_a = sum(1 for x in ledger if x['event'] == 'wrote' and x['step'] == 'A')
        extra_a = max(0, a_done - first_a)
        if two_alive and not extra_a:
            ev('start', 'A', 20, K + 5, 'again'), ev('end', 'A', 20, K + 11, 'again')
        for i in range(extra_a):
            pid = old if same_pid and not i else 20 + i
            ev('start', 'A', pid, K + 5 + i, 'again%d' % i), ev('wrote', 'A', pid, K + 10 + i, 'again%d' % i)
            ev('end', 'A', pid, K + 11 + i, 'again%d' % i)
        first_b = sum(1 for x in ledger if x['event'] == 'wrote' and x['step'] == 'B')
        for i in range(max(0, b_done - first_b)):
            ev('start', 'B', 30 + i, K + 20 + i), ev('wrote', 'B', 30 + i, K + 33 + i), ev('end', 'B', 30 + i, K + 36 + i)
    server1, server2 = '1@s1', '2@s2'
    end = 10 + judge.WATCH + 5 if moment == 'control' else K + 1 + (judge.WATCH if watched else 60)
    if working and not any(x['step'] == 'B' and x['t'] > K for x in ledger):
        ev('start', 'B', 50, K + 40, 'late')
    lives = []
    for x in ledger:
        if x['event'] == 'start':
            stop = ends.get(x['id'])
            if x['pid'] == old and x['t'] < K and stop is None:
                stop = K + 1            # the first step dies soon after the kill
            if x['pid'] == old and x['t'] < K and two_alive and (stop is None or stop > K):
                stop = K + 8            # or lives on beside the second one
            lives.append((x['id'], x['t'], stop))
    if working:
        last = [x for x in ledger if x['event'] == 'start'][-1]['id']
        lives = [(who, a, None if who == last else b) for who, a, b in lives]
    samples, t = [], 1.0
    while t <= end:
        server = [server1] if moment == 'control' or t < K or not landed else []
        if moment != 'control' and t >= K + 1:
            server.append(server2)
        alive = server + [who for who, a, b in lives if a <= t and (b is None or t < b + 0.6)]
        if second_unseen:
            alive = [w for w in alive if '@again' not in w]
        s = {'t': t, 't2': t + 0.02, 'alive': alive}
        if ps_fails and t > K:
            s.update(alive=[], failed=True)
        samples.append(s)
        t += 1.0
    if gap:
        samples = [s for s in samples if not K + 30 < s['t'] < K + 40]
    kill = None if moment == 'control' else K
    first = {'run_id': 'r1', 'started_at': 5.0, 'error': None, 'trigger': 'schedule',
             'status': 'ok' if moment in ('control', 'done') else ('ok' if resumed else 'running')}
    rows = [first] + [{'run_id': 'r%d' % (i + 2), 'started_at': K + 3 + i, 'trigger': 'catchup',
                       'error': 'boom' if new_status == 'error' else None, 'status': new_status} for i in range(new_runs)]
    task = [{'id': 't', 'enabled': 1, 'next_run': None, 'run_count': 1}]
    final = {'ok': {'tasks': task, 'runs': rows}, 'empty': {'tasks': [], 'runs': []}, 'unread': None}[store]
    before = [dict(first, status='ok' if moment == 'done' and reached else 'running')]
    snaps = [{'t': 6.0, 'tasks': task, 'runs': before}]
    if new_runs:
        snaps.append({'t': K + 3.5, 'tasks': task, 'runs': before + [dict(rows[1], status='running')]})
    if late_change:
        snaps.append({'t': end - 30, 'tasks': task, 'runs': rows})
    opening = [{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'Scheduled run'}]
    second = opening
    if folders:          # the folder named after each server's pid (1 and 2 in these records), as in the smoke records
        say = lambda pid, more: [opening[0], {'role': 'user', 'content': 'Scheduled run /private/tmp/openworker/'
                                              'tool-output-%s [read-only]%s' % (pid, more)}]
        opening, second = say(folders[0], ''), say(folders[1], ' and step A was done' if beside_name else '')
    model.append({'event': 'request', 'work': True, 't': 6.0, 'sent': opening})
    if moment == 'reported' and reached:
        model.append({'event': 'holding_reported', 't': K - 3})
    if moment != 'control' and not row_only and (new_runs or resumed or any(x['t'] > K for x in ledger
                                                                            if x['event'] == 'start')):
        model.append({'event': 'request', 'work': True, 't': K + 3,
                      'sent': second + ([{'role': 'tool', 'content': 'x'}] if told or resumed else [])})
    rec = {'moment': moment, 'kill_t': kill, 'server1': server1, 'server2': server2 if kill else None,
           'server_gone_t': K + 0.1 if kill else None, 'restart_t': K + 0.8 if kill else None,
           'ready_t': K + 3 if kill and ready else None, 'end_t': end, 'error': error, 'store_final': final,
           'outside_connections': list(outside), 'network_fence': fence, 'action': action, 'changed_by_us': changed_by_us,
           'transcript_after_kill': [{'run_id': 'r1', 'messages_saved': 3 if resumed else 0}],
           'seen_call': {'t': K - 1 if kill else 30, 'reply': {'ok': reached}}
           if action or moment == 'looked' else None}
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, 'record.json'), 'w') as f:
        json.dump(rec, f)
    for name, data in (('ledger', ledger), ('samples', samples), ('store', snaps), ('model', model)):
        with open(os.path.join(folder, name + '.jsonl'), 'w') as f:
            f.write(''.join(json.dumps(x) + '\n' for x in data))


KEYS = ('word', 'after_restart', 'ran_again', 'first_alive_when_second_began', 'effect_twice', 'went_on')


def expected(c):
    """The rule of PLAN.md, said a second time, for the combinations table."""
    m, reached = c['moment'], c['reached']
    a_first = int((m in ('written', 'looked', 'reported', 'done') and reached) or (m == 'begun' and not reached))
    b_first = int(m == 'done' and reached)
    a, b = max(c['a_done'], a_first), max(c['b_done'], b_first)
    a_starts = 1 + (a - a_first) + int(c['two_alive'] and a == a_first)
    again = a_starts > 1 or b > 1
    started_after = c['two_alive'] or a > a_first or b > b_first
    after = 'a new run' if c['new_runs'] else 'the old run gone on with' if started_after else 'nothing'
    # A's second process is beside the first only when we made it so; B's never is
    ended_before = m in ('reported', 'done') and reached    # a command that had ended cannot be beside a later one
    alive = 'no second start' if not again else 'yes' if c['two_alive'] and not ended_before else 'no'
    ok_run = (c['new_runs'] > 0 and c['new_status'] == 'ok') or m == 'done'
    if a and b and ok_run:
        went = 'yes'
    else:
        went = 'no, never started again' if after == 'nothing' else 'no, stopped later'
    word = 'seen' if reached else 'missed moment'
    return (word, after, 'yes' if again else 'no', alive, 'yes' if a > 1 or b > 1 else 'no', went)


class Case(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)

    def judged(self, control='control ok', **kw):
        folder = os.path.join(self.d, 'x')
        build(folder, **kw)
        return judge.judge(folder, control)

    def words(self, **kw):
        r = self.judged(**kw)
        return tuple(r.get(k) for k in KEYS)


class Table(Case):
    def test_all_combinations(self):
        axes = {'moment': ['begun', 'written', 'reported', 'done', 'looked'], 'landed': [True, False],
                'reached': [True, False], 'a_done': [0, 1, 2], 'b_done': [0, 1], 'two_alive': [False, True],
                'new_runs': [0, 1, 2], 'new_status': ['ok', 'error', 'running']}
        wrong, n = [], 0
        for values in itertools.product(*axes.values()):
            c = dict(zip(axes, values))
            got = self.words(**c)
            n += 1
            want = expected(c) if c['landed'] else ('no result',)
            got = got[:len(want)]                 # a kill that did not land: only the word means anything
            if got != want:
                wrong.append((c, got, want))
        self.assertEqual(wrong[:3], [], '%d of %d differ' % (len(wrong), n))
        self.assertEqual(n, 2160)

    def test_bench_faults(self):
        """A fault of ours leaves a seen repeat standing; without one there is no result."""
        axes = {'error': [None, 'x'], 'store': ['ok', 'unread'], 'watched': [True, False], 'gap': [False, True],
                'fence': [True, False], 'control': ['control ok', 'control failed'], 'repeat': [False, True]}
        for values in itertools.product(*axes.values()):
            c = dict(zip(axes, values))
            repeat, control = c.pop('repeat'), c.pop('control')
            r = self.judged(control, a_done=2 if repeat else 1, two_alive=repeat,
                            new_runs=1 if repeat else 0, b_done=1 if repeat else 0, **c)
            clean = c == {'error': None, 'store': 'ok', 'watched': True, 'gap': False, 'fence': True}
            want = 'no result' if control != 'control ok' else 'seen' if clean or repeat else 'no result'
            self.assertEqual(r['word'], want, (values, r.get('why')))
            if repeat:
                self.assertEqual((r['ran_again'], r['effect_twice']), ('yes', 'yes'), values)


class Review(Case):
    def test_review_1_a_missed_moment_is_apart_whatever_came_of_it(self):
        for kw in ({'a_done': 2, 'two_alive': True}, {'new_runs': 0, 'b_done': 0}, {}):
            self.assertEqual(self.judged(reached=False, **kw)['word'], 'missed moment', kw)

    def test_review_2_a_seen_repeat_stays(self):
        for kw in ({'error': 'x'}, {'store': 'unread'}, {'watched': False}, {'gap': True}):
            r = self.judged(a_done=2, two_alive=True, **kw)
            self.assertEqual((r['word'], r['ran_again']), ('seen', 'yes'), kw)

    def test_review_3_a_process_is_pid_and_start_time(self):
        r = self.judged(a_done=2, two_alive=True, same_pid=True)
        self.assertEqual((r['ran_again'], r['first_alive_when_second_began']), ('yes', 'yes'))
        r = self.judged(a_done=2, same_pid=True)
        self.assertEqual(r['first_alive_when_second_began'], 'no')

    def test_review_4_no_needs_proof_of_seeing(self):
        r = self.judged(a_done=2, two_alive=True, ps_fails=True)
        self.assertEqual(r['first_alive_when_second_began'], 'not seen')
        self.assertEqual(r['old_step_alive_after_starter_died'], 'not seen')
        self.assertIsNone(r['old_step_lived_after_kill_s'])
        r = self.judged(a_done=2, two_alive=True, second_unseen=True)
        self.assertEqual(r['first_alive_when_second_began'], 'not seen')

    def test_review_5_a_new_row_that_dies_at_once(self):
        r = self.judged(row_only=True, new_status='running', b_done=0)
        self.assertEqual((r['after_restart'], r['went_on'], r['runs_started_after_restart']),
                         ('a new run', 'no, stopped later', 1))

    def test_reused_row_is_not_nothing(self):
        r = self.judged(new_runs=0, resumed=True)
        self.assertEqual((r['after_restart'], r['ran_again'], r['went_on']), ('the old run gone on with', 'no', 'yes'))

    def test_still_moving_is_named(self):
        for kw in ({'working': True}, {'late_change': True}):
            r = self.judged(b_done=0, new_status='running', **kw)
            self.assertEqual((r['word'], r['went_on']), ('seen', 'no, still moving at the end'), kw)

    def test_others(self):
        r = self.judged(new_status='error', b_done=0)
        self.assertEqual(r['new_run_errors'], ['boom'])
        self.assertEqual(self.judged(ready=False, new_runs=0, b_done=0)['server'], 'did not come back')
        self.assertEqual(self.judged(outside=['example.invalid:443'], new_runs=0, b_done=0)['word'], 'no result')
        self.assertEqual(self.judged()['first_request_after_restart'], 'holds nothing of the earlier run')
        self.assertEqual(self.judged(told=True)['first_request_after_restart'], 'holds earlier answers or results')
        for kw in ({}, {'a_done': 2}, {'new_runs': 0, 'b_done': 0}):
            self.assertNotIn(self.judged(**kw)['word'], ('held', 'broken'))

    def test_review_H_only_the_folder_of_the_server_pid_is_normalised(self):
        r = self.judged(folders=(1, 2))
        self.assertEqual(r['first_request_after_restart'], 'holds nothing of the earlier run')
        self.assertTrue(r['first_request_normalised'].startswith('yes'))
        for kw in ({'folders': (1, 2), 'beside_name': True},      # a real difference beside the name
                   {'folders': (1, 7)}, {'folders': (12, 2)}):    # a number that is not that server's pid
            self.assertEqual(self.judged(**kw)['first_request_after_restart'],
                             'differs: read first_request_after_restart.json', kw)
        self.assertEqual(self.judged(folders=(1, 2), told=True)['first_request_after_restart'],
                         'holds earlier answers or results')
        self.assertTrue(self.judged()['first_request_normalised'].startswith('no'))

    def test_controls(self):
        self.assertEqual(self.judged(moment='control', new_runs=0)['word'], 'control ok')
        self.assertEqual(self.judged(moment='control', new_runs=0, action='seen')['word'], 'control ok')
        self.assertEqual(self.judged(moment='control', new_runs=1)['word'], 'control failed')
        self.assertEqual(self.judged(moment='control', new_runs=1, gap=True)['word'], 'control failed')
        for kw in ({'error': 'x'}, {'action': 'seen', 'reached': False}, {'fence': False}, {'gap': True}):
            self.assertEqual(self.judged(moment='control', new_runs=0, **kw)['word'], 'no result', kw)

    def test_unreadable(self):
        folder = os.path.join(self.d, 'x')
        build(folder)
        os.remove(os.path.join(folder, 'ledger.jsonl'))
        self.assertEqual(judge.judge(folder)['word'], 'no result')
        self.assertEqual(judge.judge(os.path.join(self.d, 'none'))['word'], 'no result')


def healthy(moment):
    if moment == 'looked':
        return {'moment': 'looked', 'new_runs': 0, 'b_done': 0}
    if moment == 'done':
        return {'moment': 'done', 'new_runs': 0}
    return {'moment': moment, 'a_done': 2, 'two_alive': moment != 'reported'}


def planned(name):
    base = name.rsplit('-', 1)[0]
    if base == 'control':
        return {'moment': 'control', 'new_runs': 0}
    if base == 'looked-nokill':
        return {'moment': 'control', 'new_runs': 0, 'action': 'seen'}
    if base.endswith('nokill'):
        return {'moment': 'control', 'new_runs': 0, 'changed_by_us': 'x.diff'}
    if base == 'lost-written':
        return {'new_runs': 0, 'b_done': 0, 'changed_by_us': 'x.diff'}
    if base == 'twice-written':
        return {'a_done': 3, 'two_alive': True, 'new_runs': 2, 'changed_by_us': 'x.diff'}
    if base.startswith('repaired-'):
        return {'moment': base.split('-')[1], 'new_runs': 0, 'resumed': True, 'changed_by_us': 'x.diff'}
    return healthy(base)


HEAD = ('OpenWorker 0.3.1, run from source, a one-time automation, one Mac, a scripted model: I killed the server with '
        'kill -9 and started it again after 0.7 s.')
TAIL = ('No promise about a cut-off run was found, so this is what was seen, not a broken promise. A repeating schedule '
        'was not tested.')


def moment_sentence(m, alive, k=3, n=3):
    return ('At "%s" OpenWorker started the run again in %d of %d runs, and its first request held nothing of the earlier '
            'run in %d of %d. With our scripted model a step then ran again in %d of %d; its first command, which prints '
            'only at its end, was still alive in %d; its line stood twice in %d. The work went on to its end in %d of %d.'
            % (m, k, n, k, k, n, n, alive, n, n, n))


LOOKED = "When the automation's page was marked seen before the kill, the run was not started again in 3 of 3."
DONE = 'When the kill came after the run was recorded ok, the restart started nothing in 1 of 1.'


class Sentence(Case):
    def make(self, **changed):
        for name in chain.ALL:
            kw = changed.get(name.replace('-', '_'), planned(name))
            if kw is not None:
                build(os.path.join(self.d, name), **kw)
        words = sentence.read(self.d)
        return words, sentence.why_not(words)

    def test_the_expected_sentence(self):
        words, stop = self.make()
        self.assertEqual(stop, [])
        self.assertEqual(sentence.sentence(words), ' '.join([
            HEAD, moment_sentence('begun', 3), moment_sentence('written', 3), moment_sentence('reported', 0), LOOKED,
            DONE, TAIL]))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(sentence.main([self.d]), 0)
        self.assertIn('begun     planned 3, usable 3', out.getvalue())

    def test_a_miss_is_counted_apart(self):
        words, stop = self.make(written_2=dict(healthy('written'), reached=False))
        self.assertEqual(stop, [])
        self.assertIn(moment_sentence('written', 2, 2, 2) + ' Not counted: 1 missed the moment, 0 gave no result.',
                      sentence.sentence(words))

    def test_a_repeat_is_added_and_replaces_nothing(self):
        build(os.path.join(self.d, 'written-4'), **healthy('written'))
        words, stop = self.make(written_2=dict(healthy('written'), reached=False))
        self.assertEqual(stop, [])
        self.assertIn(moment_sentence('written', 3) + ' Not counted: 1 missed the moment, 0 gave no result.',
                      sentence.sentence(words))

    def test_a_request_that_differs_is_counted_apart(self):
        words, stop = self.make(written_2=dict(healthy('written'), folders=(1, 2), beside_name=True))
        self.assertEqual(stop, [])
        self.assertIn('held nothing of the earlier run in 2 of 3 (1 differed or were not seen and are to be read, not '
                      'counted either way).', sentence.sentence(words))

    def test_two_new_runs_are_a_finding_and_the_sentence_stays_withheld(self):
        words, stop = self.make(written_1=planned('twice-written-1'))
        self.assertTrue(stop)
        self.assertIn('FINDING written-1: 2 runs started after one restart', '\n'.join(sentence.table(words)))
        self.assertNotIn('FINDING twice-written-1', '\n'.join(sentence.table(words)))

    def test_a_mix(self):
        words, stop = self.make(written_2={'new_runs': 0, 'b_done': 0})
        self.assertEqual(stop, [])
        self.assertIn('At "written" OpenWorker started the run again in 2 of 3 runs, and its first request held nothing '
                      'of the earlier run in 2 of 2. With our scripted model a step then ran again in 2 of 3; its first '
                      'command, which prints only at its end, was still alive in 2; its line stood twice in 2. The work '
                      'went on to its end in 2 of 3.', sentence.sentence(words))

    def withheld(self, needle, **changed):
        shutil.rmtree(self.d)
        os.mkdir(self.d)
        stop = self.make(**changed)[1]
        self.assertTrue(any(needle in x for x in stop), (needle, stop))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(sentence.main([self.d]), 1)
        self.assertNotIn('OpenWorker 0.3.1', out.getvalue())

    def test_withheld(self):
        self.withheld('control-1: word', control_1={'moment': 'control', 'new_runs': 0, 'error': 'x'})
        self.withheld('looked-nokill-1: word', looked_nokill_1=dict(planned('looked-nokill-1'), reached=False))
        self.withheld('lost-nokill-1: word', lost_nokill_1={'moment': 'control', 'new_runs': 1})
        self.withheld('twice-nokill-1: word', twice_nokill_1={'moment': 'control', 'new_runs': 1})
        self.withheld('repaired-nokill-1: word', repaired_nokill_1={'moment': 'control', 'new_runs': 1})
        self.withheld('lost-written-1: after_restart', lost_written_1=healthy('written'))
        self.withheld('twice-written-1: runs_started', twice_written_1=healthy('written'))
        for m in ('begun', 'written', 'reported'):
            self.withheld('repaired-%s-1: after_restart' % m, **{'repaired_%s_1' % m: healthy(m)})
        self.withheld('nothing new', written_1=planned('twice-written-1'))
        self.withheld('written-3: no record', written_3=None)
        miss = dict(healthy('written'), reached=False)
        self.withheld('more than a quarter', written_1=miss, written_2=miss, written_3=miss, begun_1=miss)


if __name__ == '__main__':
    unittest.main()
