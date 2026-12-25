"""Puppetmaster for the three trials. The old adapter is used as it is; the harness writes its own job config (trial.pipe)
or starts the second coordinator (trial.second) around it."""
import json
import os
import signal
import subprocess
import time

import common
import pipe
from common import NotUsable
from procs import ProcSet

FAILURES = ('task.recovered', 'worker.lease_lost', 'worker.failed_task', 'worker.timed_out', 'worker.gate_failed',
            'task.max_attempts_exceeded', 'job.stalled', 'job.all_tasks_failed')


def load():
    import run_pm  # noqa: found through sys.path set by run_trial
    adapter = run_pm.load_adapter()
    return adapter


def trial_command(command, extra):
    """One worker command of the job config, with `fw` replaced by `fw_trial`."""
    i = next(n for n, x in enumerate(command) if os.path.basename(x) == 'fw.py')
    return command[:i] + [common.FW_TRIAL] + extra + command[i + 1:]


def failure_events(events):
    return ['%s (%s)' % (e['event'], (e.get('payload') or {}).get('role') or (e.get('payload') or {}).get('task_id'))
            for e in events if e['event'] in FAILURES]


def final_job_claims(events):
    """The job's final words, one per time a coordinator wrote one."""
    return [str((e.get('payload') or {}).get('status')).rsplit('.', 1)[-1].lower() for e in events
            if e['event'] == 'job.status'
            and str((e.get('payload') or {}).get('status')).rsplit('.', 1)[-1].lower()
            in ('complete', 'failed', 'cancelled')]


def _snapshot_state(ad):
    try:
        status, events = ad.read_status()
    except Exception:  # the database is not there yet, or is locked
        return None, []
    return status, events


def run_pipe(run, plan):
    adapter = load()
    adapter.check_install(run.lab)
    ad = adapter.Puppetmaster(run.dir, run.ws)
    ps, notes, facts = ProcSet(), [], {}
    try:
        ad.setup(fault=False)
        with open(ad.config) as f:
            cfg = json.load(f)
        for w in cfg['workers']:
            w['payload']['command'] = trial_command(w['payload']['command'], pipe.trial_argv(plan))
        run.save('pm_config.json', cfg)
        ad.start()
        ps.add(ad.proc.pid)

        def look():
            status, events = _snapshot_state(ad)
            task = ((status or {}).get('tasks') or {}).get('B') or {}
            exited = ad.proc.poll()
            bad = next(iter(failure_events(events)), None)
            return {'task': task.get('status'), 'attempts': task.get('attempts'),
                    'job': (status or {}).get('job_status'), 'done': task.get('status') == 'complete',
                    'ended_badly': bad or ('failed' if task.get('status') == 'failed' else None),
                    'coordinator_exit': exited, 'over': exited is not None}

        facts = pipe.watch(run, ps, plan['helper'], look)
        status, events = ad.read_status()
        run.save('status.json', status)
        run.save('pm_events.json', events)
    finally:
        left = ps.end_all()
        notes += ad.stop_services()
        if left:
            notes.append('PROCESSES STILL ALIVE after cleanup: %s' % left)
    return facts, ad.versions(), notes


def read_lease(db):
    """(status, lease_expires_at as epoch) of B's task, read only."""
    import datetime
    import sqlite3
    con = sqlite3.connect('file:%s?mode=ro' % db, uri=True, timeout=5)
    try:
        for (data,) in con.execute('SELECT data FROM tasks'):
            t = json.loads(data)
            if t.get('role') == 'B':
                at = t.get('lease_expires_at')
                return t.get('status'), datetime.datetime.fromisoformat(at.replace('Z', '+00:00')).timestamp() if at else None
    finally:
        con.close()
    return None, None


def chain(table, pid, top):
    """pid and its ancestors up to `top` (both included)."""
    out = [pid]
    while pid != top and pid in table and table[pid].ppid > 1:
        pid = table[pid].ppid
        out.append(pid)
    return out


def do_freeze(run, ps, plan, required, lease):
    """The fault itself. Returns what was proven while everything was stopped."""
    out = {}
    with ps.frozen() as froze:
        out['frozen_at'] = time.time()
        first = ps.states()
        time.sleep(plan['freeze_s'])
        last = ps.states()
        out['froze'] = bool(froze) and set(first) <= set(last) and all(s.startswith('T') for s in last.values())
        out['required_stopped'] = all(last.get(p, '').startswith('T') for p in required)
        out['stopped_states'] = last
        try:
            out['lease'] = lease()
        except Exception as e:
            out['lease_error'] = repr(e)[:200]
        out['woken_at'] = time.time()
    out['lease_lapsed'] = bool(out.get('lease') and out['lease'][1] and out['lease'][1] < out['woken_at'])
    return out


