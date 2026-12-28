#!/usr/bin/env python3
"""Recount the tables of README.md from the files under runs/. Reads only; standard library only.
Exit 0: the recount equals the README and the lists in gastownhall/gascity #10273. Exit 1 otherwise."""
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ISSUE = {  # "seconds from the first start of the step", copied from the issue
    'die1': [0, 59, 119, 477, 539, 598, 958, 1018, 1079],
    'die2': [0, 212, 244, 330, 391, 451, 511, 570, 900, 961, 1020, 1080],
    'die3': [0, 59, 120, 478, 546, 582, 659, 1018, 1080, 1140],
}
problems = []


def bad(run, what):
    problems.append('%s: %s' % (run, what))


def path(run, name):
    return os.path.join(HERE, 'runs', run, name)


def text(run, name):
    with open(path(run, name), encoding='utf-8') as f:
        return f.read()


def lines(run, name):
    return [json.loads(x) for x in text(run, name).split('\n') if x.strip()]


def utc(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime('%b %d %H:%M')


def span(values):
    return '%.1f' % min(values) if '%.1f' % min(values) == '%.1f' % max(values) else '%.1f to %.1f' % (min(values), max(values))


def one(run):
    led = lines(run, 'ledger.jsonl')
    born = {r['pid']: r['t'] for r in led if r['event'] == 'worker_start'}
    starts = [r for r in led if r['event'] == 'node_start' and r['node'] == 'B']
    bead = starts[0]['bead']
    on_step, age, taken = [], [], {}
    for r in led:
        if r['event'] == 'node_start' and r['node'] == 'B':
            taken[r['pid']] = r['t']
        if r['event'] == 'self_kill':
            on_step.append(r['t'] - taken.pop(r['pid']))
            age.append(r['t'] - born[r['pid']])
    if taken and run != 'die_ctl1':
        bad(run, 'a start of B did not end in a kill')
    secs = [round(r['t'] - starts[0]['t']) for r in starts]
    d_starts = sum(r['event'] == 'node_start' and r['node'] == 'D' for r in led)

    events = lines(run, 'events.excerpt.jsonl')
    said = sum(e['type'] == 'execution.step_started' and e.get('subject') == bead for e in events)
    if said != len(starts):
        bad(run, 'Gas City recorded %d starts of B, the worker %d' % (said, len(starts)))
    quarantines = set()
    for e in events:
        m = (e.get('payload') or {})
        meta = (m.get('bead') or m).get('metadata') or {}
        if meta.get('sleep_reason') == 'context-churn' and meta.get('quarantined_until'):
            quarantines.add((e.get('subject'), meta['quarantined_until']))
    stranded = [e for e in events if e['type'] == 'session.stranded' and bead in e['payload']['work_bead_ids']]

    beads = {b['id']: b for b in json.loads(text(run, 'beads.json'))}
    end = beads[bead]['status']
    for name in ('city.toml', 'city.generated.toml'):
        if 'max_restarts' in text(run, name) or 'restart_window' in text(run, name):
            bad(run, name + ' sets the restart limit')
    verdict = json.loads(text(run, 'verdict.json'))
    if verdict['facts']['starts']['B'] != len(starts):
        bad(run, 'verdict.json counts another number of starts of B')
    actors = lines(run, 'actors.jsonl')
    return dict(run=run, at=utc(starts[0]['t']), starts=len(starts), secs=secs, on_step=on_step, age=age,
                quarantines=len(quarantines), stranded=len(stranded), end=end, d=d_starts, led=led, verdict=verdict,
                actors=actors, pauses=[b - a for a, b in zip(secs, secs[1:]) if b - a >= 300])


def main():
    with open(os.path.join(HERE, 'README.md'), encoding='utf-8') as f:
        readme = f.read().split('\n')
    table, seconds = [], []
    ages, counted = [], 0
    for run in ('die_ctl1', 'die1', 'die2', 'die3'):
        try:
            r = one(run)
        except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
            bad(run, 'cannot be read: %r' % e)
            continue
        if run == 'die_ctl1':
            done = [a for a in r['actors'] if a['what'] == 'workflow_closed']
            nodes = [sum(x['event'] == 'node_start' and x['node'] == n for x in r['led']) for n in 'ABCD']
            if nodes != [1, 1, 1, 1] or r['age'] or r['end'] != 'closed' or r['verdict']['verdict'] != 'PASS' \
                    or not done or done[0]['outcome'] != ['pass']:
                bad(run, 'the control did not complete')
        else:
            if r['secs'] != ISSUE[run]:
                bad(run, 'seconds differ from the issue: %s' % r['secs'])
            seconds.append('%s: %s' % (run, ' '.join(map(str, r['secs']))))
            ages += r['age']
            counted += r['starts']
        table.append('| %s | %s | %d | %s | %s | %d | %s | %s | %d |' % (
            run, r['at'], r['starts'], span(r['on_step']) if r['on_step'] else 'no kill',
            span(r['age']) if r['age'] else 'no kill', r['quarantines'],
            ', '.join(map(str, r['pauses'])) or 'none', r['end'], r['d']))
        if r['stranded'] != (1 if run == 'die2' else 0):
            bad(run, 'session.stranded events naming B: %d' % r['stranded'])
    late = [a for a in ages if a > 26]
    total = 'All %d starts of B in the three runs end in a kill: %d at a process age of %s s and %d at %s s.' % (
        counted, len(ages) - len(late), span([a for a in ages if a <= 26] or [0]), len(late), span(late or [0]))
    print('\n'.join(table))
    print('\n'.join(seconds))
    print(total)
    if [x for x in readme if x.startswith('| die')] != table:
        bad('README.md', 'its table differs from the recount above')
    if [x for x in readme if re.match(r'die\d: ', x)] != seconds:
        bad('README.md', 'its lists of seconds differ from the recount above')
    if total not in ' '.join(readme):
        bad('README.md', 'its sentence about the kills differs from the recount above')
    for p in problems:
        print('FAIL ' + p)
    print('4 runs listed, %d problems' % len(problems))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
