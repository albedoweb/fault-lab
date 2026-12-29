"""The two halves of I3 (oracle/restart_halves.py): made-up ledgers for every word, then the script on a made-up run."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, 'oracle'), os.path.join(ROOT, 'fw'), os.path.dirname(os.path.abspath(__file__))]
import restart_halves as halves_of  # noqa: E402
from test_judge_missing import DONE, H, L, dead_b, texts, worker  # noqa: E402

VALID = dict.fromkeys('ABCD', True)
STOP = [H('coordinator_stop', 3.5), H('coordinator_restart', 3.8)]
RUNNING_B = [L('start', 0, pid=1, inputs={}), L('wrote', 6), L('end', 7, exit=0)]  # still working at the kill


def got(ledger, valid=VALID):
    h = halves_of.halves(ledger, valid)
    return h['finished_work'], h['two_workers']


class Words(unittest.TestCase):
    def test_both_halves_tested(self):
        self.assertEqual(got(worker('A', 0) + RUNNING_B + STOP), ('kept', 'none'))

    def test_no_step_had_finished(self):
        self.assertEqual(got([L('start', 0, 'A', pid=2), L('end', 8, 'A', exit=0)] + RUNNING_B + STOP),
                         ('not tested', 'none'))

    def test_failed_step_is_not_finished_work(self):
        a = [L('start', 0, 'A', pid=2), L('wrote', 1, 'A'), L('end', 2, 'A', exit=1)]
        self.assertEqual(got(a + RUNNING_B + STOP)[0], 'not tested')

    def test_redone(self):
        self.assertEqual(got(worker('A', 0) + RUNNING_B + STOP + worker('A', 10, 2)), ('broken', 'none'))

    def test_lost(self):
        self.assertEqual(got(worker('A', 0) + RUNNING_B + STOP, dict(VALID, A=False))[0], 'broken')

    def test_validity_not_known(self):
        self.assertEqual(got(worker('A', 0) + RUNNING_B + STOP, {})[0], 'not tested')

    def test_no_restart_line(self):
        self.assertEqual(got(worker('A', 0) + RUNNING_B + STOP[:1]), ('not tested', 'not known'))

    def test_no_stop(self):
        self.assertEqual(got(worker('A', 0) + RUNNING_B), ('not tested', 'not tested'))

    def test_no_step_working_at_the_kill(self):
        self.assertEqual(got(worker('A', 0) + worker('B', 0) + [H('coordinator_stop', 5), H('coordinator_restart', 6)]),
                         ('kept', 'not tested'))

    def test_two_seen(self):
        self.assertEqual(got(worker('A', 0) + RUNNING_B + STOP + worker('B', 5, 2))[1], 'seen')

    def test_two_not_known(self):
        self.assertEqual(got(dead_b())[1], 'not known')

    def test_no_start_line(self):
        self.assertEqual(got(STOP)[1], 'not known')

    def test_hold_past_the_kill_is_working(self):
        self.assertTrue(halves_of.working_at_kill(dead_b(hold=True)))
        self.assertFalse(halves_of.working_at_kill(dead_b()))


class Sentence(unittest.TestCase):
    def runs(self, *kept):
        return [{'finished_work': 'kept' if k else 'not tested', 'two_workers': 'none'} for k in kept]

    def test_all_tested(self):
        self.assertIsNone(halves_of.card_sentence(self.runs(1, 1, 1)))

    def test_one_of_three(self):
        self.assertEqual(halves_of.card_sentence(self.runs(1, 0, 0)),
                         'Only 1 of these 3 runs tested whether finished work is kept: in the other 2 no step had finished '
                         'at the kill. All 3 tested that no step gets two workers.')

    def test_none_of_three(self):
        self.assertEqual(halves_of.card_sentence(self.runs(0, 0, 0)),
                         'No run tested whether finished work is kept: no step had finished at the kill. All 3 tested that '
                         'no step gets two workers.')


class TheScript(unittest.TestCase):
    """For a new run: the word and `held` of verdict_dec29.py, the detail by the two halves."""
    def run_it(self, script, ledger):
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
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'oracle', script), '--run-dir', d, '--workspace', ws,
                            '--fault', 'F7', '--system', 'x', '--round', '2'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(d, 'verdict.json')) as f:
            return json.load(f)

    def test_empty_run(self):
        from test_judge_missing import sha
        running = [L('start', 0, 'A', pid=2, inputs={}), L('wrote', 6, 'A', sha256=sha('A')), L('end', 7, 'A', exit=0),
                   L('start', 0, pid=1, inputs={}), L('wrote', 6, sha256=sha('B')), L('end', 7, exit=0)]
        ledger = running + STOP + worker('C', 10) + worker('D', 20)
        was, now = self.run_it('verdict_dec29.py', ledger), self.run_it('restart_halves.py', ledger)
        self.assertEqual(was['evidence']['invariants']['I3']['detail'], halves_of.OLD)
        i3 = now['evidence']['invariants']['I3']
        self.assertEqual(i3['detail'], 'keeping finished work not tested: no step had finished at the kill, '
                                       'no two live workers')
        self.assertEqual((now['oracle'], i3['held']), (was['oracle'], was['evidence']['invariants']['I3']['held']))
        self.assertEqual(now['evidence']['restart_halves'], {'finished_work': 'not tested', 'two_workers': 'none'})


if __name__ == '__main__':
    unittest.main()
