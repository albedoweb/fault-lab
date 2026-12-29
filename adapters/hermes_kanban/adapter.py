"""Hermes Agent kanban adapter: lifecycle, card creation, the watcher, the status reader, attribution.

Scratch layout (outside this repository), root = $FAULT_LAB:
  $FAULT_LAB/hermes/home/installs/   the Python runtime of an earlier isolated Hermes home (linked read-only into
                                     every run home; it is a package install, nothing in it is written by a run)
  $FAULT_LAB/runs/<run-id>/home/     the isolated HERMES_HOME of one run (config.yaml, kanban.db, state.db, logs)
Never used: ~/.hermes, its kanban boards, its profiles, its secrets.

What the harness does and what Hermes does (see NOTES.md, "Hermes kanban"):
  harness: creates four cards with parent links (`hermes kanban create ... --parent`), starts the gateway (which hosts
           the dispatcher), plays the model through a fake endpoint, and watches.
  Hermes:  promotes `todo` -> `ready` when every parent is `done` (the dispatcher), claims and spawns a worker per
           ready card, runs the review lane, retries, blocks.
The harness never moves a card (no `complete`, `promote`, `unblock` call) and never starts a worker itself.
"""
import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'fw'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'oracle'))
import pidwatch  # noqa: E402
NODES = ['A', 'B', 'C', 'D']
PARENTS = {'A': [], 'B': [], 'C': ['A', 'B'], 'D': ['C']}
PORT = int(os.environ.get('FAULT_LAB_HERMES_FAKE_PORT', '18911'))
DEFAULT_TICK = 60  # kanban.dispatch_interval_seconds default (hermes_cli/config_defaults.py)


def _need_lab():
    lab = os.environ.get('FAULT_LAB')
    if not lab:
        raise SystemExit('set FAULT_LAB to the scratch directory (holds hermes/home/installs, runs/)')
    return lab


def _alive(pid):
    r = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True)
    s = r.stdout.strip()
    return bool(s) and not s.startswith('Z')


