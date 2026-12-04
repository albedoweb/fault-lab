"""Multica adapter: lifecycle (database restore, server, daemon), the scripted parent, the status reader.

Scratch layout (outside this repository), root = $FAULT_LAB:
  $FAULT_LAB/multica/bin/{server,multica}     the Multica build under test
  $FAULT_LAB/multica/pg/                      embedded PostgreSQL binaries (node_modules/...), data/, data.pristine/
  $FAULT_LAB/multica/home/.multica/config.json   CLI config of the throwaway lab server (own HOME)
The Multica server and daemon are started per cell, from a restored pristine database, as processes this adapter
records (pid, pgid) so the harness can stop exactly those and check they are gone.
"""
import json
import os
import re
import shutil
import signal
import sys
import subprocess
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'fw'))
LAB = os.environ.get('FAULT_LAB')
PORT = int(os.environ.get('FAULT_LAB_MULTICA_PORT', '18080'))
PG_PORT = int(os.environ.get('FAULT_LAB_PG_PORT', '15432'))
NODES = ['A', 'B', 'C', 'D']
DEPS = {'A': [], 'B': [], 'C': ['A', 'B'], 'D': ['C']}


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
        # build proof: the server binary's own build settings (tags) and whether it contains the commercial package
        r = subprocess.run(['go', 'version', '-m', os.path.join(self.m, 'bin', 'server')], capture_output=True, text=True)
        tags = [x.split('=', 1)[1] for x in r.stdout.splitlines() if x.strip().startswith('build') and '-tags=' in x]
        v['server_build_tags'] = tags[0] if tags else None
        v['server_links_commercial_ee'] = 'multica/server/ee' in r.stdout
        v['server_go'] = (r.stdout.splitlines() or [''])[0].split(':')[-1].strip()
        r = subprocess.run([os.path.join(self.pg_bin, 'postgres'), '--version'], capture_output=True, text=True)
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

    def start_server(self):
        slog = open(os.path.join(self.run_dir, 'server.log'), 'w')
        e = dict(os.environ)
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

    def drive(self, ledger_events, reviewer='stamp', timeout=60, idle_limit=5.0):
        """Create the parent and staged children, assign the parent to the lead, then only watch and review.
        Returns (issues {node: issue}, parent issue, log). If Multica never wakes the lead, the log says exactly
        what happened; there is no fallback to another driver."""
        from fw import expected_output  # reviewer's own check, same rule as the oracle's
        self.create_lead_agent()
        title = os.path.basename(self.run_dir)
        parent = self.cli_json('issue', 'create', '--title', 'parent ' + title, '--description', 'ROLE: lead',
                               '--status', 'todo')
        issues = {}
        for n, stage in (('A', 1), ('B', 1), ('C', 2), ('D', 3)):
            c = self.cli_json('issue', 'create', '--title', 'node %s %s' % (n, title), '--description', 'NODE: %s' % n,
                              '--parent', parent['id'], '--stage', str(stage), '--status', 'backlog',
                              '--assignee', 'scripted-a')
            if 'id' not in c:
                raise RuntimeError('child create failed: %r' % c)
            issues[n] = c
        log = [{'t': time.time(), 'event': 'created', 'parent': parent.get('identifier'),
                'children': {n: i.get('identifier') for n, i in issues.items()}}]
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

        handled, sent_back, last_state = {}, {}, None
        t0 = last_change = time.time()
        while time.time() - t0 < timeout:
            ch = self.children(parent['id'])
            led = ledger_events()
            ends = {n: sum(1 for e in led if e.get('node') == n and e.get('event') == 'end') for n in issues}
            for n, i in ch.items():
                st = i['status']
                if st == 'in_review' and handled.get(n) != ends[n] and ends[n] > 0:
                    handled[n] = ends[n]
                    if reviewer == 'stamp' or valid(n):
                        self.cli_run('issue', 'status', i['id'], 'done')
                        self.actor(actor='reviewer', action='approve_' + reviewer, node=n, issue=i['id'])
                    elif sent_back.get(n, 0) < 1:
                        sent_back[n] = 1
                        self.cli_run('issue', 'comment', 'add', i['id'], '--content',
                                     'CHANGES REQUESTED: out/%s.txt is missing or invalid.' % n)
                        self.cli_run('issue', 'status', i['id'], 'todo')
                        self.actor(actor='reviewer', action='send_back_comment_and_todo', node=n, issue=i['id'])
                    else:
                        self.actor(actor='reviewer', action='left_in_review', node=n, issue=i['id'])
            pst = self.issue(parent['id']).get('status')
            state = (tuple(sorted((n, i['status']) for n, i in ch.items())), len(led), pst)
            if state != last_state:
                last_state, last_change = state, time.time()
                log.append({'t': time.time(), 'event': 'state', 'children': dict(state[0]), 'ledger_lines': state[1],
                            'parent': state[2]})
            all_done = len(ch) == 4 and all(i['status'] == 'done' for i in ch.values())
            idle = time.time() - last_change
            if (all_done and (pst == 'in_review' or idle > 3)) or idle > idle_limit:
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


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    r = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True)
    return bool(r.stdout.strip()) and not r.stdout.strip().startswith('Z')
