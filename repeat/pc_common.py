"""Shared parts of the pc_*.py scripts: a temporary folder, one Paperclip install from npm in it, its server on 127.0.0.1
with a database of its own, and the processes started there.

POSIX only (macOS, Linux). Python standard library only; Node and npm from your PATH. The process handling is that of
pm_common.py. Written outside the temporary folder: only the socket and lock file of Paperclip's own Postgres in /tmp,
which Postgres removes when it stops, and the npm cache if you name one with --npm-cache.
"""
import argparse
import json
import os
import platform
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import pm_common as pm

WRONG, RIGHT = pm.WRONG, pm.RIGHT
NEWEST = '2026.1221.0'      # the newest release I ran these scripts for
NO_FIX = 'I know of no release with a fix (December 28, 2026; the newest release then was %s).' % NEWEST
NODE_MIN = (24, 11)         # what Paperclip asks for
NODE_USED = '24.22.2'       # what I ran
NEEDS_GB = 5                # an install takes about 3 GB
OPEN = ('queued', 'running', 'scheduled_retry')
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))     # 127.0.0.1 never goes through a proxy


def could_not_test(missing):
    return 'could not test: ' + missing


def free_ports(n):
    held = [socket.socket() for _ in range(n)]
    for s in held:
        s.bind(('127.0.0.1', 0))
    ports = [s.getsockname()[1] for s in held]
    for s in held:
        s.close()
    return ports


