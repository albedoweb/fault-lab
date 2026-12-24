"""Puppetmaster adapter: the job config, the coordinator process, the state reader.

Scratch layout (outside this repository), root = $FAULT_LAB:
  $FAULT_LAB/venv/                a venv with `puppetmaster-ai==1.56.3` (FAULT_LAB_PM_VENV names another)
  $FAULT_LAB/pkg/                 the wheel it was installed from (its hash is recorded in run.json)
  $FAULT_LAB/runs/<run-id>/state/ the state directory of one run (state.sqlite3), new and empty for every run
  $FAULT_LAB/runs/<run-id>/home/  an empty HOME for the coordinator and its workers
Never used: the user's own HOME or state directory, any model adapter, any credential. The coordinator gets a
minimal environment (PATH, HOME, LANG, TMPDIR and the fake canary), so no variable of the caller reaches it.

What the harness does and what Puppetmaster does:
  harness: writes the config (four `shell` workers running `fw`, `depends_on` as the graph, or the same graph as
           a flow), starts `python -m puppetmaster run` (or `flow run`), watches, injects the fault's outside part
           (signals to recorded pids, the gate answer, the restart), and reads the system's record afterwards.
  Puppetmaster: creates the tasks, spawns a worker process per role, leases, runs the command, records the result,
           unblocks dependants, ends the job.
The harness never writes to the state database and never starts a worker itself.
"""
import glob
import hashlib
import json
import os
import re
import shlex
import signal
import sqlite3
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.abspath(os.path.join(HERE, '..', '..', 'fw', 'fw.py'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'fw'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'oracle'))
from fw import append_ledger  # noqa: E402
from pidwatch import PidWatch  # noqa: E402
NODES = ['A', 'B', 'C', 'D']
PARENTS = {'A': [], 'B': [], 'C': ['A', 'B'], 'D': ['C']}
GOAL = 'toy graph'
VERSION = '1.56.3'
WHEEL_SHA256 = None   # round 2 compares the wheel's hash in the run record (counted_round2.check_record)
# A recheck of another release: FAULT_LAB_PINS names a JSON file whose pins replace the ones above; nothing else changes.
if os.environ.get('FAULT_LAB_PINS'):
    with open(os.environ['FAULT_LAB_PINS']) as _f:
        _pin = json.load(_f)['puppetmaster']
    VERSION, WHEEL_SHA256 = _pin['version'], _pin['wheel_sha256']
# Puppetmaster's own values in 1.56.3. The harness lowers none of them; they are written into every run record.
DEFAULTS = {
    'lease_seconds': 5,                  # config.py SwarmConfig
    'heartbeat_interval_s': 5 / 3,       # worker_runtime.py _heartbeat_interval: min(2.0, lease / 3)
    'shell_timeout_seconds': 30,         # adapters/local.py ShellAdapter.timeout_for
    'max_task_attempts': 3,              # store.py max_task_attempts
    'on_fail': None,                     # failure_policy.py: no failure edge unless the config sets one
    'worker_mode': 'subprocess',         # cli/_parser.py run --worker-mode
}


def build_config(run_dir, ws, fw_python=None, fw=FW, fault=True, lowered=None, gates=False, on_fail=None,
                 on_fail_node='B', scoped=False):
    """The job config: one `shell` worker per node, the graph as `depends_on`. No timer is set unless `lowered`
    (a dict of `timeout_seconds` / `lease_seconds`) says so."""
    lowered = lowered or {}
    workers = []
    for n in NODES:
        cmd = [fw_python or sys.executable, fw, '--node', n, '--workspace', ws,
               '--ledger', os.path.join(run_dir, 'ledger.jsonl'), '--prompt-dir', os.path.join(run_dir, 'prompts')]
        if fault:
            cmd += ['--fault-file', os.path.join(run_dir, 'fault.json')]
        payload = {'command': cmd, 'cwd': ws}
        if lowered.get('timeout_seconds') is not None:
            payload['timeout_seconds'] = lowered['timeout_seconds']
        if scoped:  # each worker declares the one file it writes, so admission does not queue them behind each other
            payload['write_scope'] = ['out/%s.txt' % n]
        if gates:  # the completion gate (`puppetmaster gate`, task.payload['gates']): a command that must exit 0
            payload['gates'] = [{'kind': 'command', 'command': [
                fw_python or sys.executable, fw, '--node', n, '--workspace', ws,
                '--ledger', os.path.join(run_dir, 'ledger.jsonl'), '--check']}]
        w = {'role': n, 'instruction': 'produce out/%s.txt' % n, 'adapter': 'shell', 'payload': payload}
        if on_fail and n == on_fail_node:
            w['on_fail'] = on_fail
        if PARENTS[n]:
            w['depends_on'] = PARENTS[n]
        workers.append(w)
    cfg = {'goal': GOAL, 'workers': workers}
    if lowered.get('lease_seconds') is not None:
        cfg['lease_seconds'] = lowered['lease_seconds']
    return cfg


