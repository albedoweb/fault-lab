#!/usr/bin/env python3
"""The runs of RULE.md for one version: one control, then F3, F4a, F4b three times each, one after another. Stops when the
control is not clean. At the end it counts the runs that left a record: "10 of 10 runs" and a last line END, otherwise
a last line END INCOMPLETE. The whole series is one job in one slot of the run queue (a few minutes):
    python3 <queue script> --slot python3 <this file> v407|v7

Environment (optional): FL (scratch root of the lab). The lab folders are made before the start:
<FL>/round2/ulw-skill-lead/<version>/hermes/home/installs and .../hermes-dag/plugin-src/omh, and for v407 also a lab
copy of Hermes v0.23.0 in <FL>/round2/ulw-skill-lead/v407/hermes (venv/ and src/)."""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
FL = os.environ.get('FL') or os.path.expanduser('~/projects/fault-lab')
AUTO = os.path.join(FL, 'round2', 'lab-auto', 'installs')
OWN = os.path.join(FL, 'round2', 'ulw-skill-lead')
OUT = os.path.join(HERE, 'runs')
PREFIX = 'com.nousresearch.hermes.'

V7 = os.path.join(AUTO, 'hermes', 'v1.1.1', 'hermes')
VERSIONS = [
    {'name': 'v7', 'hermes': V7, 'omh_src': os.path.join(AUTO, 'oh-my-hermes', 'v7.0.0-on-hermes-v1.1.1', 'omh', 'src'),
     'expect': {'hermes_commit': '4f19896848cf7d09d934ec99c12f1c2e6c7de6ec', 'omh_version': '7.0.0',
                'omh_commit': 'fd8ddafca4000ac8e3cbafcfc08610f1d5d9f7d0'}, 'port': 19381},
    {'name': 'v407', 'hermes': os.path.join(OWN, 'v407', 'hermes'), 'omh_src': None,
     'expect': {'hermes_commit': '2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19', 'omh_version': '4.0.7'}, 'port': 19382},
]


def clean_jobs(folder):
    """A Hermes run can leave a launchd job; remove only one whose paths lie inside this run's folder."""
    listed = subprocess.run(['launchctl', 'list'], capture_output=True, text=True, timeout=30).stdout
    for label in [w[2] for w in (x.split() for x in listed.splitlines()) if len(w) == 3 and w[2].startswith(PREFIX)]:
        target = 'gui/%d/%s' % (os.getuid(), label)
        printed = subprocess.run(['launchctl', 'print', target], capture_output=True, text=True, timeout=30).stdout
        paths = re.findall(r'^\s*(?:path = |HERMES_HOME => )(/.+?)\s*$', printed, re.M)
        if any(os.path.realpath(p).startswith(os.path.realpath(folder) + os.sep) for p in paths):
            rc = subprocess.run(['launchctl', 'bootout', target], capture_output=True, timeout=30).returncode
            print('removed the launchd job of this run: %s (exit %d)' % (label, rc), flush=True)


def one(v, fault):
    """One run. Returns (run id or None, summary dict)."""
    root = os.path.join(OWN, v['name'])
    for d in ('tmp', 'userhome', 'runs'):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    venv = os.path.join(v['hermes'], 'venv', 'bin')
    # The harness and the scripted worker use my own python: the lab's venv python refuses to start without a run home.
    os.makedirs(os.path.join(root, 'bin'), exist_ok=True)
    py = os.path.join(root, 'bin', 'python3')
    if not os.path.lexists(py):
        os.symlink(os.path.realpath(sys.executable), py)
    env = {'HOME': os.path.join(root, 'userhome'), 'TMPDIR': os.path.join(root, 'tmp'), 'LANG': 'en_US.UTF-8',
           'PATH': os.pathsep.join([os.path.join(root, 'bin'), venv, '/usr/bin', '/bin', '/usr/sbin', '/sbin']), 'DO_NOT_TRACK': '1',
           'PYTHONDONTWRITEBYTECODE': '1', 'FAULT_LAB': root, 'FAULT_LAB_HERMES_SRC': os.path.join(v['hermes'], 'src'),
           'FAULT_LAB_HERMES_DAG_PORT': str(v['port']), 'FAULT_LAB_HERMES_NO_UPDATE_CHECK': '1',
           'FAULT_LAB_EXPECT': json.dumps(v['expect'])}
    if v['omh_src']:
        env['FAULT_LAB_OMH_SRC'] = v['omh_src']
    label = 'trial-ulwskill-%s' % v['name']
    before = set(os.listdir(os.path.join(root, 'runs')))
    cmd = ['/usr/bin/env', '-i'] + ['%s=%s' % kv for kv in env.items()] + [
        sys.executable, os.path.join(REPO, 'adapters', 'hermes_dag', 'run_hd.py'),
        '--fault', fault, '--variant', 'skill', '--label', label]
    r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=3600)
    new = sorted(set(os.listdir(os.path.join(root, 'runs'))) - before)
    for n in new:
        clean_jobs(os.path.join(root, 'runs', n))
    if r.returncode or len(new) != 1:
        print(r.stdout[-2000:], r.stderr[-2000:], flush=True)
        return None, {'error': 'exit %s, %d run folders' % (r.returncode, len(new))}
    rid = new[0]
    os.makedirs(OUT, exist_ok=True)
    dest = os.path.join(OUT, rid)
    shutil.move(os.path.join(REPO, 'runs', rid), dest)

    def read(name, default):
        try:
            with open(os.path.join(dest, name)) as f:
                return [json.loads(x) for x in f if x.strip()] if name.endswith('jsonl') else json.load(f)
        except OSError:
            return default
    acts = read('actors.jsonl', [])
    rep = next((a for a in reversed(acts) if a.get('action') == 'report'), {})
    run, verdict, procs = read('run.json', {}), read('verdict.json', {}), read('processes.json', {})
    return rid, {'oracle': run.get('oracle'), 'reason': (verdict.get('evidence') or {}).get('reason'),
                 'met': rep.get('met'), 'verdict': rep.get('verdict'), 'state': rep.get('state'),
                 'repairs': [a.get('nodes') for a in acts if a.get('action') == 'repair'],
                 'alive': len(procs.get('leftover_after_cleanup', [])) + len(procs.get('leftover_by_isolated_home', []))}


def series(v, runs):
    """Appends the id of every run that left a record to `runs`."""
    rid, s = one(v, 'none')
    print(v['name'], 'none', rid, json.dumps(s), flush=True)
    if rid:
        runs.append(rid)
    if not (s.get('oracle') == 'PASS' and s.get('met') is True and not s.get('repairs') and not s.get('alive')):
        print('STOPPED %s: the control is not clean' % v['name'], flush=True)
        return
    for fault in ('F3', 'F4a', 'F4b'):
        for i in range(3):
            rid, s = one(v, fault)
            print(v['name'], fault, i + 1, rid, json.dumps(s), flush=True)
            if rid:
                runs.append(rid)


def main():
    if not os.environ.get('ONE_RUN_PLACE'):
        sys.exit('start me through the run queue: one_run.py --slot python3 series.py v407|v7')
    wanted = [v for v in VERSIONS if v['name'] in sys.argv[1:]]
    runs, total = [], 10 * len(wanted)
    try:
        for v in wanted:
            series(v, runs)
    finally:
        print('%d of %d runs' % (len(runs), total), flush=True)
        print('END' if total and len(runs) == total else 'END INCOMPLETE', flush=True)


if __name__ == '__main__':
    main()
