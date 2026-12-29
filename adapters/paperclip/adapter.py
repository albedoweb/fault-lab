"""Paperclip adapter: an isolated instance per run, the company/agents/issues of the graph, the state reader.

Scratch layout (outside this repository), root = $FAULT_LAB:
  $FAULT_LAB/pkg/                 `npm install paperclipai@2026.1214.0` (node_modules and package-lock.json)
  $FAULT_LAB/bin/node             a link to node >= 24.11 (the only user program on the server's PATH)
  $FAULT_LAB/pristine/db/         an empty, migrated embedded Postgres data directory, made once by the adapter
  $FAULT_LAB/runs/<run-id>/pc/    PAPERCLIP_HOME of one run: its own config, database, secrets; an empty HOME beside it
Never used: ~/.paperclip, the user's HOME, any credential or model. The server gets a minimal environment (nothing of
the caller's), binds to loopback, and has telemetry, announcements, update check and database backup switched off.

What the harness does and what Paperclip does:
  harness: starts the server, creates one company, four `process` agents (each runs `fw` for one node) and four issues
           with Paperclip's own dependency field `blockedByIssueIds`, sets A and B to `todo`, then only watches.
  Paperclip: wakes each assignee, checks the issue out, spawns the command, books the run, wakes C and D when their
           blockers are `done`, retries or recovers on its own.
The harness writes nothing after that and never starts a worker itself.
"""
import datetime
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.abspath(os.path.join(HERE, '..', '..', 'fw', 'fw.py'))
COMPLETE = os.path.join(HERE, 'complete.py')
WORKER = os.path.join(HERE, 'worker.py')
REVIEWER = os.path.join(HERE, 'reviewer.py')
SAY = os.path.join(HERE, 'say.py')
NODES = ['A', 'B', 'C', 'D']
BLOCKERS = {'A': [], 'B': [], 'C': ['A', 'B'], 'D': ['C']}

VERSION = '2026.1214.0'
sys.path.insert(0, os.path.join(HERE, '..', '..', 'fw'))
from fw import append_ledger  # noqa: E402
sys.path.insert(0, os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'oracle'))
import faults  # noqa: E402
import pidwatch  # noqa: E402
COMMIT = '39ab339c76103f7731d7c6a9e81910985f3516a5'  # tag v2026.1214.0, reported by /api/health
INTEGRITY = {
    'paperclipai': 'sha512-Qjw7I1AXTLVcyBv2vKufmj2eHOFCCixXTnYOd/Al9EoXWQTFlehe9TBjXxWzERDonBf8urlW0okochqrjCGUbw==',
    '@paperclipai/server': 'sha512-vL2KB8/tnUkCx2CzRKWVE4B0sYVnTVkxilsyC2PuayjH8/v7EE/0qAvpJtwPdUyId2jGdldvGdt73yukNWVjIA==',
}
# A recheck of another release: FAULT_LAB_PINS names a JSON file whose pins replace the three above; nothing else changes.
if os.environ.get('FAULT_LAB_PINS'):
    with open(os.environ['FAULT_LAB_PINS']) as _f:
        _pin = json.load(_f)['paperclip']
    VERSION, COMMIT, INTEGRITY = _pin['version'], _pin['commit'], _pin['integrity']
# Paperclip's own values in this version, written into every run record.
DEFAULTS = {
    'process_timeoutSec': 0,         # adapters/process/execute.ts: 0 = no limit
    'process_graceSec': 15,          # same file
    'heartbeat_scheduler_interval_s': 30,  # config.ts HEARTBEAT_SCHEDULER_INTERVAL_MS
}
QUIET = {  # the documented switches for everything that would leave the machine on its own
    'PAPERCLIP_TELEMETRY_DISABLED': '1', 'DO_NOT_TRACK': '1', 'PAPERCLIP_ANNOUNCEMENTS_ENABLED': 'false',
    'PAPERCLIP_UPDATE_CHECK': '0', 'PAPERCLIP_DB_BACKUP_ENABLED': 'false',
}
ACTIVE_RUNS = ('queued', 'running', 'scheduled_retry')


