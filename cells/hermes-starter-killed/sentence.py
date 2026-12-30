#!/usr/bin/env python3
"""sentence.py [records-counted]: the closing lines of the counted runs (PLAN-COUNTED.md), made from judge2's words,
judge's facts and the queue's log. Only records of counted runs are read; the old trials in records/ never are."""
import json
import os
import re
import sys

import judge
import judge2

HERE = os.path.dirname(os.path.abspath(__file__))
RUN_LOCK = os.path.join(HERE, '..', '..', 'run-lock')
MOMENTS = ('early', 'middle', 'written')
PLANNED = ['control-2', 'early-4', 'middle-4', 'written-4', 'damaged-early-3', 'damaged-middle-3', 'damaged-written-3',
           'damaged-nokill-2', 'early-5', 'middle-5', 'written-5', 'early-6', 'middle-6', 'written-6']
CONTROL = 'control-2'
DAMAGED = {m: 'damaged-%s-3' % m for m in MOMENTS}
NOKILL = 'damaged-nokill-2'  # the damaged copy without a kill (JUDGE-RULES 8): must be held
SCOPE = ('Hermes kanban 1.1.2, one Mac, scripted worker without a model, one profile, dispatcher at its default 60 s')
FAULT = ("I killed the gateway's process group with `kill -9` while one card was in its step (B's step held 60 s, 15 s before and "
         "45 s after its file at the written moment; killed 5 s or 30 s into the hold or 3 s after the file was written; this holds "
         "for these holds and kill points only)")
# what each rule of PLAN.md saw: a break gets the words of the rule that fired, no other
SEEN = {1: 'I saw two processes of the step of one card alive together',
        2: 'I saw processes of two runs of one card alive together',
        3: 'a late hand-in of an old run was taken'}


def read(records):
    """{name: row} of every record folder."""
    rows = {}
    for name in sorted(os.listdir(records)) if os.path.isdir(records) else []:
        folder = os.path.join(records, name)
        if not os.path.isdir(folder):
            continue
        r = judge2.judge2(folder)
        try:
            with open(os.path.join(folder, 'meta.json')) as f:
                meta = json.load(f)
        except (OSError, ValueError):
            meta = {}
        base = judge.judge(folder)
        rerun = [x for x in base.get('rerun', []) if x['card'] == 'B']
        lived = [v for v in r.get('old_lived_after_kill_s', {}).values() if v is not None]
        sent = [x for x in r.get('hand_ins_after_kill', []) if x.get('sender_attempt') == 1]
        rows[name] = {
            'word': r['word'],
            'trial': meta.get('trial', True) or meta.get('cell') != 'hermes-kanban/5',
            'broken': [(x['rule'], x['what'] if isinstance(x['what'], str) else 'two step processes')
                       for x in r.get('broken', [])],
            'why': r.get('why', []),
            'reason': r.get('not_finished_reason', '') + (', still moving' if r.get('still_moving') else '')
            if r['word'] == 'not finished' else '; '.join(r.get('why', [])),
            'ran_again': bool(rerun), 'after_write': any(x['wrote_before_kill'] for x in rerun),
            'late_tried': r.get('late_hand_in_tried') == 'yes', 'late_taken': any(x['taken'] for x in sent),
            'old_gone_s': max(lived) if lived else None, 'claimed_s': r.get('new_run_claimed_after_kill_s'),
            # my script's start of the gateway, and the moment its dispatcher had announced itself
            'restart_s': round(meta['restart_t'] - meta['kill_t'], 1) if meta.get('restart_t') and meta.get('kill_t') else None,
            'ready_s': round(meta['restarted_t'] - meta['restart_t']) if meta.get('restarted_t') and meta.get('restart_t') else None,
        }
    return rows


def unusable(log=os.path.join(RUN_LOCK, 'neighbour.log')):
    """Names of counted runs the queue calls not to be used (JUDGE-RULES 21). The last run of a name decides: a gate run
    that was set aside runs again under the same name."""
    sys.path.insert(0, RUN_LOCK)
    from unusable import split
    with open(log, errors='replace') as f:
        mine, bad = split(f, 'hermes-owner-killed')
    last = {}
    for line in mine:
        m = re.search(r'--name (\S+) .*--records records-counted', line)
        if m:
            last[m.group(1)] = line in bad
    return sorted(n for n, marked in last.items() if marked)


def set_aside(top=os.path.join(HERE, 'set-aside')):
    """Gate runs that were set aside (PLAN-COUNTED.md): each folder has a WHY file; all are listed by name."""
    out = []
    for name in sorted(os.listdir(top)) if os.path.isdir(top) else []:
        try:
            with open(os.path.join(top, name, 'WHY')) as f:
                why = ' '.join(f.read().split())
        except OSError:
            why = 'no WHY file'
        out.append('%s: %s' % (name, why))
    return out


def span(values):
    return '%s' % min(values) if min(values) == max(values) else '%s to %s' % (min(values), max(values))


