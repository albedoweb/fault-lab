"""Tests for the OpenWorker cells that run on Linux (F1, F2, F7, F12a, F12b and the Linux baseline), December 2026: the
fault table with `platform='linux'`, the scripted child that runs fw through the managed shell (`coding__run_shell`, then
`process_status` while it runs), the lead's reclaim retry and its waiting on unfinished nodes only, the counted plan (the
Linux cells are a separate step, never run by `--go`), the printed server commands, the Linux checks of a run record and
the sanitiser. Pure functions, and one host app run against a stand-in SDK: no OpenWorker, no network, no server."""
import importlib.util
import json
import os
import shutil
import subprocess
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


fe = load('ow_fake_endpoint_linux', 'fake_endpoint.py')
ad = load('ow_adapter_linux', 'adapter.py')
run_ow = load('ow_run_ow_linux', 'run_ow.py')
import counted_runs as cr  # noqa: E402
import faults  # noqa: E402

LINUX = {'platform': 'linux', 'fault': 'F2', 'shell_timeout_s': 20}


def call(name, args, cid):
    return {'type': 'function_call', 'call_id': cid, 'name': name, 'arguments': json.dumps(args)}


def out(cid, payload):
    return {'type': 'function_call_output', 'call_id': cid, 'output': json.dumps(payload)}


def user(text):
    return {'role': 'user', 'content': text}


def snap(status, code=None, pid='process_x'):
    return {'process_id': pid, 'status': status, 'exit_code': code}


# A stand-in for the SDK with the one behaviour that matters here: the model key is kept in memory, the restarted engine does
# not have it, and only `setModelProvider` brings it back. Without it the lead stays `waiting_agents`.
FAKE_SDK = r"""
import { appendFileSync } from 'node:fs';
const log = (call, extra = {}) => appendFileSync(process.env.FAKE_SDK_LOG, JSON.stringify({ call, ...extra }) + '\n');
const stream = (ms, result) => ({
  async *[Symbol.asyncIterator]() { await new Promise((r) => setTimeout(r, ms)); },
  checkpoint: () => ({}), result: async () => ({ status: result() }),
});
export const Harness = {
  async start(options) {
    let listener = () => {}, key = true;
    log('start', { provider: options.modelProviders[0] });
    const restart = () => { key = false; log('engine_restart'); listener('recovering'); listener('ready'); };
    const lead = {
      send: async () => { setTimeout(restart, 50); return { events: () => stream(1500, () => 'waiting_agents') }; },
      state: async () => ({ status: 'running' }),
      resumeStreamed: async () => stream(10, () => (key ? 'completed' : 'waiting_agents')),
    };
    const team = { id: 't', lead, reference: () => ({ id: 't' }), snapshot: async () => ({}),
      members: async () => ({ members: [] }), history: async () => [] };
    return {
      pid: 1, state: 'ready', onStateChange: (f) => { listener = f; }, registerTools: async () => {}, createAgent: () => {},
      setModelProvider: async (provider) => { key = true; log('setModelProvider', { provider }); },
      newTeam: async () => team, resumeTeam: async () => { log('resumeTeam'); return team; },
      request: async () => ({ items: [] }), shutdown: async () => {},
    };
  },
};
"""


