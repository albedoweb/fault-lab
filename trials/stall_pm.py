#!/usr/bin/env python3
"""Second check of the stall: one run for Puppetmaster. Signals and lists only processes it started (pgrep -P from the coordinator).
usage: STALL_LAB=... STALL_PYTHON=... stall_pm.py --after S --freeze F --how all-coord-first|all-workers-first|group --cmd C [--timeout T]"""
import argparse, json, os, signal, sqlite3, subprocess, sys, time
L = os.environ['STALL_LAB']   # an empty folder for the runs
VPY = os.environ['STALL_PYTHON']   # the python of a venv with puppetmaster-ai installed
ap = argparse.ArgumentParser()
ap.add_argument('--after', type=float, default=0.5)   # seconds after the command started
ap.add_argument('--freeze', type=float, required=True)
ap.add_argument('--how', default='all-coord-first', choices=['all-coord-first', 'all-workers-first', 'group'])
ap.add_argument('--cmd', type=float, default=5)        # how long the command works
ap.add_argument('--timeout', type=int)                 # payload.timeout_seconds (default: none, the adapter's 30 s)
a = ap.parse_args()
d = os.path.join(L, 'pm', 'run-%s-%s-a%g-f%g-c%g%s' % (time.strftime('%H%M%S', time.gmtime()), a.how, a.after, a.freeze, a.cmd, '-t%d' % a.timeout if a.timeout else ''))
ws, st, home = d + '/ws', d + '/state', d + '/home'
for x in (ws, st, home, d + '/tmp'):
    os.makedirs(x)
subprocess.run(['git', '-C', ws, 'init', '-q'], check=True)
open(d + '/cmd.py', 'w').write('''import os, sys, time
d = %r
def led(e):
    open(d + '/ledger', 'a').write('%%f %%s %%d\\n' %% (time.time(), e, os.getpid()))
led('start'); time.sleep(%r); open(d + '/effects', 'a').write('effect\\n'); led('end-exit0')
''' % (d, a.cmd))
payload = {'command': ['/usr/bin/python3', d + '/cmd.py'], 'cwd': ws}
if a.timeout:
    payload['timeout_seconds'] = a.timeout
json.dump({'goal': 'toy', 'workers': [{'role': 'B', 'instruction': 'run the step', 'adapter': 'shell', 'payload': payload}]}, open(d + '/cfg.json', 'w'))
env = {'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'HOME': home, 'TMPDIR': d + '/tmp', 'LANG': 'en_US.UTF-8', 'DO_NOT_TRACK': '1',
       'PYTHONDONTWRITEBYTECODE': '1', 'PUPPETMASTER_STATE_DIR': st, 'PYTHONPATH': os.path.join(os.path.dirname(os.path.abspath(__file__)), 'trace'), 'SC_TRACE': d + '/trace.jsonl'}
proc = subprocess.Popen([VPY, '-m', 'puppetmaster', 'run', 'toy', '--config', d + '/cfg.json'], cwd=ws, env=env, stdin=subprocess.DEVNULL,
                        stdout=open(d + '/out', 'w'), stderr=open(d + '/err', 'w'), start_new_session=True)
known = {}

def start_of(pid):
    return subprocess.run(['/bin/ps', '-o', 'lstart=', '-p', str(pid)], capture_output=True, text=True).stdout.strip()

def add(pid):
    s = start_of(pid)
    if s:
        known.setdefault(pid, s)

def discover():
    todo = list(known)
    while todo:
        p = todo.pop()
        if start_of(p) != known[p]:
            continue
        for c in subprocess.run(['/usr/bin/pgrep', '-P', str(p)], capture_output=True, text=True).stdout.split():
            if int(c) not in known:
                add(int(c)); todo.append(int(c))

def info(pid):
    return subprocess.run(['/bin/ps', '-o', 'stat=,pgid=,ppid=', '-p', str(pid)], capture_output=True, text=True).stdout.split()

def send(pid, sig):
    if start_of(pid) == known.get(pid):
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            pass

