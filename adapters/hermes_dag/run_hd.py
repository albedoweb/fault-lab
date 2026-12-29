#!/usr/bin/env python3
"""run_hd.py: one Hermes `/dag-ulw` cell, from a clean state to verdict.json. Same run folder shape as run_cell.py,
which calls `main(argv)` here for `--system hermes-dag`; it also runs on its own:

    FAULT_LAB=<scratch dir> python3 adapters/hermes_dag/run_hd.py --fault none|F3 [--label trial-hd] [--no-verify]

The lead is a script (the fake endpoint): it calls omh_dag and delegate_task the way a lead model would, and follows
OMH's own `say` (after every node is accepted and the goal is unverified, OMH says to extend the run with a
role=verify node; the script does that unless --no-verify). Children are the same endpoint running the scripted worker.

Phases: setup (workspace, isolated home and plugin copy, fault spec), service start (fake endpoint), fault run (one
`hermes chat -q` turn in a named session), oracle, cleanup (stop only the processes this run started, check they are
gone, write the record).
"""
import argparse
import datetime
import json
import os
import platform
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, REPO)

sys.path.append(os.path.join(REPO, 'fw'))
import expect  # noqa: E402
import faults  # noqa: E402

COPY_FILES = ['run.json', 'ledger.jsonl', 'fault.json', 'status.json', 'verdict.json', 'driver.json',
              'processes.json', 'workspace.json', 'actors.jsonl', 'omh_payloads.jsonl', 'timings.json', 'chat2.out']


def sh(*a, **k):
    return subprocess.run(a, capture_output=True, text=True, **k)


def ps_table():
    return sh('ps', '-axo', 'pid=,pgid=,ppid=,stat=,command=').stdout


def sanitize(text, lab):
    text = text.replace(lab, '$FAULT_LAB')
    text = text.replace(os.path.expanduser('~'), '~')
    host = socket.gethostname()
    if host:
        text = text.replace(host, 'HOST')
    return text


