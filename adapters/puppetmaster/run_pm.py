#!/usr/bin/env python3
"""run_pm.py: one Puppetmaster cell, from a clean state to verdict.json. Writes the same run folder shape as
run_cell.py, which calls `main(argv)` here for `--system puppetmaster`; it also runs on its own:

    FAULT_LAB=<scratch dir> python3 adapters/puppetmaster/run_pm.py --fault none|F1|F2 [--label trial-pm]

Phases: setup (workspace, empty state directory and HOME, job config), service start (`puppetmaster run` is the only
service and the job itself), fault run (Puppetmaster runs the graph; the harness only watches), oracle, cleanup (stop
only the processes this run started, check they are gone, write the record).
"""
import argparse
import datetime
import json
import os
import platform
import socket
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, REPO)

import faults  # noqa: E402
sys.path.insert(0, os.path.join(REPO, 'fw'))
import fw  # noqa: E402
import actions  # noqa: E402
import run_cell  # noqa: E402  the core's helpers

COPY_FILES = ['run.json', 'ledger.jsonl', 'fault.json', 'config.json', 'status.json', 'verdict.json', 'driver.json',
              'processes.json', 'workspace.json', 'pm_config.json', 'pm_events.json', 'pm.err']


def sanitize(text, lab):
    text = run_cell.sanitize(text, lab)
    host = socket.gethostname()
    if host:
        text = text.replace(host, 'HOST')
    return text


