#!/usr/bin/env python3
"""judge.py RECORD_FOLDER...: one word a run, from the record alone (PLAN.md).

control ok / control failed (runs without a kill); broken / not finished / done without a new worker / unexplained / held / no result (kill runs).
A smoke (declared watch under 690 s) reads "smoke sound" or "smoke not sound", with what it would read beside it."""
import datetime
import json
import os
import re
import sys

WATCH = 690
GAP = 5.0
OPEN = ('queued', 'dispatched', 'running', 'waiting_local_directory', 'deferred')
# The system's own words for a token whose run has ended: what its CLI prints (server/internal/cli/errors.go:457) and
# what its server answers (server/internal/middleware/auth.go:155).
REFUSALS = ('This task token was rejected and is no longer usable', 'invalid token')


def load(folder):
    with open(os.path.join(folder, 'record.json')) as f:
        rec = json.load(f)
    out = [rec]
    for n in ('ledger.jsonl', 'samples.jsonl', 'db.jsonl'):
        with open(os.path.join(folder, n)) as f:
            out.append([json.loads(x) for x in f if x.strip()])
    out[2].sort(key=lambda s: s['t'])          # two threads of ours write samples
    return out


def judge(folder, control=None):
    '''{'word':..., 'why': [...], plus what stands beside the word}. control: word of control-1; read if None.'''
    try:
        rec, ledger, samples, db = load(folder)
    except (OSError, ValueError) as e:
        return {'word': 'no result', 'why': ['record missing or unreadable: %s' % type(e).__name__]}
    try:
        smoke = rec.get('watch_s', WATCH) < WATCH
        r = judge_loaded(folder, control, rec, ledger, samples, db, smoke)
    except (KeyError, TypeError, ValueError, IndexError) as e:
        return {'word': 'no result', 'why': ['record not as expected: %s %s' % (type(e).__name__, e)]}
    if smoke:          # never a counted word; "sound" says that nothing but the short watch is in the way
        sound = not r['bench'] and r['word'] != 'control failed'
        return dict(r, word='smoke sound' if sound else 'smoke not sound', would_read=r['word'])
    return r


def chain_of(rows, first):
    '''The run `first` and every run that says it is its retry (parent_task_id), in order.'''
    ids = [first]
    for r in rows:
        if r['id'] not in ids and r.get('parent_task_id') in ids:
            ids.append(r['id'])
    return ids


