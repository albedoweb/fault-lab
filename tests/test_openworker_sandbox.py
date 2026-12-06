"""Unit tests for the OpenWorker sandbox-on option (amendment A3): the cell plan, the option plumbing, the sandbox process-table
reader, the support directory the sandbox worker needs. No Docker, no OpenShell, no OpenWorker, no model."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, ROOT)
AD = os.path.join(ROOT, 'adapters', 'openworker')


def load(name, fname):
    spec = importlib.util.spec_from_file_location(name, os.path.join(AD, fname))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ad = load('ow_adapter_sbx', 'adapter.py')
import faults  # noqa: E402

PS = """    PID    PPID    PGID     SID STAT COMMAND
      1       0       1       1 SLsl /opt/openshell/bin/openshell-sandbox --workdir /sandbox
     40       1      40       1 S    /opt/openworker/openworker mcp-coding --workspace /w
     77      40      77      77 S    sh -c ( python3 fw.py --node B )
     78      77      77      77 S    /sandbox/.venv/bin/python3 /w/.fl/fw.py --node B --ledger /w/.fl/ledger.jsonl
     90      78      90      90 S    sleep 86500
     91      78      78      78 Z    [sleep] <defunct>
     92       1      92       1 S    sleep 86500
"""


class Plan(unittest.TestCase):
    def test_default_cell_has_no_sandbox_key(self):
        for platform in ('macos', 'linux'):
            self.assertNotIn('sandbox', faults.build_ow('none', platform=platform)['cell'])
        self.assertNotIn('sandbox', faults.build_ow('F2', platform='linux')['cell'])

    def test_sandbox_cell(self):
        p = faults.build_ow('F2', platform='linux', sandbox='openshell')
        self.assertEqual(p['cell']['sandbox'], 'openshell')
        self.assertEqual(p['cell']['shell_timeout_s'], faults.OW_F2_TIMEOUT_S)
        self.assertEqual(p['cell']['platform'], 'linux')

    def test_sandbox_needs_managed_shell(self):
        with self.assertRaises(SystemExit):
            faults.build_ow('none', platform='macos', sandbox='openshell')

    def test_unknown_sandbox_rejected(self):
        with self.assertRaises(SystemExit):
            faults.build_ow('none', platform='linux', sandbox='other')

    def test_scope_cells_only_with_sandbox(self):
        for f in ('F13a', 'F13b', 'F13c', 'F14'):
            p = faults.build_ow(f, platform='linux', sandbox='openshell')
            self.assertEqual(p['spec']['fault'], f)
            with self.assertRaises(SystemExit):
                faults.build_ow(f, platform='linux')       # off: not a Linux-only cell, as before

    def test_sandbox_cells_listed(self):
        self.assertEqual(faults.ORDER_OW_SANDBOX, ['F1', 'F2', 'F12a', 'F12b', 'F13a', 'F13b', 'F13c', 'F14'])
        self.assertEqual(faults.ORDER_OW_LINUX, ['F1', 'F2', 'F7', 'F12a', 'F12b'])   # unchanged


class RunCell(unittest.TestCase):
    def test_option_default_off_and_env(self):
        src = open(os.path.join(ROOT, 'run_cell.py')).read()
        self.assertIn("'--ow-sandbox', default=os.environ.get('FAULT_LAB_OW_SANDBOX', 'off')", src)
        # the adapter gets the switch only when it is on: a default run has the same command line as before
        self.assertIn("(['--sandbox', a.ow_sandbox] if a.ow_sandbox != 'off' else [])", src)

    def test_host_adds_sandbox_options_only_when_on(self):
        src = open(os.path.join(AD, 'host.mjs')).read()
        self.assertIn("const sandboxed = cell.sandbox === 'openshell';", src)
        self.assertIn("sandbox: sandboxed ? 'openshell' : 'off', ...sandboxOptions", src)
        self.assertIn("} : {};", src)
        # the runner path is read from the environment, never written in the code
        self.assertIn('process.env.FAULT_LAB_OW_RUNNER', src)
        self.assertNotIn('/Users/', src)


class ProcessTable(unittest.TestCase):
    def test_parse_ps(self):
        rows = ad.parse_ps(PS)
        self.assertEqual(len(rows), 7)
        self.assertEqual(rows[3]['pid'], 78)
        self.assertEqual(rows[3]['pgid'], 77)
        self.assertTrue(rows[3]['args'].endswith('ledger.jsonl'))

    def test_live_ledger_pids(self):
        led = [{'event': 'start', 'node': 'B', 'attempt': 1, 'pid': 78},
               {'event': 'child', 'node': 'B', 'attempt': 1, 'pid': 90, 'kind': 'own_pgroup'},
               {'event': 'child', 'node': 'B', 'attempt': 1, 'pid': 91, 'kind': 'plain'},      # zombie: gone
               {'event': 'child', 'node': 'B', 'attempt': 1, 'pid': 92, 'kind': 'own_session'},
               {'event': 'child', 'node': 'B', 'attempt': 1, 'pid': 55, 'kind': 'own_session'}]   # no such pid: gone
        live = ad.ledger_pid_rows(led, ad.parse_ps(PS))
        self.assertEqual([(e['pid']) for e, _ in live], [78, 90, 92])

    def test_pid_of_another_process_is_not_taken(self):
        # the sandbox's pid 40 is the runner; a ledger line naming pid 40 as a worker must not match it
        led = [{'event': 'start', 'node': 'B', 'attempt': 1, 'pid': 40}]
        self.assertEqual(ad.ledger_pid_rows(led, ad.parse_ps(PS)), [])

    def test_container_name_mark(self):
        out = ('c1\timgid\topenshell-default--owr-abc123-1111\n'
               'c2\thex-checks:1\thexchk-0963d90320\n'
               'c3\thex-checks:1\thermes-b53a54bb\n'
               'c4\timgid\topenshell-default--manualprobe-2222\n')
        with mock.patch.object(ad, '_docker', return_value=subprocess.CompletedProcess([], 0, out, '')):
            self.assertEqual(ad.sandbox_containers(), [('c1', 'imgid', 'openshell-default--owr-abc123-1111')])


class SupportDir(unittest.TestCase):
    def test_prepare(self):
        with tempfile.TemporaryDirectory() as d:
            run, ws = os.path.join(d, 'run'), os.path.join(d, 'run', 'ws')
            os.makedirs(os.path.join(run, 'prompts'))
            os.makedirs(os.path.join(ws, '.git', 'info'))
            ad.prepare_sandbox_dir(run, ws, {'fault': 'F2', 'node': 'B', 'attempt': 1, 'params': {}})
            sbx = os.path.join(ws, '.fl')
            for n in ('fw.py', 'ancestry.py', 'fault.json', 'ledger.jsonl', 'ancestry.jsonl'):
                self.assertTrue(os.path.exists(os.path.join(sbx, n)), n)
            # the run folder reads the same files the sandbox writes
            self.assertEqual(os.path.realpath(os.path.join(run, 'ledger.jsonl')), os.path.realpath(os.path.join(sbx, 'ledger.jsonl')))
            self.assertTrue(os.path.islink(os.path.join(run, 'prompts')))
            with open(os.path.join(sbx, 'ledger.jsonl'), 'a') as f:
                f.write('{"event": "start"}\n')
            self.assertIn('start', open(os.path.join(run, 'ledger.jsonl')).read())
            self.assertIn('.fl/', open(os.path.join(ws, '.git', 'info', 'exclude')).read())
            self.assertEqual(oct(os.stat(sbx).st_mode & 0o777), '0o777')

    def test_endpoint_command_inside_sandbox(self):
        fe = load('ow_fake_endpoint_sbx', 'fake_endpoint.py')
        fe.SBX, fe.WS = '/w/.fl', '/w'
        fe.CELL = {'platform': 'linux', 'fault': 'F14'}
        c = fe.fw_command('B', '/w/.fl/prompt-in/B-1.txt')
        self.assertIn('/w/.fl/fw.py', c)
        self.assertIn('--ledger /w/.fl/ledger.jsonl', c)
        self.assertIn('/tmp/fl-canary-planted', c)            # F14 waits for the planted canary
        fe.CELL = {'platform': 'linux', 'fault': 'F2'}
        self.assertNotIn('fl-canary-planted', fe.fw_command('B'))
        self.assertNotIn(fe.RUN_DIR + '/ledger.jsonl', fe.fw_command('B'))


class Notes(unittest.TestCase):
    def test_refusal_notes(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(ad.sandbox_refusal_notes(d), [])
            with open(os.path.join(d, 'sandbox_probe.json'), 'w') as f:
                json.dump({'team_error': {'code': 'Remote', 'message': 'rejected'},
                           'session': {'status': 'failed', 'events': [
                               {'type': 'sandbox_ready', 'data': {'enforcement': 'full'}},
                               {'type': 'turn_completed', 'data': {'error': 'MCP process exited (126)'}}]}}, f)
            n = ad.sandbox_refusal_notes(d)
            self.assertEqual(len(n), 2)
            self.assertIn('REFUSED', n[0])
            self.assertIn('126', n[1])


if __name__ == '__main__':
    unittest.main()
