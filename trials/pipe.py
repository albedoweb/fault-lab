"""trial.pipe: the worker ends, a helper keeps its output open. The watch is the same for every system; the system's
part is `look()`, which says whether B is done, how B's attempt ended if badly, and whether the run is over."""
import time

from common import NotUsable
from fw_trial import descriptors
from plans import WATCH_AFTER_HELPER_S


def trial_argv(plan):
    return ['--trial-helper', plan['helper'], '--trial-node', 'B', '--trial-sleep', plan['helper_s']]


def watch(run, ps, mode, look, window=420):
    """Returns the facts of trials/verdict.pipe."""
    f = {'mode': mode, 'exit_ts': None, 'done_ts': None, 'helper_alive_after_exit': False, 'descriptors': None,
         'helper_end_ts': None, 'ended_badly': None, 'timeline': []}
    helper, last, t0, over_since = None, None, time.time(), None
    while time.time() - t0 < window:
        ps.discover()
        now = time.time()
        for r in run.ledger():
            if r.get('event') in ('start', 'child') and r['pid'] not in ps.known:
                ps.add(r['pid'], written_at=r['ts'])
            if r.get('event') == 'child' and r.get('kind') == 'helper':
                helper = r
            if r.get('event') == 'descriptors' and r.get('node') == 'B':
                f['descriptors'] = {k: r.get(k) for k in ('worker', 'helper', 'error')}
        done = run.row('worker_exit')
        start = run.row('start')
        if done and start and f['exit_ts'] is None and not ps.alive(start['pid']):
            f['exit_ts'] = done['ts']
        if helper and f['exit_ts'] is not None:
            alive = ps.alive(helper['pid'])
            if alive and not f['helper_alive_after_exit'] and now - f['exit_ts'] >= 2:
                fds = descriptors(helper['pid']).get(helper['pid'])
                want = (f['descriptors'] or {}).get('helper')
                f['helper_alive_after_exit'] = bool(fds and want and fds.get('1') == want.get('1'))
                f['helper_fds_after_exit'] = fds
            if not alive and f['helper_end_ts'] is None:
                f['helper_end_ts'] = now
        state = look()
        if state != last:
            last = state
            f['timeline'].append(dict(state, ts=now))
        if state['done'] and f['done_ts'] is None:
            f['done_ts'] = state.get('done_ts') or now
        f['ended_badly'] = f['ended_badly'] or state.get('ended_badly')
        helper_over = mode == 'none' or f['helper_end_ts'] is not None
        if state['over'] and helper_over and f['exit_ts'] is not None:
            over_since = over_since or now
            if now - max(over_since, f['helper_end_ts'] or 0) >= (WATCH_AFTER_HELPER_S if not f['done_ts'] else 10):
                break
        else:
            over_since = None
        time.sleep(0.2)
    f['watched_until'] = time.time()
    f['helper_pgid_is_worker'] = bool(helper and run.row('start') and helper.get('pgid') == run.row('start').get('pgid'))
    f['helper_ran_s'] = None if not (f['helper_end_ts'] and helper) else round(f['helper_end_ts'] - helper['ts'], 1)
    f['starts'] = run.starts()
    f['writes'] = sum(1 for r in run.ledger() if r.get('event') == 'wrote' and r.get('node') == 'B')
    f['output_ok'] = run.output_ok()
    if not f['starts']['B']:
        raise NotUsable("B's worker never started")
    return f
