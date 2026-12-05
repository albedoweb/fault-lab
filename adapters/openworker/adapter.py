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
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'fw'))
NODES = ['A', 'B', 'C', 'D']
PORT = int(os.environ.get('FAULT_LAB_OPENWORKER_FAKE_PORT', '18951'))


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


class OpenWorker:
    system = 'openworker'

    def __init__(self, run_dir, workspace):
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
        v['mode'] = 'team (lead + builder instances), scripted lead behind a fake Responses endpoint'
        v['state'] = 'sqlite, sandbox off'
        return v

    def actor(self, **kw):
        kw.setdefault('ts', time.time())
        with open(os.path.join(self.run_dir, 'actors.jsonl'), 'a') as f:
            f.write(json.dumps(kw) + '\n')

    # ---- services -------------------------------------------------------------------------------------------
    def start_services(self):
        r = subprocess.run(['lsof', '-nP', '-iTCP:%d' % PORT, '-sTCP:LISTEN'], capture_output=True, text=True)
        if r.stdout.strip():
            raise RuntimeError('port %d is taken by another process; not starting' % PORT)
        fe = dict(os.environ)
        fe.update(FAKE_LOG=os.path.join(self.run_dir, 'fake_endpoint.log'), FAKE_RUN_DIR=self.run_dir,
                  FAKE_WORKSPACE=self.workspace, FAKE_FW=os.path.join(HERE, '..', '..', 'fw', 'fw.py'),
                  FAKE_DEBUG_DIR=os.path.join(self.run_dir, 'debug'), FAKE_CELL=self.cell_path)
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

    def note_pids(self):
        for pr in self.procs:
            if pr['name'] == 'host' and _alive(pr['pid']):
                for c in _children_of(pr['pid']):
                    self.seen_pids.setdefault(c, 'descendant-of-host')

    def stop_services(self):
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
        p = self.start_host()
        t0 = time.time()
        last_sig, last_change = None, time.time()
        fl = os.path.join(self.run_dir, 'fake_endpoint.log')
        while time.time() - t0 < timeout:
            self.note_pids()
            if p.poll() is not None:
                log.append({'t': time.time(), 'event': 'host_exit', 'code': p.returncode})
                break
            sig = (len(ledger_events()), _lines(fl), _lines(os.path.join(self.host_out, 'events.jsonl')))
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
    causing = [x for x in act if x.get('action') in ('spawn', 'reject')]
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
