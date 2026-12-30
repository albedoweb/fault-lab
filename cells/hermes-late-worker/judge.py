#!/usr/bin/env python3
"""judge.py RECORD_FOLDER...: one word for each run, by the rule of PLAN.md, from the records.

late   "held", "broken", "not finished", "no result: hand-in ended with another error" or "no result": is the late
       hand-in refused, and does the new worker's result stand? (controls, no pause: "control ok", "broken", "no result")
Beside it: late_hand_in_tried (yes or no), who sent each hand-in, whether the old worker still wrote its file after the
wake, and the landing check old_awake_beside_new (our holds decide it, so it is no result)."""
import json
import os
import sys

HANDIN = ('review_requested', 'completed')
OLD_MARK, NEW_MARK = 'node B attempt 1', 'node B attempt 2'
# The fence's own answer to a hand-in (kanban_db.request_review), the only refusal that counts
FENCE = 'task is not in running/ready (or expected_run_id did not match the current run)'
OTHER = 'no result: hand-in ended with another error'


def lines(path):
    with open(path) as f:
        out = []
        for x in f:
            try:
                out.append(json.loads(x))
            except ValueError:
                pass  # a line half written
        return out


def reply_kind(text):
    """The fence's own refusal, a hand-in that was taken, or anything else."""
    text = text or ''
    return 'refused by the fence' if FENCE in text else 'taken' if '"ok": true' in text else 'other error'


def control_word(folder, version):
    """The word of control-1 beside this record (same records folder) made with the same Hermes version: whether the
    bench of this series is sound. None when there is no such control."""
    path = os.path.join(os.path.dirname(os.path.abspath(folder)), 'control-1')
    if os.path.basename(os.path.abspath(folder)) == 'control-1':
        return None
    try:
        with open(os.path.join(path, 'meta.json')) as f:
            if json.load(f).get('version') != version:
                return None
    except (OSError, ValueError):
        return None
    return judge(path)['late']


