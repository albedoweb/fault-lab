"""One test per written rule of the dag-ulw skill that the scripted lead variant "skill" follows. Hand-made message
histories; no Hermes process is started."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, '..')
sys.path.insert(0, REPO)
import faults  # noqa: E402


def load(env):
    os.environ.update(env)
    spec = importlib.util.spec_from_file_location('hd_fe_skill', os.path.join(REPO, 'adapters/hermes_dag/fake_endpoint.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for k in env:
        os.environ.pop(k)
    return mod


RUN_DIR = tempfile.mkdtemp()
fe = load({'FAKE_RUN_DIR': RUN_DIR, 'FAKE_LEAD': json.dumps({'skill': True, 'repair': True})})
plain = load({'FAKE_RUN_DIR': RUN_DIR, 'FAKE_LEAD': json.dumps({'repair': True})})


def call(cid, *args):
    return {'role': 'assistant', 'content': None, 'tool_calls': [{'id': cid, 'type': 'function', 'function': {
        'name': 'tool_call', 'arguments': json.dumps({'calls': [{'name': 'omh_dag', 'arguments': a} for a in args]})}}]}


def term(cid):
    return {'role': 'assistant', 'content': None, 'tool_calls': [{'id': cid, 'type': 'function', 'function': {
        'name': 'terminal', 'arguments': '{}'}}]}


def result(cid, content):
    return {'role': 'tool', 'tool_call_id': cid, 'content': content if isinstance(content, str) else json.dumps(content)}


def payload(state, states, **kw):
    d = {'action': 'settle', 'state': state, 'nodes': [{'id': i, 'state': s} for i, s in states.items()]}
    d.update(kw)
    return d


def checks(bad='', files=()):
    out = ''.join('CHECK %s %s\n' % (n, 'bad' if n in bad else 'ok') for n in 'ABCD')
    return json.dumps({'output': out + ''.join('FILE ?? %s\n' % f for f in files) + 'CHECK_END\n', 'exit_code': 0})


def settled(node, reason, pl, i=1):
    cid = 'lead_settle_%d_%s' % (i, node)
    return [call(cid, {'action': 'settle', 'node': node, 'outcome': 'blocked', 'reason': reason}), result(cid, pl)]


def args_of(reply):
    return json.loads(reply['tool_calls'][0]['function']['arguments'])['calls'][0]['arguments']


def ask(msgs):
    return fe.lead_reply({'messages': msgs})


ALL = {'a': 'accepted', 'b': 'accepted', 'c': 'accepted', 'd': 'accepted'}
FAILED_V = payload('needs_repair', dict(ALL, v='blocked'), open=['v'])


def after_why(history, bad=''):
    """history ends in a needs_repair reply; returns the lead's next two replies (the check, then what follows)."""
    first, tag = ask(history)
    cid = first['tool_calls'][0]['id']
    return tag, ask(history + [term(cid), result(cid, checks(bad))])[0]


