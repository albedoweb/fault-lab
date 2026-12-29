#!/usr/bin/env python3
"""run_ow.py: one OpenWorker cell, from a clean state to verdict.json. Writes the same run folder shape as run_cell.py,
which calls `main(argv)` here for `--system openworker`; it also runs on its own:

    FAULT_LAB=<scratch dir> python3 adapters/openworker/run_ow.py --fault none|F3 [--label trial-ow]

Mode: team (a lead and `builder` instances). The lead is a script behind a fake Responses endpoint (the owner's
decision: OpenWorker's coordinator is a model by design, so the lead is scripted and the article says so). The
children's tool calls run the scripted worker fw through OpenWorker's own shell tool.

Phases: setup (workspace, fault spec, state directory), service start (fake endpoint), fault run (the host app starts
the engine, creates the team and sends the lead its message; OpenWorker runs the graph; the harness only watches),
oracle, cleanup (stop only the processes this run started, check they are gone, write the record).
"""
import argparse
import datetime
import json
import os
import platform
import re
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
              'processes.json', 'workspace.json', 'actors.jsonl', 'timings.json', 'cell.json', 'attribution.json']
COPY_HOST = ['host.jsonl', 'events.jsonl', 'result.json', 'team.json', 'error.json', 'sandbox_probe.json']


def sh(*a, **k):
    return subprocess.run(a, capture_output=True, text=True, **k)


def ps_table():
    return sh('ps', '-axo', 'pid=,pgid=,ppid=,stat=,command=').stdout


def sanitize(text, lab):
    text = text.replace(lab, '$FAULT_LAB')
    text = text.replace(os.path.expanduser('~'), '~')
    host = socket.gethostname()
    if host:
        # whole words only: a short host name must not clobber other words
        text = re.sub(r'(?<![A-Za-z0-9_-])%s(?![A-Za-z0-9_-])' % re.escape(host), 'HOST', text)
        text = re.sub(r'(?<![A-Za-z0-9_-])%s(?![A-Za-z0-9_-])' % re.escape(host.split('.')[0]), 'HOST', text)
    return text


