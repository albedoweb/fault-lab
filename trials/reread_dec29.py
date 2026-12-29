#!/usr/bin/env python3
"""Read again the trial runs that oracle/reread_missing.py does not read: the judge of each as it ran and the reading
that gives no result for a missing record. Read only: no record is changed.

    python3 trials/reread_dec29.py            # writes trials/reread_dec29.tsv and prints the totals
    python3 trials/reread_dec29.py --stdout   # prints the totals only

The tsv lists every run whose stored word does not come out again and every run whose word changes."""
import argparse
import collections
import csv
import glob
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GAS = os.path.join(HERE, '2026-12-25', 'gascity-1.5.3-max-restarts')
FOLDERS = ['2026-12-25/left-out', '2026-12-25/paperclip-pipe', '2026-12-25/puppetmaster-stall',
           '2026-12-25/gascity-1.5.3-max-restarts', '2026-12-27/puppetmaster-1.57.9-linux',
           '2026-12-28/puppetmaster-1.58.0', '2026-12-28/puppetmaster-1.59.0', '2026-12-29/puppetmaster-1.60.0']
COLUMNS = ['run', 'judge', 'stored', 'old', 'reproduces', 'new', 'why', 'raw']


def module(name, path):
    where = list(sys.path)
    sys.path.insert(0, os.path.dirname(path))
    sys.dont_write_bytecode = True  # a __pycache__ in a run folder would count as a folder of the trial
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    finally:
        sys.path = where


trial = module('reread_trial', os.path.join(HERE, 'verdict_dec29.py'))
gas = module('reread_gas', os.path.join(GAS, 'scripts', 'verdict_dec29.py'))
pm = module('reread_pm', os.path.join(HERE, 'pm_verdict_dec29.py'))


def text(path):
    try:
        with open(path, errors='replace') as f:
            return f.read()
    except FileNotFoundError:
        return ''


def load(path):
    try:
        return json.loads(text(path))
    except ValueError:
        return None


def logs(top, pattern):
    """(file name, line number, line) of every line of the logs that match the pattern, in the trial folder `top`."""
    out = []
    for path in sorted(glob.glob(os.path.join(HERE, top, pattern))):
        out += [(os.path.relpath(path, HERE), n, x) for n, x in enumerate(text(path).split('\n'), 1) if x]
    return out


def lab_trial(folder, saved):
    facts, run = load(os.path.join(folder, 'facts.json')), load(os.path.join(folder, 'run.json'))
    test = run['scenario'].split('.')[1]
    events = load(os.path.join(folder, 'pm_events.json')) or load(os.path.join(folder, 'board_events.json'))
    old = getattr(trial.before, test)(facts)
    new = trial.read(test, facts, {'events': events})
    return 'trials/verdict.py', old == saved, old['verdict'], new['verdict'], new['reasons']


def lab_gas(folder, saved):
    case = os.path.basename(folder)
    old = gas.verdict_dec28.judge(folder, case)
    new = gas.judge(folder, case)
    return 'gascity verdict2.py', old == saved, old['verdict'], new['verdict'], new['why']