def node_version(node):
    try:
        out = subprocess.run([node, '--version'], capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.fullmatch(r'v(\d+)\.(\d+)\.(\d+)', out)
    return tuple(int(x) for x in found.groups()) if found else None


class Box(pm.Box):
    """One temporary folder with its own HOME and database, and every process started from it."""

    def __init__(self, node, npm, npm_cache=None):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix='pc-repeat-'))
        for name in ('home', 'tmp', 'bin', 'pkg', 'server-cwd'):
            os.mkdir(self.path(name))
        os.symlink(os.path.realpath(node), self.path('bin', 'node'))
        self.node = self.path('bin', 'node')
        real = os.path.realpath(npm)
        self.npm = [self.node, real] if real.endswith('.js') else [npm]
        home = self.path('home')
        self.env = dict(PATH=self.path('bin') + ':/usr/bin:/bin:/usr/sbin:/sbin', HOME=home, CFFIXED_USER_HOME=home,
                        TMPDIR=self.path('tmp'), XDG_CONFIG_HOME=home + '/.config', XDG_DATA_HOME=home + '/.local/share',
                        XDG_STATE_HOME=home + '/.local/state', XDG_CACHE_HOME=home + '/.cache', LANG='en_US.UTF-8',
                        DO_NOT_TRACK='1', PAPERCLIP_TELEMETRY_DISABLED='1', GIT_CEILING_DIRECTORIES=self.dir,
                        npm_config_cache=npm_cache or self.path('npm-cache'), npm_config_userconfig=os.devnull,
                        npm_config_globalconfig=self.path('npmrc'), npm_config_update_notifier='false',
                        npm_config_audit='false', npm_config_fund='false',
                        npm_config_registry='https://registry.npmjs.org/')
        for name in ('HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'http_proxy', 'https_proxy', 'no_proxy', 'SSL_CERT_FILE'):
            if name in os.environ:
                self.env[name] = os.environ[name]
        self.mine, self.children = {}, []
        self.began = time.time()
        self.server = self.port = None
        self.starts = 0

    def install(self, version):
        free = shutil.disk_usage(self.dir).free / 2**30
        if free < NEEDS_GB:
            return '%d GB of free disk (there are %.1f GB)' % (NEEDS_GB, free)
        self.say('installing paperclipai@%s from npm into this folder (about 3 GB; this can take minutes)' % version)
        code = self.call(self.npm + ['install', '--save-exact', 'paperclipai@' + version,
                                     '@paperclipai/server@' + version], 'npm.log', 1200, cwd=self.path('pkg'))
        if code != 0:
            tail = (self.read('npm.log') or '').strip().splitlines()[-3:]
            return 'the install (npm exit %s): %s' % (code, ' / '.join(tail))
        for name in ('paperclipai', '@paperclipai/server'):
            text = self.read('pkg/node_modules/%s/package.json' % name)
            got = json.loads(text).get('version') if text else None
            if got != version:
                return 'proof of the installed version of %s (asked for %s, read %r)' % (name, version, got)
        self.version = version
        self.say('installed, version read back: ' + version)
        return None

    # the server

    def api(self, method, path, body=None):
        req = urllib.request.Request('http://127.0.0.1:%d/api%s' % (self.port, path), method=method,
                                     headers={'content-type': 'application/json'},
                                     data=None if body is None else json.dumps(body).encode())
        with HTTP.open(req, timeout=30) as r:
            return json.load(r)

    def configure(self):
        """A config file, an empty database folder and two free ports, all for this run."""
        self.port, pg_port = free_ports(2)
        inst = self.path('pc', 'instances', 'default')
        os.makedirs(inst)
        config = {'$meta': {'version': 1, 'updatedAt': '2026-12-28T00:00:00.000Z', 'source': 'onboard'},
                  'database': {'mode': 'embedded-postgres', 'embeddedPostgresDataDir': os.path.join(inst, 'db'),
                               'embeddedPostgresPort': pg_port,
                               'backup': {'enabled': False, 'dir': os.path.join(inst, 'data', 'backups')}},
                  'logging': {'mode': 'file', 'logDir': os.path.join(inst, 'logs')},
                  'server': {'deploymentMode': 'local_trusted', 'exposure': 'private', 'host': '127.0.0.1',
                             'port': self.port, 'serveUi': False},
                  'telemetry': {'enabled': False}, 'updates': {'checkEnabled': False},
                  'storage': {'provider': 'local_disk', 'localDisk': {'baseDir': os.path.join(inst, 'data', 'storage')}},
                  'secrets': {'provider': 'local_encrypted', 'strictMode': False,
                              'localEncrypted': {'keyFilePath': os.path.join(inst, 'secrets', 'master.key')}}}
        with open(os.path.join(inst, 'config.json'), 'w') as f:
            json.dump(config, f)
        self.server_env = dict(PAPERCLIP_HOME=self.path('pc'), PAPERCLIP_INSTANCE_ID='default',
                               PAPERCLIP_CONFIG=os.path.join(inst, 'config.json'),
                               PAPERCLIP_DEPLOYMENT_MODE='local_trusted', HOST='127.0.0.1', PORT=str(self.port),
                               SERVE_UI='false', PAPERCLIP_MIGRATION_AUTO_APPLY='true',
                               PAPERCLIP_AGENT_JWT_SECRET=secrets.token_hex(32),
                               PAPERCLIP_ANNOUNCEMENTS_ENABLED='false', PAPERCLIP_UPDATE_CHECK='0',
                               PAPERCLIP_DB_BACKUP_ENABLED='false')

    def start_server(self):
        """Starts the server and waits until it answers with the asked version. Raises if it does not."""
        if self.server is None and self.port is None:
            self.configure()
        self.starts += 1
        log = 'server-%d.log' % self.starts
        entry = self.path('pkg', 'node_modules', '@paperclipai', 'server', 'dist', 'index.js')
        self.server = self.start([self.node, entry], log, cwd=self.path('server-cwd'), env=self.server_env)
        health = {}

        def answers():
            if self.server.poll() is not None:
                return True
            try:
                health.update(self.api('GET', '/health'))
            except (OSError, ValueError):
                return False
            return True
        self.until(answers, 240, 0.5)
        if self.server.poll() is not None or not health:
            raise RuntimeError('the server did not start: ' + ' / '.join((self.read(log) or '').strip().splitlines()[-3:]))
        if health.get('version') != self.version:
            raise RuntimeError('the server says version %r, not %s' % (health.get('version'), self.version))
        self.say('server %s is up on 127.0.0.1:%d' % (self.version, self.port))

    def agents(self, configs):
        """One company with one `process` agent per configuration. Returns the agent ids."""
        company = self.api('POST', '/companies', {'name': 'toy'})['id']
        ids = [self.api('POST', '/companies/%s/agents' % company,
                        {'name': 'agent-%d' % n, 'adapterType': 'process', 'adapterConfig': c})['id']
               for n, c in enumerate(configs)]
        if not self.until(lambda: all(self.api('GET', '/agents/' + i).get('lifecycleState', 'ready') == 'ready'
                                      for i in ids), 60, 0.5):
            raise RuntimeError('the agents did not become ready')
        return ids

    def wake(self, agent):
        return self.api('POST', '/agents/%s/heartbeat/invoke' % agent)['id']

    def run_record(self, run):
        return self.api('GET', '/heartbeat-runs/' + run)

    def number(self, name):
        """The process id in a file of the folder, or None."""
        text = (self.read(name) or '').strip()
        return int(text) if text.isdigit() else None

    def close(self, keep=False):
        """Server first, then its Postgres, each with its own shutdown; then whatever I started and is still there."""
        if self.server and self.server.poll() is None:
            self.signal(self.server.pid, signal.SIGTERM)
            self.finish(self.server, 30)
        pid = (self.read('pc/instances/default/db/postmaster.pid') or '').split('\n')[0]
        if pid.isdigit():
            rows = self.scan()
            if int(pid) in rows and self.dir + os.sep in rows[int(pid)][3]:
                self.add(int(pid))
                self.signal(int(pid), signal.SIGINT)
                self.until(lambda: not self.alive(int(pid)), 30, 0.3)
        return super().close(keep)


def one_run(node, npm, args, scenario, judge):
    """Install, start, run the scenario, judge its record, clean up. Returns the answer."""
    box = Box(node, npm, args.npm_cache)
    try:
        print('\nPaperclip %s, in the temporary folder %s' % (args.version, box.dir), flush=True)
        problem = box.install(args.version)
        if problem:
            return could_not_test(problem)
        record = {}
        try:
            box.start_server()
            scenario(box, record)
        except Exception as e:      # a broken step is never a good result
            return could_not_test('a step of the script failed (%s: %s)' % (type(e).__name__, e))
        return judge(record)
    finally:
        old = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            box.close(args.keep)
        finally:
            signal.signal(signal.SIGINT, old)


def main(number, title, plan, found, scenario, judge, argv=None):
    """found: the version of the finding. One version per call. Exit code 0 only with an answer; last line END."""
    ap = argparse.ArgumentParser(description='Paperclip #%s: %s' % (number, title))
    ap.add_argument('--version', default=NEWEST, help='npm version (default: %s; the finding: %s)' % (NEWEST, found))
    ap.add_argument('--keep', action='store_true', help='keep the temporary folder with its logs')
    ap.add_argument('--npm-cache', metavar='DIR', help='npm cache to use and keep (default: a new one, removed with the folder)')
    args = ap.parse_args(argv)
    if not re.fullmatch(r'[0-9]+(\.[0-9]+){2}', args.version):
        ap.error('--version must look like ' + NEWEST)
    if args.npm_cache:
        args.npm_cache = os.path.abspath(args.npm_cache)
    began = time.time()
    try:
        node, npm = shutil.which('node'), shutil.which('npm')
        have = node_version(node) if node else None
        print('Paperclip #%s: %s' % (number, title))
        print('https://github.com/paperclipai/paperclip/issues/%s' % number)
        print(NO_FIX)
        print('This computer: %s %s, Python %s, Node %s (needed: %d.%d or newer; I used %s)'
              % (platform.system(), platform.release(), platform.python_version(),
                 '.'.join(map(str, have)) if have else 'not found', *NODE_MIN, NODE_USED))
        print('What I will do: ' + plan)
        print('The agents are scripted `process` commands. No model, no key, no login. The network is used for the install only'
              ' by this script; telemetry, announcements and the update check of Paperclip are switched off.')
        if platform.system() not in ('Darwin', 'Linux'):
            answer = could_not_test('macOS or Linux')
        elif not have or have[:2] < NODE_MIN or not npm:
            answer = could_not_test('Node %d.%d or newer and npm on the PATH' % NODE_MIN)
        else:
            for name in ('SIGTERM', 'SIGHUP'):
                signal.signal(getattr(signal, name), pm.interrupted)
            answer = one_run(node, npm, args, scenario, judge)
    except KeyboardInterrupt:
        answer = could_not_test('the run was interrupted')
    except Exception as e:
        answer = could_not_test('the script failed (%s: %s)' % (type(e).__name__, e))
    print('\nTook %.0f s.' % (time.time() - began))
    print('RESULT: ' + answer)
    print('END', flush=True)
    return 0 if answer in (WRONG, RIGHT) else 2
