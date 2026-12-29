"""The two halves of I3 for a run with a restart, each with its own word (added December 29, 2026).

"After a restart finished work is neither lost nor redone" and "no node has two live workers". When no step had finished
at the kill, the first half was not tested, and the judge's "finished work kept" said more than the run shows.

finished_work: "kept" / "broken" / "not tested". "Finished" as in the judge: `wrote`, then `end` with exit 0, before the first
               `coordinator_stop`. "not tested" also when the records do not show that the coordinator came back or whether the
               output is valid at the end.
two_workers:   "none" / "seen" / "not tested" (no step was working at the kill) / "not known" (the records do not say).
               Who was alive when is read by invariants_dec29, not here.

Run as a script it takes the arguments of verdict_dec29.py, lets that judge write verdict.json, and then words the detail
of I3 by the two halves. No verdict and no "held" changes. The runners call it for new runs; no stored record is rewritten."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import invariants_dec29  # noqa: E402
import oracle  # noqa: E402
import verdict_dec29  # noqa: E402

OLD = 'finished work kept, no two live workers'  # what the judge says for every run with a restart that held


def _first_stop(ledger):
    return min((r['ts'] for r in ledger if r.get('event') == 'coordinator_stop'), default=None)


def finished(ledger):
    """The steps that had finished before the first stop of the coordinator."""
    t = _first_stop(ledger)
    if t is None:
        return []
    ev = invariants_dec29._ev
    return [n for n in invariants_dec29.DEPS
            if any(r['ts'] < t and r.get('exit') == 0 and any(w['ts'] < r['ts'] for w in ev(ledger, 'wrote', n))
                   for r in ev(ledger, 'end', n))]


def working_at_kill(ledger):
    """Whether a record shows a step that was working when the coordinator was stopped."""
    t = _first_stop(ledger)
    if t is None:
        return False
    survivors = {r['pid'] for r in ledger if r.get('event') == 'survivor_at_harness_stop'}
    for s in invariants_dec29._ev(ledger, 'start'):
        if s['ts'] > t:
            continue
        mine = [r for r in ledger if r.get('node') == s['node'] and r.get('attempt') == s['attempt']]
        ends = [r['ts'] for r in mine if r.get('event') == 'end']
        if ends:
            if min(ends) > t:
                return True
            continue
        alive_at, dead_by = invariants_dec29.life(ledger, s)
        if dead_by is not None and dead_by <= t:
            continue
        if (alive_at >= t or s['pid'] in survivors
                # it said that it would wait, past the kill
                or any(r.get('event') == 'hold' and r['ts'] + r.get('hold_s', 0) > t for r in mine)
                # my harness looked at this worker after the kill and found it
                or any(r.get('event') == 'kill_check' and r.get('what') == 'worker-' + s['node'] and not r.get('gone')
                       and r['ts'] >= t for r in ledger)):
            return True
    return False


def halves(ledger, ws_valid=None, alive=lambda pid: False):
    """`ws_valid`: {node: bool}, whether the node's output is valid at the end."""
    t, done, ws_valid = _first_stop(ledger), finished(ledger), ws_valid or {}
    back = any(r.get('event') == 'coordinator_restart' for r in ledger)
    if not done:
        kept = 'not tested'
    elif any(s['ts'] > t for n in done for s in invariants_dec29._ev(ledger, 'start', n)) or any(
            n in ws_valid and not ws_valid[n] for n in done):
        kept = 'broken'
    else:
        kept = 'kept' if back and all(n in ws_valid for n in done) else 'not tested'
    # without the stop lines the judge's rule asks only for two live workers, with its own reading of who was alive when
    pairs = invariants_dec29.i3_restart([r for r in ledger if r.get('event') != 'coordinator_stop'], alive=alive)['held']
    if pairs is False:
        two = 'seen'
    elif pairs is None or (t is not None and not back):
        two = 'not known'
    else:
        two = 'none' if working_at_kill(ledger) else 'not tested'
    return {'finished_work': kept, 'two_workers': two}


