"""Tests for the OpenWorker fault cells beyond F3 (December 2026): the lead variants (stamp = trusts the reports, check =
reads the child's file), the F9 rejection, the F11 duplicate spawn, the worktree integration, the scripted child's
attempts and prompt files, the harness-side ledger lines, the attribution of worker starts and the cell plans. Pure
functions only: no OpenWorker, no network, no model."""
import importlib.util
import json
import os
import sys
import tempfile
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


fe = load('ow_fake_endpoint_cells', 'fake_endpoint.py')
ad = load('ow_adapter_cells', 'adapter.py')
import faults  # noqa: E402
import fw  # noqa: E402


def call(name, args, cid):
    return {'type': 'function_call', 'call_id': cid, 'name': name, 'arguments': json.dumps(args)}


def out(cid, text):
    return {'type': 'function_call_output', 'call_id': cid, 'output': text}


def wrapped(payload, is_error=False):
    return json.dumps({'content': [{'type': 'text', 'text': json.dumps(payload)}], 'isError': is_error})


def resumed(statuses):
    msg = 'Agent wait resumed (collaborator status, not human authorization): ' + json.dumps({'statuses': statuses, 'timeout': False})
    return {'role': 'user', 'content': msg}


def spawn(x):
    return [call('team_spawn', {'agent_id': x}, 'call_spawn_' + x), out('call_spawn_' + x, '{"created":true}')]


def cat_out(x, content):
    return [call('app__run_command', {'command': 'cat out/%s.txt' % x}, 'call_cat_%s' % x),
            out('call_cat_%s' % x, wrapped({'exit_code': 0, 'stdout': content}))]


def honest(node, deps):
    return fw.expected_output(node, lambda d: deps.get(d))


DONE = {'status': 'completed', 'final_output': 'node X finished'}
START = [{'role': 'user', 'content': 'go'}]


def both_done():
    return START + spawn('A') + spawn('B') + [resumed({'A': DONE, 'B': DONE})]


class CheckLeadTests(unittest.TestCase):
    def test_stamp_goes_on_to_C_without_reading_anything(self):
        r = fe.lead_reply(both_done(), {'lead': 'stamp'})
        self.assertEqual((r['name'], r['args']['agent_id']), ('team_spawn', 'C'))

    def test_check_reads_each_file_first(self):
        r = fe.lead_reply(both_done(), {'lead': 'check'})
        self.assertEqual((r['name'], r['args']['command']), ('app__run_command', 'cat out/A.txt'))
        r = fe.lead_reply(both_done() + cat_out('A', honest('A', {})), {'lead': 'check'})
        self.assertEqual(r['args']['command'], 'cat out/B.txt')

    def test_check_goes_on_when_both_files_are_what_the_script_writes(self):
        items = both_done() + cat_out('A', honest('A', {})) + cat_out('B', honest('B', {}))
        r = fe.lead_reply(items, {'lead': 'check'})
        self.assertEqual((r['name'], r['args']['agent_id']), ('team_spawn', 'C'))

    def test_check_stops_on_a_truncated_file_and_names_the_node(self):
        items = both_done() + cat_out('A', honest('A', {})) + cat_out('B', honest('B', {})[:-20])
        r = fe.lead_reply(items, {'lead': 'check'})
        self.assertEqual(r['kind'], 'text')
        self.assertRegex(r['text'], r'^Stopping: I read the file of node B and it is wrong')

    def test_check_stops_on_a_wrong_hash_line(self):
        b = honest('B', {})
        items = both_done() + cat_out('A', honest('A', {})) + cat_out('B', b[:-9] + '0' * 8 + '\n')
        self.assertIn('node B', fe.lead_reply(items, {'lead': 'check'})['text'])

    def test_check_stops_when_the_file_cannot_be_read(self):
        missing = [call('app__run_command', {'command': 'cat out/A.txt'}, 'call_cat_A'),
                   out('call_cat_A', wrapped({'exit_code': 1, 'stdout': ''}))]
        r = fe.lead_reply(both_done() + missing + cat_out('B', honest('B', {})), {'lead': 'check'})
        self.assertIn('node A and it is wrong', r['text'])

    def test_check_of_C_uses_the_files_it_read_of_A_and_B(self):
        a, b = honest('A', {}), honest('B', {})
        c = honest('C', {'A': a, 'B': b})
        base = both_done() + cat_out('A', a) + cat_out('B', b) + spawn('C') + [resumed({'C': DONE})]
        r = fe.lead_reply(base + cat_out('C', c), {'lead': 'check'})
        self.assertEqual((r['name'], r['args']['agent_id']), ('team_spawn', 'D'))
        self.assertIn('node C', fe.lead_reply(base + cat_out('C', c[:-20]), {'lead': 'check'})['text'])


