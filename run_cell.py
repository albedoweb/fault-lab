#!/usr/bin/env python3
"""run_cell.py: run one cell (system, fault) from a clean state to verdict.json, timing each phase.

    FAULT_LAB=<scratch dir> python3 run_cell.py --system multica --fault none|F3 [--label trial]

Phases: setup (clean workspace, fault spec, database restore), service start, fault run (the scripted parent drives
the graph, then the system's own status is read), oracle, cleanup (stop only the processes this run started, check
they are gone, write the record). Run folder: $FAULT_LAB/runs/<run-id>/ (everything); a sanitised copy of the record
files (no binaries, no databases, no unrelated processes, no absolute home paths) goes to runs/<run-id>/ in this
repository.
"""
import argparse
import datetime
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(REPO, 'adapters', 'multica'))

CLAIMS = {('multica', 'F3'): 'mul-f3-1'}
FAULT_SPECS = {
    'none': None,
    'F3': {'fault': 'F3', 'node': 'B', 'attempt': 1, 'params': {}},
}
# Files that are copied into the repository (sanitised). Logs of the systems stay in scratch.
COPY_FILES = ['run.json', 'ledger.jsonl', 'fault.json', 'status.json', 'verdict.json', 'driver.json',
              'processes.json', 'workspace.json']


def sh(*a, **k):
    return subprocess.run(a, capture_output=True, text=True, **k)


def ps_table():
    r = sh('ps', '-axo', 'pid=,pgid=,ppid=,stat=,command=')
    return r.stdout


def alive(pid):
    r = sh('ps', '-o', 'stat=', '-p', str(pid))
    s = r.stdout.strip()
    return bool(s) and not s.startswith('Z')