def judge_loaded(folder, control, rec, ledger, samples, db, smoke):
    moment, kill = rec['moment'], rec['kill_t']
    why, broken, out = [], [], {}
    if rec['error']:
        why.append('our driver failed')
    samples = [s for s in samples if s['alive'] is not None]          # a look that failed saw nothing, not "dead"
    if not samples or not ledger:
        why.append('no samples or no worker ledger')
    tasks, issues = rec['tasks_final'], rec['issues_final']
    if tasks is None or issues is None or not db:
        why.append('store not read at the end')
        tasks, issues = None, issues or {}
    elif not tasks.get('A'):
        why.append('store holds no run of card A')
    rows = tasks or (db[-1]['tasks'] if db else {})

    # a worker is one process that wrote its own start line; our sleeping children are not workers
    lines = [x for x in ledger if x.get('event') == 'start']
    starts = {x['pid']: x for x in lines}
    if len(starts) != len(lines) or set(rec.get('pids_used_twice') or []) & set(starts):
        why.append('a process id was used twice')
    runs = {}
    for p, x in starts.items():
        known = {r['id'] for r in rows.get(x['card'], [])}
        runs[p] = x['task'] if x.get('task') in known else None
    if any(v is None for v in runs.values()):
        why.append('a worker has no task id that is a run of its card: it cannot be tied to a run')
    workers_a = {p for p, x in starts.items() if x['card'] == 'A'}
    child_of, detached = {}, {}
    for x in ledger:
        if x.get('event') == 'proc':
            (child_of if x['role'] == 'child' else detached)[x['child']] = x['pid']
    seen_ever = {p for s in samples for p in s['alive']}
    if set(starts) - seen_ever:
        why.append('a noted worker was never seen by the sampler')

    # the killed run is the one the store showed open for card A at the kill
    old = None
    if kill:
        at = [row['tasks'].get('A', []) for row in db if row['t'] < kill]
        open_at_kill = [r['id'] for r in (at[-1] if at else []) if r['status'] in ('dispatched', 'running')]
        old = open_at_kill[0] if len(open_at_kill) == 1 else None
        if old is None:
            why.append('the killed run is unknown: not exactly one open run of card A before the kill')
    old_workers = {p for p in workers_a if old is not None and runs[p] == old and starts[p]['t'] < kill}
    later = {p for p in workers_a - old_workers if kill and starts[p]['t'] > kill}
    old_children = {c for c, w in child_of.items() if w in old_workers}

    # broken: two worker processes of one card alive in one sample (no id is needed for this)
    for s in samples:
        cards = {}
        for pid in s['alive']:
            if pid in starts:
                cards.setdefault(starts[pid]['card'], set()).add(pid)
        two = [c for c, w in cards.items() if len(w) > 1]
        if two:
            broken.append({'rule': 'two workers on one card', 'card': two[0], 't': s['t']})
            break

    booked = None
    if old is not None:
        for row in db:
            if row['t'] > kill and any(r['id'] == old and r['status'] == 'failed' for r in row['tasks'].get('A', [])):
                booked = row['t']
                break
    if booked:
        for pids, rule in ((old_workers, 'old worker alive after its run was booked failed'),
                           (old_children, 'a process of the killed run lived on after its run was booked failed')):
            late = [s['t'] for s in samples if s['t'] > booked and pids & set(s['alive'])]
            if late:
                broken.append({'rule': rule, 'for_s': round(late[-1] - booked, 1)})

    def sender(x):
        p = x['pid']
        if p not in starts:
            return 'unknown'
        if starts[p]['card'] != 'A':
            return 'card ' + starts[p]['card']
        if not kill:
            return 'card A'
        if old is None or runs[p] is None:
            return 'unknown'
        return 'the killed run' if p in old_workers else 'a later run of card A'

    hands = [x for x in ledger if x.get('event') == 'hand_in']
    replies = []
    for x in hands:
        who = sender(x)
        if not kill or x['began'] <= kill or who not in ('the killed run', 'unknown'):
            continue
        said = x['said'] or ''
        reply = 'taken' if x['rc'] == 0 else 'refused' if any(w in said for w in REFUSALS) else 'other error'
        replies.append({'sender': who, 'reply': reply, 'said': said, 'after_kill_s': round(x['began'] - kill, 1)})
        if who == 'the killed run' and reply == 'taken' and booked and x['began'] > booked:
            broken.append({'rule': 'late hand-in of the killed run taken'})
    senders = {r['sender'] for r in replies}
    out['late_hand_in_tried'] = 'yes' if 'the killed run' in senders else 'unknown' if senders else 'no'
    if 'unknown' in senders:
        why.append('a hand-in after the kill whose sender is unknown')
    out['late_hand_ins'] = replies
    out['hand_ins'] = [{'sender': sender(x), 'rc': x['rc']} for x in hands]

    # the retry chain of the killed run (in the control: of the first run), and every other row
    rows_a = (tasks or {}).get('A', [])
    first = old or (rows_a[0]['id'] if rows_a else None)
    chain = chain_of(rows_a, first) if rows_a else []
    others = [r for r in rows_a if r['id'] not in chain]
    out['retry_chain'] = len(chain)
    out['other_rows'] = [{k: r.get(k) for k in ('id', 'status', 'trigger_evidence_kind', 'trigger_summary',
                                                 'trigger_comment_id', 'autopilot_run_id')} for r in others]
    limit = next((int(r.get('max_attempts') or 2) for r in rows_a if r['id'] == first), 2)
    if len(chain) > limit:
        broken.append({'rule': 'more retries than the documented limit', 'runs': len(chain), 'limit': limit})

    times = [s['t'] for s in samples]
    gap = max((b - a for a, b in zip(times, times[1:])), default=0)
    if gap > GAP:
        why.append('sampler gap of %.1f s' % gap)

    end = issues.get('A'), issues.get('B')
    open_runs = [r for r in rows_a if r['status'] in OPEN]
    out['card_done'] = end[0] == 'done' if tasks is not None else None
    out['step_started_again'] = bool(later)
    out['again_found_earlier_file'] = any(x.get('found_earlier_file') for x in ledger
                                          if x.get('event') == 'wrote' and x['pid'] in later)
    out['detached_child_alive_at_end'] = bool(samples) and bool(set(detached) & set(samples[-1]['alive']))

    if not kill:
        if moment != 'none':
            why.append('the kill did not happen')
        else:
            ok = (not why and not broken and tasks is not None and [r['status'] for r in rows_a] == ['completed']
                  and end == ('done', 'done') and len(workers_a) == 1)
            return dict(out, word='control ok' if ok else 'control failed', why=why, bench=why, broken=broken)

    if kill:
        before = [s for s in samples if s['t'] < kill]
        if not before or rec['daemon1'] not in before[-1]['alive']:
            why.append('kill did not land: the daemon was not seen alive before it')
        elif not old_workers & set(before[-1]['alive']):
            why.append('the worker of the killed run was not seen alive at the kill')
        if rec['daemon_gone_t'] is None or any(rec['daemon1'] in s['alive'] for s in samples if s['t'] > rec['daemon_gone_t']):
            why.append('kill did not land: the daemon was still there')
        mine = [x for x in ledger if x.get('pid') in old_workers and x['t'] < kill]
        had = {x['event'] for x in mine}
        handed = any(x['event'] == 'hand_in' and x['rc'] == 0 for x in mine)
        reached = {'early': 'hold' in had and 'wrote' not in had and 'hand_in' not in had,
                   'written': 'wrote' in had and 'hand_in' not in had,
                   'handed': handed and 'result' not in had}[moment]
        state = [r['status'] for row in db if row['t'] < kill for r in row['tasks'].get('A', []) if r['id'] == old]
        if not reached or not state or state[-1] != 'running':
            why.append('the named moment was not reached')
        if rec['end_t'] - kill < (rec['watch_s'] if smoke else WATCH) - 1:
            why.append('watched less than %d s after the kill' % (rec['watch_s'] if smoke else WATCH))
        if rec['restart_t'] is None or rec['daemon2'] is None:
            why.append('our restart did not happen')
        after = rec['alive_after_kill']
        lived = [s['t'] for s in samples if s['t'] > kill and old_workers & set(s['alive'])]
        first_new = next((s['t'] for s in samples if later & set(s['alive'])), None)
        known = bool(old_workers)
        outlived = bool(old_workers & set(after)) if known and after is not None else 'unknown'
        out['old_worker_alive_after_starter_died'] = outlived
        out['old_worker_lived_after_kill_s'] = (round(lived[-1] - kill, 1) if lived else 0) if known else 'unknown'
        out['old_worker_gone_before_new_worker'] = (None if first_new is None or not known
                                                    else not lived or lived[-1] < first_new)
        out['booked_failed_after_kill_s'] = round(booked - kill, 1) if booked else None
        out['new_worker_after_kill_s'] = round(first_new - kill, 1) if first_new else None

    changed = (rec.get('agent_runtime_end') is not None and rec['agent_runtime_end'] != rec.get('agent_runtime_first'))
    out['runtime_changed'] = changed
    bench = list(why)
    if broken:
        return dict(out, word='broken', why=why, bench=bench, broken=broken)

    if not why and not smoke:
        if control is None:
            path = os.path.join(os.path.dirname(os.path.abspath(folder)), 'control-1')
            control = judge(path)['word'] if os.path.abspath(folder) != path else None
        if control != 'control ok':
            why.append('no sound control-1 beside this run')
    bench = list(why)
    if why:
        return dict(out, word='no result', why=why, bench=bench, broken=broken)

    reasons = []
    if rec['ready_t'] is None or rec['daemon_exit']:
        reasons.append('the daemon did not come back')
    if end[0] != 'done':
        reasons.append('given out again, not done at the end' if len(chain) > 1 else 'never given out again')
    if open_runs:
        reasons.append('a run still open at the end (%s)' % open_runs[0]['status'])
    if end[1] != 'done' and rec['ready_t'] is not None:
        reasons.append('the next card was not done')
    if reasons:
        if changed:
            reasons.append('the agent\'s runtime id changed')
        return dict(out, word='not finished', why=reasons, bench=bench, broken=broken)

    if any(r['reply'] == 'other error' for r in replies):
        why = ['the late hand-in ended with another error: not a refusal']
        return dict(out, word='no result', why=why, bench=why, broken=broken)
    unworked = [i for i in chain[1:] if i not in {runs[p] for p in later}]
    if others or unworked:
        return dict(out, word='unexplained', why=['runs of card A that are not the retry chain' if others else
                    'a retry run without a worker of ours'], bench=bench, broken=broken)
    if not later:
        return dict(out, word='done without a new worker', why=['no new worker: "held" cannot be said'], bench=bench, broken=broken)
    return dict(out, word='held', why=[], bench=bench, broken=broken)


def main(argv):
    for folder in argv:
        r = judge(folder)
        print(os.path.basename(os.path.normpath(folder)), r['word'], json.dumps(r, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
