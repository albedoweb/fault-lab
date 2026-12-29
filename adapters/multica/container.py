"""The Multica server in a container, published on 127.0.0.1 only.

Multica's server takes a port and no address, so run on the computer itself it listens on all network interfaces, with the
login code and signing key that stand in this repository. Here the same Linux build of the server runs in a small container
that Docker publishes on 127.0.0.1. PostgreSQL, the daemon and the agent stay on the host; the server reaches PostgreSQL
through `host.docker.internal`, which Docker Desktop allows (plain Docker on Linux does not: the database listens on the
host's 127.0.0.1 only).

Nothing of the host is mounted, no Docker socket, no prune: the binary is copied in, and the container and its network are
removed by name. There is no fall-back to a server on the host; that is a choice of its own (see HOST_WARNING).
"""
import os
import pwd
import re
import secrets
import shutil
import subprocess

IMAGE = 'python:3.12.16-slim'      # a small Debian; only the Go server of Multica runs in it
PREFIX = 'faultlab-multica-'
DB_HOST = 'host.docker.internal'
LOOPBACK = ('127.0.0.1', '::1', 'localhost')
HOST_OPTION = 'FAULT_LAB_MULTICA_SERVER'        # =host, or run_cell.py --multica-server-on-host
HOST_WARNING = 'the Multica server runs on this computer and is reachable from your network'
FALLBACK = ('To run it on this computer all the same, where it is reachable from your network: set %s=host '
            '(run_cell.py --multica-server-on-host).' % HOST_OPTION)


def mode():
    """'container', or 'host' if that was asked for in so many words."""
    value = os.environ.get(HOST_OPTION) or 'container'
    if value not in ('container', 'host'):
        raise RuntimeError('%s must be `host` or `container`, not %r' % (HOST_OPTION, value))
    return value


def parse_lsof(text):
    """[(pid, 'address:port')] of `lsof -Fpn` output."""
    found, pid = [], None
    for line in text.splitlines():
        if line[:1] == 'p':
            pid = int(line[1:])
        elif line[:1] == 'n':
            found.append((pid, line[1:]))
    return found


def check_addresses(lsof_text, docker_text, pids, ports, server_port):
    """One line that says where the run listens. lsof_text: the listening TCP sockets of my user; pids: the processes of
    the run; ports: the ports of the run; docker_text: `name<tab>ports` of the run's containers. Raises RuntimeError if
    anything is open beyond this computer, or if the server's port is not seen (then the check saw nothing)."""
    def loopback(address):
        return address.rpartition(':')[0].strip('[]') in LOOPBACK
    ours = {str(p) for p in ports} | {str(server_port)}
    mine = sorted({a for pid, a in parse_lsof(lsof_text) if pid in pids or a.rpartition(':')[2] in ours})
    published = [(line.partition('\t')[0], p) for line in docker_text.splitlines()
                 for p in re.findall(r'(\S+)->', line.partition('\t')[2])]
    bad = [a for a in mine if not loopback(a)] + ['%s %s' % x for x in published if not loopback(x[1])]
    if bad:
        raise RuntimeError('something listens beyond this computer: %s. The run stops here' % ', '.join(bad))
    if not any(a.rpartition(':')[2] == str(server_port) for a in mine):
        raise RuntimeError('lsof does not show the port of the server, so the addresses are not checked')
    if not any(p.rpartition(':')[2] == str(server_port) for _, p in published):
        raise RuntimeError('docker ps does not show the published port of the server')
    return 'listening, by lsof: %s; published, by docker ps: %s. Nothing on another address.' % (
        ', '.join(mine), ', '.join('%s %s' % x for x in published))


def find_docker():
    for path in (shutil.which('docker'), '/usr/local/bin/docker', '/opt/homebrew/bin/docker',
                 os.path.join(pwd.getpwuid(os.getuid()).pw_dir, '.docker', 'bin', 'docker')):
        if path and os.access(path, os.X_OK):
            return path
    raise RuntimeError('Docker is needed: the Multica server runs in a container, and there is no `docker` command here. '
                       + FALLBACK)


def _run(args, env, limit):
    """(exit code, stdout, stderr). Its own session: a Ctrl-C in the terminal does not cut a removal short."""
    r = subprocess.run(args, capture_output=True, text=True, timeout=limit, env=env, stdin=subprocess.DEVNULL,
                       start_new_session=True)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


