#!/usr/bin/env python3
"""sentence.py [RECORDS_FOLDER]: the table of all planned runs and the one closing sentence, made from the judge's words.
The sentence is withheld, with every reason, when a planned run is missing, a control does not read "control ok", a
changed copy does not show its expected words, or too many runs cannot be counted."""
import os
import sys

import chain
import judge

HERE = os.path.dirname(os.path.abspath(__file__))
HEALTHY = ('begun', 'written', 'reported', 'looked', 'done')
CONTROLS = ('control-1', 'looked-nokill-1', 'lost-nokill-1', 'twice-nokill-1', 'repaired-nokill-1')


def read(folder):
    """Every planned run, and every repeat added later (records/MOMENT-N): a repeat is added, it replaces nothing."""
    repeats = sorted(n for n in (os.listdir(folder) if os.path.isdir(folder) else []) if n not in chain.ALL and os.path.isdir(os.path.join(folder, n)))
    return {n: (judge.judge(os.path.join(folder, n)) if os.path.isdir(os.path.join(folder, n)) else None)
            for n in chain.ALL + repeats}


def kill_runs(words, moment):
    return {n: r for n, r in words.items() if n.rsplit('-', 1)[0] == moment}


def why_not(words):
    out = ['%s: no record' % n for n, r in words.items() if r is None]
    have = {n: r for n, r in words.items() if r is not None}

    def need(name, **want):
        r = have.get(name)
        if r is None:
            return
        for k, v in want.items():
            if r.get(k) != v:
                out.append('%s: %s is %r, expected %r' % (name, k, r.get(k), v))

    for n in CONTROLS:
        need(n, word='control ok')
    need('lost-written-1', word='seen', after_restart='nothing', ran_again='no', went_on='no, never started again')
    need('twice-written-1', word='seen', runs_started_after_restart=2)
    for m in ('begun', 'written', 'reported'):
        need('repaired-%s-1' % m, word='seen', after_restart='the old run gone on with', ran_again='no',
             effect_twice='no', went_on='yes')
        for n, r in kill_runs(have, m).items():
            if r['word'] == 'seen' and r['runs_started_after_restart'] > 1:
                out.append('%s: the healthy version started %d runs, so the "twice" copy shows nothing new'
                           % (n, r['runs_started_after_restart']))
    healthy = [r for m in HEALTHY for r in kill_runs(have, m).values()]
    bad = sum(r['word'] != 'seen' for r in healthy)
    if healthy and bad * 4 > len(healthy):
        out.append('%d of %d runs cannot be counted (more than a quarter)' % (bad, len(healthy)))
    return out


def table(words):
    lines = []
    for m in HEALTHY:
        runs = kill_runs(words, m)
        usable = [n for n, r in runs.items() if r and r['word'] == 'seen']
        lines.append('%-9s planned %d, usable %d' % (m, len(runs), len(usable)))
    for n, r in words.items():
        lines.append('  %-18s %s' % (n, chain.short(r) if r else 'no record'))
    for m in HEALTHY:
        for n, r in kill_runs(words, m).items():
            if r and r.get('runs_started_after_restart', 0) > 1:
                lines.append('FINDING %s: %d runs started after one restart (word "%s"). Kept and reported; none is added '
                             'in its place.' % (n, r['runs_started_after_restart'], r['word']))
    return lines


def sentence(words):
    text = ['OpenWorker 0.3.1, run from source, a one-time automation, one Mac, a scripted model: I killed the server with '
            'kill -9 and started it again after 0.7 s.']
    for m in HEALTHY:
        runs = kill_runs(words, m)
        used = [r for r in runs.values() if r['word'] == 'seen']
        missed = sum(r['word'] == 'missed moment' for r in runs.values())
        lost = sum(r['word'] == 'no result' for r in runs.values())
        n = len(used)
        count = lambda k, v: sum(r[k] == v for r in used)
        again = [r for r in used if r['after_restart'] == 'a new run']
        k = len(again)
        if not n:
            s = 'At "%s" there is no usable run.' % m
        elif m == 'looked':
            s = ('When the automation\'s page was marked seen before the kill, the run was not started again in %d of %d.'
                 % (count('after_restart', 'nothing'), n))
        elif m == 'done':
            s = ('When the kill came after the run was recorded ok, the restart started nothing in %d of %d.'
                 % (count('after_restart', 'nothing'), n))
        else:
            s = 'At "%s" OpenWorker started the run again in %d of %d runs' % (m, k, n)
            if k:
                told = [str(r.get('first_request_after_restart')) for r in again]
                s += (', and its first request held nothing of the earlier run in %d of %d'
                      % (told.count('holds nothing of the earlier run'), k))
                differs = sum(x.startswith('differs') or x == 'None' for x in told)
                if differs:
                    s += ' (%d differed or were not seen and are to be read, not counted either way)' % differs
            s += ('. With our scripted model a step then ran again in %d of %d; its first command, which prints only at '
                  'its end, was still alive in %d; its line stood twice in %d. The work went on to its end in %d of %d.'
                  % (count('ran_again', 'yes'), n, count('first_alive_when_second_began', 'yes'),
                     count('effect_twice', 'yes'), count('went_on', 'yes'), n))
        unseen = sum(any(r[x] in ('not seen', 'not read') for x in
                         ('ran_again', 'first_alive_when_second_began', 'effect_twice', 'went_on')) for r in used)
        if unseen:
            s += ' In %d of these something was not seen.' % unseen
        if missed or lost:
            s += ' Not counted: %d missed the moment, %d gave no result.' % (missed, lost)
        text.append(s)
    text.append('No promise about a cut-off run was found, so this is what was seen, not a broken promise. A repeating '
                'schedule was not tested.')
    return ' '.join(text)


def main(argv):
    words = read(argv[0] if argv else os.path.join(HERE, 'records'))
    print('\n'.join(table(words)))
    stop = why_not(words)
    if stop:
        print('\nSENTENCE WITHHELD:\n  ' + '\n  '.join(stop))
        return 1
    print('\n' + sentence(words))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