def ledger():
    try:
        return [l.split() for l in open(d + '/ledger')]
    except OSError:
        return []

res = {'args': vars(a)}
stopped = []
try:
    add(proc.pid)
    t = time.time()
    while not ledger():
        if time.time() - t > 30 or proc.poll() is not None:
            raise SystemExit('the command never started: ' + open(d + '/err').read()[-800:])
        time.sleep(0.05)
    start = float(ledger()[0][0])
    time.sleep(max(0, start + a.after - time.time()))
    discover()
    res['tree'] = {p: info(p) for p in known}
    res['frozen_at'] = time.time()
    if a.how == 'group':  # what Ctrl-Z does: the job's process group, here our own new session (leader = the coordinator)
        os.killpg(proc.pid, signal.SIGSTOP)
    else:
        for _ in range(3):
            discover()
            for p in known:
                stopped.append(p); send(p, signal.SIGSTOP)
    time.sleep(0.3)
    res['states_frozen'] = {p: info(p) for p in known}
    time.sleep(a.freeze - 0.3)
    res['effects_at_wake'] = open(d + '/effects').read().count('effect') if os.path.exists(d + '/effects') else 0
    res['woken_at'] = time.time()
finally:
    if a.how == 'group':
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGCONT)
    else:
        order = list(dict.fromkeys(stopped))  # discovery order: coordinator first
        if a.how == 'all-workers-first':
            order.reverse()
        for p in order:
            send(p, signal.SIGCONT)
try:
    proc.wait(timeout=240)
    res['exit'] = proc.returncode
except subprocess.TimeoutExpired:
    res['exit'] = 'timeout'
finally:
    discover()
    for p in known:
        if info(p) and not info(p)[0].startswith('Z'):
            send(p, signal.SIGCONT); send(p, signal.SIGKILL)
db = st + '/state.sqlite3'
c = sqlite3.connect('file:%s?mode=ro' % db, uri=True)
ev = [(i, at, e, json.loads(p)) for i, at, e, p in c.execute('select id,at,event,payload from events order by id')]
json.dump(ev, open(d + '/events.json', 'w'))
row = lambda t: [json.loads(x) for (x,) in c.execute('select data from %s' % t)]
res['effects'] = open(d + '/effects').read().count('effect')
res['starts'] = sum(1 for l in ledger() if l[1] == 'start')
res['tasks'] = [(x['role'], x['status'], x.get('attempts')) for x in row('tasks')]
res['runs'] = [x.get('status') for x in row('runs')]
res['artifacts'] = [(x.get('type'), (x.get('payload') or {}).get('result')) for x in row('artifacts')]
job = row('jobs')[-1]
res['job'] = job.get('status')
res['lease_events'] = [e for i, at, e, p in ev if e in ('task.recovered', 'worker.lease_lost', 'job.stalled')]
c.close()
for name, cmd in (('status', ['status', job['id']]), ('show', ['show', job['id']])):
    r = subprocess.run([VPY, '-m', 'puppetmaster', *cmd], cwd=ws, env={k: v for k, v in env.items() if k not in ('SC_TRACE', 'PYTHONPATH')}, capture_output=True, text=True, timeout=60)
    open(d + '/' + name + '.txt', 'w').write(r.stdout + r.stderr)
tl = []
for l in open(d + '/trace.jsonl'):
    x = json.loads(l)
    who = 'coord' if x['pid'] == proc.pid else 'worker'
    rel = x['wall'] - res['frozen_at']
    w = x['what']
    if rel > -1 and (rel > a.freeze - 1.5 or 'recover' not in w):
        tl.append('%8.3f mono%+9.3f %-6s %s %s' % (rel, x['mono'], who, w, x.get('result', '') if w.endswith('exit') else ''))
base = None
open(d + '/timeline.txt', 'w').write('\n'.join(tl))
json.dump(res, open(d + '/result.json', 'w'), indent=1)
print(os.path.basename(d), json.dumps({k: res[k] for k in ('exit', 'effects_at_wake', 'effects', 'starts', 'tasks', 'runs', 'job', 'lease_events')}))
