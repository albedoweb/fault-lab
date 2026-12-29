"""Shared parts of the mu_*.py scripts: a temporary folder, Multica built from its release tag in it, a PostgreSQL of its
own from npm, a server in a container, a daemon, a scripted agent, and the processes started there.

The server runs in a container because Multica's server takes a port and no address: run on the computer itself it listens
on all network interfaces. Its port is published on 127.0.0.1 only. PostgreSQL and the daemon run on the computer and
listen on 127.0.0.1. The server reaches that PostgreSQL through host.docker.internal, as Docker Desktop allows.

Python standard library only; git, Go, Node, npm and Docker from your PATH. The process handling is that of pm_common.py.
Nothing outside the temporary folder is written, except the caches you name with --go-cache and --npm-cache and what Docker
keeps itself (the python image).
"""
import argparse
import http.client
import json
import os
import platform
import random
import re
import secrets
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import pm_common as pm
from pc_common import HTTP, could_not_test, free_ports

WRONG, RIGHT = pm.WRONG, pm.RIGHT
NEWEST = 'v0.18.0'          # the newest release when I wrote this
COMMITS = {'v0.11.1': 'e1fe10d6694848e35dd1aa00e08cd11d93e545ac', 'v0.14.1': '49e38a0be816eccb2da9fe466aeda74e791cc410',
           'v0.18.0': '6fa2e2ea96c54985dc159f4447c918b486f2cd1d'}
REPO = 'https://github.com/multica-ai/multica'
PG_VERSION = '17.12.0-beta.19'      # the npm package with the PostgreSQL 17.12 binaries I used
NEEDS_GB = 6
IMAGE = 'python:3.12.16-slim'     # a small Debian; only the Go programs of Multica run in it
PREFIX = 'faultlab-repeat-mu-'
LOOPBACK = ('127.0.0.1', '::1', 'localhost')
HEALTH_BASE = 19515                 # Multica: the daemon of a named profile answers on this plus a sum of the name

# The stand-in for the `claude` program that the daemon runs. It speaks just enough of the stream-json protocol.
AGENT = r'''import json, os, re, subprocess, sys, time, uuid
BOX, CLI, MODE = %(box)r, %(cli)r, %(mode)r
SESSION = str(uuid.uuid4())


def emit(obj):
    obj['session_id'] = SESSION
    sys.stdout.write(json.dumps(obj) + '\n')
    sys.stdout.flush()


def note(name, text):
    with open(os.path.join(BOX, name + '.new'), 'w') as f:
        f.write(text)
    os.replace(os.path.join(BOX, name + '.new'), os.path.join(BOX, name))


if '--version' in sys.argv or '-v' in sys.argv:
    print('2.1.327 (Claude Code)')
    sys.exit(0)
text, frame_uuid = '', None
for line in sys.stdin:
    try:
        frame = json.loads(line)
    except ValueError:
        continue
    if frame.get('type') == 'control_request':
        emit({'type': 'control_response', 'response': {'subtype': 'success', 'request_id': frame.get('request_id'),
                                                       'response': {}}})
    elif frame.get('type') == 'user':
        frame_uuid = frame.get('uuid')
        content = frame.get('message', {}).get('content', '')
        text = content if isinstance(content, str) else ' '.join(b.get('text', '') for b in content if isinstance(b, dict))
        break
issue = re.search(r'multica issue get ([0-9a-f-]{8,36})', text)
if not issue:
    sys.exit(0)
number = 1
while True:
    try:
        os.close(os.open(os.path.join(BOX, 'claim-%%d' %% number), os.O_CREAT | os.O_EXCL))
        break
    except FileExistsError:
        number += 1
emit({'type': 'system', 'subtype': 'init', 'cwd': os.getcwd(), 'tools': ['Bash'], 'model': 'scripted',
      'claude_code_version': '2.1.327'})
for state in ('queued', 'started') if frame_uuid else ():
    emit({'type': 'command_lifecycle', 'command_uuid': frame_uuid, 'state': state})
note('attempt-%%d' %% number, str(os.getpid()))
if number == 1 and MODE == 'children':
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    kids = [subprocess.Popen(['sleep', '600'], preexec_fn=os.setpgrp, **quiet),
            subprocess.Popen(['sleep', '600'], start_new_session=True, **quiet)]
    note('children', ' '.join(str(k.pid) for k in kids))
    time.sleep(600)
time.sleep(45 if number == 1 else 10)
subprocess.run([CLI, 'issue', 'status', issue.group(1), 'in_review'], capture_output=True)
note('done-%%d' %% number, '')
if frame_uuid:
    emit({'type': 'command_lifecycle', 'command_uuid': frame_uuid, 'state': 'completed'})
usage = {'input_tokens': 1, 'output_tokens': 1}
emit({'type': 'assistant', 'message': {'model': 'scripted', 'id': 'msg_1', 'type': 'message', 'role': 'assistant',
                                       'content': [{'type': 'text', 'text': 'done'}], 'usage': usage}})
emit({'type': 'result', 'subtype': 'success', 'is_error': False, 'duration_ms': 1, 'num_turns': 1, 'result': 'done',
      'stop_reason': 'end_turn', 'total_cost_usd': 0, 'usage': usage})
'''


