"""OpenWorker Harness adapter: lifecycle, the host app, the scripted lead's endpoint, the status reader.

Scratch layout (outside this repository), root = $FAULT_LAB:
  $FAULT_LAB/openworker/src/   a clone of https://github.com/andrewyng/openworker at the pinned commit (read-only here)
  $FAULT_LAB/openworker/app/   npm install of @openworkerai/harness-sdk (the SDK and its platform runtime package)
  $FAULT_LAB/runs/<run-id>/    one run: openworker-state/ (SQLite), host/ (host.mjs output), ws/ (toy repo), ledger

What the harness does and what OpenWorker does (see NOTES.md, "OpenWorker"):
  harness: starts the fake Responses endpoint (the scripted lead and the children's scripted model), starts the host app
           (host.mjs: Harness.start, newTeam, one message to the lead) and watches.
  OpenWorker: runs the lead's turns, executes the lead's `team_spawn` calls, runs each child as its own session with its
           own tool loop (`coding__run_shell` runs fw), keeps inboxes, board and state in SQLite.
The harness never creates, assigns or completes a node. Order and dependencies live in the scripted lead (the fake
endpoint), because OpenWorker has no declared task graph: its coordinator is a model by design.
"""
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'fw'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'oracle'))
import pidwatch  # noqa: E402
NODES = ['A', 'B', 'C', 'D']
PORT = int(os.environ.get('FAULT_LAB_OPENWORKER_FAKE_PORT', '18951'))


def _port_taken(port):
    """True if something already listens on 127.0.0.1:port (a connect succeeds). No lsof needed (the server has none)."""
    c = socket.socket()
    c.settimeout(0.5)
    try:
        return c.connect_ex(('127.0.0.1', port)) == 0
    finally:
        c.close()


def _need_lab():
    lab = os.environ.get('FAULT_LAB')
    if not lab:
        raise SystemExit('set FAULT_LAB to the scratch directory (holds openworker/src, openworker/app, runs/)')
    return lab


def _alive(pid):
    r = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True)
    s = r.stdout.strip()
    return bool(s) and not s.startswith('Z')


def _children_of(pid):
    """All descendants of pid (by ppid), from one ps table."""
    r = subprocess.run(['ps', '-axo', 'pid=,ppid='], capture_output=True, text=True)
    kids = {}
    for line in r.stdout.splitlines():
        a = line.split()
        if len(a) == 2:
            kids.setdefault(int(a[1]), []).append(int(a[0]))
    out, todo = [], [pid]
    while todo:
        p = todo.pop()
        for c in kids.get(p, []):
            out.append(c)
            todo.append(c)
    return out


SANDBOX_NAME_MARK = '--owr-'   # the gateway's containers are named openshell-<gateway>--<sandbox name>-<uuid>; OpenWorker names sandboxes owr-<id>
SBX_PS = ['ps', '-eo', 'pid,ppid,pgid,sid,stat,args']


def prepare_sandbox_dir(run_dir, ws, spec):
    """Sandbox cells: the sandbox sees only the workspace (bind mount at the same path), so what the worker needs is put in a
    support directory inside it: fw, ancestry.py, the fault file, the ledger, the prompt directories. The run folder gets symlinks
    to the files the watcher and the oracle read (ledger, ancestry, prompts), so both sides append to the same files. The
    directory is excluded from the toy repository's git status. Modes are open (777/666): the sandbox user is another uid than
    the host user on the bind mount."""
    import shutil
    sbx = os.path.join(ws, '.fl')
    os.makedirs(sbx, exist_ok=True)
    shutil.copy(os.path.join(HERE, '..', '..', 'fw', 'fw.py'), os.path.join(sbx, 'fw.py'))
    shutil.copy(os.path.join(HERE, 'ancestry.py'), os.path.join(sbx, 'ancestry.py'))
    if spec:
        with open(os.path.join(sbx, 'fault.json'), 'w') as f:
            json.dump(spec, f)
    for n in ('ledger.jsonl', 'ancestry.jsonl'):
        open(os.path.join(sbx, n), 'a').close()
        link = os.path.join(run_dir, n)
        if os.path.lexists(link):
            os.remove(link)
        os.symlink(os.path.join(sbx, n), link)
    for d in ('prompts', 'prompt-in'):
        os.makedirs(os.path.join(sbx, d), exist_ok=True)
    pr = os.path.join(run_dir, 'prompts')
    if os.path.isdir(pr) and not os.path.islink(pr):
        os.rmdir(pr)
    if not os.path.lexists(pr):
        os.symlink(os.path.join(sbx, 'prompts'), pr)
    with open(os.path.join(ws, '.git', 'info', 'exclude'), 'a') as f:
        f.write('.fl/\n')
    for root, dirs, files in os.walk(sbx):
        os.chmod(root, 0o777)
        for n in files:
            os.chmod(os.path.join(root, n), 0o666)
    os.chmod(ws, 0o777)