class Docker:
    """One container and one network of one run."""

    def __init__(self, run=_run, binary=None):
        self.run = run
        self.binary = binary or find_docker()
        tag = PREFIX + secrets.token_hex(4)
        self.network, self.name = tag, tag + '-server'
        self.env = dict(os.environ)
        self.arch = self._connect()

    def _connect(self):
        """Finds the running Docker, also when HOME is not the user's (the re-run scripts set one of their own)."""
        hosts = [os.environ.get('DOCKER_HOST')] if os.environ.get('DOCKER_HOST') else [None]
        if hosts == [None]:
            sock = os.path.join(pwd.getpwuid(os.getuid()).pw_dir, '.docker', 'run', 'docker.sock')
            hosts += ['unix://' + sock] if os.path.exists(sock) else []
        said = ''
        for host in hosts:
            env = dict(os.environ, **({'DOCKER_HOST': host} if host else {}))
            code, out, err = self.run([self.binary, 'info', '--format', '{{.Architecture}}'], env, 60)
            if code == 0 and out:
                self.env = env
                return out
            said = err or out
        raise RuntimeError('Docker is needed: the Multica server runs in a container, and Docker does not answer (%s). %s'
                           % (' '.join(said.split())[-200:], FALLBACK))

    def call(self, *args, limit=120):
        return self.run([self.binary, *args], self.env, limit)

    def step(self, *args, limit=300):
        code, out, err = self.call(*args, limit=limit)
        if code:
            raise RuntimeError('docker %s failed (exit %d): %s' % (args[0], code, ' '.join(err.split())[-300:]))
        return out

    def create_args(self, port, env_file):
        """The command line of the server's container."""
        return ['create', '--name', self.name, '--network', self.network, '--memory', '4g', '--cpus', '2',
                '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--env-file', env_file,
                '-p', '127.0.0.1:%d:%d' % (port, port), '-w', '/app', IMAGE, './server']

    def create(self, port, env, env_file, server_binary):
        with open(env_file, 'w') as f:
            f.write(''.join('%s=%s\n' % kv for kv in env.items()))
        app = env_file + '.app'
        os.mkdir(app)
        shutil.copy2(server_binary, os.path.join(app, 'server'))
        try:
            self.step('network', 'create', self.network)
            self.step(*self.create_args(port, env_file))
            self.step('cp', app + '/.', self.name + ':/app')
        finally:
            shutil.rmtree(app)

    def start_command(self):
        """The command that starts the container and stays with it: its output is the server's log."""
        return [self.binary, 'start', '-a', self.name]

    def state(self):
        """(running, pid inside Docker, exit code), or None if Docker did not say."""
        code, out, _ = self.call('inspect', '--format', '{{.State.Running}} {{.State.Pid}} {{.State.ExitCode}}', self.name)
        words = out.split()
        if code or len(words) != 3 or words[0] not in ('true', 'false'):
            return None
        return words[0] == 'true', int(words[1]), int(words[2])

    def running(self):
        """False only if Docker says the container does not run; no answer is not "gone"."""
        s = self.state()
        return True if s is None else s[0]

    def kill(self):
        """SIGKILL to the server, as `kill -9` on the host."""
        self.step('kill', '--signal', 'KILL', self.name)

    def stop(self, seconds=5):
        """SIGTERM, then SIGKILL after `seconds`. Returns the exit code, or None."""
        self.call('stop', '--time', str(seconds), self.name, limit=seconds + 60)
        s = self.state()
        return s[2] if s and not s[0] else None

    def published(self):
        return self.step('ps', '--filter', 'name=' + self.network, '--format', '{{.Names}}\t{{.Ports}}')

    def remove(self):
        """Removes container and network. Returns '' or what is still there."""
        try:
            self.call('rm', '-f', '-v', self.name, limit=90)
            self.call('network', 'rm', self.network, limit=90)
            left = []
            for what in (('ps', '-a'), ('network', 'ls')):
                code, out, _ = self.call(*what, '-q', '--filter', 'name=' + self.network)
                if code or out:
                    left.append(what[0])
        except (OSError, subprocess.SubprocessError) as e:
            left = [type(e).__name__]
        return ('not removed or not checked: docker rm -f %s; docker network rm %s' % (self.name, self.network)
                if left else '')