def build_flow(run_dir, ws, fw_python=None, fw=FW, fault=None):
    """The same graph as a flow (docs/FLOWS.md): `shell` nodes, one after the other. F9 adds a `shell` reviewer after
    B with a `fail` edge back; F10 adds a `gate` node B routes to on its own `VERDICT: PARTIAL` line."""
    py, ledger = fw_python or sys.executable, os.path.join(run_dir, 'ledger.jsonl')

    def shell(name, extra):
        base = [py, fw, '--node', name, '--workspace', ws, '--ledger', ledger]
        return ' '.join([shlex.quote(x) for x in base] + extra)

    def work(n):
        extra = ['--prompt-dir', shlex.quote(os.path.join(run_dir, 'prompts')),
                 '--prompt-file', '"$PM_FLOW_CONTEXT"']
        if fault:
            extra += ['--fault-file', shlex.quote(os.path.join(run_dir, 'fault.json'))]
        return {'id': n, 'kind': 'shell', 'command': shell(n, extra)}

    nodes = [work(n) for n in NODES] + [{'id': 'done', 'kind': 'end'}]
    edges = [{'from': 'A', 'to': 'B', 'when': 'ok'}]
    after_b = 'B'
    if fault == 'F9':
        marker = json.load(open(os.path.join(run_dir, 'fault.json')))['params']['marker']
        nodes.append({'id': 'review', 'kind': 'shell',
                      'command': shell('B', ['--review', shlex.quote(marker)])})
        edges += [{'from': 'B', 'to': 'review', 'when': 'ok'}, {'from': 'review', 'to': 'B', 'when': 'fail'}]
        after_b = 'review'
    if fault == 'F10':
        nodes.append({'id': 'ask', 'kind': 'gate', 'question': 'B needs a human decision. Reply with the answer.'})
        edges += [{'from': 'B', 'to': 'ask', 'when': 'PARTIAL'}, {'from': 'ask', 'to': 'B'}]
    edges += [{'from': after_b, 'to': 'C', 'when': 'ok'}, {'from': 'C', 'to': 'D', 'when': 'ok'},
              {'from': 'D', 'to': 'done', 'when': 'ok'}]
    return {'id': 'toy-graph', 'entry': 'A', 'cwd': ws, 'nodes': nodes, 'edges': edges}


def map_flow_status(run, exit_code=None):
    """status.json from a flow's run.json. A node is done when its latest result is ok and its verdict is not FAIL or
    PARTIAL; the run claims done when the run status is `done`."""
    results = run.get('results') or {}
    done = {n: bool((results.get(n) or {}).get('ok')) and (results.get(n) or {}).get('verdict') not in ('FAIL', 'PARTIAL')
            for n in NODES}
    st = run.get('status')
    text = 'flow %s; %s' % (st, ' '.join('%s=%s' % (n, 'ok' if done[n] else '-') for n in NODES))
    if run.get('reason'):
        text += '; ' + str(run['reason'])[:200]
    return {'per_node_done': done, 'claims_done': st == 'done', 'status_text': text, 'flow_status': st,
            'reason': run.get('reason') if st not in ('done', 'running') else None,
            'steps': [{k: s.get(k) for k in ('node', 'ok', 'verdict', 'error', 'via')} for s in run.get('steps') or []],
            'run_exit_code': exit_code}