class Rules(unittest.TestCase):
    def test_default_lead_unchanged(self):
        self.assertEqual([n['id'] for n in plain.define_args()['nodes']], list('abcd'))
        self.assertEqual(faults.build('F3', 'hermes-dag')['lead'], {'repair': True})

    def test_verify_node_over_all_producers_from_the_start(self):
        v = fe.define_args()['nodes'][-1]
        self.assertEqual((v['role'], v['depends_on']), ('verify', list('abcd')))
        self.assertEqual(fe.verify_checks('v'), list('ABCD'))
        self.assertEqual(fe.verify_checks('v-x1'), list('ABCD'))
        self.assertEqual(fe.verify_checks('vb'), ['B'])

    def test_scope_checked_when_the_run_reports_done(self):
        r, tag = ask(settled('v', 'ok', payload('done', dict(ALL, v='accepted'), verdict='verified')))
        self.assertEqual((r['tool_calls'][0]['function']['name'], tag), ('terminal', 'scope'))

    def test_reads_why_before_repair(self):
        r, tag = ask(settled('v', 'verify found BAD: B', FAILED_V))
        self.assertEqual((r['tool_calls'][0]['function']['name'], tag), ('terminal', 'why'))

    def test_group_is_named_producer_and_what_was_built_from_it(self):
        _, r = after_why(settled('v', 'verify found BAD: B', FAILED_V))
        a = args_of(r)
        self.assertEqual((a['action'], a['node'], [n['id'] for n in a['nodes']]), ('repair', 'v', ['b-r1', 'c-r1', 'd-r1']))
        self.assertIn('b-r1', a['nodes'][1]['depends_on'])
        self.assertIn('a', a['nodes'][1]['depends_on'])

    def test_failed_node_with_a_missing_input(self):
        pl = payload('needs_repair', {'a': 'accepted', 'b': 'accepted', 'c': 'blocked', 'd': 'waiting', 'v': 'waiting'},
                     open=['c'])
        _, r = after_why(settled('c', 'the handoff says blocked or is missing', pl), bad='BCD')
        a = args_of(r)
        self.assertEqual((a['node'], [n['id'] for n in a['nodes']]), ('c', ['b-r1', 'c-r1']))

    def test_reason_in_the_repair_prompt(self):
        _, r = after_why(settled('v', 'verify found BAD: B', FAILED_V))
        for n in args_of(r)['nodes']:
            self.assertIn('verify found BAD: B', n['prompt'])

    def test_two_cycles_per_node_the_last_a_replan(self):
        def repaired(k):
            cid = 'lead_repair_%d' % k
            return [call(cid, {'action': 'repair', 'node': 'v'}), result(cid, {'action': 'repair', 'state': 'running'})]
        hist = repaired(1) + settled('v', 'verify found BAD: B', FAILED_V, 2)
        _, r = after_why(hist)
        self.assertIn('RE-PLAN', args_of(r)['nodes'][0]['prompt'])
        hist = repaired(1) + repaired(2) + settled('v', 'verify found BAD: B', FAILED_V, 3)
        r, tag = ask(hist)
        self.assertEqual((r['tool_calls'], tag), (None, 'finish'))
        self.assertIn('NOT met', r['content'])

    def done(self, pl, out, history=()):
        hist = list(history) + settled('v', 'ok', pl, 9) + [term('lead_scope_1_run'), result('lead_scope_1_run', out)]
        return ask(hist)[0]

    def test_extend_when_work_is_missing_two_rounds(self):
        pl = payload('done', dict(ALL, v='accepted'), verdict='verified')
        a = args_of(self.done(pl, checks('D')))
        self.assertEqual((a['action'], [n['id'] for n in a['nodes']]), ('extend', ['d-x1', 'v-x1']))
        ext = []
        for k in (1, 2):
            cid = 'lead_extend_x%d' % k
            ext += [call(cid, {'action': 'extend'}), result(cid, {'action': 'extend', 'state': 'running'})]
        self.assertIsNone(self.done(pl, checks('D'), ext)['tool_calls'])

    def test_goal_met_only_on_verified(self):
        ok = self.done(payload('done', dict(ALL, v='accepted'), verdict='verified'), checks())
        self.assertTrue(ok['content'].startswith('Goal met'))
        r = self.done(payload('done', ALL, verdict='unverified'), checks())
        self.assertEqual(args_of(r)['action'], 'extend')
        self.assertEqual([n['id'] for n in args_of(r)['nodes']], ['v-x1'])
        r = self.done(payload('done', dict(ALL, v='accepted'), verdict='verified'), checks(files=['notes.md']))
        self.assertIn('NOT met', r['content'])

    def test_lead_does_not_see_the_fault_plan(self):
        for f in ('F3', 'F4a', 'F4b'):
            self.assertEqual(faults.build(f, 'hermes-dag', 'skill')['lead'], {'repair': True, 'skill': True})
        hist = settled('v', 'verify found BAD: B', FAILED_V)
        before = after_why(hist)
        with open(os.path.join(RUN_DIR, 'fault.json'), 'w') as f:
            f.write('{"fault": "F3", "node": "A"}')
        self.assertEqual(after_why(hist), before)
        os.unlink(os.path.join(RUN_DIR, 'fault.json'))


if __name__ == '__main__':
    unittest.main()