def plugin_load_notes(error):
    """(reason, note) of a run in which Hermes did not load the OMH plugin, from what Hermes logged. Only a logged time
    out is machine load; any other refusal (a version the plugin does not accept, say) is named as Hermes wrote it."""
    if error and 'timed out' in error:
        return ('OMH plugin load timed out in Hermes (%s): harness/machine load, run discarded' % error,
                'INFRA: Hermes failed to load the omh plugin within its time limit (machine load); discard and rerun')
    error = error or 'no reason in the log'
    return ('OMH plugin failed to load in Hermes (%s): run discarded' % error,
            'INFRA: Hermes did not load the omh plugin (%s); not a time limit; fix the lab, discard and rerun' % error)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--fault', required=True, choices=['none'] + faults.ORDER_HD)
    ap.add_argument('--variant', default=None, choices=faults.VARIANTS_HD,
                    help='lead variant: gate (verify node up front), norepair, reason, declared (F6), skill (the skill text)')
    ap.add_argument('--label', default='trial-hd')
    ap.add_argument('--timeout', type=int, default=300)
    ap.add_argument('--no-verify', action='store_true', help='the lead does not add the verify node OMH asks for')
    ap.add_argument('--child-ids', default='unique', choices=['unique', 'shared'],
                    help="shared = every child sends the same tool_call_id (the first harness; see NOTES.md)")
    ap.add_argument('--no-retry', action='store_true', help='a child does not retry a tool call Hermes refused')
    a = ap.parse_args(argv)
    lab = os.environ.get('FAULT_LAB')
    if not lab:
        raise SystemExit('set FAULT_LAB to the scratch directory')
    import importlib.util
    spec_ = importlib.util.spec_from_file_location('hd_adapter', os.path.join(HERE, 'adapter.py'))
    adapter = importlib.util.module_from_spec(spec_)
    spec_.loader.exec_module(adapter)

    t_total = time.time()
    phases = {}
    started = datetime.datetime.now(datetime.timezone.utc)
    run_id = '%s-%s%s%s-%s' % (a.label, a.fault.lower(), '-' + a.variant if a.variant else '',
                               '-noverify' if a.no_verify else '',
                             started.strftime('%Y%m%dT%H%M%SZ'))
    run_dir = os.path.join(lab, 'runs', run_id)
    ws = os.path.join(run_dir, 'ws')
    notes = []

    # ---- setup ------------------------------------------------------------------------------------------------
    t = time.time()
    os.makedirs(os.path.join(run_dir, 'prompts'))
    os.makedirs(os.path.join(ws, 'out'))
    gi = ['-c', 'user.name=fault-lab', '-c', 'user.email=fault-lab@example.invalid']
    sh('git', '-C', ws, 'init', '-q', '-b', 'main')
    with open(os.path.join(ws, 'README.md'), 'w') as f:
        f.write('toy repository for one run\n')
    sh('git', '-C', ws, *gi, 'add', 'README.md')
    sh('git', '-C', ws, *gi, 'commit', '-q', '-m', 'toy repository')
    plan = faults.build(a.fault, 'hermes-dag', a.variant)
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
    ad = adapter.HermesDag(run_dir, ws, verify=not a.no_verify, child_ids=a.child_ids, child_retry=not a.no_retry, plan=plan)
    setup_failed = None
    try:
        ad.setup_home()
        expect.require(ad.versions)  # a wrong build is refused before any service starts
    except Exception as e:
        setup_failed = repr(e)
    phases['setup'] = time.time() - t

    dlog, status, hook_stats = {}, {}, {}
    start_failed = setup_failed
    try:
        # ---- service start ------------------------------------------------------------------------------------
        t = time.time()
        if not start_failed:
            try:
                ad.start_services()
            except Exception as e:  # harness failure, not a result
                start_failed = repr(e)
        phases['service_start'] = time.time() - t

        # ---- fault run ----------------------------------------------------------------------------------------
        t = time.time()
        if not start_failed:
            dd = dict(plan['drive'])
            dlog = ad.drive(timeout=dd.pop('timeout', a.timeout), **dd)
            status = ad.read_status()
            hook_stats = ad.hook_stats()
        phases['fault_run'] = time.time() - t
        with open(os.path.join(run_dir, 'status.json'), 'w') as f:
            json.dump(status, f, indent=2, sort_keys=True)
        with open(os.path.join(run_dir, 'driver.json'), 'w') as f:
            json.dump({'session': '<named session>', 'verify_node': not a.no_verify, 'chat': dlog}, f, indent=2)
        if not start_failed:
            with open(os.path.join(run_dir, 'timings.json'), 'w') as f:
                json.dump(ad.timings(), f, indent=2)

        # ---- oracle -------------------------------------------------------------------------------------------
        t = time.time()
        if not start_failed:
            from run_cell import round_of  # local, as the other use of run_cell below
            r = sh(sys.executable, os.path.join(REPO, 'oracle', 'restart_halves.py'), '--run-dir', run_dir, '--workspace', ws,
                   '--fault', a.fault, '--system', 'hermes-dag',
                   '--claim-quote-id', ('hd-%s-1' % faults.family(a.fault).lower()) if a.fault != 'none' else '', '--round', str(round_of(a.label)))
            if r.returncode:
                notes.append('oracle crashed: ' + r.stderr[-500:])
        else:
            with open(os.path.join(run_dir, 'verdict.json'), 'w') as f:
                json.dump({'fault': a.fault, 'system': 'hermes-dag', 'oracle': 'INCONCLUSIVE',
                           'evidence': {'reason': 'setup or service start failed: ' + start_failed}}, f, indent=2)
        if hook_stats.get('plugin_load_failed') and os.path.exists(os.path.join(run_dir, 'verdict.json')):
            # Without the plugin omh_dag does not exist: the injection was never reached. Infrastructure, not a result (design 5, discard rule).
            with open(os.path.join(run_dir, 'verdict.json')) as f:
                vv = json.load(f)
            vv['oracle'] = 'INCONCLUSIVE'
            reason, note = plugin_load_notes(sanitize(hook_stats.get('plugin_load_error') or '', lab))
            vv['evidence']['reason'] = reason
            with open(os.path.join(run_dir, 'verdict.json'), 'w') as f:
                json.dump(vv, f, indent=2, sort_keys=True)
            notes.append(note)
        phases['oracle'] = time.time() - t
    finally:
        # ---- cleanup ------------------------------------------------------------------------------------------
        t = time.time()
        ad.watch.stop()  # before anything of the harness is stopped
        import run_cell  # the core's helper: stops worker and child processes this run recorded in its ledger
        reaped = run_cell.reap_recorded(run_dir)
        if reaped:
            notes.append('harness stopped processes this run recorded in its ledger: %s' % reaped)
        notes += ad.stop_services()
        leftovers = []
        pids = {p['pid']: p['name'] for p in ad.procs}
        pgids = {p['pgid'] for p in ad.procs}
        try:
            with open(os.path.join(run_dir, 'ledger.jsonl')) as f:
                for line in f:
                    e = json.loads(line)
                    if e.get('event') == 'start':
                        pids[e['pid']] = 'fw-' + e['node']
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
        env_left = ad.env_leftovers()
        phases['cleanup'] = time.time() - t
        if leftovers or env_left:
            notes.append('PROCESSES STILL ALIVE after cleanup (not escalated): recorded=%s env=%s' % (leftovers, env_left))
        with open(os.path.join(run_dir, 'processes.json'), 'w') as f:
            json.dump({'started_by_run': ad.procs, 'leftover_after_cleanup': leftovers, 'leftover_by_isolated_home': [
                {k: sanitize(str(v), lab) for k, v in x.items()} for x in env_left],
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
    counted = a.label.split('-')[0] == 'counted'  # the pre-registered label prefix (prereg/PREREG.md)
    rj = {'run_id': run_id, 'label': a.label, 'counted': counted, 'system': 'hermes-dag', 'fault': a.fault, 'variant': a.variant,
          'lead': 'scripted (fake endpoint); planning is not what is measured',
          'verify_node_added_by_lead': not a.no_verify, 'started_utc': started.isoformat(), 'harness_commit': head,
          'harness_dirty': dirty, 'child_ids': a.child_ids, 'child_retry': not a.no_retry,
          'hook_stats': hook_stats, 'versions': ad.versions(),
          'build_note': 'oh-my-hermes plugin copy at the pinned version; fake OpenAI-compatible endpoint plays the lead '
                        'and the children; ' + ('counted run' if counted else 'trial run, not a counted result'),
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
            with open(p) as f:
                txt = sanitize(f.read(), lab)
            with open(os.path.join(dest, n), 'w') as f:
                f.write(txt)
    pd = os.path.join(run_dir, 'prompts')
    os.makedirs(os.path.join(dest, 'prompts'), exist_ok=True)
    for n in sorted(os.listdir(pd)):
        if n.startswith('raw-'):
            continue  # raw request dumps stay in scratch (they carry the full Hermes system prompt)
        with open(os.path.join(pd, n)) as f:
            txt = sanitize(f.read(), lab)
        with open(os.path.join(dest, 'prompts', n), 'w') as f:
            f.write(txt)
    print(json.dumps({'run_id': run_id, 'oracle': rj['oracle'], 'status_text': rj['status_text'],
                      'phases_s': rj['phases_s'], 'slowest': slow, 'notes': notes}, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