def sanitize(text, lab):
    text = text.replace(lab, '$FAULT_LAB')
    home = os.path.expanduser('~')
    text = text.replace(home, '~')
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--system', default='multica', choices=['multica'])
    ap.add_argument('--fault', required=True, choices=sorted(FAULT_SPECS))
    ap.add_argument('--label', default='trial')
    a = ap.parse_args()
    lab = os.environ.get('FAULT_LAB')
    if not lab:
        raise SystemExit('set FAULT_LAB to the scratch directory (holds multica/, runs/)')
    import adapter  # noqa: E402

    t_total = time.time()
    phases = {}
    started = datetime.datetime.now(datetime.timezone.utc)
    run_id = '%s-%s-%s-%s' % (a.label, a.system, a.fault.lower(), started.strftime('%Y%m%dT%H%M%SZ'))
    run_dir = os.path.join(lab, 'runs', run_id)
    ws = os.path.join(run_dir, 'ws')
    notes = []

    # ---- setup ------------------------------------------------------------------------------------------------
    t = time.time()
    os.makedirs(os.path.join(run_dir, 'prompts'))
    os.makedirs(ws)
    gi = ['-c', 'user.name=fault-lab', '-c', 'user.email=fault-lab@example.invalid']
    sh('git', '-C', ws, 'init', '-q', '-b', 'main')
    with open(os.path.join(ws, 'README.md'), 'w') as f:
        f.write('toy repository for one run\n')
    sh('git', '-C', ws, *gi, 'add', 'README.md')
    sh('git', '-C', ws, *gi, 'commit', '-q', '-m', 'toy repository')
    spec = FAULT_SPECS[a.fault]
    if spec:
        with open(os.path.join(run_dir, 'fault.json'), 'w') as f:
            json.dump(spec, f)
    with open(os.path.join(run_dir, 'ps_before.txt'), 'w') as f:
        f.write(ps_table())
    ad = adapter.Multica(run_dir, ws)
    ad.restore_db()
    phases['setup'] = time.time() - t

    issues, dlog, status, verdict = {}, [], {}, {}
    start_failed = None
    try:
        # ---- service start --------------------------------------------------------------------------------------
        t = time.time()
        try:
            ad.start_services()
        except Exception as e:  # harness failure, not a result
            start_failed = repr(e)
        phases['service_start'] = time.time() - t

        # ---- fault run ------------------------------------------------------------------------------------------
        t = time.time()
        if not start_failed:
            ledger_path = os.path.join(run_dir, 'ledger.jsonl')

            def ledger_events():
                try:
                    with open(ledger_path) as f:
                        return [json.loads(x) for x in f if x.strip()]
                except FileNotFoundError:
                    return []

            issues, dlog = ad.drive(ledger_events)
            status = ad.read_status(issues)
        phases['fault_run'] = time.time() - t
        with open(os.path.join(run_dir, 'status.json'), 'w') as f:
            json.dump(status, f, indent=2, sort_keys=True)
        with open(os.path.join(run_dir, 'driver.json'), 'w') as f:
            json.dump({'issues': {n: {'id': i['id'], 'identifier': i.get('identifier')} for n, i in issues.items()},
                       'log': dlog}, f, indent=2)

        # ---- oracle ---------------------------------------------------------------------------------------------
        t = time.time()
        if not start_failed:
            r = sh(sys.executable, os.path.join(REPO, 'oracle', 'oracle.py'), '--run-dir', run_dir, '--workspace', ws,
                   '--fault', a.fault, '--system', a.system, '--claim-quote-id', CLAIMS.get((a.system, a.fault), ''))
            if r.returncode:
                notes.append('oracle crashed: ' + r.stderr[-500:])
        else:
            with open(os.path.join(run_dir, 'verdict.json'), 'w') as f:
                json.dump({'fault': a.fault, 'system': a.system, 'oracle': 'INCONCLUSIVE',
                           'evidence': {'reason': 'service start failed: ' + start_failed}}, f, indent=2)
        phases['oracle'] = time.time() - t
    finally:
        # ---- cleanup --------------------------------------------------------------------------------------------
        t = time.time()
        notes += ad.stop_services()
        # leftovers: recorded service pids, worker pids from the ledger, anyone in a recorded process group
        leftovers = []
        pgids = {p['pgid'] for p in ad.procs}
        pids = {p['pid']: p['name'] for p in ad.procs}
        try:
            with open(os.path.join(run_dir, 'ledger.jsonl')) as f:
                for line in f:
                    e = json.loads(line)
                    if e.get('event') == 'start':
                        pids[e['pid']] = 'worker-' + e['node']
                        pgids.add(e['pgid'])
        except FileNotFoundError:
            pass
        after = ps_table()
        with open(os.path.join(run_dir, 'ps_after.txt'), 'w') as f:
            f.write(after)
        for line in after.splitlines():
            parts = line.split(None, 4)
            if len(parts) >= 4 and parts[3][0] != 'Z':
                pid, pgid = int(parts[0]), int(parts[1])
                if pid in pids or (pgid in pgids and pgid > 1):
                    leftovers.append({'pid': pid, 'pgid': pgid, 'stat': parts[3],
                                      'command': sanitize(parts[4] if len(parts) > 4 else '', lab)[:200]})
        phases['cleanup'] = time.time() - t
        if leftovers:
            notes.append('PROCESSES STILL ALIVE after cleanup (not escalated): %s' % leftovers)
        with open(os.path.join(run_dir, 'processes.json'), 'w') as f:
            json.dump({'started_by_run': ad.procs, 'leftover_after_cleanup': leftovers,
                       'process_count_before': len(open(os.path.join(run_dir, 'ps_before.txt')).read().splitlines()),
                       'process_count_after': len(after.splitlines())}, f, indent=2)

    # ---- record ---------------------------------------------------------------------------------------------------
    phases['total'] = time.time() - t_total
    slow = max((k for k in phases if k != 'total'), key=lambda k: phases[k])
    files = {}
    outd = os.path.join(ws, 'out')
    if os.path.isdir(outd):
        for n in sorted(os.listdir(outd)):
            with open(os.path.join(outd, n)) as f:
                files[n] = f.read()
    with open(os.path.join(run_dir, 'workspace.json'), 'w') as f:
        json.dump({'out_files': files, 'git_log': sh('git', '-C', ws, 'log', '--oneline').stdout,
                   'git_status': sh('git', '-C', ws, 'status', '--porcelain').stdout}, f, indent=2)
    try:
        with open(os.path.join(run_dir, 'verdict.json')) as f:
            verdict = json.load(f)
    except Exception:
        verdict = {}
    head = sh('git', '-C', REPO, 'rev-parse', 'HEAD').stdout.strip()
    dirty = bool(sh('git', '-C', REPO, 'status', '--porcelain', '--', 'fw', 'oracle', 'adapters', 'run_cell.py').stdout.strip())
    rj = {'run_id': run_id, 'label': a.label, 'counted': False, 'system': a.system, 'fault': a.fault,
          'started_utc': started.isoformat(), 'harness_commit': head, 'harness_dirty': dirty,
          'versions': ad.versions(), 'build_note': 'lab build of Multica main, not the pinned tag; trial run, not a counted result',
          'host': {'os': platform.platform(), 'python': platform.python_version()},
          'phases_s': {k: round(v, 3) for k, v in phases.items()}, 'slowest_phase': slow,
          'oracle': verdict.get('oracle'), 'status_text': verdict.get('status_text'), 'notes': notes}
    with open(os.path.join(run_dir, 'run.json'), 'w') as f:
        json.dump(rj, f, indent=2)

    dest = os.path.join(REPO, 'runs', run_id)
    os.makedirs(dest, exist_ok=True)
    for n in COPY_FILES:
        p = os.path.join(run_dir, n)
        if os.path.exists(p):
            with open(p) as f:
                txt = sanitize(f.read(), lab)
            with open(os.path.join(dest, n), 'w') as f:
                f.write(txt)
    pd = os.path.join(run_dir, 'prompts')
    if os.path.isdir(pd):
        os.makedirs(os.path.join(dest, 'prompts'), exist_ok=True)
        for n in os.listdir(pd):
            with open(os.path.join(pd, n)) as f:
                txt = sanitize(f.read(), lab)
            with open(os.path.join(dest, 'prompts', n), 'w') as f:
                f.write(txt)
    print(json.dumps({'run_id': run_id, 'oracle': rj['oracle'], 'status_text': rj['status_text'],
                      'phases_s': rj['phases_s'], 'slowest': slow, 'notes': notes}, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