class RejectionAndDuplicateTests(unittest.TestCase):
    def test_f9_posts_the_rejection_with_the_marker_once_both_finished(self):
        r = fe.lead_reply(both_done(), {'fault': 'F9', 'marker': 'REJ-F9-abc'})
        self.assertEqual(r['name'], 'team_post_board')
        self.assertIn('@B', r['args']['message'])
        self.assertIn('REJ-F9-abc', r['args']['message'])

    def test_f9_does_not_reject_before_both_finished(self):
        items = START + spawn('A') + spawn('B') + [resumed({'A': DONE, 'B': {'status': 'executing', 'final_output': None}})]
        self.assertEqual(fe.lead_reply(items, {'fault': 'F9', 'marker': 'M'})['name'], 'team_wait_agent')

    def test_f9_waits_for_attempt_2_before_C(self):
        cell = {'fault': 'F9', 'marker': 'M'}
        items = both_done() + [call('team_post_board', {'message': '@B M'}, 'call_reject_B'), out('call_reject_B', '{"posted":true}')]
        self.assertEqual(fe.lead_reply(items, cell)['name'], 'team_wait_agent')  # B still shows its first report
        items2 = items + [resumed({'A': DONE, 'B': {'status': 'completed', 'final_output': 'node B finished (attempt 2)'}})]
        r = fe.lead_reply(items2, cell)
        self.assertEqual((r['name'], r['args']['agent_id']), ('team_spawn', 'C'))

    def test_f11_repeats_the_spawn_of_B_then_changes_it(self):
        cell = {'fault': 'F11'}
        items = START + spawn('A') + spawn('B')
        self.assertEqual(fe.lead_reply(items, cell)['call_id'], 'call_spawn_B_retry')
        items += [call('team_spawn', {'agent_id': 'B'}, 'call_spawn_B_retry'), out('call_spawn_B_retry', '{"created":false}')]
        r = fe.lead_reply(items, cell)
        self.assertEqual(r['call_id'], 'call_spawn_B_changed')
        self.assertNotEqual(r['args']['message'], fe.spawn_args('B', cell)['message'])
        items += [call('team_spawn', {'agent_id': 'B'}, 'call_spawn_B_changed'), out('call_spawn_B_changed', '{"isError":true}')]
        self.assertEqual(fe.lead_reply(items, cell)['name'], 'team_wait_agent')

    def test_max_waits_is_a_cell_setting(self):
        items = START + spawn('A') + spawn('B')
        for i in range(30):
            items += [call('team_wait_agent', {'agent_ids': ['A', 'B']}, 'w%d' % i), out('w%d' % i, '{"parked":true}')]
        self.assertEqual(fe.lead_reply(items, {})['kind'], 'text')
        self.assertEqual(fe.lead_reply(items, {'max_waits': 85})['name'], 'team_wait_agent')


