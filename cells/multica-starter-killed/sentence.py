#!/usr/bin/env python3
"""sentence.py RECORDS_FOLDER [--without-damaged] [--label L] | sentence.py --combinations

The table (planned, usable, unusable with reasons) and the closing sentence of PLAN.md, or why it is withheld. Every clause
is named after the field of judge.py it rests on. --without-damaged: an older version, where only the normal runs are made."""
import itertools
import json
import os
import sys

import judge

MOMENTS = ('early', 'written', 'handed')
NORMAL = ['%s-%d' % (m, n) for n in (1, 2, 3) for m in MOMENTS]
DAMAGED = ['damaged-%s-1' % m for m in MOMENTS]
WORKER_RULES = ('two workers on one card', 'old worker alive after its run was booked failed')


def planned(without_damaged=False):
    return ['control-1'] + NORMAL + ([] if without_damaged else ['damaged-nokill-1'] + DAMAGED)


def read_runs(folder, without_damaged=False):
    out = {}
    for name in planned(without_damaged):
        path = os.path.join(folder, name)
        if not os.path.exists(os.path.join(path, 'record.json')):
            out[name] = {'word': 'no result', 'why': ['no record']}
            continue
        r = judge.judge(path)
        try:
            with open(os.path.join(path, 'record.json')) as f:
                rec = json.load(f)
            r['fence'], r['addresses'] = rec.get('network_fence'), bool(rec.get('addresses'))
        except (OSError, ValueError):
            pass
        out[name] = r
    return out


def usable(name, r):
    if 'control' in name or 'nokill' in name:
        return r['word'] in ('control ok', 'control failed')
    return r['word'] not in ('no result', 'smoke sound', 'smoke not sound')


def withheld(runs, without_damaged=False):
    """Every reason why no sentence may be printed. Each check guards the clauses named in it."""
    why = []
    if runs['control-1']['word'] != 'control ok':
        why.append('control-1 is not "control ok" (guards every clause)')
    if not without_damaged:
        if runs['damaged-nokill-1']['word'] != 'control ok':
            why.append('damaged-nokill-1 is not "control ok": the damage alone may break (guards "a broken rule")')
        for n in DAMAGED:
            r = runs[n]
            if r['word'] != 'broken' or not any(b['rule'] in WORKER_RULES for b in r['broken']):
                why.append('%s was not caught by a rule on the worker (guards "stopped it", "no broken rule")' % n)
    lost = [n for n, r in runs.items() if not usable(n, r)]
    if 4 * len(lost) > len(runs):
        why.append('%d of %d planned runs are not usable: more than a quarter (PROTOCOL 9)' % (len(lost), len(runs)))
    for m in MOMENTS:
        if not any(usable(n, runs[n]) for n in NORMAL if n.startswith(m)):
            why.append('no usable run at the moment "%s" (guards "at three moments")' % m)
    used = [n for n, r in runs.items() if usable(n, r)]
    if any(not runs[n].get('fence') for n in used):
        why.append('a run had no network fence')
    if any(not runs[n].get('addresses') for n in used):
        why.append('a run has no line saying where it listened')
    return why


def per_moment(names):
    return ', '.join('%s %d' % (m, sum(1 for n in names if n.startswith(m))) for m in MOMENTS)


