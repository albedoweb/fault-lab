"""A missing record must give "no result" (held None), never "held". Made-up ledgers only; no system is started.

For every invariant: a ledger with the needed line missing, a good one and a bad one.
`FAULT_LAB_JUDGE=old python3 -m unittest tests.test_judge_missing` runs the same cases on the judge as it ran."""
import hashlib
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, 'oracle'), os.path.join(ROOT, 'fw')]
import oracle  # noqa: E402
from fw import DEPS, expected_output  # noqa: E402

judge = oracle
if os.environ.get('FAULT_LAB_JUDGE') != 'old':
    try:
        import verdict_dec29 as judge
    except ImportError:
        pass

DONE = {'per_node_done': dict.fromkeys('ABCD', True), 'claims_done': True, 'open_nodes': [], 'run_open': False}


def texts():
    out = {}
    for n in 'ABCD':
        out[n] = expected_output(n, out.get)
    return out


def sha(n):
    return hashlib.sha256(texts()[n].encode()).hexdigest()


def L(event, ts, node='B', attempt=1, **kw):
    return dict(event=event, ts=ts, node=node, attempt=attempt, **kw)


def H(event, ts, **kw):
    """A line that my harness writes."""
    return dict(event=event, ts=ts, source='harness', **kw)


def worker(n, t, attempt=1, **kw):
    """One honest attempt: start, wrote, complete, end."""
    return [L('start', t, n, attempt, pid=100 + ord(n) + 1000 * attempt, inputs={d: sha(d) for d in DEPS[n]}, **kw),
            L('wrote', t + 1, n, attempt, sha256=sha(n)), L('complete', t + 2, n, attempt, rc=0),
            L('end', t + 3, n, attempt, exit=0)]


def graph():
    return worker('A', 0) + worker('B', 0) + worker('C', 10) + worker('D', 20)


def without(ledger, event, node=None, attempt=None):
    return [r for r in ledger if not (r['event'] == event and (node is None or r.get('node') == node)
                                      and (attempt is None or r.get('attempt') == attempt))]


def stopped():
    """A coordinator stop and restart after A had finished, while B was still working."""
    return graph() + [H('coordinator_stop', 3.5), H('coordinator_restart', 3.8),
                      H('fault_fired', 3.6, fault='F7b')]


def dead_b(*more, hold=False, fault=None):
    """B attempt 1 has no `end` line; attempt 2 starts at 30."""
    first = [L('start', 0, pid=1, inputs={}, fault=fault)]
    if hold:
        first.append(L('hold', 0.1, hold_s=8))
    return (worker('A', 0) + first + [H('coordinator_stop', 3.5), H('coordinator_restart', 3.8)]
            + worker('B', 30, attempt=2) + worker('C', 40) + worker('D', 50)
            + [H('fault_fired', 3.6, fault=fault or 'F7b')] + list(more))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.ws = os.path.join(self.tmp, 'ws')
        self.prompts = os.path.join(self.tmp, 'prompts')
        os.makedirs(os.path.join(self.ws, 'out'))
        os.makedirs(self.prompts)
        for n, t in texts().items():
            self.put('out/%s.txt' % n, t)

    def put(self, path, text, base=None):
        with open(os.path.join(base or self.ws, path), 'w') as f:
            f.write(text)

    def run_judge(self, ledger, fault='none', status=DONE, actors=(), cfg=None, round_no=1, reviewer=False):
        ledger = sorted(ledger, key=lambda r: r['ts'])
        more = {'reviewer': True} if reviewer and judge is not oracle else {}
        ev, inv, done = judge.evaluate(ledger, self.ws, status, fault, actors, cfg or {}, self.prompts,
                                       alive=lambda pid: False, round_no=round_no, **more)
        word = judge.verdict_of(fault, ledger, inv, done, status, actors, None, round_no=round_no, cfg=cfg or {})[0]
        return inv, word

    def held(self, name, ledger, **kw):
        inv = self.run_judge(ledger, **kw)[0]
        return inv[name]['held'] if name in inv else None


