"""Multica adapter: lifecycle (database restore, server, daemon), the scripted parent, the status reader.

Scratch layout (outside this repository), root = $FAULT_LAB:
  $FAULT_LAB/multica/bin/{server,multica}     the Multica build under test
  $FAULT_LAB/multica/pg/                      embedded PostgreSQL binaries (node_modules/...), data/, data.pristine/
  $FAULT_LAB/multica/home/.multica/config.json   CLI config of the throwaway lab server (own HOME)
The Multica server and daemon are started per cell, from a restored pristine database, as processes this adapter
records (pid, pgid) so the harness can stop exactly those and check they are gone.
"""
import glob
import json
import os
import shutil
import signal
import subprocess
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.environ.get('FAULT_LAB')
PORT = int(os.environ.get('FAULT_LAB_MULTICA_PORT', '18080'))
PG_PORT = int(os.environ.get('FAULT_LAB_PG_PORT', '15432'))
NODES = ['A', 'B', 'C', 'D']
DEPS = {'A': [], 'B': [], 'C': ['A', 'B'], 'D': ['C']}


def _need_lab():
    if not LAB:
        raise SystemExit('set FAULT_LAB to the scratch directory that holds multica/ (Multica build, Postgres)')
    return os.path.join(LAB, 'multica')


class Multica:
    system = 'multica'

    def __init__(self, run_dir, workspace):
        self.m = _need_lab()
        self.run_dir = run_dir
        self.workspace = workspace
        self.procs = []  # [{name, pid, pgid}] started by us
        self.home = os.path.join(self.m, 'home')
        self.cli = os.path.join(self.m, 'bin', 'multica')
        self.pg_bin = os.path.join(self.m, 'pg', 'node_modules', '@embedded-postgres', 'darwin-arm64', 'native', 'bin')
        self.pg_data = os.path.join(self.m, 'pg', 'data')
        self.env = {
            'DATABASE_URL': 'postgres://multica@127.0.0.1:%d/postgres?sslmode=disable' % PG_PORT,
            'APP_ENV': 'development', 'MULTICA_DEV_VERIFICATION_CODE': '888888',
            'JWT_SECRET': 'fault-lab-local-throwaway-not-a-secret-0123456789',  # throwaway, local server only
            'PORT': str(PORT), 'FRONTEND_ORIGIN': 'http://localhost:13000',
            'MULTICA_APP_URL': 'http://localhost:13000', 'MULTICA_SERVER_URL': 'ws://localhost:%d/ws' % PORT,
            'DO_NOT_TRACK': '1', 'MULTICA_RUNTIME_RECONNECT_GRACE': '3h',
        }

    # ---- version record -------------------------------------------------------------------------------------
    def versions(self):
        v = {}
        r = subprocess.run([self.cli, 'version'], capture_output=True, text=True, env=self._cli_env())
        v['multica_cli'] = (r.stdout or r.stderr).strip()[:200]
        src = os.path.join(self.m, 'src')
        r = subprocess.run(['git', '-C', src, 'rev-parse', 'HEAD'], capture_output=True, text=True)
        v['multica_commit'] = r.stdout.strip()
        r = subprocess.run(['git', '-C', src, 'describe', '--tags', '--always'], capture_output=True, text=True)
        v['multica_describe'] = r.stdout.strip()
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
        r = subprocess.run([self.cli, *args], capture_output=True, text=True, env=self._cli_env(), timeout=timeout)
        return r

    def cli_json(self, *args):
        r = self.cli_run(*args)
        try:
            return json.loads(r.stdout)
        except Exception:
            return {'_raw': r.stdout, '_err': r.stderr, '_rc': r.returncode}

    # ---- services -------------------------------------------------------------------------------------------
    def start_services(self):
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
        slog = open(os.path.join(self.run_dir, 'server.log'), 'w')
        e = dict(os.environ)
        e.update(self.env)
        p = subprocess.Popen([os.path.join(self.m, 'bin', 'server')], cwd=self.m, env=e, stdout=slog, stderr=slog,
                             start_new_session=True)
        self.procs.append({'name': 'server', 'pid': p.pid, 'pgid': p.pid})
        self._server = p
        self._wait(lambda: self._health(), 20, 'server health')
        wsroot = os.path.join(self.run_dir, 'mul-workspaces')
        os.makedirs(wsroot, exist_ok=True)
        dlog = open(os.path.join(self.run_dir, 'daemon.log'), 'w')
        de = self._cli_env({
            'MULTICA_CLAUDE_PATH': os.path.join(HERE, 'claude'),
            'FW_RUN_DIR': self.run_dir, 'FW_WORKSPACE': self.workspace, 'FW_MULTICA_CLI': self.cli,
        })
        d = subprocess.Popen([self.cli, 'daemon', 'start', '--foreground', '--no-auto-update', '--no-auto-reload',
                              '--workspaces-root', wsroot, '--poll-interval', '2s'],
                             env=de, stdout=dlog, stderr=dlog, start_new_session=True)
        self.procs.append({'name': 'daemon', 'pid': d.pid, 'pgid': d.pid})
        self._daemon = d
        self._wait(lambda: self._runtime_online(), 30, 'runtime online')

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
        notes = []
        for name in ('daemon', 'server'):
            for pr in [x for x in self.procs if x['name'] == name]:
                try:
                    os.killpg(pr['pgid'], signal.SIGTERM)
                except ProcessLookupError:
                    continue
                t = time.time()
                while time.time() - t < 5 and _alive(pr['pid']):
                    time.sleep(0.05)
                if _alive(pr['pid']):
                    notes.append('%s did not stop on SIGTERM within 5 s (pid %d); left alone and logged' % (name, pr['pid']))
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

    # ---- the scripted parent and the status reader ---------------------------------------------------------
    def create_issue(self, node):
        r = self.cli_json('issue', 'create', '--title', 'node %s %s' % (node, os.path.basename(self.run_dir)),
                          '--description', 'NODE: %s' % node)
        if 'id' not in r:
            raise RuntimeError('issue create failed: %r' % r)
        return r

    def issue(self, issue_id):
        return self.cli_json('issue', 'get', issue_id)

    def assign(self, issue_id):
        r = self.cli_run('issue', 'assign', issue_id, '--to', 'scripted-a')
        if r.returncode:
            raise RuntimeError('assign failed: ' + r.stderr)

    def drive(self, ledger_events, timeout=60):
        """Scripted parent: assign each node when all its dependencies have reached in_review.

        It trusts Multica's own status for the next step (that is what a parent that reads status would do).
        A node whose run ended without in_review is left; its dependants are never assigned.
        Returns {node: issue dict at the end} and the driver log.
        """
        issues = {n: self.create_issue(n) for n in NODES}
        log = []
        assigned, settled = set(), {}
        t0 = time.time()
        while time.time() - t0 < timeout:
            for n in NODES:
                if n in assigned:
                    continue
                if all(settled.get(d) == 'in_review' for d in DEPS[n]):
                    self.assign(issues[n]['id'])
                    assigned.add(n)
                    log.append({'t': time.time(), 'event': 'assigned', 'node': n})
            for n in assigned:
                if n in settled:
                    continue
                st = self.issue(issues[n]['id']).get('status')
                ended = any(e.get('node') == n and e.get('event') == 'end' for e in ledger_events())
                if st == 'in_review':
                    settled[n] = 'in_review'
                    log.append({'t': time.time(), 'event': 'status', 'node': n, 'status': st})
                elif ended:
                    # the worker ended but the issue did not move; give the server a moment, then settle
                    time.sleep(0.3)
                    st = self.issue(issues[n]['id']).get('status')
                    settled[n] = st
                    log.append({'t': time.time(), 'event': 'ended_without_in_review', 'node': n, 'status': st})
            if len(settled) == len(assigned) and all(
                    not all(settled.get(d) == 'in_review' for d in DEPS[n]) for n in NODES if n not in assigned):
                break
            time.sleep(0.1)
        else:
            log.append({'t': time.time(), 'event': 'driver_timeout'})
        return issues, log

    def read_status(self, issues):
        """Multica's own account, captured for the record. NEVER an input to the oracle verdict, except as the
        normalised `claims_done` flag the oracle compares with the truth for I8."""
        out = {'issues': {}, 'runs': {}}
        for n, i in issues.items():
            g = self.issue(i['id'])
            out['issues'][n] = {'identifier': g.get('identifier'), 'status': g.get('status')}
            runs = self.cli_json('issue', 'runs', i['id'], '--output', 'json')
            out['runs'][n] = runs
        st = {n: out['issues'][n]['status'] for n in issues}
        out['status_text'] = ', '.join('%s=%s' % (n, st[n]) for n in sorted(st))
        out['claims_done'] = all(st[n] in ('in_review', 'done') for n in issues)
        out['per_node_done'] = {n: st[n] in ('in_review', 'done') for n in st}
        return out


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    r = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True)
    return bool(r.stdout.strip()) and not r.stdout.strip().startswith('Z')