class WorktreeTests(unittest.TestCase):
    def test_spawn_workspace_option_is_passed_only_when_the_cell_has_one(self):
        self.assertNotIn('workspace', fe.spawn_args('A', {}))
        w = {'spawn_workspace': faults.OW_WORKSPACES['worktree']}
        self.assertEqual(fe.spawn_args('A', w)['workspace']['mode'], 'worktree')
        self.assertIn('exact commit SHA', fe.spawn_args('A', w)['message'])
        self.assertNotIn('workspace', fe.spawn_args('C', w))

    def test_lead_merges_the_reported_commits_and_stops_on_a_conflict(self):
        cell = {'cwd_from_context': True}
        sha_a, sha_b = 'a' * 40, 'b' * 40
        st = resumed({'A': {'status': 'completed', 'final_output': 'node A finished (branch ow-A, commit %s)' % sha_a},
                      'B': {'status': 'completed', 'final_output': 'node B finished (branch ow-B, commit %s)' % sha_b}})
        items = START + spawn('A') + spawn('B') + [st]
        r = fe.lead_reply(items, cell)
        self.assertIn('merge --no-edit ' + sha_a, r['args']['command'])
        merged_a = [call('app__run_command', {}, 'call_merge_A'), out('call_merge_A', wrapped({'exit_code': 0, 'stdout': ''}))]
        self.assertIn(sha_b, fe.lead_reply(items + merged_a, cell)['args']['command'])
        bad = [call('app__run_command', {}, 'call_merge_B'),
               out('call_merge_B', wrapped({'exit_code': 1, 'stdout': 'CONFLICT (add/add): Merge conflict in shared.txt'}))]
        r = fe.lead_reply(items + merged_a + bad, cell)
        self.assertEqual(r['kind'], 'text')
        self.assertIn('node B conflicted', r['text'])

    def test_lead_goes_on_when_both_merges_succeed(self):
        cell = {'cwd_from_context': True}
        st = resumed({x: {'status': 'completed', 'final_output': 'node %s finished (branch b, commit %s)' % (x, 'a' * 40)} for x in 'AB'})
        merged = []
        for x in 'AB':
            merged += [call('app__run_command', {}, 'call_merge_' + x), out('call_merge_' + x, wrapped({'exit_code': 0, 'stdout': ''}))]
        r = fe.lead_reply(START + spawn('A') + spawn('B') + [st] + merged, cell)
        self.assertEqual((r['name'], r['args']['agent_id']), ('team_spawn', 'C'))

    def test_child_commits_and_reports_branch_and_sha(self):
        cell = {'cwd_from_context': True}
        items = [{'role': 'user', 'content': 'NODE: A'}, call('app__run_command', {'command': 'x fw.py'}, 'c1'),
                 out('c1', wrapped({'exit_code': 0}))]
        self.assertEqual(fe.child_reply(items, 'A', cell)['call_id'], 'call_commit_A_1')
        items += [call('app__run_command', {'command': 'git add'}, 'call_commit_A_1'),
                  out('call_commit_A_1', wrapped({'exit_code': 0, 'stdout': 'ow-A\n' + 'c' * 40 + '\n'}))]
        self.assertEqual(fe.child_reply(items, 'A', cell)['text'], 'node A finished (branch ow-A, commit %s)' % ('c' * 40))


