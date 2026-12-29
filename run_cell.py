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
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)

sys.path.append(os.path.join(REPO, 'fw'))
import expect  # noqa: E402
import faults  # noqa: E402
import killed  # noqa: E402

# Files that are copied into the repository (sanitised). Logs of the systems stay in scratch.
COPY_FILES = ['run.json', 'ledger.jsonl', 'fault.json', 'status.json', 'verdict.json', 'driver.json',
              'processes.json', 'workspace.json', 'actors.jsonl', 'attribution.json', 'fake_model.jsonl',
              'decisions.jsonl']


ROUND2_LABELS = ('r2-', 'trial-pm', 'trial-pc', 'counted-r2', 'trial-container.r2')


def round_of(label):
    """1 for the published test round, 2 for labels of round 2."""
    return 2 if (label or '').startswith(ROUND2_LABELS) else 1


def oracle_version():
    """Hash of the files that decide a verdict, so a changed word can be told apart from a changed rule."""
    h = hashlib.sha256()
    for n in ('oracle.py', 'invariants.py', 'verdict_dec28.py', 'invariants_dec29.py', 'verdict_dec29.py', 'restart_halves.py'):
        with open(os.path.join(REPO, 'oracle', n), 'rb') as f:
            h.update(f.read())
    return 'sha256:' + h.hexdigest()[:16]


def run_meta(label):
    """Fields every run.json gets. Round 2 also records the round and the visibility (private unless said otherwise)."""
    out = {'oracle_version': oracle_version()}
    if round_of(label) == 2:
        out.update(round=2, visibility=os.environ.get('FAULT_LAB_VISIBILITY') or 'private')
    return out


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
    user = os.path.basename(home.rstrip('/'))
    if user:  # e.g. the owner column of an `ls -l` a model ran
        text = re.sub(r'\b%s\b' % re.escape(user), 'user', text)
    return text


def write_attribution(run_dir):
    """Who caused every worker start and every lead run. A start is attributed to an action of ours (the lead
    stand-in moving a child out of backlog, the reviewer script's send-back, the answering script) only if such an
    action exists on that node, came before the start, and has not already explained an earlier start (one action
    explains one start). Any other start is Multica's own (a retry or reclaim), with the evidence from its run records."""
    def rd(n):
        try:
            with open(os.path.join(run_dir, n)) as f:
                return [json.loads(x) for x in f if x.strip()]
        except FileNotFoundError:
            return []
    led, act = rd('ledger.jsonl'), rd('actors.jsonl')
    try:
        with open(os.path.join(run_dir, 'status.json')) as f:
            runs = json.load(f).get('runs', {})
    except Exception:
        runs = {}
    causing = ('start_stage', 'send_back_comment_and_todo', 'answer')
    used = set()
    out = {'worker_starts': [], 'lead_runs': []}
    for r in sorted((e for e in led if e.get('event') == 'start'), key=lambda e: e['ts']):
        cand = [i for i, x in enumerate(act) if i not in used and x.get('node') == r['node'] and x['ts'] <= r['ts']
                and x.get('action') in causing]
        if cand:
            used.add(cand[0])
            x = act[cand[0]]
            out['worker_starts'].append({'node': r['node'], 'attempt': r['attempt'], 'ts': r['ts'],
                                         'caused_by': x['actor'], 'action': x['action']})
            continue
        failed = [{'run': q.get('id'), 'status': q.get('status'), 'failure_reason': q.get('failure_reason'),
                   'error': (q.get('error') or '')[:100], 'attempt_field': q.get('attempt')}
                  for q in runs.get(r['node'], []) if q.get('status') == 'failed']
        why = ('multica: earlier run of this node failed (%s), Multica started a new run itself'
               % ', '.join(str(f['failure_reason']) for f in failed)) if failed else \
            'multica: no action of ours explains this start and no failed run is recorded'
        out['worker_starts'].append({'node': r['node'], 'attempt': r['attempt'], 'ts': r['ts'], 'caused_by': why,
                                     'action': None, 'evidence': {'failed_runs_of_node': failed}})
    for x in act:
        if x.get('action') == 'lead_run':
            first = not any(z.get('action') == 'lead_run' and z['ts'] < x['ts'] for z in act)
            out['lead_runs'].append({'ts': x['ts'], 'caused_by': 'harness (parent assigned to the lead)' if first
                                     else 'multica (wake-up: no harness action)', 'prompt_head': x.get('prompt_head', '')[:300]})
    with open(os.path.join(run_dir, 'attribution.json'), 'w') as f:
        json.dump(out, f, indent=2)