def lines(rows, left=(), aside=()):
    """The lines of the result. rows: what read() gives; left: names the queue calls unusable; aside: set_aside()."""
    out = ['Left out, not to be used by the queue (unusable.py): %s.' % (', '.join(left) or 'none')]
    if aside:
        out.append('Set aside and run again: %s.' % '; '.join(aside))
    if NOKILL in rows:
        out.append('Changed copy without a kill (%s): %s.' % (NOKILL, rows[NOKILL]['word']))
    trials = sorted(n for n, r in rows.items() if r['trial'])
    if trials:
        return out + ['WITHHELD: not counted runs among the records: %s.' % ', '.join(trials)]
    used = {n: r for n, r in rows.items() if n not in left}
    normal = {m: sorted(n for n in used if re.fullmatch(m + r'-\d+', n)) for m in MOMENTS}
    names = [n for m in MOMENTS for n in normal[m]]
    total = len(names)

    def count(chosen):
        return ', '.join('%s %d of %d' % (m, sum(n in chosen for n in normal[m]), len(normal[m])) for m in MOMENTS)

    def of(word):
        return [n for n in names if used[n]['word'] == word]

    def rules(n):
        return {r for r, _ in used[n]['broken']}

    # a seen break stays, whatever else is missing (JUDGE-RULES 6)
    for n in of('broken'):
        for rule, what in used[n]['broken']:
            line = ('against the quoted line' if rule == 2 and 'interpreter' in what else
                    'not covered by the quoted line')
            out.append('BROKEN %s, rule %d (%s): %s.' % (n, rule, line, what))
    missing = []
    for n in PLANNED:
        if n not in rows:
            missing.append('%s: no record' % n)
        elif n in left:
            missing.append('%s: unusable' % n)
    for n, what in ((CONTROL, 'the control'), (NOKILL, 'the changed copy without a kill')):
        if n in used and used[n]['word'] != 'held':
            missing.append('%s %s is not ok (%s)' % (what, n, used[n]['word']))
    for m, n in DAMAGED.items():
        if n not in used:
            continue
        r = used[n]
        if r['word'] != 'broken' or not {x for x, _ in r['broken']} & {1, 2}:
            missing.append('the damaged copy was not caught at %s (%s reads %s)' % (m, n, r['word']))
        elif r['why']:
            missing.append('the damaged run %s is not usable (%s)' % (n, '; '.join(r['why'])))
    # a planned normal run left out by the queue does not stop the sentence: it is listed and the count is smaller
    gates = [x for x in missing if not re.fullmatch(r'(early|middle|written)-\d+: unusable', x)]
    if gates or any(not normal[m] for m in MOMENTS):
        return out + ['WITHHELD, no closing sentence: %s.' % '; '.join(missing or ['a moment has no usable run'])]

    start = [used[n]['restart_s'] for n in names if used[n]['restart_s'] is not None]
    ready = [used[n]['ready_s'] for n in names if used[n]['ready_s'] is not None]
    again = (', and my script started the gateway again %s s after the kill (its dispatcher announced itself about %s s later)'
             % (span(start), span(ready))) if start and ready else ''

    def sentence(chosen, seen):
        return '%s: in %d of %d counted runs (%s) where %s%s, %s.' % (SCOPE, len(chosen), total, count(chosen), FAULT, again, seen)

    for rule, seen in SEEN.items():
        chosen = [n for n in of('broken') if rule in rules(n)]
        if chosen:
            out.append(sentence(chosen, seen))
    out.append(sentence(of('held'), 'I saw no processes of two runs of that card alive together, and all cards were done'))
    for word, text in (('not finished', 'the job was not finished'),
                       ('only the old submitter alive', 'only the old submitter, a process that only waits, was alive beside the new run'),
                       ('no result', 'there is no result')):
        if of(word):
            out.append('In %d of %d (%s) %s: %s.' % (len(of(word)), total, count(of(word)), text,
                       '; '.join('%s: %s' % (n, used[n]['reason'] or 'see the record') for n in of(word))))
    out.append('I looked at the processes every 0.25 to 0.5 s, so an overlap shorter than about 0.5 s can be missed. '
               '`gateway.detached_workers` was at its default, off (the docs call it Linux only): by default, they say, a worker '
               'ends with its gateway.')
    if len(of('held')) == total:
        gone = [used[n]['old_gone_s'] for n in names if used[n]['old_gone_s'] is not None]
        claimed = [used[n]['claimed_s'] for n in names if used[n]['claimed_s'] is not None]
        if gone and claimed:
            out.append("The old worker processes, which my kill did not signal, were gone within %s s of the kill; the next run "
                       "was claimed %s s after it at the earliest (the board counts whole seconds)." % (max(gone), min(claimed)))
    written = normal['written']
    out.append('The step ran again in %d of %d runs, in %d of %d written-moment runs after its file was already written.' % (
        sum(used[n]['ran_again'] for n in names), total, sum(used[n]['after_write'] for n in written), len(written)))
    tried = [n for n in names if used[n]['late_tried']]
    out.append('No old worker tried to hand in late, so nothing is said about a late hand-in.' if not tried else
               'An old worker tried to hand in late in %d of %d runs; taken in %d.' % (
                   len(tried), total, sum(used[n]['late_taken'] for n in tried)))
    out.append('A copy with three protections taken out by me was caught in 3 of 3 runs (one a moment). '
               'This repeats 9 planned trial runs made before the acceptance; they are not added to these.')
    return out


def main(argv):
    print('\n'.join(lines(read(argv[0] if argv else os.path.join(HERE, 'records-counted')), unusable(), set_aside())))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