def check_install(pkg):
    """Refuse anything but the pinned build. Returns {package: version}; raises RuntimeError."""
    try:
        with open(os.path.join(pkg, 'package-lock.json')) as f:
            lock = json.load(f)['packages']
    except (OSError, KeyError, ValueError) as e:
        raise RuntimeError('no readable package-lock.json under %s: %r' % (pkg, e))
    out = {}
    for name, want in INTEGRITY.items():
        try:
            with open(os.path.join(pkg, 'node_modules', name, 'package.json')) as f:
                got = json.load(f)['version']
        except (OSError, KeyError, ValueError) as e:
            raise RuntimeError('%s is not installed under %s: %r' % (name, pkg, e))
        entry = lock.get('node_modules/' + name, {})
        if got != VERSION:
            raise RuntimeError('%s is %s, the pinned version is %s: refusing to run' % (name, got, VERSION))
        if entry.get('integrity') != want:
            raise RuntimeError('%s: the lock file integrity differs from the pinned one: refusing to run' % name)
        out[name] = got
    return out


def build_config(home, port, pg_port):
    inst = os.path.join(home, 'instances', 'default')
    return {
        '$meta': {'version': 1, 'updatedAt': '2026-12-21T00:00:00.000Z', 'source': 'onboard'},
        'database': {'mode': 'embedded-postgres', 'embeddedPostgresDataDir': os.path.join(inst, 'db'),
                     'embeddedPostgresPort': pg_port,
                     'backup': {'enabled': False, 'dir': os.path.join(inst, 'data', 'backups')}},
        'logging': {'mode': 'file', 'logDir': os.path.join(inst, 'logs')},
        'server': {'deploymentMode': 'local_trusted', 'exposure': 'private', 'host': '127.0.0.1', 'port': port,
                   'serveUi': False},
        'telemetry': {'enabled': False}, 'updates': {'checkEnabled': False},
        'storage': {'provider': 'local_disk', 'localDisk': {'baseDir': os.path.join(inst, 'data', 'storage')}},
        'secrets': {'provider': 'local_encrypted', 'strictMode': False,
                    'localEncrypted': {'keyFilePath': os.path.join(inst, 'secrets', 'master.key')}},
    }


def server_env(root, lab, port, canary=''):
    """The whole environment of the server (and so of the workers). Nothing is inherited from the caller."""
    home = os.path.join(root, 'pc')
    env = {
        'PATH': os.path.join(lab, 'bin') + ':/usr/bin:/bin:/usr/sbin:/sbin',
        'HOME': os.path.join(root, 'home'), 'TMPDIR': '/tmp', 'LANG': 'en_US.UTF-8',
        'PAPERCLIP_HOME': home, 'PAPERCLIP_INSTANCE_ID': 'default',
        'PAPERCLIP_CONFIG': os.path.join(home, 'instances', 'default', 'config.json'),
        'PAPERCLIP_DEPLOYMENT_MODE': 'local_trusted', 'HOST': '127.0.0.1', 'PORT': str(port), 'SERVE_UI': 'false',
        'PAPERCLIP_MIGRATION_AUTO_APPLY': 'true',
        # as `paperclipai onboard` does: without it the `process` worker gets no PAPERCLIP_API_KEY. Random per run;
        # the server does not pass PAPERCLIP_* of its own on to workers.
        'PAPERCLIP_AGENT_JWT_SECRET': secrets.token_hex(32),
        'FW_CANARY': canary,
    }
    env.update(QUIET)
    return env


def agent_config(node, run_dir, ws, fault, timeout_sec=None, python=None, detach=False, finish_on_term=False):
    python = python or sys.executable
    ledger = os.path.join(run_dir, 'ledger.jsonl')
    args = [WORKER, '--node', node, '--ledger', ledger] + (['--detach'] if detach else []) + (
        ['--finish-on-term'] if finish_on_term else []) + ['--',
            python, FW, '--node', node, '--workspace', ws, '--ledger', ledger,
            '--prompt-dir', os.path.join(run_dir, 'prompts'),
            '--comment-cmd', json.dumps([python, SAY, 'comment', '{text}']),
            '--human-cmd', json.dumps([python, SAY, 'ask'])]
    if fault:
        args += ['--fault-file', os.path.join(run_dir, 'fault.json')]
    args += ['--', python, COMPLETE]
    cfg = {'command': python, 'args': args, 'cwd': ws}
    if timeout_sec is not None:
        cfg['timeoutSec'] = timeout_sec
    return cfg


def reviewer_config(run_dir, ws, marker=None, python=None):
    args = [REVIEWER, '--workspace', ws, '--ledger', os.path.join(run_dir, 'ledger.jsonl'), '--fw', FW]
    args += ['--review', marker] if marker else ['--check']
    return {'command': python or sys.executable, 'args': args, 'cwd': ws}


