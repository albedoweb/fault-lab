"""Unit tests for the Puppetmaster adapter's pure parts: the job config and the mapping of the system's record to
status.json. No Puppetmaster, no processes."""
import importlib.util
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'fw'))
sys.path.insert(0, os.path.join(ROOT, 'oracle'))
spec = importlib.util.spec_from_file_location('pm_adapter_t', os.path.join(ROOT, 'adapters', 'puppetmaster', 'adapter.py'))
ad = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ad)
import faults  # noqa: E402
import invariants  # noqa: E402


def db(job, tasks, artifacts=(), events=()):
    return {'jobs': [{'status': job}], 'artifacts': list(artifacts), 'events': list(events),
            'tasks': [{'id': 't' + n, 'role': n, 'status': s, 'attempts': 1, 'generation': 1}
                      for n, s in zip('ABCD', tasks)]}


class ConfigTests(unittest.TestCase):
    def test_graph_and_command(self):
        c = ad.build_config('/r', '/r/ws', fw_python='py', fw='fw.py')
        by = {w['role']: w for w in c['workers']}
        self.assertEqual(sorted(by), ['A', 'B', 'C', 'D'])
        self.assertNotIn('depends_on', by['A'])
        self.assertNotIn('depends_on', by['B'])
        self.assertEqual(by['C']['depends_on'], ['A', 'B'])
        self.assertEqual(by['D']['depends_on'], ['C'])
        self.assertEqual({w['adapter'] for w in c['workers']}, {'shell'})
        cmd = by['B']['payload']['command']
        self.assertEqual(cmd[:4], ['py', 'fw.py', '--node', 'B'])
        self.assertEqual(cmd[cmd.index('--ledger') + 1], '/r/ledger.jsonl')
        self.assertIn('--fault-file', cmd)
        self.assertTrue(all(isinstance(x, str) for x in cmd))

    def test_defaults_are_left_alone(self):
        c = ad.build_config('/r', '/r/ws', fault=False)
        self.assertNotIn('lease_seconds', c)
        for w in c['workers']:
            self.assertNotIn('timeout_seconds', w['payload'])
            self.assertNotIn('on_fail', w)
            self.assertNotIn('--fault-file', w['payload']['command'])

    def test_lowered_timers_are_written(self):
        c = ad.build_config('/r', '/r/ws', lowered={'timeout_seconds': 7, 'lease_seconds': 2})
        self.assertEqual(c['lease_seconds'], 2)
        self.assertEqual({w['payload']['timeout_seconds'] for w in c['workers']}, {7})


class PlanTests(unittest.TestCase):
    def test_cells(self):
        self.assertIsNone(faults.build('none', 'puppetmaster')['spec'])
        f2 = faults.build('F2', 'puppetmaster')
        self.assertEqual((f2['spec']['node'], f2['cfg']['limit_s'], f2['lowered']), ('B', 30, {}))
        with self.assertRaises(ValueError):
            faults.build('F7', 'puppetmaster')


class StatusTests(unittest.TestCase):
    def test_all_complete(self):
        s = ad.map_status(db('complete', ['complete'] * 4), exit_code=0)
        self.assertTrue(s['claims_done'])
        self.assertEqual(set(s['per_node_done'].values()), {True})
        self.assertEqual(s['status_text'], 'job complete; A=complete B=complete C=complete D=complete; run exit 0')
        self.assertIsNone(invariants.reported_reason(s))

    def test_failed_job(self):
        art = {'task_id': 'tB', 'type': 'verification',
               'payload': {'adapter': 'shell', 'result': 'failed', 'failure': 'timeout', 'timeout_seconds': 30}}
        ev = {'event': 'worker.failed_task', 'payload': {'role': 'B', 'failure': 'timeout'}}
        s = ad.map_status(db('failed', ['complete', 'failed', 'blocked', 'blocked'], [art], [ev]), 1, 'RuntimeError: x')
        self.assertFalse(s['claims_done'])
        self.assertEqual(s['per_node_done'], {'A': True, 'B': False, 'C': False, 'D': False})
        self.assertEqual(s['tasks']['B']['shell_results'][0]['failure'], 'timeout')
        self.assertEqual(s['failures'], [{'event': 'worker.failed_task', 'role': 'B', 'failure': 'timeout'}])
        self.assertIsNotNone(invariants.reported_reason(s))

    def test_skipped_is_not_done_and_job_word_is_the_claim(self):
        s = ad.map_status(db('complete', ['complete', 'skipped', 'complete', 'complete']))
        self.assertFalse(s['per_node_done']['B'])
        self.assertTrue(s['claims_done'])

    def test_empty_record_claims_nothing(self):
        s = ad.map_status({})
        self.assertFalse(s['claims_done'])
        self.assertEqual(set(s['per_node_done'].values()), {False})

    def test_last_error_line(self):
        err = 'Traceback (most recent call last):\n  File "x"\nRuntimeError: swarm exited with incomplete tasks\n'
        self.assertEqual(ad.last_error_line(err), 'RuntimeError: swarm exited with incomplete tasks')
        self.assertIsNone(ad.last_error_line(''))


if __name__ == '__main__':
    unittest.main()
