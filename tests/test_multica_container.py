"""The Multica server in a container: the docker command line, the refusal on an open address, the removal, and a computer
without Docker. No Docker and no Multica is run."""
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path.split('/')))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ad = load('mul_adapter_container', 'adapters/multica/adapter.py')
ct = ad.container


class Fake:
    """Stands in for `docker`: records every command and answers like a Docker that works."""

    def __init__(self, fail=(), left=''):
        self.calls, self.fail, self.left = [], fail, left

    def __call__(self, args, env, limit):
        self.calls.append(args[1:])
        if args[1] in self.fail:
            return 1, '', 'no'
        if args[1] == 'info':
            return 0, 'aarch64', ''
        if args[1:3] == ['ps', '-a'] or args[1:3] == ['network', 'ls']:
            return 0, self.left, ''
        return 0, '', ''


def docker(**kwargs):
    fake = Fake(**kwargs)
    return ct.Docker(run=fake, binary='docker'), fake


class CommandLine(unittest.TestCase):
    def test_published_on_this_computer_only_and_nothing_mounted(self):
        d, _ = docker()
        args = d.create_args(18080, '/r/server.env')
        self.assertEqual(args[args.index('-p') + 1], '127.0.0.1:18080:18080')
        self.assertEqual((args[args.index('--memory') + 1], args[args.index('--cpus') + 1]), ('4g', '2'))
        self.assertTrue(d.name.startswith('faultlab-') and d.network.startswith('faultlab-'))
        for word in ('-v', '--volume', '--mount', '--privileged', '--network=host'):
            self.assertNotIn(word, args)
        self.assertNotIn('docker.sock', ' '.join(args))
        self.assertEqual(d.start_command(), ['docker', 'start', '-a', d.name])

    def test_the_binary_is_copied_in_and_the_secrets_go_by_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = os.path.join(tmp, 'x')
            open(binary, 'w').close()
            d, fake = docker()
            d.create(18080, {'JWT_SECRET': 's3'}, os.path.join(tmp, 'server.env'), binary)
            self.assertEqual([c[0] for c in fake.calls[1:]], ['network', 'create', 'cp'])
            self.assertNotIn('s3', ' '.join(sum(fake.calls, [])))
            self.assertFalse(os.path.exists(os.path.join(tmp, 'server.env.app')))

    def test_kill_is_sigkill_and_no_answer_is_not_gone(self):
        d, fake = docker(fail=('inspect',))
        d.kill()
        self.assertEqual(fake.calls[-1], ['kill', '--signal', 'KILL', d.name])
        self.assertIsNone(d.state())
        self.assertTrue(d.running())


class OpenAddress(unittest.TestCase):
    here = 'p11\nf5\nn127.0.0.1:15432\np22\nf9\nn127.0.0.1:18080\n'
    ports = 'faultlab-multica-x-server\t127.0.0.1:18080->18080/tcp\n'

    def check(self, lsof, ports):
        return ct.check_addresses(lsof, ports, {11}, [15432], 18080)

    def test_only_this_computer(self):
        self.assertIn('Nothing on another address', self.check(self.here, self.ports))
        self.assertIn('Nothing', self.check(self.here + 'p33\nn*:7000\n', self.ports))      # another program of mine

    def test_refused(self):
        for lsof, ports in ((self.here + 'p11\nn*:8096\n', self.ports),
                            (self.here.replace('n127.0.0.1:18080', 'n*:18080'), self.ports),
                            (self.here, self.ports.replace('127.0.0.1:18080->', '0.0.0.0:18080->')),
                            (self.here, self.ports + 'faultlab-multica-x-b\t[::]:8096->8096/tcp\n')):
            with self.assertRaisesRegex(RuntimeError, 'beyond this computer'):
                self.check(lsof, ports)
        for lsof, ports in (('', self.ports), (self.here, '')):
            with self.assertRaises(RuntimeError):
                self.check(lsof, ports)


class Removal(unittest.TestCase):
    def adapter(self, **kwargs):
        m = object.__new__(ad.Multica)
        m.watch, m.procs = mock.Mock(), []
        m.docker, self.fake = docker(**kwargs)
        return m

    def test_stop_services_stops_and_removes(self):
        m = self.adapter()
        self.assertEqual(m.stop_services(), [])
        done = [c[:2] for c in self.fake.calls]
        for command in (['stop', '--time'], ['rm', '-f'], ['network', 'rm']):
            self.assertIn(command, done)
        self.assertNotIn('prune', sum(self.fake.calls, []))

    def test_something_left_is_said(self):
        self.assertIn('not removed', self.adapter(left='abc').stop_services()[0])

    def test_failed_start_leaves_the_container_to_the_removal(self):
        build = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, build)
        os.mkdir(os.path.join(build, 'linux'))
        open(os.path.join(build, 'linux', 'server'), 'w').close()
        m = object.__new__(ad.Multica)
        m.m = m.run_dir = build
        m.env = {'DATABASE_URL': 'postgres://x@127.0.0.1:1/postgres'}
        d, fake = docker(fail=('create',))
        with mock.patch.object(ct, 'Docker', lambda: d), mock.patch.object(ad.atexit, 'register') as later, \
                mock.patch.object(ad.signal, 'signal'):
            with self.assertRaisesRegex(RuntimeError, 'docker create failed'):
                m._create_container()
        self.assertIs(m.docker, d)                  # stop_services has something to remove
        later.assert_called_once_with(d.remove)     # and so has the end of the process
        with open(os.path.join(build, 'server.env')) as f:
            self.assertIn('@host.docker.internal:1/', f.read())