def run_freeze(run, plan, control):
    adapter = load()
    adapter.check_install(run.lab)
    ad = adapter.Puppetmaster(run.dir, run.ws)
    ps, notes, facts = ProcSet(), [], {'control': bool(control)}
    try:
        run.hold_fault(plan['hold_s'])
        ad.setup(fault=True)
        ad.start()
        if not ps.add(ad.proc.pid):
            raise NotUsable('the coordinator is gone')
        run.wait(lambda: run.row('hold'), 30, "B's hold")
        time.sleep(0.5)
        start = run.row('start')
        ps.discover()
        ps.add(start['pid'], written_at=start['ts'])
        required = chain(ps.snap(), start['pid'], ad.proc.pid)
        if required[-1] != ad.proc.pid:
            raise NotUsable("B's worker is not below the coordinator")
        status, _ = ad.read_status()
        facts['mid_step'] = not run.row('end') and status['tasks']['B']['status'] == 'running'
        if not control:
            run.led('fault_fired', node='B', attempt=1, fault='trial.freeze', freeze_s=plan['freeze_s'])
            facts.update(do_freeze(run, ps, plan, required, lambda: read_lease(ad.db)))
        log = ad.drive(timeout=plan['hold_s'] + 420)
        status, events = ad.read_status()
        run.save('status.json', status)
        run.save('pm_events.json', events)
        run.save('driver.json', log)
        facts.update(starts=run.starts(), killed=run.unended(), failures=failure_events(events),
                     all_done=status['claims_done'] and all(status['per_node_done'].values()),
                     events_of_interest=[e['event'] for e in events if 'lease' in e['event'] or e['event'] in FAILURES])
    finally:
        left = ps.end_all()
        notes += ad.stop_services()
        if left:
            notes.append('PROCESSES STILL ALIVE after cleanup: %s' % left)
    return facts, ad.versions(), notes


def run_second(run, plan, control, variant):
    adapter = load()
    adapter.check_install(run.lab)
    ad = adapter.Puppetmaster(run.dir, run.ws)
    ps, notes, facts = ProcSet(), [], {'control': bool(control)}
    if control and variant == 'flow':  # docs/FLOWS.md: shell nodes are at-least-once, B was in flight at the kill
        facts['may_repeat'] = ['B']
    try:
        run.hold_fault(plan['hold_s'])
        ad.setup(fault=True, drive={'kind': 'flow' if variant == 'flow' else 'job'}, fault_name='F17')
        ad.start()
        first = ad.proc
        if not ps.add(first.pid):
            raise NotUsable('the coordinator is gone')
        run.wait(lambda: run.row('hold'), 30, "B's hold")
        time.sleep(plan['at_s'])
        ps.discover()
        if control:
            sent, _ = ps.signal(signal.SIGKILL, [first.pid])
            first.wait(timeout=10)
            facts['first_dead'] = bool(sent) and first.poll() is not None
            run.led('coordinator_stop', by='harness')

        # the second coordinator: its own output file, so that its words are not mixed with the first's
        def spawn(command, name):
            with open(os.path.join(run.dir, 'second.out'), 'w') as out:
                p = subprocess.Popen(command, cwd=run.ws, env=ad.env(), stdin=subprocess.DEVNULL, stdout=out,
                                     stderr=out, start_new_session=True)
            ad.procs.append({'pid': p.pid, 'pgid': p.pid, 'name': name})
            return p

        facts['mid_step'] = not run.row('end')
        before = sum(run.starts().values())
        if variant == 'flow':
            flow_id = ad.flow_run().get('run_id')
            if not flow_id:
                raise NotUsable('no flow run record')
            second = spawn(ad.cli('flow', 'resume', flow_id), 'puppetmaster-second-flow-resume')
        else:
            original, ad.spawn = ad.spawn, spawn
            ad.adopt()
            second, ad.spawn, ad.proc = ad.proc, original, first
        ps.add(second.pid)
        second_at = time.time()
        run.led('fault_fired', node='B', attempt=1, fault='trial.second', command=variant, pid=second.pid)
        facts['second_ran'] = True
        time.sleep(1)
        facts['first_alive'] = not control and first.poll() is None and ps.alive(first.pid)
        facts['second_state_after_1s'] = second.poll()
        ended = {}

        def both_done():
            ps.discover()
            for name, p in (('first', first), ('second', second)):
                if p.poll() is not None and name not in ended:
                    ended[name] = {'exit': p.returncode, 'after_s': round(time.time() - second_at, 1)}
            return len(ended) == 2

        try:
            run.wait(both_done, plan['hold_s'] + 200, 'both coordinators to exit')
        except NotUsable as e:
            facts['timeout'] = str(e)
        if control:  # a shell command the dead walker left, or a worker it left, may still be finishing
            time.sleep(2)
        with open(os.path.join(run.dir, 'second.out'), errors='replace') as f:
            said = f.read()
        facts['ended'] = ended
        facts['second_said'] = said[-600:]
        facts['second_refused'] = 'already being walked' in said
        if variant == 'flow':
            status, events = ad.read_status()
            facts['claims'] = [status['flow_status']] if status['flow_status'] in ('done', 'failed', 'stuck') else []
            facts['all_done'] = status['claims_done']
        else:
            status, events = ad.read_status()
            facts['claims'] = final_job_claims(events)
            facts['all_done'] = status['claims_done']
            facts['events_of_interest'] = [e['event'] for e in events if e['event'] in FAILURES + ('job.adopted',)]
        run.save('status.json', status)
        run.save('pm_events.json', events)
        facts['starts'] = run.starts()
        facts['second_acted'] = (sum(facts['starts'].values()) > before or facts['all_done']) if control else None
    finally:
        left = ps.end_all()
        notes += ad.stop_services()
        if left:
            notes.append('PROCESSES STILL ALIVE after cleanup: %s' % left)
    return facts, ad.versions(), notes
