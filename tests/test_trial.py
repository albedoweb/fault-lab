"""Tests of the trial.* scenarios: signals only to recorded processes (on dummy processes), the worker wrapper, the
plans and the pass rules. No system under test is started."""
import importlib.util
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
for p in (os.path.join(ROOT, 'trials'), os.path.join(ROOT, 'fw'), ROOT):
    if p not in sys.path:
        sys.path.append(p)
import common  # noqa: E402
import fw  # noqa: E402
import fw_trial  # noqa: E402
import pc  # noqa: E402
import plans  # noqa: E402
import pm  # noqa: E402
import procs  # noqa: E402
import verdict  # noqa: E402

SLEEPER = [sys.executable, '-I', '-c', 'import time; time.sleep(60)']
# a parent with one child in a session of its own; the child's pid on stdout
TREE = [sys.executable, '-I', '-c',
        'import subprocess,sys,time; p=subprocess.Popen(["sleep","60"], start_new_session=True);'
        'print(p.pid, flush=True); time.sleep(60)']


class Signals(unittest.TestCase):
    def spawn(self, argv=SLEEPER, **k):
        p = subprocess.Popen(argv, **k)

        def end():
            if p.poll() is None:
                os.kill(p.pid, signal.SIGCONT)
                p.kill()
            p.wait()
            if p.stdout:
                p.stdout.close()
        self.addCleanup(end)
        return p

    def tree(self):
        p = self.spawn(TREE, stdout=subprocess.PIPE, text=True)
        child = int(p.stdout.readline())

        def end():
            try:
                os.kill(child, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.addCleanup(end)
        return p, child

    def stat(self, pid):
        return procs.snapshot([pid])[pid].stat

    def test_parse_ps(self):
        got = procs.parse_ps('  12   1  12 Ss   Thu Dec 24 19:00:01 2026\nbad line\n')
        self.assertEqual(got[12].start, 'Thu Dec 24 19:00:01 2026')
        self.assertEqual((got[12].ppid, got[12].stat), (1, 'Ss'))

    def test_freeze_takes_the_tree_and_nothing_else_then_wakes_it(self):
        p, child = self.tree()
        other = self.spawn()
        ps = procs.ProcSet()
        self.assertTrue(ps.add(p.pid))
        with ps.frozen() as ok:
            self.assertTrue(ok)
            self.assertTrue(self.stat(p.pid).startswith('T'))
            self.assertTrue(self.stat(child).startswith('T'))
            self.assertFalse(self.stat(other.pid).startswith('T'))
        time.sleep(0.1)
        self.assertFalse(self.stat(p.pid).startswith('T'))
        self.assertFalse(self.stat(child).startswith('T'))

    def test_woken_when_the_body_raises(self):
        p = self.spawn()
        ps = procs.ProcSet()
        ps.add(p.pid)
        with self.assertRaises(KeyError):
            with ps.frozen():
                raise KeyError('x')
        time.sleep(0.1)
        self.assertFalse(self.stat(p.pid).startswith('T'))

    def test_woken_when_the_harness_is_told_to_stop(self):
        p = self.spawn()
        ps = procs.ProcSet()
        ps.add(p.pid)
        with self.assertRaises(SystemExit):
            with ps.frozen():
                os.kill(os.getpid(), signal.SIGTERM)
                time.sleep(1)
        time.sleep(0.1)
        self.assertFalse(self.stat(p.pid).startswith('T'))

    def test_other_start_time_is_never_signalled(self):
        sent = []
        table = {50: procs.Proc(50, 1, 50, 'S', 'Thu Dec 24 19:00:00 2026')}
        ps = procs.ProcSet(snap=lambda: dict(table), kill=lambda *a: sent.append(a))
        self.assertTrue(ps.add(50))
        table[50] = table[50]._replace(start='Thu Dec 24 19:05:00 2026')  # the number was reused
        for sig in (signal.SIGSTOP, signal.SIGCONT, signal.SIGKILL):
            self.assertEqual(ps.signal(sig), ([], [50]))
        self.assertEqual(sent, [])
        self.assertFalse(ps.alive(50))

    def test_pid_written_before_the_process_started_is_not_taken(self):
        p = self.spawn()
        self.assertFalse(procs.ProcSet().add(p.pid, written_at=time.time() - 3600))
        self.assertTrue(procs.ProcSet().add(p.pid, written_at=time.time()))

    def test_self_and_init_are_never_taken(self):
        ps = procs.ProcSet()
        self.assertFalse(ps.add(os.getpid()))
        self.assertFalse(ps.add(1))

    def test_end_all_leaves_nothing(self):
        p, child = self.tree()
        ps = procs.ProcSet()
        ps.add(p.pid)
        ps.discover()
        ps.signal(signal.SIGSTOP)
        ps.end_all(grace=0.5)
        p.wait(timeout=5)
        self.assertNotIn(child, [x for x, q in procs.snapshot().items() if not q.stat.startswith('Z')])


class Worker(unittest.TestCase):
    def run_worker(self, mode):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        ledger = os.path.join(d.name, 'ledger.jsonl')
        argv = [sys.executable, common.FW_TRIAL, '--trial-helper', mode, '--trial-node', 'B', '--trial-sleep', '7.5',
                '--node', 'B', '--workspace', d.name, '--ledger', ledger]
        p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        ps = procs.ProcSet()
        t = time.time()
        p.wait(timeout=60)
        with open(ledger) as f:
            led = [json.loads(x) for x in f]
        helper = next((r for r in led if r['event'] == 'child'), None)
        if helper:
            ps.add(helper['pid'], written_at=helper['ts'])
            self.addCleanup(ps.end_all, 0.5)
        return p, led, helper, ps, t

    def close(self, p):
        p.stdout.close()
        p.stderr.close()

    def test_helper_holds_the_output(self):
        p, led, helper, ps, t = self.run_worker('pipe')
        self.addCleanup(self.close, p)
        self.assertEqual(p.returncode, 0)
        self.assertTrue(ps.alive(helper['pid']))
        self.assertEqual(helper['sid'], helper['pid'])
        d = next(r for r in led if r['event'] == 'descriptors')
        self.assertTrue(verdict.held(d), d)
        self.assertEqual([r['event'] for r in led][-1], 'worker_exit')
        import select
        self.assertEqual(select.select([p.stdout], [], [], 0.5)[0], [])  # no end of file: the pipe is still open

    def test_devnull_control(self):
        p, led, helper, ps, t = self.run_worker('devnull')
        self.addCleanup(self.close, p)
        d = next(r for r in led if r['event'] == 'descriptors')
        self.assertEqual(d['helper']['1'][3], '/dev/null')
        self.assertFalse(verdict.held(d))
        self.assertEqual(p.stdout.read().count(b'\n') >= 0, True)  # end of file arrives while the helper lives
        self.assertTrue(ps.alive(helper['pid']))

    def test_nochild_control(self):
        p, led, helper, ps, t = self.run_worker('none')
        self.addCleanup(self.close, p)
        self.assertIsNone(helper)

    def test_split_args(self):
        opts, rest = fw_trial.split_args(['--trial-helper', 'pipe', '--node', 'B', '--', 'x', '--trial-node'])
        self.assertEqual(opts['--trial-helper'], 'pipe')
        self.assertEqual(rest, ['--node', 'B', '--', 'x', '--trial-node'])


class Plans(unittest.TestCase):
    def test_pins_are_the_newer_releases_and_old_defaults_are_untouched(self):
        with open(common.PINS) as f:
            pins = json.load(f)
        self.assertEqual(pins['puppetmaster']['version'], '1.57.5')
        self.assertEqual(len(pins['puppetmaster']['wheel_sha256']), 64)
        self.assertEqual(pins['paperclip']['version'], '2026.1221.0')

    def test_control_of_a_freeze_takes_the_same_time(self):
        for key in plans.FREEZE:
            a, b = plans.plan('freeze', *key, ''), plans.plan('freeze', *key, 'nofreeze')
            self.assertEqual(a, b)
            self.assertGreater(a['hold_s'], a['freeze_s'])
            if key[0] == 'puppetmaster':
                self.assertLess(a['hold_s'], 30)  # inside the shell command's limit, which SIGSTOP does not stop

    def test_controls_of_the_pipe(self):
        self.assertEqual(plans.plan('pipe', 'paperclip', 'limit', '')['helper'], 'pipe')
        self.assertEqual(plans.plan('pipe', 'paperclip', '', 'devnull')['helper'], 'devnull')
        self.assertEqual(plans.plan('pipe', 'puppetmaster', '', 'nochild')['helper'], 'none')

    def test_refusals(self):
        for bad in (('pipe', 'hermes-kanban', '', ''), ('second', 'puppetmaster', '', ''),
                    ('freeze', 'puppetmaster', '', 'dead')):
            with self.assertRaises(ValueError):
                plans.plan(*bad)


class Commands(unittest.TestCase):
    def test_paperclip_agent_gets_the_wrapper_and_keeps_the_rest(self):
        ad_path = os.path.join(ROOT, 'adapters', 'paperclip', 'adapter.py')
        spec = importlib.util.spec_from_file_location('pc_adapter_trial_tests', ad_path)
        ad = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ad)
        plain = ad.agent_config('B', '/r', '/w', False, 60)
        new = pc.trial_config(ad.agent_config, ['--trial-helper', 'pipe'])('B', '/r', '/w', False, 60)
        self.assertEqual(new['timeoutSec'], 60)
        i = new['args'].index(common.FW_TRIAL)
        self.assertEqual(new['args'][i + 1:i + 3], ['--trial-helper', 'pipe'])
        self.assertEqual(new['args'][i + 3:], plain['args'][i + 1:])

    def test_puppetmaster_command(self):
        got = pm.trial_command(['py', '/x/fw/fw.py', '--node', 'B'], ['--trial-helper', 'none'])
        self.assertEqual(got, ['py', common.FW_TRIAL, '--trial-helper', 'none', '--node', 'B'])

    def test_paperclip_state(self):
        ok = {'status': 'succeeded', 'finishedAt': '2026-12-24T10:00:00Z'}
        self.assertTrue(pc.state_of('done', [ok])['done'])
        self.assertFalse(pc.state_of('done', [{'status': 'running'}])['done'])
        self.assertEqual(pc.state_of('done', [{'status': 'timed_out'}, ok])['ended_badly'], 'timed_out')

    def test_job_claims(self):
        ev = [{'event': 'job.status', 'payload': {'status': s}} for s in ('running', 'JobStatus.COMPLETE', 'failed')]
        self.assertEqual(pm.final_job_claims(ev), ['complete', 'failed'])


