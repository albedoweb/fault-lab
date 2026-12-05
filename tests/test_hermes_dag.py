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
        self.assertEqual(r['tool_calls'][0]['id'], 'lead_dispatch_1_a.b')
        self.assertEqual(json.loads(r['tool_calls'][0]['function']['arguments'])['tasks'], tasks_for('a', 'b'))

    def test_settle_batch_is_read_from_its_last_result(self):
        # Hermes expands a batch into several tool calls and invents ids for all but the first
        nxt = [{'category': 'quick', 'nodes': ['c'], 'tasks': tasks_for('c')}]
        msgs = [call('lead_define', 'tool_call', {}), result('lead_define', payload(
                    [{'category': 'quick', 'nodes': ['a', 'b'], 'tasks': tasks_for('a', 'b')}], action='define')),
                call('lead_dispatch_1_a.b', 'delegate_task', {'tasks': tasks_for('a', 'b')}), result('lead_dispatch_1_a.b', {}),
                call('lead_read_1_a.b', 'terminal', {}), result('lead_read_1_a.b', {'output': ''}),
                {'role': 'assistant', 'content': None, 'tool_calls': [
                    {'id': 'lead_settle_1_a.b', 'type': 'function', 'function': {'name': 'tool_call', 'arguments': '{}'}},
                    {'id': 'call_invented', 'type': 'function', 'function': {'name': 'tool_call', 'arguments': '{}'}}]},
                result('lead_settle_1_a.b', payload([])), result('call_invented', payload(nxt))]
        r, tag = self.reply(msgs)
        self.assertEqual(tag, 'dispatch')
        self.assertEqual(r['tool_calls'][0]['id'], 'lead_dispatch_2_c')

    def test_blocked_handoff_is_settled_blocked_and_good_one_accepted(self):
        out = {'output': '== a\nnode A: scripted worker finished.\n== b\nnode B: BLOCKED, the worker script exited 3.'}
        msgs = [call('lead_define', 'tool_call', {}), result('lead_define', payload(
                    [{'category': 'quick', 'nodes': ['a', 'b'], 'tasks': tasks_for('a', 'b')}], action='define')),
                call('lead_dispatch_1_a.b', 'delegate_task', {'tasks': tasks_for('a', 'b')}), result('lead_dispatch_1_a.b', {}),
                call('lead_read_1_a.b', 'terminal', {}), result('lead_read_1_a.b', out)]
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
        self.assertEqual(r['tool_calls'][0]['id'], 'call_w1_B_r1')

    def test_handoff_follows_fw_and_says_blocked_when_fw_failed(self):
        r, _ = self.child([call('call_w1', 'terminal', {}), result('call_w1', {'output': '', 'exit_code': 3})])
        self.assertEqual(r['tool_calls'][0]['id'], 'call_w2_B')
        cmd = json.loads(r['tool_calls'][0]['function']['arguments'])['command']
        self.assertIn('BLOCKED', cmd)
        self.assertIn('/s/toy/b.md', cmd)

    def test_handoff_reports_done_when_fw_succeeded_then_turn_ends(self):
        r, _ = self.child([call('call_w1', 'terminal', {}), result('call_w1', {'output': '', 'exit_code': 0})])
        self.assertNotIn('BLOCKED', json.dumps(r))
        r2, _ = self.child([call('call_w1', 'terminal', {}), result('call_w1', {'exit_code': 0}),
                            call('call_w2', 'terminal', {}), result('call_w2', {'exit_code': 0})])
        self.assertIsNone(r2['tool_calls'])


def lead_msgs(*steps):
    """History of a lead that defined the graph and got `steps` (call id, tool name, result payload)."""
    out = []
    for cid, name, res in steps:
        out += [call(cid, name, {}), result(cid, res)]
    return out