def pg_package(system, machine):
    """The npm package of PostgreSQL binaries for this computer, or None."""
    arch = {'arm64': 'arm64', 'aarch64': 'arm64', 'x86_64': 'x64', 'amd64': 'x64'}.get(machine.lower())
    name = {'Darwin': 'darwin', 'Linux': 'linux'}.get(system)
    return '@embedded-postgres/%s-%s' % (name, arch) if name and arch else None


def profile_for_free_port():
    """A daemon profile name whose health port is free now."""
    for _ in range(100):
        name = 'r' + ''.join(random.choice('abcdefghijklmnopqrstuvwxyz') for _ in range(7))
        port = HEALTH_BASE + sum(name.encode()) % 1000
        with socket.socket() as s:
            try:
                s.bind(('127.0.0.1', port))
            except OSError:
                continue
        return name
    raise RuntimeError('no free port for the daemon')


def parse_lsof(text):
    """[(pid, 'address:port')] of `lsof -Fpn` output."""
    found, pid = [], None
    for line in text.splitlines():
        if line[:1] == 'p':
            pid = int(line[1:])
        elif line[:1] == 'n':
            found.append((pid, line[1:]))
    return found


def check_addresses(lsof_text, docker_text, pids, server_port):
    """One line that says where this run listens. lsof_text: the listening TCP sockets of my user; pids: my processes;
    docker_text: `name<tab>ports` of my containers. Raises if anything is open beyond this computer, or if the server's port
    is not seen at all (then the check saw nothing)."""
    loopback = lambda address: address.rpartition(':')[0].strip('[]') in LOOPBACK
    mine = sorted({a for pid, a in parse_lsof(lsof_text) if pid in pids or a.rpartition(':')[2] == str(server_port)})
    published = [(line.partition('\t')[0], p) for line in docker_text.splitlines()
                 for p in re.findall(r'(\S+)->', line.partition('\t')[2])]
    bad = [a for a in mine if not loopback(a)] + ['%s %s' % (n, p) for n, p in published if not loopback(p)]
    if bad:
        raise RuntimeError('something listens beyond this computer: %s. I stop here' % ', '.join(bad))
    if not any(a.rpartition(':')[2] == str(server_port) for a in mine):
        raise RuntimeError('lsof does not show the port of the server, so the addresses are not checked')
    if not any(p.rpartition(':')[2] == str(server_port) for _, p in published):
        raise RuntimeError('docker ps does not show the published port of the server')
    return 'listening, by lsof: %s; published, by docker ps: %s. Nothing on another address.' % (
        ', '.join(mine), ', '.join('%s %s' % x for x in published))


