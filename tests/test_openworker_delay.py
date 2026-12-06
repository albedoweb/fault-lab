"""Tests for the OpenWorker F10 timing options (--ow-model-delay, --ow-human-delay; amendment A3, prepared, not run):
the cell plan, the lead's missing cap and the wait summary. No system is run."""
import importlib.util
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'fw'))
AD = os.path.join(ROOT, 'adapters', 'openworker')


def load(name, fname):
    spec = importlib.util.spec_from_file_location(name, os.path.join(AD, fname))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ad = load('ow_adapter_delay', 'adapter.py')
fe = load('ow_fake_endpoint_delay', 'fake_endpoint.py')
import faults  # noqa: E402


class PlanTests(unittest.TestCase):
    def test_defaults_are_unchanged(self):
        p = faults.build('F10', 'openworker')
        self.assertEqual(p['cell']['answer_delay_s'], {'B': 8, 'default': 0})
        self.assertEqual(p['cell']['max_waits'], 85)
        self.assertEqual(p['drive'], {'idle_limit': 25})
        for k in ('model_delay_s', 'human_delay_s'):
            self.assertNotIn(k, p['cell'])

    def test_both_options(self):
        p = faults.build('F10', 'openworker', model_delay=2.0, human_delay=60.0)
        c = p['cell']
        self.assertEqual(c['model_delay_s'], 2.0)
        self.assertEqual(c['human_delay_s'], 60.0)
        self.assertEqual(c['answer_delay_s'], {'B': 60.0, 'default': 0})
        self.assertEqual(c['max_waits'], faults.OW_UNCAPPED_WAITS)
        self.assertGreaterEqual(p['drive']['timeout'], 60 + 60)
        self.assertGreaterEqual(p['drive']['idle_limit'], 60 + 10)

    def test_model_delay_alone_keeps_the_human_at_8(self):
        p = faults.build('F10', 'openworker', model_delay=2.0)
        self.assertEqual(p['cell']['answer_delay_s'], {'B': 8, 'default': 0})
        self.assertEqual(p['drive'], {'idle_limit': 25})
        self.assertEqual(p['cell']['max_waits'], faults.OW_UNCAPPED_WAITS)

    def test_other_cells_ignore_the_options(self):
        p = faults.build('F9', 'openworker', model_delay=2.0, human_delay=60.0)
        self.assertNotIn('model_delay_s', p['cell'])

    def test_uncapped_lead_keeps_waiting(self):
        def call(name, args, cid):
            return {'type': 'function_call', 'call_id': cid, 'name': name, 'arguments': json.dumps(args)}

        def out(cid, text):
            return {'type': 'function_call_output', 'call_id': cid, 'output': text}
        items = [{'role': 'user', 'content': 'go'}]
        for x in 'AB':
            items += [call('team_spawn', {'agent_id': x}, 'call_spawn_' + x), out('call_spawn_' + x, '{"created":true}')]
        for i in range(500):
            items += [call('team_wait_agent', {'agent_ids': ['A', 'B']}, 'w%d' % i), out('w%d' % i, '{"parked":true}')]
        self.assertEqual(fe.lead_reply(items, {})['kind'], 'text')   # the default cap of 24 still ends it
        cell = faults.build('F10', 'openworker', human_delay=60.0)['cell']
        self.assertEqual(fe.lead_reply(items, cell)['name'], 'team_wait_agent')


class SummaryTests(unittest.TestCase):
    LED = [{'ts': 100.0, 'event': 'human_request', 'node': 'B'}, {'ts': 160.0, 'event': 'human_answer', 'node': 'B'}]

    def log(self, ts, who='lead'):
        return [{'t': t, 'who': who} for t in ts]

    def test_rate_while_waiting(self):
        log = self.log([90, 101, 103, 105, 159, 170]) + self.log([120], 'child-A')
        s = ad.wait_summary(log, self.LED, {'model_calls': 40, 'limits': {'maxModelCalls': 100}})
        self.assertEqual(s['waited_s'], 60.0)
        self.assertEqual(s['lead_calls_while_waiting'], 4)
        self.assertEqual(s['lead_calls_per_minute'], 4.0)
        self.assertEqual(s['endpoint_calls_total'], 7)
        self.assertFalse(s['budget_exhausted'])
        self.assertFalse(s['budget_ran_out_before_answer'])

    def test_budget_ran_out_before_the_answer(self):
        s = ad.wait_summary(self.log([101, 110, 150]), self.LED,
                            {'model_calls': 100, 'limits': {'maxModelCalls': 100}, 'stop_reason': 'model_calls'})
        self.assertTrue(s['budget_exhausted'])
        self.assertTrue(s['budget_ran_out_before_answer'])
        self.assertEqual(s['budget_stop_reason'], 'model_calls')

    def test_budget_used_up_but_after_the_answer(self):
        s = ad.wait_summary(self.log([101, 170]), self.LED, {'model_calls': 100, 'limits': {'maxModelCalls': 100}})
        self.assertTrue(s['budget_exhausted'])
        self.assertFalse(s['budget_ran_out_before_answer'])

    def test_no_answer_means_the_wait_runs_to_the_last_call(self):
        s = ad.wait_summary(self.log([101, 111]), self.LED[:1], {'model_calls': 100, 'limits': {'maxModelCalls': 100}})
        self.assertEqual(s['waited_s'], 11.0)
        self.assertTrue(s['budget_ran_out_before_answer'])

    def test_missing_data_is_none_not_zero(self):
        s = ad.wait_summary([], [], None)
        self.assertIsNone(s['lead_calls_while_waiting'])
        self.assertIsNone(s['lead_calls_per_minute'])
        self.assertIsNone(s['budget_exhausted'])
        self.assertIsNone(s['budget_ran_out_before_answer'])


class CliTests(unittest.TestCase):
    def test_options_are_wired(self):
        src = open(os.path.join(ROOT, 'run_cell.py')).read()
        self.assertIn("'--model-delay'", src)
        self.assertIn("'--human-delay'", src)
        ow = open(os.path.join(AD, 'run_ow.py')).read()
        self.assertIn('FAULT_LAB_OW_MODEL_DELAY', ow)
        self.assertIn('FAULT_LAB_OW_HUMAN_DELAY', ow)


if __name__ == '__main__':
    unittest.main()
