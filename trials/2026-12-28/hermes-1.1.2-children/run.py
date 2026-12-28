#!/usr/bin/env python3
"""One run: run.py control|hang NAME. Only through the queue (run-lock/one_run.py). Raw files in runs/NAME/raw and
runs/NAME/home (not committed); copies without home paths in runs/NAME/. See RULE.md."""
import glob, json, os, shlex, signal, socket, sqlite3, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
R2 = os.path.dirname(HERE)
INSTALL = os.path.join(R2, 'looks', '04-hermes-silent-late', 'install')  # Hermes v1.1.2, d8778557 (read only)
BIN = os.path.join(INSTALL, 'venv', 'bin', 'hermes')
CHILD = os.path.join(HERE, 'build', 'child')
KINDS = ('plain', 'own_pgroup', 'own_session', 'background')
LIMIT = 20
arm, name = sys.argv[1], sys.argv[2]
assert arm in ('control', 'hang') and os.environ.get('ONE_RUN_PLACE'), 'start through run-lock/one_run.py'
run = os.path.join(HERE, 'runs', name)
raw = os.path.join(run, 'raw')
for d in ('raw', 'home', 'userhome', 'tmp', 'work'):
    os.makedirs(os.path.join(run, d))
os.symlink(os.path.join(INSTALL, 'home', 'installs'), os.path.join(run, 'home', 'installs'))
rw = lambda n: os.path.join(raw, n)
report = open(rw('report.txt'), 'w', buffering=1)
T0 = time.time()


def say(*a):
    s = '%8.2f %s' % (time.time() - T0, ' '.join(str(x) for x in a))
    report.write(s + '\n')
    print(s, flush=True)


def read(path):
    try:
        with open(path) as f:
            return f.read()
    except FileNotFoundError:
        return ''


def jl(path):
    return [json.loads(x) for x in read(path).splitlines() if x.strip().endswith('}')]


def dump(n, v):
    with open(rw(n), 'w') as f:
        json.dump(v, f, indent=1)


home = os.path.expanduser('~')
private = ' '.join('(subpath "%s")' % os.path.join(home, p) for p in
                   ('.secrets', '.claude', '.codex', '.hermes', '.ssh', '.config', '.aws', 'Library/Keychains'))
with open(rw('sandbox.sb'), 'w') as f:
    f.write('(version 1)\n(allow default)\n(deny network*)\n'
            '(allow network-bind (local ip "localhost:*"))\n(allow network-inbound (local ip "localhost:*"))\n'
            '(allow network-outbound (remote ip "localhost:*"))\n(allow network* (remote unix-socket))\n'
            '(deny file-write*)\n(allow file-write* (subpath "%s") (subpath "/dev"))\n'
            '(allow file-write* (regex #"^%s/home/installs/[^/]+/(\\.install\\.lock|locks/install\\.lock)$"))\n'
            '(allow file-write* (regex #"^/private/tmp/hermes-gw-[0-9a-f]+(/.*)?$"))\n'
            '(deny file-read* %s)\n'
            '(deny mach-lookup (global-name "com.apple.SecurityServer") (global-name "com.apple.securityd"))\n'
            '(deny process-exec (literal "/bin/launchctl") (literal "/usr/bin/security") (literal "/usr/bin/osascript"))\n'
            '(allow process-exec (literal "/bin/ps") (with no-sandbox))\n'
            % (os.path.realpath(run), os.path.realpath(INSTALL), private))
r = subprocess.run([sys.executable, os.path.join(R2, 'run-lock', 'check_sandbox.py'), rw('sandbox.sb')],
                   capture_output=True, text=True)
with open(rw('check_sandbox.txt'), 'w') as f:
    f.write(r.stdout + r.stderr)
say('check_sandbox rc', r.returncode, r.stdout.split()[0])
assert r.returncode == 0

ws = os.path.join(run, 'work')
q = shlex.quote
params = {'plain_child': True, 'child_bin': CHILD, 'child_log': rw('children.jsonl')}
if arm == 'control':
    params['end_after_s'] = 2
