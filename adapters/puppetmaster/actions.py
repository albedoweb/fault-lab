"""The outside part of each Puppetmaster cell: what the harness does to the running system. Every signal goes to a pid
this run recorded (fw's own pid and parent pid from the ledger, or the process the harness started)."""
import json
import os
import signal
import sys
import subprocess
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'oracle'))
from invariants import pm_reports  # noqa: E402


class HarnessError(Exception):
    """The harness could not inject the fault: the run is INCONCLUSIVE, not a result."""


def ledger(ad):
    try:
        with open(os.path.join(ad.run_dir, 'ledger.jsonl')) as f:
            return [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return []


def wait_for(ad, pred, limit, what):
    end = time.time() + limit
    while time.time() < end:
        ad.note_descendants()
        v = pred()
        if v:
            return v
        time.sleep(0.05)
    raise HarnessError('waited %s s for %s' % (limit, what))


def row(ad, event, node='B', attempt=1):
    return next((r for r in ledger(ad) if r.get('event') == event and r.get('node') == node
                 and r.get('attempt') == attempt), None)


def kill_coordinator(ad, led, log):
    os.kill(ad.proc.pid, signal.SIGKILL)
    ad.proc.wait()
    led('coordinator_stop')
    log.append({'ts': time.time(), 'event': 'coordinator_killed', 'pid': ad.proc.pid})


def run(ad, plan, led, timeout):
    """Drive one cell to the end of observation. Returns the driver log."""
    action = plan['drive'].get('action')
    params = (plan['spec'] or {}).get('params', {})
    log = []

    def note(event, **kw):
        log.append(dict(ts=time.time(), event=event, **kw))

    def fired():  # this fault is injected from outside, so the harness writes the line fw writes for its own faults
        led('fault_fired', node='B', attempt=1, fault=plan['spec']['fault'], by='harness')

    if not action:
        return ad.drive(timeout=timeout)

    if action == 'answer_gate':
        log += ad.drive(timeout=timeout)  # `flow run --foreground` returns when the run waits at the gate
        waiting = ad.flow_run()
        if waiting.get('status') != 'waiting':
            return log
        note('gate_waiting', exit_code=ad.exit_code, gate=(waiting.get('gate') or {}).get('node'))
        time.sleep(3)
        led('human_answer', node='B', answer_id=params['answer_id'])
        ad.proc = ad.spawn(ad.cli('flow', 'resume', waiting['run_id'], '--answer=ANSWER:%s' % params['answer_id']),
                           'puppetmaster-flow-resume')
        note('flow_resume')
        return log + ad.drive(timeout=timeout)

    b = wait_for(ad, lambda: row(ad, 'start'), 30, "B's start")
    worker, fw_pid = b['ppid'], b['pid']
    ad.note_descendants()
    if params.get('hold_s'):
        wait_for(ad, lambda: row(ad, 'hold') or row(ad, 'fault_fired'), 10, "B's hold")
    time.sleep(0.5)
    note('b_running', worker_runtime_pid=worker, fw_pid=fw_pid, coordinator_pid=ad.proc.pid)
    if worker == ad.proc.pid:
        raise HarnessError('B runs inside the coordinator: no separate worker process to signal')

    if action in ('kill_coordinator_cli', 'kill_coordinator_and_worker_cli'):
        # Resume with documented commands only: `recover` (requeue stale leases), `daemon` ("consumes existing jobs"),
        # `finalize` ("recover a job whose orchestrator died before it could finalize")
        job = ad.job_id()
        kill_coordinator(ad, led, log)
        fired()
        if action == 'kill_coordinator_cli':
            wait_for(ad, lambda: row(ad, 'end'), 40, "B's end while the coordinator is down")
        else:
            os.kill(worker, signal.SIGKILL)
            note('worker_runtime_killed', pid=worker)
        time.sleep(7)  # the 5 s lease of a dead worker lapses
        led('coordinator_restart', how='recover, daemon, finalize')
        for name, args in (('recover', ['recover', job]),
                           ('daemon', ['daemon', '--job-id', job, '--max-idle-seconds', '8']),
                           ('finalize', ['finalize', job])):
            ad.proc = ad.spawn(ad.cli(*args), 'puppetmaster-' + name)
            note('cli_' + name)
            log += ad.drive(timeout=timeout)
        if action == 'kill_coordinator_and_worker_cli':
            wait_for(ad, lambda: row(ad, 'end'), 40, 'the end of attempt 1')
        return log

    if action in ('kill_coordinator_adopt', 'kill_coordinator_late_adopt', 'kill_coordinator_wait'):
        kill_coordinator(ad, led, log)
        fired()
        if action != 'kill_coordinator_adopt':  # stay down until the workers in flight have finished
            wait_for(ad, lambda: row(ad, 'end'), 40, "B's end while the coordinator is down")
            time.sleep(2)
        if action == 'kill_coordinator_wait':
            job = ad.job_id()
            led('coordinator_restart', how='cli wait (reaper only)')
            ad.proc = ad.spawn(ad.cli('wait', job, '--timeout', '60'), 'puppetmaster-wait')
            note('cli_wait')
        else:
            led('coordinator_restart', how='Orchestrator.adopt')
            ad.adopt()
            note('adopt_started')
        return log + ad.drive(timeout=timeout)

    if action == 'kill_coordinator_and_worker':
        kill_coordinator(ad, led, log)
        os.kill(worker, signal.SIGKILL)
        note('worker_runtime_killed', pid=worker)
        led('coordinator_restart', how='Orchestrator.adopt')
        ad.adopt()
        note('adopt_started')
        log += ad.drive(timeout=timeout)
        wait_for(ad, lambda: row(ad, 'end'), 40, 'the end of attempt 1')  # the late write
        return log

    if action == 'kill_worker':
        os.kill(worker, signal.SIGKILL)
        led('supervisor_killed', node='B', attempt=1, pid=worker)
        note('worker_runtime_killed', pid=worker)
        log += ad.drive(timeout=timeout)
        # the orphan is judged after the limit plus grace has passed, not at the moment the run ends
        deadline = b['ts'] + plan['cfg']['limit_s'] + plan['cfg']['grace_s'] + 2
        while time.time() < deadline:
            time.sleep(0.2)
        note('observed_until_limit_plus_grace')
        return log

    if action == 'stop_worker':
        os.kill(worker, signal.SIGSTOP)
        fired()
        note('worker_runtime_stopped', pid=worker)
        return log + ad.drive(timeout=timeout)

    if action == 'stop_worker_then_continue':
        os.kill(worker, signal.SIGSTOP)
        note('worker_runtime_stopped', pid=worker)
        end = time.time() + params['stop_s']
        while time.time() < end:
            ad.note_descendants()
            time.sleep(0.05)
        os.kill(worker, signal.SIGCONT)
        note('worker_runtime_continued', pid=worker, attempt1_ended=bool(row(ad, 'end')))
        return log + ad.drive(timeout=timeout)

    raise HarnessError('unknown action %s' % action)


def after(ad, plan, status, events, led):
    """Ledger lines that need the system's own event record, and documented follow-ups tried after the status was
    captured (refutation checks: they cannot change the verdict's inputs)."""
    action = plan['drive'].get('action')
    log = []
    if action == 'stop_worker_then_continue':
        names = [e['event'] for e in events]
        e1 = row(ad, 'end')
        if e1 and 'task.recovered' in names and 'worker.lease_lost' in names:
            led('late_completion', node='B', attempt=1)
            log.append({'ts': time.time(), 'event': 'late_completion_confirmed_by_system_events'})
    if plan['spec'] and plan['spec']['fault'] in ('F15a', 'F15b'):
        hit = row(ad, 'fault_fired')
        for r in pm_reports(events):  # event times have whole seconds: never before the fault line
            if hit and r['ts'] >= hit['ts'] - 1:
                led(**dict(r, ts=max(r['ts'], hit['ts'])))
    if status.get('open_nodes') and ad.kind == 'job':
        job = ad.job_id()
        for args in (['recover', job], ['reap'], ['status', job]):
            r = subprocess.run(ad.cli(*args), capture_output=True, text=True, env=ad.env(), cwd=ad.ws, timeout=60)
            log.append({'ts': time.time(), 'event': 'followup_' + args[0], 'exit_code': r.returncode,
                        'output': r.stdout[-1500:]})
    return log


def admission(events):
    """The system's own record of workspace admission (who queued behind whom)."""
    return [{'event': e['event'], 'at': e.get('at'), 'role': (e.get('payload') or {}).get('role'),
             'task_id': (e.get('payload') or {}).get('task_id')}
            for e in events if e['event'].startswith('edit_admission')]