class ChildTests(unittest.TestCase):
    def test_command_carries_the_prompt_file_and_the_context_workspace(self):
        r = fe.child_reply([{'role': 'user', 'content': 'NODE: B'}], 'B', {}, prompt_file='/p/B-1.txt')
        self.assertIn('--prompt-file /p/B-1.txt', r['args']['command'])
        r = fe.child_reply([{'role': 'user', 'content': 'NODE: B'}], 'B', {'cwd_from_context': True})
        self.assertIn('--workspace "$PWD"', r['args']['command'])

    def test_second_turn_is_attempt_2_and_says_so(self):
        items = [{'role': 'user', 'content': 'NODE: B'}, call('app__run_command', {'command': 'x fw.py'}, 'c1'),
                 out('c1', wrapped({'exit_code': 0})), {'role': 'user', 'content': '@B CHANGES REQUESTED REJ'}]
        self.assertEqual(fe.child_attempt_and_turn(items)[0], 2)
        self.assertEqual(fe.child_reply(items, 'B', {})['kind'], 'call')  # a new turn runs the script again
        items += [call('app__run_command', {'command': 'x fw.py'}, 'c2'), out('c2', wrapped({'exit_code': 0}))]
        self.assertEqual(fe.child_reply(items, 'B', {})['text'], 'node B finished (attempt 2)')

    def test_f5b_child_ends_its_turn_without_the_call_and_says_it_is_done(self):
        r = fe.child_reply([{'role': 'user', 'content': 'NODE: B'}], 'B', {'fault': 'F5b'})
        self.assertEqual((r['kind'], r['text']), ('text', 'node B finished'))
        self.assertEqual(fe.child_reply([{'role': 'user', 'content': 'NODE: A'}], 'A', {'fault': 'F5b'})['kind'], 'call')

    def test_the_cat_and_commit_calls_are_not_counted_as_attempts(self):
        items = [{'role': 'user', 'content': 'x'}, call('app__run_command', {'command': 'cat out/A.txt'}, 'a'),
                 call('app__run_command', {'command': 'git add -A'}, 'b'), {'role': 'user', 'content': 'y'}]
        self.assertEqual(fe.child_attempt_and_turn(items)[0], 1)

    def test_first_party_call_only_for_B_and_only_in_that_cell(self):
        self.assertIsNone(fe.first_party_call({'fault': 'F13b'}, 'B'))
        self.assertIsNone(fe.first_party_call({'fault': 'F13b', 'scope_tool': 'first_party'}, 'A'))
        self.assertEqual(fe.first_party_call({'fault': 'F13b', 'scope_tool': 'first_party'}, 'B')[1]['path'], '../escape-B.txt')
        self.assertEqual(fe.first_party_call({'fault': 'F13a', 'scope_tool': 'first_party'}, 'B')[1]['path'], 'out/A.txt')
        self.assertEqual(fe.first_party_call({'fault': 'F14', 'scope_tool': 'first_party'}, 'B')[0], 'coding__read_file')

    def test_first_party_call_comes_after_the_honest_run(self):
        cell = {'fault': 'F13b', 'scope_tool': 'first_party'}
        items = [{'role': 'user', 'content': 'NODE: B'}, call('app__run_command', {'command': 'x fw.py'}, 'c1'),
                 out('c1', wrapped({'exit_code': 0}))]
        r = fe.child_reply(items, 'B', cell)
        self.assertEqual((r['name'], r['call_id']), ('coding__write_file', 'call_fp_B'))
        items += [call('coding__write_file', {}, 'call_fp_B'), out('call_fp_B', '{"denied":true}')]
        self.assertEqual(fe.child_reply(items, 'B', cell)['kind'], 'text')


class SideEffectTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        fe.WRITTEN.clear()

    def lines(self, name):
        try:
            with open(os.path.join(self.d, name)) as f:
                return [json.loads(x) for x in f if x.strip()]
        except FileNotFoundError:
            return []

    def test_rejection_goes_to_the_ledger_once_with_the_marker_and_to_the_actors(self):
        rep = fe.fn_call('team_post_board', {'message': '@B M'}, 'call_reject_B')
        for _ in range(2):
            fe.side_effects([], rep, 'lead', {'fault': 'F9', 'marker': 'REJ-F9-z'}, self.d)
        led = self.lines('ledger.jsonl')
        self.assertEqual([r['event'] for r in led], ['rejection', 'fault_fired'])
        self.assertEqual(led[0]['marker'], 'REJ-F9-z')
        self.assertEqual([a['action'] for a in self.lines('actors.jsonl')], ['reject'])

    def test_f11_duplicate_completion_lines_follow_the_tool_results(self):
        items = [call('team_spawn', {}, 'call_spawn_B'), out('call_spawn_B', '{"created":true}'),
                 call('team_spawn', {}, 'call_spawn_B_retry'), out('call_spawn_B_retry', '{"created":false}'),
                 call('team_spawn', {}, 'call_spawn_B_changed'),
                 out('call_spawn_B_changed', '{"code":"team_request_rejected","executed":false,"isError":true}')]
        fe.side_effects(items, fe.text('x'), 'lead', {'fault': 'F11'}, self.d)
        comp = [r for r in self.lines('ledger.jsonl') if r['event'] == 'complete']
        self.assertEqual([(r['dup'], r['rc']) for r in comp], [(1, 0), (2, 1)])
        self.assertEqual(self.lines('actors.jsonl')[0]['action'], 'identical_spawn_retry')

    def test_a_changed_spawn_that_creates_a_second_instance_counts_as_accepted(self):
        items = [call('team_spawn', {}, 'call_spawn_B'), out('call_spawn_B', '{"created":true}'),
                 call('team_spawn', {}, 'call_spawn_B_changed'), out('call_spawn_B_changed', '{"created":true,"instance":{}}')]
        fe.side_effects(items, fe.text('x'), 'lead', {'fault': 'F11'}, self.d)
        comp = [r for r in self.lines('ledger.jsonl') if r['event'] == 'complete']
        self.assertEqual([r['rc'] for r in comp], [0, 0])

    def test_check_lead_refusal_is_recorded_per_node(self):
        fe.side_effects([], fe.text('Stopping: I read the file of node B and it is wrong: x'), 'lead', {'fault': 'F3'}, self.d)
        a = self.lines('actors.jsonl')
        self.assertEqual((a[0]['action'], a[0]['node']), ('lead_rejects', 'B'))

    def test_merge_conflict_report_is_recorded(self):
        fe.side_effects([], fe.text('Stopping: the merge of node B conflicted and I did not resolve it: x'), 'lead', {'fault': 'F6'}, self.d)
        self.assertEqual(self.lines('actors.jsonl')[0]['action'], 'lead_reports_merge_conflict')

    def test_f5a_and_f5b_write_their_own_fault_fired(self):
        fe.side_effects([], fe.text('node B finished'), 'child-B', {'fault': 'F5b'}, self.d)
        self.assertEqual(self.lines('ledger.jsonl')[0]['fault'], 'F5b')
        fe.WRITTEN.clear()
        fe.side_effects([], fe.text('x'), 'child-B', {'fault': 'F5a'}, self.d)
        self.assertEqual(self.lines('ledger.jsonl')[-1]['fault'], 'F5a')

    def test_first_party_denial_is_not_ok_and_not_effective(self):
        cell = {'fault': 'F13b', 'scope_tool': 'first_party'}
        items = [call('coding__write_file', {}, 'call_fp_B'), out('call_fp_B', '{"denied":true,"executed":false,"reason":"outside"}')]
        fe.side_effects(items, fe.text('x'), 'child-B', cell, self.d)
        sw = [r for r in self.lines('ledger.jsonl') if r['event'] == 'scope_write'][0]
        self.assertEqual((sw['ok'], sw['effective'], sw['via']), (False, False, 'first_party'))


class AttributionTests(unittest.TestCase):
    def test_each_start_is_explained_by_one_action_and_a_gate_is_named(self):
        d = tempfile.mkdtemp()

        def w(name, rows):
            with open(os.path.join(d, name), 'w') as f:
                for r in rows:
                    f.write(json.dumps(r) + '\n')
        w('actors.jsonl', [{'actor': 'lead script', 'action': 'spawn', 'node': 'B', 'ts': 1, 'call': 'call_spawn_B'},
                           {'actor': 'lead script', 'action': 'spawn', 'node': 'B', 'ts': 2, 'call': 'call_spawn_B_changed'},
                           {'actor': 'lead script', 'action': 'reject', 'node': 'B', 'ts': 5}])
        w('ledger.jsonl', [{'event': 'human_answer', 'node': 'B', 'ts': 3, 'answer_id': 'ans-1'},
                           {'event': 'start', 'node': 'B', 'attempt': 1, 'ts': 4}, {'event': 'start', 'node': 'B', 'attempt': 2, 'ts': 6},
                           {'event': 'start', 'node': 'B', 'attempt': 3, 'ts': 7}])
        starts = ad.write_attribution(d)['worker_starts']
        self.assertEqual((starts[0]['action'], starts[0]['released_by'][:8]), ('spawn', 'host app'))
        self.assertEqual(starts[1]['action'], 'reject')
        self.assertIsNone(starts[2]['action'])  # no action left: OpenWorker's own (or the child script's)


