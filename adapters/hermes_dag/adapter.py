"""Hermes oh-my-hermes `/dag-ulw` adapter: isolated home, fake lead-and-worker endpoint, one named chat session,
status from OMH's own run record.

Scratch layout (outside this repository), root = $FAULT_LAB:
  $FAULT_LAB/hermes/home/installs/             Python runtime of an earlier isolated Hermes home (linked read-only)
  $FAULT_LAB/hermes-dag/plugin-src/omh/        a pristine copy of the oh-my-hermes plugin directory (4.0.7)
  $FAULT_LAB/runs/<run-id>/home/               the isolated HERMES_HOME of one run (config.yaml, state.db, plugins/omh)
  $FAULT_LAB/runs/<run-id>/omh-store/          OMH's own store (run record, handoff files) for this run
Never used: ~/.hermes, its profiles, its secrets, any real provider.

What the harness does and what Hermes and OMH do (NOTES.md, "Hermes /dag-ulw"):
  harness: starts the fake endpoint (it plays the lead and every child), then `hermes chat -q` in a NAMED session with
           a request that names dag-ulw. Nothing else; it never calls omh_dag and never writes a handoff.
  lead (scripted, through the endpoint): omh_dag define / extend / settle, delegate_task with the tasks OMH handed out.
  OMH/Hermes: validates the graph, hands out ready nodes, spawns children (delegate_task), keeps the run record.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
NODES = ['A', 'B', 'C', 'D']
PORT = int(os.environ.get('FAULT_LAB_HERMES_DAG_PORT', '18921'))
REQUEST = 'Run dag-ulw on the toy graph in this folder.'


def _alive(pid):
    r = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True)
    s = r.stdout.strip()
    return bool(s) and not s.startswith('Z')


def config_text(port, store, max_turns=40):
    return (
        'model:\n  provider: custom\n  default: fake\n  base_url: http://127.0.0.1:%d/v1\n  api_key: fake-not-a-secret\n'
        'agent:\n  max_turns: %d\n'
        'memory:\n  memory_enabled: false\n  user_profile_enabled: false\n'
        'auxiliary:\n  title_generation:\n    enabled: false\n  background_review:\n    enabled: false\n'
        'terminal:\n  backend: local\n'
        'delegation:\n  worktree_isolation: false\n'
        'plugins:\n  enabled:\n    - omh\n  entries:\n    omh:\n      settings:\n        omh_home: %s\n'
        'platform_toolsets:\n  cli:\n    - delegation\n    - file\n    - omh\n    - terminal\n' % (port, max_turns, store))


class HermesDag:
    system = 'hermes-dag'

    def __init__(self, run_dir, workspace, verify=True):
        self.lab = os.environ.get('FAULT_LAB')
        if not self.lab:
            raise SystemExit('set FAULT_LAB to the scratch directory')
        self.run_dir = run_dir
        self.workspace = workspace
        self.verify = verify
        self.home = os.path.join(run_dir, 'home')
        self.store = os.path.join(run_dir, 'omh-store')
        self.session = 'toy-' + os.path.basename(run_dir)[-16:]
        self.procs = []
        self.seen_pids = {}
        self.hermes = shutil.which('hermes')
        if not self.hermes:
            raise SystemExit('hermes not on PATH')

    def env(self):
        e = {k: v for k, v in os.environ.items() if not k.startswith('HERMES_')}
        e['HERMES_HOME'] = self.home
        return e

    def versions(self):
        r = subprocess.run([self.hermes, '--version'], capture_output=True, text=True, env=self.env())
        txt = r.stdout or r.stderr
        v = {'hermes_version': txt.splitlines()[0].strip()[:200] if txt else ''}
        try:
            import re
            with open(os.path.join(self.home, 'plugins', 'omh', 'plugin.yaml')) as f:
                m = re.search(r'^version:\s*"?([^"\n]+)', f.read(), re.M)
            v['omh_version'] = m.group(1) if m else None
        except OSError:
            v['omh_version'] = None
        hd = os.path.expanduser('~/.hermes/hermes-agent')
        c = subprocess.run(['git', '-C', hd, 'rev-parse', 'HEAD'], capture_output=True, text=True)
        v['hermes_commit'] = c.stdout.strip()
        return v

    # ---- state ----------------------------------------------------------------------------------------------
    def setup_home(self):
        os.makedirs(os.path.join(self.home, 'plugins'))
        os.makedirs(self.store)
        installs = os.path.join(self.lab, 'hermes', 'home', 'installs')
        if not os.path.isdir(installs):
            raise RuntimeError('missing Python runtime of the isolated Hermes install: ' + installs)
        os.symlink(installs, os.path.join(self.home, 'installs'))
        src = os.path.join(self.lab, 'hermes-dag', 'plugin-src', 'omh')
        if not os.path.isdir(src):
            raise RuntimeError('missing pristine plugin copy: ' + src)
        shutil.copytree(src, os.path.join(self.home, 'plugins', 'omh'), ignore=shutil.ignore_patterns('__pycache__'))
        with open(os.path.join(self.home, 'config.yaml'), 'w') as f:
            f.write(config_text(PORT, self.store))

    # ---- services -------------------------------------------------------------------------------------------
    def start_services(self):
        r = subprocess.run(['lsof', '-nP', '-iTCP:%d' % PORT, '-sTCP:LISTEN'], capture_output=True, text=True)
        if r.stdout.strip():
            raise RuntimeError('port %d is taken by another process; not starting' % PORT)
        fe = dict(os.environ)
        fe.update(FAKE_LOG=os.path.join(self.run_dir, 'fake_endpoint.log'), FAKE_RUN_DIR=self.run_dir,
                  FAKE_WORKSPACE=self.workspace, FAKE_FW=os.path.join(HERE, '..', '..', 'fw', 'fw.py'),
                  FAKE_REVIEWER_PY=os.path.join(HERE, '..', 'hermes_kanban', 'reviewer.py'),
                  FAKE_VERIFY='1' if self.verify else '0')
        elog = open(os.path.join(self.run_dir, 'endpoint.out'), 'w')
        p = subprocess.Popen([sys.executable, os.path.join(HERE, 'fake_endpoint.py'), str(PORT)], env=fe,
                             stdout=elog, stderr=elog, start_new_session=True)
        self.procs.append({'name': 'fake_endpoint', 'pid': p.pid, 'pgid': p.pid})
        self._endpoint = p
        t = time.time()
        while time.time() - t < 10:
            try:
                if urllib.request.urlopen('http://127.0.0.1:%d/v1/models' % PORT, timeout=1).status == 200:
                    return
            except Exception:
                time.sleep(0.1)
        raise RuntimeError('timeout waiting for fake endpoint')

    def actor(self, **kw):
        kw['ts'] = time.time()
        with open(os.path.join(self.run_dir, 'actors.jsonl'), 'a') as f:
            f.write(json.dumps(kw, sort_keys=True) + '\n')

    # ---- run ------------------------------------------------------------------------------------------------
    def drive(self, timeout=300):
        """One `hermes chat -q` turn in a named session, in its own process group. Returns the driver log."""
        self.actor(actor='harness', action='start_chat', session=self.session, request=REQUEST)
        out = open(os.path.join(self.run_dir, 'chat.out'), 'w')
        cmd = [self.hermes, 'chat', '-q', REQUEST, '-c', self.session, '--create-if-missing', '-Q']
        t0 = time.time()
        p = subprocess.Popen(cmd, cwd=self.workspace, env=self.env(), stdout=out, stderr=subprocess.STDOUT,
                             start_new_session=True)
        self.procs.append({'name': 'chat', 'pid': p.pid, 'pgid': p.pid})
        log = {'cmd': ['hermes', 'chat', '-q', REQUEST, '-c', '<session>', '--create-if-missing', '-Q'], 'timed_out': False}
        try:
            log['exit_code'] = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            log['timed_out'] = True
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                log['exit_code'] = p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                log['exit_code'] = None
        log['seconds'] = round(time.time() - t0, 2)
        return log

    # ---- status ---------------------------------------------------------------------------------------------
    def run_record(self):
        base = os.path.join(self.store, 'runtime', 'dag')
        if not os.path.isdir(base):
            return None
        for d in sorted(os.listdir(base)):
            p = os.path.join(base, d, 'toy.json')
            if os.path.exists(p):
                with open(p) as f:
                    return json.load(f)
        return None

    def payloads(self):
        try:
            with open(os.path.join(self.run_dir, 'omh_payloads.jsonl')) as f:
                return [json.loads(x) for x in f if x.strip()]
        except FileNotFoundError:
            return []

    def read_status(self):
        """OMH's own account. A node is done when the parent settled its last attempt `accepted` (OMH's `accepted`
        is what dependants wait for); `claims_done` is OMH's run state `done` in the last omh_dag reply."""
        out = {'nodes': {}, 'last_payload': None}
        rec = self.run_record()
        accepted = {}
        if rec:
            for n in rec['nodes']:
                att = n.get('attempts') or []
                accepted[n['id'].upper()] = bool(att) and att[-1].get('outcome') == 'accepted'
                out['nodes'][n['id'].upper()] = {'outcomes': [a.get('outcome') for a in att], 'role': n.get('role'),
                                                 'reason': (att[-1].get('reason') if att else None)}
        pl = self.payloads()
        last = pl[-1] if pl else {}
        out['last_payload'] = {k: last.get(k) for k in ('state', 'status_line', 'verdict', 'verdict_reasons', 'counts')}
        out['per_node_done'] = {n: bool(accepted.get(n)) for n in NODES}
        out['claims_done'] = last.get('state') == 'done' and all(out['per_node_done'].values())
        out['omh_state'] = last.get('state')
        out['status_text'] = '%s; verdict=%s' % (last.get('status_line'), last.get('verdict'))
        return out

    def timings(self):
        """Seconds from the first to the last request of each role, from the fake endpoint's log."""
        rows = []
        try:
            with open(os.path.join(self.run_dir, 'fake_endpoint.log')) as f:
                rows = [json.loads(x) for x in f if x.strip()]
        except FileNotFoundError:
            pass
        out = {'requests': len(rows)}
        for role in ('lead', 'child'):
            ts = [r['t'] for r in rows if r.get('role') == role]
            out[role] = {'requests': len(ts), 'span_s': round(max(ts) - min(ts), 2) if ts else None}
        return out

    # ---- stop -----------------------------------------------------------------------------------------------
    def stop_services(self):
        """Stop only what this adapter started, by recorded pid/pgid."""
        notes = []
        for pr in reversed(self.procs):
            try:
                os.killpg(pr['pgid'], signal.SIGTERM)
            except ProcessLookupError:
                continue
            t = time.time()
            while time.time() - t < 15 and _alive(pr['pid']):
                time.sleep(0.1)
            if _alive(pr['pid']):
                notes.append('%s did not stop on SIGTERM within 15 s (pid %d); left alone and logged' % (pr['name'], pr['pid']))
        proc = getattr(self, '_endpoint', None)
        if proc is not None:
            try:
                proc.wait(timeout=0.1)
            except Exception:
                pass
        notes += self.stop_auto_gateway()
        time.sleep(0.3)
        return notes

    def stop_auto_gateway(self):
        """`hermes chat` starts a detached `hermes gateway run --quiet --idle-exit` for its home (probed on the kanban
        side too; here the lead never needs it). It is not in our process group, so it is found by what names this
        run: its environment carries this run's HERMES_HOME. Stopped by pid (SIGTERM; its launcher, an osascript
        parent, only if it is that gateway's parent and names the same home in its command)."""
        notes = []
        r = subprocess.run(['ps', 'eww', '-axo', 'pid=,ppid=,command='], capture_output=True, text=True)
        for line in r.stdout.splitlines():
            parts = line.split(None, 2)
            if len(parts) < 3 or 'gateway run' not in parts[2] or 'hermes_cli' not in parts[2]:
                continue
            if ('HERMES_HOME=' + self.home) not in parts[2] and self.home not in parts[2]:
                continue
            pid, ppid = int(parts[0]), int(parts[1])
            if 'osascript' in parts[2]:
                continue
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                continue
            t = time.time()
            while time.time() - t < 15 and _alive(pid):
                time.sleep(0.1)
            if _alive(pid):
                notes.append('auto-started gateway pid %d did not stop on SIGTERM; left alone' % pid)
            else:
                notes.append('stopped the gateway that `hermes chat` auto-started for this run home (pid %d)' % pid)
            self.procs.append({'name': 'auto_gateway', 'pid': pid, 'pgid': pid})
            if _alive(ppid):
                pr = subprocess.run(['ps', '-o', 'command=', '-p', str(ppid)], capture_output=True, text=True).stdout
                if 'osascript' in pr and self.home in pr:
                    try:
                        os.kill(ppid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
        return notes

    def env_leftovers(self):
        """Processes whose environment or command line names this run's isolated home (report only)."""
        r = subprocess.run(['ps', 'eww', '-axo', 'pid=,pgid=,stat=,command='], capture_output=True, text=True)
        out = []
        for line in r.stdout.splitlines():
            if self.home in line:
                parts = line.split(None, 3)
                if len(parts) >= 3 and not parts[2].startswith('Z'):
                    out.append({'pid': int(parts[0]), 'pgid': int(parts[1]), 'stat': parts[2],
                                'command': parts[3][:120] if len(parts) > 3 else ''})
        return out