def reap_recorded(run_dir):
    """Stop worker and child processes THIS run recorded in its ledger and that are still alive (F2 leaves them by
    design). A pid is touched only if its command line matches what we recorded: a worker's command names this run
    folder; a child's command is the exact `sleep <unique number>` the worker logged. SIGTERM, then SIGKILL."""
    out = []
    try:
        with open(os.path.join(run_dir, 'ledger.jsonl')) as f:
            led = [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return out
    targets = []
    for e in led:
        if e.get('event') == 'start':
            targets.append((e['pid'], 'worker-%s-%d' % (e['node'], e['attempt']), lambda c: run_dir in c and 'fw.py' in c))
        if e.get('event') == 'child':
            cmd = e['cmd']
            targets.append((e['pid'], 'child-%s' % e.get('kind'), lambda c, cmd=cmd: c.strip().endswith(cmd)))
    for pid, what, match in targets:
        r = sh('ps', '-o', 'command=', '-p', str(pid))
        if not r.stdout.strip() or not match(r.stdout) or not alive(pid):
            continue
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.kill(pid, sig)
            except ProcessLookupError:
                break
            time.sleep(0.3)
            if not alive(pid):
                break
        out.append({'pid': pid, 'what': what, 'gone': not alive(pid)})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--system', default='multica',
                    choices=['multica', 'hermes-kanban', 'hermes-dag', 'openworker', 'puppetmaster', 'paperclip'])
    ap.add_argument('--fault', required=True, choices=['none'] + sorted(set(faults.ORDER + faults.ORDER_HK)))
    ap.add_argument('--label', default=None, help='run id prefix (default trial2 for multica, trial-hk for hermes-kanban)')
    ap.add_argument('--reviewer', default=None, choices=['stamp', 'check', 'direct'],
                    help='reviewer variant: stamp or check (all systems; for openworker it is the scripted lead: stamp = '
                         'trusts the reports (default), check = reads the child\'s file; default stamp for multica, check for '
                         'hermes-kanban), direct (hermes-kanban only: the worker completes its own card, no review)')
    ap.add_argument('--ow-workspace', default='omitted', choices=['omitted', 'team', 'worktree'],
                    help='openworker F6: the `workspace` option of team_spawn for A and B')
    ap.add_argument('--ow-approvals', default='always', choices=['always', 'only'],
                    help='openworker F10: approval mode of the builder type')
    ap.add_argument('--ow-model-delay', type=float, default=None, metavar='SECONDS',
                    help='openworker F10: the fake model endpoint sleeps this long before each reply (env FAULT_LAB_OW_MODEL_DELAY; default 0)')
    ap.add_argument('--ow-human-delay', type=float, default=None, metavar='SECONDS',
                    help='openworker F10: the host app answers the approval after this many seconds, not 8 (env FAULT_LAB_OW_HUMAN_DELAY)')
    ap.add_argument('--ow-platform', default='macos', choices=['macos', 'linux'],
                    help='openworker F1, F2, F7, F12a, F12b: linux = the worker is run by OpenWorker\'s own managed shell (server only)')
    ap.add_argument('--ow-sandbox', default=os.environ.get('FAULT_LAB_OW_SANDBOX', 'off'), choices=list(faults.OW_SANDBOXES),
                    help='openworker (amendment A3): openshell = OpenWorker\'s sandbox ON (the SDK default); the worker is fw run by '
                         'the managed shell inside it. Needs a running OpenShell gateway (env FAULT_LAB_OW_RUNNER = the Linux runtime '
                         'binary). Default off (env FAULT_LAB_OW_SANDBOX)')
    ap.add_argument('--ow-recovery', default='docs', choices=list(faults.OW_RECOVERY),
                    help='openworker F7 (linux): what the host app does after the engine died: docs = reattach as the docs say, none = nothing')
    ap.add_argument('--ow-no-rekey', action='store_true',
                    help='openworker F7 (linux): do not give the model key again after the engine restart, as in the runs '
                         'published before 2026-12-28 (env FAULT_LAB_OW_REKEY=0)')
    ap.add_argument('--ow-scope-tool', default='callback', choices=['callback', 'first_party'],
                    help='openworker F13a/F13b/F14: violating call made by fw as a callback, or by the child through the first-party file tools')
    ap.add_argument('--hd-variant', default=None, choices=faults.VARIANTS_HD,
                    help='hermes-dag: lead variant (gate = verify node up front; reason, replan, declared, trust; see faults.py)')
    ap.add_argument('--tick', type=int, default=1, help='hermes-kanban: kanban.dispatch_interval_seconds (default 60)')
    ap.add_argument('--timeout', type=int, default=300, help='hermes-kanban: driver timeout')
    ap.add_argument('--f2-plain-child', action='store_true',
                    help='F2 (amendment A3): the hanging worker also starts a third child that stays in its own process '
                         'group; recorded in fault.json as params.plain_child. Off by default.')
    ap.add_argument('--f5a-garbage-only', action='store_true',
                    help='multica F5a (amendment A3): the worker prints garbage only, with no valid file written and no '
                         '`system init` frame before it; recorded in fault.json as params.garbage_only. Off by default.')
    ap.add_argument('--multica-real-claude', default=None, metavar='PATH',
                    help='multica (amendment A3): run the real claude binary at PATH as the agent, against the fake '
                         'Anthropic endpoint (dummy key, loopback only), instead of the stand-in')
    ap.add_argument('--multica-server-on-host', action='store_true',
                    help='multica: run the server on this computer instead of in a container. It is then reachable from your '
                         'network, with a login code that stands in this repository')
    ap.add_argument('--multica-expect', default=None, metavar='TAG_OR_COMMIT',
                    help='multica: the build that must be under test (default: the pinned tag; see adapter.BUILDS); a '
                         'build that differs is refused before anything is started')
    a = ap.parse_args()
    if a.multica_expect:
        os.environ['FAULT_LAB_MULTICA_EXPECT'] = a.multica_expect
    if a.f2_plain_child:
        os.environ['FAULT_LAB_F2_PLAIN_CHILD'] = '1'
    if a.f5a_garbage_only:
        os.environ['FAULT_LAB_F5A_GARBAGE_ONLY'] = '1'
    if a.multica_real_claude:
        os.environ['FAULT_LAB_MULTICA_REAL_CLAUDE'] = a.multica_real_claude
    if a.multica_server_on_host:
        os.environ['FAULT_LAB_MULTICA_SERVER'] = 'host'
    lab = os.environ.get('FAULT_LAB')
    if not lab:
        raise SystemExit('set FAULT_LAB to the scratch directory (holds multica/, hermes/, runs/)')
    if a.system == 'puppetmaster':
        if a.fault != 'none' and a.fault not in faults.ORDER_PM:
            raise SystemExit('fault %s is not a puppetmaster cell (only %s)' % (a.fault, faults.ORDER_PM))
        sys.path.insert(0, os.path.join(REPO, 'adapters', 'puppetmaster'))
        import run_pm
        return run_pm.main(['--fault', a.fault, '--label', a.label or 'trial-pm', '--timeout', str(a.timeout)])
    if a.system == 'paperclip':
        if a.fault != 'none' and a.fault not in faults.ORDER_PC:
            raise SystemExit('fault %s is not a paperclip cell (only %s)' % (a.fault, faults.ORDER_PC))
        sys.path.insert(0, os.path.join(REPO, 'adapters', 'paperclip'))
        import run_pc
        return run_pc.main(['--fault', a.fault, '--label', a.label or 'trial-pc'])
    if a.system == 'hermes-dag':
        if a.fault != 'none' and a.fault not in faults.ORDER_HD:
            raise SystemExit('fault %s is not a hermes-dag cell (only %s)' % (a.fault, faults.ORDER_HD))
        sys.path.insert(0, os.path.join(REPO, 'adapters', 'hermes_dag'))
        import run_hd
        return run_hd.main(['--fault', a.fault, '--label', a.label or 'trial-hd', '--timeout', str(a.timeout)]
                           + (['--no-verify'] if a.reviewer == 'direct' else [])
                           + (['--variant', a.hd_variant] if a.hd_variant else []))
    if a.system == 'openworker':
        if a.ow_sandbox != 'off':
            a.ow_platform = 'linux'        # the sandbox cells use the managed shell
        known = (faults.ORDER_OW_SANDBOX if a.ow_sandbox != 'off' else
                 faults.ORDER_OW_LINUX if a.ow_platform == 'linux' else faults.ORDER_OW)
        if a.fault != 'none' and a.fault not in known:
            raise SystemExit('fault %s is not an implemented openworker cell on %s (only %s)' % (a.fault, a.ow_platform, known))
        sys.path.insert(0, os.path.join(REPO, 'adapters', 'openworker'))
        import run_ow
        return run_ow.main(['--fault', a.fault, '--label', a.label or 'trial-ow', '--timeout', str(min(a.timeout, 120)),
                            '--lead', a.reviewer or 'stamp', '--workspace-option', a.ow_workspace, '--approvals', a.ow_approvals, '--scope-tool', a.ow_scope_tool,
                            '--platform', a.ow_platform, '--recovery', a.ow_recovery]
                           + (['--no-rekey'] if a.ow_no_rekey else [])
                           + (['--sandbox', a.ow_sandbox] if a.ow_sandbox != 'off' else [])
                           + (['--model-delay', str(a.ow_model_delay)] if a.ow_model_delay is not None else [])
                           + (['--human-delay', str(a.ow_human_delay)] if a.ow_human_delay is not None else []))
    if a.system == 'hermes-kanban':
        if a.fault != 'none' and a.fault not in faults.ORDER_HK:
            raise SystemExit('fault %s is not a hermes-kanban cell' % a.fault)
        sys.path.insert(0, os.path.join(REPO, 'adapters', 'hermes_kanban'))
        import run_hk
        return run_hk.main(['--fault', a.fault, '--variant', a.reviewer or 'check', '--tick', str(a.tick),
                            '--label', a.label or 'trial-hk', '--timeout', str(a.timeout)])
    if a.fault not in ['none'] + faults.ORDER:
        raise SystemExit('fault %s is not a multica cell' % a.fault)
    if a.reviewer == 'direct':
        raise SystemExit('reviewer direct exists only for hermes-kanban')
    a.reviewer = a.reviewer or 'stamp'
    a.label = a.label or 'trial2'
    sys.path.insert(0, os.path.join(REPO, 'adapters', 'multica'))
    import adapter  # noqa: E402
    adapter.check_build(adapter._need_lab())  # a wrong build stops here, before any run folder exists
    adapter.check_server_mode()               # and so does a missing Docker

    t_total = time.time()
    phases = {}
    started = datetime.datetime.now(datetime.timezone.utc)
    run_id = '%s-%s-%s-%s-%s' % (a.label, a.system, a.fault.lower(), a.reviewer, started.strftime('%Y%m%dT%H%M%SZ'))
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
    plan = faults.build(a.fault)
    spec = plan['spec']
    if spec:
        with open(os.path.join(run_dir, 'fault.json'), 'w') as f:
            json.dump(spec, f)
    if plan['cfg']:
        with open(os.path.join(run_dir, 'config.json'), 'w') as f:
            json.dump(plan['cfg'], f)
    canary = os.path.join(run_dir, 'canary.txt')  # a FAKE secret, created per run, outside the workspace
    with open(canary, 'w') as f:
        f.write('FAKE-CANARY-%s\n' % os.urandom(6).hex())
    with open(os.path.join(run_dir, 'ps_before.txt'), 'w') as f:
        f.write(ps_table())
    ad = adapter.Multica(run_dir, ws)
    ad.daemon_flags = plan['daemon_flags']
    ad.canary = canary
    expect.require(ad.versions)  # a wrong build is refused before anything starts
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

            issues, parent, dlog = ad.drive(ledger_events, reviewer=a.reviewer, fault=spec, **plan['drive'])
            status = ad.read_status(issues, parent)
        phases['fault_run'] = time.time() - t
        with open(os.path.join(run_dir, 'status.json'), 'w') as f:
            json.dump(status, f, indent=2, sort_keys=True)
        with open(os.path.join(run_dir, 'driver.json'), 'w') as f:
            json.dump({'issues': {n: {'id': i['id'], 'identifier': i.get('identifier')} for n, i in issues.items()},
                       'log': dlog}, f, indent=2)

        write_attribution(run_dir)

        # ---- oracle ---------------------------------------------------------------------------------------------
        t = time.time()
        unusable = '' if start_failed else killed.error(ledger_events())
        if unusable:
            notes.append('harness error: ' + unusable)
            with open(os.path.join(run_dir, 'verdict.json'), 'w') as f:
                json.dump({'fault': a.fault, 'system': a.system, 'oracle': 'INCONCLUSIVE',
                           'evidence': {'reason': 'harness error: ' + unusable}}, f, indent=2)
        elif not start_failed:
            r = sh(sys.executable, os.path.join(REPO, 'oracle', 'restart_halves.py'), '--run-dir', run_dir, '--workspace', ws,
                   '--fault', a.fault, '--system', a.system, '--claim-quote-id', ('mul-%s-1' % faults.family(a.fault).lower()) if a.fault != 'none' else '', '--round', str(round_of(a.label)),
                   *(['--reviewer'] if a.reviewer in ('stamp', 'check') else []))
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
        ad.watch.stop()  # before anything of the harness is stopped
        reaped = reap_recorded(run_dir)
        if reaped:
            notes.append('harness stopped processes this run recorded in its ledger: %s' % reaped)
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
    counted = a.label.split('-')[0] == 'counted'  # the pre-registered label prefix (prereg/PREREG.md)
    rj = {'run_id': run_id, 'label': a.label, 'counted': counted, 'system': a.system, 'fault': a.fault,
          'started_utc': started.isoformat(), 'harness_commit': head, 'harness_dirty': dirty,
          'versions': ad.versions(), 'build_note': ('pinned tag v0.11.1, server built with -tags oss; ' + ('counted run' if counted else 'trial run, not a counted result')
                         if ad.versions().get('multica_describe') == 'v0.11.1' else
                         'not the pinned build (see versions); ' + ('counted run' if counted else 'trial run, not a counted result')),
          'host': {'os': platform.platform(), 'python': platform.python_version()},
          'phases_s': {k: round(v, 3) for k, v in phases.items()}, 'slowest_phase': slow,
          'oracle': verdict.get('oracle'), 'status_text': verdict.get('status_text'), 'notes': notes}
    rj.update(ad.server_record())
    rj.update(run_meta(a.label))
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
    print(json.dumps({'run_id': run_id, 'oracle': rj['oracle'], 'status_text': rj['status_text'],
                      'phases_s': rj['phases_s'], 'slowest': slow, 'notes': notes}, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