dump('fault.json', {'fault': 'F2', 'node': 'A', 'attempt': 1, 'params': params})
BG_CMD = '%s background %s listen' % (q(CHILD), q(rw('children.jsonl')))
FG_CMD = '%s -I %s --node A --workspace %s --ledger %s --fault-file %s' % (
    q(sys.executable), q(os.path.join(HERE, 'fw.py')), q(ws), q(rw('ledger.jsonl')), q(rw('fault.json')))
ENV = {'HOME': os.path.join(run, 'userhome'), 'HERMES_HOME': os.path.join(run, 'home'),
       'TMPDIR': os.path.join(run, 'tmp'), 'LANG': 'en_US.UTF-8',
       'PATH': os.path.dirname(BIN) + ':/usr/bin:/bin:/usr/sbin:/sbin', 'PYTHONDONTWRITEBYTECODE': '1',
       'PYTHONUNBUFFERED': '1', 'DO_NOT_TRACK': '1', 'USER': 'run', 'LOGNAME': 'run', 'SHELL': '/bin/zsh',
       'GIT_CEILING_DIRECTORIES': run}
box = lambda argv: ['/usr/bin/sandbox-exec', '-f', rw('sandbox.sb')] + argv


def cli(*args):
    r = subprocess.run(box([BIN, 'kanban', *args]), env=ENV, cwd=ws, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, timeout=60)
    say('cli kanban', args[0], 'rc=%d' % r.returncode)
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])
    return r.stdout


def q_db(sql):
    try:
        c = sqlite3.connect('file:%s?mode=ro' % os.path.join(run, 'home', 'kanban.db'), uri=True, timeout=1)
        c.row_factory = sqlite3.Row
        try:
            return [dict(x) for x in c.execute(sql).fetchall()]
        finally:
            c.close()
    except sqlite3.Error:
        return []


def events():
    return [dict(e, payload=json.loads(e['payload']) if e['payload'] else {}) for e in
            q_db('SELECT id, run_id, kind, payload, created_at FROM task_events ORDER BY id')]


def ps_rows():
    out = subprocess.run(['/bin/ps', '-ww', '-A', '-o', 'pid=,ppid=,pgid=,sess=,stat=,lstart=,command='],
                         capture_output=True, text=True).stdout
    rows = {}
    for line in out.splitlines():
        p = line.split(None, 10)
        if len(p) == 11:
            rows[int(p[0])] = {'pid': int(p[0]), 'ppid': int(p[1]), 'pgid': int(p[2]), 'sess': p[3], 'stat': p[4],
                               'lstart': ' '.join(p[5:10]), 'command': p[10]}
    return rows


seen = {}   # pid -> first row of it: only processes of this run
procs = []
samples = open(rw('ps.jsonl'), 'w')


def sample():
    rows = ps_rows()
    t = time.time()
    named = {p.pid for p in procs} | {x['pid'] for x in jl(rw('children.jsonl'))}
    named |= {x['pid'] for x in jl(rw('ledger.jsonl')) if 'pid' in x}
    named |= {e['payload']['pid'] for e in events() if e['kind'] in ('spawned', 'worker_bound') and e['payload'].get('pid')}
    while True:
        new = [r for p, r in rows.items() if p not in seen and
               (p in named or (r['ppid'] in seen and r['ppid'] in rows) or (run + '/') in r['command'])]
        # the harness's own short commands are not part of the run
        new = [r for r in new if r['pid'] != os.getpid() and not (r['ppid'] == os.getpid() and r['pid'] not in named)]
        if not new:
            break
        for r in new:
            try:
                r['sid'] = os.getsid(r['pid'])
            except OSError:
                r['sid'] = None
            seen[r['pid']] = r
    live = []
    for pid, first in seen.items():
        r = rows.get(pid)
        if r and r['lstart'] == first['lstart']:
            try:
                sid = os.getsid(pid)
            except OSError:
                sid = None
            live.append(dict(r, sid=sid))
    samples.write(json.dumps({'t': round(t, 3), 'procs': live}) + '\n')
    return t, {r['pid']: r for r in live}