class WithoutDocker(unittest.TestCase):
    def setUp(self):
        self.saved = mock.patch.dict(os.environ)
        self.saved.start()
        self.addCleanup(self.saved.stop)
        os.environ.pop(ct.HOST_OPTION, None)

    def test_no_docker_command_stops_with_a_plain_message(self):
        with mock.patch.object(ct.shutil, 'which', lambda n: None), mock.patch.object(ct.os, 'access', lambda *a: False):
            with self.assertRaisesRegex(SystemExit, 'Docker is needed.*reachable from your network'):
                ad.check_server_mode()

    def test_docker_that_does_not_answer(self):
        with self.assertRaisesRegex(RuntimeError, 'does not answer'):
            docker(fail=('info',))

    def test_the_host_only_when_asked(self):
        self.assertEqual(ct.mode(), 'container')
        self.assertEqual(ad.server_binary('b'), os.path.join('b', 'linux', 'server'))
        os.environ[ct.HOST_OPTION] = 'host'
        self.assertEqual(ad.server_binary('b'), os.path.join('b', 'bin', 'server'))
        with mock.patch.object(sys, 'stderr') as err:
            ad.check_server_mode()
        self.assertIn('reachable from your network', ''.join(c.args[0] for c in err.write.call_args_list))
        os.environ[ct.HOST_OPTION] = 'yes'
        with self.assertRaises(RuntimeError):
            ct.mode()


class ServerFault(unittest.TestCase):
    """F7a with the server in a container: `docker kill`, gone by Docker's word, started again."""

    def drive(self, dies, comes_back=True):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        ledger = os.path.join(d, 'ledger.jsonl')
        with open(ledger, 'w') as f:
            f.write('{"event": "start", "node": "B", "attempt": 1, "ts": 0}\n')
        m = object.__new__(ad.Multica)
        m.watch, m.run_dir, m.workspace = mock.Mock(), d, d
        m.procs = [{'name': 'server', 'pid': 1, 'pgid': 1, 'container': 'faultlab-multica-x-server'}]
        m.docker = mock.Mock()
        up = [True]
        m.docker.state.side_effect = lambda: (up[0], 4242, 0 if up[0] else 137)
        m.docker.running.side_effect = lambda: up[0]
        m.docker.kill.side_effect = (lambda: up.__setitem__(0, False)) if dies else (lambda: None)
        m.start_server = mock.Mock(side_effect=None if comes_back else RuntimeError('no answer'))
        m.create_lead_agent = lambda: None
        m.cli_json = lambda *a: {'id': 'i', 'identifier': 'I'}
        m.cli_run = lambda *a: mock.Mock(returncode=0)
        m.children = lambda pid: {'A': {'status': 'done', 'id': 'a'}}

        def records():
            with open(ledger) as f:
                return [ad.json.loads(x) for x in f]
        with mock.patch.object(ad.time, 'sleep'), mock.patch.object(ad.os, 'killpg') as killpg:
            m.drive(records, fault={'fault': 'F7a', 'params': {'coordinator': 'server'}}, timeout=1.0, idle_limit=1.0)
        killpg.assert_not_called()
        return m, records()

    def test_killed_and_started_again(self):
        m, records = self.drive(dies=True)
        m.docker.kill.assert_called_once()
        m.start_server.assert_called_once()
        self.assertEqual([r['event'] for r in records[1:] if r['event'] != 'kill_check'],
                         ['coordinator_stop', 'fault_fired', 'coordinator_restart'])
        check = [r for r in records if r['event'] == 'kill_check'][0]
        self.assertEqual((check['pid'], check['gone']), (4242, True))

    def test_a_container_that_stays_is_not_a_fault(self):
        m, records = self.drive(dies=False)     # takes the 5 s the harness gives a killed process
        m.start_server.assert_not_called()
        self.assertIn('harness_error', [r['event'] for r in records])
        self.assertNotIn('fault_fired', [r['event'] for r in records])

    def test_no_second_start_is_an_unusable_run(self):
        _, records = self.drive(dies=True, comes_back=False)
        self.assertIn('not started again', [r for r in records if r['event'] == 'harness_error'][0]['reason'])
        self.assertNotIn('coordinator_restart', [r['event'] for r in records])


if __name__ == '__main__':
    unittest.main()