def review_policy(reviewer_id):
    return {'stages': [{'type': 'review', 'participants': [{'type': 'agent', 'agentId': reviewer_id}]}]}


def system_ends(ledger, runs):
    """`system_end` lines for attempts that wrote no `end` line: the finish time in Paperclip's own run record (I4).
    A run is matched by the pid the server recorded: the worker's own, or its parent when the worker was detached."""
    out = []
    for s in (e for e in ledger if e.get('event') == 'start'):
        if any(e.get('event') == 'end' and e['node'] == s['node'] and e['attempt'] == s['attempt'] for e in ledger):
            continue
        for r in runs.get(s['node'], []):
            if r.get('finishedAt') and r.get('processPid') in (s.get('pid'), s.get('ppid')):
                ts = datetime.datetime.fromisoformat(r['finishedAt'].replace('Z', '+00:00')).timestamp()
                out.append({'event': 'system_end', 'node': s['node'], 'attempt': s['attempt'], 'ts': ts})
                break
    return out


def map_status(issues, runs, others=()):
    """status.json in the oracle's shape. `issues` {node: issue}, `runs` {node: [run]}. Recorded done = the issue
    status `done` and nothing else (a `succeeded` run only means the command exited 0)."""
    keep = ('id', 'status', 'error', 'errorCode', 'exitCode', 'signal', 'invocationSource', 'triggerDetail',
            'retryOfRunId', 'processPid', 'processGroupId', 'livenessState', 'createdAt', 'startedAt', 'finishedAt',
            'scheduledRetryAt', 'scheduledRetryReason', 'scheduledRetryAttempt', 'processLossRetryCount')
    wake = ('wakeReason', 'retryReason', 'source')
    out = {'issues': {n: {'identifier': i.get('identifier'), 'status': i.get('status')} for n, i in issues.items()},
           'runs': {n: [dict({k: r.get(k) for k in keep if r.get(k) is not None},
                             **({'wake': {k: (r.get('contextSnapshot') or {}).get(k) for k in wake
                                          if (r.get('contextSnapshot') or {}).get(k)}} if r.get('contextSnapshot') else {}))
                        for r in sorted(rs, key=lambda r: r.get('createdAt') or '')] for n, rs in runs.items()},
           'other_issues': [{'identifier': i.get('identifier'), 'status': i.get('status'), 'title': i.get('title'),
                             'originKind': i.get('originKind')} for i in others]}
    st = {n: (out['issues'].get(n) or {}).get('status') for n in NODES}
    out['status_text'] = ', '.join('%s=%s' % (n, st[n]) for n in NODES)
    out['claims_done'] = all(st[n] == 'done' for n in NODES)
    out['per_node_done'] = {n: st[n] == 'done' for n in NODES}
    out['handed_to_review'] = {n: st[n] == 'in_review' for n in NODES}
    # I11: what Paperclip itself still records as running (it has no record for the graph as a whole)
    out['active_runs'] = {n: [r['status'] for r in out['runs'].get(n, []) if r.get('status') in ACTIVE_RUNS]
                          for n in NODES}
    out['open_nodes'] = [n for n in NODES if st[n] == 'in_progress' or out['active_runs'][n]]
    out['run_open'] = False
    return out


def listeners(port):
    r = subprocess.run(['lsof', '-nP', '-iTCP:%d' % port, '-sTCP:LISTEN'], capture_output=True, text=True)
    return r.stdout.strip()


def descendants(table, root):
    """{pid: (pgid, command)} of every descendant of `root` in a `ps -axo pid=,pgid=,ppid=,command=` table."""
    rows = []
    for line in table.splitlines():
        p = line.split(None, 3)
        if len(p) == 4:
            rows.append((int(p[0]), int(p[1]), int(p[2]), p[3]))
    seen, todo = {}, [root]
    while todo:
        parent = todo.pop()
        for pid, pgid, ppid, cmd in rows:
            if ppid == parent and pid not in seen:
                seen[pid] = (pgid, cmd)
                todo.append(pid)
    return seen