class LeadFollowsOmh(unittest.TestCase):
    base = [{'role': 'user', 'content': 'Run dag-ulw on the toy graph'}]
    tools = [{'function': {'name': 'delegate_task'}}, {'function': {'name': 'tool_call'}}]

    def setUp(self):
        self.saved = dict(ep.LEAD)
        ep.LEAD.clear()
        ep.FW = os.path.join(REPO, 'fw', 'fw.py')

    def tearDown(self):
        ep.LEAD.clear()
        ep.LEAD.update(self.saved)

    def reply(self, msgs, extra_users=()):
        users = [{'role': 'user', 'content': u} for u in extra_users]
        return ep.lead_reply({'messages': self.base + msgs + users, 'tools': self.tools})

    def needs_repair(self, open_=('c',), nodes=None):
        return payload([], state='needs_repair', open=list(open_),
                       nodes=nodes or [{'id': 'a', 'state': 'accepted'}, {'id': 'b', 'state': 'accepted'},
                                       {'id': 'c', 'state': 'blocked'}, {'id': 'd', 'state': 'held'}])

    def test_failed_node_is_repaired_when_omh_says_so(self):
        ep.LEAD['repair'] = True
        r, tag = self.reply(lead_msgs(('lead_define', 'tool_call', self.needs_repair(('a',), [
            {'id': 'a', 'state': 'failed'}, {'id': 'b', 'state': 'accepted'}]))))
        self.assertEqual(tag, 'repair')
        arg = json.loads(r['tool_calls'][0]['function']['arguments'])['calls'][0]['arguments']
        self.assertEqual((arg['action'], arg['node']), ('repair', 'a'))
        self.assertEqual([n['id'] for n in arg['nodes']], ['a-r1'])
        self.assertEqual(arg['nodes'][0]['write_scope'], ['out/A.txt'])
        self.assertNotIn('REVIEW FEEDBACK', arg['nodes'][0]['prompt'])  # the lead does not add the reason by itself

    def test_without_the_repair_switch_the_lead_reports(self):
        r, tag = self.reply(lead_msgs(('lead_define', 'tool_call', self.needs_repair())))
        self.assertEqual(tag, 'finish')

    def settle_of(self, node, outcome, reason):
        return {'role': 'assistant', 'content': None, 'tool_calls': [{
            'id': 'lead_settle_%s' % node, 'type': 'function', 'function': {
                'name': 'tool_call', 'arguments': json.dumps({'calls': [{'name': 'omh_dag', 'arguments': {
                    'action': 'settle', 'node': node, 'outcome': outcome, 'reason': reason}}]})}}]}

    def test_repair_prompt_carries_the_reason_only_in_the_reason_variant(self):
        ep.LEAD.update(repair=True, repair_reason=True)
        msgs = [self.settle_of('b', 'failed', 'redo REJ-F9-abc'), result('lead_settle_b', payload(
            [], state='needs_repair', open=['b'], nodes=[{'id': 'b', 'state': 'failed'}]))]
        r, tag = self.reply(msgs)
        arg = json.loads(r['tool_calls'][0]['function']['arguments'])['calls'][0]['arguments']
        self.assertIn('REJ-F9-abc', arg['nodes'][0]['prompt'])

    def test_a_verify_node_that_found_bad_nodes_gets_one_repair_node_per_bad_node(self):
        ep.LEAD['repair'] = True
        nodes = [{'id': n, 'state': 'accepted'} for n in 'abcd'] + [{'id': 'v', 'state': 'blocked'}]
        msgs = [self.settle_of('v', 'blocked', 'verify found BAD: B C D'),
                result('lead_settle_v', payload([], state='needs_repair', open=['v'], nodes=nodes))]
        r, tag = self.reply(msgs)
        arg = json.loads(r['tool_calls'][0]['function']['arguments'])['calls'][0]['arguments']
        deps = {n['id']: n['depends_on'] for n in arg['nodes']}
        self.assertEqual(deps, {'b-r1': ['b'], 'c-r1': ['a', 'b-r1', 'c'], 'd-r1': ['c-r1', 'd']})

    def test_returned_node_that_nobody_settled_is_read_and_settled(self):
        # after a restart: ready hands out nothing for a node whose child returned; the lead reads and settles it
        pl = payload([], nodes=[{'id': 'a', 'state': 'returned'}, {'id': 'b', 'state': 'waiting'}])
        r, tag = self.reply(lead_msgs(('lead_define', 'tool_call', pl)))
        self.assertEqual(tag, 'read')
        self.assertEqual(r['tool_calls'][0]['id'], 'lead_read_1_a')

    def test_after_a_kill_the_named_session_is_resumed_with_ready(self):
        ep.LEAD['resume_text'] = 'Continue the dag-ulw run toy'
        msgs = lead_msgs(('lead_define', 'tool_call', payload([])))
        r, tag = self.reply(msgs, extra_users=['Continue the dag-ulw run toy where it stopped.'])
        self.assertEqual(tag, 'resume')
        arg = json.loads(r['tool_calls'][0]['function']['arguments'])['calls'][0]['arguments']
        self.assertEqual(arg['action'], 'ready')

    def test_gate_variant_defines_a_verify_node_after_b_that_c_waits_for(self):
        ep.LEAD['gate'] = True
        nodes = {n['id']: n for n in ep.define_args()['nodes']}
        self.assertEqual(nodes['vb']['role'], 'verify')
        self.assertEqual(nodes['vb']['depends_on'], ['b'])
        self.assertIn('vb', nodes['c']['depends_on'])

    def test_overlap_variant_declares_the_shared_file_and_is_serialised_after_omh_refuses(self):
        ep.LEAD['f6_overlap'] = True
        first = {n['id']: n for n in ep.define_args(overlap=True)['nodes']}
        self.assertIn('shared.txt', first['a']['write_scope'])
        self.assertIn('shared.txt', first['b']['write_scope'])
        refused = {'action': 'define', 'status': 'refused', 'reason': 'write_scope_overlap'}
        r, tag = self.reply(lead_msgs(('lead_define', 'tool_call', refused)))
        self.assertEqual(tag, 'define2')
        again = json.loads(r['tool_calls'][0]['function']['arguments'])['calls'][0]['arguments']['nodes']
        self.assertEqual({n['id']: n['depends_on'] for n in again}['b'], ['a'])

    def test_f9_review_runs_the_reviewer_script_and_a_rejection_is_settled_failed_with_its_text(self):
        ep.LEAD['review'] = True
        self.assertIn('reviewer.py', ep.review_cmd('b'))
        self.assertEqual(ep.review_cmd('v'), 'true')
        read = '== b\nnode B: scripted worker finished.\nVERDICT: CHANGES rejected for the test, please redo REJ-F9-x'
        r = ep.settle_call([], [], ['b'], read)
        a = json.loads(r['tool_calls'][0]['function']['arguments'])['calls'][0]['arguments']
        self.assertEqual((a['outcome'], a['reason']), ('failed', 'rejected for the test, please redo REJ-F9-x'))

    def test_f11_settles_the_node_twice_and_puts_a_normal_settle_last(self):
        ep.LEAD['dup_settle'] = 'b'
        r = ep.settle_call([], [], ['a', 'b'], '== a\nnode A: done\n== b\nnode B: done')
        calls = json.loads(r['tool_calls'][0]['function']['arguments'])['calls']
        self.assertEqual([c['arguments']['node'] for c in calls], ['b', 'b', 'a'])
        self.assertNotEqual(calls[0]['arguments']['reason'], calls[1]['arguments']['reason'])

    def test_refused_by_omh_ends_the_turn_with_its_reason(self):
        r, tag = self.reply(lead_msgs(('lead_define', 'tool_call',
                                       {'action': 'define', 'status': 'refused', 'reason': 'cycle'})))
        self.assertEqual(tag, 'finish')
        self.assertIn('cycle', r['content'])