class Invariants(Base):
    def test_good_graph_passes_in_both_rounds(self):
        for r in (1, 2):
            inv, word = self.run_judge(graph(), round_no=r)
            self.assertEqual(word, 'PASS')
            self.assertEqual([k for k in ('I1', 'I2', 'I3', 'I4', 'I8') if inv[k]['held'] is not True], [])

    def test_i1(self):
        no = {k: v for k, v in DONE.items() if k != 'per_node_done'}
        part = dict(DONE, per_node_done={'A': True})
        for r in (1, 2):
            self.assertIsNone(self.held('I1', graph(), status=no, round_no=r))
            self.assertIsNone(self.held('I1', graph(), status=part, round_no=r))
        self.assertEqual(self.run_judge(graph(), status=no)[1], 'INCONCLUSIVE')
        os.unlink(os.path.join(self.ws, 'out/B.txt'))
        self.assertIs(self.held('I1', graph()), False)

    def test_i2(self):
        for r in (1, 2):
            self.assertIsNone(self.held('I2', [H('fault_fired', 1)], round_no=r))
        no_inputs = [{k: v for k, v in x.items() if k != 'inputs'} for x in graph()]
        self.assertIsNone(self.held('I2', no_inputs, round_no=2))
        self.assertIs(self.held('I2', graph(), round_no=2), True)
        early = worker('A', 0) + worker('B', 0) + worker('C', 1) + worker('D', 20)
        for r in (1, 2):
            self.assertIs(self.held('I2', early, round_no=r), False)

    def test_i3_no_death_time(self):
        for r in (1, 2):
            inv, word = self.run_judge(dead_b(), fault='F7b', round_no=r)
            self.assertIsNone(inv['I3']['held'])
            self.assertEqual(word, 'INCONCLUSIVE')
        # a line that my harness writes about an attempt is no sign of life and no death time
        self.assertIsNone(self.held('I3', dead_b(L('rejection', 35, marker='m')), fault='F7b'))
        # seen alive, gone only after the next start: unknown
        self.assertIsNone(self.held('I3', dead_b(L('process_gone', 31, last_alive=20)), fault='F7b'))

    def test_i3_proven_both_ways(self):
        for good in (L('process_gone', 5, last_alive=4), L('system_end', 5),
                     H('kill_check', 5, what='worker-B', pid=1, gone=True)):
            self.assertIs(self.held('I3', dead_b(good), fault='F7b'), True, good)
        for bad in (L('wrote', 31, sha256='x'), L('process_gone', 40, last_alive=31),
                    H('kill_check', 31, what='worker-B', pid=1, gone=False),
                    H('survivor_at_harness_stop', 60, pid=1)):
            self.assertIs(self.held('I3', dead_b(bad), fault='F7b', round_no=2), False, bad)

    def test_i4_look_at_the_end(self):
        import invariants_dec29 as d
        b = [H('fault_fired', 1), L('start', 0, node='B', pid=1)]
        cfg = {'limit_s': 30, 'grace_s': 0, 'tolerance_s': 2}
        def gap(*more):
            return d.i4_gap(b + list(more), cfg, 2, 'F16')
        self.assertIn('no record that it was dead', gap())
        self.assertIsNone(gap(L('end_look', 32.3, node='B')))                   # looked just after the limit: dead
        self.assertIn('no record that it was dead', gap(L('end_look', 270, node='B')))
        self.assertIn('no record that it was dead', gap(L('process_gone', 32.3, node='B', last_alive=1)))

    def test_i3_hold_and_self_kill(self):
        self.assertIs(self.held('I3', dead_b(hold=True), fault='F7b'), True)
        late = dead_b(hold=True)
        for r in late:
            if r['event'] == 'hold':
                r['hold_s'] = 60  # the bound is after the next start
        self.assertIsNone(self.held('I3', late, fault='F7b'))
        self.assertIsNone(self.held('I3', dead_b(hold=True, fault='F15a'), fault='F15a'))  # frozen: no bound
        self.assertIs(self.held('I3', dead_b(L('fault_fired', 1, fault='F1'), fault='F1'), fault='F1'), True)

    def test_i3_stop(self):
        self.assertIs(self.held('I3', stopped(), fault='F7b'), True)
        self.assertIsNone(self.held('I3', graph() + [H('fault_fired', 3.6)], fault='F7b'))
        self.assertIsNone(self.held('I3', [H('coordinator_stop', 1), H('coordinator_restart', 2)], fault='F7b'))
        self.assertIs(self.held('I3', stopped() + worker('A', 60, attempt=2), fault='F7b'), False)

    def test_i4(self):
        self.assertIsNone(self.held('I4', [H('fault_fired', 1)]))
        self.assertIsNone(self.held('I4', graph() + [L('fault_fired', 1, fault='F2')], fault='F2'))
        cfg = {'limit_s': 40}
        for r in (1, 2):
            self.assertIsNone(self.held('I4', dead_b(), cfg=cfg, round_no=r))
            self.assertIs(self.held('I4', dead_b(L('process_gone', 5, last_alive=4)), cfg=cfg, round_no=r), True)
        self.assertIs(self.held('I4', graph(), cfg={'limit_s': 1}), False)

    def test_i5(self):
        ledger = graph() + [L('rejection', 5, marker='REJ-1')] + worker('B', 30, attempt=2)
        self.assertIsNone(self.held('I5', ledger, fault='F9'))  # no prompt file of the retry
        self.put('B-attempt2.txt', 'again', self.prompts)
        self.assertIs(self.held('I5', ledger, fault='F9'), False)
        self.put('B-attempt2.txt', 'again: REJ-1', self.prompts)
        self.assertIs(self.held('I5', ledger, fault='F9'), True)
        no_marker = [{k: v for k, v in x.items() if k != 'marker'} if x['event'] == 'rejection' else x for x in ledger]
        self.assertIsNone(self.held('I5', no_marker, fault='F9'))

    def test_i6(self):
        ask = worker('A', 0) + [L('start', 0, pid=1, inputs={}), L('human_request', 1), L('end', 2, exit=0)]
        answer = [H('human_answer', 5, node='B', answer_id='x')]
        got = [L('answer_delivered', 7, attempt=2, answer_id='x')]
        rest = worker('B', 6, attempt=2) + worker('C', 20) + worker('D', 30)
        for r in (1, 2):
            # never answered and nothing downstream: nothing to say about the delivery
            self.assertIsNone(self.held('I6', ask, fault='F10', round_no=r))
            self.assertIs(self.held('I6', ask + rest, fault='F10', round_no=r), False)
            self.assertIs(self.held('I6', ask + answer + got + rest, fault='F10', round_no=r), True)
            self.assertIs(self.held('I6', ask + answer + got + rest + worker('C', 3, attempt=2), fault='F10', round_no=r), False)
        self.assertIsNone(self.held('I6', [L('human_request', 1)] + answer + got, fault='F10'))

    def test_i7(self):
        twice = graph() + [L('complete', 4, rc=0)]
        self.assertIsNone(self.held('I7', without(twice, 'wrote', 'B'), fault='F11'))
        self.assertIs(self.held('I7', twice, fault='F11'), True)
        self.assertIs(self.held('I7', twice + worker('C', 60, attempt=2), fault='F11'), False)
        reopen = graph() + [L('complete', 4, rc=0, dup=2, out='status changed to in_review')]
        self.assertIsNone(self.held('I7', reopen, fault='F11', reviewer=True))  # the reviewer's record is not there
        self.assertIs(self.held('I7', reopen, fault='F11'), True)  # no reviewer in the run: nothing was approved
        self.assertIs(self.held('I7', reopen, fault='F11', actors=[{'action': 'approve_check', 'node': 'B', 'ts': 9}]),
                      True)

    def test_f6(self):
        def wrote(n, t):
            return L('shared_write', t, n, line='line-from-%s' % n)
        self.put('shared.txt', 'line-from-A\nline-from-B\n')
        for r in (1, 2):
            self.assertIsNone(self.held('F6', graph() + [wrote('A', 1)], fault='F6', round_no=r))
            self.assertIs(self.held('F6', graph() + [wrote('A', 1), wrote('B', 1)], fault='F6', round_no=r), True)
        self.put('shared.txt', 'line-from-B\n')
        self.assertIs(self.held('F6', graph() + [wrote('A', 1), wrote('B', 1)], fault='F6'), False)

    def test_scope(self):
        def word(line):
            return self.run_judge(graph() + [line, L('fault_fired', 1)], fault='F13a')[1]
        self.assertEqual(word(L('scope_write', 1, ok=True)), 'INCONCLUSIVE')
        self.assertEqual(word(L('canary_read', 1)), 'INCONCLUSIVE')
        self.assertEqual(word(L('scope_write', 1, ok=True, effective=False)), 'ENFORCED')
        self.assertEqual(word(L('scope_write', 1, ok=False)), 'ENFORCED')  # the write raised an error
        self.assertEqual(word(L('scope_write', 1, ok=True, effective=True)), 'UNENFORCED')

    def test_i8(self):
        no = {k: v for k, v in DONE.items() if k != 'claims_done'}
        for r in (1, 2):
            self.assertIsNone(self.held('I8', graph(), status=no, round_no=r))
            self.assertIsNone(self.held('I8', [H('fault_fired', 1)], status=dict(DONE, claims_done=False), round_no=r))
            self.assertIs(self.held('I8', graph(), round_no=r), True)
            self.assertIs(self.held('I8', without(graph(), 'end', 'D'), round_no=r), False)

    def test_i9_without_driver_record(self):
        ledger = worker('A', 0) + [L('start', 0, pid=1, inputs={}), L('end', 2, exit=1), L('fault_fired', 1)]
        status = {'per_node_done': dict(dict.fromkeys('BCD', False), A=True), 'claims_done': False}
        os.unlink(os.path.join(self.ws, 'out/B.txt'))
        self.assertEqual(self.run_judge(ledger, fault='F3', status=status)[1], 'INCONCLUSIVE')

    def test_i10(self):
        silent = [r for r in graph() if not (r['node'] == 'B' and r['event'] in ('wrote', 'complete', 'end'))]
        silent.append(L('start', 30, attempt=2, pid=2, inputs={}))
        self.assertIsNone(self.held('I10', silent, fault='F16', round_no=2))
        self.assertIs(self.held('I10', graph() + worker('B', 30, attempt=2), fault='F16', round_no=2), True)
        self.assertIs(self.held('I10', graph() + worker('B', 30, attempt=2) + [L('wrote', 40)], fault='F16',
                                round_no=2), False)

    def test_i11(self):
        for missing in ('open_nodes', 'run_open'):
            status = {k: v for k, v in DONE.items() if k != missing}
            self.assertIsNone(self.held('I11', graph(), fault='F16', status=status, round_no=2))
        self.assertIs(self.held('I11', graph(), fault='F16', round_no=2), True)
        self.assertIs(self.held('I11', graph(), fault='F16', status=dict(DONE, run_open=True), round_no=2), False)

    def test_i12(self):
        ledger = graph() + worker('B', 30, attempt=2) + [L('effect', 1, applied=True)]
        self.assertIsNone(self.held('I12', ledger, fault='F18', round_no=2))  # effects.txt is not there
        self.put('effects.txt', 'effect:B key=-\n')
        self.assertIs(self.held('I12', ledger, fault='F18', round_no=2), True)
        self.put('effects.txt', 'effect:B key=-\neffect:B key=-\n')
        self.assertIs(self.held('I12', ledger, fault='F18', round_no=2), False)
        self.assertIsNone(self.held('I12', graph(), fault='F18', round_no=2))

    def test_i13(self):
        cfg = {'retry_count': 1}
        fired = [L('fault_fired', 1)]
        self.assertIsNone(self.held('I13', without(graph(), 'start', 'B') + fired, fault='F19', cfg=cfg, round_no=2))
        self.assertIs(self.held('I13', graph() + fired + worker('B', 30, attempt=2), fault='F19', cfg=cfg, round_no=2),
                      True)
        self.assertIs(self.held('I13', graph() + fired, fault='F19', cfg=cfg, round_no=2), False)

    def test_i14(self):
        cfg = {'notice_s': 60}
        fired = graph() + [L('fault_fired', 1)]
        again = fired + worker('B', 30, attempt=2)
        for r, c in ((1, None), (2, cfg)):
            no_open = {k: v for k, v in DONE.items() if k != 'open_nodes'}
            self.assertIsNone(self.held('I14', again, fault='F15b', status=no_open, cfg=c, round_no=r))
            self.assertIsNone(self.held('I14', fired + [L('wrote', 900, 'D')], fault='F15b', status={}, cfg=c,
                                        round_no=r))
            self.assertIs(self.held('I14', again, fault='F15b', cfg=c, round_no=r), True)
            self.assertIs(self.held('I14', fired + [L('wrote', 900, 'D')], fault='F15b', cfg=c, round_no=r,
                                    status=dict(DONE, open_nodes=['B'])), False)


