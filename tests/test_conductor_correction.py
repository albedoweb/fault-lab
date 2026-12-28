"""The corrected judge of the Conductor payment pair (Dec 28, 2026) on copies of a real counted record."""
import contextlib
import copy
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

PAIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'pairs', 'payment-twice-conductor')
COUNTED = os.path.join(PAIR, 'counted')


def load_modules():
    """The pair's code under its own names, without leaving `verdict` or `table` behind for other tests."""
    saved = {n: sys.modules.pop(n) for n in ('table', 'verdict', 'verdict_dec28') if n in sys.modules}
    path, write = list(sys.path), sys.dont_write_bytecode
    sys.path.insert(0, os.path.join(PAIR, 'code'))
    sys.dont_write_bytecode = True
    try:
        import verdict_dec28
        return verdict_dec28
    finally:
        for n in ('table', 'verdict', 'verdict_dec28'):
            sys.modules.pop(n, None)
        sys.modules.update(saved)
        sys.path, sys.dont_write_bytecode = path, write


new = load_modules()


def record(slot):
    with open(os.path.join(COUNTED, slot, 'record.json')) as f:
        return json.load(f)


def no_retry(rec):
    """The run as it would read if the task had never been given out again: one attempt, one payment."""
    r = copy.deepcopy(rec)
    wf = r['workflow']
    wf['tasks'] = wf['tasks'][:1]
    wf['status'] = 'TIMED_OUT'
    wf['tasks'][0]['status'] = 'TIMED_OUT'
    bank = r['bank']
    paid = [c for c in bank['charges'] if c['account'] != 'selfcheck']
    bank['charges'].remove(paid[1])
    order = [q for q in bank['requests'] if not q['key'].startswith('selfcheck-')]
    for q in order[3:]:
        bank['requests'].remove(q)
    return r


def printed(slot, rec):
    with tempfile.TemporaryDirectory() as out:
        shutil.copytree(COUNTED, out, dirs_exist_ok=True)
        with open(os.path.join(out, slot, 'record.json'), 'w') as f:
            json.dump(rec, f)
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            new.main(out)
    lines = text.getvalue().splitlines()
    row = next(x for x in lines if x.startswith(slot + ' '))
    counts = next(x for x in lines if x.startswith(slot.rsplit('-', 1)[0] + ' '))
    return row, counts


class Correction(unittest.TestCase):
    def test_counted_runs_keep_their_words(self):
        for slot in new.table.PLAN:
            rec = record(slot)
            self.assertEqual(new.judge(rec)[0], rec['verdict'][0], slot)

    def test_no_retry_is_counted_and_printed(self):
        rec = no_retry(record('doc-kill-1'))
        self.assertEqual(new.verdict.judge(rec), ('not_usable', 'no retry'))  # the frozen rule leaves it out
        row, counts = printed('doc-kill-1', rec)
        self.assertRegex(row, r'not_usable +-> no_retry .*payments: 1')
        self.assertIn('broken 4, no_retry 1,', counts)

    def test_no_end_is_counted_and_printed(self):
        rec = no_retry(record('doc-kill-1'))
        rec['workflow']['status'] = 'RUNNING'
        row, counts = printed('doc-kill-1', rec)
        self.assertRegex(row, r'not_usable +-> no_end .*payments: 1')
        self.assertIn('no_end 1,', counts)

    def test_a_kill_that_did_not_land_is_not_usable_whatever_followed(self):
        for rec in (record('doc-kill-1'), no_retry(record('doc-kill-1'))):
            rec['kill']['state']['ExitCode'] = 0
            self.assertEqual(new.judge(rec)[0], 'not_usable')
        rec = record('doc-kill-1')
        del rec['kill']
        self.assertEqual(new.judge(rec), ('not_usable', 'no kill'))

    def test_what_the_server_did_after_the_kill_does_not_decide_the_set_up(self):
        rec = no_retry(record('doc-kill-1'))
        after = rec['kill']['server_after']['tasks']
        after[0]['status'] = 'TIMED_OUT'
        self.assertEqual(new.judge(rec)[0], 'no_retry')
        for state in ('COMPLETED', 'FAILED', 'CANCELED', 'SKIPPED'):
            after[0]['status'] = state
            self.assertEqual(new.judge(rec)[0], 'no_retry', state)
        del after[:]  # Conductor shows no task at all: still counted
        self.assertEqual(new.judge(rec)[0], 'no_retry')

    def test_a_report_that_got_in_means_the_fault_did_not_land(self):
        rec = record('doc-kill-1')
        after = rec['kill']['server_after']['tasks'][0]
        after['status'], after['outputData'] = 'COMPLETED', {'chargeId': 'ch_1', 'status': 'charged'}
        self.assertEqual(new.judge(rec)[0], 'not_usable')

    def test_conductor_kept_it_and_did_not_retry_is_counted(self):
        rec = no_retry(record('doc-kill-1'))
        rec['workflow']['status'] = 'COMPLETED'
        rec['workflow']['tasks'][0]['status'] = 'COMPLETED'
        rec['kill']['server_after']['tasks'][0]['status'] = 'COMPLETED'
        row, counts = printed('doc-kill-1', rec)
        self.assertRegex(row, r'-> no_retry .*payments: 1')
        self.assertIn('no_retry 1,', counts)


if __name__ == '__main__':
    unittest.main()