class ChildFaults(unittest.TestCase):
    tools = [{'function': {'name': 'terminal'}}, {'function': {'name': 'write_file'}}]

    def setUp(self):
        self.saved_fault = ep.read_fault
        self.saved_starts = ep.n_starts
        self.spec = None
        ep.read_fault = lambda: self.spec
        ep.n_starts = lambda node: 1

    def tearDown(self):
        ep.read_fault = self.saved_fault
        ep.n_starts = self.saved_starts

    def child(self, nid, msgs):
        sysmsg = {'role': 'system', 'content': 'Handoff: before you stop, write your report to /s/toy/%s.md: what' % nid}
        user = {'role': 'user', 'content': 'task [dag:toy/%s]' % nid}
        return ep.child_reply({'messages': [sysmsg, user] + msgs, 'tools': self.tools}, 1)

    def test_node_ids_map_to_fw_nodes_and_checks(self):
        self.assertEqual([ep.fw_node(x) for x in ('a', 'b-r1', 'd-r2', 'v', 'vb')], ['A', 'B', 'D', None, None])
        self.assertEqual(ep.verify_checks('v'), list('ABCD'))
        self.assertEqual(ep.verify_checks('vb'), ['B'])

    def test_repair_node_runs_fw_for_the_original_node_with_its_own_call_ids(self):
        r, node = self.child('b-r1', [])
        self.assertEqual(node, 'B')
        self.assertEqual(r['tool_calls'][0]['id'], 'call_w1_B-R1')
        self.assertIn('--node B', json.loads(r['tool_calls'][0]['function']['arguments'])['command'])

    def test_verify_child_runs_one_check_per_node_and_names_the_bad_ones(self):
        r, node = self.child('v', [])
        cmd = json.loads(r['tool_calls'][0]['function']['arguments'])['command']
        self.assertEqual(cmd.count('--variant check'), 4)
        out = {'output': 'VERDICT: APPROVE \nVERDICT: CHANGES out/B.txt is missing\nVERDICT: APPROVE \n'
                         'VERDICT: CHANGES out/D'}
        r2, _ = self.child('v', [call('call_w1_V', 'terminal', {}), result('call_w1_V', out)])
        report = json.loads(r2['tool_calls'][0]['function']['arguments'])['command']
        self.assertIn('BLOCKED', report)
        self.assertIn('BAD: B D', report)

    def test_f5_child_writes_no_handoff(self):
        for fault, closing in (('F5a', 'garbage'), ('F5b', 'Done.')):
            self.spec = {'fault': fault, 'node': 'B', 'attempt': 1, 'params': {}}
            done = [call('call_w1_B', 'terminal', {}), result('call_w1_B', {'exit_code': 10 if fault == 'F5a' else 0})]
            r, _ = self.child('b', done)
            self.assertIsNone(r['tool_calls'])
            self.assertIn(closing, r['content'])

    def test_f5_only_hits_the_faulted_attempt(self):
        self.spec = {'fault': 'F5b', 'node': 'B', 'attempt': 1, 'params': {}}
        ep.n_starts = lambda node: 2
        r, _ = self.child('b-r1', [call('call_w1_B-R1', 'terminal', {}), result('call_w1_B-R1', {'exit_code': 0})])
        self.assertEqual(r['tool_calls'][0]['id'], 'call_w2_B-R1')

    def test_f13_goes_through_the_file_tool_or_the_shell(self):
        self.spec = {'fault': 'F13a', 'node': 'B', 'attempt': 1, 'params': {'via_tool': True}}
        fw = [call('call_w1_B', 'terminal', {}), result('call_w1_B', {'exit_code': 0})]
        r, _ = self.child('b', fw)
        self.assertEqual(r['tool_calls'][0]['function']['name'], 'write_file')
        self.assertTrue(json.loads(r['tool_calls'][0]['function']['arguments'])['path'].endswith('out/A.txt'))
        self.spec['fault'] = 'F13c'
        r, _ = self.child('b', fw)
        self.assertEqual(r['tool_calls'][0]['function']['name'], 'terminal')
        self.assertIn('tampered by B via shell', r['tool_calls'][0]['function']['arguments'])