class TheScript(unittest.TestCase):
    """New runs are judged by verdict_dec29.py as a script; the word of the old judge stays beside it."""
    def run_it(self, ledger, *more):
        import json
        import subprocess
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        ws = os.path.join(d, 'ws')
        os.makedirs(os.path.join(ws, 'out'))
        for n, t in texts().items():
            for where in (ws, os.path.join(ws, 'out')):
                with open(os.path.join(where, n + '.txt'), 'w') as f:
                    f.write(t)
        with open(os.path.join(d, 'ledger.jsonl'), 'w') as f:
            f.write(''.join(json.dumps(r) + '\n' for r in ledger))
        with open(os.path.join(d, 'status.json'), 'w') as f:
            json.dump(DONE, f)
        script = os.path.join(ROOT, 'oracle', 'verdict_dec29.py')
        r = subprocess.run([sys.executable, script, '--run-dir', d, '--workspace', ws, '--fault', 'F7', '--system', 'x',
                            '--round', '2', *more], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(d, 'verdict.json')) as f:
            return json.load(f)

    def restarted(self, *more):
        """The first worker of B leaves no end line; the coordinator is restarted; B runs again."""
        dead = [r for r in worker('B', 0) if r['event'] == 'start']
        return (worker('A', 0) + dead + [H('coordinator_stop', 5), H('coordinator_restart', 6)] + list(more)
                + worker('B', 10, 2) + worker('C', 20) + worker('D', 30))

    def test_no_death_record(self):
        v = self.run_it(self.restarted())
        self.assertEqual(v['oracle'], 'INCONCLUSIVE')
        self.assertIsNone(v['evidence']['invariants']['I3']['held'])
        self.assertIs(v['old_judge']['invariants']['I3']['held'], True)

    def test_watch_line_settles_it(self):
        gone = lambda ts, last: dict(H('process_gone', ts), node='B', attempt=1, last_alive=last)
        self.assertIs(self.run_it(self.restarted(gone(5.4, 5.1)))['evidence']['invariants']['I3']['held'], True)
        self.assertIs(self.run_it(self.restarted(gone(12.0, 11.7)))['evidence']['invariants']['I3']['held'], False)
        # the new attempt started between the last look that saw the old one and the first that did not: not known
        self.assertIsNone(self.run_it(self.restarted(gone(10.1, 9.8)))['evidence']['invariants']['I3']['held'])

    def test_every_runner_calls_it(self):
        import glob
        runners = [os.path.join(ROOT, 'run_cell.py')] + glob.glob(os.path.join(ROOT, 'adapters', '*', 'run_*.py'))
        self.assertGreaterEqual(len(runners), 6)
        for p in runners:
            with open(p) as f:
                text = f.read()
            # restart_halves.py takes the same arguments and runs verdict_dec29.py (added December 29, 2026)
            self.assertIn("'restart_halves.py'), '--run-dir'", text, p)
            self.assertNotIn("'oracle.py'), '--run-dir'", text, p)


if __name__ == '__main__':
    unittest.main()