def lab_pm(folder, saved):
    rel = os.path.relpath(folder, HERE).split(os.sep)
    top, kind, name = '/'.join(rel[:2]), rel[2], rel[-1]
    stored = saved['verdict']
    if kind == 'macos-reports':
        rec = load(os.path.join(folder, 'record.json'))
        out, status = text(os.path.join(folder, 'out.txt')), text(os.path.join(folder, 'status.json'))
        finding, why = rec['finding'], rec['stopped_because'] or ''
        old = pm.macos.judge(finding, out, status, why)[0]
        new, reasons = (pm.report332(out, status, why, text(os.path.join(folder, 'cmd.pid')))
                        if finding == '332' else (old, []))
        word = {'GOOD': 'PASS', 'BAD': 'FAIL'}
        return 'macos-reports/verdict.py', word.get(old, old) == stored, word.get(old, old), word.get(new, new), reasons
    if kind == 'kill':
        found = logs(top, 'kill.txt') + logs(top, 'logs/kill-linux-*.txt')
        at = [i for i, x in enumerate(found) if x[2].startswith('  command ')]
        n = int(name.rsplit('r', 1)[1]) - 1
        line, before = found[at[n]][2], found[at[n] - 1][2]
        old, quoted = pm.ran_kill(line), saved['line'] == line.strip()
        new, reasons = pm.kill(before, line)
    elif kind in ('limit', 'limit-macos'):
        series = logs(top, 'logs/limit-macos.txt' if kind == 'limit-macos' else 'logs/limit-linux*.txt')
        old, quoted = pm.ran_limit(saved['child_state']), any(x[2].strip() == saved['line'].strip() for x in series)
        new, reasons = pm.limit(saved['line'], saved['child_state'], [x[2] for x in series])
    elif kind == 'pause':
        series = logs(top, 'logs/pause-macos.txt')
        said = saved.get('lines') or [saved['line']]
        old = pm.ran_pause(saved)
        quoted = all(any(x[2] == line for x in series) for line in said)
        new, reasons = pm.pause(saved, '\n'.join(said))
        if not text(os.path.join(folder, 'A-result')).startswith('done'):
            new, reasons = 'NO_RESULT', ['no file that the step wrote']
    else:
        old, quoted = pm.ran_338(saved), saved['line'] in text(os.path.join(HERE, top, 'logs', 'repro338-macos.txt'))
        new, reasons = pm.r338(saved, text(os.path.join(folder, 'out.txt')))
    return 'reconstructed: %s' % kind, quoted and old == stored, old, new, reasons


def raw_reading(folder, why):
    """What the raw record says about the line that a changed word lacks."""
    if why and why[0].startswith('the look for the child is not shown to work'):
        line = load(os.path.join(folder, 'verdict.json'))['line']
        here = [x for x in logs('2026-12-28/puppetmaster-1.59.0', 'logs/limit-linux*.txt') if x[2] == line]
        other = [x for x in logs('2026-12-28/puppetmaster-1.58.0', 'logs/limit-linux-1.57.9.txt') if '| child Ss |' in x[2]]
        return ('cannot be known from the folder: %s:%d says gone, the sleeping child writes nothing of its own and no '
                'line of this log shows `ps` finding any process. Beside it, not proof for this run: the same `ps` found '
                'a process in another series (%s:%d)' % (here[0][0], here[0][1], other[0][0], other[0][1]))
    return 'cannot be known from the folder'


def reread(path):
    folder = os.path.dirname(path)
    saved = load(path)
    rel = os.path.relpath(folder, HERE)
    how = lab_gas if 'gascity' in rel else lab_pm if rel.split(os.sep)[1].startswith('puppetmaster-1.') else lab_trial
    judge, same, old, new, why = how(folder, saved)
    return {'run': 'trials/' + rel, 'judge': judge, 'stored': saved['verdict'], 'old': old,
            'reproduces': 'yes' if same else 'no', 'new': new, 'why': '' if new == old else '; '.join(why),
            'raw': '' if new == old else raw_reading(folder, why)}


def read_all():
    found, other = [], []
    for top in FOLDERS:
        for path in sorted(glob.glob(os.path.join(HERE, top, '**', 'verdict.json'), recursive=True)):
            # the reports of December 29 run again with my checker (recheck/) are read by oracle/reread_missing.py
            (other if os.sep + 'recheck' + os.sep in path else found).append(path)
    return [reread(p) for p in found], len(other)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--stdout', action='store_true')
    a = p.parse_args(argv)
    found, other = read_all()
    listed = [r for r in found if r['reproduces'] != 'yes' or r['new'] != r['old']]
    if not a.stdout:
        with open(os.path.join(HERE, 'reread_dec29.tsv'), 'w', newline='') as f:
            w = csv.DictWriter(f, COLUMNS, delimiter='\t', lineterminator='\n')
            w.writeheader()
            w.writerows(listed)
    changed = [r for r in found if r['new'] != r['old']]
    print('runs read: %d (and %d recheck runs, read by oracle/reread_missing.py)' % (len(found), other))
    for k, n in sorted(collections.Counter(r['judge'] for r in found).items()):
        print('  %s: %d' % (k, n))
    print('stored word does not come out again: %d' % sum(r['reproduces'] == 'no' for r in found))
    print('word changed: %d' % len(changed))
    for r in listed:
        print(r['run'], r['old'], '->', r['new'], r['reproduces'], r['why'][:120])


if __name__ == '__main__':
    main()
