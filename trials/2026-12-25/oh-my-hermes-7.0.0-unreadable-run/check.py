#!/usr/bin/env python3
"""Recount the table of README.md from the files under runs/. Reads only; standard library only.
Exit 0: every run is there, every run of a row agrees, and the rows equal the README's. Exit 1 otherwise."""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROWS = [  # set, case, run folders
    ('dec25', 'control', ['t6-control-172531']),
    ('dec25', 'cut', ['t6-truncated-172755', 't6-truncated-173820', 't6-truncated-174759']),
    ('dec25', 'newer', ['t6-newer-175744', 't6-newer-180142', 't6-newer-181840']),
    ('dec27-v7', 'control', ['4-omh-v7-control-1']),
    ('dec27-v7', 'cut', ['4-omh-v7-truncated-%d' % i for i in (1, 2, 3)]),
    ('dec27-v7', 'newer', ['4-omh-v7-newer-%d' % i for i in (1, 2, 3)]),
    ('dec27-main', 'control', ['4-omh-main-control-1']),
    ('dec27-main', 'cut', ['4-omh-main-truncated-1']),
    ('dec27-main', 'newer', ['4-omh-main-newer-1']),
    ('dec29-v7.0.2', 'control', ['t6-control-084733']),
    ('dec29-v7.0.2', 'cut', ['t6-truncated-120741', 't6-truncated-122814', 't6-truncated-123136']),
    ('dec29-v7.0.2', 'newer', ['t6-newer-122633', 't6-newer-122956', 't6-newer-123318']),
]
NAMES = {'dec25': 'Dec 25, v7.0.0', 'dec27-v7': 'Dec 27, v7.0.0', 'dec27-main': 'Dec 27, main', 'dec29-v7.0.2': 'Dec 29, v7.0.2'}
SAY = {  # the reply texts the issue quotes
    'status_toy': 'No dag run by that id in this conversation; define it first.',
    'ready_toy': 'No dag run by that id in this conversation; define it first.',
    'status_no_run': 'No DAG run in this conversation yet.',
    'define_again': 'OMH could not read or recognize the existing run record. Preserve it and restore a valid copy',
}
problems = []


def bad(run, what):
    problems.append('%s: %s' % (run, what))


def read(path):
    with open(path, 'rb') as f:
        return f.read()


def lines(path):
    return [json.loads(x) for x in read(path).decode().split('\n') if x.strip()]


def reply(run, replies, call):
    """What one call answered, as a table cell."""
    r = replies.get(call)
    if r is None:
        return 'not called'
    try:
        v = json.loads(r)
    except ValueError:  # a long answer about a run that was found; it is saved cut at 1500 characters
        v = None
    if v is not None and v.get('status') == 'refused':
        # an answer that the record cannot be read has the text that `define` had before v7.0.2
        want = SAY['define_again'] if v.get('reason') == 'dag_store_unreadable' else SAY[call]
        if want not in v.get('say', ''):
            bad(run, call + ': the text of the refusal differs from the quoted one')
        return v.get('reason')
    found = r.startswith('{"action": "%s", ' % call.split('_')[0])
    if not found or '"run_not_found"' in r or '"refused"' in r:
        bad(run, call + ': unexpected answer')
    return 'the run'


