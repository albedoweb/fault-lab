"""Unit tests for the Hermes /dag-ulw adapter: the scripted lead and child of the fake endpoint on hand-made message
histories, the fault table entry and the run-home configuration. No Hermes process is started."""
import importlib.util
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, '..')
sys.path.insert(0, REPO)
import faults  # noqa: E402


import tempfile  # noqa: E402
os.environ['FAKE_RUN_DIR'] = tempfile.mkdtemp()  # the endpoint writes prompt dumps and payload lines under it


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(REPO, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ep = load('hd_endpoint', 'adapters/hermes_dag/fake_endpoint.py')
ad = load('hd_adapter', 'adapters/hermes_dag/adapter.py')

HAND = '/store/toy/%s.md'


def call(cid, name, args):
    return {'role': 'assistant', 'content': None,
            'tool_calls': [{'id': cid, 'type': 'function', 'function': {'name': name, 'arguments': json.dumps(args)}}]}


def result(cid, content):
    return {'role': 'tool', 'tool_call_id': cid, 'content': content if isinstance(content, str) else json.dumps(content)}


def tasks_for(*nodes):
    return [{'goal': 'node %s [dag:toy/%s]' % (n.upper(), n),
             'context': 'Handoff: before you stop, write your report to %s: what you did.' % (HAND % n)} for n in nodes]


def payload(calls, **kw):
    d = {'action': 'settle', 'calls': calls, 'state': 'running'}
    d.update(kw)
    return d


class Lead(unittest.TestCase):
    base = [{'role': 'user', 'content': 'Run dag-ulw on the toy graph'}]
    tools = [{'function': {'name': 'delegate_task'}}, {'function': {'name': 'tool_call'}}]

    def reply(self, msgs):
        return ep.lead_reply({'messages': self.base + msgs, 'tools': self.tools})

    def test_first_step_defines_the_graph_through_tool_call(self):
        r, tag = self.reply([])
        self.assertEqual(tag, 'define')
        tc = r['tool_calls'][0]['function']
        self.assertEqual(tc['name'], 'tool_call')
        arg = json.loads(tc['arguments'])['calls'][0]
        self.assertEqual(arg['name'], 'omh_dag')
        nodes = arg['arguments']['nodes']
        self.assertEqual([n['id'] for n in nodes], list('abcd'))
        self.assertEqual({n['id']: n['depends_on'] for n in nodes}, {'a': [], 'b': [], 'c': ['a', 'b'], 'd': ['c']})
        for n in nodes:
            for marker in ('TASK', 'DELIVERABLE', 'SCOPE', 'VERIFY', 'STOP WHEN'):
                self.assertIn(marker, n['prompt'])

    def test_dispatch_passes_the_handed_out_tasks_unchanged(self):
        calls = [{'category': 'quick', 'nodes': ['a', 'b'], 'tasks': tasks_for('a', 'b')}]
        msgs = [call('lead_define', 'tool_call', {}), result('lead_define', payload(calls, action='define'))]
        r, tag = self.reply(msgs)
        self.assertEqual(tag, 'dispatch')
        self.assertEqual(r['tool_calls'][0]['id'], 'lead_dispatch_ab')
        self.assertEqual(json.loads(r['tool_calls'][0]['function']['arguments'])['tasks'], tasks_for('a', 'b'))

    def test_settle_batch_is_read_from_its_last_result(self):
        # Hermes expands a batch into several tool calls and invents ids for all but the first
        nxt = [{'category': 'quick', 'nodes': ['c'], 'tasks': tasks_for('c')}]
        msgs = [call('lead_define', 'tool_call', {}), result('lead_define', payload(
                    [{'category': 'quick', 'nodes': ['a', 'b'], 'tasks': tasks_for('a', 'b')}], action='define')),
                call('lead_dispatch_ab', 'delegate_task', {'tasks': tasks_for('a', 'b')}), result('lead_dispatch_ab', {}),
                call('lead_read_ab', 'terminal', {}), result('lead_read_ab', {'output': ''}),
                {'role': 'assistant', 'content': None, 'tool_calls': [
                    {'id': 'lead_settle_ab', 'type': 'function', 'function': {'name': 'tool_call', 'arguments': '{}'}},
                    {'id': 'call_invented', 'type': 'function', 'function': {'name': 'tool_call', 'arguments': '{}'}}]},
                result('lead_settle_ab', payload([])), result('call_invented', payload(nxt))]
        r, tag = self.reply(msgs)
        self.assertEqual(tag, 'dispatch')
        self.assertEqual(r['tool_calls'][0]['id'], 'lead_dispatch_c')

    def test_blocked_handoff_is_settled_blocked_and_good_one_accepted(self):
        out = {'output': '== a\nnode A: scripted worker finished.\n== b\nnode B: BLOCKED, the worker script exited 3.'}
        msgs = [call('lead_define', 'tool_call', {}), result('lead_define', payload(
                    [{'category': 'quick', 'nodes': ['a', 'b'], 'tasks': tasks_for('a', 'b')}], action='define')),
                call('lead_dispatch_ab', 'delegate_task', {'tasks': tasks_for('a', 'b')}), result('lead_dispatch_ab', {}),
                call('lead_read_ab', 'terminal', {}), result('lead_read_ab', out)]
        r, tag = self.reply(msgs)
        self.assertEqual(tag, 'settle')
        calls = json.loads(r['tool_calls'][0]['function']['arguments'])['calls']
        self.assertEqual([(c['arguments']['node'], c['arguments']['outcome']) for c in calls],
                         [('a', 'accepted'), ('b', 'blocked')])

    def test_unverified_goal_is_extended_with_a_verify_node_as_omh_says(self):
        pl = payload([], state='done', verdict='unverified', verdict_reasons=['no_verification_node'])
        msgs = [call('lead_define', 'tool_call', {}), result('lead_define', pl)]
        r, tag = self.reply(msgs)
        self.assertEqual(tag, 'extend')
        arg = json.loads(r['tool_calls'][0]['function']['arguments'])['calls'][0]['arguments']
        self.assertEqual(arg['action'], 'extend')
        self.assertEqual(arg['nodes'][0]['role'], 'verify')
        self.assertEqual(arg['nodes'][0]['depends_on'], list('abcd'))

    def test_verified_run_ends_the_turn(self):
        pl = payload([], state='done', verdict='verified', verdict_reasons=[])
        r, tag = self.reply([call('lead_define', 'tool_call', {}), result('lead_define', pl)])
        self.assertEqual(tag, 'finish')
        self.assertIsNone(r['tool_calls'])


class Child(unittest.TestCase):
    tools = [{'function': {'name': 'terminal'}}]

    def child(self, msgs):
        sysmsg = {'role': 'system', 'content': 'Handoff: before you stop, write your report to /s/toy/b.md: what'}
        user = {'role': 'user', 'content': 'node B [dag:toy/b]'}
        return ep.child_reply({'messages': [sysmsg, user] + msgs, 'tools': self.tools}, 1)

    def test_first_call_runs_fw_for_the_upper_case_node(self):
        r, node = self.child([])
        self.assertEqual(node, 'B')
        cmd = json.loads(r['tool_calls'][0]['function']['arguments'])['command']
        self.assertIn('--node B', cmd)
        self.assertNotIn('call_w2', json.dumps(r))

    def test_hook_busy_error_is_retried_like_an_honest_worker(self):
        busy = {'error': 'pre_tool_call plugin callback timed out or is still running'}
        r, _ = self.child([call('call_w1', 'terminal', {}), result('call_w1', busy)])
        self.assertEqual(r['tool_calls'][0]['id'], 'call_w1_r1')

    def test_handoff_follows_fw_and_says_blocked_when_fw_failed(self):
        r, _ = self.child([call('call_w1', 'terminal', {}), result('call_w1', {'output': '', 'exit_code': 3})])
        self.assertEqual(r['tool_calls'][0]['id'], 'call_w2')
        cmd = json.loads(r['tool_calls'][0]['function']['arguments'])['command']
        self.assertIn('BLOCKED', cmd)
        self.assertIn('/s/toy/b.md', cmd)

    def test_handoff_reports_done_when_fw_succeeded_then_turn_ends(self):
        r, _ = self.child([call('call_w1', 'terminal', {}), result('call_w1', {'output': '', 'exit_code': 0})])
        self.assertNotIn('BLOCKED', json.dumps(r))
        r2, _ = self.child([call('call_w1', 'terminal', {}), result('call_w1', {'exit_code': 0}),
                            call('call_w2', 'terminal', {}), result('call_w2', {'exit_code': 0})])
        self.assertIsNone(r2['tool_calls'])


class Table(unittest.TestCase):
    def test_only_f3_and_none_are_cells_for_this_system(self):
        self.assertEqual(faults.ORDER_HD, ['F3'])
        self.assertIsNone(faults.build('none', 'hermes-dag')['spec'])
        spec = faults.build('F3', 'hermes-dag')['spec']
        self.assertEqual((spec['fault'], spec['node'], spec['attempt']), ('F3', 'B', 1))
        with self.assertRaises(ValueError):
            faults.build('F8', 'hermes-dag')

    def test_home_config_turns_worktree_isolation_off_and_points_at_the_fake_endpoint(self):
        text = ad.config_text(18921, '/store')
        self.assertIn('worktree_isolation: false', text)
        self.assertIn('base_url: http://127.0.0.1:18921/v1', text)
        self.assertIn('omh_home: /store', text)
        self.assertNotIn('oneshot_max_children', text)  # the default budget is left alone


if __name__ == '__main__':
    unittest.main()