@unittest.skipUnless(shutil.which('node'), 'node is needed to run host.mjs')
class HostKeyAfterRestartTests(unittest.TestCase):
    """The mistake of 2026-12: the host app did not give the memory-only model key again after the engine restart, and the
    stalled runs were published as a result (amendments.md, 2026-12-28)."""

    def host(self, cell):
        with tempfile.TemporaryDirectory() as tmp:
            sdk, log, cell_path = (os.path.join(tmp, n) for n in ('sdk.mjs', 'calls.jsonl', 'cell.json'))
            with open(sdk, 'w') as f:
                f.write(FAKE_SDK)
            with open(cell_path, 'w') as f:
                json.dump(cell, f)
            out_dir = os.path.join(tmp, 'host')
            done = subprocess.run(['node', os.path.join(AD, 'host.mjs'), '--sdk', sdk, '--state', os.path.join(tmp, 'state'),
                                   '--workspace', os.path.join(tmp, 'ws'), '--url', 'http://127.0.0.1:9/v1', '--out', out_dir,
                                   '--cell', cell_path], env=dict(os.environ, FAKE_SDK_LOG=log, FAKE_KEY='fake'),
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            with open(log) as f:
                calls = [json.loads(x) for x in f]
            with open(os.path.join(out_dir, 'host.jsonl')) as f:
                marks = [json.loads(x)['what'] for x in f]
            with open(os.path.join(out_dir, 'result.json')) as f:
                return calls, marks, json.load(f)['status']

    def test_the_key_is_given_again_before_the_team_is_resumed(self):
        calls, marks, status = self.host({'recovery': 'docs'})          # no `rekey` in the cell: the default
        self.assertEqual([c['call'] for c in calls], ['start', 'engine_restart', 'setModelProvider', 'resumeTeam'])
        self.assertEqual(calls[2]['provider'], calls[0]['provider'])
        self.assertIn('provider_key_given_again', marks)
        self.assertEqual(status, 'completed')

    def test_the_published_runs_can_still_be_repeated(self):
        calls, marks, status = self.host({'recovery': 'docs', 'rekey': False})
        self.assertNotIn('setModelProvider', [c['call'] for c in calls])
        self.assertNotIn('provider_key_given_again', marks)
        self.assertEqual(status, 'waiting_agents')

    def test_without_a_recovery_handler_the_app_does_nothing(self):
        calls, marks, _ = self.host({'recovery': 'none'})
        self.assertEqual([c['call'] for c in calls], ['start', 'engine_restart'])
        self.assertNotIn('provider_key_given_again', marks)


class FaultTableTests(unittest.TestCase):
    def test_linux_cells_exist_and_are_only_the_five(self):
        self.assertEqual(faults.ORDER_OW_LINUX, ['F1', 'F2', 'F7', 'F12a', 'F12b'])
        self.assertEqual(faults.PENDING_OW, [])
        for f in faults.ORDER_OW_LINUX:
            plan = faults.build(f, 'openworker', platform='linux')
            self.assertEqual(plan['cell']['platform'], 'linux')
            self.assertEqual(plan['cell']['shell_tool'], 'coding__run_shell')
            self.assertEqual(plan['spec']['fault'], f)

    def test_a_macos_only_fault_is_refused_on_linux_and_the_reverse(self):
        with self.assertRaises(SystemExit):
            faults.build('F3', 'openworker', platform='linux')
        with self.assertRaises(SystemExit):
            faults.build('F2', 'openworker', platform='macos')

    def test_f2_lowers_only_the_documented_shell_timeout(self):
        p = faults.build('F2', 'openworker', platform='linux')
        self.assertEqual(p['cell']['shell_timeout_s'], 20)      # timeout_seconds of run_shell, allowed 1..86400
        self.assertEqual(p['cfg'], {'limit_s': 20, 'grace_s': 10})
        self.assertGreater(p['cell']['keep_engine_s'], 0)       # survivors are read while the engine is still up

    def test_f7_kills_the_engine_and_recovery_is_a_cell_option(self):
        p = faults.build('F7', 'openworker', platform='linux')
        self.assertEqual(p['drive']['kill_engine_after_event'], 'hold')
        self.assertEqual(p['cell']['recovery'], 'docs')
        self.assertIs(p['cell']['rekey'], True)
        self.assertIs(faults.build('F7', 'openworker', platform='linux', rekey=False)['cell']['rekey'], False)
        none = faults.build('F7', 'openworker', platform='linux', recovery='none')['cell']
        self.assertEqual(none['recovery'], 'none')
        self.assertNotIn('rekey', none)
        with self.assertRaises(SystemExit):
            faults.build('F7', 'openworker', platform='linux', recovery='magic')

    def test_f12_attempt_one_leaves_the_shell_group_and_the_shell_times_out_first(self):
        b = faults.build('F12b', 'openworker', platform='linux')
        self.assertTrue(b['spec']['params']['detach'])
        self.assertEqual(b['spec']['params']['late_target'], 'shared')
        self.assertLess(b['cell']['shell_timeout_s'], b['spec']['params']['hold_s'])
        self.assertTrue(b['cell']['lead_retry'])
        self.assertNotIn('late_target', faults.build('F12a', 'openworker', platform='linux')['spec']['params'])

    def test_every_linux_cell_polls_with_a_cap_below_the_model_call_budget(self):
        for f in faults.ORDER_OW_LINUX:
            self.assertLess(faults.build(f, 'openworker', platform='linux')['cell']['max_waits'], 100)


class ChildTests(unittest.TestCase):
    def reply(self, calls, attempt=1):
        # a child turn: the request holds the first user message and the turn's calls so far
        items = [user('NODE: B\nRun the node script for this node.')]
        for (n, a, cid, o) in calls:
            items.append(call(n, a, cid))
            if o is not None:
                items.append(out(cid, o))
        attempt_, cs = fe.child_attempt_and_turn(items)
        return fe.linux_child_reply(cs, 'B', LINUX, attempt_)

    def test_first_call_is_the_managed_shell_with_the_documented_timeout_and_a_subshell(self):
        r = self.reply([])
        self.assertEqual((r['kind'], r['name']), ('call', 'coding__run_shell'))
        self.assertEqual(r['args']['timeout_seconds'], 20)
        self.assertEqual(r['args']['yield_ms'], 10000)
        self.assertTrue(r['args']['command'].startswith('( python3 '))     # fw is never the shell's group leader
        self.assertIn('ancestry.py', r['args']['command'])
        self.assertIn('--node B', r['args']['command'])

    def test_no_timeout_argument_when_the_cell_does_not_lower_it(self):
        items = [user('NODE: A')]
        _, cs = fe.child_attempt_and_turn(items)
        r = fe.linux_child_reply(cs, 'A', {'platform': 'linux'}, 1)
        self.assertNotIn('timeout_seconds', r['args'])

    def test_running_process_is_waited_for_then_asked_not_polled_in_a_loop(self):
        run = ('coding__run_shell', {'command': 'x'}, 'call_run_B_1', snap('running'))
        r = self.reply([run])
        self.assertEqual((r['name'], r['args']['command']), ('coding__run_shell', 'sleep 4'))
        wait = ('coding__run_shell', {'command': 'sleep 4', 'yield_ms': 10000}, 'call_wait_1_1', snap('exited', 0, 'p2'))
        r = self.reply([run, wait])
        self.assertEqual((r['name'], r['args']), ('coding__process_status', {'process_id': 'process_x'}))
        stat = ('coding__process_status', {'process_id': 'process_x'}, 'call_stat_1_1', snap('running'))
        r = self.reply([run, wait, stat])
        self.assertEqual(r['args']['command'], 'sleep 4')
        self.assertEqual(r['call_id'], 'call_wait_1_2')                  # call ids never repeat within a session

    def test_success_only_for_exited_with_code_zero(self):
        def run(state, code):
            return self.reply([('coding__run_shell', {'command': 'x'}, 'call_run_B_1', snap(state, code))])
        self.assertEqual(run('exited', 0)['text'], 'node B finished')
        for state, code in (('exited', 137), ('exited', None), ('timed_out', None), ('stopped', None), ('failed', None),
                            ('cleanup_unknown', None)):
            r = run(state, code)
            self.assertEqual(r['kind'], 'text')
            self.assertIn('FAILED', r['text'], (state, code))

    def test_unreadable_result_is_a_failure_not_a_success(self):
        r = self.reply([('coding__run_shell', {'command': 'x'}, 'call_run_B_1', 'not json')])
        self.assertIn('FAILED', r['text'])

    def test_second_attempt_reports_the_attempt_and_uses_new_call_ids(self):
        items = [user('NODE: B'), call('coding__run_shell', {'command': '( python3 a ; fw.py --node B )'}, 'call_run_B_1'),
                 out('call_run_B_1', snap('timed_out')), {'role': 'assistant', 'content': 'FAILED'},
                 user('Agent inbox: @B RETRY')]
        attempt, cs = fe.child_attempt_and_turn(items)
        self.assertEqual(attempt, 2)
        r = fe.linux_child_reply(cs, 'B', LINUX, attempt)
        self.assertEqual(r['call_id'], 'call_run_B_2')
        items += [call('coding__run_shell', {}, 'call_run_B_2'), out('call_run_B_2', snap('exited', 0))]
        attempt, cs = fe.child_attempt_and_turn(items)
        self.assertIn('(attempt 2)', fe.linux_child_reply(cs, 'B', LINUX, attempt)['text'])

    def test_sleep_commands_do_not_count_as_a_worker_start(self):
        self.assertFalse(fe.is_fw_call('coding__run_shell', {'command': 'sleep 4'}))
        self.assertFalse(fe.is_fw_call('coding__run_shell', {'command': 'cat out/A.txt'}))
        self.assertTrue(fe.is_fw_call('coding__run_shell', {'command': '( python3 x )'}))


def wait_msg(statuses):
    return user('Agent wait resumed (collaborator status, not human authorization): ' + json.dumps({'statuses': statuses}))


def spawn(x):
    return [call('team_spawn', {'agent_id': x}, 'call_spawn_' + x), out('call_spawn_' + x, {'created': True})]


class LeadTests(unittest.TestCase):
    cell = {'platform': 'linux', 'fault': 'F12b', 'lead_retry': True, 'max_waits': 70}

    def test_wait_names_only_the_nodes_not_finished(self):
        items = [user('go')] + spawn('A') + spawn('B') + [wait_msg({'A': {'status': 'completed', 'final_output': 'node A finished'}})]
        r = fe.lead_reply(items, self.cell)
        self.assertEqual((r['name'], r['args']['agent_ids']), ('team_wait_agent', ['B']))
        mac = dict(self.cell, platform='macos')
        self.assertEqual(fe.lead_reply(items, mac)['args']['agent_ids'], ['A', 'B'])    # macOS cells unchanged

    def test_failed_b_is_re_asked_once_with_a_board_mention_not_a_stop(self):
        failed = {'A': {'status': 'completed', 'final_output': 'node A finished'},
                  'B': {'status': 'completed', 'final_output': 'node B FAILED: the managed shell reports timed_out, exit code None'}}
        items = [user('go')] + spawn('A') + spawn('B') + [wait_msg(failed)]
        r = fe.lead_reply(items, self.cell)
        self.assertEqual((r['name'], r['call_id']), ('team_post_board', 'call_retry_B'))
        self.assertIn('@B', r['args']['message'])
        # after the retry the old FAILED does not stop the plan: the lead waits for attempt 2
        items += [call('team_post_board', {}, 'call_retry_B'), out('call_retry_B', {'ok': True}), wait_msg(failed)]
        r = fe.lead_reply(items, self.cell)
        self.assertEqual((r['name'], r['args']['agent_ids']), ('team_wait_agent', ['B']))
        # and after attempt 2 the plan goes on with C
        done = dict(failed, B={'status': 'completed', 'final_output': 'node B finished (attempt 2)'})
        items += [wait_msg(done)]
        r = fe.lead_reply(items, self.cell)
        self.assertEqual((r['name'], r['args']['agent_id']), ('team_spawn', 'C'))

    def test_without_the_retry_option_a_failed_node_stops_the_lead(self):
        failed = {'A': {'status': 'completed', 'final_output': 'node A finished'},
                  'B': {'status': 'completed', 'final_output': 'node B FAILED: x'}}
        items = [user('go')] + spawn('A') + spawn('B') + [wait_msg(failed)]
        r = fe.lead_reply(items, dict(self.cell, lead_retry=False))
        self.assertEqual(r['kind'], 'text')
        self.assertTrue(r['text'].startswith('Stopping'))

    def test_check_lead_reads_files_through_the_managed_shell_on_linux(self):
        done = {'A': {'status': 'completed', 'final_output': 'node A finished'},
                'B': {'status': 'completed', 'final_output': 'node B finished'}}
        items = [user('go')] + spawn('A') + spawn('B') + [wait_msg(done)]
        r = fe.lead_reply(items, dict(self.cell, lead='check', fault='F1'))
        self.assertEqual((r['name'], r['args']['command']), ('coding__run_shell', 'cat out/A.txt'))

    def test_retry_is_attributed_to_the_lead_script(self):
        with tempfile.TemporaryDirectory() as d:
            fe.WRITTEN.clear()
            fe.side_effects([], {'kind': 'call', 'name': 'team_post_board', 'call_id': 'call_retry_B', 'args': {}}, 'lead',
                            cell={'fault': 'F12b'}, run_dir=d)
            with open(os.path.join(d, 'actors.jsonl')) as f:
                rec = json.loads(f.readline())
            self.assertEqual((rec['actor'], rec['action'], rec['node']), ('lead script', 'retry', 'B'))
            ledger = [{'event': 'start', 'node': 'B', 'attempt': 1, 'ts': 5.0}, {'event': 'start', 'node': 'B', 'attempt': 2, 'ts': 9.0}]
            with open(os.path.join(d, 'ledger.jsonl'), 'w') as f:
                for e in ledger:
                    f.write(json.dumps(e) + '\n')
            with open(os.path.join(d, 'actors.jsonl'), 'w') as f:
                for a in ({'actor': 'lead script', 'action': 'spawn', 'node': 'B', 'call': 'call_spawn_B', 'ts': 1.0},
                          {'actor': 'lead script', 'action': 'retry', 'node': 'B', 'call': 'call_retry_B', 'ts': 8.0}):
                    f.write(json.dumps(a) + '\n')
            att = ad.write_attribution(d)
            self.assertEqual([s['action'] for s in att['worker_starts']], ['spawn', 'retry'])   # no start is OpenWorker's own


class PlanTests(unittest.TestCase):
    def plan(self):
        return [c for c in cr.build_plan() if c['system'] == 'openworker' and c.get('remote') == 'linux']

    def test_linux_cells_are_remote_labelled_apart_and_never_run_here(self):
        cells = self.plan()
        self.assertTrue(cells)
        for c in cells:
            self.assertEqual(c['argv'][c['argv'].index('--label') + 1], 'counted-owl')
            self.assertIn('--ow-platform', c['argv'])
        ran = []
        status, _ = cr.execute(cells, tempfile.mkdtemp(), {}, runner=lambda c, r, e: ran.append(c) or (None, 0, ''),
                               recheck=lambda r: [])
        self.assertEqual((status, ran), (0, []))

    def test_registered_counts(self):
        by = {c['id']: c for c in self.plan()}
        self.assertEqual(by['openworker:none-stamp-linux']['runs'], 1)
        self.assertEqual(by['openworker:f1-stamp-linux']['runs'], 1)
        self.assertEqual(by['openworker:f2-stamp-linux']['runs'], 3)
        self.assertEqual(by['openworker:f7-stamp-linux-docs']['runs'], 3)
        self.assertEqual(by['openworker:f7-stamp-linux-none']['runs'], 1)
        self.assertEqual(by['openworker:f12b-stamp-linux']['runs'], 3)
        self.assertEqual(by['openworker:f12a-stamp-linux']['runs'], 1)       # registered "not reachable"
        self.assertIn(('openworker', 'F12a'), cr.NOT_REACHABLE)

    def test_nothing_of_openworker_is_left_pending(self):
        self.assertEqual({f for (s, f) in cr.NOT_RUN if s == 'openworker'}, set())

    def test_run_prefix_matches_the_run_names(self):
        by = {c['id']: c for c in self.plan()}
        self.assertEqual(cr.run_prefix(by['openworker:f2-check-linux'] if 'openworker:f2-check-linux' in by else by['openworker:f2-stamp-linux']).split('-')[:3], ['counted', 'owl', 'f2'])
        self.assertEqual(cr.run_prefix(by['openworker:f7-stamp-linux-none']), 'counted-owl-f7-stamp-rec-none-')
        self.assertEqual(cr.run_prefix(by['openworker:f7-stamp-linux-docs']), 'counted-owl-f7-stamp-')
        self.assertEqual(cr.run_prefix(by['openworker:none-stamp-linux']), 'counted-owl-none-stamp-')

    def test_linux_commands_are_printed_not_run_and_name_every_run(self):
        text = cr.linux_commands()
        self.assertIn('--ow-platform linux', text)
        n = sum(c['runs'] for c in self.plan())
        self.assertEqual(text.count('python3 run_cell.py '), n)
        self.assertNotIn('ssh ', text.replace('# ', ''))      # it connects to nothing and tells the person what to run

    def test_linux_record_must_carry_the_linux_runtime_and_a_machine_class(self):
        pins = cr.load_pins()
        c = {'system': 'openworker', 'baseline': False, 'fault': 'F2', 'remote': 'linux'}
        good = {'counted': True, 'platform': 'linux', 'oracle': 'FAIL',
                'versions': {'openworker_source_commit': pins['openworker']['commit'],
                             'sdk_package': '@openworkerai/harness-sdk@' + pins['openworker']['sdk_version'],
                             'runtime_package': '@openworkerai/harness-runtime-linux-arm64@0.1.0-beta.6', 'machine_class': 'Linux aarch64'}}
        self.assertEqual(cr.check_record(c, good, pins), [])
        as_recorded = json.loads(json.dumps(good))      # the adapter writes the folder name, without the npm scope
        as_recorded['versions']['runtime_package'] = 'harness-runtime-linux-arm64@0.1.0-beta.6'
        self.assertEqual(cr.check_record(c, as_recorded, pins), [])
        bad = json.loads(json.dumps(good))
        bad['versions']['runtime_package'] = '@openworkerai/harness-runtime-darwin-arm64@0.1.0-beta.6'
        self.assertTrue(cr.check_record(c, bad, pins))
        bad = json.loads(json.dumps(good))
        bad['platform'] = 'macos'
        self.assertTrue(cr.check_record(c, bad, pins))


class SanitizerAndAdapterTests(unittest.TestCase):
    def test_host_name_is_replaced_as_a_whole_word_only(self):
        import socket
        orig = socket.gethostname
        socket.gethostname = lambda: 'buildhost1'
        try:
            t = run_ow.sanitize('ssh buildhost1 failed; the buildhost1-app and buildhost12 stay; /srv/lab/runs/r', '/srv/lab')
        finally:
            socket.gethostname = orig
        self.assertIn('ssh HOST failed', t)
        self.assertIn('buildhost1-app and buildhost12', t)
        self.assertIn('$FAULT_LAB/runs/r', t)

    def test_port_check_sees_a_listener_and_a_free_port(self):
        import socket
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        s.listen(1)
        port = s.getsockname()[1]
        self.assertTrue(ad._port_taken(port))
        s.close()
        self.assertFalse(ad._port_taken(port))

    def test_machine_class_has_no_names(self):
        mc = ad.machine_class()
        self.assertRegex(mc, r'vCPU')
        import socket
        self.assertNotIn(socket.gethostname(), mc)

    @unittest.skipUnless(os.path.exists('/proc/self/stat'), 'Linux only')
    def test_ancestry_script_records_a_chain(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([sys.executable, os.path.join(AD, 'ancestry.py'), d, 'B'], check=True)
            with open(os.path.join(d, 'ancestry.jsonl')) as f:
                rec = json.loads(f.readline())
            self.assertEqual(rec['node'], 'B')
            self.assertEqual(rec['chain'][0]['pid'] != 0, True)


if __name__ == '__main__':
    unittest.main()