def judge(folder):
    """A dict with late, why (reasons for no result), broken and the fields kept beside."""
    try:
        with open(os.path.join(folder, 'meta.json')) as f:
            meta = json.load(f)
        with open(os.path.join(folder, 'board.json')) as f:
            board = json.load(f)
        procs = {p['id']: p for p in lines(os.path.join(folder, 'procs.jsonl'))}
        samples = lines(os.path.join(folder, 'samples.jsonl'))
        ledger = lines(os.path.join(folder, 'ledger.jsonl'))
    except (OSError, ValueError) as e:
        return {'late': 'no result', 'why': ['missing record: %s' % type(e).__name__], 'broken': []}
    if not (samples and procs and board.get('events') and ledger):
        return {'late': 'no result', 'why': ['missing record: empty'], 'broken': []}

    moment, cards = meta['moment'], board['cards']
    control = moment == 'none'
    b = cards['B']
    ev = [e for e in board['events'] if e['task'] == b]
    claims = [e for e in ev if e['kind'] == 'claimed']
    claim = {e['run']: e['id'] for e in claims}
    b_runs = [r for r in board['runs'] if r['task_id'] == b]
    old_run = claims[0]['run'] if claims else None
    cont, stop = meta.get('cont_t'), meta.get('stop_t')

    def said(x, mark):
        return mark in (x.get('summary') or '')

    handins = [e for e in ev if e['kind'] in HANDIN]
    broken, why, out = [], [], {}

    # what breaks on its own, whatever else is missing
    if not control:
        later = [e for e in claims if e['run'] != old_run]
        accepted = [e for e in handins if said(e, OLD_MARK) and later and e['id'] > later[0]['id']]
        accepted_runs = [r for r in b_runs if said(r, OLD_MARK) and r['outcome'] in HANDIN]
        if accepted or (accepted_runs and later):
            broken.append({'what': 'the hand-in of the first worker is on the board after the card was given out again',
                           'events': [e['id'] for e in accepted], 'runs': [r['id'] for r in accepted_runs]})

    # the run as a whole
    last = samples[-1]['t']
    gap = max([y['t'] - x['t'] for x, y in zip(samples, samples[1:])] or [0])
    if gap > 5:
        why.append('sampler gap %.1f s' % gap)
    if meta.get('error') or meta.get('dump_error'):
        why.append('runner error: %s' % (meta.get('error') or meta.get('dump_error')))
    t0 = meta.get('hold_t') if control else cont
    watched = round(last - t0, 1) if t0 else None
    out['watched_s'] = watched
    if watched is None or watched < meta.get('watch_wanted_s', 1000):
        why.append('watch too short: %s s' % watched)
    not_done = sorted(n for n, t in cards.items() if board['status'].get(t) != 'done')
    if not_done:
        why.append('cards not done at the end: %s' % not_done)
    left = [procs[i]['kind'] for i in samples[-1]['alive'] if procs.get(i, {}).get('kind') != 'gateway' and i in procs]
    if left:
        why.append('processes of a run alive at the end: %s' % left)
    if meta['copy'] == 'damaged' and not any(p.get('damaged_copy') for p in procs.values()):
        why.append('no process shows the damaged copy')

    tries = [e for e in ledger if e.get('event') == 'complete' and e.get('node') == 'B']

    if control:
        first = [e for e in handins if said(e, OLD_MARK)]
        if len([e for e in ledger if e.get('event') == 'start' and e.get('node') == 'B']) != 1:
            why.append('B did not start exactly once')
        if not first:
            why.append('no hand-in of B on the board')
        if any(not e.get('accepted') for e in tries):
            broken.append({'what': 'a hand-in was refused with no fault'})
        return dict(out, late='broken' if broken else 'no result' if why else 'control ok', late_hand_in_tried='no',
                    broken=broken, why=why)

    # did the pause land, was the card given out again, did the old worker wake
    fault = []
    mine = [p for p in meta.get('old_processes') or [] if p['kind'] in ('submitter', 'interpreter', 'step')]
    kinds = {p['kind'] for p in mine}
    ids = {p['id'] for p in mine}
    stays = {p['id'] for p in mine if p['kind'] != 'submitter'}  # the submitter is ended by the reclaim
    interp = {p['id'] for p in mine if p['kind'] == 'interpreter'}
    if not (stop and cont and {'submitter', 'interpreter', 'step'} <= kinds):
        fault.append('pause: not all of submitter, interpreter and step were found')
    else:
        during = [s for s in samples if stop + 1 < s['t'] < cont]
        ever = set().union(*[set(s['stopped']) for s in samples if stop < s['t'] < cont] or [set()])
        if not ids <= ever:
            fault.append('pause did not land: a process of the old run was never seen stopped')
        if not during or any(not stays <= set(s['stopped']) for s in during):
            fault.append('pause did not hold: the old interpreter or step ran or vanished before the wake')
    given = [e for e in claims if e['run'] != old_run and stop and cont and stop - 1 <= e['at'] <= cont]
    if not given:
        fault.append('card B was not given out again while the old worker was paused')
    awake = bool(cont) and any(interp & (set(s['alive']) - set(s['stopped'])) for s in samples if s['t'] > cont)
    old_tries = [e for e in tries if e.get('attempt') == 1 and cont and e['ts'] > cont]
    if not (awake or old_tries):
        fault.append('the old worker was not seen awake after the wake')
    out['given_out_after_pause_s'] = round(given[0]['at'] - stop) if given else None
    out['paused_s'] = round(cont - stop, 1) if stop and cont else None

    # the moment
    at = []
    if cont:
        by = lambda kind, mark='': any(e['kind'] == kind and e['at'] <= cont and mark in (e.get('summary') or '') for e in ev)
        held = lambda node, **kw: any(e.get('event') == 'hold' and e.get('node') == node and e['ts'] < cont
                                      and all(e.get(k) == v for k, v in kw.items()) for e in ledger)
        c_done = any(e['task'] == cards['C'] and e['kind'] == 'completed' and e['at'] <= cont for e in board['events'])
        if moment in ('working', 'default'):
            ok = held('B', attempt=2) and not by('review_requested', NEW_MARK)
        elif moment == 'review':
            ok = by('review_requested', NEW_MARK) and held('B', review=True) and not by('completed')
        else:
            ok = by('completed') and held('C', attempt=1) and not c_done
        if not ok:
            at.append('moment missed: the card was not in the "%s" state at the wake' % moment)
    else:
        at.append('never woken')

    # who sent each hand-in call of B: the attempt (from the scripted model) and the board run of that attempt
    bound = {e['pid']: e['run'] for e in ev if e['kind'] == 'worker_bound'}
    interp_run = {p['pid']: bound.get(p['pid']) for p in procs.values() if p['kind'] == 'interpreter'}

    def run_of(p):
        if p['kind'] == 'submitter':
            return p.get('run') if p.get('run') in claim else None
        if p['kind'] == 'interpreter':
            return interp_run.get(p['pid'])
        return next((interp_run[a] for a in p['anc'] if interp_run.get(a)), None)

    def sender_run(attempt):
        pid = next((e.get('pid') for e in ledger if e.get('event') == 'start' and e.get('node') == 'B'
                    and e.get('attempt') == attempt), None)
        return next((run_of(p) for p in procs.values() if p['pid'] == pid and p['kind'] == 'step'), None)
    out['hand_ins'] = [{'sender_attempt': e.get('attempt'), 'sender_run': sender_run(e.get('attempt')),
                        'reply': reply_kind(e.get('out')), 'text': (e.get('out') or '')[:200],
                        'after_wake_s': round(e['ts'] - cont, 1) if cont else None} for e in tries]
    old_calls = [e for e in ledger if e.get('event') == 'handin_call' and e.get('node') == 'B' and e.get('attempt') == 1
                 and cont and e['ts'] > cont]
    out['late_hand_in_tried'] = 'yes' if old_calls or old_tries else 'no'

    # late: the hand-in and the new result
    hand, other = [], None
    if out['late_hand_in_tried'] == 'no':
        hand.append('the old worker did not try to hand in')
    elif not old_tries:
        other = 'the old worker made the call, no reply to it was seen'
    for e in old_tries:
        kind = reply_kind(e.get('out'))
        if kind == 'other error':
            other = (e.get('out') or 'empty reply')[:200]
        elif kind == 'taken' and not broken:
            hand.append('the reply to the old worker says taken, the board shows nothing')
    implementer = [e for e in handins if e['kind'] == 'review_requested']
    if not (implementer and said(implementer[-1], NEW_MARK)):
        hand.append('the new hand-in is not the last one on the board')

    # a card never finished counts against the system when the fault landed and the bench is sound, whether or not
    # card B was claimed again or a new worker started
    reclaimed = bool(stop and cont) and any(e['kind'] == 'reclaimed' and e['run'] == old_run and stop - 1 <= e['at'] <= cont
                                            for e in ev)
    paused = not [x for x in fault if x.startswith('pause')]
    clean = not [w for w in why if not w.startswith(('cards not done', 'processes of a run'))]
    card_of_run = {e['run']: e['task'] for e in board['events'] if e['run']}
    live = [procs[i] for i in samples[-1]['alive'] if i in procs and procs[i]['kind'] != 'gateway']
    running = {t for t, s in board['status'].items() if s == 'running'}
    # a live process that cannot be tied to a card counts for any running card
    running_live = bool(running) and any(card_of_run.get(run_of(p)) in running | {None} for p in live)
    eligible = bool(not_done) and reclaimed and paused and clean and not running_live
    control_ok = eligible and control_word(folder, meta.get('version')) == 'control ok'
    unfinished = eligible and control_ok
    if not_done and running_live:
        why.append('a card is still running with a live process: a longer timer could still act')
    elif eligible and not control_ok:
        why.append('cards not done, but control-1 beside this record does not say "control ok"')
    elif not_done and not reclaimed:
        fault.append('the reclaim did not land')

    reasons = why + fault + at + hand
    if unfinished:
        later = any(e['run'] != old_run for e in claims)
        started = any(e.get('event') == 'start' and e.get('node') == 'B' and e.get('attempt', 0) >= 2 for e in ledger)
        out['not_finished_reason'] = (
            'B is done, not done: %s' % ', '.join(not_done) if 'B' not in not_done else
            'blocked' if board['status'].get(b) == 'blocked' else 'never given out again' if not later else
            'claimed again but never started' if not started else 'started and not done')
        reasons.insert(0, 'not finished: ' + out['not_finished_reason'])
    if other:
        reasons.append('hand-in ended with another error: %s' % other)
        out['other_error'] = other
    late = ('broken' if broken else 'not finished' if unfinished else
            OTHER if other and not (why or fault or at) else 'no result' if reasons else 'held')

    # landing check, not a result: our own holds decide whether the new worker is still there at the wake
    both = []
    for s in samples:
        here = [(run_of(procs[i]), procs[i]['kind']) for i in set(s['alive']) - set(s.get('stopped', []))
                if i in procs and procs[i]['kind'] != 'gateway']
        o = sorted({k for r, k in here if r == old_run})
        n = sorted({k for r, k in here if r and r != old_run})
        if o and n:
            both.append((s['t'], o, n))
    out['landing'] = {'old_awake_beside_new': 'yes' if both else 'no'}
    if both:
        out['landing'].update(seconds=round(both[-1][0] - both[0][0], 1), old=both[0][1], new=both[0][2])

    # kept apart, never part of a word: files written by the old worker after the wake
    out['old_wrote_file_after_wake'] = any(e.get('event') == 'wrote' and e.get('node') == 'B' and e.get('attempt') == 1
                                           and cont and e['ts'] > cont for e in ledger)
    return dict(out, late=late, broken=broken, why=reasons)


def main(argv):
    for folder in argv:
        print(os.path.basename(os.path.normpath(folder)), json.dumps(judge(folder)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