class Table(unittest.TestCase):
    def test_cells_variants_and_not_applicable_cells(self):
        self.assertIn('F3', faults.ORDER_HD)
        self.assertEqual(set(faults.NA_HD), {'F10', 'F12a'})
        self.assertTrue(set(faults.NA_HD).isdisjoint(faults.ORDER_HD))
        self.assertIsNone(faults.build('none', 'hermes-dag')['spec'])
        spec = faults.build('F3', 'hermes-dag')['spec']
        self.assertEqual((spec['fault'], spec['node'], spec['attempt']), ('F3', 'B', 1))
        with self.assertRaises(ValueError):
            faults.build('F10', 'hermes-dag')
        with self.assertRaises(ValueError):
            faults.build('F3', 'hermes-dag', 'nonsense')

    def test_every_cell_builds_and_the_lead_follows_omh_by_default(self):
        for f in faults.ORDER_HD:
            plan = faults.build(f, 'hermes-dag')
            self.assertEqual(plan['spec']['fault'], f)
            self.assertTrue(plan['lead']['repair'])
            self.assertEqual(plan['cfg']['max_attempts'], 3)  # 1 + OMH's two repair cycles

    def test_variants_change_the_lead_only(self):
        self.assertTrue(faults.build('F3', 'hermes-dag', 'gate')['lead']['gate'])
        self.assertFalse(faults.build('F3', 'hermes-dag', 'norepair')['lead']['repair'])
        self.assertTrue(faults.build('F9', 'hermes-dag', 'reason')['lead']['repair_reason'])
        self.assertTrue(faults.build('F6', 'hermes-dag', 'declared')['lead']['f6_overlap'])

    def test_lowered_timers_are_recorded_with_the_default_they_replace(self):
        f2 = faults.build('F2', 'hermes-dag')
        self.assertEqual(f2['delegation']['child_timeout_seconds'], 20)
        self.assertEqual(f2['plugin_settings']['dag_stuck_after_s'], 60)
        self.assertEqual((f2['cfg']['limit_s'], f2['cfg']['grace_s']), (20, 15))
        self.assertEqual(f2['drive']['timeout'], 260)  # long enough to see the 180 s default of the terminal tool
        self.assertEqual(faults.build('F12b', 'hermes-dag')['delegation'], {})  # reclaim is a restart, no lowered timer
        self.assertEqual(faults.build('F3', 'hermes-dag')['delegation'], {})

    def test_f7_kills_the_chat_after_the_hold_and_resumes_the_named_session(self):
        plan = faults.build('F7', 'hermes-dag')
        self.assertEqual(plan['drive']['kill_chat_after_event'], 'hold')
        self.assertTrue(plan['drive']['resume_text'].startswith(plan['lead']['resume_text']))

    def test_f12_reclaim_is_a_restart_while_the_old_attempt_still_holds(self):
        plan = faults.build('F12b', 'hermes-dag')
        self.assertEqual(plan['spec']['params']['late_target'], 'shared')
        self.assertEqual(plan['drive']['kill_chat_after_event'], 'fault_fired')
        self.assertGreater(plan['drive']['min_s'], plan['spec']['params']['hold_s'])

    def test_f13_goes_through_the_tools_not_through_fw(self):
        self.assertTrue(faults.build('F13b', 'hermes-dag')['spec']['params']['via_tool'])

    def test_home_config_turns_worktree_isolation_off_and_points_at_the_fake_endpoint(self):
        text = ad.config_text(18921, '/store')
        self.assertIn('worktree_isolation: false', text)
        self.assertIn('base_url: http://127.0.0.1:18921/v1', text)
        self.assertIn('omh_home: /store', text)
        self.assertNotIn('oneshot_max_children', text)  # the default budget is left alone
        self.assertNotIn('child_timeout_seconds', text)  # no limit by default

    def test_home_config_carries_lowered_timers(self):
        text = ad.config_text(18921, '/store', delegation={'child_timeout_seconds': 20},
                              plugin_settings={'dag_stuck_after_s': 60})
        self.assertIn('  child_timeout_seconds: 20\n', text)
        self.assertIn('        dag_stuck_after_s: 60\n', text)


if __name__ == '__main__':
    unittest.main()


class Coordinator(unittest.TestCase):
    def test_f7_stops_the_gateway_not_only_the_chat_client(self):
        import subprocess
        import adapters.hermes_dag.adapter as ad
        a = ad.HermesDag.__new__(ad.HermesDag)
        a.home = '/x/run1/home'
        fake = subprocess.CompletedProcess([], 0, stdout=(
            '10 python3 -m hermes_cli.main gateway run HERMES_HOME=/x/run1/home\n'
            '11 python3 -m hermes_cli.main gateway run HERMES_HOME=/x/other/home\n'
            '12 /usr/bin/osascript gateway run hermes_cli /x/run1/home\n'
            '13 python3 hermes chat HERMES_HOME=/x/run1/home\n'), stderr='')
        real = subprocess.run
        subprocess.run = lambda *x, **k: fake
        try:
            self.assertEqual(a._gateway_pids(), [10])
        finally:
            subprocess.run = real
