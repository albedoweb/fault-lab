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
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'fw'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'oracle'))
import pidwatch  # noqa: E402
NODES = ['A', 'B', 'C', 'D']
PORT = int(os.environ.get('FAULT_LAB_HERMES_DAG_PORT', '18921'))
REQUEST = 'Run dag-ulw on the toy graph in this folder.'


def hermes_src():
    """Checkout of the Hermes under test: $FAULT_LAB_HERMES_SRC (latest-version recheck), else the pinned install."""
    return os.environ.get('FAULT_LAB_HERMES_SRC') or os.path.expanduser('~/.hermes/hermes-agent')


def omh_major(plugin_dir):
    """Major version of the oh-my-hermes plugin copy (plugin.yaml `version:`); 0 when unreadable. The scripted lead's
    handoff read depends on it (5.x refuses a shell glob near its store; see fake_endpoint.handoff_glob)."""
    try:
        with open(os.path.join(plugin_dir, 'plugin.yaml')) as f:
            m = re.search(r'^version:\s*"?(\d+)', f.read(), re.M)
        return int(m.group(1)) if m else 0
    except OSError:
        return 0


def _alive(pid):
    r = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True)
    s = r.stdout.strip()
    return bool(s) and not s.startswith('Z')


def config_text(port, store, max_turns=40, delegation=None, plugin_settings=None):
    """Run-home config. `delegation`: extra keys under `delegation:` (e.g. child_timeout_seconds); `plugin_settings`:
    extra OMH settings (e.g. dag_stuck_after_s)."""
    deleg = ''.join('  %s: %s\n' % kv for kv in (delegation or {}).items())
    sets = ''.join('        %s: %s\n' % kv for kv in (plugin_settings or {}).items())
    # Hermes settings `updates.check` and `security.allow_lazy_installs` (v1.0.8 clones its default plugins from
    # GitHub at gateway start); only when asked, so earlier runs' config stays as it was
    quiet = 'updates:\n  check: false\nsecurity:\n  allow_lazy_installs: false\n' if os.environ.get('FAULT_LAB_HERMES_NO_UPDATE_CHECK') else ''
    return quiet + (
        'model:\n  provider: custom\n  default: fake\n  base_url: http://127.0.0.1:%d/v1\n  api_key: fake-not-a-secret\n'
        'agent:\n  max_turns: %d\n'
        'memory:\n  memory_enabled: false\n  user_profile_enabled: false\n'
        'auxiliary:\n  title_generation:\n    enabled: false\n  background_review:\n    enabled: false\n'
        'terminal:\n  backend: local\n'
        'delegation:\n  worktree_isolation: false\n%s'
        'plugins:\n  enabled:\n    - omh\n  entries:\n    omh:\n      settings:\n        omh_home: %s\n%s'
        'platform_toolsets:\n  cli:\n    - delegation\n    - file\n    - omh\n    - terminal\n' % (
            port, max_turns, deleg, store, sets))


LEFT_TO_REVIEW = 'left work to review'  # oh-my-hermes' reply after a restart (I9: a reported reason)

