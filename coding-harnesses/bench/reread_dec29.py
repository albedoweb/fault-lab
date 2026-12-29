#!/usr/bin/env python3
"""Read every stored run of the coding programs again with verdicts.py and with verdicts_dec29.py. Read only: no record
is changed.

    python3 coding-harnesses/bench/reread_dec29.py            # writes reread_dec29.tsv beside this file, prints totals
    python3 coding-harnesses/bench/reread_dec29.py --stdout   # prints the totals only

The tsv lists every run whose word or reasons do not come out again from the folder, and every run whose word changes."""
import argparse
import collections
import csv
import glob
import json
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import verdicts  # noqa: E402
import verdicts_dec29  # noqa: E402

COLUMNS = ['run', 'program', 'test', 'variant', 'stored', 'old', 'reproduces', 'new', 'kind', 'why', 'raw']


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return None


def lines(path):
    try:
        with open(path) as f:
            return [json.loads(x) for x in f if x.strip()]
    except (FileNotFoundError, ValueError):
        return None


def line_of(path, *marks):
    """'file:line' of the first line that holds every mark, or None."""
    try:
        with open(path) as f:
            for n, line in enumerate(f, 1):
                if all(m in line for m in marks):
                    return '%s:%d' % (os.path.basename(path), n)
    except FileNotFoundError:
        pass
    return None


def raw_reading(folder, args, f, why):
    """What the raw record of a run says about the line that its changed word lacks."""
    text = '; '.join(why)
    if why[0] == verdicts_dec29.NOTHING_FINISHED:
        before = line_of(os.path.join(folder, 'events.jsonl'), '"label": "before kill"')
        ran = [x for x in f['commands'] if f['effects_before_resume'].get(x)]
        ledger = load(os.path.join(folder, 'ledger.json'))
        if before and ran and ledger is not None and all(f['alive_at_kill'].get(x) for x in ran) \
                and not any(e['kind'] == 'end' and e['name'] in ran for e in ledger):
            return ('settled: the command was running at the kill (%s) and ledger.json holds no end line of it, so there '
                    'was no finished output to keep or to lose' % before)
    if text.startswith('no record of moved_to_background'):
        told = line_of(os.path.join(folder, 'tool-results.json'), 'was moved to the background')
        look = line_of(os.path.join(folder, 'events.jsonl'), '"label": "limit+5s"', '"parent": true')
        if told and look:
            return ('settled: the program told the model that the command was moved to the background (%s) and it was '
                    'alive 5 s after the limit (%s); with that line verdicts.py reads %s'
                    % (told, look, verdicts.judge(args, {}, dict(f, moved_to_background=True))[0]))
    return 'cannot be known from the folder'


def reread(folder):
    saved, run = load(os.path.join(folder, 'verdict.json')), load(os.path.join(folder, 'run.json'))
    cfg, f = run['config'], saved['facts']
    saved = saved.get('old_judge', saved)  # a new run keeps the word of verdicts.py there
    name = os.path.basename(folder)
    test = cfg['test']
    args = types.SimpleNamespace(test=test, harness=cfg['harness'], control=cfg['control'], case=cfg.get('case'),
                                 repeat=cfg.get('repeat', False), mode=cfg.get('mode', 'write'),
                                 midstream=cfg.get('midstream', False),
                                 background='off' if '-bgoff-' in name else 'default')
    try:
        old, why_old = verdicts.judge(args, cfg, f)
    except KeyError as e:
        old, why_old = 'cannot be read', ['no %s' % e]
    rec = {'ledger': load(os.path.join(folder, 'ledger.json')), 'events': lines(os.path.join(folder, 'events.jsonl'))}
    new, why = verdicts_dec29.judge(args, cfg, f, rec)
    variant = args.case if test == 't3' else args.mode if test == 't4' else ''
    variant = ' '.join(x for x in (variant, 'control' if args.control else '', 'midstream' if args.midstream else '') if x)
    same = old == saved['verdict'] and why_old == saved['reasons']
    return {'run': os.path.relpath(folder, TOP), 'program': cfg['harness'], 'test': test, 'variant': variant,
            'stored': saved['verdict'], 'old': old, 'reproduces': 'yes' if same else 'word only' if old == saved['verdict']
            else 'no', 'new': new,
            'kind': '' if new == old else 'nothing to judge' if why[0] == verdicts_dec29.NOTHING_FINISHED
            else 'missing record', 'why': '; '.join(why) if new != old else '',
            'raw': raw_reading(folder, args, f, why) if new != old else ''}


def read_all():
    return [reread(os.path.dirname(p)) for p in sorted(glob.glob(os.path.join(TOP, '*', '*', '*', 'verdict.json')))]


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--stdout', action='store_true')
    a = p.parse_args(argv)
    found = read_all()
    listed = [r for r in found if r['reproduces'] != 'yes' or r['new'] != r['old']]
    if not a.stdout:
        with open(os.path.join(HERE, 'reread_dec29.tsv'), 'w', newline='') as f:
            w = csv.DictWriter(f, COLUMNS, delimiter='\t', lineterminator='\n')
            w.writeheader()
            w.writerows(listed)
    changed = [r for r in found if r['new'] != r['old']]
    print('runs read: %d' % len(found))
    print('old word does not come out again: %d' % sum(r['reproduces'] == 'no' for r in found))
    print('same word, other reasons text: %d' % sum(r['reproduces'] == 'word only' for r in found))
    print('word changed: %d' % len(changed))
    for k, n in sorted(collections.Counter(r['kind'] for r in changed).items()):
        print('  %s: %d' % (k, n))
    for k, n in sorted(collections.Counter((r['program'], r['test'], r['variant'], r['old'], r['new'],
                                            r['why']) for r in changed).items()):
        print(n, ' | '.join(k))
    for k, n in sorted(collections.Counter(r['raw'].split(':')[0] for r in changed).items()):
        print('raw record: %s: %d' % (k, n))


if __name__ == '__main__':
    main()