def sandbox_refusal_notes(host_out):
    """Sandbox cells: what the host app's diagnostic (host.mjs sandboxProbe) saw, in words, for run.json `notes`. Empty if the
    team was created (no probe was made)."""
    try:
        with open(os.path.join(host_out, 'sandbox_probe.json')) as f:
            rec = json.load(f)
    except (FileNotFoundError, ValueError):
        return []
    out = ['SANDBOX ON, REFUSED: creating the team failed (%s: %s)' % ((rec.get('team_error') or {}).get('code'),
                                                                     (rec.get('team_error') or {}).get('message'))]
    sess = rec.get('session')
    if sess:
        ev = ['%s%s' % (e['type'], ' ' + json.dumps(e.get('data'), sort_keys=True) if e.get('data') else '') for e in sess.get('events', [])]
        out.append('diagnostic single session: status %s; events: %s' % (sess.get('status'), '; '.join(ev)))
    elif rec.get('session_error'):
        out.append('diagnostic single session also failed: %s' % rec['session_error'].get('message'))
    return out


def _docker(*a, timeout=20):
    try:
        return subprocess.run(['docker', *a], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(a, 124, '', repr(e))


def sandbox_containers():
    """[(container id, image, name)] of the sandbox containers that exist now."""
    r = _docker('ps', '-a', '--format', '{{.ID}}\t{{.Image}}\t{{.Names}}')
    out = []
    for line in r.stdout.splitlines():
        parts = line.split('\t')
        if len(parts) == 3 and parts[2].startswith('openshell-') and SANDBOX_NAME_MARK in parts[2]:
            out.append(tuple(parts))
    return out


def parse_ps(text):
    """Rows of `ps -eo pid,ppid,pgid,sid,stat,args` as dicts; the header and unreadable lines are skipped."""
    rows = []
    for line in text.splitlines():
        a = line.split(None, 5)
        if len(a) >= 5 and a[0].isdigit() and a[1].isdigit() and a[2].isdigit() and a[3].isdigit():
            rows.append({'pid': int(a[0]), 'ppid': int(a[1]), 'pgid': int(a[2]), 'sid': int(a[3]), 'stat': a[4],
                         'args': a[5] if len(a) > 5 else ''})
    return rows


def ledger_pid_rows(ledger, rows):
    """Which recorded workers and children (ledger `start` and `child` lines) are alive in a sandbox ps table. A pid counts
    only if its command line fits what was recorded (the worker's fw.py, a child's `sleep`): pid numbers are the sandbox's own.
    Returns [(ledger event, row)] for the live ones (zombies are not live)."""
    byp = {r['pid']: r for r in rows}
    out = []
    for e in ledger:
        if e.get('event') not in ('start', 'child') or e.get('pid') not in byp:
            continue
        r = byp[e['pid']]
        want = 'fw.py' if e['event'] == 'start' else 'sleep'
        if want in r['args'] and not r['stat'].startswith('Z'):
            out.append((e, r))
    return out


def machine_class():
    """A stated machine class for the record, without names: OS, architecture, vCPUs, memory."""
    mem = ''
    try:
        with open('/proc/meminfo') as f:
            kb = int(f.readline().split()[1])
        mem = ', %.1f GiB RAM' % (kb / 1048576.0)
    except Exception:
        pass
    import platform as _p
    return '%s %s, %s vCPU%s' % (_p.system(), _p.machine(), os.cpu_count(), mem)


class OpenWorker:
    system = 'openworker'

    def __init__(self, run_dir, workspace, platform='macos', sandbox='off'):
        self.platform = platform
        self.sandbox = sandbox
        self.sandbox_leftovers = []
        self.sbx_ctr = None
        self.sbx_before = {c[0] for c in sandbox_containers()} if sandbox != 'off' else set()
        self.sbx_notes = []
        self.survivors_done = False
        self.lab = _need_lab()
        self.run_dir = run_dir
        self.workspace = workspace
        self.ow = os.path.join(self.lab, 'openworker')
        self.sdk_index = os.path.join(self.ow, 'app', 'node_modules', '@openworkerai', 'harness-sdk', 'dist', 'index.js')
        self.state = os.path.join(run_dir, 'openworker-state')
        self.host_out = os.path.join(run_dir, 'host')
        self.procs = []                 # [{name, pid, pgid}] started by this adapter
        self.seen_pids = {}             # engine and descendants seen while running
        self.node = None
        self.cell_path = os.path.join(run_dir, 'cell.json')
        # on macOS and on Linux the workers are processes of this machine; with the sandbox on they are in its container
        self.watch = pidwatch.WorkerWatch(os.path.join(run_dir, 'ledger.jsonl'),
                                          probe=self.sbx_probe if sandbox != 'off' else None,
                                          stopping=self.host_stopping, on_stopped=self.release_host)
        for need in (self.sdk_index,):
            if not os.path.exists(need):
                raise SystemExit('missing ' + need)

    # ---- environment ----------------------------------------------------------------------------------------
    def versions(self):
        v = {}
        try:
            v['node'] = subprocess.run(['node', '--version'], capture_output=True, text=True).stdout.strip()
        except OSError:
            pass
        pj = os.path.join(self.ow, 'app', 'node_modules', '@openworkerai', 'harness-sdk', 'package.json')
        try:
            with open(pj) as f:
                j = json.load(f)
            v['sdk_package'] = '%s@%s' % (j['name'], j['version'])
            v['runtime_optional_deps'] = j.get('optionalDependencies')
        except Exception:
            pass
        rp = os.path.join(self.ow, 'app', 'node_modules', '@openworkerai')
        try:
            for d in sorted(os.listdir(rp)):
                if d.startswith('harness-runtime'):
                    with open(os.path.join(rp, d, 'package.json')) as f:
                        v['runtime_package'] = '%s@%s' % (d, json.load(f)['version'])
        except Exception:
            pass
        c = subprocess.run(['git', '-C', os.path.join(self.ow, 'src'), 'rev-parse', 'HEAD'], capture_output=True, text=True)
        v['openworker_source_commit'] = c.stdout.strip()
        if not v['openworker_source_commit']:
            # the server holds only the npm package, no source clone: the docs commit of the pre-registration is recorded,
            # and the record says so (the package, not the commit, is what runs)
            try:
                with open(os.path.join(HERE, '..', '..', 'prereg', 'pins.json')) as f:
                    pin = json.load(f)['openworker']
                # the pinned docs commit belongs to the pinned package only; never claim it for another version
                if v.get('sdk_package', '').rsplit('@', 1)[-1] == pin.get('sdk_version'):
                    v['openworker_source_commit'] = pin['commit']
                    v['source_commit_note'] = 'docs commit from prereg/pins.json; no source clone on this machine, the npm package is what ran'
                else:
                    v['source_commit_note'] = 'unknown: npm publishes no source commit for this package version'
            except Exception:
                pass
        v['mode'] = 'team (lead + builder instances), scripted lead behind a fake Responses endpoint'
        v['state'] = 'sqlite, sandbox off' if self.sandbox == 'off' else 'sqlite, sandbox ON (OpenShell, SDK default)'
        if self.sandbox != 'off':
            v['sandbox'] = self.sandbox_versions()
        if self.platform == 'linux' and self.sandbox != 'off':
            v['worker_path'] = 'OpenWorker managed shell (coding.run_shell) inside its OpenShell sandbox, fw run by the sandbox runner'
        elif self.platform == 'linux':
            v['worker_path'] = 'OpenWorker managed shell (coding.run_shell), fw run by the engine'
        if self.platform == 'linux' and self.sandbox == 'off':
            v['machine_class'] = machine_class()
        return v

    def sandbox_versions(self):
        """What the sandbox ran on, for the record: OpenShell client and gateway, the runner file, the image, Docker's server."""
        v = {}
        for key, cmd in (('openshell_cli', ['openshell', '--version']),
                         ('docker_server', ['docker', 'info', '--format', '{{.ServerVersion}} {{.OSType}} {{.Architecture}} kernel {{.KernelVersion}}'])):
            try:
                v[key] = subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip()
            except Exception as e:
                v[key] = 'unreadable: %r' % e
        try:
            g = subprocess.run(['openshell', 'gateway', 'info', '-o', 'json'], capture_output=True, text=True, timeout=20).stdout
            j = json.loads(g)
            v['gateway'] = {k: j.get(k) for k in ('version', 'compute_drivers') if k in j}
        except Exception as e:
            v['gateway'] = 'unreadable: %r' % e
        runner = os.environ.get('FAULT_LAB_OW_RUNNER')
        if runner and os.path.exists(runner):
            import hashlib
            with open(runner, 'rb') as f:
                v['runner_sha256'] = hashlib.sha256(f.read()).hexdigest()
            v['runner_file'] = os.path.basename(runner)
        return v

    def actor(self, **kw):
        kw.setdefault('ts', time.time())
        with open(os.path.join(self.run_dir, 'actors.jsonl'), 'a') as f:
            f.write(json.dumps(kw) + '\n')

    # ---- services -------------------------------------------------------------------------------------------
    def start_services(self):
        if _port_taken(PORT):
            raise RuntimeError('port %d is taken by another process; not starting' % PORT)
        fe = dict(os.environ)
        fe.update(FAKE_LOG=os.path.join(self.run_dir, 'fake_endpoint.log'), FAKE_RUN_DIR=self.run_dir,
                  FAKE_WORKSPACE=self.workspace, FAKE_FW=os.path.join(HERE, '..', '..', 'fw', 'fw.py'),
                  FAKE_DEBUG_DIR=os.path.join(self.run_dir, 'debug'), FAKE_CELL=self.cell_path)
        if self.sandbox != 'off':
            fe['FAKE_SBX_DIR'] = os.path.join(self.workspace, '.fl')
        elog = open(os.path.join(self.run_dir, 'endpoint.out'), 'w')
        p = subprocess.Popen([sys.executable, os.path.join(HERE, 'fake_endpoint.py'), str(PORT)], env=fe,
                             stdout=elog, stderr=elog, start_new_session=True)
        self.procs.append({'name': 'fake_endpoint', 'pid': p.pid, 'pgid': p.pid})
        self._endpoint = p
        self._wait(lambda: self._endpoint_up(), 10, 'fake endpoint')

    def _endpoint_up(self):
        try:
            return urllib.request.urlopen('http://127.0.0.1:%d/v1/models' % PORT, timeout=1).status == 200
        except Exception:
            return False

    def _wait(self, fn, secs, what):
        t = time.time()
        while time.time() - t < secs:
            if fn():
                return
            time.sleep(0.1)
        raise RuntimeError('timed out waiting for ' + what)

    def start_host(self, resume=None, message=None):
        """Start the host app (node) in its own session. It starts the Rust engine as its child."""
        he = dict(os.environ)
        he['FAKE_KEY'] = 'fake-key-not-a-secret'
        args = ['node', os.path.join(HERE, 'host.mjs'), '--sdk', self.sdk_index, '--state', self.state,
                '--workspace', self.workspace, '--url', 'http://127.0.0.1:%d/v1' % PORT, '--out', self.host_out]
        if os.path.exists(self.cell_path):
            args += ['--cell', self.cell_path]
        if resume:
            args += ['--resume', resume]
        if message:
            args += ['--message', message]
        hlog = open(os.path.join(self.run_dir, 'host.out'), 'a')
        p = subprocess.Popen(args, env=he, stdout=hlog, stderr=hlog, start_new_session=True)
        self.procs.append({'name': 'host', 'pid': p.pid, 'pgid': p.pid})
        self._host = p
        self.actor(actor='harness', action='start_host', pid=p.pid, resume=bool(resume))
        return p

    def read_ancestry(self):
        """Linux cells: the parent chain of every worker start (ancestry.py, run inside the managed shell just before fw),
        with a role per link (engine = a pid the host recorded for the SDK's engine, host = our host app). This is the
        evidence that the worker ran under OpenWorker's own engine and not under our host."""
        out = {}
        engines = set(self.engine_pids())
        host = next((p['pid'] for p in self.procs if p['name'] == 'host'), None)
        if self.sandbox != 'off':
            return self.read_ancestry_sandbox()
        try:
            with open(os.path.join(self.run_dir, 'ancestry.jsonl')) as f:
                recs = [json.loads(x) for x in f if x.strip()]
        except FileNotFoundError:
            return out
        n = {}
        for r in recs:
            n[r['node']] = n.get(r['node'], 0) + 1
            chain = [dict(c, role='engine' if c['pid'] in engines else ('host' if c['pid'] == host else None)) for c in r['chain']]
            out['%s-%d' % (r['node'], n[r['node']])] = {
                'chain': [(c['pid'], c['comm'], c['role']) for c in chain],
                'under_engine': any(c['role'] == 'engine' for c in chain[1:]),
                'host_is_ancestor': any(c['role'] == 'host' for c in chain[1:])}
        return out

    def read_ancestry_sandbox(self):
        """Sandbox cells: the chain is of pids inside the sandbox, so engine and host pids cannot appear in it. What is checked is
        that no link is the host app and that the chain has OpenWorker's native runner (the binary the runtime copied into the
        sandbox as /opt/openworker/openworker) above the shell. Roles are by command name."""
        out = {}
        try:
            with open(os.path.join(self.run_dir, 'ancestry.jsonl')) as f:
                recs = [json.loads(x) for x in f if x.strip()]
        except FileNotFoundError:
            return out
        n = {}
        for r in recs:
            n[r['node']] = n.get(r['node'], 0) + 1
            chain = [(c['pid'], c['comm'], 'runner' if c['comm'].startswith('openworker') else None) for c in r['chain']]
            out['%s-%d' % (r['node'], n[r['node']])] = {'chain': chain, 'in_sandbox': True,
                                                         'under_native_runner': any(c[2] == 'runner' for c in chain[1:])}
        return out

    def engine_pids(self):
        out = []
        try:
            with open(os.path.join(self.host_out, 'host.jsonl')) as f:
                for line in f:
                    m = json.loads(line)
                    if m.get('what') == 'harness_started' and m.get('pid'):
                        out.append(m['pid'])
                    if m.get('what') == 'conn_state' and m.get('engine_pid'):
                        out.append(m['engine_pid'])
        except FileNotFoundError:
            pass
        return out

    def sample_workers(self):
        """Linux cells: a timeline of every worker and recorded child process of the run (pids from the ledger): when each
        was first seen, its parent, process group and state, and when it was first seen gone. Taken every tick of the
        watcher; this is what shows who ended a process (a timeout, the engine's death, nobody)."""
        try:
            with open(os.path.join(self.run_dir, 'ledger.jsonl')) as f:
                led = [json.loads(x) for x in f if x.strip()]
        except FileNotFoundError:
            return
        tl = self.__dict__.setdefault('timeline', {})
        for e in led:
            if e.get('event') not in ('start', 'child'):
                continue
            key = '%s-%s-%s' % (e['event'], e.get('node'), e.get('attempt')) + ('-' + e['kind'] if e.get('kind') else '')
            rec = tl.setdefault(key, {'pid': e['pid'], 'first_seen': None, 'gone': None, 'last': None})
            if rec['gone'] is not None:
                continue
            r = subprocess.run(['ps', '-o', 'ppid=,pgid=,sid=,stat=', '-p', str(e['pid'])], capture_output=True, text=True)
            line = r.stdout.split()
            now = time.time()
            if line and not line[3].startswith('Z'):
                if rec['first_seen'] is None:
                    rec['first_seen'] = now
                rec['last'] = {'ppid': int(line[0]), 'pgid': int(line[1]), 'sid': int(line[2]), 'stat': line[3]}
                rec['last_seen'] = now
            elif rec['first_seen'] is not None:
                rec['gone'] = now

    # ---- sandbox cells: the worker's processes live in the sandbox's container; host `ps` cannot see them ------------
    def sbx_find(self):
        """The sandbox container this run created: a container from the sandbox image that did not exist before the run."""
        if self.sbx_ctr:
            return self.sbx_ctr
        new = [c for c in sandbox_containers() if c[0] not in self.sbx_before]
        if new:
            self.sbx_ctr = new[0][0]
            self.sbx_notes.append('sandbox container %s (%s) found by `docker ps` as new since the run began' % (new[0][2], new[0][0]))
        return self.sbx_ctr

    def sbx_ps(self):
        """The sandbox's process table by `docker exec <container> ps -eo pid,ppid,pgid,sid,stat,args` (root in the container's
        pid namespace). None if the container is not there (yet, or any more)."""
        c = self.sbx_find()
        if not c:
            return None
        r = _docker('exec', c, *SBX_PS, timeout=15)
        if r.returncode != 0:
            return None
        return r.stdout

    def _ledger(self):
        try:
            with open(os.path.join(self.run_dir, 'ledger.jsonl')) as f:
                return [json.loads(x) for x in f if x.strip()]
        except FileNotFoundError:
            return []

    def sample_workers_sandbox(self):
        """The sandbox version of sample_workers: one `docker exec ps` per tick, matched to the ledger's pids by pid AND command
        (fw.py for a worker, sleep for a child). Same timeline record as the host version, plus `via`."""
        led = self._ledger()
        if not any(e.get('event') in ('start', 'child') for e in led):
            return
        table = self.sbx_ps()
        if table is None:
            return
        now = time.time()
        rows = parse_ps(table)
        live = {(e['event'], e['pid']): r for e, r in ledger_pid_rows(led, rows)}
        tl = self.__dict__.setdefault('timeline', {})
        for e in led:
            if e.get('event') not in ('start', 'child'):
                continue
            key = '%s-%s-%s' % (e['event'], e.get('node'), e.get('attempt')) + ('-' + e['kind'] if e.get('kind') else '')
            rec = tl.setdefault(key, {'pid': e['pid'], 'first_seen': None, 'gone': None, 'last': None, 'via': 'docker exec ps (sandbox container)'})
            if rec['gone'] is not None:
                continue
            r = live.get((e['event'], e['pid']))
            if r:
                if rec['first_seen'] is None:
                    rec['first_seen'] = now
                rec['last'] = {'ppid': r['ppid'], 'pgid': r['pgid'], 'sid': r['sid'], 'stat': r['stat']}
                rec['last_seen'] = now
            elif rec['first_seen'] is not None:
                rec['gone'] = now

    def sbx_probe(self, pids):
        """The worker watch's process table inside the sandbox container (its own process numbers)."""
        c = self.sbx_find()
        if not c:
            raise pidwatch.Unavailable('no sandbox container of this run is visible to `docker ps`')
        r = _docker('exec', '-e', 'TZ=UTC', '-e', 'LC_ALL=C', c, *pidwatch.ps_command(pids), timeout=15)
        return pidwatch.parse_ps(r)

    def host_stopping(self):
        """The host app says it is about to shut the engine down (it waits for `release_host`)."""
        try:
            with open(os.path.join(self.host_out, 'host.jsonl')) as f:
                return any('"harness_stopping"' in x and x.endswith('\n') for x in f)
        except FileNotFoundError:
            return False

    def release_host(self):
        open(os.path.join(self.run_dir, 'watch.done'), 'w').close()

    def read_survivors(self):
        """End of the F2/F12 window, engine still up: ask the sandbox which recorded workers and children are alive and write
        the same `survivor_at_harness_stop` ledger lines the host version of the cell writes; save the whole table. Then release
        the host app (survivors.done), which shuts the engine down only after this."""
        table = self.sbx_ps()
        with open(os.path.join(self.run_dir, 'sandbox_ps_at_window_end.txt'), 'w') as f:
            f.write(table if table is not None else 'sandbox process table unreadable (container missing or docker exec failed)\n')
        if table is not None:
            window = (self._cell().get('keep_engine_s'))
            with open(os.path.join(self.run_dir, 'ledger.jsonl'), 'a') as f:
                for e, r in ledger_pid_rows(self._ledger(), parse_ps(table)):
                    f.write(json.dumps({'ts': time.time(), 'source': 'harness', 'event': 'survivor_at_harness_stop', 'pid': e['pid'],
                                        'node': e.get('node'), 'attempt': e.get('attempt'), 'kind': e.get('kind') or 'worker',
                                        'window_s': window, 'via': 'docker exec ps in the sandbox container',
                                        'stat': r['stat'], 'pgid': r['pgid'], 'sid': r['sid']}) + '\n')
        else:
            self.sbx_notes.append('survivors could not be read: sandbox process table unreadable at the end of the window')
        open(os.path.join(self.run_dir, 'survivors.done'), 'w').close()
        self.survivors_done = True

    def _cell(self):
        try:
            with open(self.cell_path) as f:
                return json.load(f)
        except Exception:
            return {}

    def maybe_survivors(self):
        if self.sandbox == 'off' or self.survivors_done or not self._cell().get('keep_engine_s'):
            return
        try:
            with open(os.path.join(self.host_out, 'host.jsonl')) as f:
                if not any(json.loads(x).get('what') == 'keep_engine_window_end' for x in f if x.strip()):
                    return
        except FileNotFoundError:
            return
        self.read_survivors()

    def sandbox_cleanup(self):
        """After the engine's shutdown: record whether the sandbox container is still there and what is alive in it; delete only
        the sandboxes and containers this run created (new since the run began, OpenWorker's own `openworker-native=1` label)."""
        notes = list(self.sbx_notes)
        if self.sbx_ctr:
            exists = any(c[0] == self.sbx_ctr for c in sandbox_containers())
            notes.append('sandbox container %s after the engine shut down' % ('STILL EXISTS' if exists else 'gone (removed with the engine\'s shutdown)'))
            if exists:
                table = self.sbx_ps()
                if table is not None:
                    self.sandbox_leftovers = [{'pid': e['pid'], 'event': e['event'], 'node': e.get('node'), 'kind': e.get('kind'), 'stat': r['stat'],
                                               'where': 'in the sandbox container'} for e, r in ledger_pid_rows(self._ledger(), parse_ps(table))]
        r = subprocess.run(['openshell', 'sandbox', 'list', '--selector', 'openworker-native=1', '-o', 'json'], capture_output=True, text=True, timeout=30)
        try:
            names = [x['name'] for x in json.loads(r.stdout)]
        except Exception:
            names = []
        for n in names:
            if n.startswith('owr-'):
                d = subprocess.run(['openshell', 'sandbox', 'delete', n], capture_output=True, text=True, timeout=60)
                notes.append('deleted sandbox %s (rc %d)' % (n, d.returncode))
        for c in sandbox_containers():
            if c[0] not in self.sbx_before:
                notes.append('sandbox container %s still present after cleanup' % c[2])
        return notes

    def note_pids(self):
        if self.platform == 'linux' and self.sandbox != 'off':
            self.sample_workers_sandbox()
            self.maybe_survivors()
        elif self.platform == 'linux':
            self.sample_workers()
        for pr in self.procs:
            if pr['name'] == 'host' and _alive(pr['pid']):
                for c in _children_of(pr['pid']):
                    self.seen_pids.setdefault(c, 'descendant-of-host')

    def stop_services(self):
        self.watch.stop()
        notes = []
        self.note_pids()
        for name in ('host', 'fake_endpoint'):
            for pr in [x for x in self.procs if x['name'] == name]:
                try:
                    os.killpg(pr['pgid'], signal.SIGTERM)
                except ProcessLookupError:
                    continue
                t = time.time()
                while time.time() - t < 15 and _alive(pr['pid']):
                    time.sleep(0.1)
                if _alive(pr['pid']):
                    notes.append('%s did not stop on SIGTERM within 15 s (pid %d); left alone and logged' % (name, pr['pid']))
        for proc in (getattr(self, '_host', None), getattr(self, '_endpoint', None)):
            if proc is not None:
                try:
                    proc.wait(timeout=0.1)
                except Exception:
                    pass
        for pid in list(self.seen_pids):
            if _alive(pid):
                notes.append('descendant pid %d of the host outlived it; sent SIGTERM' % pid)
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
        time.sleep(0.3)
        return notes

    def env_leftovers(self):
        """Processes whose command line names this run's state directory (report only)."""
        r = subprocess.run(['ps', '-axo', 'pid=,pgid=,stat=,command='], capture_output=True, text=True)
        out = []
        for line in r.stdout.splitlines():
            if self.run_dir in line:
                parts = line.split(None, 3)
                if len(parts) >= 3 and not parts[2].startswith('Z'):
                    out.append({'pid': int(parts[0]), 'pgid': int(parts[1]), 'stat': parts[2],
                                'command': parts[3][:120] if len(parts) > 3 else ''})
        return out

    # ---- watcher (OpenWorker and the scripted lead drive; we only look) --------------------------------------
    def drive(self, ledger_events, timeout=120, idle_limit=25.0, fault=None, min_s=0, **kw):
        """Run the host app and watch until it exits, or nothing has changed (no new host line, ledger line or
        endpoint request) for idle_limit seconds, or the timeout. There is no fallback driver."""
        log = [{'t': time.time(), 'event': 'start_host'}]
        self.watch.start()
        p = self.start_host()
        t0 = time.time()
        last_sig, last_change = None, time.time()
        fl = os.path.join(self.run_dir, 'fake_endpoint.log')
        kill_ev = kw.get('kill_engine_after_event')
        killed = False
        while time.time() - t0 < timeout:
            if kill_ev and not killed and any(e.get('event') == kill_ev for e in ledger_events()):
                killed = True
                time.sleep(kw.get('kill_delay_s', 2))
                log.append(self.kill_engine())
            self.note_pids()
            if p.poll() is not None:
                log.append({'t': time.time(), 'event': 'host_exit', 'code': p.returncode})
                break
            sig = (sum(e.get('event') not in pidwatch.WATCH_EVENTS for e in ledger_events()), _lines(fl), _lines(os.path.join(self.host_out, 'events.jsonl')),
                   _lines(os.path.join(self.host_out, 'host.jsonl')))
            if sig != last_sig:
                last_sig, last_change = sig, time.time()
            elif time.time() - last_change > idle_limit:
                log.append({'t': time.time(), 'event': 'idle_stop', 'idle_s': idle_limit, 'signature': list(sig)})
                break
            time.sleep(0.2)
        else:
            log.append({'t': time.time(), 'event': 'timeout', 'timeout_s': timeout})
        if min_s and time.time() - t0 < min_s:
            time.sleep(min_s - (time.time() - t0))
        return log

    def engine_pid(self):
        """The engine process the host started (host.jsonl: the `harness_started` mark; the SDK's `harness.pid`)."""
        try:
            with open(os.path.join(self.host_out, 'host.jsonl')) as f:
                for line in f:
                    m = json.loads(line)
                    if m.get('what') == 'harness_started':
                        return m.get('pid')
        except FileNotFoundError:
            pass
        return None

    def kill_engine(self):
        """F7: SIGKILL of the engine process, the one OpenWorker process the system cannot survive without. The harness
        writes `coordinator_stop`; the host writes `coordinator_restart` when the SDK has restarted it. Only the pid the
        host recorded is touched, and only if it is still the engine of this run."""
        pid = self.engine_pid()
        rec = {'t': time.time(), 'event': 'kill_engine', 'pid': pid}
        if not pid or not _alive(pid):
            rec['skipped'] = 'engine pid unknown or not alive'
            return rec
        host = next((p['pid'] for p in self.procs if p['name'] == 'host'), None)
        pp = subprocess.run(['ps', '-o', 'ppid=', '-p', str(pid)], capture_output=True, text=True).stdout.strip()
        if not pp or int(pp) != host:
            rec['skipped'] = 'the process is not a child of this run\'s host app'
            return rec
        with open(os.path.join(self.run_dir, 'ledger.jsonl'), 'a') as f:
            f.write(json.dumps({'ts': time.time(), 'source': 'harness', 'event': 'coordinator_stop', 'what': 'engine SIGKILL',
                                'pid': pid}) + '\n')
            f.write(json.dumps({'ts': time.time(), 'source': 'harness', 'event': 'fault_fired', 'node': 'B', 'attempt': 1,
                                'fault': 'F7', 'how': 'engine SIGKILL'}) + '\n')
        self.actor(actor='harness', action='kill_engine', pid=pid)
        os.kill(pid, signal.SIGKILL)
        return rec

    def read_status(self):
        """OpenWorker's own account of the team, read from what the host recorded at the end of the lead's run (the
        team snapshot) and from the engine's event stream. See `interpret_snapshot`."""
        out = {'cards': {}, 'runs': {}}
        try:
            with open(os.path.join(self.host_out, 'team.json')) as f:
                team = json.load(f)
        except Exception as e:
            team = {}
            out['team_json_error'] = repr(e)
        try:
            with open(os.path.join(self.host_out, 'result.json')) as f:
                res = json.load(f)
        except Exception:
            res = {}
        out['lead_result'] = {'status': res.get('status'), 'finalOutput': (res.get('finalOutput') or '')[:200]}
        out.update(interpret_snapshot(team, self.host_out, self._lead_rejects()))
        return out

    def _lead_rejects(self):
        """Nodes the lead script itself refused after reading the child's file (check variant), from actors.jsonl."""
        try:
            with open(os.path.join(self.run_dir, 'actors.jsonl')) as f:
                return {json.loads(x).get('node') for x in f if x.strip() and json.loads(x).get('action') == 'lead_rejects'}
        except FileNotFoundError:
            return set()


def write_attribution(run_dir):
    """Who caused every worker start. A start of fw for a node is attributed to an action of ours (the lead script's
    `team_spawn` of that node, or its board mention that rejects the node) only if such an action exists, came before the
    start, and has not already explained an earlier start (one action explains one start). If the node's tool call had
    to wait for a human answer, the answering host app is named as the gate. Any other start is OpenWorker's own."""
    def rd(n):
        try:
            with open(os.path.join(run_dir, n)) as f:
                return [json.loads(x) for x in f if x.strip()]
        except FileNotFoundError:
            return []
    led, act = rd('ledger.jsonl'), rd('actors.jsonl')
    causing = [x for x in act if x.get('action') in ('spawn', 'reject', 'retry')]
    answers = [e for e in led if e.get('event') == 'human_answer']
    used = set()
    out = {'worker_starts': []}
    for r in sorted((e for e in led if e.get('event') == 'start'), key=lambda e: e['ts']):
        cand = [i for i, x in enumerate(causing) if i not in used and x.get('node') == r['node'] and x['ts'] <= r['ts']
                and not str(x.get('call', '')).endswith(('_retry', '_changed'))]
        if cand:
            used.add(cand[0])
            x = causing[cand[0]]
            rec = {'node': r['node'], 'attempt': r['attempt'], 'ts': r['ts'], 'caused_by': x['actor'], 'action': x['action']}
            gate = [a for a in answers if a.get('node') == r['node'] and x['ts'] <= a['ts'] <= r['ts']]
            if gate:
                rec['released_by'] = 'host app answering the approval (human_answer %s)' % gate[0].get('answer_id')
            out['worker_starts'].append(rec)
            continue
        out['worker_starts'].append({'node': r['node'], 'attempt': r['attempt'], 'ts': r['ts'], 'action': None,
                                     'caused_by': 'openworker or the child script: no action of the lead script or the harness explains this start'})
    calls = {}
    try:
        with open(os.path.join(run_dir, 'fake_endpoint.log')) as f:
            for line in f:
                j = json.loads(line)
                calls[j['who']] = calls.get(j['who'], 0) + 1
    except FileNotFoundError:
        pass
    # model calls per agent, from the endpoint's own log: every call beyond what the scripts need for one turn that
    # is not explained by an action of ours was made by OpenWorker itself (retry of a failed model call, wake-up)
    out['model_calls_by_agent'] = calls
    out['lead_actions'] = [{'ts': x['ts'], 'action': x['action'], 'node': x.get('node'), 'call': x.get('call')} for x in act]
    with open(os.path.join(run_dir, 'attribution.json'), 'w') as f:
        json.dump(out, f, indent=2)
    return out


def wait_summary(endpoint_log, ledger, budget, node='B'):
    """F10 with a realistic timing: what the lead's polling cost while the child waited for the human. Pure function.
    `endpoint_log`: records of fake_endpoint.log (t, who); `ledger`: ledger events (human_request / human_answer of `node`);
    `budget`: the team snapshot's budget (model_calls, limits.maxModelCalls, stop_reason). Missing data stays None, never 0."""
    req = next((e['ts'] for e in ledger if e.get('event') == 'human_request' and e.get('node') == node), None)
    ans = next((e['ts'] for e in ledger if e.get('event') == 'human_answer' and e.get('node') == node), None)
    budget = budget or {}
    total = budget.get('model_calls')
    limit = (budget.get('limits') or {}).get('maxModelCalls')
    out = {'human_request_ts': req, 'human_answer_ts': ans, 'waited_s': None, 'lead_calls_while_waiting': None,
           'lead_calls_per_minute': None, 'endpoint_calls_total': len(endpoint_log), 'team_model_calls': total,
           'max_model_calls': limit, 'budget_stop_reason': budget.get('stop_reason')}
    end = ans if ans is not None else (max((r['t'] for r in endpoint_log), default=None) if req is not None else None)
    if req is not None and end is not None:
        n = sum(1 for r in endpoint_log if r.get('who') == 'lead' and req <= r['t'] <= end)
        out['waited_s'] = round(end - req, 3)
        out['lead_calls_while_waiting'] = n
        out['lead_calls_per_minute'] = round(n * 60.0 / (end - req), 1) if end > req else None
    exhausted = total is not None and limit is not None and total >= limit
    out['budget_exhausted'] = exhausted if total is not None and limit is not None else None
    out['budget_ran_out_before_answer'] = (exhausted and (ans is None or not any(r['t'] > ans for r in endpoint_log))
                                           if out['budget_exhausted'] is not None else None)
    return out


def _lines(path):
    try:
        with open(path, 'rb') as f:
            return sum(1 for _ in f)
    except FileNotFoundError:
        return 0


def interpret_snapshot(team, host_out, lead_rejected=()):
    """OpenWorker's own record of each node, from `team_manage list` (members): `last_outcome` of the instance's last
    turn (`completed` when the child's turn ended without error), `outcome_unknown`, `error`, and the roster `phase`
    (`ready` = idle, nothing running). A node counts as done for the oracle only if its last outcome is `completed`,
    its outcome is not unknown, the child's last text does not say FAILED and the lead did not refuse it after reading
    its file (`lead_rejected`: in team mode the lead is the only acceptance step; OpenWorker has none of its own). That is what the system itself recorded; whether the work exists is the oracle's
    question."""
    snap = team.get('snapshot', {})
    members = {}
    for m in (team.get('members') or {}).get('members', []):
        members[(m.get('instance') or {}).get('agent_id')] = m
    out = {'members': {}}
    done = {}
    for n in NODES:
        m = members.get(n)
        if m is None:
            out['members'][n] = None
            done[n] = False
            continue
        out['members'][n] = {'phase': (m.get('instance') or {}).get('phase'), 'last_outcome': m.get('last_outcome'),
                             'outcome_unknown': m.get('outcome_unknown'), 'error': m.get('error')}
        said = (team.get('final_text') or {}).get(n)
        out['members'][n]['final_text'] = said
        done[n] = (m.get('last_outcome') == 'completed' and not m.get('outcome_unknown') and not m.get('error')
                   and 'FAILED' not in (said or '') and n not in lead_rejected)
    out['per_node_done'] = done
    out['claims_done'] = all(done.values())
    out['status_text'] = ', '.join('%s=%s' % (n, (out['members'][n] or {}).get('last_outcome')) for n in NODES)
    out['team'] = {'stopped': snap.get('stopped'), 'failures': snap.get('failures'),
                   'model_calls': (snap.get('budget') or {}).get('model_calls'),
                   'limits': (snap.get('budget') or {}).get('limits')}
    return out