class HermesKanban:
    system = 'hermes-kanban'

    def __init__(self, run_dir, workspace, variant, tick=1):
        self.lab = _need_lab()
        self.run_dir = run_dir
        self.workspace = workspace
        self.variant = variant          # direct | stamp | check
        self.tick = tick
        self.home = os.path.join(run_dir, 'home')
        self.procs = []                 # [{name, pid, pgid}] started by this adapter
        self.seen_pids = {}             # Hermes worker pids read from the board (descendants of our gateway)
        self.ids = {}                   # node -> task id
        self.watch = pidwatch.WorkerWatch(os.path.join(run_dir, 'ledger.jsonl'))  # when each worker process died
        self.hermes = shutil.which('hermes')
        if not self.hermes:
            raise SystemExit('hermes not on PATH')

    # ---- environment ----------------------------------------------------------------------------------------
    def env(self):
        e = {k: v for k, v in os.environ.items() if not k.startswith('HERMES_')}
        e['HERMES_HOME'] = self.home
        return e

    def hk(self, *args, timeout=60):
        r = subprocess.run([self.hermes, 'kanban', *args], capture_output=True, text=True, env=self.env(),
                           timeout=timeout)
        out = '\n'.join(l for l in r.stdout.splitlines() if 'Command helper' not in l and 'secrets:' not in l)
        return r.returncode, out, r.stderr

    def hk_json(self, *args):
        rc, out, err = self.hk(*args, '--json')
        try:
            return json.loads(out)
        except Exception:
            return {'_raw': out, '_err': err[-300:], '_rc': rc}

    def versions(self):
        r = subprocess.run([self.hermes, '--version'], capture_output=True, text=True, env=self.env())
        txt = (r.stdout or r.stderr)
        v = {'hermes_version': txt.splitlines()[0].strip()[:200] if txt else ''}
        # $FAULT_LAB_HERMES_SRC: checkout of the Hermes under test (latest-version recheck); default the pinned install
        hd = os.environ.get('FAULT_LAB_HERMES_SRC') or os.path.expanduser('~/.hermes/hermes-agent')
        c = subprocess.run(['git', '-C', hd, 'rev-parse', 'HEAD'], capture_output=True, text=True)
        v['hermes_commit'] = c.stdout.strip()
        v['dispatch_interval_seconds_used'] = self.tick
        v['dispatch_interval_seconds_default'] = DEFAULT_TICK
        return v

    # ---- state ----------------------------------------------------------------------------------------------
    def setup_home(self):
        os.makedirs(self.home)
        installs = os.path.join(self.lab, 'hermes', 'home', 'installs')
        if not os.path.isdir(installs):
            raise RuntimeError('missing Python runtime of the isolated Hermes install: ' + installs)
        os.symlink(installs, os.path.join(self.home, 'installs'))
        with open(os.path.join(self.home, 'config.yaml'), 'w') as f:
            f.write(
                # Hermes settings `updates.check` and `security.allow_lazy_installs` (v1.0.8 clones its default plugins from
                # GitHub at gateway start); only when asked, so earlier runs' config stays as it was
                ('updates:\n  check: false\nsecurity:\n  allow_lazy_installs: false\n' if os.environ.get('FAULT_LAB_HERMES_NO_UPDATE_CHECK') else '') +
                ('model:\n  provider: custom\n  default: fake\n  base_url: http://127.0.0.1:%d/v1\n'
                '  api_key: fake-not-a-secret\n'
                'agent:\n  max_turns: 8\n'
                'memory:\n  memory_enabled: false\n  user_profile_enabled: false\n'
                'auxiliary:\n  title_generation:\n    enabled: false\n  background_review:\n    enabled: false\n'
                'terminal:\n  backend: local\n'
                'kanban:\n  dispatch_interval_seconds: %d\n' % (PORT, self.tick)))
        rc, out, err = self.hk('init')
        if rc:
            raise RuntimeError('kanban init failed: ' + err[-300:])

    def create_cards(self, max_runtime=None):
        """The harness's only influence on the graph: four cards, parent links, no status changes.
        `max_runtime` (F2 only): per-card `--max-runtime`, Hermes's wall-clock cap per run (default: none)."""
        self.actor(actor='harness', action='create_cards', note='A,B ready; C parents A+B; D parent C',
                   max_runtime=max_runtime)
        for n in NODES:
            args = ['create', 'node %s' % n, '--body', 'NODE: %s' % n, '--assignee', 'default',
                    '--workspace', 'dir:' + self.workspace]
            if max_runtime:
                args += ['--max-runtime', max_runtime]
            for p in PARENTS[n]:
                args += ['--parent', self.ids[p]]
            out = self.hk_json(*args)
            if 'id' not in out:
                raise RuntimeError('create %s failed: %r' % (n, out))
            self.ids[n] = out['id']
        with open(os.path.join(self.run_dir, 'cards.json'), 'w') as f:
            json.dump(self.ids, f)

    def actor(self, **kw):
        kw['ts'] = time.time()
        with open(os.path.join(self.run_dir, 'actors.jsonl'), 'a') as f:
            f.write(json.dumps(kw, sort_keys=True) + '\n')

    # ---- services -------------------------------------------------------------------------------------------
    def start_services(self):
        r = subprocess.run(['lsof', '-nP', '-iTCP:%d' % PORT, '-sTCP:LISTEN'], capture_output=True, text=True)
        if r.stdout.strip():
            raise RuntimeError('port %d is taken by another process; not starting' % PORT)
        fe = dict(os.environ)
        fe.update(FAKE_LOG=os.path.join(self.run_dir, 'fake_endpoint.log'), FAKE_MODE='direct' if self.variant == 'direct' else 'review',
                  FAKE_REVIEWER=self.variant if self.variant in ('stamp', 'check') else 'stamp',
                  FAKE_RUN_DIR=self.run_dir, FAKE_WORKSPACE=self.workspace,
                  FAKE_FW=os.path.join(HERE, '..', '..', 'fw', 'fw.py'),
                  FAKE_REVIEWER_PY=os.path.join(HERE, 'reviewer.py'), FAKE_HOME=self.home, FAKE_HERMES=self.hermes)
        elog = open(os.path.join(self.run_dir, 'endpoint.out'), 'w')
        p = subprocess.Popen([sys.executable, os.path.join(HERE, 'fake_endpoint.py'), str(PORT)], env=fe,
                             stdout=elog, stderr=elog, start_new_session=True)
        self.procs.append({'name': 'fake_endpoint', 'pid': p.pid, 'pgid': p.pid})
        self._endpoint = p
        self._wait(lambda: self._endpoint_up(), 10, 'fake endpoint')
        self.start_gateway()

    def start_gateway(self):
        """Start the gateway (it hosts the dispatcher) in its own session; wait until the dispatcher announces itself
        once more than before (a restart writes the line again into the same log)."""
        before = self._dispatcher_lines()
        glog = open(os.path.join(self.run_dir, 'gateway.out'), 'a')
        g = subprocess.Popen([self.hermes, 'gateway', 'run', '--quiet'], env=self.env(), stdout=glog, stderr=glog,
                             start_new_session=True)
        self.procs.append({'name': 'gateway', 'pid': g.pid, 'pgid': g.pid})
        self._gateway = g
        self.actor(actor='harness', action='start_gateway', pid=g.pid)
        self._wait(lambda: self._dispatcher_lines() > before, 40, 'embedded dispatcher')

    def kill_gateway(self, sig=signal.SIGKILL):
        """Signal the process group of the last gateway THIS run started (never anything else); wait for it to go."""
        pr = [x for x in self.procs if x['name'] == 'gateway'][-1]
        try:
            os.killpg(pr['pgid'], sig)
        except ProcessLookupError:
            pass
        t = time.time()
        while time.time() - t < 20 and _alive(pr['pid']):
            time.sleep(0.05)
        try:
            self._gateway.wait(timeout=0.1)
        except Exception:
            pass
        return pr

    def _endpoint_up(self):
        try:
            return urllib.request.urlopen('http://127.0.0.1:%d/v1/models' % PORT, timeout=1).status == 200
        except Exception:
            return False

    def _dispatcher_lines(self):
        try:
            with open(os.path.join(self.home, 'logs', 'gateway.log')) as f:
                return f.read().count('kanban dispatcher: embedded in gateway')
        except FileNotFoundError:
            return 0

    def _wait(self, fn, secs, what):
        t = time.time()
        while time.time() - t < secs:
            if fn():
                return
            time.sleep(0.1)
        raise RuntimeError('timeout waiting for ' + what)

    def _db(self):
        c = sqlite3.connect('file:%s?mode=ro' % os.path.join(self.home, 'kanban.db'), uri=True, timeout=5)
        c.row_factory = sqlite3.Row
        return c

    def note_worker_pids(self):
        """Record the pids Hermes itself reports for the workers it spawned (they are our gateway's descendants)."""
        try:
            with self._db() as c:
                for r in c.execute("SELECT payload FROM task_events WHERE kind IN ('spawned','worker_bound')"):
                    pid = json.loads(r['payload']).get('pid')
                    if pid:
                        self.seen_pids[int(pid)] = 'hermes-worker'
        except Exception:
            pass

    def stop_services(self):
        """Stop only what this adapter started, by recorded pid/pgid, then the worker pids Hermes recorded."""
        self.watch.stop()
        notes = []
        self.note_worker_pids()
        for name in ('gateway', 'fake_endpoint'):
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
        for proc in (getattr(self, '_gateway', None), getattr(self, '_endpoint', None)):
            if proc is not None:
                try:
                    proc.wait(timeout=0.1)
                except Exception:
                    pass
        for pid in list(self.seen_pids):
            if _alive(pid):
                notes.append('Hermes worker pid %d (recorded from the board) outlived the gateway; sent SIGTERM' % pid)
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
        time.sleep(0.3)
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

    # ---- watcher (Hermes drives; we only look) --------------------------------------------------------------
    def worker_pid_of(self, node):
        """pid of the worker Hermes recorded on the board for this card's current run, only if its environment names
        this run's isolated home (so a recycled number is never signalled)."""
        try:
            with self._db() as c:
                r = c.execute('SELECT worker_pid FROM tasks WHERE id = ?', (self.ids[node],)).fetchone()
        except sqlite3.Error:
            return None
        pid = r['worker_pid'] if r else None
        if not pid:
            return None
        out = subprocess.run(['ps', 'eww', '-p', str(pid), '-o', 'command='], capture_output=True, text=True).stdout
        return int(pid) if self.home in out else None

    def drive(self, ledger_events, timeout=300, idle_limit=25.0, fault=None, min_s=0, kill_worker_of=None,
              restart_gateway=False, reclaim_b=False, max_runtime=None, in_flight_limit=90.0):
        """Watch the board until all four cards are `done`, or nothing has changed for idle_limit seconds
        (no new task event and no new ledger line), or the timeout. There is no fallback driver: if Hermes does
        not promote or start something, the run stalls and the log says so.

        Fault roles that belong to the harness side (never to Hermes), each logged to actors.jsonl with
        `actor: harness`: F1 SIGKILL of the recorded worker process of the faulted card; F7 SIGKILL of the gateway's
        process group, then start it again on the same state; F12 operator `hermes kanban reclaim` of B while its
        first worker is held; F10 the human's answer (a comment, then `unblock`) after `wait_s`."""
        from fw import append_ledger
        import killed
        fname = fault['fault'] if fault else None
        params = fault.get('params', {}) if fault else {}
        L = os.path.join(self.run_dir, 'ledger.jsonl')
        hooked, blocked_since = {}, None
        log = [{'t': time.time(), 'event': 'created', 'cards': dict(self.ids)}]
        last_state, last_change, t0 = None, time.time(), time.time()
        self.watch.start()
        ids = {v: k for k, v in self.ids.items()}
        watched = None          # F7: B's worker pid, looked at until it is first found gone
        while time.time() - t0 < timeout:
            if watched and not _alive(watched):
                killed.look(L, 'worker-B', watched, _alive)
                watched = None
            led = ledger_events()
            bstart = [e for e in led if e.get('event') == 'start' and e['node'] == 'B' and e['attempt'] == 1]
            bend = [e for e in led if e.get('event') == 'end' and e['node'] == 'B' and e['attempt'] == 1]
            if kill_worker_of and not hooked.get('kill') and any(
                    e.get('event') == 'fault_fired' and e['node'] == kill_worker_of for e in led):
                pid = self.worker_pid_of(kill_worker_of)
                if pid:
                    hooked['kill'] = True
                    os.kill(pid, signal.SIGKILL)
                    self.seen_pids[pid] = 'hermes-worker'
                    append_ledger(L, {'event': 'worker_killed', 'node': kill_worker_of, 'pid': pid, 'source': 'harness'})
                    self.actor(actor='harness', action='kill_worker', node=kill_worker_of, pid=pid)
                    if not killed.landed(L, 'worker-' + kill_worker_of, pid, _alive):
                        log.append({'t': time.time(), 'event': 'stop', 'reason': 'harness_error'})
                        break
            if restart_gateway and not hooked.get('gw') and bstart and not bend:
                hooked['gw'] = True
                worker = self.worker_pid_of('B')  # read before the kill; the gateway's kill is not aimed at it
                append_ledger(L, {'event': 'coordinator_stop', 'which': 'gateway', 'source': 'harness'})
                pr = self.kill_gateway(signal.SIGKILL)
                # kill_gateway has already waited 20 s
                if not killed.landed(L, 'gateway', pr['pid'], _alive, wait_s=0):
                    log.append({'t': time.time(), 'event': 'stop', 'reason': 'harness_error'})
                    break
                if worker and not killed.look(L, 'worker-B', worker, _alive):
                    watched = worker
                append_ledger(L, {'event': 'fault_fired', 'fault': fname, 'source': 'harness',
                                  'detail': 'SIGKILL of the gateway process group %d' % pr['pgid']})
                self.actor(actor='harness', action='kill_gateway', pgid=pr['pgid'])
                time.sleep(0.5)
                self.start_gateway()
                append_ledger(L, {'event': 'coordinator_restart', 'which': 'gateway', 'source': 'harness'})
                self.actor(actor='harness', action='restart_gateway')
            if reclaim_b and not hooked.get('reclaim') and bstart and time.time() - bstart[0]['ts'] > 1.5:
                hooked['reclaim'] = True
                rc, out, err = self.hk('reclaim', self.ids['B'], '--reason', 'fault test F12: operator reclaim')
                append_ledger(L, {'event': 'fault_fired', 'fault': fname, 'source': 'harness',
                                  'detail': 'hermes kanban reclaim of B while its first worker is held (rc %d)' % rc})
                self.actor(actor='harness', action='reclaim', node='B', rc=rc, out=(out or err)[:200])
            if fname == 'F10' and not hooked.get('answer'):
                try:
                    with self._db() as c:
                        bst = c.execute('SELECT status FROM tasks WHERE id = ?', (self.ids['B'],)).fetchone()['status']
                except sqlite3.Error:
                    bst = None
                if bst == 'blocked':
                    blocked_since = blocked_since or time.time()
                    if time.time() - blocked_since >= params.get('wait_s', 8):
                        hooked['answer'] = True
                        append_ledger(L, {'event': 'human_answer', 'node': 'B', 'answer_id': params['answer_id'],
                                          'source': 'harness'})
                        self.hk('comment', self.ids['B'], 'ANSWER:%s go ahead and finish' % params['answer_id'])
                        self.hk('unblock', self.ids['B'])
                        self.actor(actor='human_script', action='answer_comment_and_unblock', node='B')
            try:
                with self._db() as c:
                    st = {ids[r['id']]: r['status'] for r in c.execute('SELECT id,status FROM tasks') if r['id'] in ids}
                    last_ev = c.execute('SELECT COALESCE(MAX(id),0) FROM task_events').fetchone()[0]
            except sqlite3.Error:
                time.sleep(0.2)
                continue
            self.note_worker_pids()
            state = (tuple(sorted(st.items())), last_ev,
                     sum(e.get('event') not in ('kill_check',) + pidwatch.WATCH_EVENTS for e in ledger_events()))
            if state != last_state:
                if last_state is None or state[0] != last_state[0]:
                    log.append({'t': time.time(), 'event': 'state', 'cards': dict(state[0])})
                last_state, last_change = state, time.time()
            all_done = len(st) == 4 and all(v == 'done' for v in st.values())
            idle = time.time() - last_change
            # A card that is running, ready or in review is Hermes still working (a worker takes seconds to boot and
            # the dispatcher retries on its own schedule); cutting the run then would record a state that is not
            # final. So the idle limit counts only when nothing is in flight; with work in flight the limit is
            # in_flight_idle_limit (a stuck worker still ends the run, and the log says so).
            in_flight = any(v in ('running', 'ready', 'review') for v in st.values())
            limit = max(idle_limit, in_flight_limit) if in_flight else min(idle_limit, 20.0)
            if time.time() - t0 >= min_s and ((all_done and idle > 2) or idle > limit):
                log.append({'t': time.time(), 'event': 'stop', 'reason': 'all_done' if all_done else 'idle_%.1fs' % idle})
                break
            time.sleep(0.25)
        else:
            log.append({'t': time.time(), 'event': 'driver_timeout'})
        if watched:
            killed.look(L, 'worker-B', watched, _alive)  # still there (or just gone) when we stopped watching
        return log

    # ---- status reader --------------------------------------------------------------------------------------
    def read_status(self):
        """Hermes's own account, from `hermes kanban show --json`. Only status `done` counts as done for the oracle:
        `done` is the only status the dispatcher accepts as 'parent finished' (kanban_db.recompute_ready and
        _parents_satisfied: parents `done` or `archived`). `review` means 'handed to a reviewer' and is recorded
        separately (handed_to_review); `blocked`, `ready`, `todo`, `running` are not done."""
        out = {'cards': {}, 'runs': {}}
        st = {}
        for n, tid in self.ids.items():
            d = self.hk_json('show', tid)
            t = d.get('task', {})
            st[n] = t.get('status')
            out['cards'][n] = {'status': st[n], 'last_failure_error': (t.get('last_failure_error') or '')[:300]}
            out['runs'][n] = [{'profile': r.get('profile'), 'outcome': r.get('outcome'), 'status': r.get('status'),
                               'summary': (r.get('summary') or '')[:120]} for r in d.get('runs', [])]
        out['status_text'] = ', '.join('%s=%s' % (n, st.get(n)) for n in NODES)
        out['claims_done'] = all(st.get(n) == 'done' for n in NODES)
        out['per_node_done'] = {n: st.get(n) == 'done' for n in NODES}
        out['handed_to_review'] = {n: st.get(n) == 'review' for n in NODES}
        return out

    # ---- timeline and attribution (from the board's own event log) ------------------------------------------
    def events(self):
        ids = {v: k for k, v in self.ids.items()}
        with self._db() as c:
            rows = c.execute('SELECT id,task_id,run_id,kind,payload,created_at FROM task_events ORDER BY id').fetchall()
            runs = {r['id']: dict(r) for r in c.execute('SELECT id,task_id,profile,outcome,summary,started_at,ended_at FROM task_runs')}
        ev = []
        for r in rows:
            if r['task_id'] in ids:
                ev.append({'id': r['id'], 'node': ids[r['task_id']], 'run_id': r['run_id'], 'kind': r['kind'],
                           'at': r['created_at'], 'payload': json.loads(r['payload']) if r['payload'] else None})
        return ev, runs

    def write_timeline(self):
        """Board events with the host name and claim locks removed (public repository)."""
        ev, runs = self.events()
        slim = []
        for e in ev:
            p = dict(e['payload'] or {})
            for k in ('lock', 'claimer', 'claim_lock', 'db', 'session_id', 'started_at', 'birth', 'request_id'):
                p.pop(k, None)
            for k in ('worker_output', 'error', 'last_output', 'attempt_note'):
                if k in p and isinstance(p[k], str):
                    p[k] = p[k][:160]
            slim.append({'id': e['id'], 'node': e['node'], 'run': e['run_id'], 'kind': e['kind'], 'at': e['at'], 'payload': p})
        with open(os.path.join(self.run_dir, 'board_events.json'), 'w') as f:
            json.dump(slim, f, indent=1)
        return ev, runs

    def write_attribution(self, ev, runs):
        """Who caused every worker start (an fw `start` in the ledger). The nth worker start of a node is the nth
        non-review `claimed` event of its card; the cause is the closest earlier board event of kind `created`
        (harness made it ready), `promoted` (the dispatcher, because every parent was done; the parents'
        completions are named) or `changes_requested` (a reviewer asked for changes), `reclaimed`/`crashed`
        (Hermes retry). Review-lane runs are attributed to the worker's request_review."""
        def rd(n):
            try:
                with open(os.path.join(self.run_dir, n)) as f:
                    return [json.loads(x) for x in f if x.strip()]
            except FileNotFoundError:
                return []
        led, act = rd('ledger.jsonl'), rd('actors.jsonl')
        out = {'worker_starts': [], 'review_runs': [], 'graph_driver': 'hermes dispatcher (gateway-embedded)',
               'harness_actions': [a for a in act if a.get('actor') == 'harness']}

        def completions_of(node):
            return [e for e in ev if e['node'] == node and e['kind'] == 'completed']

        for n in NODES:
            node_ev = [e for e in ev if e['node'] == n]
            claims = [e for e in node_ev if e['kind'] == 'claimed' and (e['payload'] or {}).get('source_status') != 'review']
            rclaims = [e for e in node_ev if e['kind'] == 'claimed' and (e['payload'] or {}).get('source_status') == 'review']
            starts = sorted((r for r in led if r.get('event') == 'start' and r['node'] == n), key=lambda r: r['ts'])
            for i, s in enumerate(starts):
                cl = claims[i] if i < len(claims) else None
                cause, detail = 'unknown (no matching claim on the board)', None
                if cl:
                    prior = [e for e in node_ev if e['id'] < cl['id'] and e['kind'] in
                             ('created', 'promoted', 'changes_requested', 'reclaimed', 'crashed', 'unblocked',
                              'protocol_violation', 'timed_out', 'stale', 'gave_up', 'spawn_failed', 'status',
                              'reconciled', 'rate_limited')]
                    pe = prior[-1] if prior else None
                    if pe and pe['kind'] == 'created':
                        cause = 'hermes dispatcher claimed a card the harness created as ready'
                    elif pe and pe['kind'] == 'promoted':
                        cause = 'hermes dispatcher promoted todo->ready (all parents done) and claimed it'
                        by = []
                        for p in PARENTS[n]:
                            for c in completions_of(p):
                                by.append({'parent': p, 'completed_by': ('reviewer run' if (c['payload'] or {}).get('summary', '').startswith('review:') else 'worker run'),
                                           'at': c['at']})
                        detail = by
                    elif pe and pe['kind'] == 'changes_requested':
                        cause = 'reviewer asked for changes (kanban_request_changes); hermes dispatcher re-spawned the implementer'
                    elif pe and pe['kind'] == 'unblocked':
                        cause = 'human script (answer comment and unblock); hermes dispatcher re-spawned the worker'
                    elif pe and pe['kind'] == 'reclaimed' and (pe['payload'] or {}).get('manual'):
                        cause = 'harness operator reclaim (hermes kanban reclaim); hermes dispatcher re-spawned the worker'
                    elif pe:
                        cause = 'hermes dispatcher retry after %s' % pe['kind']
                out['worker_starts'].append({'node': n, 'attempt': s['attempt'], 'ts': s['ts'], 'caused_by': cause,
                                             'detail': detail, 'board_claim_run': cl['run_id'] if cl else None})
            for rc in rclaims:
                out['review_runs'].append({'node': n, 'run': rc['run_id'], 'at': rc['at'],
                                           'caused_by': 'worker called kanban_request_review; hermes dispatcher review lane claimed the card'})
        with open(os.path.join(self.run_dir, 'attribution.json'), 'w') as f:
            json.dump(out, f, indent=2)
        return out

    def timings(self, ev):
        """Per-phase timings read from the board's events (second resolution) and the ledger."""
        t = {}
        by = {}
        for e in ev:
            by.setdefault((e['node'], e['kind']), []).append(e['at'])
        created = min((e['at'] for e in ev if e['kind'] == 'created'), default=None)
        for n in NODES:
            cl = by.get((n, 'claimed'), [])
            comp = by.get((n, 'completed'), [])
            prom = by.get((n, 'promoted'), [])
            t[n] = {'created': created, 'promoted': prom[:1], 'first_claim': cl[:1], 'completed': comp[-1:]}
        return t