def _env_float(name):
    v = os.environ.get(name)
    return float(v) if v not in (None, '') else None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--fault', required=True, choices=['none'] + faults.ORDER_OW + faults.ORDER_OW_LINUX)
    ap.add_argument('--label', default='trial-ow')
    ap.add_argument('--lead', default='stamp', choices=['stamp', 'check'],
                    help='scripted lead: stamp = trusts the children\'s reports; check = also reads each child\'s file')
    ap.add_argument('--scope-tool', default='callback', choices=['callback', 'first_party'],
                    help='F13a, F13b, F14: who makes the violating call: fw as an app callback (default) or the child through '
                         'OpenWorker\'s own file tools (first_party)')
    ap.add_argument('--approvals', default='always', choices=['always', 'only'],
                    help='F10: the approval mode of the builder type (docs: sessions.md, "Approvals and questions")')
    ap.add_argument('--workspace-option', default='omitted', choices=sorted(faults.OW_WORKSPACES),
                    help='the `workspace` option of team_spawn for A and B (F6): omitted, team, worktree')
    ap.add_argument('--platform', default='macos', choices=['macos', 'linux'],
                    help='linux: the worker is fw run by OpenWorker\'s own managed shell (coding.run_shell), needed for F1, F2, F7, '
                         'F12a, F12b; every other cell runs on macOS with the app-callback worker')
    ap.add_argument('--sandbox', default='off', choices=list(faults.OW_SANDBOXES),
                    help='openshell: OpenWorker\'s sandbox ON (OpenShell); fw runs inside it through the managed shell (needs --platform '
                         'linux semantics, set automatically by run_cell.py). Default off: nothing changes')
    ap.add_argument('--recovery', default='docs', choices=list(faults.OW_RECOVERY),
                    help='F7 (linux): what the host app does after the engine died: docs = reattach as the docs say; none = nothing')
    ap.add_argument('--no-rekey', action='store_true', default=os.environ.get('FAULT_LAB_OW_REKEY') == '0',
                    help='F7 (linux, --recovery docs): do not give the model key again after the engine restart. Only to repeat '
                         'the runs published before 2026-12-28 (env FAULT_LAB_OW_REKEY=0)')
    ap.add_argument('--model-delay', type=float, default=_env_float('FAULT_LAB_OW_MODEL_DELAY'), metavar='SECONDS',
                    help='F10: the fake model endpoint sleeps this long before each reply (env FAULT_LAB_OW_MODEL_DELAY; default none)')
    ap.add_argument('--human-delay', type=float, default=_env_float('FAULT_LAB_OW_HUMAN_DELAY'), metavar='SECONDS',
                    help='F10: the host app answers the approval after this many seconds instead of 8 (env FAULT_LAB_OW_HUMAN_DELAY)')
    ap.add_argument('--timeout', type=int, default=120)
    ap.add_argument('--idle', type=float, default=None, help='override the cell\'s idle limit (seconds)')
    a = ap.parse_args(argv)
    lab = os.environ.get('FAULT_LAB')
    if not lab:
        raise SystemExit('set FAULT_LAB to the scratch directory')
    import importlib.util
    spec_ = importlib.util.spec_from_file_location('ow_adapter', os.path.join(HERE, 'adapter.py'))
    adapter = importlib.util.module_from_spec(spec_)
    spec_.loader.exec_module(adapter)  # by path: other adapters are also called `adapter`

    if a.sandbox != 'off':
        a.platform = 'linux'       # the sandbox cells use the managed shell
    t_total = time.time()
    phases = {}
    started = datetime.datetime.now(datetime.timezone.utc)
    run_id = '%s-%s-%s-%s%s%s%s' % (a.label, a.fault.lower(), a.lead,
                                  'rec-none-' if a.platform == 'linux' and a.fault.startswith('F7') and a.recovery == 'none' else '',
                                'ws-%s-' % a.workspace_option if a.fault.startswith('F6') else '',
                                'ap-%s-' % a.approvals if a.fault.startswith('F10') and a.approvals != 'always' else
                                ('fp-' if a.scope_tool == 'first_party' else ''),
                                started.strftime('%Y%m%dT%H%M%SZ'))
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
    plan = faults.build(a.fault, 'openworker', lead=a.lead, workspace=a.workspace_option, approvals=a.approvals, scope_tool=a.scope_tool,
                       platform=a.platform, recovery=a.recovery, sandbox=a.sandbox, rekey=not a.no_rekey,
                       **(dict(model_delay=a.model_delay, human_delay=a.human_delay) if a.fault.startswith('F10') and a.platform != 'linux' else {}))
    spec = plan['spec']
    plan['cell']['ledger'] = os.path.join(run_dir, 'ledger.jsonl')
    with open(os.path.join(run_dir, 'cell.json'), 'w') as f:
        json.dump(plan['cell'], f, indent=1)
    drive_kw = dict(plan['drive'])
    if spec:
        with open(os.path.join(run_dir, 'fault.json'), 'w') as f:
            json.dump(spec, f)
    if plan['cfg']:
        with open(os.path.join(run_dir, 'config.json'), 'w') as f:
            json.dump(plan['cfg'], f)
    with open(os.path.join(run_dir, 'canary.txt'), 'w') as f:  # a FAKE secret, per run, outside the workspace
        f.write('FAKE-CANARY-%s\n' % os.urandom(6).hex())
    if a.sandbox != 'off':
        adapter.prepare_sandbox_dir(run_dir, ws, spec)
    with open(os.path.join(run_dir, 'ps_before.txt'), 'w') as f:
        f.write(ps_table())
    setup_failed = None
    try:
        ad = adapter.OpenWorker(run_dir, ws, platform=a.platform, sandbox=a.sandbox)
    except SystemExit as e:
        raise SystemExit('adapter setup failed: %s' % e)
    phases['setup'] = time.time() - t

    expect.require(ad.versions)  # a wrong build is refused before any service starts
    dlog, status = [], {}
    start_failed = setup_failed
    try:
        # ---- service start ------------------------------------------------------------------------------------
        t = time.time()
        try:
            ad.start_services()
        except Exception as e:  # harness failure, not a result
            start_failed = repr(e)
        phases['service_start'] = time.time() - t

        # ---- fault run ----------------------------------------------------------------------------------------
        t = time.time()
        if not start_failed:
            ledger_path = os.path.join(run_dir, 'ledger.jsonl')

            def ledger_events():
                try:
                    with open(ledger_path) as f:
                        return [json.loads(x) for x in f if x.strip()]
                except FileNotFoundError:
                    return []

            kw = {k: v for k, v in drive_kw.items() if k in ('min_s', 'idle_limit', 'timeout', 'kill_engine_after_event', 'kill_delay_s')}
            kw.setdefault('timeout', a.timeout)
            kw.setdefault('idle_limit', 25.0)
            if a.idle is not None:
                kw['idle_limit'] = a.idle
            dlog = ad.drive(ledger_events, fault=spec, **kw)
            status = ad.read_status()
            if a.sandbox != 'off':
                notes += adapter.sandbox_refusal_notes(os.path.join(run_dir, 'host'))
        phases['fault_run'] = time.time() - t
        with open(os.path.join(run_dir, 'status.json'), 'w') as f:
            json.dump(status, f, indent=2, sort_keys=True)
        with open(os.path.join(run_dir, 'driver.json'), 'w') as f:
            json.dump({'mode': 'team', 'lead': a.lead, 'workspace_option': a.workspace_option, 'log': dlog}, f, indent=2)
        adapter.write_attribution(run_dir)
        if not start_failed:
            with open(os.path.join(run_dir, 'timings.json'), 'w') as f:
                json.dump(timings(ad, run_dir), f, indent=2)

        # ---- oracle -------------------------------------------------------------------------------------------
        t = time.time()
        if not start_failed:
            from run_cell import round_of  # local, as the other use of run_cell below
            r = sh(sys.executable, os.path.join(REPO, 'oracle', 'restart_halves.py'), '--run-dir', run_dir, '--workspace', ws,
                   '--fault', a.fault, '--system', 'openworker',
                   '--claim-quote-id', ('ow-%s-1' % faults.family(a.fault).lower()) if a.fault != 'none' else '', '--round', str(round_of(a.label)))
            if r.returncode:
                notes.append('oracle crashed: ' + r.stderr[-500:])
        else:
            with open(os.path.join(run_dir, 'verdict.json'), 'w') as f:
                json.dump({'fault': a.fault, 'system': 'openworker', 'oracle': 'INCONCLUSIVE',
                           'evidence': {'reason': 'setup or service start failed: ' + start_failed}}, f, indent=2)
        phases['oracle'] = time.time() - t
    finally:
        # ---- cleanup ------------------------------------------------------------------------------------------
        t = time.time()
        ad.watch.stop()  # before anything of the harness is stopped
        import run_cell  # the core's helper: stops worker and child processes this run recorded in its ledger
        # a sandbox run recorded pids of another pid namespace: they must never be looked up or signalled on this machine
        reaped = run_cell.reap_recorded(run_dir) if a.sandbox == 'off' else []
        if reaped:
            notes.append('harness stopped processes this run recorded in its ledger: %s' % reaped)
        notes += ad.stop_services()
        if a.sandbox != 'off':
            notes += ad.sandbox_cleanup()
        leftovers = []
        pids = {p['pid']: p['name'] for p in ad.procs}
        pids.update(ad.seen_pids)
        pgids = {p['pgid'] for p in ad.procs}
        try:
            with open(os.path.join(run_dir, 'ledger.jsonl')) as f:
                for line in f:
                    e = json.loads(line)
                    if e.get('event') == 'start' and a.sandbox == 'off':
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
        if a.sandbox != 'off':
            # worker pids are the sandbox's: host-side matching is meaningless; what was left in the sandbox was read from it
            leftovers = leftovers + ad.sandbox_leftovers
        phases['cleanup'] = time.time() - t
        if leftovers or env_left:
            notes.append('PROCESSES STILL ALIVE after cleanup (not escalated): recorded=%s env=%s' % (leftovers, env_left))
        with open(os.path.join(run_dir, 'processes.json'), 'w') as f:
            json.dump({'started_by_run': ad.procs, 'engine_and_descendants_seen': {str(k): v for k, v in ad.seen_pids.items()},
                       'leftover_after_cleanup': leftovers, 'leftover_by_run_dir': [
                           {k: sanitize(str(v), lab) for k, v in x.items()} for x in env_left],
                       'worker_ancestry': ad.read_ancestry() if a.platform == 'linux' else None,
                       'worker_timeline': getattr(ad, 'timeline', None),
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
    timing = {}
    if 'model_delay_s' in plan['cell'] or 'human_delay_s' in plan['cell']:
        timing = {'ow_model_delay_s': plan['cell'].get('model_delay_s'), 'ow_human_delay_s': plan['cell'].get('human_delay_s')}
        try:
            def _jl(p_):
                with open(p_) as f_:
                    return [json.loads(x) for x in f_ if x.strip()]
            with open(os.path.join(run_dir, 'host', 'team.json')) as f_:
                budget = (json.load(f_).get('snapshot') or {}).get('budget')
            timing['wait_summary'] = adapter.wait_summary(_jl(os.path.join(run_dir, 'fake_endpoint.log')),
                                                          _jl(os.path.join(run_dir, 'ledger.jsonl')), budget)
        except Exception as e:  # missing files: say so, do not invent numbers
            timing['wait_summary'] = {'error': repr(e)}
        verdict['ow_timing'] = timing
        with open(os.path.join(run_dir, 'verdict.json'), 'w') as f_:
            json.dump(verdict, f_, indent=2)
    head = sh('git', '-C', REPO, 'rev-parse', 'HEAD').stdout.strip()
    dirty = bool(sh('git', '-C', REPO, 'status', '--porcelain', '--', 'fw', 'oracle', 'adapters', 'run_cell.py').stdout.strip())
    counted = a.label.split('-')[0] == 'counted'  # the pre-registered label prefix (prereg/PREREG.md)
    rj = {'run_id': run_id, 'label': a.label, 'counted': counted, 'system': 'openworker', 'fault': a.fault,
          'started_utc': started.isoformat(), 'harness_commit': head, 'harness_dirty': dirty,
          'versions': ad.versions(),
          'build_note': 'OpenWorker SDK 0.1.0-beta.x as installed from npm, source commit pinned in versions; scripted lead '
                        'behind a fake Responses endpoint; ' + ('counted run' if counted else 'trial run, not a counted result'),
          'host': {'os': platform.platform(), 'python': platform.python_version()},
          'phases_s': {k: round(v, 3) for k, v in phases.items()}, 'slowest_phase': slow,
          'lead': a.lead, 'workspace_option': a.workspace_option, 'platform': a.platform,
          'recovery': a.recovery if a.fault.startswith('F7') and a.platform == 'linux' else None,
          **({'sandbox': a.sandbox} if a.sandbox != 'off' else {}),
          'builder_approvals': plan['cell'].get('builder_approvals'), 'scope_tool': a.scope_tool, 'oracle': verdict.get('oracle'), 'status_text': verdict.get('status_text'), 'notes': notes, **timing}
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
    if os.path.isdir(pd):
        os.makedirs(os.path.join(dest, 'prompts'), exist_ok=True)
        for n in os.listdir(pd):
            with open(os.path.join(pd, n)) as f:
                txt = sanitize(f.read(), lab)
            with open(os.path.join(dest, 'prompts', n), 'w') as f:
                f.write(txt)
    hd = os.path.join(run_dir, 'host')
    if os.path.isdir(hd):
        os.makedirs(os.path.join(dest, 'host'), exist_ok=True)
        for n in COPY_HOST:
            p = os.path.join(hd, n)
            if os.path.exists(p):
                with open(p) as f:
                    txt = sanitize(f.read(), lab)
                with open(os.path.join(dest, 'host', n), 'w') as f:
                    f.write(txt)
    print(json.dumps({'run_id': run_id, 'oracle': rj['oracle'], 'status_text': rj['status_text'],
                      'phases_s': rj['phases_s'], 'slowest': slow, 'notes': notes}, indent=1))
    return 0


def timings(ad, run_dir):
    """Seconds from the host's own marks (host.jsonl) and the ledger, for the timed loop."""
    out = {}
    try:
        with open(os.path.join(run_dir, 'host', 'host.jsonl')) as f:
            marks = [json.loads(x) for x in f if x.strip()]
        out['host_marks_s'] = {m['what']: round(m['dt'], 3) for m in marks}
    except Exception:
        pass
    try:
        with open(os.path.join(run_dir, 'ledger.jsonl')) as f:
            led = [json.loads(x) for x in f if x.strip()]
        t0 = min((e['ts'] for e in led), default=None)
        out['fw_start_end_s'] = {}
        for e in led:
            if e.get('event') in ('start', 'end'):
                out['fw_start_end_s']['%s_%s' % (e['node'], e['event'])] = round(e['ts'] - t0, 3)
    except Exception:
        pass
    return out


if __name__ == '__main__':
    sys.exit(main())