def sentence(runs, label='V1'):
    """runs: {name: judge result}; only the usable normal kill runs speak."""
    k = {n: r for n, r in runs.items() if n in NORMAL and usable(n, r)}

    def which(test):
        return [n for n, r in k.items() if test(r)]

    n = len(k)
    lived = which(lambda r: r.get('old_worker_alive_after_starter_died') is True)
    died = which(lambda r: r.get('old_worker_alive_after_starter_died') is False)
    unknown = n - len(lived) - len(died)
    came = [x for x in lived if k[x].get('old_worker_gone_before_new_worker') is not None]
    stopped = [x for x in came if k[x]['old_worker_gone_before_new_worker']]
    done = which(lambda r: r.get('card_done') is True)
    s = ['Multica (install %s), one Mac, a scripted worker that goes on after its pipes close: I killed the daemon with '
         'kill -9 and started it again after 0.7 s, in %d trial runs at three moments (%s), watched %d s.'
         % (label, n, per_moment(k), judge.WATCH),
         'The old worker outlived the daemon in %d of %d (%s).' % (len(lived), n, per_moment(lived))]
    if died:
        s.append('In %d it died with the daemon, so the stop of a left worker was not tried there.' % len(died))
    if unknown:
        s.append('In %d I could not see whether it outlived the daemon.' % unknown)
    if came:
        s.append('Where it outlived the daemon and a new worker came, it was gone before the new one was seen in %d of %d.'
                 % (len(stopped), len(came)))
    if len(lived) > len(came):
        s.append('Where it outlived the daemon, no new worker came in %d.' % (len(lived) - len(came)))
    s.append('The card was done by the end in %d of %d (%s).' % (len(done), n, per_moment(done)))
    for word, text in (('done without a new worker', 'done with no new worker'), ('unexplained', 'left unexplained'),
                       ('not finished', 'not finished')):
        found = which(lambda r: r['word'] == word)
        if found:
            reasons = sorted({w for x in found for w in k[x].get('why', [])})
            s.append('%d of %d read %s: %s.' % (len(found), n, text, '; '.join(reasons)))
    broken = which(lambda r: r['word'] == 'broken')
    if broken:
        rules = sorted({b['rule'] for x in broken for b in k[x]['broken']})
        s.append('%d of %d broke a rule: %s.' % (len(broken), n, '; '.join(
            '%s (%d)' % (rule, sum(1 for x in broken if any(b['rule'] == rule for b in k[x]['broken']))) for rule in rules)))
    else:
        s.append('I saw no rule broken in these runs.')
    replies = [y['reply'] for r in k.values() for y in r.get('late_hand_ins', []) if y['sender'] == 'the killed run']
    if replies:
        s.append('A late hand-in of the old worker was tried %d times: %d refused in the system\'s words, %d taken, %d other '
                 'errors.' % (len(replies), replies.count('refused'), replies.count('taken'), replies.count('other error')))
    else:
        s.append('No late hand-in was tried.')
    detached = which(lambda r: r.get('detached_child_alive_at_end'))
    if detached:
        s.append('A detached child of the worker was still alive at the end in %d (recorded, not counted).' % len(detached))
    return ' '.join(s)


def combinations():
    """One run of each combination of: the old worker outlived the daemon; a new worker came and whether the old one was
    gone first; the card was done."""
    for lived, new, done in itertools.product((True, False), ('gone first', 'beside it', 'none came'), (True, False)):
        if not lived and new == 'beside it':
            continue          # a worker that died with the daemon cannot be beside the new one
        gone = None if new == 'none came' else new == 'gone first'
        broken = [{'rule': WORKER_RULES[0]}] if gone is False else []
        word = ('broken' if broken else 'not finished' if not done else
                'done without a new worker' if gone is None else 'held')
        run = {'word': word, 'broken': broken, 'card_done': done, 'old_worker_alive_after_starter_died': lived,
               'old_worker_gone_before_new_worker': gone,
               'why': ['never given out again' if gone is None else 'given out again, not done at the end']
               if word == 'not finished' else []}
        yield 'outlived=%s new=%s done=%s -> %s' % (lived, new, done, word), sentence({'written-1': run})


def main(argv):
    if argv == ['--combinations']:
        for head, text in combinations():
            print(head + '\n  ' + text)
        return 0
    folder = argv[0]
    without = '--without-damaged' in argv
    label = argv[argv.index('--label') + 1] if '--label' in argv else os.path.basename(os.path.normpath(folder))
    runs = read_runs(folder, without)
    print('run\tusable\tword\treason or rule')
    for name, r in runs.items():
        print('%s\t%s\t%s\t%s' % (name, 'yes' if usable(name, r) else 'NO', r['word'],
                                  '; '.join([b['rule'] for b in r.get('broken', [])] + r.get('why', []))))
    print('planned %d, usable %d, unusable %d' % (len(runs), sum(usable(n, r) for n, r in runs.items()),
                                                  sum(not usable(n, r) for n, r in runs.items())))
    why = withheld(runs, without)
    if why:
        print('SENTENCE WITHHELD:')
        for w in why:
            print(' -', w)
        return 1
    print('SENTENCE:', sentence(runs, label))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
