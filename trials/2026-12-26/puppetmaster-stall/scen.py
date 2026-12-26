#!/usr/bin/env python3
"""One fault case. usage: scen.py CASE VERSION LABEL. Signals only processes this run started, pid and start time compared."""
import glob, json, os, signal, sqlite3, subprocess, sys, time
L = '$LAB'
case, ver, label = sys.argv[1:4]
D = '%s/runs/scen/%s-v%s-%s' % (L, case, ver, label)
for d in ('', 'ws', 'home', 'tmp'):
    os.makedirs(os.path.join(D, d), exist_ok=bool(d))
PY = '%s/v%s/bin/python' % (L, ver)
PM = '%s/v%s/bin/puppetmaster' % (L, ver)
ENV = {'HOME': D + '/home', 'TMPDIR': D + '/tmp', 'PUPPETMASTER_STATE_DIR': D + '/state', 'DO_NOT_TRACK': '1',
       'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'PYTHONDONTWRITEBYTECODE': '1'}
NAP = 30 if case.startswith(('D', 'E')) else 5
open(D + '/step.sh', 'w').write('echo "start $$" >> "%s/steps"; sleep %d; echo "end $$" >> "%s/steps"\n' % (D, NAP, D))
json.dump({'goal': 'toy', 'workers': [{'role': 'B', 'instruction': 'run the step', 'adapter': 'shell',
           'payload': {'command': ['/bin/sh', D + '/step.sh'], 'cwd': D + '/ws', 'timeout_seconds': 60}}]},
          open(D + '/cfg.json', 'w'))
subprocess.run(['git', '-C', D + '/ws', 'init', '-q'], env=ENV, check=True)
T0 = time.time()
rec = {'case': case, 'version': ver, 'label': label, 'log': []}
own = {}  # pid -> start time


def say(text):
    rec['log'].append('%.1f %s' % (time.time() - T0, text))


def table():
    out = subprocess.run(['/bin/ps', '-axo', 'pid=,ppid=,stat=,lstart=,command='], capture_output=True, text=True).stdout
    rows = {}
    for line in out.splitlines():
        p = line.split(None, 8)
        if len(p) == 9:
            rows[int(p[0])] = (int(p[1]), p[2], ' '.join(p[3:8]), p[8])
    return rows


def discover():
    rows = table()
    for _ in range(6):
        for pid, (ppid, _s, start, _c) in rows.items():
            if pid not in own and ppid in own and rows.get(ppid, (0, '', None))[2] == own[ppid]:
                own[pid] = start
    return rows


def alive(pid):
    row = table().get(pid)
    return bool(row and row[2] == own.get(pid) and not row[1].startswith('Z'))


def sig(pid, s, what):
    if alive(pid):
        os.kill(pid, s)
        say('%s %s pid %d' % (signal.Signals(s).name, what, pid))
        return True
    say('not signalled, already gone: %s %d' % (what, pid))
    return False


def start(argv, name):
    p = subprocess.Popen(argv, cwd=D + '/ws', env=ENV, stdin=subprocess.DEVNULL, stdout=open(D + '/%s.out' % name, 'w'),
                         stderr=subprocess.STDOUT, start_new_session=True)
    row = table().get(p.pid)
    if row:
        own[p.pid] = row[2]
    return p


def steps():
    try:
        return open(D + '/steps').read().split('\n')[:-1]
    except FileNotFoundError:
        return []


def wait(test, seconds):
    end = time.time() + seconds
    while time.time() < end:
        discover()
        if test():
            return True
        time.sleep(0.2)
    return False


def lockfiles():
    return sorted(glob.glob(D + '/state/jobs/*/held_claims/*.lock'))


def holders(tag):
    for f in lockfiles():
        r = subprocess.run(['/usr/sbin/lsof', '-t', f], capture_output=True, text=True)
        rows = table()
        rec[tag] = [('worker' if 'worker_runtime' in rows.get(int(x), (0, '', '', ''))[3] else
                     rows.get(int(x), (0, '', '', '?'))[3][-60:]) for x in r.stdout.split()]
    rec[tag + '_lockfiles'] = len(lockfiles())


def adopt():
    job = os.path.basename(glob.glob(D + '/state/jobs/*')[0])
    code = ('from puppetmaster.orchestrator import Orchestrator as O\n'
            'from puppetmaster.store_factory import create_store\n'
            'r = O(create_store("sqlite", %r)).adopt(%r)\nprint("adopt returned", r)\n' % (D + '/state', job))
    say('adopt() of job ' + job)
    return start([PY, '-I', '-c', code], 'adopt'), job


def recover_cli(job, tag):
    r = subprocess.run([PM, 'recover', job], env=ENV, cwd=D + '/ws', capture_output=True, text=True, timeout=60)
    rec[tag] = (r.stdout + r.stderr).strip()[:400]


try:
    run = start([PM, 'run', 'toy', '--config', D + '/cfg.json'], 'run')
    if not wait(lambda: len(steps()) >= 1, 60):
        raise RuntimeError('the step never started')
    cmd = int(steps()[0].split()[1])
    discover()
    rows = table()
    workers = [p for p, r in rows.items() if r[0] == run.pid and 'worker_runtime' in r[3]]
    if len(workers) != 1 or cmd not in own:
        raise RuntimeError('worker or command not identified: %s %s' % (workers, cmd in own))
    worker = workers[0]
    say('coordinator %d worker %d command %d' % (run.pid, worker, cmd))
    last = run
    if case == 'A' or case == 'B':
        target = run.pid if case == 'A' else worker
        sig(target, signal.SIGSTOP, 'coordinator' if case == 'A' else 'worker')
        time.sleep(25)
        rec['during'] = steps()
        sig(target, signal.SIGCONT, 'coordinator' if case == 'A' else 'worker')
    elif case == 'C':
        sig(run.pid, signal.SIGSTOP, 'coordinator')
        time.sleep(1)
        sig(worker, signal.SIGKILL, 'worker')
        time.sleep(24)
        rec['during'] = steps()
        rec['command_alive_before_resume'] = alive(cmd)
        sig(run.pid, signal.SIGCONT, 'coordinator')
    else:
        time.sleep(1)
        holders('holders_running')
        sig(run.pid, signal.SIGKILL, 'coordinator')
        run.wait(timeout=10)
        if case in ('D2', 'E'):
            sig(worker, signal.SIGKILL, 'worker')
        if case == 'E':
            sig(cmd, signal.SIGKILL, 'command shell')
        time.sleep(1)
        holders('holders_after_kill')
        rec['command_alive_after_kill'] = alive(cmd)
        if case == 'D1':
            time.sleep(7)
            job = os.path.basename(glob.glob(D + '/state/jobs/*')[0])
            recover_cli(job, 'recover_cli')
        else:
            time.sleep(7)
        rec['command_alive_before_adopt'] = alive(cmd)
        last, job = adopt()
    rec['ended_in_time'] = wait(lambda: last.poll() is not None, 150)
    rec['exit'] = last.poll()
    say('end of %s, exit %s' % ('adopt' if last is not run else 'run', rec['exit']))
    wait(lambda: False, 2)
    rec['first_command_alive_at_end'] = alive(cmd)
except Exception as e:
    rec['harness_error'] = '%s: %s' % (type(e).__name__, e)
finally:
    discover()
    left = [p for p in own if alive(p)]
    rec['left_over'] = [table().get(p, (0, '', '', ''))[3][-80:] for p in left]
    for p in left:
        sig(p, signal.SIGCONT, 'left over')
        sig(p, signal.SIGKILL, 'left over')

rec['steps'] = steps()
rec['starts'] = sum(x.startswith('start') for x in steps())
rec['ends'] = sum(x.startswith('end') for x in steps())
rec['lockfiles_at_end'] = len(lockfiles())
try:
    c = sqlite3.connect('file:%s/state/state.sqlite3?mode=ro' % D, uri=True)
    rec['task_status'] = [json.loads(r[0]).get('status') for r in c.execute('SELECT data FROM tasks')]
    rec['job_status'] = [json.loads(r[0]).get('status') for r in c.execute('SELECT data FROM jobs')]
    ev = [r[0] for r in c.execute('SELECT event FROM events ORDER BY id')]
    rec['claimed'] = ev.count('task.claimed')
    rec['recovered'] = ev.count('task.recovered')
    c.close()
except Exception as e:
    rec['db_error'] = str(e)
rec['wall_s'] = round(time.time() - T0, 1)
json.dump(rec, open(D + '/record.json', 'w'), indent=1)
os.makedirs(L + '/results', exist_ok=True)
brief = {k: rec.get(k) for k in ('case', 'version', 'label', 'starts', 'ends', 'exit', 'task_status', 'job_status',
         'recovered', 'holders_running', 'holders_after_kill', 'recover_cli', 'ended_in_time', 'wall_s', 'harness_error', 'left_over')
         if rec.get(k) is not None}
line = json.dumps(brief)
print(line)
open(L + '/results/scen.jsonl', 'a').write(line + '\n')
sys.exit(2 if 'harness_error' in rec else 0)
