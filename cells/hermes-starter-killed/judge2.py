#!/usr/bin/env python3
"""judge2.py RECORD_FOLDER...: a second reading of the same records, with the words the review asked for (REVIEW.md).
Added after the runs; judge.py and the records stay as they are.

word   "broken", "not finished", "only the old submitter alive", "no result" or "held", in this order.
Beside it: late_hand_in_tried (yes or no), who sent each hand-in of card B after the kill, how long the old processes of
card B lived after the kill, and the gap to the new run."""
import json
import os
import re
import sys

import judge


def read(folder):
    def one(name):
        with open(os.path.join(folder, name)) as f:
            return json.load(f)
    return (one('meta.json'), one('board.json'), {p['id']: p for p in judge.lines(os.path.join(folder, 'procs.jsonl'))},
            judge.lines(os.path.join(folder, 'samples.jsonl')), judge.lines(os.path.join(folder, 'ledger.jsonl')))


def control_word(folder, version):
    """The word of the control-N runs in the same records folder, made with the same Hermes version: "held" only if all of
    them are, None if there is none."""
    here = os.path.abspath(folder)
    top, words = os.path.dirname(here), []
    if os.path.basename(here).startswith('control-'):
        return None
    for name in sorted(os.listdir(top)):
        if not name.startswith('control-'):
            continue
        try:
            with open(os.path.join(top, name, 'meta.json')) as f:
                if json.load(f).get('version') != version:
                    continue
        except (OSError, ValueError):
            continue
        words.append(judge2(os.path.join(top, name))['word'])
    return next((w for w in words if w != 'held'), words[0] if words else None)


