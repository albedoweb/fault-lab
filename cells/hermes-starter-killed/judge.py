#!/usr/bin/env python3
"""judge.py RECORD_FOLDER...: "held", "broken" or "no result" for each run, by the rule of PLAN.md, from the records."""
import json
import os
import sys

HANDIN = ('review_requested', 'completed', 'changes_requested')
CLOSED = ('crashed', 'reclaimed', 'timed_out', 'stale')


def lines(path):
    with open(path) as f:
        out = []
        for x in f:
            try:
                out.append(json.loads(x))
            except ValueError:
                pass  # a line half written
        return out


def judge(folder):
    """A dict with verdict, why (reasons for broken or no result) and the fields kept apart."""
    try:
        with open(os.path.join(folder, 'meta.json')) as f:
            meta = json.load(f)
        with open(os.path.join(folder, 'board.json')) as f:
            board = json.load(f)
        procs = {p['id']: p for p in lines(os.path.join(folder, 'procs.jsonl'))}
        samples = lines(os.path.join(folder, 'samples.jsonl'))
        ledger = lines(os.path.join(folder, 'ledger.jsonl'))
    except (OSError, ValueError) as e:
        return {'verdict': 'no result', 'why': ['missing record: %s' % type(e).__name__]}
    if not (samples and procs and board.get('events') and ledger):
        return {'verdict': 'no result', 'why': ['missing record: empty']}
    card = {v: k for k, v in board['cards'].items()}
    ev = [dict(e, card=card.get(e['task'])) for e in board['events']]
    run_card = {e['run']: e['card'] for e in ev if e['run']}
    claim = {e['run']: e['id'] for e in ev if e['kind'] == 'claimed'}
    handin, closed = {}, {}
    for e in ev:
        if e['kind'] in HANDIN:
            handin.setdefault(e['run'], e)
        if e['kind'] in CLOSED:
            closed.setdefault(e['run'], e['id'])
    bound = {e['pid']: e['run'] for e in ev if e['kind'] == 'worker_bound'}

    # card and run of every process
    interp = {p['pid']: p for p in procs.values() if p['kind'] == 'interpreter'}
    of = {}
    for i, p in procs.items():
        run = p.get('run') if p['kind'] == 'submitter' else bound.get(p['pid']) if p['kind'] == 'interpreter' else None
        if p['kind'] in ('step', 'shell'):
            run = next((bound.get(a) for a in p['anc'] if a in interp and a in bound), None)
        c = run_card.get(run) if run else p.get('node')
        of[i] = (c, run)

    broken, seen = [], set()
    for s in samples:
        here = [(i,) + of[i] + (procs[i]['kind'],) for i in s['alive'] if i in procs and procs[i]['kind'] != 'gateway']
        for c in {x[1] for x in here if x[1]}:
            steps = sorted({x[0] for x in here if x[1] == c and x[3] == 'step'})
            if len(steps) > 1 and ('steps', c) not in seen:
                seen.add(('steps', c))
                broken.append({'rule': 1, 'card': c, 't': s['t'], 'what': steps})
            runs = sorted({x[2] for x in here if x[1] == c and x[2]}, key=lambda r: claim.get(r, 0))
            for n, old in enumerate(runs):
                for new in runs[n + 1:]:
                    h = handin.get(old)
                    if (h is None or h['id'] > claim.get(new, 0)) and ('runs', c, old, new) not in seen:
                        seen.add(('runs', c, old, new))
                        broken.append({'rule': 2, 'card': c, 't': s['t'], 'what': 'runs %d and %d: %s' % (
                            old, new, ', '.join(sorted('%s of run %d' % (x[3], x[2]) for x in here
                                                       if x[1] == c and x[2] in (old, new))))})
    for r, h in handin.items():
        newer = [n for n, i in claim.items() if run_card.get(n) == run_card.get(r) and claim.get(r, 0) < i < h['id']]
        if (r in closed and closed[r] < h['id']) or newer:
            broken.append({'rule': 3, 'card': run_card.get(r), 'what': 'late hand-in of run %d' % r})

    why, out = [], {}
    last = samples[-1]['t']
    gap = max([b['t'] - a['t'] for a, b in zip(samples, samples[1:])] or [0])
    if gap > 5:
        why.append('sampler gap %.1f s' % gap)
    if meta.get('error') or meta.get('dump_error'):
        why.append('runner error: %s' % (meta.get('error') or meta.get('dump_error')))
    starts = [e for e in ledger if e.get('event') == 'start']
    if meta['moment'] == 'none':
        t0 = meta.get('hold_t')
        if t0 is None:
            why.append('B never held')
    else:
        t0 = k = meta.get('kill_t')
        # a sample is stamped before `ps` (t) and after it (t_end); one that spans the kill belongs to neither side.
        # Old records have no t_end: they read as before.
        before = [s for s in samples if k and s.get('t_end', s['t']) <= k]
        pre = before[-1]['alive'] if before else []
        old, new = meta.get('old_gateway'), meta.get('new_gateway')
        if not (k and old and old in pre and new and new != old and meta.get('gone_after_kill')
                and not any(old in s['alive'] for s in samples if s['t'] > k + 2)
                and any(new in s['alive'] for s in samples if s['t'] > k)):
            why.append('kill did not land, or no new gateway')
        if k:
            if not any(procs.get(i, {}).get('kind') == 'step' and of[i][0] == 'B' for i in pre):
                why.append('no step process of B alive at the kill')
            b = {e['event']: e['ts'] for e in ledger if e.get('node') == 'B' and e.get('attempt') == 1
                 and e.get('event') in ('hold', 'wrote')}
            b_runs = [r for r, c in run_card.items() if c == 'B' and claim.get(r)]
            b1 = min(b_runs, key=claim.get) if b_runs else None
            early_handin = b1 in handin and handin[b1]['at'] <= k
            if meta['moment'] == 'written':
                if not (b.get('wrote', k + 1) < k and not early_handin):
                    why.append('moment missed: not "B wrote its file and has not handed in" at the kill')
                else:
                    out['moment_proof'] = 'wrote %.1f s before the kill, no hand-in of run %s before it' % (k - b['wrote'], b1)
            else:
                if not (b.get('hold', k + 1) < k and not b.get('wrote', k + 1) < k and not early_handin):
                    why.append('moment missed: B not holding before its write at the kill')
                else:
                    out['moment_proof'] = 'held since %.1f s before the kill, nothing written' % (k - b['hold'])
            # fields kept apart
            first = {}
            for e in sorted(starts, key=lambda e: e['ts']):
                first.setdefault(e['node'], []).append(e['ts'])
            out['rerun'] = [{'card': n, 'wrote_before_kill': any(e.get('event') == 'wrote' and e['node'] == n
                                                                 and e['ts'] < k for e in ledger)}
                            for n, ts in sorted(first.items()) if ts[0] < k and any(x > k for x in ts)]
            done = []
            for r, h in sorted(handin.items()):
                if h['at'] <= k:
                    kind = 'step' if h['kind'] == 'review_requested' else 'review'
                    again = [n for n, i in claim.items() if run_card.get(n) == run_card.get(r) and i > h['id']
                             and any(x['run'] == n and x['kind'] == ('review_requested' if kind == 'step' else 'completed')
                                     for x in ev)]
                    if kind == 'step' and any(x > k for x in first.get(run_card.get(r), [])):
                        again = again or ['step started again']
                    done.append({'card': run_card.get(r), 'what': kind, 'ran_again': bool(again)})
            out['handed_in_before_kill'] = done
            out['rerun_of_handed_in'] = [d for d in done if d['ran_again']]
            after = [e['ts'] - k for e in starts if e['node'] == 'B' and e['ts'] > k]
            out['B_started_again_after_s'] = round(min(after), 1) if after else None
    watched = round(last - t0, 1) if t0 else None
    out['watched_s'] = watched
    if watched is None or watched < meta.get('watch_wanted_s', 960):
        why.append('watch too short: %s s' % watched)
    not_done = sorted(card.get(t) for t, s in board['status'].items() if s != 'done' and t in card)
    if not_done or len(board['status']) != 4:
        why.append('cards not done at the end: %s' % not_done)
    left = [procs[i]['kind'] for i in samples[-1]['alive'] if procs.get(i, {}).get('kind') != 'gateway']
    if left:
        why.append('processes of a run alive at the end: %s' % left)
    for i, p in procs.items():
        if p['kind'] in ('interpreter', 'step', 'submitter') and of[i][1] is None:
            life = [s['t'] for s in samples if i in s['alive']]
            if life and (life[-1] - life[0] > (20 if p['kind'] == 'interpreter' else 1)):
                why.append('a %s that cannot be tied to a run (alive %.0f s)' % (p['kind'], life[-1] - life[0]))
    if meta['copy'] == 'damaged' and not any(p.get('damaged_copy') for p in procs.values()):
        why.append('no process shows the damaged copy')
    out['verdict'] = 'broken' if broken else 'no result' if why else 'held'
    out['broken'] = broken
    out['why'] = why
    return out


def main(argv):
    for folder in argv:
        print(os.path.basename(os.path.normpath(folder)), json.dumps(judge(folder)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
