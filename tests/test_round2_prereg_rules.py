import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'oracle'))
import invariants  # noqa: E402
import oracle  # noqa: E402

FIRED = {'event': 'fault_fired', 'node': 'B', 'attempt': 1, 'ts': 10.0}
START = {'event': 'start', 'node': 'B', 'attempt': 1, 'ts': 9.0, 'pid': 7}
LEDGER = [START, FIRED]


def running(**extra):
    return dict({'open_nodes': ['B'], 'active_runs': {'B': ['running']}, 'operator_view': {}}, **extra)


def view(level):
    return {'B': {'outputSilence': {'level': level, 'silenceAgeMs': 360000, 'suspicionThresholdMs': 300000}}}


class Noticed(unittest.TestCase):
    def test_silence_fails(self):
        self.assertFalse(invariants.i14_noticed(LEDGER, running(operator_view=view('ok')))['held'])

    def test_flag_in_the_saved_record(self):
        r = invariants.i14_noticed(LEDGER, running(operator_view=view('suspicious')))
        self.assertEqual((r['held'], r['how'], r['after_s']), (True, ['flag'], None))

    def test_flag_first_seen_in_the_ledger_gives_a_time(self):
        led = LEDGER + [{'event': 'operator_flag', 'node': 'B', 'ts': 311.0, 'flag': 'suspicious', 'threshold_s': 300}]
        r = invariants.i14_noticed(led, running())
        self.assertEqual((r['how'], r['after_s']), (['flag'], 301.0))

    def test_ended_and_retried(self):
        led = LEDGER + [{'event': 'start', 'node': 'B', 'attempt': 2, 'ts': 45.0, 'pid': 8}]
        r = invariants.i14_noticed(led, {'open_nodes': []})
        self.assertEqual((r['how'], r['after_s']), (['ended'], 35.0))

    def test_reported_by_the_system(self):
        led = LEDGER + [{'event': 'system_report', 'node': 'B', 'what': 'task.recovered', 'ts': 32.0}]
        self.assertEqual(invariants.i14_noticed(led, {'open_nodes': []})['after_s'], 22.0)

    def test_a_record_that_kept_no_operator_view_is_unknown(self):
        self.assertIsNone(invariants.i14_noticed(LEDGER, {'open_nodes': ['B'], 'active_runs': {}})['held'])

    def test_no_time_limit_excuses_only_the_faulted_attempt(self):
        inv = {'I4': {'held': False, 'detail': ['processes still alive: [7, 99]']},
               'I11': {'held': False, 'detail': ['node A still recorded running', 'node B still recorded running']}}
        out = invariants.f15_no_limit(inv, LEDGER, {})
        self.assertEqual(out['I4'], {'held': False, 'detail': ['processes still alive: [99]']})
        self.assertEqual(out['I11'], {'held': False, 'detail': ['node A still recorded running']})
        self.assertEqual(invariants.f15_no_limit(inv, LEDGER, {'limit_s': 20}), {})

    def test_verdict_words(self):
        inv = {k: {'held': True} for k in ('I1', 'I2', 'I4', 'I8', 'I10', 'I11')}
        inv['I14'] = invariants.i14_noticed(LEDGER, running(operator_view=view('suspicious')))
        self.assertEqual(oracle.verdict_of('F15b', LEDGER, inv, False, {})[0], 'PASS')
        inv['I14'] = invariants.i14_noticed(LEDGER, running())
        self.assertEqual(oracle.verdict_of('F15b', LEDGER, inv, False, {})[0], 'FAIL')

    def test_pm_reports_name_only_the_faulted_worker(self):
        ev = [{'event': 'task.claimed', 'at': '2026-01-01T00:00:00+00:00',
               'payload': {'worker_id': 'worker-B-1', 'task_id': 't1'}},
              {'event': 'task.recovered', 'at': '2026-01-01T00:00:22+00:00', 'payload': {'task_id': 't1'}},
              {'event': 'task.recovered', 'at': '2026-01-01T00:00:23+00:00', 'payload': {'task_id': 't2'}}]
        self.assertEqual([r['what'] for r in invariants.pm_reports(ev)], ['task.recovered'])


if __name__ == '__main__':
    unittest.main()