class HermesDag:
    system = 'hermes-dag'

    def __init__(self, run_dir, workspace, verify=True, child_ids='unique', child_retry=True, plan=None):
        self.lab = os.environ.get('FAULT_LAB')
        if not self.lab:
            raise SystemExit('set FAULT_LAB to the scratch directory')
        self.run_dir = run_dir
        self.workspace = workspace
        self.verify = verify
        self.child_ids = child_ids
        self.plan = plan or {}
        self.child_retry = child_retry
        self.home = os.path.join(run_dir, 'home')
        self.store = os.path.join(run_dir, 'omh-store')
        self.session = 'toy-' + os.path.basename(run_dir)[-16:]
        self.procs = []
        self.seen_pids = {}
        self.watch = pidwatch.WorkerWatch(os.path.join(run_dir, 'ledger.jsonl'))  # when each worker process died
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
        hd = hermes_src()
        c = subprocess.run(['git', '-C', hd, 'rev-parse', 'HEAD'], capture_output=True, text=True)
        v['hermes_commit'] = c.stdout.strip()
        osrc = os.environ.get('FAULT_LAB_OMH_SRC')  # checkout of oh-my-hermes the plugin copy came from (latest recheck)
        if osrc:
            v['omh_commit'] = subprocess.run(['git', '-C', osrc, 'rev-parse', 'HEAD'], capture_output=True,
                                             text=True).stdout.strip()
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
        settings = dict(self.plan.get('plugin_settings') or {})
        # oh-my-hermes with a local posture (local_runtime.py; seen in 5.0.8 and 6.0.1) treats a loopback model endpoint (our fake) as a local model and hides omh_dag behind its
        # lean tool set. Its documented override gives the lead the tools a cloud model would get.
        if os.path.exists(os.path.join(self.home, 'plugins', 'omh', 'local_runtime.py')):
            settings['local_profile'] = "'off'"
        with open(os.path.join(self.home, 'config.yaml'), 'w') as f:
            f.write(config_text(PORT, self.store, delegation=self.plan.get('delegation'),
                                plugin_settings=settings))

    # ---- services -------------------------------------------------------------------------------------------
    def start_services(self):
        r = subprocess.run(['lsof', '-nP', '-iTCP:%d' % PORT, '-sTCP:LISTEN'], capture_output=True, text=True)
        if r.stdout.strip():
            raise RuntimeError('port %d is taken by another process; not starting' % PORT)
        fe = dict(os.environ)
        fe.update(FAKE_LOG=os.path.join(self.run_dir, 'fake_endpoint.log'), FAKE_RUN_DIR=self.run_dir,
                  FAKE_WORKSPACE=self.workspace, FAKE_FW=os.path.join(HERE, '..', '..', 'fw', 'fw.py'),
                  FAKE_REVIEWER_PY=os.path.join(HERE, '..', 'hermes_kanban', 'reviewer.py'),
                  FAKE_VERIFY='1' if self.verify else '0', FAKE_STORE=self.store,
                  FAKE_LEAD=json.dumps(self.plan.get('lead') or {}), FAKE_CHILD_IDS=self.child_ids,
                  FAKE_CHILD_RETRY='1' if self.child_retry else '0',
                  FAKE_OMH_MAJOR=str(omh_major(os.path.join(self.home, 'plugins', 'omh'))),
                  FAKE_HANDOFF_EXPLICIT='1' if omh_major(os.path.join(self.home, 'plugins', 'omh')) >= 5 else '0')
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
    def _chat(self, request, name, timeout, create=True):
        """One `hermes chat -q` turn in the named session, in its own process group. Returns (process, log)."""
        self.actor(actor='harness', action='start_chat' if create else 'resume_chat', session=self.session,
                   request=request)
        out = open(os.path.join(self.run_dir, name), 'w')
        cmd = [self.hermes, 'chat', '-q', request, '-c', self.session] + (['--create-if-missing'] if create else []) + ['-Q']
        p = subprocess.Popen(cmd, cwd=self.workspace, env=self.env(), stdout=out, stderr=subprocess.STDOUT,
                             start_new_session=True)
        self.procs.append({'name': name.split('.')[0], 'pid': p.pid, 'pgid': p.pid})
        return p, {'cmd': ['hermes', 'chat', '-q', request, '-c', '<session>'] + (['--create-if-missing'] if create else [])
                   + ['-Q'], 'timed_out': False}

    def _wait(self, p, log, timeout, t0):
        try:
            log['exit_code'] = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            log['timed_out'] = True
            self._note_survivors()
            self.watch.stop()  # what follows is the harness's own stop
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                log['exit_code'] = p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                log['exit_code'] = None
        log['seconds'] = round(time.time() - t0, 2)

    def _gateway_pids(self):
        """pids of the `gateway run` process(es) that `hermes chat` started for this run's home."""
        r = subprocess.run(['ps', 'eww', '-axo', 'pid=,command='], capture_output=True, text=True)
        out = []
        for line in r.stdout.splitlines():
            parts = line.split(None, 1)
            if len(parts) == 2 and 'gateway run' in parts[1] and 'hermes_cli' in parts[1] and self.home in parts[1] \
                    and 'osascript' not in parts[1]:
                out.append(int(parts[0]))
        return out

    def _snap(self, name):
        """Process table lines that name this run (its home in the environment or the command), for the record."""
        r = subprocess.run(['ps', 'eww', '-axo', 'pid=,ppid=,pgid=,stat=,command='], capture_output=True, text=True)
        keep = [re.sub(r' [A-Z_]+=\S*', '', line)[:200] for line in r.stdout.splitlines() if self.home in line]
        with open(os.path.join(self.run_dir, name), 'w') as f:
            f.write('\n'.join(keep) + '\n')

    def _note_survivors(self):
        """Before the harness stops a turn that never ended: write down which worker and child processes of the ledger
        are still alive, so the oracle does not mistake the harness's own stop for the system ending them."""
        import fw as fwmod
        seen = set()
        for r in self._ledger():
            if r.get('event') in ('start', 'child') and r.get('pid') not in seen and _alive(r['pid']):
                seen.add(r['pid'])
                fwmod.append_ledger(os.path.join(self.run_dir, 'ledger.jsonl'), {
                    'event': 'survivor_at_harness_stop', 'node': r.get('node'), 'attempt': r.get('attempt'),
                    'pid': r['pid'], 'source': 'harness'})

    def _ledger(self):
        try:
            with open(os.path.join(self.run_dir, 'ledger.jsonl')) as f:
                return [json.loads(x) for x in f if x.strip()]
        except FileNotFoundError:
            return []

    def drive(self, timeout=300, kill_chat_after_event=None, kill_delay_s=2, resume_text=None, min_s=0,
              kill_target='gateway'):
        """One `hermes chat -q` turn in a named session. F7: wait for a ledger event, kill the chat process (SIGKILL on
        that pid only, as a crash would), then resume the named session with `-c <name>` as a person would. `min_s`: keep
        the run alive this long after the turn, so a late write can land (F12)."""
        t0 = time.time()
        self.watch.start()
        p, log = self._chat(REQUEST, 'chat.out', timeout)
        if kill_chat_after_event:
            import fw as fwmod
            ledger = os.path.join(self.run_dir, 'ledger.jsonl')
            while time.time() - t0 < timeout and p.poll() is None:
                if any(r.get('event') == kill_chat_after_event for r in self._ledger()):
                    break
                time.sleep(0.2)
            time.sleep(kill_delay_s)
            if p.poll() is None:
                # The agent runtime of a `hermes chat -q` turn lives in the gateway process the chat starts for its home
                # (killing the chat process alone did not stop the lead: NOTES.md); that is the coordinator to stop.
                targets = self._gateway_pids() if kill_target == 'gateway' else []
                if not targets:
                    targets = [p.pid]
                self.actor(actor='harness', action='kill_coordinator', pids=targets, which=kill_target,
                           why='F7: the coordinator process is killed (SIGKILL)')
                fwmod.append_ledger(ledger, {'event': 'coordinator_stop', 'which': kill_target, 'source': 'harness'})
                fwmod.append_ledger(ledger, {'event': 'fault_fired', 'fault': 'F7', 'source': 'harness'})
                self._snap('ps_at_kill.txt')
                for t in targets:
                    try:
                        os.kill(t, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                try:
                    p.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    self.actor(actor='harness', action='chat_client_survived_20s', pid=p.pid)
                    os.kill(p.pid, signal.SIGKILL)
                    p.wait(timeout=10)
                time.sleep(1)
                self._snap('ps_after_kill.txt')
                log['killed_at_s'] = round(time.time() - t0, 2)
                time.sleep(1)
                fwmod.append_ledger(ledger, {'event': 'coordinator_restart', 'source': 'harness'})
                p2, log2 = self._chat(resume_text, 'chat2.out', timeout, create=False)
                self._wait(p2, log2, max(30, timeout - (time.time() - t0)), time.time())
                log['resume'] = log2
            log['exit_code'] = -9
            log['seconds'] = round(time.time() - t0, 2)
        else:
            self._wait(p, log, timeout, t0)
        if min_s:
            while time.time() - t0 < min_s:
                if any(r.get('event') == 'late_write' for r in self._ledger()):
                    break
                time.sleep(0.5)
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
        """OMH's own account. A node is done when the parent settled its last attempt `accepted`, or when its latest
        repair group is all accepted (OMH's `repaired`); `claims_done` is OMH's run state `done` in the last omh_dag
        reply. `repair_nodes` are listed apart (they are not graph nodes)."""
        out = {'nodes': {}, 'last_payload': None}
        rec = self.run_record()
        accepted = {}
        if rec:
            by_id = {n['id']: n for n in rec['nodes']}

            def ok(n):
                att = n.get('attempts') or []
                return bool(att) and att[-1].get('outcome') == 'accepted'
            for n in rec['nodes']:
                att = n.get('attempts') or []
                out['nodes'][n['id']] = {'outcomes': [a.get('outcome') for a in att], 'role': n.get('role'),
                                         'origin': n.get('origin'), 'reason': (att[-1].get('reason') if att else None)}
                if n['id'].upper() in NODES:
                    accepted[n['id'].upper()] = ok(n)
            for root, groups in (rec.get('repairs') or {}).items():
                if groups and root.upper() in NODES and all(ok(by_id[m]) for m in groups[-1] if m in by_id):
                    accepted[root.upper()] = True
        pl = self.payloads()
        last = pl[-1] if pl else {}
        out['last_payload'] = {k: last.get(k) for k in ('state', 'status_line', 'verdict', 'verdict_reasons', 'counts')}
        if last.get('state') != 'done' and LEFT_TO_REVIEW in str(last.get('say')):
            out['reason'] = str(last['say'])[:300]  # the reply tells the operator why the graph stands
        out['per_node_done'] = {n: bool(accepted.get(n)) for n in NODES}
        out['claims_done'] = last.get('state') == 'done' and all(out['per_node_done'].values())
        out['omh_state'] = last.get('state')
        out['status_text'] = '%s; verdict=%s' % (last.get('status_line'), last.get('verdict'))
        return out

    def hook_stats(self):
        """How often Hermes refused or skipped a plugin hook callback because one was still running (a
        pre_tool_call refusal fails closed: the tool call does not run), by hook, read from the home's logs; and how
        many tool calls a child repeated because Hermes refused the first (counted in the endpoint log)."""
        n = {'skips_by_hook': {}, 'timeouts': 0}
        logs = os.path.join(self.home, 'logs')
        try:
            for name in os.listdir(logs):
                if not name.startswith('agent'):
                    continue
                with open(os.path.join(logs, name), errors='replace') as f:
                    for line in f:
                        m = re.search(r"Hook '(\w+)' callback .*skipped after previous timeout or while still running", line)
                        if m:
                            n['skips_by_hook'][m.group(1)] = n['skips_by_hook'].get(m.group(1), 0) + 1
                        if re.search(r"Hook '\w+' callback .* timed out after", line):
                            n['timeouts'] += 1
                        if "Failed to load plugin 'omh'" in line:
                            n['plugin_load_failed'] = n.get('plugin_load_failed', 0) + 1
                            n['plugin_load_error'] = line.split("Failed to load plugin 'omh':", 1)[-1].strip()[:200]
        except OSError:
            pass
        try:
            with open(os.path.join(self.run_dir, 'fake_endpoint.log')) as f:
                rows = [json.loads(x) for x in f if x.strip()]
            n['child_retries'] = sum(1 for r in rows if re.search(r'call_w\d(_[A-Z0-9-]+)?_r\d+$', r.get('reply') or ''))
        except OSError:
            pass
        return n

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
        self.watch.stop()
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