def docker_endpoint(docker):
    """Where your docker command connects, so that it can be used with the HOME of the run."""
    if os.environ.get('DOCKER_HOST'):
        return os.environ['DOCKER_HOST']
    r = subprocess.run([docker, 'context', 'inspect', '--format', '{{.Endpoints.docker.Host}}'], capture_output=True,
                       text=True, timeout=60)
    return r.stdout.strip() if r.returncode == 0 else ''


class Box(pm.Box):
    """One temporary folder with its own HOME, build, database and daemon profile, and every process started from it."""

    def __init__(self, tools, go_cache=None, npm_cache=None):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix='mu-repeat-'))
        for name in ('home', 'tmp', 'bin', 'pg', 'workspaces'):
            os.mkdir(self.path(name))
        tools = dict(tools)
        self.docker_bin = tools.pop('docker')
        self.endpoint = docker_endpoint(self.docker_bin)     # asked before the HOME of the run takes over
        tag = PREFIX + secrets.token_hex(3)
        self.container, self.network = tag + '-server', tag
        self.docker_used = False
        for name, found in tools.items():
            os.symlink(os.path.realpath(found) if name != 'npm' else found, self.path('bin', name))
        real = os.path.realpath(tools['npm'])
        self.npm = [self.path('bin', 'node'), real] if real.endswith('.js') else [tools['npm']]
        home, cache = self.path('home'), go_cache or self.path('go-cache')
        self.env = dict(PATH=self.path('bin') + ':/usr/bin:/bin:/usr/sbin:/sbin', HOME=home, CFFIXED_USER_HOME=home,
                        TMPDIR=self.path('tmp'), XDG_CONFIG_HOME=home + '/.config', XDG_DATA_HOME=home + '/.local/share',
                        XDG_STATE_HOME=home + '/.local/state', XDG_CACHE_HOME=home + '/.cache', LANG='en_US.UTF-8',
                        DO_NOT_TRACK='1', ANALYTICS_DISABLED='true', GIT_CEILING_DIRECTORIES=self.dir,
                        GIT_CONFIG_NOSYSTEM='1', GIT_TERMINAL_PROMPT='0', GOENV='off', GOTOOLCHAIN='auto',
                        GOPATH=os.path.join(cache, 'path'), GOCACHE=os.path.join(cache, 'build'), GOFLAGS='-modcacherw',
                        npm_config_cache=npm_cache or self.path('npm-cache'), npm_config_userconfig=os.devnull,
                        npm_config_globalconfig=self.path('npmrc'), npm_config_update_notifier='false',
                        npm_config_audit='false', npm_config_fund='false',
                        npm_config_registry='https://registry.npmjs.org/')
        for name in ('HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'http_proxy', 'https_proxy', 'no_proxy', 'SSL_CERT_FILE'):
            if name in os.environ:
                self.env[name] = os.environ[name]
        os.mkdir(self.path('docker-config'))
        self.docker_env = dict(DOCKER_HOST=self.endpoint, DOCKER_CONFIG=self.path('docker-config'))
        self.mine, self.children = {}, []
        self.began = time.time()
        self.server = self.daemon = None
        self.daemons = 0
        self.version = None

    def step(self, what, args, limit, cwd=None, env=None):
        """Runs a command to its end. Raises with the last lines of its output if it did not end well."""
        log = 'step-%s.log' % what.replace(' ', '-')
        code = self.call(args, log, limit, cwd, env)
        text = (self.read(log) or '').strip()
        if code != 0:
            raise RuntimeError('%s failed (exit %s): %s' % (what, code, ' / '.join(text.splitlines()[-3:])))
        return text

    def docker(self, *args, limit=300):
        """(exit code, output) of one docker command."""
        r = subprocess.run([self.docker_bin, *args], capture_output=True, text=True, timeout=limit, cwd=self.dir,
                           env=dict(self.env, **self.docker_env), stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout + r.stderr).strip()

    def docker_step(self, *args):
        code, text = self.docker(*args)
        if code:
            raise RuntimeError('docker %s failed (exit %d): %s' % (args[0], code, ' / '.join(text.splitlines()[-3:])))
        return text

    def install(self, version):
        """Builds the server and the migration tool for Linux and the CLI for this computer, and fetches PostgreSQL."""
        free = shutil.disk_usage(self.dir).free / 2**30
        if free < NEEDS_GB:
            return '%d GB of free disk (there are %.1f GB)' % (NEEDS_GB, free)
        code, text = self.docker('info', '--format', '{{.Architecture}}')
        arch = {'aarch64': 'arm64', 'arm64': 'arm64', 'x86_64': 'amd64', 'amd64': 'amd64'}.get(text)
        if code or not arch:
            return 'a running Docker (the server runs in a container): %s' % ' / '.join(text.splitlines()[-2:])
        linux = dict(CGO_ENABLED='0', GOOS='linux', GOARCH=arch)
        os.mkdir(self.path('linux'))
        try:
            self.say('cloning %s at tag %s' % (REPO, version))
            self.step('git clone', ['git', 'clone', '-q', '--depth', '1', '--branch', version, REPO, self.path('src')], 600)
            commit = self.step('git rev-parse', ['git', '-C', self.path('src'), 'rev-parse', 'HEAD'], 60)
            if version in COMMITS and commit != COMMITS[version]:
                return 'the commit of %s that I tested (the tag now points to %s)' % (version, commit)
            server = os.path.join(self.path('src'), 'server')
            flags = '-X main.version=%s -X main.commit=%s' % (version, commit)
            self.say('building server, migrate and multica with Go (the first time this takes minutes)')
            self.step('build server', ['go', 'build', '-tags', 'oss', '-ldflags', flags, '-o', self.path('linux', 'server'),
                                       './cmd/server'], 1800, server, linux)
            self.step('build multica', ['go', 'build', '-ldflags', flags, '-o', self.path('bin', 'multica'),
                                        './cmd/multica'], 1800, server)
            self.step('build migrate', ['go', 'build', '-o', self.path('linux', 'migrate'), './cmd/migrate'], 1800, server, linux)
            shutil.copytree(os.path.join(server, 'migrations'), self.path('linux', 'migrations'))
            for where, name in (('linux', 'server'), ('bin', 'multica')):
                info = self.step('build proof ' + name, ['go', 'version', '-m', self.path(where, name)], 60)
                if 'vcs.revision=' + commit not in info or 'vcs.modified=false' not in info:
                    return 'proof that %s was built from %s unchanged' % (name, commit)
            package = pg_package(platform.system(), platform.machine())
            if not package:
                return 'PostgreSQL binaries for %s %s' % (platform.system(), platform.machine())
            self.say('installing %s@%s (PostgreSQL) from npm' % (package, PG_VERSION))
            self.step('npm install', self.npm + ['install', '--save-exact', '%s@%s' % (package, PG_VERSION)], 900,
                      self.path('pg'))
        except RuntimeError as e:
            return 'the install: %s' % e
        self.pg_bin = self.path('pg', 'node_modules', *package.split('/'), 'native', 'bin')
        self.version = version
        self.say('built %s, commit %s' % (version, commit[:12]))
        return None

    # services

    def start_services(self):
        """A new database, the server with all migrations in its container, a local user and a workspace."""
        data = self.path('pgdata')
        self.step('initdb', [os.path.join(self.pg_bin, 'initdb'), '-D', data, '-U', 'multica', '--auth=trust', '-E', 'UTF8'], 180)
        self.port, pg_port = free_ports(2)
        self.step('pg start', [os.path.join(self.pg_bin, 'pg_ctl'), '-D', data, '-o', "-p %d -h 127.0.0.1 -k ''" % pg_port,
                               '-l', self.path('pg.log'), '-w', 'start'], 120)
        self.adopt_postgres()
        base = 'http://127.0.0.1:%d' % self.port
        code = '%06d' % secrets.randbelow(1000000)
        env = dict(DATABASE_URL='postgres://%s@%s:%d/postgres?sslmode=disable' % ('multica', 'host.docker.internal', pg_port),
                   APP_ENV='development', MULTICA_DEV_VERIFICATION_CODE=code, JWT_SECRET=secrets.token_hex(32),
                   PORT=str(self.port), FRONTEND_ORIGIN='http://localhost:13000',
                   MULTICA_APP_URL='http://localhost:13000', MULTICA_SERVER_URL='ws://127.0.0.1:%d/ws' % self.port,
                   MULTICA_RUNTIME_RECONNECT_GRACE='3h', DO_NOT_TRACK='1', ANALYTICS_DISABLED='true')
        self.write('server.env', ''.join('%s=%s\n' % kv for kv in env.items()))
        self.docker_used = True
        self.docker_step('network', 'create', self.network)
        self.docker_step('create', '--name', self.container, '--network', self.network, '--memory', '4g', '--cpus', '2',
                         '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--env-file', self.path('server.env'),
                         '-p', '127.0.0.1:%d:%d' % (self.port, self.port), '-w', '/app', IMAGE,
                         'sh', '-c', './migrate up && exec ./server')
        self.docker_step('cp', self.path('linux') + '/.', self.container + ':/app')
        self.server = self.start([self.docker_bin, 'start', '-a', self.container], 'server.log', env=self.docker_env)
        try:
            self.ready(self.server, 'server.log', lambda: HTTP.open(base + '/health', timeout=2).status == 200, 300)
        except RuntimeError as e:
            raise RuntimeError('the server in the container %s (it must reach PostgreSQL on this computer\'s 127.0.0.1: '
                               'Docker Desktop allows that, plain Docker on Linux does not)' % e)
        self.say('server is up in the container %s, with a new database' % self.container)
        self.check_open()

        def post(path, body, token=None):
            headers = {'content-type': 'application/json'}
            if token:
                headers['authorization'] = 'Bearer ' + token
            req = urllib.request.Request(base + path, json.dumps(body).encode(), headers)
            with HTTP.open(req, timeout=20) as r:
                return json.load(r)
        post('/auth/send-code', {'email': 'lab@example.invalid'})
        session = post('/auth/verify-code', {'email': 'lab@example.invalid', 'code': code})['token']
        token = post('/api/tokens', {'name': 'repeat'}, session)['token']
        self.profile = profile_for_free_port()
        config = self.path('home', '.multica', 'profiles', self.profile)
        os.makedirs(config)
        with open(os.path.join(config, 'config.json'), 'w') as f:
            json.dump({'server_url': base, 'app_url': 'http://localhost:13000', 'token': token,
                       'disable_auto_update': True}, f)
        self.multica('workspace', 'create', '--name', 'Repeat', '--slug', 'repeat', '--issue-prefix', 'REP')
        self.multica('workspace', 'switch', 'repeat')

    def check_open(self):
        """Prints where the run listens, and raises if anything is open beyond this computer."""
        self.scan()
        lsof = shutil.which('lsof') or '/usr/sbin/lsof'
        r = subprocess.run([lsof, '-nP', '-a', '-u', str(os.getuid()), '-iTCP', '-sTCP:LISTEN', '-Fpn'], capture_output=True,
                           text=True, timeout=60)
        ports = self.docker_step('ps', '--filter', 'name=' + self.network, '--format', '{{.Names}}\t{{.Ports}}')
        self.say(check_addresses(r.stdout, ports, set(self.mine), self.port))

    def adopt_postgres(self):
        pid = (self.read('pgdata/postmaster.pid') or '').split('\n')[0]
        rows = self.scan()
        if pid.isdigit() and int(pid) in rows and self.dir + os.sep in rows[int(pid)][3]:
            self.add(int(pid))

    def ready(self, process, log, answers, limit=120):
        def done():
            if process.poll() is not None:
                return True
            try:
                return bool(answers())
            except (OSError, ValueError, RuntimeError, http.client.HTTPException):
                return False
        ok = self.until(done, limit, 0.3)
        if not ok or process.poll() is not None:
            raise RuntimeError('did not start: ' + ' / '.join((self.read(log) or '').strip().splitlines()[-3:]))

    def multica(self, *args, as_json=False):
        """The CLI with the profile of this run."""
        r = subprocess.run([self.path('bin', 'multica'), '--profile', self.profile, *args], capture_output=True, text=True,
                           env=self.env, cwd=self.dir, timeout=60, stdin=subprocess.DEVNULL)
        if r.returncode:
            raise RuntimeError('multica %s: exit %d %s' % (' '.join(args[:2]), r.returncode, r.stderr.strip()[-300:]))
        return json.loads(r.stdout) if as_json else r.stdout

    def write_agent(self, mode):
        self.write('agent.py', AGENT % dict(box=self.dir, cli=self.path('bin', 'multica'), mode=mode))
        self.write('claude', '#!/bin/sh\nexec %s %s "$@"\n' % (shlex.quote(sys.executable), shlex.quote(self.path('agent.py'))))
        os.chmod(self.path('claude'), 0o755)

    def start_daemon(self, flags=()):
        self.daemons += 1
        log = 'daemon-%d.log' % self.daemons
        self.daemon = self.start([self.path('bin', 'multica'), '--profile', self.profile, 'daemon', 'start', '--foreground',
                                  '--no-auto-update', '--no-auto-reload', '--workspaces-root', self.path('workspaces'),
                                  '--poll-interval', '2s', *flags], log, env=dict(MULTICA_CLAUDE_PATH=self.path('claude')))

        def online():
            rows = self.multica('runtime', 'list', '--output', 'json', as_json=True)
            rows = rows if isinstance(rows, list) else rows.get('runtimes', [])
            found = [x['id'] for x in rows if x.get('status') == 'online' and x.get('provider') == 'claude']
            self.runtime = found[0] if found else None
            return self.runtime
        self.ready(self.daemon, log, online)
        self.say('daemon started, its runtime is online')

    def give_work(self):
        """One agent and one issue assigned to it. Returns the issue id."""
        self.multica('agent', 'create', '--name', 'scripted', '--runtime-id', self.runtime, '--description',
                     'scripted worker', '--instructions', 'Follow the issue.')
        issue = self.multica('issue', 'create', '--title', 'one task', '--description', 'Scripted task.', '--status',
                             'backlog', '--assignee', 'scripted', '--output', 'json', as_json=True)['id']
        self.multica('issue', 'status', issue, 'todo')
        return issue

    def number(self, name):
        text = (self.read(name) or '').strip()
        return int(text) if text.isdigit() else None

    def runs(self, issue):
        """Multica's own list of runs of the issue, as short words, for the printout."""
        try:
            rows = self.multica('issue', 'runs', issue, '--output', 'json', as_json=True)
            rows = rows if isinstance(rows, list) else rows.get('runs', [])
            return ', '.join('%s %s' % (r.get('status'), r.get('failure_reason') or '')
                             for r in sorted(rows, key=lambda r: r.get('created_at') or '')).strip()
        except (RuntimeError, ValueError, AttributeError) as e:
            return 'not read (%s)' % type(e).__name__

    def remove_docker(self):
        """Removes the container and the network of this run, and says whether they are gone."""
        try:
            self.docker('rm', '-f', '-v', self.container, limit=90)
            self.docker('network', 'rm', self.network, limit=90)
            left = (self.docker('ps', '-a', '-q', '--filter', 'name=' + self.network)[1]
                    + self.docker('network', 'ls', '-q', '--filter', 'name=' + self.network)[1])
        except (OSError, subprocess.SubprocessError) as e:
            left = type(e).__name__
        if left:
            print('  STILL THERE or not checked: docker rm -f %s; docker network rm %s' % (self.container, self.network))
        else:
            print('  cleanup: no container and no network of this run is left')

    def close(self, keep=False):
        """Daemon, server container and database first; then whatever I started and is still there."""
        self.scan()
        if self.daemon and self.daemon.poll() is None:
            self.signal(self.daemon.pid, signal.SIGTERM)
            self.finish(self.daemon, 20)
        if self.docker_used:
            self.remove_docker()
        if os.path.exists(self.path('pgdata', 'postmaster.pid')):
            self.adopt_postgres()
            self.call([os.path.join(self.pg_bin, 'pg_ctl'), '-D', self.path('pgdata'), '-m', 'fast', '-w', 'stop'],
                      'pg-stop.log', 60)
        return super().close(keep)


def one_run(tools, args, scenario, judge):
    """Build, run the scenario, judge its record, clean up. Returns the answer."""
    box = Box(tools, args.go_cache, args.npm_cache)
    try:
        print('\nMultica %s, in the temporary folder %s' % (args.version, box.dir), flush=True)
        problem = box.install(args.version)
        if problem:
            return could_not_test(problem)
        record = {}
        try:
            box.start_services()
            if args.start_only:
                box.write_agent('work')
                box.start_daemon()
                box.check_open()
                return could_not_test('--start-only was given: the services started, no step of the finding was run')
            scenario(box, record)
        except Exception as e:      # a broken step is never a good result
            return could_not_test('a step of the script failed (%s: %s)' % (type(e).__name__, e))
        return judge(record)
    finally:
        old = {n: signal.signal(n, signal.SIG_IGN) for n in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        try:
            box.close(args.keep)
        finally:
            for n, handler in old.items():
                signal.signal(n, handler)


def main(number, title, plan, found, scenario, judge, argv=None):
    """found: the version of the finding, the default. Exit code 0 only with an answer; last line END."""
    ap = argparse.ArgumentParser(description='Multica #%s: %s' % (number, title))
    ap.add_argument('--version', default=found, help='release tag (default: %s; newest when written: %s)' % (found, NEWEST))
    ap.add_argument('--keep', action='store_true', help='keep the temporary folder with its logs')
    ap.add_argument('--go-cache', metavar='DIR', help='Go caches to use and keep (default: new ones, removed with the folder)')
    ap.add_argument('--npm-cache', metavar='DIR', help='npm cache to use and keep (default: a new one, removed with the folder)')
    ap.add_argument('--start-only', action='store_true', help='build, start, check the addresses, stop: no steps of the finding')
    args = ap.parse_args(argv)
    if not re.fullmatch(r'v[0-9]+(\.[0-9]+){2}', args.version):
        ap.error('--version must look like ' + NEWEST)
    args.go_cache = args.go_cache and os.path.abspath(args.go_cache)
    args.npm_cache = args.npm_cache and os.path.abspath(args.npm_cache)
    began = time.time()
    try:
        tools = {name: shutil.which(name) for name in ('go', 'node', 'npm', 'docker')}
        print('Multica #%s: %s' % (number, title))
        print('%s/issues/%s' % (REPO, number))
        print('This computer: %s %s %s, Python %s' % (platform.system(), platform.release(), platform.machine(),
                                                      platform.python_version()))
        print('What I will do: ' + plan)
        print('The agent is a script in the place of `claude`. No model, no key, no account outside this folder. The script'
              ' uses the network for the install only; analytics and self-update are switched off.')
        print('The Multica server takes no listen address, so it runs in a container with its port on 127.0.0.1 only.')
        lack = [n for n, path in tools.items() if not path] + ([] if shutil.which('git') else ['git'])
        if platform.system() not in ('Darwin', 'Linux'):
            answer = could_not_test('macOS or Linux')
        elif lack:
            answer = could_not_test('on the PATH: ' + ', '.join(lack)
                                    + (' (the server runs in a Docker container)' if 'docker' in lack else ''))
        else:
            for name in ('SIGTERM', 'SIGHUP'):
                signal.signal(getattr(signal, name), pm.interrupted)
            answer = one_run(tools, args, scenario, judge)
    except KeyboardInterrupt:
        answer = could_not_test('the run was interrupted')
    except Exception as e:
        answer = could_not_test('the script failed (%s: %s)' % (type(e).__name__, e))
    print('\nTook %.0f s.' % (time.time() - began))
    print('RESULT: ' + answer)
    print('END', flush=True)
    return 0 if answer in (WRONG, RIGHT) else 2
