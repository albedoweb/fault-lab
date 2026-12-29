"""Multica adapter: lifecycle (database restore, server, daemon), the scripted parent, the status reader.

Scratch layout (outside this repository), root = $FAULT_LAB:
  $FAULT_LAB/multica/bin/{multica,migrate}    the Multica build under test, for the host
  $FAULT_LAB/multica/linux/server             its server for Linux, run in a container (container.py)
  $FAULT_LAB/multica/bin/server               its server for the host; only with FAULT_LAB_MULTICA_SERVER=host
  $FAULT_LAB/multica/pg/                      embedded PostgreSQL binaries (node_modules/...), data/, data.pristine/
  $FAULT_LAB/multica/home/.multica/config.json   CLI config of the throwaway lab server (own HOME)
The daemon is started per cell, from a restored pristine database, as a process this adapter records (pid, pgid) so the
harness can stop exactly that one and check it is gone. The server runs in a container of its own, published on 127.0.0.1;
what a fault does to "the server process" is done to that container (kill: `docker kill`; stop: `docker stop`).
"""
import atexit
import json
import os
import re
import secrets
import shutil
import signal
import sys
import subprocess
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'fw'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'oracle'))
import pidwatch  # noqa: E402
sys.path.insert(0, HERE)
import container  # noqa: E402
from fw import append_ledger  # noqa: E402
import killed  # noqa: E402
LAB = os.environ.get('FAULT_LAB')
PORT = int(os.environ.get('FAULT_LAB_MULTICA_PORT', '18080'))
PG_PORT = int(os.environ.get('FAULT_LAB_PG_PORT', '15432'))
# Amendment A3, c: FAULT_LAB_MULTICA_REAL_CLAUDE=<path of the real `claude` binary> makes the daemon run that binary instead
# of the stand-in. It is pointed at a fake Anthropic endpoint on the loopback (adapters/multica/anthropic_endpoint.py) with
# a dummy key, so no real key and no network are used; the endpoint answers the first turn with one Bash tool call that
# runs the scripted task (standin_tool.py). Off by default: every earlier run used the stand-in.
REAL_CLAUDE = os.environ.get('FAULT_LAB_MULTICA_REAL_CLAUDE')
FAKE_MODEL_PORT = int(os.environ.get('FAULT_LAB_MULTICA_FAKE_PORT', '18970'))
NODES = ['A', 'B', 'C', 'D']
DEPS = {'A': [], 'B': [], 'C': ['A', 'B'], 'D': ['C']}


# The builds a run may use. The default is the tag every registered run claims; another release has to be named
# (env FAULT_LAB_MULTICA_EXPECT or run_cell.py --multica-expect: a tag below or a full commit). Added after 23 runs
# used a main build (4ceffd5) that was taken for the pinned one.
BUILDS = {'v0.11.1': 'e1fe10d6694848e35dd1aa00e08cd11d93e545ac', 'v0.14.1': '49e38a0be816eccb2da9fe466aeda74e791cc410'}
PINNED = 'v0.11.1'


def build_info(path):
    """The vcs settings Go stamped into a binary ({} if there are none)."""
    r = subprocess.run(['go', 'version', '-m', path], capture_output=True, text=True)
    out = {}
    for line in r.stdout.splitlines():
        words = line.split()
        if len(words) == 2 and words[0] == 'build' and words[1].startswith('vcs.'):
            k, _, v = words[1].partition('=')
            out[k] = v
    return out


def server_binary(directory):
    """The server binary the run uses: the Linux build for the container, or the host build if that was asked for."""
    return os.path.join(directory, 'linux' if container.mode() == 'container' else 'bin', 'server')


def check_build(directory, expected=None, info=build_info):
    """Refuse a build other than the expected one. Reads the server and CLI binaries, not the source tree beside them.
    Returns the commit; raises RuntimeError."""
    expected = expected or os.environ.get('FAULT_LAB_MULTICA_EXPECT') or PINNED
    want = BUILDS.get(expected, expected if re.fullmatch(r'[0-9a-f]{40}', expected) else None)
    if want is None:
        raise RuntimeError('unknown expected Multica build %r: give a tag of %s or a full commit' % (
            expected, sorted(BUILDS)))
    server = server_binary(directory)
    if not os.path.exists(server) and info is build_info:
        raise RuntimeError('no server binary at %s (REPRODUCE.md, "Multica", says how to build it)' %
                           os.path.relpath(server, directory))
    for path in (server, os.path.join(directory, 'bin', 'multica')):
        got, name = info(path), os.path.relpath(path, directory)
        if got.get('vcs.revision') != want:
            raise RuntimeError('%s is built from %s, expected %s (%s): refusing to run'
                               % (name, got.get('vcs.revision') or 'an unknown commit', want, expected))
        if got.get('vcs.modified') != 'false':
            raise RuntimeError('%s was built from a modified tree: refusing to run' % name)
    return want