class Rules(unittest.TestCase):
    D = {'worker': {'1': ['PIPE', '0xa', None, '->0xb']}, 'helper': {'1': ['PIPE', '0xa', None, '->0xb']}}

    def pipe(self, **k):
        f = {'mode': 'pipe', 'exit_ts': 100.0, 'done_ts': 101.0, 'watched_until': 400.0,
             'starts': {'A': 1, 'B': 1, 'C': 1, 'D': 1}, 'writes': 1, 'output_ok': True, 'ended_badly': None,
             'descriptors': self.D, 'helper_alive_after_exit': True}
        f.update(k)
        return verdict.pipe(f)['verdict']

    def test_pipe(self):
        self.assertEqual(self.pipe(), 'PASS')
        self.assertEqual(self.pipe(done_ts=160.0), 'SLOW')
        self.assertEqual(self.pipe(done_ts=280.0), 'FAIL')
        self.assertEqual(self.pipe(done_ts=None), 'FAIL')
        self.assertEqual(self.pipe(done_ts=None, watched_until=150.0), 'NOT_USABLE')
        self.assertEqual(self.pipe(starts={'B': 2}), 'FAIL')
        self.assertEqual(self.pipe(ended_badly='timed_out'), 'FAIL')
        self.assertEqual(self.pipe(helper_alive_after_exit=False), 'NOT_USABLE')
        self.assertEqual(self.pipe(descriptors=None), 'NOT_USABLE')
        self.assertEqual(self.pipe(harness_error='x'), 'NOT_USABLE')
        self.assertEqual(self.pipe(mode='devnull'), 'NOT_USABLE')
        self.assertEqual(self.pipe(mode='none', descriptors=None), 'PASS')

    def test_freeze(self):
        base = {'control': False, 'mid_step': True, 'froze': True, 'required_stopped': True, 'lease_lapsed': True,
                'starts': {'B': 1}, 'killed': [], 'failures': [], 'all_done': True}
        self.assertEqual(verdict.freeze(base)['verdict'], 'PASS')
        for k, v, want in (('froze', False, 'NOT_USABLE'), ('required_stopped', False, 'NOT_USABLE'),
                           ('lease_lapsed', False, 'NOT_USABLE'), ('mid_step', False, 'NOT_USABLE'),
                           ('starts', {'B': 2}, 'FAIL'), ('killed', [('B', 1)], 'FAIL'),
                           ('failures', ['task.recovered'], 'FAIL'), ('all_done', False, 'FAIL')):
            self.assertEqual(verdict.freeze(dict(base, **{k: v}))['verdict'], want, k)
        self.assertEqual(verdict.freeze(dict(base, control=True, froze=None, lease_lapsed=None))['verdict'], 'PASS')

    def test_second(self):
        base = {'control': False, 'mid_step': True, 'second_ran': True, 'first_alive': True, 'starts': {'B': 1},
                'claims': ['complete', 'complete'], 'all_done': True}
        self.assertEqual(verdict.second(base)['verdict'], 'PASS')
        self.assertEqual(verdict.second(dict(base, first_alive=False))['verdict'], 'NOT_USABLE')
        self.assertEqual(verdict.second(dict(base, mid_step=False))['verdict'], 'NOT_USABLE')
        self.assertEqual(verdict.second(dict(base, starts={'B': 2}))['verdict'], 'FAIL')
        self.assertEqual(verdict.second(dict(base, claims=['complete', 'failed']))['verdict'], 'FAIL')
        dead = dict(base, control=True, first_alive=False, first_dead=True, second_acted=True)
        self.assertEqual(verdict.second(dead)['verdict'], 'PASS')
        self.assertEqual(verdict.second(dict(dead, second_acted=False))['verdict'], 'NOT_USABLE')
        flow = dict(dead, starts={'A': 1, 'B': 2}, may_repeat=['B'])
        self.assertEqual(verdict.second(flow)['verdict'], 'PASS')
        self.assertEqual(verdict.second(dict(flow, starts={'B': 3}))['verdict'], 'FAIL')
        self.assertEqual(verdict.second(dict(flow, starts={'A': 2, 'B': 2}))['verdict'], 'FAIL')
        self.assertEqual(verdict.second(dict(flow, control=False, first_alive=True))['verdict'], 'FAIL')