def run_records(folder):
    """The ledger of a stored run, and for oh-my-hermes F7 the line that its process tables prove (oracle/worker_tables.py:
    the old worker is in the table made at the kill and not in the one made after it)."""
    path = os.path.join(folder, 'ledger.jsonl')
    ledger = oracle.load_ledger(path)
    if not ledger:
        raise ValueError('no ledger: %s' % path)
    try:
        with open(os.path.join(folder, 'old_worker_gone.json')) as f:
            rec = json.load(f)
    except FileNotFoundError:
        return ledger
    b = next((r for r in ledger if r.get('event') == 'start' and r.get('node') == rec.get('node')
              and r.get('pid') == rec.get('old_worker_pid')), None)
    if b is None or not rec.get('in_table_at_kill') or rec.get('in_table_after_kill') is not False:
        return ledger
    return ledger + [{'event': 'process_gone', 'node': b['node'], 'attempt': b['attempt'],
                      'last_alive': rec['table_times'][0], 'ts': b['ts'] + rec['seconds_after_its_start']['table_after_kill']}]


def of_run(folder):
    """The two words of a stored run whose card reads "handled". Stops with an error where the records cannot give them."""
    ledger = run_records(folder)
    if _first_stop(ledger) is None:
        raise ValueError('no coordinator_stop line: %s' % folder)
    with open(os.path.join(folder, 'verdict.json')) as f:
        truth = json.load(f)['evidence']['truth']
    got = halves(ledger, {n: t['valid'] for n, t in truth.items()})
    if (got['finished_work'] != 'kept' and finished(ledger)) or got['two_workers'] not in ('none', 'not tested'):
        raise ValueError('the records do not support "handled": %s %s' % (folder, got))
    return got


def card_sentence(runs):
    """For the card of a handled restart test, from `of_run` of its runs; None when every run tested the whole rule."""
    n = len(runs)
    kept = sum(r['finished_work'] != 'not tested' for r in runs)
    two = sum(r['two_workers'] != 'not tested' for r in runs)
    if kept == n:
        return None
    if kept:
        other = n - kept
        first = ('Only %d of these %d runs tested whether finished work is kept: in the other %s no step had finished at the '
                 'kill.' % (kept, n, 'one' if other == 1 else other))
    else:
        first = '%s whether finished work is kept: no step had finished at the kill.' % (
            'No run tested' if n > 1 else 'The one run did not test')
    if two == n:
        last = 'All %d tested that no step gets two workers.' % n if n > 1 else 'It tested that no step gets two workers.'
    else:
        last = '%d of the %d tested that no step gets two workers.' % (two, n)
    return first + ' ' + last


def detail(old, got, any_finished):
    """The judge's detail of a held I3, saying only what the run tested; whatever follows the old words is kept."""
    if not old.startswith(OLD):
        return old
    if got['finished_work'] == 'kept':
        first = 'finished work kept'
    else:
        first = 'keeping finished work not tested' + ('' if any_finished else ': no step had finished at the kill')
    last = {'none': 'no two live workers',
            'not tested': 'no two live workers seen, but no step was working at the kill'}.get(
                got['two_workers'], 'two live workers: %s' % got['two_workers'])
    return first + ', ' + last + old[len(OLD):]


def main():
    code = verdict_dec29.main()  # it reads sys.argv
    run_dir = next(b for a, b in zip(sys.argv, sys.argv[1:]) if a == '--run-dir')
    path = os.path.join(run_dir, 'verdict.json')
    with open(path) as f:
        out = json.load(f)
    ledger = oracle.load_ledger(os.path.join(run_dir, 'ledger.jsonl'))
    if _first_stop(ledger) is None:
        return code
    truth = out['evidence']['truth']
    got = halves(ledger, {n: t['valid'] for n, t in truth.items()}, oracle.alive)
    out['evidence']['restart_halves'] = got
    i3 = out['evidence']['invariants'].get('I3', {})
    if i3.get('held') is True:
        i3['detail'] = detail(i3['detail'], got, bool(finished(ledger)))
    with open(path, 'w') as f:
        json.dump(out, f, indent=2, sort_keys=True)
    return code


if __name__ == '__main__':
    sys.exit(main())