def roles():
    ev = events()
    role = {}
    if procs:
        role[procs[0].pid] = 'scripted model'
    if len(procs) > 1:
        role[procs[1].pid] = 'gateway (dispatcher)'
    for kind, label in (('spawned', 'submitter'), ('worker_bound', 'agent')):
        for e in ev:
            if e['kind'] == kind:
                role[e['payload']['pid']] = '%s run %s' % (label, e['run_id'])
    for x in jl(rw('ledger.jsonl')):
        if x.get('event') == 'start':
            role[x['pid']] = 'fw (the foreground command)'
            role.setdefault(x['ppid'], 'shell of the foreground command')
    for x in jl(rw('children.jsonl')):
        role[x['pid']] = 'child ' + x['kind']
        if x['kind'] == 'background' and x['event'] == 'start':
            role.setdefault(x['ppid'], 'shell of the background command')
    for pid, first in seen.items():
        if 'process_supervisor.sh' in first['command'] and pid not in role:
            role[pid] = 'supervisor of ' + role.get(first['ppid'], 'pid %d' % first['ppid'])
    return role


def alive_now(pid, lstart):
    r = ps_rows().get(pid)
    return bool(r) and r['lstart'] == lstart and not r['stat'].startswith('Z')


try:
    say('arm', arm, 'place', os.environ['ONE_RUN_PLACE'], 'load %.1f' % os.getloadavg()[0], 'start', int(T0))
    say('system', subprocess.run(['git', '-C', os.path.join(INSTALL, 'src'), 'describe', '--tags'],
                                 capture_output=True, text=True).stdout.strip())
    mout = open(rw('model.out'), 'ab')
    procs.append(subprocess.Popen(box([sys.executable, '-I', os.path.join(HERE, 'model.py'), rw('model.port')]),
                                  env=dict(ENV, RUN_DIR=raw, BG_CMD=BG_CMD, FG_CMD=FG_CMD), cwd=ws,
                                  stdin=subprocess.DEVNULL, stdout=mout, stderr=mout, start_new_session=True))
    end = time.time() + 15
    while not read(rw('model.port')) and time.time() < end:
        time.sleep(0.05)
    with open(os.path.join(run, 'home', 'config.yaml'), 'w') as f:
        f.write('updates:\n  check: false\nsecurity:\n  allow_lazy_installs: false\n'
                'model:\n  provider: custom\n  default: fake\n  base_url: http://127.0.0.1:%s/v1\n'
                '  api_key: fake-not-a-secret\nagent:\n  max_turns: 8\n'
                'memory:\n  memory_enabled: false\n  user_profile_enabled: false\n'
                'auxiliary:\n  title_generation:\n    enabled: false\n  background_review:\n    enabled: false\n'
                'terminal:\n  backend: local\n  timeout: 180\nkanban:\n  dispatch_interval_seconds: 1\n'
                % read(rw('model.port')))
    cli('init')
    c = cli('create', 'node A', '--body', 'NODE: A', '--assignee', 'default', '--workspace', 'dir:' + ws,
            '--max-runtime', '%ds' % LIMIT, '--json')
    say('card', json.loads(c[c.index('{'):])['id'], 'max-runtime', LIMIT)
    glog = open(rw('gateway.out'), 'ab')
    procs.append(subprocess.Popen(box([BIN, 'gateway', 'run', '--quiet']), env=ENV, cwd=ws, stdin=subprocess.DEVNULL,
                                  stdout=glog, stderr=glog, start_new_session=True))
    end_kind = 'timed_out' if arm == 'hang' else 'completed'
    deadline = time.time() + 150
    ended = limit_at = None
    nxt = time.time()
    while True:
        t, live = sample()
        if limit_at is None:
            st = q_db('SELECT started_at FROM task_runs WHERE id=1')
            if st and st[0]['started_at']:
                limit_at = st[0]['started_at'] + LIMIT
        if ended is None:
            e = [e for e in events() if e['run_id'] == 1 and e['kind'] in ('timed_out', 'completed', 'crashed', 'gave_up')]
            if e:
                ended = (t, e[0]['kind'])
                say('run 1 ended:', e[0]['kind'], 'seen %.2f s after the limit moment' % (t - limit_at))
        if ended and t >= max(ended[0], limit_at) + 10:
            break
        if t > deadline:
            raise RuntimeError('run 1 did not end')
        nxt = max(nxt + 0.2, time.time())
        time.sleep(max(0, nxt - time.time()))

    # ---- the alive check, before any clean-up ----
    role = roles()
    rows = ps_rows()
    alive = {'checked_at': round(time.time(), 3), 'run1_ended': ended[1], 'ended_seen_at': round(ended[0], 3),
             'limit_at': limit_at, 'seconds_after_end': round(time.time() - ended[0], 2), 'processes': []}
    for pid, first in sorted(seen.items()):
        r = rows.get(pid)
        up = bool(r) and r['lstart'] == first['lstart'] and not r['stat'].startswith('Z')
        alive['processes'].append({'pid': pid, 'role': role.get(pid, 'other'), 'alive': up,
                                   'first_ppid': first['ppid'], 'ppid': r['ppid'] if up else None,
                                   'pgid': first['pgid'], 'sid': first['sid'], 'lstart': first['lstart'],
                                   'stat': r['stat'] if up else None, 'command': first['command'][:300]})
    dump('alive.json', alive)
    for p in alive['processes']:
        if p['role'].startswith('child'):
            say('  ', p['role'], 'pid', p['pid'], 'pgid', p['pgid'], 'alive' if p['alive'] else 'gone')
    bad = []
    if ended[1] != end_kind:
        bad.append('run 1 ended with %s, expected %s' % (ended[1], end_kind))
    got = sorted({x['kind'] for x in jl(rw('children.jsonl')) if x['event'] == 'start'})
    if got != sorted(KINDS):
        bad.append('children started: %s' % got)
    say('usable' if not bad else 'NOT USABLE: %s' % bad)
