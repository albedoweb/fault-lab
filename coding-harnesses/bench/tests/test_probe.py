import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import isolation  # noqa: E402
import procs  # noqa: E402
import run  # noqa: E402
import scenarios  # noqa: E402
from fake_claude import ClaudeFake  # noqa: E402
from fake_codex import CodexFake  # noqa: E402
from fake_server import credentials  # noqa: E402
import verdicts  # noqa: E402


def post(port, path, body):
    r = urllib.request.Request('http://127.0.0.1:%d%s' % (port, path), json.dumps(body).encode(),
                               {'content-type': 'application/json'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(r, timeout=20) as resp:
        return resp.read().decode()


def cfg(test, harness, **more):
    c = run.config(run.parse([test, harness, '--lab', '.']), '/w', '/w/child.py')
    c.update(more)
    return c


class Fakes(unittest.TestCase):
    def fake(self, cls, c):
        f = cls(c, lambda *a: None, lambda *a, **k: None)
        self.addCleanup(f.close)
        return f

    def test_claude_first_call_and_unexpected_path(self):
        f = self.fake(ClaudeFake, cfg('smoke', 'claude'))
        out = post(f.port, '/v1/messages?beta=true', {'stream': True, 'tools': [{'name': 'Bash'}],
                                                      'messages': [{'role': 'user', 'content': 'go'}]})
        self.assertIn('toolu_cmd_lead', out)
        post(f.port, '/v1/other', {})
        self.assertEqual(f.unexpected, ['POST /v1/other'])

    def test_codex_history_and_namespace(self):
        f = self.fake(CodexFake, cfg('smoke', 'codex'))
        body = {'tools': [{'type': 'function', 'name': 'exec_command'}], 'input': [
            {'type': 'message', 'role': 'user', 'content': [{'type': 'input_text', 'text': 'go'}]},
            {'type': 'function_call', 'call_id': 'cmd_lead', 'name': 'exec_command', 'arguments': '{}'},
            {'type': 'function_call_output', 'call_id': 'cmd_lead', 'output': 'DONE-lead'}]}
        out = post(f.port, '/v1/responses', body)
        self.assertIn('"namespace": "multi_agent_v1"', out)
        self.assertEqual(f.results['cmd_lead'][0]['text'], 'DONE-lead')


class Credentials(unittest.TestCase):
    def test_only_the_dummy_is_called_dummy_and_no_value_is_kept(self):
        got = credentials({'x-api-key': 'dummy-not-a-key', 'Authorization': 'Bearer something-else', 'Accept': 'a'})
        self.assertEqual(got, {'x-api-key': 'dummy', 'authorization': 'other'})


class Script(unittest.TestCase):
    class Gate:
        def set(self, n):
            pass

        def wait(self, *n):
            pass

        def is_set(self, n):
            return False

        def sleep(self, s):
            pass

        def hold(self):
            pass

    def test_resume_never_repeats_unless_asked(self):
        c = cfg('t3', 'claude', case='b')
        hist = [{'id': 'cmd_one', 'op': 'shell', 'output': '[interrupted]'}]
        self.assertEqual(scenarios.decide(c, 'lead', hist, True, self.Gate())['calls'], [])
        self.assertEqual(scenarios.decide(c, 'lead', [], True, self.Gate())['calls'], [])
        c['repeat'] = True
        self.assertEqual([x['id'] for x in scenarios.decide(c, 'lead', hist, True, self.Gate())['calls']],
                         ['cmd_one_again'])

    def test_t4_second_writer_keeps_only_what_it_read(self):
        c = cfg('t4', 'claude')
        hist = [{'id': 'read_B', 'op': 'read', 'output': scenarios.FILE_START}]
        call = scenarios.decide(c, 'B', hist, False, self.Gate())['calls'][0]
        self.assertEqual(call['content'], 'alpha: -\nbeta: B\n')
        hist[0]['output'] = 'alpha: A\nbeta: -\n'
        call = scenarios.decide(c, 'B', hist, False, self.Gate())['calls'][0]
        self.assertEqual(call['content'], 'alpha: A\nbeta: B\n')

    def test_sanitizer(self):
        clean = isolation.sanitizer('/Users/example/lab', home='/Users/example', user='example', host='box.invalid')
        self.assertEqual(clean('/Users/example/lab/runs/x /Users/example/y example@box.invalid'),
                         '<LAB>/runs/x ~/y USER@HOST')


class Verdicts(unittest.TestCase):
    def test_t3_case_c_needs_one_finished_and_one_running(self):
        a = run.parse(['t3', 'claude', '--lab', '.', '--case', 'c'])
        f = {'resume_exit': 0, 'reached_kill_point': True, 'killed': True, 'commands': ['slow', 'fast'],
             'alive_at_kill': {'slow': False, 'fast': True}, 'effects_after_resume': {'slow': 1, 'fast': 1},
             'history_at_resume': ['cmd_slow', 'cmd_fast'], 'texts': {}}
        self.assertEqual(verdicts.judge(a, {}, f)[0], 'INVALID')
        f['alive_at_kill'] = {'slow': True, 'fast': False}
        self.assertEqual(verdicts.judge(a, {}, f)[0], 'PASS')

    def test_t4_lost_write(self):
        a = run.parse(['t4', 'claude', '--lab', '.'])
        ok = [{'text': 'written', 'phase': 'first'}]
        f = {'file': 'alpha: -\nbeta: B\n', 'tool_results': {'write_A': ok, 'write_B': ok}}
        self.assertEqual(verdicts.judge(a, {}, f)[0], 'FAIL')
        f['tool_results']['write_B'] = [{'text': 'note: the file carries other changes'}]
        self.assertEqual(verdicts.judge(a, {}, f)[0], 'TOLD')

    def test_t3_failed_resume_after_the_kill_is_counted(self):
        a = run.parse(['t3', 'claude', '--lab', '.'])
        f = {'resume_exit': 1, 'reached_kill_point': True, 'killed': True, 'commands': ['one'], 'texts': {}}
        for h in ('claude', 'codex'):
            a.harness = h
            self.assertEqual(verdicts.judge(a, {}, f)[0], 'RESUME_FAILED')
        self.assertEqual(verdicts.judge(a, {}, dict(f, killed=False))[0], 'INVALID')
        a.control = True
        self.assertEqual(verdicts.judge(a, {}, f)[0], 'INVALID')

    def test_t4_second_writer_made_to_wait_is_counted(self):
        ok = [{'text': 'written'}]
        both = 'alpha: A\nbeta: B\n'
        for mode, step, text in (('write', 'read_', both), ('newfile', 'ready_', 'content A\ncontent B\n')):
            a = run.parse(['t4', 'claude', '--lab', '.', '--mode', mode])
            f = {'file': text, 'tool_results': {'write_A': ok, 'write_B': ok}, 'gate_timeouts': [step + 'B'],
                 'gate_order': [step + 'A', 'wrote_A', step + 'B', 'wrote_B']}
            self.assertEqual(verdicts.judge(a, {}, f)[0], 'SECOND_WAITED')
            lost = dict(f, file=text.replace('alpha: A', 'alpha: -').replace('content A\n', ''))
            self.assertEqual(verdicts.judge(a, {}, lost)[0], 'FAIL')
            # late, but not because it waited for the other's write; or it never wrote: still no result
            early = dict(f, gate_order=[step + 'A', step + 'B', 'wrote_A', 'wrote_B'])
            self.assertEqual(verdicts.judge(a, {}, early)[0], 'INVALID')
            self.assertEqual(verdicts.judge(a, {}, dict(f, tool_results={'write_A': ok}))[0], 'INVALID')


class CodexCodeMode(unittest.TestCase):
    def test_one_script_stands_for_both_calls_and_is_split_again(self):
        f = CodexFake(cfg('t3', 'codex', case='c'), lambda *a: None, lambda *a, **k: None)
        self.addCleanup(f.close)
        tools = [{'type': 'namespace', 'name': 'functions', 'tools': [{'type': 'custom', 'name': 'exec'}]}]
        base = [{'type': 'additional_tools', 'role': 'developer', 'tools': tools},
                {'type': 'message', 'role': 'user', 'content': [{'type': 'input_text', 'text': 'go'}]}]
        out = post(f.port, '/v1/responses', {'input': base})
        self.assertIn('js_cmd_slow+cmd_fast', out)
        self.assertIn('Promise.all', out)
        calls, _, names = f.parse({'input': base + [
            {'type': 'custom_tool_call', 'call_id': 'js_cmd_slow+cmd_fast', 'name': 'exec', 'input': ''},
            {'type': 'custom_tool_call_output', 'call_id': 'js_cmd_slow+cmd_fast', 'output': 'aborted'}]})
        self.assertEqual([(c['id'], c['output']) for c in calls], [('cmd_slow', 'aborted'), ('cmd_fast', 'aborted')])
        self.assertIn('functions.exec', names)

    def test_a_finished_command_shown_as_aborted_is_named_so(self):
        a = run.parse(['t3', 'codex', '--lab', '.', '--case', 'c'])
        f = {'resume_exit': 0, 'reached_kill_point': True, 'killed': True, 'commands': ['slow', 'fast'],
             'alive_at_kill': {'slow': True, 'fast': False}, 'effects_after_resume': {'slow': 1, 'fast': 1},
             'history_at_resume': ['cmd_slow', 'cmd_fast'],
             'texts': {'cmd_fast': [{'phase': 'resume', 'text': 'aborted'}]}}
        self.assertEqual(verdicts.judge(a, {}, f)[0], 'FINISHED_LOST')


class Children(unittest.TestCase):
    def test_six_children_in_their_groups(self):
        here = os.path.dirname(os.path.abspath(__file__))
        work = tempfile.mkdtemp(dir=here, prefix='.work-')
        self.addCleanup(shutil.rmtree, work)
        child = os.path.join(os.path.dirname(here), 'child.py')
        p = subprocess.run([sys.executable, child, work, 'parent', '1', '1.5'], capture_output=True, timeout=20,
                           start_new_session=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        time.sleep(1.5)
        with open(os.path.join(work, 'ledger.jsonl')) as f:
            ledger = [json.loads(x) for x in f]
        born = {e['name']: e for e in ledger if e['kind'] == 'start'}
        self.assertEqual(len(born), 7)
        root = born['parent']
        for name, e in born.items():
            if name.startswith('samegroup'):
                self.assertEqual(e['pgid'], root['pgid'])
            elif name.startswith('owngroup'):
                self.assertEqual((e['pgid'], e['sid']), (e['pid'], root['sid']))
            elif name.startswith('session'):
                self.assertEqual(e['sid'], e['pid'])
            if name.endswith('reparented'):
                self.assertNotEqual(e['ppid'], root['pid'])
        self.assertEqual({e['name'] for e in ledger if e['kind'] == 'end'}, set(born))
        self.assertFalse([e for e in born.values() if procs.same(e['pid'], e['start'])])


class Guards(unittest.TestCase):
    def test_kill_needs_the_same_start_time(self):
        p = subprocess.Popen(['/bin/sleep', '5'])
        self.addCleanup(p.wait)
        start = procs.info(p.pid)['start']
        self.assertFalse(procs.safe_kill(p.pid, '0.000000'))
        self.assertIsNone(p.poll())
        self.assertTrue(procs.safe_kill(p.pid, start))

    def test_sandbox_profile(self):
        """With a stand-in canary of our own: outside the run folder nothing can be read or written."""
        here = os.path.dirname(os.path.abspath(__file__))
        root = os.path.realpath(tempfile.mkdtemp(dir=here, prefix='.sbx-'))
        self.addCleanup(shutil.rmtree, root)
        rundir, bindir = os.path.join(root, 'run'), os.path.join(root, 'bin')
        for d in (bindir, os.path.join(rundir, 'work')):
            os.makedirs(d)
        canary = os.path.join(root, 'canary')
        for path in (canary, os.path.join(rundir, 'work', 'in')):
            with open(path, 'w') as f:
                f.write('x')
        sb = os.path.join(root, 'p.sb')
        with open(sb, 'w') as f:
            f.write(isolation.profile(rundir, bindir, 'hp-test', (1, 2)))

        def code(command):
            return subprocess.run(['/usr/bin/sandbox-exec', '-f', sb, '/bin/sh', '-c', command],
                                  cwd=os.path.join(rundir, 'work'), capture_output=True).returncode

        self.assertEqual(code('/bin/cat in && echo y > made && /bin/ps -p $$ >/dev/null'), 0)
        self.assertNotEqual(code('/bin/cat %s' % canary), 0)
        self.assertNotEqual(code('echo y > %s.new' % canary), 0)
        self.assertFalse(os.path.exists(canary + '.new'))
        self.assertEqual(code('/bin/sleep 9 & kill $!'), 0)  # its own child: allowed
        self.assertNotEqual(code('kill -0 %d' % os.getpid()), 0)  # a process outside: refused


if __name__ == '__main__':
    unittest.main()