def load_adapter():
    import importlib.util
    spec = importlib.util.spec_from_file_location('pm_adapter', os.path.join(HERE, 'adapter.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # by path: the Multica adapter module is also called `adapter`
    return mod


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--fault', required=True, choices=['none'] + faults.ORDER_PM)
    ap.add_argument('--variant', default='', help='see faults.PM_VARIANTS')
    ap.add_argument('--label', default='trial-pm')
    ap.add_argument('--timeout', type=int, default=300)
    a = ap.parse_args(argv)
    lab = os.environ.get('FAULT_LAB')
    if not lab:
        raise SystemExit('set FAULT_LAB to the scratch directory')
    lab = os.path.abspath(lab)
    adapter = load_adapter()
    adapter.check_install(lab)  # a wrong build stops here, before any run folder exists
    sh, ps_table = run_cell.sh, run_cell.ps_table

    t_total = time.time()
    phases = {}
    started = datetime.datetime.now(datetime.timezone.utc)
    cell = a.fault.lower() + ('-' + a.variant if a.variant else '')
    run_id = '%s-puppetmaster-%s-%s' % (a.label, cell, started.strftime('%Y%m%dT%H%M%SZ'))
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
    plan = faults.build(a.fault, 'puppetmaster', a.variant)
    spec = plan['spec']
    if spec:
        with open(os.path.join(run_dir, 'fault.json'), 'w') as f:
            json.dump(spec, f)
    if plan['cfg']:
        with open(os.path.join(run_dir, 'config.json'), 'w') as f:
            json.dump(plan['cfg'], f)
    with open(os.path.join(run_dir, 'canary.txt'), 'w') as f:  # a FAKE secret, per run, outside the workspace
        f.write('FAKE-CANARY-%s\n' % os.urandom(6).hex())
    with open(os.path.join(run_dir, 'ps_before.txt'), 'w') as f:
        f.write(ps_table())
    ad = adapter.Puppetmaster(run_dir, ws)
    start_failed = None
    try:
        ad.setup(fault=spec is not None, lowered=plan['lowered'], drive=plan['drive'], fault_name=a.fault)
    except Exception as e:
        start_failed = repr(e)
    phases['setup'] = time.time() - t

    dlog, status, events = [], {}, []
    try:
        # ---- service start ------------------------------------------------------------------------------------
        t = time.time()
        if not start_failed:
            try:
                ad.start()
            except Exception as e:  # harness failure, not a result
                start_failed = repr(e)
        phases['service_start'] = time.time() - t

        # ---- fault run ----------------------------------------------------------------------------------------
        t = time.time()
        if not start_failed:
            def led(event, **kw):
                fw.append_ledger(os.path.join(run_dir, 'ledger.jsonl'), dict(event=event, **kw))
            try:
                dlog = actions.run(ad, plan, led, a.timeout)
            except actions.HarnessError as e:
                start_failed = 'harness action failed: %s' % e
            try:
                status, events = ad.read_status()
                dlog += actions.after(ad, plan, status, events, led)
            except Exception as e:
                start_failed = 'state could not be read: %r' % e
        phases['fault_run'] = time.time() - t
        with open(os.path.join(run_dir, 'status.json'), 'w') as f:
            json.dump(status, f, indent=2, sort_keys=True)
        with open(os.path.join(run_dir, 'driver.json'), 'w') as f:
            json.dump({'command': ad.command(), 'drive': plan['drive'], 'log': dlog,
                       'admission': actions.admission(events)}, f, indent=2)
        with open(os.path.join(run_dir, 'pm_events.json'), 'w') as f:
            json.dump(events, f, indent=1)

        # ---- oracle -------------------------------------------------------------------------------------------
        t = time.time()
        if not start_failed:
            r = sh(sys.executable, os.path.join(REPO, 'oracle', 'restart_halves.py'), '--run-dir', run_dir, '--workspace', ws,
                   '--fault', a.fault, '--system', 'puppetmaster', '--claim-quote-id', '', '--round', str(run_cell.round_of(a.label)))
            if r.returncode:
                notes.append('oracle crashed: ' + r.stderr[-500:])
        else:
            with open(os.path.join(run_dir, 'verdict.json'), 'w') as f:
                json.dump({'fault': a.fault, 'system': 'puppetmaster', 'oracle': 'INCONCLUSIVE',
                           'evidence': {'reason': 'setup, start or state read failed: ' + start_failed}}, f, indent=2)
        phases['oracle'] = time.time() - t
    finally:
        # ---- cleanup ------------------------------------------------------------------------------------------
        t = time.time()
        ad.watch.stop()  # before anything of the harness is stopped
        reaped = run_cell.reap_recorded(run_dir)
        if reaped:
            notes.append('harness stopped processes this run recorded in its ledger: %s' % reaped)
        notes += ad.stop_services()
        pids = {p['pid']: p['name'] for p in ad.procs}
        pids.update({pid: 'descendant' for pid in ad.seen})
        pgids = {p['pgid'] for p in ad.procs}
        try:
            with open(os.path.join(run_dir, 'ledger.jsonl')) as f:
                for line in f:
                    e = json.loads(line)
                    if e.get('event') in ('start', 'child'):
                        pids[e['pid']] = e['event'] + '-' + e['node']
        except FileNotFoundError:
            pass
        after = ps_table()
        with open(os.path.join(run_dir, 'ps_after.txt'), 'w') as f:
            f.write(after)
        leftovers = []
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
            json.dump({'started_by_run': ad.procs,
                       'descendants_seen': [dict(x, pid=pid, command=sanitize(x['command'], lab)[:300])
                                            for pid, x in sorted(ad.seen.items())],
                       'leftover_after_cleanup': leftovers}, f, indent=2)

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
    dirty = bool(sh('git', '-C', REPO, 'status', '--porcelain', '--', 'fw', 'oracle', 'adapters', 'run_cell.py',
                    'faults.py').stdout.strip())
    counted = a.label.split('-')[0] == 'counted'  # the pre-registered label prefix (prereg/PREREG.md)
    rj = {'run_id': run_id, 'label': a.label, 'counted': counted, 'system': 'puppetmaster', 'fault': a.fault,
          'variant': a.variant, 'drive': plan['drive'],
          'started_utc': started.isoformat(), 'harness_commit': head, 'harness_dirty': dirty,
          'versions': ad.versions(), 'timers_lowered': plan['lowered'], 'timers_default': adapter.DEFAULTS,
          'build_note': 'puppetmaster-ai %s from PyPI, shell adapter, no model; %s'
                        % (adapter.VERSION, 'counted run' if counted else 'trial run, not a counted result'),
          'host': {'os': platform.platform(), 'python': platform.python_version()},
          'phases_s': {k: round(v, 3) for k, v in phases.items()}, 'slowest_phase': slow,
          'oracle': verdict.get('oracle'), 'status_text': verdict.get('status_text'), 'notes': notes}
    rj.update(run_cell.run_meta(a.label))
    rj.update(ad.watch.record())
    with open(os.path.join(run_dir, 'run.json'), 'w') as f:
        json.dump(rj, f, indent=2)

    dest = os.path.join(REPO, 'runs', run_id)
    os.makedirs(dest, exist_ok=True)
    for n in COPY_FILES:
        p = os.path.join(run_dir, n)
        if os.path.exists(p):
            with open(p, errors='replace') as f:
                txt = sanitize(f.read(), lab)
            with open(os.path.join(dest, n), 'w') as f:
                f.write(txt)
    print(json.dumps({'run_id': run_id, 'oracle': rj['oracle'], 'status_text': rj['status_text'],
                      'phases_s': rj['phases_s'], 'slowest': slow, 'notes': notes}, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