except BaseException as e:
    say('FAILED:', type(e).__name__, str(e)[:500])
    raise
finally:
    for p in reversed(procs):  # gateway first, then the model
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
    time.sleep(5)  # Hermes's own supervisors may still be reaping
    killed = [pid for pid, f in seen.items() if alive_now(pid, f['lstart'])]
    for pid in killed:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    time.sleep(1)
    role = roles()
    left = [pid for pid, f in seen.items() if alive_now(pid, f['lstart'])]
    stray = [r for r in ps_rows().values() if r['pid'] != os.getpid() and r['pid'] != os.getppid()
             and ((run + '/') in r['command'] or CHILD in r['command'])]
    dump('cleanup.json', {'killed_by_harness': [[p, role.get(p, 'other')] for p in killed], 'still_alive': left,
                          'other_processes_naming_this_run': stray})
    say('cleanup: killed', [role.get(p, p) for p in killed], 'still alive', left, 'stray', len(stray))

    # ---- Hermes's own record, and copies without home paths ----
    dump('events.json', {'task_events': events(), 'task_runs': q_db('SELECT * FROM task_runs'),
                         'tasks': q_db('SELECT * FROM tasks')})
    samples.close()
    report.write('END\n')
    report.close()
    host = socket.gethostname()

    def clean(s):
        s = s.replace(home, '~').replace(os.path.basename(home), 'USER')
        for h in (host, host.split('.')[0]):
            if h:
                s = s.replace(h, 'HOST')
        return s

    files = [(rw(n), n) for n in sorted(os.listdir(raw))]
    files += [(p, 'logs/' + os.path.basename(p)) for p in glob.glob(os.path.join(run, 'home', 'logs', '*.log'))]
    files += [(p, 'logs/kanban-' + os.path.basename(p)) for p in glob.glob(os.path.join(run, 'home', 'kanban', 'logs', '*'))]
    files.append((os.path.join(run, 'home', 'config.yaml'), 'config.yaml'))
    os.makedirs(os.path.join(run, 'logs'), exist_ok=True)
    for src, dst in files:
        if os.path.isfile(src):
            with open(src, errors='replace') as f, open(os.path.join(run, dst), 'w') as g:
                g.write(clean(f.read()))