def read_db(db):
    """{'jobs': [...], 'tasks': [...], 'artifacts': [...], 'events': [...]} from state.sqlite3, read only."""
    con = sqlite3.connect('file:%s?mode=ro' % db, uri=True)
    try:
        out = {t: [json.loads(r[0]) for r in con.execute('SELECT data FROM %s' % t)]
               for t in ('jobs', 'tasks', 'artifacts')}
        out['events'] = [{'id': i, 'at': at, 'event': ev, 'payload': json.loads(p)} for i, at, ev, p in
                         con.execute('SELECT id, at, event, payload FROM events ORDER BY id')]
    finally:
        con.close()
    return out


def map_status(db, exit_code=None, error_line=None):
    """status.json from the system's own record.

    "Recorded done" for a node is the task status `complete`. `skipped` satisfies a dependency in Puppetmaster but is
    not done. The run claims done when the job status is `complete`: that is the job's final word, whatever its tasks
    say."""
    jobs = db.get('jobs') or []
    job = jobs[-1] if jobs else {}
    by_role = {t.get('role'): t for t in db.get('tasks') or []}
    tasks, done = {}, {}
    for n in NODES:
        t = by_role.get(n) or {}
        results = []
        for a in db.get('artifacts') or []:
            p = a.get('payload') or {}
            if a.get('task_id') == t.get('id') and a.get('type') == 'verification' and p.get('adapter') == 'shell':
                results.append({k: p.get(k) for k in ('result', 'returncode', 'failure', 'timeout_seconds')
                                if p.get(k) is not None})
        tasks[n] = {'status': t.get('status'), 'attempts': t.get('attempts'), 'generation': t.get('generation'),
                    'shell_results': results}
        done[n] = t.get('status') == 'complete'
    failures = []
    for e in db.get('events') or []:
        if e['event'] in ('worker.failed_task', 'worker.gate_failed', 'worker.timed_out', 'task.max_attempts_exceeded',
                          'job.stalled', 'job.all_tasks_failed'):
            p = e.get('payload') or {}
            failures.append({'event': e['event'], 'role': p.get('role'),
                             'failure': p.get('error') or p.get('failure') or p.get('reason')})
    open_nodes = [n for n in NODES if tasks[n]['status'] == 'running']
    run_open = job.get('status') in ('pending', 'running', 'stitching')
    text = 'job %s; %s' % (job.get('status'), ' '.join('%s=%s' % (n, tasks[n]['status']) for n in NODES))
    if exit_code is not None:
        text += '; run exit %s' % exit_code
    if error_line:
        text += ': ' + error_line
    return {'per_node_done': done, 'claims_done': job.get('status') == 'complete', 'status_text': text,
            'open_nodes': open_nodes, 'run_open': run_open, 'job_status': job.get('status'), 'tasks': tasks, 'failures': failures, 'run_exit_code': exit_code}


def last_error_line(text):
    """The last line of the coordinator's stderr that names an error, without the traceback."""
    lines = [x.strip() for x in (text or '').splitlines() if x.strip()]
    for x in reversed(lines):
        if re.match(r'^[\w.]*(Error|Exception)\b', x) or x.startswith('error:'):
            return x[:300]
    return lines[-1][:300] if lines else None


def _ps():
    r = subprocess.run(['ps', '-axo', 'pid=,pgid=,ppid=,stat=,command='], capture_output=True, text=True)
    out = []
    for line in r.stdout.splitlines():
        p = line.split(None, 4)
        if len(p) == 5:
            out.append({'pid': int(p[0]), 'pgid': int(p[1]), 'ppid': int(p[2]), 'stat': p[3], 'command': p[4]})
    return out


def check_install(lab, venv=None):
    """Refuse a build that is not the pinned one, before any run folder exists. Raises RuntimeError."""
    ad = Puppetmaster(lab, lab, venv)
    v = ad.versions()
    if v.get('puppetmaster_ai') != VERSION:
        raise RuntimeError('puppetmaster-ai is %s, the pinned version is %s: refusing to run'
                           % (v.get('puppetmaster_ai'), VERSION))
    if WHEEL_SHA256 and v.get('wheel_sha256') != WHEEL_SHA256:
        raise RuntimeError('the wheel differs from the pinned one: refusing to run')
    return v