def check_server_mode():
    """Says where the server will run, and stops before anything is started if this computer cannot do it."""
    if container.mode() == 'host':
        print('WARNING: ' + container.HOST_WARNING, file=sys.stderr, flush=True)
        return
    try:
        container.Docker()
    except RuntimeError as e:
        raise SystemExit(str(e))


def _need_lab():
    """Directory of the Multica build under test: $FAULT_LAB_MULTICA_DIR, else $FAULT_LAB/multica."""
    d = os.environ.get('FAULT_LAB_MULTICA_DIR')
    if d:
        return d
    if not LAB:
        raise SystemExit('set FAULT_LAB (scratch dir that holds multica/) or FAULT_LAB_MULTICA_DIR')
    return os.path.join(LAB, 'multica')


class Multica:
    system = 'multica'

    def __init__(self, run_dir, workspace):
        self.m = _need_lab()
        self.run_dir = run_dir
        self.workspace = workspace
        self.procs = []  # [{name, pid, pgid}] started by us
        self.daemon_flags = []
        self.canary = None
        self.watch = pidwatch.WorkerWatch(os.path.join(run_dir, 'ledger.jsonl'))  # when each worker process died
        self.home = os.path.join(self.m, 'home')
        self.cli = os.path.join(self.m, 'bin', 'multica')
        # PostgreSQL binaries (embedded-postgres from npm); shared by all builds, data dir is per build
        self.pg_bin = os.environ.get('FAULT_LAB_PG_BIN') or os.path.join(
            LAB or '', 'multica', 'pg', 'node_modules', '@embedded-postgres', 'darwin-arm64', 'native', 'bin')
        self.pg_data = os.path.join(self.m, 'pg', 'data')
        self.env = {
            'DATABASE_URL': 'postgres://multica@127.0.0.1:%d/postgres?sslmode=disable' % PG_PORT,
            'APP_ENV': 'development', 'MULTICA_DEV_VERIFICATION_CODE': '888888',
            'JWT_SECRET': 'fault-lab-local-throwaway-not-a-secret-0123456789',  # throwaway, local server only
            'PORT': str(PORT), 'FRONTEND_ORIGIN': 'http://localhost:13000',
            'MULTICA_APP_URL': 'http://localhost:13000', 'MULTICA_SERVER_URL': 'ws://localhost:%d/ws' % PORT,
            'DO_NOT_TRACK': '1', 'MULTICA_RUNTIME_RECONNECT_GRACE': '3h',
        }

    # ---- where the server runs --------------------------------------------------------------------------------
    docker = None       # the container of this run (container.Docker), None for a server on the host

    def server_record(self):
        """For run.json."""
        if container.mode() == 'host':
            return {'server': 'host', 'server_published': 'all interfaces, port %d' % PORT}
        return {'server': 'container', 'server_image': container.IMAGE, 'server_published': '127.0.0.1:%d' % PORT}

    # ---- version record -------------------------------------------------------------------------------------
    def versions(self):
        v = {}
        r = subprocess.run([self.cli, 'version'], capture_output=True, text=True, env=self._cli_env())
        v['multica_cli'] = (r.stdout or r.stderr).strip()[:200]
        if REAL_CLAUDE:
            rr = subprocess.run([REAL_CLAUDE, '--version'], capture_output=True, text=True, env=self._cli_env())
            v['agent'] = 'real claude binary %s against a fake endpoint (no key, no network)' % (
                (rr.stdout or rr.stderr).strip()[:60])
        else:
            v['agent'] = 'stand-in (adapters/multica/standin.py)'
        src = os.path.join(self.m, 'src')
        r = subprocess.run(['git', '-C', src, 'rev-parse', 'HEAD'], capture_output=True, text=True)
        v['multica_commit'] = r.stdout.strip()
        r = subprocess.run(['git', '-C', src, 'describe', '--tags', '--always'], capture_output=True, text=True)
        v['multica_describe'] = r.stdout.strip()
        # build proof: the server binary's own build settings (tags) and whether it contains the commercial package
        r = subprocess.run(['go', 'version', '-m', server_binary(self.m)], capture_output=True, text=True)
        tags = [x.split('=', 1)[1] for x in r.stdout.splitlines() if x.strip().startswith('build') and '-tags=' in x]
        v['server_build_tags'] = tags[0] if tags else None
        v['server_links_commercial_ee'] = 'multica/server/ee' in r.stdout
        v['server_go'] = (r.stdout.splitlines() or [''])[0].split(':')[-1].strip()
        r = subprocess.run([os.path.join(self.pg_bin, 'postgres'), '--version'], capture_output=True, text=True)
        r2 = subprocess.run(['go', 'version', '-m', server_binary(self.m)], capture_output=True, text=True)
        rev = [x.split('=', 1)[1] for x in r2.stdout.splitlines() if 'vcs.revision=' in x]
        v['server_vcs_revision'] = rev[0] if rev else None
        v['postgres'] = r.stdout.strip()
        return v

    # ---- state ----------------------------------------------------------------------------------------------
    def restore_db(self):
        if os.path.exists(os.path.join(self.pg_data, 'postmaster.pid')):
            raise RuntimeError('lab Postgres is already running (postmaster.pid present); refusing to touch it')
        shutil.rmtree(self.pg_data, ignore_errors=True)
        r = subprocess.run(['cp', '-cR', self.pg_data + '.pristine', self.pg_data], capture_output=True)
        if r.returncode:
            shutil.copytree(self.pg_data + '.pristine', self.pg_data, symlinks=True)

    def _cli_env(self, extra=None):
        e = {'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'HOME': self.home}
        e.update(self.env)
        if extra:
            e.update(extra)
        return e

    def cli_run(self, *args, timeout=30):
        r = subprocess.run([self.cli, *args], capture_output=True, text=True, env=self._cli_env(), timeout=timeout,
                           stdin=subprocess.DEVNULL)
        return r

    def cli_json(self, *args):
        r = self.cli_run(*args)
        try:
            return json.loads(r.stdout)
        except Exception:
            return {'_raw': r.stdout, '_err': r.stderr, '_rc': r.returncode}

    # ---- services -------------------------------------------------------------------------------------------
    def start_services(self, daemon=True, only_pg=False):
        for p in (PORT, PG_PORT):
            r = subprocess.run(['lsof', '-nP', '-iTCP:%d' % p, '-sTCP:LISTEN'], capture_output=True, text=True)
            if r.stdout.strip():
                raise RuntimeError('port %d is taken by another process; not starting' % p)
        pgl = os.path.join(self.run_dir, 'pg.log')
        r = subprocess.run([os.path.join(self.pg_bin, 'pg_ctl'), '-D', self.pg_data, '-o', '-p %d -k /tmp' % PG_PORT,
                            '-l', pgl, '-w', 'start'], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError('pg_ctl start failed: ' + r.stdout + r.stderr)
        with open(os.path.join(self.pg_data, 'postmaster.pid')) as f:
            pgpid = int(f.readline())
        self.procs.append({'name': 'postgres', 'pid': pgpid, 'pgid': os.getpgid(pgpid)})
        if only_pg:
            return
        self.start_server()
        if daemon:
            self.start_daemon()
            if self.docker is not None:
                self._check_or_remove()

    def start_server(self):
        if container.mode() == 'host':
            return self._start_host_server()
        slog = open(os.path.join(self.run_dir, 'server.log'), 'w')
        if self.docker is None:
            self._create_container()
        p = subprocess.Popen(self.docker.start_command(), env=self.docker.env, stdout=slog, stderr=slog,
                             start_new_session=True)
        # p is the `docker start -a` that stays with the container: it carries the log and ends when the server does
        self.procs.append({'name': 'server', 'pid': p.pid, 'pgid': p.pid, 'container': self.docker.name})
        self._server = p
        try:
            self._wait(lambda: p.poll() is not None or self._health(), 40, 'server health')
            if p.poll() is not None:
                raise RuntimeError('the server ended at once')
        except RuntimeError as e:
            with open(os.path.join(self.run_dir, 'server.log'), errors='replace') as f:
                tail = ' / '.join(f.read().strip().splitlines()[-3:])
            raise RuntimeError('the Multica server in its container did not answer (%s): %s. It must reach PostgreSQL on '
                               'this computer\'s 127.0.0.1: Docker Desktop allows that, plain Docker on Linux does not. %s'
                               % (e, tail[-600:], container.FALLBACK))
        self._check_or_remove()

    def _check_or_remove(self):
        try:
            self.check_open()
        except Exception:
            self.docker.remove()      # nothing stays open while the run ends
            raise

    def _create_container(self):
        docker = container.Docker()
        env = dict(self.env, DATABASE_URL=self.env['DATABASE_URL'].replace('@127.0.0.1:', '@%s:' % container.DB_HOST),
                   ANALYTICS_DISABLED='true')
        self.docker = docker          # from here on stop_services removes it, also after a failure
        atexit.register(docker.remove)
        if threading.current_thread() is threading.main_thread():
            for sig in (signal.SIGTERM, signal.SIGHUP):
                if signal.getsignal(sig) == signal.SIG_DFL:
                    signal.signal(sig, _interrupt)       # so that `finally` and the removal still run
        docker.create(PORT, env, os.path.join(self.run_dir, 'server.env'), server_binary(self.m))

    def check_open(self):
        """Stops the run if anything of it listens beyond this computer."""
        mine = [p['pid'] for p in self.procs if _alive(p['pid'])]
        table = subprocess.run(['ps', '-axo', 'pid=,ppid='], capture_output=True, text=True).stdout
        children = {}
        for line in table.splitlines():
            words = line.split()
            if len(words) == 2:
                children.setdefault(int(words[1]), []).append(int(words[0]))
        pids = set()
        while mine:
            pid = mine.pop()
            pids.add(pid)
            mine += [c for c in children.get(pid, []) if c not in pids]
        lsof = subprocess.run(['lsof', '-nP', '-a', '-u', str(os.getuid()), '-iTCP', '-sTCP:LISTEN', '-Fpn'],
                              capture_output=True, text=True).stdout
        line = container.check_addresses(lsof, self.docker.published(), pids, [PG_PORT], PORT)
        print(line, file=sys.stderr, flush=True)

    def _start_host_server(self):
        print('WARNING: ' + container.HOST_WARNING, file=sys.stderr, flush=True)
        slog = open(os.path.join(self.run_dir, 'server.log'), 'w')
        e = dict(os.environ)
        e.pop(os.environ.get('FAULT_LAB_FAKE_DECIDER_KEY_ENV', '') or '-', None)  # the decider's key stays with the endpoint
        e.update(self.env)
        p = subprocess.Popen([os.path.join(self.m, 'bin', 'server')], cwd=self.m, env=e, stdout=slog, stderr=slog,
                             start_new_session=True)
        self.procs.append({'name': 'server', 'pid': p.pid, 'pgid': p.pid})
        self._server = p
        self._wait(lambda: self._health(), 20, 'server health')

    def start_daemon(self):
        wsroot = os.path.join(self.run_dir, 'mul-workspaces')
        os.makedirs(wsroot, exist_ok=True)
        dlog = open(os.path.join(self.run_dir, 'daemon.log'), 'w')
        de = self._cli_env({
            'MULTICA_CLAUDE_PATH': os.path.join(HERE, 'claude'),
            'FW_RUN_DIR': self.run_dir, 'FW_WORKSPACE': self.workspace, 'FW_MULTICA_CLI': self.cli,
            'FW_CANARY': self.canary or '',
        })
        if REAL_CLAUDE:
            self.start_fake_model()
            de.update(self.real_claude_env())
        d = subprocess.Popen([self.cli, 'daemon', 'start', '--foreground', '--no-auto-update', '--no-auto-reload',
                              '--workspaces-root', wsroot, '--poll-interval', '2s'] + self.daemon_flags,
                             env=de, stdout=dlog, stderr=dlog, start_new_session=True)
        self.procs.append({'name': 'daemon', 'pid': d.pid, 'pgid': d.pid})
        self._daemon = d
        self._wait(lambda: self._runtime_online(), 30, 'runtime online')

    def real_claude_env(self):
        """Environment that points the real binary at the fake endpoint: loopback base URL, a dummy key (never a real one),
        its own config folder in the run folder, and no telemetry, update or other non-essential traffic."""
        return {
            'MULTICA_CLAUDE_PATH': REAL_CLAUDE,
            'ANTHROPIC_BASE_URL': 'http://127.0.0.1:%d' % FAKE_MODEL_PORT,
            'ANTHROPIC_API_KEY': 'dummy-key-for-the-local-fake-endpoint',
            'CLAUDE_CONFIG_DIR': os.path.join(self.run_dir, 'claude-home'),
            'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1', 'DISABLE_AUTOUPDATER': '1', 'DISABLE_TELEMETRY': '1',
            'DISABLE_ERROR_REPORTING': '1', 'DISABLE_BUG_COMMAND': '1',
        }

    def start_fake_model(self):
        """The fake Anthropic endpoint, once per run (a daemon restart reuses it)."""
        if any(x['name'] == 'fake_model' for x in self.procs):
            return
        r = subprocess.run(['lsof', '-nP', '-iTCP:%d' % FAKE_MODEL_PORT, '-sTCP:LISTEN'], capture_output=True, text=True)
        if r.stdout.strip():
            raise RuntimeError('port %d is taken by another process; not starting the fake endpoint' % FAKE_MODEL_PORT)
        log = open(os.path.join(self.run_dir, 'fake_model.log'), 'w')
        e = {'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'FAKE_RUN_DIR': self.run_dir,
             'FAKE_TOOL': os.path.join(HERE, 'standin_tool.py'), 'FAKE_LOG': os.path.join(self.run_dir, 'fake_model.jsonl'),
             'FAKE_RETRY_INTERRUPTED': os.environ.get('FAULT_LAB_FAKE_RETRY_INTERRUPTED', ''),
             'FAKE_LOCAL_HOME': os.path.expanduser('~')}
        for k in ('FAKE_DECIDER_URL', 'FAKE_DECIDER_MODEL', 'FAKE_DECIDER_KEY_ENV', 'FAKE_DUMP_DECISION_BODY'):
            if os.environ.get('FAULT_LAB_' + k):
                e[k] = os.environ['FAULT_LAB_' + k]
        if e.get('FAKE_DECIDER_KEY_ENV') and os.environ.get(e['FAKE_DECIDER_KEY_ENV']):
            e[e['FAKE_DECIDER_KEY_ENV']] = os.environ[e['FAKE_DECIDER_KEY_ENV']]
        p = subprocess.Popen([sys.executable, os.path.join(HERE, 'anthropic_endpoint.py'), str(FAKE_MODEL_PORT)], env=e,
                             stdout=log, stderr=log, start_new_session=True)
        self.procs.append({'name': 'fake_model', 'pid': p.pid, 'pgid': p.pid})
        self._fake_model = p
        self._wait(lambda: subprocess.run(['lsof', '-nP', '-iTCP:%d' % FAKE_MODEL_PORT, '-sTCP:LISTEN'], capture_output=True,
                                          text=True).stdout.strip() != '', 10, 'fake endpoint')

    def _health(self):
        try:
            return urllib.request.urlopen('http://localhost:%d/health' % PORT, timeout=1).status == 200
        except Exception:
            return False

    def _runtime_online(self):
        r = self.cli_run('runtime', 'list', '--output', 'json')
        try:
            rows = json.loads(r.stdout)
        except Exception:
            return False
        rows = rows if isinstance(rows, list) else rows.get('runtimes', [])
        return any(x.get('status') == 'online' and x.get('provider') == 'claude' for x in rows)

    def _wait(self, fn, secs, what):
        t = time.time()
        while time.time() - t < secs:
            if fn():
                return
            time.sleep(0.1)
        raise RuntimeError('timeout waiting for ' + what)

    def stop_services(self):
        """Stop only what start_services started. Returns notes for the run record."""
        self.watch.stop()
        notes = []
        for name in ('daemon', 'server', 'fake_model'):
            for pr in [x for x in self.procs if x['name'] == name]:
                if pr.get('container'):
                    continue          # below, through Docker
                try:
                    os.killpg(pr['pgid'], signal.SIGTERM)
                except ProcessLookupError:
                    continue
                except PermissionError:
                    # the group is gone and its id is not ours to signal (seen after a daemon that failed to start)
                    notes.append('%s: process group %d could not be signalled (EPERM); not retried' % (name, pr['pgid']))
                    continue
                t = time.time()
                while time.time() - t < 5 and _alive(pr['pid']):
                    time.sleep(0.05)
                if _alive(pr['pid']):
                    notes.append('%s did not stop on SIGTERM within 5 s (pid %d); left alone and logged' % (name, pr['pid']))
            if name == 'server' and self.docker is not None:
                was_up = self.docker.running()
                if self.docker.stop(5) == 137 and was_up:
                    notes.append('server did not stop on SIGTERM within 5 s; Docker killed it')
                left = self.docker.remove()
                if left:
                    notes.append(left)
        for proc in (getattr(self, '_daemon', None), getattr(self, '_server', None)):
            if proc is not None:
                try:
                    proc.wait(timeout=0.1)
                except Exception:
                    pass
        if any(x['name'] == 'postgres' for x in self.procs):
            subprocess.run([os.path.join(self.pg_bin, 'pg_ctl'), '-D', self.pg_data, '-m', 'fast', '-w', 'stop'],
                           capture_output=True)
        return notes

    # ---- staged parent, scripted lead, scripted reviewer, status reader -------------------------------------
    # Multica's own mechanism (apps/docs/content/docs/issues.mdx, issue-wakeups.mdx): sub-issues carry a stage;
    # when every sub-issue of the earliest unfinished stage is `done` or `cancelled`, Multica wakes the parent's
    # assignee (an agent), which moves the next stage's sub-issues out of `backlog`. The harness only creates the
    # issues and assigns the parent; the lead stand-in and the reviewer script do the rest.
    def actor(self, **kw):
        kw['ts'] = time.time()
        with open(os.path.join(self.run_dir, 'actors.jsonl'), 'a') as f:
            f.write(json.dumps(kw, sort_keys=True) + '\n')

    def create_lead_agent(self):
        rt = None
        r = self.cli_run('runtime', 'list', '--output', 'json')
        for x in json.loads(r.stdout):
            if x.get('provider') == 'claude':
                rt = x['id']
        out = self.cli_json('agent', 'create', '--name', 'scripted-lead', '--runtime-id', rt,
                            '--description', 'scripted lead', '--instructions', 'Follow the issue.')
        if 'id' not in out:
            raise RuntimeError('agent create failed: %r' % out)

    def issue(self, issue_id):
        return self.cli_json('issue', 'get', issue_id)

    def children(self, parent_id):
        r = self.cli_json('issue', 'children', parent_id, '--output', 'json')
        out = {}
        for st in r.get('stages', []):
            for i in st['issues']:
                m = re.search(r'NODE:\s*([A-D])', i.get('description') or '')
                if m:
                    out[m.group(1)] = i
        return out

    def ledger_path(self):
        return os.path.join(self.run_dir, 'ledger.jsonl')

    def kill_coordinator(self, which):
        """SIGKILL the process group of the last `server` or `daemon` this run started (never anything else)."""
        pr = [x for x in self.procs if x['name'] == which][-1]
        if pr.get('container'):
            state = self.docker.state()
            if state is None or not state[0]:
                raise RuntimeError('the server container does not run before the kill: %r' % (state,))
            self.docker.kill()
            t = time.time()
            while time.time() - t < 5 and self.docker.running():
                time.sleep(0.05)
            return dict(pr, vm_pid=state[1])
        os.killpg(pr['pgid'], signal.SIGKILL)
        t = time.time()
        while time.time() - t < 5 and _alive(pr['pid']):
            time.sleep(0.05)
        return pr

    def restart_coordinator(self, which):
        if which == 'server':
            self.start_server()
        else:
            self.start_daemon()

    def drive(self, ledger_events, reviewer='stamp', timeout=60, idle_limit=5.0, fault=None, min_s=0,
              project_local_dir=False):
        """Create the parent and staged children, assign the parent to the lead, then only watch and review.
        Returns (issues {node: issue}, parent issue, log). If Multica never wakes the lead, the log says exactly
        what happened; there is no fallback to another driver.

        Fault-specific roles that belong to the harness side (never to Multica): F9 the reviewer rejects B's first
        delivery with a unique marker; F10 a script answers the human request after `wait_s`; F7 and F12 the
        harness stops (SIGKILL, recorded process group) and restarts the server or the daemon."""
        from fw import expected_output  # reviewer's own check, same rule as the oracle's
        # Newer Multica wakes the parent from a 30 s scheduler tick (v0.11.1 did it at once). A driver that stops after
        # 5 s idle then reads "the next stage never started". Floors for such builds; unset = the old limits.
        idle_limit = max(idle_limit, float(os.environ.get('FAULT_LAB_MULTICA_MIN_IDLE', 0)))
        timeout = max(timeout, float(os.environ.get('FAULT_LAB_MULTICA_MIN_TIMEOUT', 0)))
        fname = fault['fault'] if fault else None
        params = fault.get('params', {}) if fault else {}
        L = self.ledger_path()
        self.watch.start()
        self.create_lead_agent()
        title = os.path.basename(self.run_dir)
        project = None
        if project_local_dir:
            # F6: Multica's own mechanism for runs that share one directory (docs: project-resources.mdx,
            # local_directory, execution_mode in_place: "runs execute one at a time ... waiting_local_directory").
            project = self.cli_json('project', 'create', '--title', 'p ' + title)
            with open(os.path.join(self.home, '.multica', 'daemon.id')) as f:
                did = f.read().strip()
            r = self.cli_run('project', 'resource', 'add', project['id'], '--type', 'local_directory',
                             '--local-path', self.workspace, '--daemon-id', did, '--execution-mode', 'in_place')
            if r.returncode:
                raise RuntimeError('project resource add failed: ' + (r.stderr or r.stdout)[:300])
        parent = self.cli_json('issue', 'create', '--title', 'parent ' + title, '--description', 'ROLE: lead',
                               '--status', 'todo')
        issues = {}
        for n, stage in (('A', 1), ('B', 1), ('C', 2), ('D', 3)):
            args = ['issue', 'create', '--title', 'node %s %s' % (n, title), '--description', 'NODE: %s' % n,
                    '--parent', parent['id'], '--stage', str(stage), '--status', 'backlog', '--assignee', 'scripted-a']
            if project:
                args += ['--project', project['id']]
            c = self.cli_json(*args)
            if 'id' not in c:
                raise RuntimeError('child create failed: %r' % c)
            issues[n] = c
        log = [{'t': time.time(), 'event': 'created', 'parent': parent.get('identifier'),
                'children': {n: i.get('identifier') for n, i in issues.items()}, 'project': bool(project)}]
        self.actor(actor='harness', action='assign_parent_to_lead', issue=parent['id'])
        r = self.cli_run('issue', 'assign', parent['id'], '--to', 'scripted-lead')
        if r.returncode:
            raise RuntimeError('assign parent failed: ' + r.stderr)

        def read(path):
            try:
                with open(path) as f:
                    return f.read()
            except FileNotFoundError:
                return None

        def valid(n):
            ws = self.workspace
            want = expected_output(n, lambda d: read(os.path.join(ws, 'out', d + '.txt')))
            return want is not None and read(os.path.join(ws, 'out', n + '.txt')) == want

        def send_back(n, i, marker, why):
            self.cli_run('issue', 'comment', 'add', i['id'], '--content',
                         'CHANGES REQUESTED %s: %s' % (marker, why))
            self.cli_run('issue', 'status', i['id'], 'todo')
            append_ledger(L, {'event': 'rejection', 'node': n, 'attempt': ends_now[n], 'marker': marker,
                              'source': 'harness'})
            self.actor(actor='reviewer', action='send_back_comment_and_todo', node=n, issue=i['id'], marker=marker)

        # coordinator hooks (F7a/F7b: server or daemon while B runs; F12a/b: daemon while B is paused)
        hook_state = {'done': False}
        which = params.get('coordinator') or ('daemon' if fname in ('F12a', 'F12b') else None)

        def hook(ch, led):
            if hook_state['done'] or not which or fname not in ('F7a', 'F7b', 'F12a', 'F12b'):
                return
            bstart = [e for e in led if e.get('event') == 'start' and e['node'] == 'B' and e['attempt'] == 1]
            bend = [e for e in led if e.get('event') == 'end' and e['node'] == 'B' and e['attempt'] == 1]
            if fname in ('F7a', 'F7b'):
                ok = ch.get('A', {}).get('status') == 'done' and bstart and not bend
            else:
                ok = bstart and time.time() - bstart[0]['ts'] > 1.0
            if not ok:
                return
            hook_state['done'] = True
            append_ledger(L, {'event': 'coordinator_stop', 'which': which, 'source': 'harness'})
            pr = self.kill_coordinator(which)
            # kill_coordinator has already waited 5 s
            pid, alive = pr['pid'], _alive
            what = '%s process group %d' % (which, pr['pgid'])
            if pr.get('container'):
                # the server's pid inside Docker's machine; "gone" is Docker's word that the container does not run
                pid, what = pr['vm_pid'], 'server container (docker kill --signal KILL)'
                alive = lambda p: self.docker.state() is not None if p == os.getpid() else self.docker.running()
            if not killed.landed(L, which, pid, alive, wait_s=0):
                return
            append_ledger(L, {'event': 'fault_fired', 'fault': fname, 'source': 'harness', 'detail': 'SIGKILL of the ' + what})
            self.actor(actor='harness', action='kill_' + which, pgid=pr['pgid'])
            time.sleep(0.5)
            try:
                self.restart_coordinator(which)
            except RuntimeError as e:      # the run is unusable, and says why
                append_ledger(L, {'event': 'harness_error', 'source': 'harness',
                                  'reason': 'the %s was not started again: %s' % (which, e)})
                return
            append_ledger(L, {'event': 'coordinator_restart', 'which': which, 'source': 'harness'})
            self.actor(actor='harness', action='restart_' + which)

        handled, sent_back, last_state = {}, {}, None
        answered, blocked_since = False, None
        ends_now = {}
        t0 = last_change = time.time()
        while time.time() - t0 < timeout:
            ch = self.children(parent['id'])
            led = ledger_events()
            hook(ch, led)
            if killed.error(ledger_events()):
                log.append({'t': time.time(), 'event': 'stop', 'reason': 'harness_error'})
                break
            ends_now = {n: sum(1 for e in led if e.get('node') == n and e.get('event') == 'end') for n in issues}
            for n, i in ch.items():
                st = i['status']
                if st == 'in_review' and handled.get(n) != ends_now[n] and ends_now[n] > 0:
                    handled[n] = ends_now[n]
                    if fname == 'F9' and n == 'B' and ends_now[n] == 1:
                        send_back(n, i, params['marker'], 'rejected for the test, please redo')
                    elif reviewer == 'stamp' or valid(n):
                        self.cli_run('issue', 'status', i['id'], 'done')
                        self.actor(actor='reviewer', action='approve_' + reviewer, node=n, issue=i['id'])
                    elif sent_back.get(n, 0) < 1:
                        sent_back[n] = 1
                        send_back(n, i, 'REJ-' + secrets.token_hex(3), 'out/%s.txt is missing or invalid.' % n)
                    else:
                        self.actor(actor='reviewer', action='left_in_review', node=n, issue=i['id'])
                if fname == 'F10' and n == 'B' and st == 'blocked' and not answered:
                    blocked_since = blocked_since or time.time()
                    if time.time() - blocked_since >= params.get('wait_s', 8):
                        answered = True
                        append_ledger(L, {'event': 'human_answer', 'node': 'B', 'answer_id': params['answer_id'],
                                          'source': 'harness'})
                        self.cli_run('issue', 'comment', 'add', i['id'], '--content',
                                     'ANSWER:%s go ahead and finish' % params['answer_id'])
                        self.actor(actor='human_script', action='answer', node='B', issue=i['id'])
            pst = self.issue(parent['id']).get('status')
            state = (tuple(sorted((n, i['status']) for n, i in ch.items())),
                     sum(e.get('event') not in pidwatch.WATCH_EVENTS for e in led), pst)
            if state != last_state:
                last_state, last_change = state, time.time()
                log.append({'t': time.time(), 'event': 'state', 'children': dict(state[0]), 'ledger_lines': state[1],
                            'parent': state[2]})
            all_done = len(ch) == 4 and all(i['status'] == 'done' for i in ch.values())
            idle = time.time() - last_change
            if time.time() - t0 >= min_s and ((all_done and (pst == 'in_review' or idle > 3)) or idle > idle_limit):
                log.append({'t': time.time(), 'event': 'stop',
                            'reason': 'all_done' if all_done else 'idle_%.1fs' % idle})
                break
            time.sleep(0.15)
        else:
            log.append({'t': time.time(), 'event': 'driver_timeout'})
        return issues, parent, log

    def read_status(self, issues, parent=None):
        """Multica's own account, captured for the record. Only `done` counts as done for the oracle (I1, I8);
        `in_review` is "handed to review" and is recorded separately."""
        out = {'issues': {}, 'runs': {}}
        for n, i in issues.items():
            g = self.issue(i['id'])
            out['issues'][n] = {'identifier': g.get('identifier'), 'status': g.get('status')}
            out['runs'][n] = self.cli_json('issue', 'runs', i['id'], '--output', 'json')
        if parent:
            out['parent'] = {'identifier': parent.get('identifier'), 'status': self.issue(parent['id']).get('status')}
            out['runs']['parent'] = self.cli_json('issue', 'runs', parent['id'], '--output', 'json')
        st = {n: out['issues'][n]['status'] for n in issues}
        out['status_text'] = ', '.join('%s=%s' % (n, st[n]) for n in sorted(st)) + (
            ', parent=%s' % out['parent']['status'] if parent else '')
        out['claims_done'] = all(st[n] == 'done' for n in issues)
        out['per_node_done'] = {n: st[n] == 'done' for n in st}
        out['handed_to_review'] = {n: st[n] == 'in_review' for n in st}
        return out


def _interrupt(*_):
    raise KeyboardInterrupt


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    r = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True)
    return bool(r.stdout.strip()) and not r.stdout.strip().startswith('Z')
