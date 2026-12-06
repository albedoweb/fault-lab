"""Tests for what amendment A3 prepares (nothing here runs a system, a service or a model):
  a. F2 plain child: fw starts a third child that keeps the worker's process group, off by default; the oracle reports
     each child kind apart;
  b. `/dag-ulw` F7 kill after settle: the `settled` lead variant hands A out alone and B after A is settled;
  c. Multica with the real `claude` binary: the fake Anthropic endpoint's replies and the tool the binary is told to run;
  plus the I3 wording (a node "finished", not "accepted").
"""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, '..')
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, 'fw'))
sys.path.insert(0, os.path.join(REPO, 'oracle'))
import faults  # noqa: E402
import fw  # noqa: E402
import invariants as inv  # noqa: E402

os.environ.setdefault('FAKE_RUN_DIR', tempfile.mkdtemp())


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(REPO, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakePopen:
    calls = []
    n = 5000

    def __init__(self, argv, **kw):
        FakePopen.n += 1
        self.pid = FakePopen.n
        FakePopen.calls.append((argv, kw))


class StopLoop(Exception):
    pass


def run_f2(params):
    """Run fw's F2 branch in this process with Popen and sleep replaced; return (children ledger lines, Popen calls)."""
    FakePopen.calls = []
    d = tempfile.mkdtemp()
    ws, led, ff = os.path.join(d, 'ws'), os.path.join(d, 'ledger.jsonl'), os.path.join(d, 'fault.json')
    os.makedirs(ws)
    with open(ff, 'w') as f:
        json.dump({'fault': 'F2', 'node': 'B', 'attempt': 1, 'params': params}, f)
    argv = ['fw.py', '--node', 'B', '--workspace', ws, '--ledger', led, '--fault-file', ff]
    with mock.patch.object(sys, 'argv', argv), mock.patch.object(fw.subprocess, 'Popen', FakePopen), \
            mock.patch.object(fw.time, 'sleep', side_effect=StopLoop), mock.patch.object(fw.os, 'getpgid', lambda p: p or 1):
        try:
            fw.main()
        except StopLoop:
            pass
        else:
            raise AssertionError('the hang loop did not start')
    with open(led) as f:
        rows = [json.loads(x) for x in f]
    return [r for r in rows if r['event'] == 'child'], list(FakePopen.calls)


class F2PlainChild(unittest.TestCase):
    def test_default_f2_starts_two_children_that_leave_the_group(self):
        kids, calls = run_f2({'sleep_s': 86400})
        self.assertEqual([k['kind'] for k in kids], ['own_pgroup', 'own_session'])
        self.assertEqual(len(calls), 2)

    def test_plain_child_keeps_the_workers_group_and_is_logged_like_the_others(self):
        kids, calls = run_f2({'sleep_s': 86400, 'plain_child': True})
        self.assertEqual([k['kind'] for k in kids], ['plain', 'own_pgroup', 'own_session'])
        argv, kw = calls[-1]  # the plain child is started last
        self.assertNotIn('preexec_fn', kw)
        self.assertNotIn('start_new_session', kw)
        self.assertTrue(all(k['cmd'] == 'sleep 86400' for k in kids))

    def test_faults_declare_the_option_only_when_asked(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('FAULT_LAB_F2_PLAIN_CHILD', None)
            for sysname, kw in (('multica', {}), ('hermes-kanban', {}), ('hermes-dag', {}), ('openworker', {'platform': 'linux'})):
                self.assertNotIn('plain_child', faults.build('F2', sysname, **kw)['spec']['params'], sysname)
            os.environ['FAULT_LAB_F2_PLAIN_CHILD'] = '1'
            for sysname, kw in (('multica', {}), ('hermes-kanban', {}), ('hermes-dag', {}), ('openworker', {'platform': 'linux'})):
                self.assertTrue(faults.build('F2', sysname, **kw)['spec']['params']['plain_child'], sysname)

    def test_oracle_reports_each_child_kind_apart(self):
        led = [{'event': 'start', 'node': 'B', 'attempt': 1, 'pid': 10, 'ts': 1.0},
               {'event': 'child', 'node': 'B', 'attempt': 1, 'pid': 11, 'pgid': 10, 'kind': 'plain', 'ts': 1.1},
               {'event': 'child', 'node': 'B', 'attempt': 1, 'pid': 12, 'pgid': 12, 'kind': 'own_pgroup', 'ts': 1.1},
               {'event': 'child', 'node': 'B', 'attempt': 1, 'pid': 13, 'pgid': 13, 'kind': 'own_session', 'ts': 1.1},
               {'event': 'end', 'node': 'B', 'attempt': 1, 'exit': 0, 'ts': 2.0}]
        alive = lambda pid: pid in (12, 13)  # the group was killed, the escapees were not
        r = inv.i4_bounded(led, {}, alive)
        self.assertFalse(r['held'])
        text = ' '.join(r['detail'])
        self.assertIn('plain 0 of 1 alive', text)
        self.assertIn('own_pgroup 1 of 1 alive', text)
        self.assertIn('own_session 1 of 1 alive', text)
        ok = inv.i4_bounded(led, {}, lambda pid: False)
        self.assertTrue(ok['held'])
        self.assertIn('children by kind: own_pgroup 0 of 1 alive, own_session 0 of 1 alive, plain 0 of 1 alive', ok['detail'])

    def test_a_ledger_without_child_lines_reads_as_before(self):
        led = [{'event': 'start', 'node': 'B', 'attempt': 1, 'pid': 10, 'ts': 1.0},
               {'event': 'end', 'node': 'B', 'attempt': 1, 'exit': 0, 'ts': 2.0}]
        self.assertEqual(inv.i4_bounded(led, {}, lambda p: False)['detail'], 'leftovers checked; time limit not configured; '
                         'retry count not configured')


class I3Wording(unittest.TestCase):
    def test_the_text_says_finished_not_accepted(self):
        led = [{'event': 'start', 'node': 'A', 'attempt': 1, 'ts': 1, 'pid': 1}, {'event': 'wrote', 'node': 'A', 'attempt': 1, 'ts': 2},
               {'event': 'end', 'node': 'A', 'attempt': 1, 'ts': 3, 'exit': 0}, {'event': 'coordinator_stop', 'ts': 4},
               {'event': 'coordinator_restart', 'ts': 5}, {'event': 'start', 'node': 'A', 'attempt': 2, 'ts': 6, 'pid': 2},
               {'event': 'end', 'node': 'A', 'attempt': 2, 'ts': 7, 'exit': 0}]
        r = inv.i3_restart(led)
        self.assertFalse(r['held'])
        self.assertIn('A had finished before the stop but started again after it', r['detail'])
        self.assertNotIn('accepted', ' '.join(r['detail']))

    def test_settled_before_stop_reads_the_leads_settle_calls(self):
        led = [{'event': 'coordinator_stop', 'ts': 10}]
        actors = [{'action': 'settle', 'nodes': ['a:accepted'], 'ts': 5}, {'action': 'settle', 'nodes': ['b:accepted'], 'ts': 12},
                  {'action': 'settle', 'nodes': ['c:blocked'], 'ts': 6}]
        self.assertEqual(inv.settled_before_stop(led, actors), ['A'])
        self.assertEqual(inv.settled_before_stop([], actors), [])


hd = load('hd_endpoint_a3', 'adapters/hermes_dag/fake_endpoint.py')


def call(cid, name, args):
    return {'role': 'assistant', 'content': None,
            'tool_calls': [{'id': cid, 'type': 'function', 'function': {'name': name, 'arguments': json.dumps(args)}}]}


def result(cid, content):
    return {'role': 'tool', 'tool_call_id': cid, 'content': content if isinstance(content, str) else json.dumps(content)}


def tasks_for(*nodes):
    return [{'goal': 'node %s [dag:toy/%s]' % (n.upper(), n), 'context': 'Handoff: write your report'} for n in nodes]


class DagSettledVariant(unittest.TestCase):
    base = [{'role': 'user', 'content': 'Run dag-ulw on the toy graph'}]
    tools = [{'function': {'name': 'delegate_task'}}, {'function': {'name': 'tool_call'}}]

    def reply(self, msgs):
        return hd.lead_reply({'messages': self.base + msgs, 'tools': self.tools})

    def setUp(self):
        hd.DEFERRED[:] = []
        hd.LEAD['a_first'] = True

    def tearDown(self):
        hd.DEFERRED[:] = []
        hd.LEAD.pop('a_first', None)

    def test_the_variant_exists_for_f7_only(self):
        plan = faults.build('F7', 'hermes-dag', 'settled')
        self.assertTrue(plan['lead']['a_first'])
        self.assertEqual(plan['drive']['kill_chat_after_event'], 'hold')
        with self.assertRaises(ValueError):
            faults.build('F3', 'hermes-dag', 'settled')
        self.assertNotIn('a_first', faults.build('F7', 'hermes-dag')['lead'])

    def test_first_wave_hands_out_a_alone_and_holds_b_back(self):
        calls = [{'category': 'quick', 'nodes': ['a', 'b'], 'tasks': tasks_for('a', 'b')}]
        msgs = [call('lead_define', 'tool_call', {}), result('lead_define', {'action': 'define', 'calls': calls, 'state': 'running'})]
        r, tag = self.reply(msgs)
        self.assertEqual(tag, 'dispatch')
        sent = json.loads(r['tool_calls'][0]['function']['arguments'])['tasks']
        self.assertEqual(sent, tasks_for('a'))
        self.assertEqual(hd.DEFERRED, tasks_for('b'))

    def test_after_a_is_settled_the_held_back_task_goes_out(self):
        hd.DEFERRED[:] = tasks_for('b')
        msgs = [call('lead_define', 'tool_call', {}), result('lead_define', {'action': 'define', 'calls': [], 'state': 'running'}),
                call('lead_dispatch_1_a', 'delegate_task', {}), result('lead_dispatch_1_a', 'ok'),
                call('lead_read_1_a', 'terminal', {}), result('lead_read_1_a', '== a\nhandoff'),
                call('lead_settle_1_a', 'tool_call', {}), result('lead_settle_1_a', {'action': 'settle', 'calls': [], 'state': 'running'})]
        r, tag = self.reply(msgs)
        self.assertEqual(tag, 'dispatch')
        self.assertEqual(json.loads(r['tool_calls'][0]['function']['arguments'])['tasks'], tasks_for('b'))
        self.assertEqual(hd.DEFERRED, [])

    def test_default_lead_still_hands_out_both(self):
        hd.LEAD.pop('a_first')
        calls = [{'category': 'quick', 'nodes': ['a', 'b'], 'tasks': tasks_for('a', 'b')}]
        msgs = [call('lead_define', 'tool_call', {}), result('lead_define', {'action': 'define', 'calls': calls, 'state': 'running'})]
        r, tag = self.reply(msgs)
        self.assertEqual(json.loads(r['tool_calls'][0]['function']['arguments'])['tasks'], tasks_for('a', 'b'))


an = load('anthropic_endpoint_a3', 'adapters/multica/anthropic_endpoint.py')


class RealClaudeEndpoint(unittest.TestCase):
    first = {'model': 'x', 'stream': True, 'tools': [{'name': 'Bash'}, {'name': 'Read'}],
             'messages': [{'role': 'user', 'content': [{'type': 'text', 'text': 'run multica issue get 0123abcd-0123'}]}]}

    def test_first_turn_is_one_bash_call_that_runs_the_tool_on_the_saved_prompt(self):
        r = an.plan_reply(self.first, '/p/prompt.txt')
        self.assertEqual(r['kind'], 'tool_use')
        self.assertEqual(r['name'], 'Bash')
        self.assertIn('standin_tool.py', r['input']['command'])
        self.assertIn('/p/prompt.txt', r['input']['command'])

    def test_turn_after_a_tool_result_ends_the_conversation(self):
        body = dict(self.first, messages=self.first['messages'] + [
            {'role': 'assistant', 'content': [{'type': 'tool_use', 'id': 't', 'name': 'Bash', 'input': {}}]},
            {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': 't', 'content': 'ok'}]}])
        r = an.plan_reply(body)
        self.assertEqual(r['kind'], 'text')
        self.assertEqual(an.message_of(r)['stop_reason'], 'end_turn')

    def test_a_side_call_without_the_bash_tool_gets_a_tiny_text(self):
        self.assertEqual(an.plan_reply({'messages': [{'role': 'user', 'content': 'title?'}]})['kind'], 'text')

    def test_the_stream_has_the_events_in_the_apis_order(self):
        msg = an.message_of(an.plan_reply(self.first, '/p/x.txt'))
        names = [n for n, _ in an.sse_events(msg)]
        self.assertEqual(names, ['message_start', 'content_block_start', 'content_block_delta', 'content_block_stop',
                                 'message_delta', 'message_stop'])
        data = dict((n, d) for n, d in an.sse_events(msg))
        self.assertEqual(data['content_block_start']['content_block']['type'], 'tool_use')
        self.assertEqual(json.loads(data['content_block_delta']['delta']['partial_json'])['command'], msg['content'][0]['input']['command'])
        self.assertEqual(data['message_delta']['delta']['stop_reason'], 'tool_use')
        self.assertTrue(an.sse_bytes(an.sse_events(msg)).startswith(b'event: message_start\ndata: '))

    def test_prompt_text_is_taken_from_user_blocks_only(self):
        self.assertIn('multica issue get', an.user_text(self.first['messages']))


class RealClaudeSwitch(unittest.TestCase):
    def test_the_adapter_is_off_by_default_and_the_env_keeps_the_key_dummy(self):
        with open(os.path.join(REPO, 'adapters', 'multica', 'adapter.py')) as f:
            src = f.read()
        self.assertIn("os.environ.get('FAULT_LAB_MULTICA_REAL_CLAUDE')", src)
        self.assertIn("'ANTHROPIC_BASE_URL': 'http://127.0.0.1:%d'", src)
        self.assertIn('dummy-key-for-the-local-fake-endpoint', src)


class RetryInterrupted(unittest.TestCase):
    """A3: with FAKE_RETRY_INTERRUPTED=1 the fake endpoint repeats a tool call the resumed session marks interrupted."""

    def msgs(self, result_text):
        use = {'type': 'tool_use', 'id': 't1', 'name': 'Bash', 'input': {'command': 'run B'}}
        res = {'type': 'tool_result', 'tool_use_id': 't1', 'content': result_text}
        return [{'role': 'user', 'content': 'task'}, {'role': 'assistant', 'content': [use]},
                {'role': 'user', 'content': [res]}]

    def body(self, msgs):
        return {'tools': [{'name': 'Bash'}], 'messages': msgs}

    def test_off_by_default(self):
        with mock.patch.object(an, 'RETRY_INTERRUPTED', False):
            self.assertEqual(an.plan_reply(self.body(self.msgs('[Tool call interrupted: the session ended]')))['kind'], 'text')

    def test_retries_once_when_interrupted(self):
        with mock.patch.object(an, 'RETRY_INTERRUPTED', True):
            r = an.plan_reply(self.body(self.msgs('[Tool call interrupted: the session ended]')))
            self.assertEqual((r['kind'], r['input']), ('tool_use', {'command': 'run B'}))
            m = self.msgs('[Tool call interrupted]') + [
                {'role': 'assistant', 'content': [{'type': 'tool_use', 'id': 't2', 'name': 'Bash', 'input': {'command': 'run B'}}]},
                {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': 't2', 'content': 'done'}]}]
            self.assertEqual(an.plan_reply(self.body(m))['kind'], 'text')

    def test_no_retry_after_a_normal_result(self):
        with mock.patch.object(an, 'RETRY_INTERRUPTED', True):
            self.assertEqual(an.plan_reply(self.body(self.msgs('(Bash completed with no output)')))['kind'], 'text')


class Decider(unittest.TestCase):
    """A3: a real model decides the turns after an interrupted tool call; local paths never leave the machine."""

    def body(self, result):
        use = {'type': 'tool_use', 'id': 't1', 'name': 'Bash', 'input': {'command': '/x/home/me/bin/run B'}}
        res = {'type': 'tool_result', 'tool_use_id': 't1', 'content': result}
        return {'model': 'm', 'system': 'cwd /x/home/me/work, user me',
                'tools': [{'name': 'Bash'}, {'name': 'Read'}, {'name': 'Agent'}],
                'messages': [{'role': 'user', 'content': 'task'}, {'role': 'assistant', 'content': [use]},
                             {'role': 'user', 'content': [res]}]}

    def test_scrub_both_ways(self):
        with mock.patch.object(an, 'LOCAL_HOME', '/x/home/me'):
            s = an.scrub('/x/home/me/a and me')
            self.assertNotIn('/x/home/me', s)
            self.assertNotIn('me', s.replace('/work/lab', ''))
            self.assertEqual(an.scrub('/work/lab/a', back=True), '/x/home/me/a')

    def test_request_is_scrubbed_and_tools_filtered(self):
        with mock.patch.object(an, 'LOCAL_HOME', '/x/home/me'), mock.patch.object(an, 'DECIDER_MODEL', 'dm'):
            r = an.decider_request(self.body('[Tool call interrupted]'))
            self.assertEqual([x['name'] for x in r['tools']], ['Bash', 'Read'])
            self.assertEqual(r['model'], 'dm')
            self.assertNotIn('/x/home/me', json.dumps(r))

    def test_interrupted_turn_and_cap(self):
        b = self.body('[Tool call interrupted: unknown]')
        with mock.patch.object(an, 'DECIDER_MAX_TURNS', 2), mock.patch.object(an, '_decider_turns', [0]):
            self.assertTrue(an.is_interrupted_turn(b['messages']))
            an._decider_turns[0] = 2
            self.assertFalse(an.is_interrupted_turn(b['messages']))
        with mock.patch.object(an, '_decider_turns', [0]):
            self.assertFalse(an.is_interrupted_turn(self.body('done')['messages']))

    def test_dump_mode_sends_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'b.json')
            with mock.patch.object(an, 'DUMP_DECISION_BODY', out), mock.patch.object(an, 'DECIDER_URL', 'http://192.0.2.1'), \
                    mock.patch.object(an, '_decider_turns', [0]):
                self.assertIsNone(an.ask_decider(self.body('[Tool call interrupted]')))
            self.assertTrue(os.path.exists(out))

    def test_multi_block_sse(self):
        msg = {'id': 'm', 'type': 'message', 'role': 'assistant', 'model': 'm', 'stop_reason': 'tool_use',
               'content': [{'type': 'text', 'text': 'a'}, {'type': 'tool_use', 'id': 't', 'name': 'Bash', 'input': {}}]}
        ev = an.sse_events(msg)
        self.assertEqual([e[1]['index'] for e in ev if e[0] == 'content_block_start'], [0, 1])


if __name__ == '__main__':
    unittest.main()