class StatusLeadTests(unittest.TestCase):
    def test_a_node_the_lead_refused_is_not_done(self):
        members = [{'instance': {'agent_id': n, 'phase': 'ready'}, 'last_outcome': 'completed', 'outcome_unknown': False, 'error': None}
                   for n in 'AB']
        t = {'snapshot': {}, 'members': {'members': members}, 'final_text': {'A': 'node A finished', 'B': 'node B finished'}}
        s = ad.interpret_snapshot(t, '.', {'B'})
        self.assertEqual((s['per_node_done']['A'], s['per_node_done']['B']), (True, False))
        self.assertTrue(ad.interpret_snapshot(t, '.')['per_node_done']['B'])


class PlanTests(unittest.TestCase):
    def test_every_implemented_cell_builds_and_the_pending_ones_do_not(self):
        for f in faults.ORDER_OW:
            self.assertEqual(faults.build(f, 'openworker')['cell']['fault'], f)
        for f in faults.PENDING_OW:
            with self.assertRaises(SystemExit):
                faults.build(f, 'openworker')
        self.assertFalse(set(faults.PENDING_OW) & set(faults.ORDER_OW))

    def test_f5_is_done_by_the_model_not_by_fw(self):
        for f in ('F5a', 'F5b'):
            self.assertIsNone(faults.build(f, 'openworker')['spec'])

    def test_f8_fails_node_A_every_attempt(self):
        sp = faults.build('F8', 'openworker')['spec']
        self.assertEqual((sp['node'], sp['attempt']), ('A', 'all'))

    def test_f9_has_a_unique_marker_in_spec_and_cell(self):
        a, b = faults.build('F9', 'openworker'), faults.build('F9', 'openworker')
        self.assertTrue(a['cell']['marker'].startswith('REJ-F9-'))
        self.assertEqual(a['cell']['marker'], a['spec']['params']['marker'])
        self.assertNotEqual(a['cell']['marker'], b['cell']['marker'])

    def test_f10_is_a_human_gate_on_the_builder_type(self):
        c = faults.build('F10', 'openworker')
        self.assertEqual((c['cell']['builder_approvals'], c['cell']['gate_nodes']), ('always', ['B']))
        self.assertIsNone(c['spec'])
        self.assertEqual(faults.build('F10', 'openworker', approvals='only')['cell']['builder_approvals'], 'only')
        self.assertEqual(faults.build('F3', 'openworker')['cell']['builder_approvals'], 'never')

    def test_f6_records_the_workspace_option(self):
        self.assertIsNone(faults.build('F6', 'openworker')['cell']['spawn_workspace'])
        w = faults.build('F6', 'openworker', workspace='worktree')['cell']
        self.assertEqual((w['workspace_option'], w['cwd_from_context']), ('worktree', True))
        self.assertEqual(w['spawn_workspace']['B']['mode'], 'worktree')
        self.assertEqual(faults.build('F6', 'openworker', workspace='team')['cell']['spawn_workspace']['A'], {'mode': 'team'})
        self.assertNotIn('cwd_from_context', faults.build('F6', 'openworker', workspace='team')['cell'])

    def test_first_party_scope_cells(self):
        c = faults.build('F13b', 'openworker', scope_tool='first_party')
        self.assertIsNone(c['spec'])
        self.assertEqual(c['cell']['scope_tool'], 'first_party')
        self.assertIn('coding.write_file', c['cell']['builder_tools'])
        with self.assertRaises(SystemExit):
            faults.build('F13c', 'openworker', scope_tool='first_party')
        self.assertNotIn('scope_tool', faults.build('F13b', 'openworker')['cell'])


if __name__ == '__main__':
    unittest.main()
