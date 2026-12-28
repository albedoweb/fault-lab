#!/usr/bin/env python3
"""One run of one of our reports: run.py FINDING(331|332|338) VERSION N [--dry]. Seen on macOS with Python 3.15 (3.15.2).
Run it under run-lock/one_run.py. --dry checks files and versions and starts no lab binary.
Verdict BAD = the reported fault is there, GOOD = it is not, INVALID = the steps did not happen as meant."""
import glob, json, os, re, resource, signal, subprocess, sys, time
from verdict import judge

M = os.path.dirname(os.path.abspath(__file__))
R = os.path.dirname(os.path.dirname(M))
VENV = {'1.56.3': R + '/lab-auto/installs/puppetmaster/v1.56.3/venv', '1.57.5': R + '/lab-pm338/v1.57.5', '1.58.0': R + '/lab-pm338/v1.58.0'}
LIMIT = {'331': 90, '332': 150, '338': 120}

finding, version, n = sys.argv[1:4]
dry = sys.argv[4:] == ['--dry']
venv, py = VENV[version], VENV[version] + '/bin/python'
script = '%s/repro%s.sh' % (M, finding)
found = [re.sub(r'.*puppetmaster_ai-(.*)\.dist-info', r'\1', p) for p in glob.glob(venv + '/lib/python*/site-packages/puppetmaster_ai-*.dist-info')]
assert found == [version] and os.path.exists(py) and os.path.exists(venv + '/bin/puppetmaster'), (found, venv)
subprocess.run(['/bin/bash', '-n', script], check=True)
if dry:
    print('dry: #%s on %s, script %s, limit %d s, install ok' % (finding, version, os.path.basename(script), LIMIT[finding]))
    sys.exit(0)


def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def table():
    out = subprocess.run(['/bin/ps', '-A', '-o', 'pid=,ppid=,uid=,lstart=,command='], capture_output=True, text=True, timeout=20,
                         env={'LC_ALL': 'C'}).stdout
    t = {}
    for line in out.splitlines():
        f = line.split(None, 8)
        if len(f) == 9:
            t[int(f[0])] = (int(f[1]), int(f[2]), ' '.join(f[3:8]), f[8])
    return t


def beside(t):
    """Other one_run.py processes that are running their command now (a waiting one has no child)."""
    mine, p = set(), os.getpid()
    while p in t and p not in mine:
        mine.add(p)
        p = t[p][0]
    queued = {p for p, v in t.items() if re.search(r'(?i)^\S*python[0-9.]* (-\S+ )*\S*one_run\.py ', v[3]) and p not in mine}
    return {t[v[0]][3][-160:] + ' -> ' + v[3][-160:] for v in t.values() if v[0] in queued and 'memory_pressure' not in v[3]}


D = '%s/runs/%s-%s-%s-%s' % (M, finding, version, n, time.strftime('%H%M%S', time.gmtime()))
os.makedirs(D + '/home')
os.mkdir(D + '/tmp')
H = D + '/home'
env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=H, CFFIXED_USER_HOME=H, TMPDIR=D + '/tmp', XDG_CONFIG_HOME=H + '/.config',
           XDG_DATA_HOME=H + '/.local/share', XDG_STATE_HOME=H + '/.local/state', XDG_CACHE_HOME=H + '/.cache', LANG='en_US.UTF-8',
           DO_NOT_TRACK='1', PYTHONDONTWRITEBYTECODE='1', PUPPETMASTER_PYPI_UPDATE_CHECK='0', GIT_CEILING_DIRECTORIES=M + '/runs',
           D=D, PY=py, PM=venv + '/bin/puppetmaster', RUNROOT=D)
t = table()
uid = os.getuid()
nproc = sum(v[1] == uid for v in t.values()) + 400


def limits():
    for what, value in ((resource.RLIMIT_NPROC, nproc), (resource.RLIMIT_FSIZE, 50 << 20), (resource.RLIMIT_CPU, 120)):
        hard = resource.getrlimit(what)[1]
        value = value if hard == resource.RLIM_INFINITY else min(value, hard)
        resource.setrlimit(what, (value, hard))


rec = dict(finding=finding, version=version, n=n, note='seen on macOS with Python 3.15', start=now(),
           macos=subprocess.run(['/usr/bin/sw_vers', '-productVersion'], capture_output=True, text=True).stdout.strip(),
           python=subprocess.run([py, '--version'], capture_output=True, text=True, env=env, timeout=30).stdout.strip(),
           ONE_RUN_PLACE=os.environ.get('ONE_RUN_PLACE', 'none'), folder=D)
others, why, mine = beside(t), '', {}


def stop(*_):
    raise KeyboardInterrupt


signal.signal(signal.SIGTERM, stop)


def track():
    """Adds to mine {pid: start time} the descendants of my processes, and what names this run's folder."""
    t = table()
    while True:
        new = {p: v[2] for p, v in t.items() if p not in mine and p != os.getpid() and
               ((v[0] in mine and v[0] in t and t[v[0]][2] == mine[v[0]]) or (v[0] == 1 and v[1] == os.getuid() and D + "/" in v[3]))}
        if not new:
            return t
        mine.update(new)


def alive(t):
    return [p for p, s in mine.items() if p in t and t[p][2] == s]


out = open(D + '/out.txt', 'w')
args = ['25'] if finding == '338' else []
child = subprocess.Popen(['/bin/bash', script] + args, env=env, cwd=D, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                         process_group=0, preexec_fn=limits)
try:
    mine[child.pid] = table()[child.pid][2]
    end, looked = time.time() + LIMIT[finding], 0
    while child.poll() is None:
        t = track()
        if time.time() - looked > 3:
            looked = time.time()
            others |= beside(t)
            size = sum(os.lstat(os.path.join(a, f)).st_size for a, _, fs in os.walk(D) for f in fs if os.path.exists(os.path.join(a, f)))
            if size > 200 << 20:
                why = 'folder over 200 MB'
        if len(alive(t)) > 60:
            why = 'over 60 processes'
        if time.time() > end:
            why = 'time limit'
        if why:
            break
        time.sleep(0.2)
except BaseException as e:
    why = 'runner: %r' % e
finally:
    t = track()
    others |= beside(t)
    left = alive(t)
    rec['left_over_killed'] = [[p, t[p][3][-120:]] for p in left if p != child.pid]
    for sig in (signal.SIGKILL, signal.SIGCONT):
        for p in alive(table()):
            try:
                os.kill(p, sig)
            except ProcessLookupError:
                pass
    child.wait(timeout=20)
    out.close()

status = open(D + '/status.json').read() if os.path.exists(D + '/status.json') else ''
verdict, seen = judge(finding, open(D + '/out.txt', errors='replace').read(), status, why)
rec.update(end=now(), verdict=verdict, seen=seen, stopped_because=why or None, beside=sorted(others) or 'no other one_run job seen')
json.dump(rec, open(D + '/record.json', 'w'), indent=1)
line = '#%s\t%s\t%s\t%s\t%s\tplace %s\tbeside %s\t%s..%s' % (finding, version, n, verdict, json.dumps(seen), rec['ONE_RUN_PLACE'],
                                                          'yes' if others else 'no', rec['start'], rec['end'])
open(M + '/results.tsv', 'a').write(line + '\n')
print(line, flush=True)
sys.exit(0 if verdict != 'INVALID' else 1)