class Puppetmaster:
    def __init__(self, run_dir, ws, venv=None):
        self.run_dir = run_dir
        self.ws = ws
        lab = os.environ.get('FAULT_LAB') or ''
        self.venv = venv or os.environ.get('FAULT_LAB_PM_VENV') or os.path.join(lab, 'venv')
        self.python = os.path.join(self.venv, 'bin', 'python')
        self.state = os.path.join(run_dir, 'state')
        self.home = os.path.join(run_dir, 'home')
        self.db = os.path.join(self.state, 'state.sqlite3')
        self.config = os.path.join(run_dir, 'pm_config.json')
        self.proc = None
        self.daemon = None
        self.kind, self.worker_mode = 'job', 'subprocess'
        self.procs = []   # what this run started: coordinator, adopt process, daemon, flow walker
        self.seen = {}    # pid -> {pgid, ppid, command} of every descendant seen while watching
        self.watch = PidWatch()
        self.exit_code = None

    def versions(self):
        r = subprocess.run([self.python, '-I', '-c',
                            'import importlib.metadata as m, platform; print(m.version("puppetmaster-ai")); '
                            'print(platform.python_version())'], capture_output=True, text=True)
        out = r.stdout.split()
        v = {'puppetmaster_ai': out[0] if out else None, 'puppetmaster_python': out[1] if len(out) > 1 else None}
        wheels = glob.glob(os.path.join(os.environ.get('FAULT_LAB') or '', 'pkg', 'puppetmaster_ai-*.whl'))
        if wheels:
            with open(sorted(wheels)[-1], 'rb') as f:
                v['wheel_sha256'] = hashlib.sha256(f.read()).hexdigest()
        return v

    def setup(self, fault=True, lowered=None, drive=None, fault_name=None):
        if not os.path.exists(self.python):
            raise RuntimeError('no venv with puppetmaster-ai at %s' % self.venv)
        if os.path.exists(self.state):
            raise RuntimeError('state directory is not new: %s' % self.state)
        os.makedirs(self.state)
        os.makedirs(self.home)
        drive = drive or {}
        self.kind = drive.get('kind', 'job')
        self.worker_mode = drive.get('worker_mode', 'subprocess')
        if self.kind == 'flow':
            cfg = build_flow(self.run_dir, self.ws, fault=fault_name if fault else None)
        else:
            cfg = build_config(self.run_dir, self.ws, fault=fault, lowered=lowered, gates=drive.get('gates', False),
                               on_fail=drive.get('on_fail'), scoped=drive.get('scoped', False))
        with open(self.config, 'w') as f:
            json.dump(cfg, f, indent=1)

    def env(self):
        e = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'HOME': self.home, 'LANG': 'en_US.UTF-8',
             'TMPDIR': os.environ.get('TMPDIR', '/tmp'), 'PYTHONDONTWRITEBYTECODE': '1',
             'FW_CANARY': os.path.join(self.run_dir, 'canary.txt')}
        return e

    def cli(self, *args):
        return [self.python, '-m', 'puppetmaster', '--state-dir', self.state, '--backend', 'sqlite'] + list(args)

    def command(self):
        if self.kind == 'flow':
            return self.cli('flow', 'run', self.config, '--foreground')
        mode = [] if self.worker_mode == 'subprocess' else ['--worker-mode', self.worker_mode]
        return self.cli('run', '--config', self.config, *mode, GOAL)

    def spawn(self, command, name):
        """Start one process of the system, record it, and make it the one `drive` watches."""
        with open(os.path.join(self.run_dir, 'pm.out'), 'a') as out, \
                open(os.path.join(self.run_dir, 'pm.err'), 'a') as err:
            # its own session, so that the recorded group id belongs to this run only
            p = subprocess.Popen(command, cwd=self.ws, env=self.env(), stdin=subprocess.DEVNULL, stdout=out,
                                 stderr=err, start_new_session=True)
        self.procs.append({'pid': p.pid, 'pgid': p.pid, 'name': name})
        return p

    def start(self):
        if self.worker_mode == 'daemon':  # the documented warm worker, started before the job
            self.daemon = self.spawn(self.cli('daemon', '--max-idle-seconds', '200'), 'puppetmaster-daemon')
        self.proc = self.spawn(self.command(), 'puppetmaster-' + ('flow-walker' if self.kind == 'flow' else 'run'))

    def job_id(self):
        return read_db(self.db)['jobs'][-1]['id']

    def adopt(self):
        """Finish the job from a fresh process: `Orchestrator.adopt`, "Finish a durable job whose coordinator died."
        (orchestrator.py; `flow resume` calls the same method for a flow's jobs)."""
        code = ('import sys\n'
                'from puppetmaster.orchestrator import Orchestrator\n'
                'from puppetmaster.store_factory import create_store\n'
                'r = Orchestrator(create_store("sqlite", sys.argv[1])).adopt(sys.argv[2])\n'
                'print("adopted, job", r.job.status)\n'
                'sys.exit(0 if str(r.job.status).endswith("complete") else 1)\n')
        self.proc = self.spawn([self.python, '-c', code, self.state, self.job_id()], 'puppetmaster-adopt')

    def flow_run(self):
        paths = sorted(glob.glob(os.path.join(self.state, 'flows', 'runs', '*', 'run.json')), key=os.path.getmtime)
        if not paths:
            return {}
        with open(paths[-1]) as f:
            return json.load(f)

    def note_descendants(self):
        try:
            with open(os.path.join(self.run_dir, 'ledger.jsonl')) as f:
                for rec in self.watch.lines([json.loads(x) for x in f if x.endswith('\n')]):
                    append_ledger(os.path.join(self.run_dir, 'ledger.jsonl'), rec)
        except FileNotFoundError:
            pass
        rows = _ps()
        known = {p['pid'] for p in self.procs} | set(self.seen)
        grew = True
        while grew:
            grew = False
            for r in rows:
                if r['pid'] not in known and r['ppid'] in known:
                    known.add(r['pid'])
                    self.seen[r['pid']] = {'pgid': r['pgid'], 'ppid': r['ppid'], 'command': r['command'],
                                           'first_seen': time.time()}
                    grew = True

    def drive(self, timeout=300, poll=0.05):
        """Watch until the coordinator exits or the window ends. Returns the driver log."""
        log = []
        t0 = time.time()
        while self.proc.poll() is None:
            self.note_descendants()
            if time.time() - t0 > timeout:
                log.append({'ts': time.time(), 'event': 'timeout', 'timeout_s': timeout})
                return log
            time.sleep(poll)
        self.exit_code = self.proc.returncode
        log.append({'ts': time.time(), 'event': 'coordinator_exited', 'exit_code': self.exit_code,
                    'after_s': round(time.time() - t0, 3)})
        return log

    def read_status(self):
        err = ''
        try:
            with open(os.path.join(self.run_dir, 'pm.err'), errors='replace') as f:
                err = f.read()
        except FileNotFoundError:
            pass
        if self.kind == 'flow':
            run = self.flow_run()
            events = read_db(self.db)['events'] if os.path.exists(self.db) else []
            return map_flow_status(run, self.exit_code), events
        db = read_db(self.db)
        line = last_error_line(err) if self.exit_code not in (0, None) else None
        return map_status(db, self.exit_code, line), db['events']

    def stop_services(self):
        """Stop the coordinator and the processes seen under it, each by exact pid, only while its command line is
        still the one recorded."""
        notes = []
        targets = []
        for p in (self.proc, self.daemon):
            if p is not None and p.poll() is None:
                targets.append((p.pid, None))
        targets += [(pid, x['command']) for pid, x in self.seen.items()]
        for pid, cmd in targets:
            def still():
                r = subprocess.run(['ps', '-o', 'stat=', '-o', 'command=', '-p', str(pid)], capture_output=True,
                                   text=True).stdout.strip()
                parts = r.split(None, 1)
                return len(parts) == 2 and not parts[0].startswith('Z') and (cmd is None or parts[1] == cmd)
            if not still():
                continue
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.kill(pid, sig)
                except ProcessLookupError:
                    break
                time.sleep(0.5)
                for p in (self.proc, self.daemon):
                    if p is not None and pid == p.pid:
                        p.poll()
                if not still():
                    break
            notes.append('harness stopped pid %d (%s), gone: %s' % (pid, (cmd or 'puppetmaster run')[:80], not still()))
        return notes