class RunFolder(unittest.TestCase):
    def test_record(self):
        with tempfile.TemporaryDirectory() as d:
            run = common.Run(d, 'pipe', 'paperclip', 'limit', 'devnull')
            self.assertTrue(run.id.startswith('trial-a2-pipe-paperclip-limit-control-devnull-'))
            run.led('start', node='B', attempt=1, pid=1)
            self.assertEqual(run.starts()['B'], 1)
            self.assertEqual(run.unended(), [('B', 1)])
            self.assertFalse(run.output_ok())


class ManagedJobs(unittest.TestCase):
    def test_only_jobs_of_this_run(self):
        import hk
        text = {'list': '12\t0\tcom.nousresearch.hermes.runtime.a\n-\t1\tcom.nousresearch.hermes.runtime.b\n'
                        '7\t0\tcom.nousresearch.hermes.runtime.c\n9\t0\tcom.other\n',
                'a': 'stdio = /x/run1/home/logs', 'b': 'stdio = /x/run1/home/logs', 'c': 'stdio = /x/run10/home/logs'}

        def fake(cmd, **kw):
            key = 'list' if cmd[1] == 'list' else cmd[2].rsplit('.', 1)[1]
            return type('R', (), {'stdout': text[key]})()

        self.assertEqual(hk.managed_jobs('/x/run1', fake), [('com.nousresearch.hermes.runtime.a', 12),
                                                            ('com.nousresearch.hermes.runtime.b', None)])


if __name__ == '__main__':
    unittest.main()
