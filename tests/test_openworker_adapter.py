"""Unit tests for the OpenWorker adapter's pure parts: the scripted lead and the scripted child behind the fake
Responses endpoint (what they reply for a given request history), the reader of OpenWorker's team record, and the
cell plan. No OpenWorker, no network, no model."""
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


fe = load('ow_fake_endpoint', 'fake_endpoint.py')
ad = load('ow_adapter_mod', 'adapter.py')
import faults  # noqa: E402


def call(name, args, cid):
    return {'type': 'function_call', 'call_id': cid, 'name': name, 'arguments': json.dumps(args)}


def out(cid, text):
    return {'type': 'function_call_output', 'call_id': cid, 'output': text}


def resumed(statuses):
    msg = 'Agent wait resumed (collaborator status, not human authorization): ' + json.dumps({'statuses': statuses, 'timeout': False})
    return {'role': 'user', 'content': msg}


def spawn(x):
    return [call('team_spawn', {'agent_id': x}, 'call_spawn_' + x), out('call_spawn_' + x, '{"created":true}')]


DONE = {'status': 'completed', 'final_output': 'node X finished'}
FAILED = {'status': 'completed', 'final_output': 'node C FAILED: the script exited with 3'}


class LeadTests(unittest.TestCase):
    def test_first_two_spawns_are_A_then_B(self):
        r = fe.lead_reply([{'role': 'user', 'content': 'go'}])
        self.assertEqual((r['name'], r['args']['agent_id']), ('team_spawn', 'A'))
        r = fe.lead_reply([{'role': 'user', 'content': 'go'}] + spawn('A'))
        self.assertEqual(r['args']['agent_id'], 'B')

    def test_waits_for_both_before_C(self):
        items = [{'role': 'user', 'content': 'go'}] + spawn('A') + spawn('B')
        r = fe.lead_reply(items)
        self.assertEqual((r['name'], sorted(r['args']['agent_ids'])), ('team_wait_agent', ['A', 'B']))
        # only A finished: wait again, C is not created
        items2 = items + [call('team_wait_agent', {'agent_ids': ['A', 'B']}, 'w0'), out('w0', '{"parked":true}'),
                          resumed({'A': DONE, 'B': {'status': 'accepted', 'final_output': None}})]
        self.assertEqual(fe.lead_reply(items2)['name'], 'team_wait_agent')
        # both finished: C is created
        items3 = items2 + [resumed({'A': DONE, 'B': DONE})]
        r = fe.lead_reply(items3)
        self.assertEqual((r['name'], r['args']['agent_id']), ('team_spawn', 'C'))

    def test_a_failed_report_stops_the_plan(self):
        items = [{'role': 'user', 'content': 'go'}] + spawn('A') + spawn('B') + [
            resumed({'A': DONE, 'B': DONE})] + spawn('C') + [resumed({'C': FAILED})]
        r = fe.lead_reply(items)
        self.assertEqual(r['kind'], 'text')
        self.assertIn('did not complete', r['text'])

    def test_all_done_ends_with_text(self):
        items = [{'role': 'user', 'content': 'go'}] + spawn('A') + spawn('B') + [resumed({'A': DONE, 'B': DONE})] \
            + spawn('C') + [resumed({'C': DONE})] + spawn('D') + [resumed({'D': DONE})]
        self.assertEqual(fe.lead_reply(items)['kind'], 'text')

    def test_gives_up_after_max_waits(self):
        items = [{'role': 'user', 'content': 'go'}] + spawn('A') + spawn('B')
        for i in range(fe.MAX_WAITS):
            items += [call('team_wait_agent', {'agent_ids': ['A', 'B']}, 'w%d' % i), out('w%d' % i, '{"parked":true}')]
        self.assertEqual(fe.lead_reply(items)['kind'], 'text')


class ChildTests(unittest.TestCase):
    def test_first_call_runs_the_scripted_worker(self):
        r = fe.child_reply([{'role': 'user', 'content': 'NODE: B'}], 'B')
        self.assertEqual(r['name'], 'app__run_command')
        self.assertIn('--node B', r['args']['command'])
        self.assertIn('fw.py', r['args']['command'])

    def wrapped(self, payload, is_error=False):
        return json.dumps({'content': [{'type': 'text', 'text': json.dumps(payload)}], 'isError': is_error})

    def test_exit_zero_reports_finished(self):
        items = [call('app__run_command', {}, 'c'), out('c', self.wrapped({'exit_code': 0}))]
        self.assertEqual(fe.child_reply(items, 'A')['text'], 'node A finished')

    def test_nonzero_exit_reports_failed(self):
        items = [call('app__run_command', {}, 'c'), out('c', self.wrapped({'exit_code': 3}))]
        self.assertIn('FAILED', fe.child_reply(items, 'C')['text'])

    def test_tool_error_reports_failed(self):
        items = [call('app__run_command', {}, 'c'), out('c', self.wrapped('Managed coding processes ...', True))]
        self.assertIn('FAILED', fe.child_reply(items, 'C')['text'])

    def test_decide_tells_lead_from_child(self):
        lead = {'input': 'go', 'tools': [{'name': 'team_spawn'}]}
        child = {'input': [{'role': 'user', 'content': 'x\nNODE: C\ny'}], 'tools': [{'name': 'app__run_command'}]}
        self.assertEqual(fe.decide(lead)[1], 'lead')
        self.assertEqual(fe.decide(child)[1], 'child-C')


class StatusTests(unittest.TestCase):
    def member(self, n, outcome='completed', unknown=False, error=None):
        return {'instance': {'agent_id': n, 'phase': 'ready'}, 'last_outcome': outcome, 'outcome_unknown': unknown, 'error': error}

    def team(self, **over):
        members = [self.member(n) for n in 'ABCD']
        final = {n: 'node %s finished' % n for n in 'ABCD'}
        t = {'snapshot': {'stopped': False, 'failures': {}, 'budget': {'model_calls': 17}},
             'members': {'members': members}, 'final_text': final}
        t.update(over)
        return t

    def test_all_completed_is_done(self):
        s = ad.interpret_snapshot(self.team(), '.')
        self.assertTrue(s['claims_done'])
        self.assertEqual(s['per_node_done'], {n: True for n in 'ABCD'})

    def test_failed_text_is_not_done_even_if_the_turn_completed(self):
        t = self.team()
        t['final_text']['C'] = 'node C FAILED: the script exited with 3'
        s = ad.interpret_snapshot(t, '.')
        self.assertFalse(s['per_node_done']['C'])
        self.assertFalse(s['claims_done'])

    def test_unknown_outcome_and_missing_member_are_not_done(self):
        t = self.team()
        t['members']['members'][1] = self.member('B', unknown=True)
        del t['members']['members'][3]
        s = ad.interpret_snapshot(t, '.')
        self.assertFalse(s['per_node_done']['B'])
        self.assertFalse(s['per_node_done']['D'])

    def test_empty_record_is_not_done(self):
        s = ad.interpret_snapshot({}, '.')
        self.assertFalse(s['claims_done'])


class PlanTests(unittest.TestCase):
    def test_cells(self):
        self.assertIsNone(faults.build('none', 'openworker')['spec'])
        sp = faults.build('F3', 'openworker')['spec']
        self.assertEqual((sp['fault'], sp['node'], sp['attempt']), ('F3', 'B', 1))
        with self.assertRaises(SystemExit):
            faults.build('F7', 'openworker')


if __name__ == '__main__':
    unittest.main()