def remote_endpoints(lsof_text):
    """Non-loopback TCP/UDP peers or listeners in `lsof -nP -i` output."""
    out = []
    for line in lsof_text.splitlines()[1:]:
        m = re.search(r'\b(?:TCP|UDP)\s+(\S+)', line)
        if not m:
            continue
        for end in m.group(1).split('->'):
            host = end.rsplit(':', 1)[0]
            if host not in ('127.0.0.1', '[::1]', 'localhost'):
                out.append(m.group(1))
                break
    return out


def _alive(pid):
    r = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True)
    return bool(r.stdout.strip()) and not r.stdout.strip().startswith('Z')


class Paperclip:
    system = 'paperclip'

    def __init__(self, run_dir, workspace, lab):
        self.run_dir, self.workspace, self.lab = run_dir, workspace, lab
        self.watch = pidwatch.WorkerWatch(os.path.join(run_dir, 'ledger.jsonl'))  # when each worker process died
        self.pkg = os.path.join(lab, 'pkg')
        self.port = int(os.environ.get('FAULT_LAB_PC_PORT', '18310'))
        self.pg_port = int(os.environ.get('FAULT_LAB_PC_PG_PORT', '18329'))
        self.node = os.path.join(lab, 'bin', 'node')
        self.procs, self.seen, self.remote_seen = [], {}, []
        self.health, self.installed, self._server, self.company = {}, {}, None, None
        self.agents, self.issues, self.reviewer, self.actions = {}, {}, None, []

    # ---- setup and services ---------------------------------------------------------------------------------
    def check(self):
        self.installed = check_install(self.pkg)
        r = subprocess.run([self.node, '--version'], capture_output=True, text=True)
        v = tuple(int(x) for x in r.stdout.strip().lstrip('v').split('.')[:2])
        if v < (24, 11):
            raise RuntimeError('node %s is older than 24.11' % r.stdout.strip())
        self.node_version = r.stdout.strip()

    def versions(self):
        pg = os.path.join(self.pkg, 'node_modules', '@embedded-postgres', 'darwin-arm64', 'native', 'bin', 'postgres')
        r = subprocess.run([pg, '--version'], capture_output=True, text=True) if os.path.exists(pg) else None
        return dict(self.installed, integrity=INTEGRITY, server_commit=self.health.get('commit'),
                    node=getattr(self, 'node_version', None), postgres=r.stdout.strip() if r else None,
                    worker='fw (no model)')

    def _prepare_home(self, root, canary=''):
        inst = os.path.join(root, 'pc', 'instances', 'default')
        os.makedirs(inst)
        os.makedirs(os.path.join(root, 'home'))
        with open(os.path.join(inst, 'config.json'), 'w') as f:
            json.dump(build_config(os.path.join(root, 'pc'), self.port, self.pg_port), f)
        return inst, server_env(root, self.lab, self.port, canary)

    def setup(self, canary=''):
        self.check()
        for p in (self.port, self.pg_port):
            if listeners(p):
                raise RuntimeError('port %d is taken by another process; not starting' % p)
        pristine = os.path.join(self.lab, 'pristine', 'db')
        if not os.path.isdir(pristine):
            self._make_pristine(pristine)
        inst, self.env = self._prepare_home(self.run_dir, canary)
        r = subprocess.run(['cp', '-cR', pristine, os.path.join(inst, 'db')], capture_output=True)
        if r.returncode:
            shutil.copytree(pristine, os.path.join(inst, 'db'), symlinks=True)

    def _make_pristine(self, dest):
        """Once per lab: start a server on an empty directory (it creates and migrates the database), stop it, keep
        the data directory."""
        root = os.path.join(self.lab, 'pristine', 'build-%d' % os.getpid())
        inst, env = self._prepare_home(root)
        try:
            self._start(env, os.path.join(root, 'server.log'), inst, timeout=180)
        finally:
            notes = self.stop_services()
            self.procs, self._server = [], None
        if notes:
            raise RuntimeError('building the pristine database: %s' % notes)
        os.rename(os.path.join(inst, 'db'), dest)

    def _start(self, env, log_path, inst, timeout=90):
        cwd = os.path.join(os.path.dirname(log_path), 'server-cwd')
        os.makedirs(cwd, exist_ok=True)
        entry = os.path.join(self.pkg, 'node_modules', '@paperclipai', 'server', 'dist', 'index.js')
        with open(log_path, 'a') as log:  # the server itself, not the CLI: no onboarding, no update check
            p = subprocess.Popen([self.node, entry], cwd=cwd, env=env, stdout=log, stderr=log,
                                 stdin=subprocess.DEVNULL, start_new_session=True)
        self._server = p
        self.procs.append({'name': 'server', 'pid': p.pid, 'pgid': p.pid})
        t = time.time()
        while time.time() - t < timeout:
            if p.poll() is not None:
                raise RuntimeError('server exited with %s, see %s' % (p.returncode, log_path))
            try:
                self.health = self.api('GET', '/health')
                break
            except (OSError, ValueError, RuntimeError):
                time.sleep(0.2)
        else:
            raise RuntimeError('timeout waiting for the server')
        with open(os.path.join(inst, 'db', 'postmaster.pid')) as f:
            pg = int(f.readline())
        self.procs.append({'name': 'postgres', 'pid': pg, 'pgid': os.getpgid(pg)})

    def start(self):
        inst = os.path.join(self.run_dir, 'pc', 'instances', 'default')
        self._start(self.env, os.path.join(self.run_dir, 'server.log'), inst)
        if self.health.get('commit') != COMMIT or self.health.get('version') != VERSION:
            raise RuntimeError('server reports %s %s, pinned %s %s' % (
                self.health.get('version'), self.health.get('commit'), VERSION, COMMIT))
        self.sample()

    def stop_services(self):
        """SIGTERM to the server pid (it stops its own Postgres); anything of ours still alive is then signalled by
        exact recorded pid."""
        self.watch.stop()  # no-op while the pristine database is built: the watch has not started
        notes = []
        for name in ('server', 'postgres'):
            for pr in [x for x in self.procs if x['name'] == name]:
                pid = pr['pid']
                for sig, wait in ((signal.SIGTERM, 20), (signal.SIGKILL, 5)):
                    mine = self._server is not None and pid == self._server.pid
                    if mine:
                        if self._server.poll() is not None:
                            break
                    elif not _alive(pid):
                        break
                    if sig == signal.SIGKILL:
                        notes.append('%s (pid %d) did not stop on SIGTERM; SIGKILL sent' % (name, pid))
                    try:
                        os.kill(pid, sig)
                    except ProcessLookupError:
                        break
                    t = time.time()
                    while time.time() - t < wait:
                        if mine:
                            if self._server.poll() is not None:
                                break
                        elif not _alive(pid):
                            break
                        time.sleep(0.1)
        return notes

    def sample(self):
        """Record the server's descendants and any non-loopback socket of theirs."""
        if self._server is None:
            return
        pids, todo = [], [self._server.pid]
        while todo:
            c = subprocess.run(['/usr/bin/pgrep', '-P', str(todo.pop())], capture_output=True, text=True).stdout.split()
            pids += c
            todo += c
        out = subprocess.run(['/bin/ps', '-o', 'pid=,pgid=,ppid=,command=', '-p', ','.join(pids)],
                             capture_output=True, text=True).stdout if pids else ''
        tree = descendants(out, self._server.pid)
        for pid, (pgid, cmd) in tree.items():
            self.seen.setdefault(pid, {'pgid': pgid, 'command': cmd})
        ids = ','.join(str(x) for x in [self._server.pid] + sorted(tree))
        r = subprocess.run(['lsof', '-nP', '-a', '-p', ids, '-i'], capture_output=True, text=True)
        self.remote_seen += [x for x in remote_endpoints(r.stdout) if x not in self.remote_seen]

    # ---- the API, as the local board ------------------------------------------------------------------------
    def api(self, method, path, body=None):
        req = urllib.request.Request('http://127.0.0.1:%d/api%s' % (self.port, path), method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={'content-type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise RuntimeError('%s %s: HTTP %d %s' % (method, path, e.code, e.read().decode(errors='replace')[:300]))

    def create_graph(self, fault, timeout_sec=None, detach=None, review=None):
        """`detach`: the node whose `fw` runs in its own session. `review`: None, or {'marker': text or None}."""
        co = self.api('POST', '/companies', {'name': 'toy'})
        self.company = co['id']
        for n in NODES:
            a = self.api('POST', '/companies/%s/agents' % self.company, {
                'name': 'worker-' + n, 'adapterType': 'process',
                'adapterConfig': agent_config(n, self.run_dir, self.workspace, fault, timeout_sec, detach=n == detach,
                                              finish_on_term=review is not None)})
            self.agents[n] = a['id']
        if review is not None:
            a = self.api('POST', '/companies/%s/agents' % self.company, {
                'name': 'reviewer', 'adapterType': 'process',
                'adapterConfig': reviewer_config(self.run_dir, self.workspace, review.get('marker'))})
            self.reviewer = a['id']
        t = time.time()  # a new agent is `preparing` for a moment
        while any(a.get('lifecycleState') != 'ready' for a in self.api('GET', '/companies/%s/agents' % self.company)):
            if time.time() - t > 30:
                raise RuntimeError('agents did not become ready')
            time.sleep(0.2)
        for n in NODES:
            blockers = [self.issues[d]['id'] for d in BLOCKERS[n]]
            body = {'title': 'node ' + n, 'description': 'produce out/%s.txt' % n, 'assigneeAgentId': self.agents[n],
                    'status': 'todo' if blockers else 'backlog'}  # A, B wait until C and D exist
            if blockers:
                body['blockedByIssueIds'] = blockers
            if review is not None:
                body['executionPolicy'] = review_policy(self.reviewer)
            self.issues[n] = self.api('POST', '/companies/%s/issues' % self.company, body)
        for n in NODES:
            if not BLOCKERS[n]:
                self.api('PATCH', '/issues/%s' % self.issues[n]['id'], {'status': 'todo'})

    def snapshot(self):
        issues = {n: self.api('GET', '/issues/%s' % i['id']) for n, i in self.issues.items()}
        all_runs = self.api('GET', '/companies/%s/heartbeat-runs' % self.company)
        runs = {n: [r for r in all_runs if r.get('agentId') == aid] for n, aid in self.agents.items()}
        rows = self.api('GET', '/companies/%s/issues' % self.company)
        mine = {i['id'] for i in self.issues.values()}
        if self.reviewer:
            runs['reviewer'] = [r for r in all_runs if r.get('agentId') == self.reviewer]
        return issues, runs, [i for i in rows if i['id'] not in mine]

    def append(self, rec):
        append_ledger(os.path.join(self.run_dir, 'ledger.jsonl'), rec)

    def restart_server(self, graceful=False):
        """Stop the server this run started (SIGKILL, or SIGTERM for its own shutdown) and start it on the same home."""
        old = self._server
        self.append({'event': 'coordinator_stop'})
        os.kill(old.pid, signal.SIGTERM if graceful else signal.SIGKILL)
        old.wait(timeout=90)
        self.start()
        self.append({'event': 'coordinator_restart'})

    def act(self, action, led, state):
        """The harness's part of a fault. Returns True once done. Actions: restart (kill the server while B holds or
        hangs), stop_worker (SIGSTOP B's worker), answer (answer the question card after `wait_s`)."""
        kind = action['kind']
        if kind in ('restart', 'stop_worker'):
            hit = [e for e in led if e.get('event') == action.get('on', 'hold') and e.get('node') == 'B']
            if not hit or time.time() - hit[0]['ts'] < 1:
                return False
            if kind == 'restart':
                self.restart_server(action.get('graceful', False))
                self.append({'event': 'fault_fired', 'node': 'B', 'attempt': 1,
                             'fault': 'server_stopped' if action.get('graceful') else 'server_killed'})
            else:
                pid = [e for e in led if e.get('event') == 'start' and e['node'] == 'B'][0]['pid']
                os.kill(pid, signal.SIGSTOP)
                self.append({'event': 'fault_fired', 'node': 'B', 'attempt': 1, 'fault': 'worker_stopped'})
            return True
        if kind == 'answer':
            asked = [e for e in led if e.get('event') == 'human_request']
            if not asked or time.time() - asked[0]['ts'] < action['wait_s']:
                return False
            issue = self.issues['B']['id']
            cards = self.api('GET', '/issues/%s/interactions' % issue)
            pending = [c for c in cards if c.get('status') == 'pending']
            if not pending:
                return False
            self.append({'event': 'human_answer', 'node': 'B', 'answer_id': action['answer_id']})
            self.api('POST', '/issues/%s/interactions/%s/respond' % (issue, pending[0]['id']), {
                'answers': [{'questionId': 'decision', 'optionIds': ['go']}],
                'summaryMarkdown': 'ANSWER:%s' % action['answer_id']})
            return True
        raise ValueError('unknown action %s' % kind)

    def drive(self, ledger_events, timeout=240, idle_limit=20.0, action=None, min_s=0):
        """Watch, and do the one action of the cell if it has one. Stop when all four are `done` and no run is active,
        or nothing changed for `idle_limit` seconds and Paperclip has no run queued, running or scheduled, or nothing at
        all changed for three idle limits; none of these before `min_s` seconds. Or `timeout`."""
        log = [{'t': time.time(), 'event': 'created', 'issues': {n: i.get('identifier') for n, i in self.issues.items()}}]
        t0 = last_change = last_sample = time.time()
        last, done_action = None, action is None
        flagged, last_flag, negative = set(), t0, {}
        self.watch.start()
        while time.time() - t0 < timeout:
            led = ledger_events()
            if not done_action and self.act(action, led, None):
                done_action = True
                last_change = time.time()
                log.append({'t': time.time(), 'event': 'action', 'action': action['kind']})
            issues, runs, others = self.snapshot()
            if time.time() - last_sample > 2:
                self.sample()
                last_sample = time.time()
            if time.time() - last_flag > faults.PC_FLAG_POLL_S:
                last_flag = time.time()
                self.note_flags(runs, flagged, led, negative)
            state = (tuple(issues[n]['status'] for n in NODES), len(led), len(others),
                     tuple(sorted((r['id'], r['status'], r.get('errorCode') or '') for rs in runs.values() for r in rs)))
            if state != last:
                last, last_change = state, time.time()
                log.append({'t': time.time(), 'event': 'state', 'issues': dict(zip(NODES, state[0])),
                            'ledger_lines': len(led), 'other_issues': len(others),
                            'runs': {n: ['%s%s' % (r['status'], '/' + r['errorCode'] if r.get('errorCode') else '')
                                         for r in rs] for n, rs in runs.items()}})
            done = all(s == 'done' for s in state[0])
            active = any(r['status'] in ACTIVE_RUNS for rs in runs.values() for r in rs)
            idle = time.time() - last_change
            if time.time() - t0 >= min_s and ((done and not active and idle > 3) or (not active and idle > idle_limit)
                                              or idle > 3 * idle_limit):
                log.append({'t': time.time(), 'event': 'stop', 'active_runs': active,
                            'reason': 'all_done' if done else 'idle_%.1fs' % idle})
                break
            time.sleep(0.5)
        else:
            log.append({'t': time.time(), 'event': 'timeout', 'timeout_s': timeout})
        return log

    def note_flags(self, runs, flagged, ledger=(), negative=None):
        """Ledger line `operator_flag` the first time the API shows each output-silence level, or `process_detached`,
        on a running run, with the time of the last sample that did not show it. `negative`: {(run, flag): time}."""
        negative = {} if negative is None else negative
        for n, rs in runs.items():
            for r in rs:
                if r.get('status') != 'running':
                    continue
                full = self.api('GET', '/heartbeat-runs/%s' % r['id'])
                s = full.get('outputSilence') or {}
                now = time.time()
                shown = [s['level']] if s.get('level') in ('suspicious', 'critical') else []
                if full.get('errorCode') == 'process_detached':
                    shown.append('process_detached')
                attempt = next((e['attempt'] for e in ledger if e.get('event') == 'start' and e.get('node') == n
                                and r.get('processPid') in (e.get('pid'), e.get('ppid'))), None)
                for flag in ('suspicious', 'process_detached'):
                    if flag not in shown:
                        negative[(r['id'], flag)] = now
                for flag in shown:
                    if (r['id'], flag) in flagged:
                        continue
                    flagged.add((r['id'], flag))
                    rec = {'event': 'operator_flag', 'node': n, 'flag': flag, 'ts': now}
                    if attempt is not None:
                        rec['attempt'] = attempt
                    if (r['id'], flag) in negative:
                        rec['last_negative_ts'] = negative[(r['id'], flag)]
                    if flag != 'process_detached':
                        rec['threshold_s'] = (s.get('suspicionThresholdMs' if flag == 'suspicious'
                                                    else 'criticalThresholdMs') or 0) / 1000
                    self.append(rec)

    def read_status(self):
        out = map_status(*self.snapshot())
        # what an operator sees on a run still recorded running: the output-silence watch's own reading
        seen = {}
        for n, rs in out['runs'].items():
            for r in rs:
                if r.get('status') == 'running' and r.get('id'):
                    full = self.api('GET', '/heartbeat-runs/%s' % r['id'])
                    seen[n] = {'outputSilence': full.get('outputSilence'), 'errorCode': full.get('errorCode'),
                               'error': full.get('error')}
        if seen:
            out['operator_view'] = seen
        return out
