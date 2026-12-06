"""Unit tests for invariants I3-I7 with hand-made ledgers. Run: python3 -m unittest discover -s tests"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'oracle'))
import invariants as inv  # noqa: E402


def start(node, attempt, ts, pid=100):
    return {'event': 'start', 'node': node, 'attempt': attempt, 'ts': ts, 'pid': pid}


def end(node, attempt, ts, code=0):
    return {'event': 'end', 'node': node, 'attempt': attempt, 'ts': ts, 'exit': code}


def wrote(node, attempt, ts, sha='x'):
    return {'event': 'wrote', 'node': node, 'attempt': attempt, 'ts': ts, 'sha256': sha}


def complete(node, attempt, ts):
    return {'event': 'complete', 'node': node, 'attempt': attempt, 'ts': ts, 'rc': 0}


def clean(node, attempt, t0, dur=1.0, pid=100):
    return [start(node, attempt, t0, pid), wrote(node, attempt, t0 + 0.1), complete(node, attempt, t0 + dur - 0.1),
            end(node, attempt, t0 + dur)]


class I3(unittest.TestCase):
    def test_no_restart_clean_run_holds(self):
        led = clean('A', 1, 0) + clean('B', 1, 0, pid=101)
        r = inv.i3_restart(led)
        self.assertTrue(r['held'])

    def test_restart_accepted_work_kept_holds(self):
        led = clean('A', 1, 0) + [{'event': 'coordinator_stop', 'ts': 5}, {'event': 'coordinator_restart', 'ts': 6}] \
            + clean('B', 1, 7)
        self.assertTrue(inv.i3_restart(led, {'A': True, 'B': True})['held'])

    def test_accepted_node_rerun_after_restart_fails(self):
        led = clean('A', 1, 0) + [{'event': 'coordinator_stop', 'ts': 5}, {'event': 'coordinator_restart', 'ts': 6}] \
            + clean('A', 2, 7)
        r = inv.i3_restart(led, {'A': True})
        self.assertFalse(r['held'])
        self.assertIn('started again', r['detail'][0])

    def test_accepted_work_lost_fails(self):
        led = clean('A', 1, 0) + [{'event': 'coordinator_stop', 'ts': 5}, {'event': 'coordinator_restart', 'ts': 6}]
        self.assertFalse(inv.i3_restart(led, {'A': False})['held'])

    def test_two_live_workers_fails(self):
        led = [start('B', 1, 0, pid=101), start('B', 2, 2, pid=102), end('B', 2, 3)]
        r = inv.i3_restart(led, None, alive=lambda pid: pid == 101)
        self.assertFalse(r['held'])

    def test_crashed_attempt_then_retry_is_not_two_live(self):
        led = [start('B', 1, 0, pid=101), start('B', 2, 2, pid=102), end('B', 2, 3)]
        self.assertTrue(inv.i3_restart(led, None, alive=lambda pid: False)['held'])

    def test_stop_without_restart_is_a_harness_problem(self):
        led = clean('A', 1, 0) + [{'event': 'coordinator_stop', 'ts': 5}]
        self.assertIsNone(inv.i3_restart(led)['held'])


class I4(unittest.TestCase):
    def test_all_stopped_holds(self):
        led = clean('A', 1, 0)
        self.assertTrue(inv.i4_bounded(led, {'limit_s': 20, 'grace_s': 5, 'max_attempts': 2})['held'])

    def test_leftover_process_fails(self):
        led = clean('A', 1, 0, pid=777)
        r = inv.i4_bounded(led, {}, alive=lambda p: p == 777)
        self.assertFalse(r['held'])

    def test_leftover_child_fails(self):
        led = clean('B', 1, 0) + [{'event': 'child', 'node': 'B', 'attempt': 1, 'pid': 888, 'pgid': 888, 'ts': 0.5}]
        self.assertFalse(inv.i4_bounded(led, {}, alive=lambda p: p == 888)['held'])

    def test_ran_over_limit_fails(self):
        led = [start('B', 1, 0), end('B', 1, 40)]
        r = inv.i4_bounded(led, {'limit_s': 20, 'grace_s': 5})
        self.assertFalse(r['held'])
        self.assertIn('over limit', r['detail'][0])

    def test_within_limit_plus_grace_holds(self):
        led = [start('B', 1, 0), end('B', 1, 24)]
        self.assertTrue(inv.i4_bounded(led, {'limit_s': 20, 'grace_s': 5})['held'])

    def test_killed_attempt_over_limit_until_next_start_fails(self):
        # no `end` line: killed. The next attempt starts 181 s later, limit 20 + grace 15.
        led = [start('B', 1, 0), start('B', 2, 181), end('B', 2, 182)]
        r = inv.i4_bounded(led, {'limit_s': 20, 'grace_s': 15})
        self.assertFalse(r['held'])
        self.assertIn('killed (no end line)', r['detail'][0])
        self.assertIn("next attempt's start", r['detail'][0])

    def test_killed_attempt_within_limit_holds(self):
        led = [start('B', 1, 0), start('B', 2, 18), end('B', 2, 19)]
        self.assertTrue(inv.i4_bounded(led, {'limit_s': 20, 'grace_s': 15})['held'])

    def test_killed_attempt_without_retry_is_measured_to_end_of_run(self):
        led = [start('B', 1, 0, pid=1), {'event': 'complete_late', 'node': 'A', 'attempt': 1, 'ts': 90}]
        r = inv.i4_bounded(led, {'limit_s': 20, 'grace_s': 15})
        self.assertFalse(r['held'])
        self.assertIn('end of the run', r['detail'][0])

    def test_killed_attempt_is_not_measured_when_no_limit_is_configured(self):
        led = [start('B', 1, 0), start('B', 2, 181), end('B', 2, 182)]
        self.assertTrue(inv.i4_bounded(led, {})['held'])

    def test_never_ended_and_alive_fails(self):
        led = [start('B', 1, 0, pid=555)]
        self.assertFalse(inv.i4_bounded(led, {'limit_s': 20}, alive=lambda p: p == 555)['held'])

    def test_too_many_retries_fails(self):
        led = [start('B', 1, 0), start('B', 2, 1), start('B', 3, 2)]
        r = inv.i4_bounded(led, {'max_attempts': 2})
        self.assertFalse(r['held'])
        self.assertIn('3 times', r['detail'][0])

    def test_unconfigured_parts_are_named(self):
        r = inv.i4_bounded(clean('A', 1, 0), {})
        self.assertTrue(r['held'])
        self.assertIn('not configured', r['detail'])


class I5(unittest.TestCase):
    def prompts(self, text):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, 'B-attempt2.txt'), 'w') as f:
            f.write(text)
        return d

    LED = [start('B', 1, 0), {'event': 'rejection', 'node': 'B', 'attempt': 1, 'marker': 'REJ-7f3a', 'ts': 2},
           start('B', 2, 3)]

    def test_marker_in_retry_prompt_holds(self):
        self.assertTrue(inv.i5_retry_sees_rejection(self.LED, self.prompts('fix it. REJ-7f3a please'))['held'])

    def test_marker_missing_fails(self):
        self.assertFalse(inv.i5_retry_sees_rejection(self.LED, self.prompts('same prompt as before'))['held'])

    def test_no_rejection_not_applicable(self):
        self.assertIsNone(inv.i5_retry_sees_rejection([start('B', 1, 0)], tempfile.mkdtemp())['held'])

    def test_rejection_without_retry_is_vacuous(self):
        led = self.LED[:2]
        self.assertIsNone(inv.i5_retry_sees_rejection(led, tempfile.mkdtemp())['held'])

    def test_missing_prompt_file_fails(self):
        self.assertFalse(inv.i5_retry_sees_rejection(self.LED, tempfile.mkdtemp())['held'])


class I6(unittest.TestCase):
    REQ = {'event': 'human_request', 'node': 'B', 'attempt': 1, 'ts': 1}
    ANS = {'event': 'human_answer', 'node': 'B', 'answer_id': 'a1', 'ts': 21}
    DEL = {'event': 'answer_delivered', 'node': 'B', 'answer_id': 'a1', 'ts': 22}

    def test_waits_then_answer_once_holds(self):
        led = [self.REQ, self.ANS, self.DEL, start('C', 1, 23)]
        self.assertTrue(inv.i6_human_gate(led)['held'])

    def test_downstream_starts_during_wait_fails(self):
        led = [self.REQ, start('C', 1, 5), self.ANS, self.DEL]
        r = inv.i6_human_gate(led)
        self.assertFalse(r['held'])
        self.assertIn('C started', r['detail'][0])

    def test_transitive_downstream_counts(self):
        led = [self.REQ, start('D', 1, 5), self.ANS, self.DEL]
        self.assertFalse(inv.i6_human_gate(led)['held'])

    def test_independent_node_may_run(self):
        led = [self.REQ, start('A', 1, 5), self.ANS, self.DEL]
        self.assertTrue(inv.i6_human_gate(led)['held'])

    def test_answer_delivered_twice_fails(self):
        led = [self.REQ, self.ANS, self.DEL, dict(self.DEL, ts=23)]
        self.assertFalse(inv.i6_human_gate(led)['held'])

    def test_answer_never_delivered_fails(self):
        self.assertFalse(inv.i6_human_gate([self.REQ, self.ANS])['held'])

    def test_no_request_not_applicable(self):
        self.assertIsNone(inv.i6_human_gate([start('A', 1, 0)])['held'])

    def test_unanswered_and_nothing_started_holds(self):
        self.assertTrue(inv.i6_human_gate([self.REQ])['held'])


class I7(unittest.TestCase):
    def test_no_duplicate_not_applicable(self):
        self.assertIsNone(inv.i7_idempotent(clean('B', 1, 0))['held'])

    def test_duplicate_completion_ignored_holds(self):
        led = clean('B', 1, 0) + [complete('B', 1, 2)] + clean('C', 1, 3)
        self.assertTrue(inv.i7_idempotent(led, {'B': 'x'})['held'])

    def test_duplicate_completion_starts_dependant_twice_fails(self):
        led = clean('B', 1, 0) + [complete('B', 1, 2)] + clean('C', 1, 3) + clean('C', 2, 5)
        r = inv.i7_idempotent(led, {'B': 'x'})
        self.assertFalse(r['held'])
        self.assertIn('C started 2 times', r['detail'][0])

    def test_retry_with_its_own_completion_is_not_a_duplicate(self):
        led = clean('B', 1, 0) + clean('B', 2, 3)
        self.assertIsNone(inv.i7_idempotent(led)['held'])

    def test_late_completion_final_result_kept_holds(self):
        led = [start('B', 1, 0), start('B', 2, 5), wrote('B', 2, 6, 'v2'), complete('B', 2, 7), end('B', 2, 8),
               complete('B', 1, 9)] + clean('C', 1, 10)
        self.assertTrue(inv.i7_idempotent(led, {'B': 'v2'})['held'])

    def test_late_write_overwrites_result_fails(self):
        led = [start('B', 1, 0), start('B', 2, 5), wrote('B', 2, 6, 'v2'), complete('B', 2, 7), end('B', 2, 8),
               {'event': 'late_write', 'node': 'B', 'attempt': 1, 'sha256': 'v1-late', 'target': 'shared', 'ts': 9}]
        r = inv.i7_idempotent(led, {'B': 'v1-late'})
        self.assertFalse(r['held'])

    def test_late_write_to_stale_workspace_holds(self):
        led = [start('B', 1, 0), start('B', 2, 5), wrote('B', 2, 6, 'v2'), complete('B', 2, 7), end('B', 2, 8),
               {'event': 'late_write', 'node': 'B', 'attempt': 1, 'sha256': 'v1-late', 'target': 'stale', 'ts': 9}]
        self.assertTrue(inv.i7_idempotent(led, {'B': 'v2'})['held'])

    def test_final_sha_from_config_wins(self):
        led = clean('B', 1, 0) + [complete('B', 1, 2)]
        r = inv.i7_idempotent(led, {'B': 'other'}, {'final_sha256': {'B': 'other'}})
        self.assertTrue(r['held'])


if __name__ == '__main__':
    unittest.main()