def one(group, case, name):
    d = os.path.join(HERE, 'runs', group, name)
    run = group + '/' + name
    facts = json.loads(read(os.path.join(d, 'facts.json')))
    saved = lines(os.path.join(d, 'resume_replies.jsonl'))
    replies = {x['call']: x['reply'] for x in saved}
    if facts['replies'] != saved:
        bad(run, 'facts.json and resume_replies.jsonl disagree on the replies')
    cells = {c: reply(run, replies, c) for c in ('status_toy', 'status_no_run', 'ready_toy', 'define_again')}
    if cells['status_toy'] != cells['ready_toy']:
        bad(run, 'status run=toy and ready run=toy answer differently')

    listing = facts['listing_after_damage']
    listed = {0: 'no runs', 1: 'the run'}.get(len(listing['runs']), 'more than one run')
    detail = ', '.join(listing['detail'])

    seen = sorted({x for r in lines(os.path.join(d, 'lead_context.jsonl')) if r['resumed'] for x in r['omh_dag_lines']})
    if seen != facts['open_run_lines_in_resume_turn']:
        bad(run, 'facts.json and lead_context.jsonl disagree on the turn-start line')
    turn = 'names the run' if any('Run toy' in x for x in seen) else ('none' if not seen else 'other')

    ledger = lines(os.path.join(d, 'ledger.jsonl'))
    starts = {n: sum(r.get('event') == 'start' and r.get('node') == n for r in ledger) for n in 'ABCD'}
    if starts != facts['starts']:
        bad(run, 'ledger.jsonl gives starts %s, facts.json says %s' % (starts, facts['starts']))

    before_bytes = read(os.path.join(d, 'record.before.json'))
    before = json.loads(before_bytes)
    if before['schema_version'] != 'omh_dag/v1':
        bad(run, 'the undamaged record has another schema_version')
    settled = {n['id']: [a.get('outcome') for a in n['attempts']] for n in before['nodes']}
    if settled != facts['before']['outcomes'] or settled['a'] != ['accepted'] or settled['b'] != ['accepted'] \
            or 'accepted' in settled['c'] + settled['d']:
        bad(run, 'before the damage A and B should be accepted and C, D open')
    path = os.path.join(d, 'record.damaged')
    if case == 'control':
        if os.path.exists(path):
            bad(run, 'a control run has a damaged record')
    else:
        damaged = read(path)
        if case == 'cut':
            # no path was replaced in the kept half, so these bytes are the bytes of the run
            if len(damaged) != facts['before']['bytes'] // 2 or not before_bytes.startswith(damaged):
                bad(run, 'record.damaged is not the first half of the undamaged record')
            try:
                json.loads(damaged)
                bad(run, 'the cut record still parses')
            except ValueError:
                pass
            if 'damaged' in facts and hashlib.sha256(damaged).hexdigest() != facts['damaged']['sha256']:
                bad(run, 'record.damaged does not have the sha256 the run recorded')
        else:
            if json.loads(damaged) != dict(before, schema_version='omh_dag/v2'):
                bad(run, 'record.damaged is not the undamaged record with schema_version omh_dag/v2')
        if facts['record_at_end'] != 'unchanged since the damage':
            bad(run, 'the record was changed after the damage')
        if 'damaged' in facts and facts['sha256_at_end'] != facts['damaged']['sha256']:
            bad(run, 'sha256 of the record differs at the end')
    if facts['notes']:
        bad(run, 'the run has notes: %s' % facts['notes'])
    return (cells['status_toy'], cells['status_no_run'], cells['define_again'], listed, detail, turn,
            ' '.join(str(starts[n]) for n in 'ABCD'))


def main():
    table = []
    for group, case, names in ROWS:
        found = set()
        for name in names:
            try:
                found.add(one(group, case, name))
            except (OSError, ValueError, KeyError, TypeError) as e:
                bad(group + '/' + name, 'cannot be read: %r' % e)
        if len(found) != 1:
            bad('%s %s' % (group, case), 'the runs of this row differ: %s' % sorted(found))
            continue
        table.append('| %s | %s | %d | %s |' % (NAMES[group], case, len(names), ' | '.join(found.pop())))
    for group in NAMES:
        have = sorted(os.listdir(os.path.join(HERE, 'runs', group)))
        want = sorted(n for g, _, names in ROWS if g == group for n in names)
        if have != want:
            bad(group, 'run folders differ from the list: %s' % have)
    with open(os.path.join(HERE, 'README.md')) as f:
        stated = [x.rstrip('\n') for x in f if x.startswith('| Dec ')]
    print('\n'.join(table))
    if stated != table:
        bad('README.md', 'its table differs from the recount above')
    for p in problems:
        print('FAIL ' + p)
    print('%d runs listed, %d problems' % (sum(len(n) for _, _, n in ROWS), len(problems)))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