def judge2(folder):
    base = judge.judge(folder)
    try:
        meta, board, procs, samples, ledger = read(folder)
    except (OSError, ValueError):
        return {'word': 'no result', 'why': base['why']}
    if not (samples and procs and board.get('events') and ledger):
        return {'word': 'no result', 'why': base['why']}
    card = {v: k for k, v in board['cards'].items()}
    ev = [dict(e, card=card.get(e['task'])) for e in board['events']]
    run_card = {e['run']: e['card'] for e in ev if e['run']}
    claim = {e['run']: e['id'] for e in ev if e['kind'] == 'claimed'}
    handin = {}
    for e in ev:
        if e['kind'] in judge.HANDIN:
            handin.setdefault(e['run'], e)
    bound = {e['pid']: e['run'] for e in ev if e['kind'] == 'worker_bound'}
    interp = {p['pid'] for p in procs.values() if p['kind'] == 'interpreter'}

    def run_of(p):
        if p['kind'] == 'submitter':
            return p.get('run')
        if p['kind'] == 'interpreter':
            return bound.get(p['pid'])
        return next((bound.get(a) for a in p['anc'] if a in interp and a in bound), None)
    of = {i: run_of(p) for i, p in procs.items()}

    # two runs of one card alive: what of the older one was there
    pairs = {}
    for s in samples:
        here = [i for i in s['alive'] if i in procs and of[i] in run_card and procs[i]['kind'] != 'gateway']
        for c in {run_card[of[i]] for i in here}:
            runs = sorted({of[i] for i in here if run_card[of[i]] == c}, key=lambda r: claim.get(r, 0))
            for n, old in enumerate(runs):
                for new in runs[n + 1:]:
                    h = handin.get(old)
                    if h is None or h['id'] > claim.get(new, 0):
                        pairs.setdefault((c, old, new), set()).update(procs[i]['kind'] for i in here if of[i] == old)
    broken = [b for b in base.get('broken', []) if b['rule'] != 2]
    broken += [{'rule': 2, 'card': c, 'what': 'runs %d and %d, old side: %s' % (o, n, ', '.join(sorted(k)))}
               for (c, o, n), k in sorted(pairs.items()) if k != {'submitter'}]
    only_submitter = [{'card': c, 'runs': [o, n]} for (c, o, n), k in sorted(pairs.items()) if k == {'submitter'}]

    out = {}
    k = meta.get('kill_t')
    b_claims = [e for e in ev if e['card'] == 'B' and e['kind'] == 'claimed']
    if meta['moment'] == 'none' or not k:
        out['late_hand_in_tried'] = 'no'
    else:
        before = [e for e in b_claims if e['at'] <= k]
        after = [e for e in b_claims if e['at'] > k]
        old_run = before[-1]['run'] if before else None
        new_runs = {e['run'] for e in after}
        last_old, lived = [], {}
        for kind in ('step', 'interpreter', 'submitter'):
            seen = [s['t'] for s in samples if any(i in procs and procs[i]['kind'] == kind and of[i] == old_run
                                                   for i in s['alive'])]
            lived[kind] = round(seen[-1] - k, 1) if seen else None
            last_old += seen[-1:]
        out['old_lived_after_kill_s'] = lived
        first_new = next((s['t'] for s in samples if any(of.get(i) in new_runs for i in s['alive'])), None)
        out['new_run_claimed_after_kill_s'] = round(after[0]['at'] - k) if after else None
        out['new_process_seen_after_kill_s'] = round(first_new - k, 1) if first_new else None
        out['gap_old_gone_to_new_seen_s'] = round(first_new - max(last_old), 1) if first_new and last_old else None
        # who sent: the attempt, as the scripted model names it; the run it was booked under, from Hermes's reply
        sent = []
        for e in ledger:
            if e.get('event') == 'complete' and e.get('node') == 'B' and e['ts'] > k:
                m = re.search(r'"run_id": (\d+)', e.get('out') or '')
                sent.append({'sender_attempt': e.get('attempt'), 'booked_run': int(m.group(1)) if m else None,
                             'taken': bool(e.get('accepted')), 'after_kill_s': round(e['ts'] - k, 1)})
        out['hand_ins_after_kill'] = sent
        old_on_board = [e for e in ev if e['kind'] in judge.HANDIN and e['run'] == old_run and e['at'] > k]
        out['late_hand_in_tried'] = 'yes' if old_on_board or any(x['sender_attempt'] == 1 for x in sent) else 'no'
        if after and any(x['sender_attempt'] == 1 and x['taken'] and k + x['after_kill_s'] > after[0]['at'] + 1
                         for x in sent):
            broken.append({'rule': 3, 'card': 'B', 'what': 'the first worker\'s hand-in was taken after the card was '
                                                          'given out again'})

    why = [w for w in base.get('why', [])]
    not_done = sorted(card[t] for t, s in board['status'].items() if s != 'done' and t in card)
    live = [i for i in samples[-1]['alive'] if i in procs and procs[i]['kind'] != 'gateway']
    running = [t for t, s in board['status'].items() if s == 'running']
    new_started = any(e.get('event') == 'start' and e.get('node') == 'B' and e.get('attempt', 0) >= 2 for e in ledger)
    # not finished: the kill landed and the bench is sound, whether or not card B was claimed again or a worker started
    clean = not [w for w in why if not w.startswith(('cards not done', 'processes of a run', 'moment missed'))]
    live_cards = {run_card.get(of[i]) for i in live if i in of}
    running_live = any(t in live_cards or (None in live_cards) for t in
                       (card.get(x) for x in running))
    unfinished = (bool(k) and meta['moment'] != 'none' and bool(not_done) and clean and not running_live
                  and control_word(folder, meta.get('version')) == 'held')
    if unfinished:
        b_status = board['status'].get(board['cards']['B'])
        out['not_finished_reason'] = (
            'B is done, not done: %s' % ', '.join(not_done) if 'B' not in not_done else
            'blocked' if b_status == 'blocked' else
            'never given out again' if not any(e['at'] > k for e in b_claims) else
            'claimed again but never started' if not new_started else 'started and not done')
        # the board still changed in the last 120 s of the watch (JUDGE-RULES 5)
        out['still_moving'] = any(e['at'] > samples[-1]['t'] - 120 for e in ev)
    word = ('broken' if broken else 'not finished' if unfinished else
            'only the old submitter alive' if only_submitter else 'no result' if why else 'held')
    # "held" needs a sample that saw the new worker too (JUDGE-RULES 4)
    if word == 'held' and k and meta['moment'] != 'none' and out.get('new_process_seen_after_kill_s') is None:
        word, why = 'no result', why + ['no process of a new run was ever seen after the kill']
    return dict(out, word=word, broken=broken, only_submitter=only_submitter, not_done=not_done, why=why)


def main(argv):
    for folder in argv:
        name = os.path.basename(os.path.normpath(folder))
        r = judge2(folder)
        first = judge.judge(folder)['verdict']
        print(name, 'judge=%s judge2=%s%s' % (first, r['word'], '' if first == r['word'] else ' DIFFERS'),
              json.dumps(r, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
