"""Paperclip for trial.pipe. The adapter of the old cells is loaded as it is, in an instance of its own; the only
change, made on that instance, is that `fw` is replaced by `fw_trial` in each agent's command."""
import datetime
import os
import time

import common
import pipe
from procs import ProcSet


def epoch(iso):
    return datetime.datetime.fromisoformat(iso.replace('Z', '+00:00')).timestamp() if iso else None


def trial_config(original, extra):
    """`agent_config` of the adapter, with `fw` replaced by `fw_trial` and the trial's options added."""
    def build(*a, **k):
        cfg = original(*a, **k)
        args = cfg['args']
        i = next(n for n, x in enumerate(args) if os.path.basename(x) == 'fw.py')
        cfg['args'] = args[:i] + [common.FW_TRIAL] + extra + args[i + 1:]
        return cfg
    return build


def state_of(issue_status, runs):
    """What Paperclip says about B. Done: the issue is `done`, no run of B is active and the last one succeeded."""
    statuses = [r.get('status') for r in runs]
    active = any(s in ('queued', 'running', 'scheduled_retry') for s in statuses)
    last = runs[-1] if runs else {}
    bad = next((s for s in statuses if s in ('failed', 'timed_out', 'cancelled')), None)
    done = issue_status == 'done' and not active and last.get('status') == 'succeeded'
    return {'issue': issue_status, 'runs': statuses, 'done': done, 'done_ts': epoch(last.get('finishedAt')) if done else None,
            'ended_badly': bad, 'active': active}


def run_pipe(run, plan):
    import run_pc  # noqa: found through sys.path set by run_trial
    adapter = run_pc.load_adapter()
    adapter.check_install(os.path.join(run.lab, 'pkg'))
    adapter.agent_config = trial_config(adapter.agent_config, pipe.trial_argv(plan))
    ad = adapter.Paperclip(run.dir, run.ws, run.lab)
    ps, notes, facts = ProcSet(), [], {}
    try:
        ad.setup()
        ad.start()
        if plan.get('nodone'):  # the worker does its work and exits 0 but never marks its issue done
            built = adapter.agent_config
            def nodone(*a, **k):
                cfg = built(*a, **k)
                cfg['args'][-1:] = ['-c', 'raise SystemExit(0)']
                return cfg
            adapter.agent_config = nodone
        ad.create_graph(False, timeout_sec=plan['timeoutSec'])
        probe = {}

        def look():
            issues, runs, _ = ad.snapshot()
            mine = sorted(runs['B'], key=lambda r: r.get('createdAt') or '')
            st = state_of(issues['B']['status'], mine)
            done_c_d = all(issues[n]['status'] == 'done' for n in common.NODES)
            st['over'] = not any(r.get('status') in adapter.ACTIVE_RUNS for rs in runs.values() for r in rs) \
                and (done_c_d or st['ended_badly'] is not None)
            st['issue_done_all'] = done_c_d
            gone = run.row('worker_exit')
            if plan.get('wake') and gone and not probe and time.time() - gone['ts'] > 15:
                # a second wake of the same agent while the first run is still `running`
                probe['answer'] = ad.api('POST', '/agents/%s/wakeup' % ad.agents['B'], {'source': 'on_demand'})
                probe['at_after_exit_s'] = round(time.time() - gone['ts'], 1)
            return st

        facts = pipe.watch(run, ps, plan['helper'], look)
        ad.sample()
        time.sleep(plan.get('linger', 0))  # does anything else happen to the task after the run ended?
        issues, runs, _ = ad.snapshot()
        agent = next(a for a in ad.api('GET', '/companies/%s/agents' % ad.company) if a['id'] == ad.agents['B'])
        t0 = (run.row('worker_exit') or {}).get('ts') or 0
        run.save('after.json', {
            'issue_B': issues['B'].get('status'), 'agent': {k: agent.get(k) for k in ('status', 'errorReason', 'pauseReason')},
            'probe': probe,
            'runs_B': [{'status': r.get('status'), 'error': r.get('error'), 'source': r.get('invocationSource'),
                        'retryOf': r.get('retryOfRunId'), 'wake': (r.get('contextSnapshot') or {}).get('wakeReason'),
                        'created_after_exit_s': round((epoch(r.get('createdAt')) or 0) - t0, 1),
                        'started_after_exit_s': r.get('startedAt') and round(epoch(r.get('startedAt')) - t0, 1),
                        'finished_after_exit_s': r.get('finishedAt') and round(epoch(r.get('finishedAt')) - t0, 1)}
                       for r in sorted(runs['B'], key=lambda r: r.get('createdAt') or '')]})
        status = ad.read_status()
        run.save('status.json', status)
    finally:
        left = ps.end_all()  # the worker and the helper; the server is stopped by its adapter below
        notes += ad.stop_services()
        if left:
            notes.append('PROCESSES STILL ALIVE after cleanup: %s' % left)
    return facts, ad.versions(), notes
