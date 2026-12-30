#!/usr/bin/env python3
"""Made-up records for the judge: held, broken (four ways), no result (four ways). Run: python3 test_judge.py"""
import json
import os
import tempfile
import unittest

import judge

K = 1000.0


def record(change=None):
    """A held run: killed at K while B holds; the old run dies at K+2, B's new run starts at K+40."""
    cards = {n: 't_' + n for n in 'ABCD'}

    def ev(i, n, run, kind, at, pid=None):
        return {'id': i, 'task': cards[n], 'run': run, 'kind': kind, 'at': at, 'pid': pid}
    d = {'meta': {'moment': 'early', 'copy': 'normal', 'watch_wanted_s': 960, 'kill_t': K, 'old_gateway': 'g1',
                  'new_gateway': 'g2', 'gone_after_kill': True},
         'board': {'cards': cards, 'status': {t: 'done' for t in cards.values()},
                   'events': [ev(1, 'B', 1, 'claimed', 980), ev(2, 'B', 1, 'worker_bound', 981, 11),
                              ev(3, 'B', 1, 'crashed', 1030), ev(4, 'B', 2, 'claimed', 1030),
                              ev(5, 'B', 2, 'worker_bound', 1031, 21), ev(6, 'B', 2, 'review_requested', 1100)]},
         'procs': [{'id': 'g1', 'pid': 1, 'kind': 'gateway', 'anc': []}, {'id': 'g2', 'pid': 2, 'kind': 'gateway', 'anc': []},
                   {'id': 'i1', 'pid': 11, 'kind': 'interpreter', 'anc': [1]},
                   {'id': 's1', 'pid': 12, 'kind': 'step', 'node': 'B', 'anc': [11, 1]},
                   {'id': 'i2', 'pid': 21, 'kind': 'interpreter', 'anc': [2]},
                   {'id': 's2', 'pid': 22, 'kind': 'step', 'node': 'B', 'anc': [21, 2]}],
         'ledger': [{'event': 'start', 'node': 'B', 'attempt': 1, 'ts': 994}, {'event': 'hold', 'node': 'B', 'attempt': 1, 'ts': 995},
                    {'event': 'start', 'node': 'B', 'attempt': 2, 'ts': 1040}],
         'alive': lambda t: (['g1', 'i1', 's1'] if t <= K else ['i1', 's1'] if t < K + 2 else
                             ['g2'] if t < K + 40 else ['g2', 'i2', 's2'] if t < K + 100 else ['g2']),
         'until': K + 961}
    if change:
        change(d)
    return d


def verdict(d, drop=None, extra=None):
    with tempfile.TemporaryDirectory() as f:
        ts, t = [], 990.0
        while t <= d['until']:
            ts.append({'t': t, 'alive': d['alive'](t)})
            t += 1
        if extra:
            ts = sorted(ts + [extra], key=lambda s: s['t'])
        for name, v in (('meta.json', d['meta']), ('board.json', d['board']), ('procs.jsonl', d['procs']),
                        ('samples.jsonl', ts), ('ledger.jsonl', d['ledger'])):
            if name != drop:
                with open(os.path.join(f, name), 'w') as h:
                    h.write('\n'.join(json.dumps(x) for x in v) if name.endswith('l') else json.dumps(v))
        return judge.judge(f)


class T(unittest.TestCase):
    def test_held(self):
        r = verdict(record())
        self.assertEqual(r['verdict'], 'held', r)
        self.assertEqual(r['rerun'], [{'card': 'B', 'wrote_before_kill': False}])

    def test_broken_two_steps(self):
        def c(d):
            d['alive'] = lambda t, a=d['alive']: a(t) + (['s1'] if K + 40 <= t < K + 55 else [])
        r = verdict(record(c))
        self.assertEqual(r['verdict'], 'broken', r)
        self.assertIn(1, [x['rule'] for x in r['broken']])

    def test_broken_old_interpreter_beside_new_run(self):
        def c(d):
            d['alive'] = lambda t, a=d['alive']: a(t) + (['i1'] if K + 40 <= t < K + 45 else [])
        r = verdict(record(c))
        self.assertEqual([x['rule'] for x in r['broken']], [2], r)

    def test_broken_late_report(self):
        def c(d):
            d['board']['events'].append({'id': 7, 'task': 't_B', 'run': 1, 'kind': 'review_requested', 'at': 1101, 'pid': None})
        r = verdict(record(c))
        self.assertEqual([x['rule'] for x in r['broken']], [3], r)

    def test_broken_stays_broken_when_the_watch_is_short(self):
        def c(d):
            d['alive'] = lambda t, a=d['alive']: a(t) + (['s1'] if K + 40 <= t < K + 55 else [])
            d['until'] = K + 200
        self.assertEqual(verdict(record(c))['verdict'], 'broken')

    def test_handover_to_reviewer_is_not_two_workers(self):
        def c(d):
            d['board']['events'] += [{'id': 7, 'task': 't_B', 'run': 3, 'kind': 'claimed', 'at': 1101, 'pid': None},
                                     {'id': 8, 'task': 't_B', 'run': 3, 'kind': 'worker_bound', 'at': 1101, 'pid': 31}]
            d['procs'].append({'id': 'i3', 'pid': 31, 'kind': 'interpreter', 'anc': [2]})
            d['alive'] = lambda t, a=d['alive']: a(t) + (['i3'] if K + 98 <= t < K + 110 else [])
        self.assertEqual(verdict(record(c))['verdict'], 'held')

    def test_a_sample_that_spans_the_kill_belongs_to_neither_side(self):
        """The race that spoiled odd-1: stamped before the kill, `ps` answered after it, so the old gateway is missing."""
        k = K + 0.5  # between two made-up samples
        d = record(lambda d: d['meta'].update(kill_t=k))
        span = {'t': k - 0.0003, 'alive': ['i1', 's1']}
        old = verdict(d, extra=span)  # as the old sampler wrote it: only the time before `ps`
        self.assertEqual((old['verdict'], old['why']), ('no result', ['kill did not land, or no new gateway']))
        new = verdict(d, extra=dict(span, t_end=k + 0.08))
        self.assertEqual(new['verdict'], 'held', new)

    def test_no_result_missing_record(self):
        self.assertEqual(verdict(record(), drop='samples.jsonl')['verdict'], 'no result')

    def test_no_result_kill_did_not_land(self):
        def c(d):
            d['alive'] = lambda t, a=d['alive']: a(t) + (['g1'] if t > K else [])
        r = verdict(record(c))
        self.assertEqual(r['verdict'], 'no result', r)

    def test_no_result_watch_too_short(self):
        r = verdict(record(lambda d: d.update(until=K + 500)))
        self.assertEqual(r['verdict'], 'no result', r)

    def test_no_result_moment_missed(self):
        r = verdict(record(lambda d: d['meta'].update(moment='written')))
        self.assertEqual(r['verdict'], 'no result', r)


if __name__ == '__main__':
    unittest.main()
