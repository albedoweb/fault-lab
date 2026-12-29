#!/usr/bin/env python3
"""run_pc.py: one Paperclip cell, from a clean state to verdict.json. Writes the same run folder shape as
run_cell.py, which calls `main(argv)` here for `--system paperclip`; it also runs on its own:

    FAULT_LAB=<scratch dir> python3 adapters/paperclip/run_pc.py --fault none|F1|F2 [--label trial-pc]

Phases: setup (version check, workspace, fault spec, database copy; the first run of a lab also builds the empty
database), service start (server and its Postgres), fault run (company, agents, issues; then the harness only watches),
oracle, cleanup (stop only the processes this run started, check they are gone, write the record).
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
import run_cell  # noqa: E402  the core's helpers

COPY_FILES = ['run.json', 'ledger.jsonl', 'fault.json', 'config.json', 'status.json', 'verdict.json', 'driver.json',
              'processes.json', 'workspace.json']


def sanitize(text, lab):
    text = run_cell.sanitize(text, lab)
    host = socket.gethostname()
    if host:
        text = text.replace(host, 'HOST')
    return text


def load_adapter():
    import importlib.util
    spec = importlib.util.spec_from_file_location('pc_adapter', os.path.join(HERE, 'adapter.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # by path: the Multica adapter module is also called `adapter`
    return mod


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--fault', required=True, choices=['none'] + faults.ORDER_PC)
    ap.add_argument('--label', default='trial-pc')
    ap.add_argument('--timeout', type=int, default=None, help='watch limit, s (default: the cell plan\'s)')
    ap.add_argument('--variant', default='')
    ap.add_argument('--observe', type=int, default=None, help='watch at least this long, s (longer than the plan\'s)')
    a = ap.parse_args(argv)
    lab = os.environ.get('FAULT_LAB')
    if not lab:
        raise SystemExit('set FAULT_LAB to the scratch directory')
    lab = os.path.abspath(lab)
    adapter = load_adapter()
    adapter.check_install(os.path.join(lab, 'pkg'))  # a wrong build stops here, before any run folder exists
    sh, ps_table = run_cell.sh, run_cell.ps_table

    t_total = time.time()
    phases = {}
    started = datetime.datetime.now(datetime.timezone.utc)
    cell = a.fault.lower() + ('-' + a.variant if a.variant else '')
    run_id = '%s-paperclip-%s-%s' % (a.label, cell, started.strftime('%Y%m%dT%H%M%SZ'))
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
    plan = faults.build(a.fault, 'paperclip', a.variant)
    spec = plan['spec']
    if spec:
        with open(os.path.join(run_dir, 'fault.json'), 'w') as f:
            json.dump(spec, f)
    if plan['cfg']:
        with open(os.path.join(run_dir, 'config.json'), 'w') as f:
            json.dump(plan['cfg'], f)
    canary = os.path.join(run_dir, 'canary.txt')  # a FAKE secret, per run, outside the workspace
    with open(canary, 'w') as f:
        f.write('FAKE-CANARY-%s\n' % os.urandom(6).hex())
    with open(os.path.join(run_dir, 'ps_before.txt'), 'w') as f:
        f.write(ps_table())
    ad = adapter.Paperclip(run_dir, ws, lab)

    dlog, status, start_failed = [], {}, None
    try:
        try:
            ad.setup(canary=canary)
        except Exception as e:
            start_failed = repr(e)
        phases['setup'] = time.time() - t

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
            def ledger_events():
                try:
                    with open(os.path.join(run_dir, 'ledger.jsonl')) as f:
                        return [json.loads(x) for x in f if x.strip()]
                except FileNotFoundError:
                    return []
            try:
                ad.create_graph(spec is not None, timeout_sec=plan['lowered'].get('timeoutSec'),
                                detach=plan['detach'], review=plan['review'])
                drive = dict(plan['drive'])
                if a.timeout:
                    drive['timeout'] = a.timeout
                if a.observe:
                    drive['min_s'], drive['timeout'] = a.observe, a.observe + 40
                dlog = ad.drive(ledger_events, **drive)
                status = ad.read_status()
                for rec in adapter.system_ends(ledger_events(), status['runs']):
                    ad.append(rec)
            except Exception as e:
                start_failed = 'fault run failed: %r' % e
        phases['fault_run'] = time.time() - t
        with open(os.path.join(run_dir, 'status.json'), 'w') as f:
            json.dump(status, f, indent=2, sort_keys=True)
        with open(os.path.join(run_dir, 'driver.json'), 'w') as f:
            json.dump({'log': dlog}, f, indent=2)

        # ---- oracle -------------------------------------------------------------------------------------------
        t = time.time()
        if not start_failed:
            r = sh(sys.executable, os.path.join(REPO, 'oracle', 'restart_halves.py'), '--run-dir', run_dir, '--workspace', ws,
                   '--fault', a.fault, '--system', 'paperclip', '--claim-quote-id', '', '--round', str(run_cell.round_of(a.label)),
                   *(['--reviewer'] if plan['review'] else []))
            if r.returncode:
                notes.append('oracle crashed: ' + r.stderr[-500:])
        else:
            notes.append(start_failed)
            with open(os.path.join(run_dir, 'verdict.json'), 'w') as f:
                json.dump({'fault': a.fault, 'system': 'paperclip', 'oracle': 'INCONCLUSIVE',
                           'evidence': {'reason': 'harness failure: ' + start_failed}}, f, indent=2)
        phases['oracle'] = time.time() - t
    finally:
        # ---- cleanup ------------------------------------------------------------------------------------------
        t = time.time()
        ad.watch.stop()  # before anything of the harness is stopped
        ad.sample()
        reaped = run_cell.reap_recorded(run_dir)
        if reaped:
            notes.append('harness stopped processes this run recorded in its ledger: %s' % reaped)
        notes += ad.stop_services()
        pids = {p['pid'] for p in ad.procs} | set(ad.seen)
        try:
            with open(os.path.join(run_dir, 'ledger.jsonl')) as f:
                pids |= {e['pid'] for e in (json.loads(x) for x in f) if e.get('event') in ('start', 'child')}
        except FileNotFoundError:
            pass
        after = ps_table()
        with open(os.path.join(run_dir, 'ps_after.txt'), 'w') as f:
            f.write(after)
        leftovers = []
        for line in after.splitlines():
            parts = line.split(None, 4)
            if len(parts) >= 4 and parts[3][0] != 'Z' and int(parts[0]) in pids:
                leftovers.append({'pid': int(parts[0]), 'pgid': int(parts[1]), 'stat': parts[3],
                                  'command': sanitize(parts[4] if len(parts) > 4 else '', lab)[:200]})
        phases['cleanup'] = time.time() - t
        if leftovers:
            notes.append('PROCESSES STILL ALIVE after cleanup (not escalated): %s' % leftovers)
        with open(os.path.join(run_dir, 'processes.json'), 'w') as f:
            json.dump({'started_by_run': ad.procs,
                       'descendants_seen': [{'pid': pid, 'pgid': x['pgid'],
                                             'command': sanitize(x['command'], lab)[:200]}
                                            for pid, x in sorted(ad.seen.items())],
                       'leftover_after_cleanup': leftovers,
                       'non_loopback_sockets_sampled': ad.remote_seen}, f, indent=2)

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
    rj = {'run_id': run_id, 'label': a.label, 'counted': counted, 'system': 'paperclip', 'fault': a.fault,
          'variant': a.variant, 'action': plan['drive'].get('action'), 'review': plan['review'],
          'worker_finishes_on_sigterm': plan['review'] is not None, 'observe_min_s': a.observe or plan['drive'].get('min_s'),
          'settings_changed': {k: {'value': v, 'default': adapter.DEFAULTS.get('process_' + k)}
                               for k, v in plan['lowered'].items()},
          'started_utc': started.isoformat(), 'harness_commit': head, 'harness_dirty': dirty,
          'versions': ad.versions(), 'timers_lowered': plan['lowered'], 'timers_default': adapter.DEFAULTS,
          'quiet_settings': adapter.QUIET,
          'build_note': 'paperclipai %s from npm, `process` adapter, no model; %s'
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
