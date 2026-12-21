#!/usr/bin/env python3
"""compare.py: fault x version table of verdict counts for one system, from the records.

    python3 records/compare.py multica v0.11.1 v0.14.1     # two versions
    python3 records/compare.py multica                     # every version
    python3 records/compare.py --list                      # systems and their versions

A row is one (fault, reviewer, option, platform, construct, fault parameters); none of these are ever pooled. Inside a
table entry each run class is counted apart. Discarded runs are never shown; trials only with --include-trials.
Standard library only.
"""
import argparse
import glob
import json
import os
import re
import sys
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
CLASSES = ('counted', 'amendment', 'supplementary', 'trial')
NO_DATA = 'no data'


def load(paths):
    records, seen = [], set()
    for p in paths:
        with open(p) as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                if r.get('schema') != 1:
                    raise ValueError('%s: unknown record schema %r' % (p, r.get('schema')))
                key = (r['round'], r['run_id'])
                if key in seen:
                    raise ValueError('run %s is in the input twice' % r['run_id'])
                seen.add(key)
                records.append(r)
    return records


def version_key(v):
    """Releases by number; builds with no release tag (a bare commit) after them."""
    if v.startswith('v') or re.match(r'\d+\.', v):
        return (0, [int(x) for x in re.findall(r'\d+', v)], v)
    return (1, [], v)


def versions_of(records, system):
    return sorted({r['version'] or 'unknown' for r in records if r['system'] == system}, key=version_key)


def fault_key(f):
    m = re.match(r'F(\d+)(.*)', f)
    return (int(m.group(1)), m.group(2)) if m else (0, f)


def row_key(r):
    return (r['fault'], r['reviewer'] or '', r['option'], r['platform'] or '?', r['construct'],
            json.dumps(r['params'], sort_keys=True))


def entry_text(by_class):
    parts = []
    for cls in CLASSES:
        runs = by_class.get(cls)
        if runs:
            c = Counter(r['verdict'] for r in runs)
            broken = sorted({i for r in runs for i in r['invariants_failed']})
            txt = ', '.join('%s %d/%d' % (v, c[v], len(runs)) for v in sorted(c))
            parts.append('%s: %s%s' % (cls, txt, ' (%s)' % ' '.join(broken) if broken else ''))
    return '; '.join(parts) or NO_DATA


def change(a, b):
    """What differs between two table entries ({class: [records]}); words and invariants, classes named."""
    if not a or not b:
        return NO_DATA
    words = [sorted({r['verdict'] for runs in e.values() for r in runs}) for e in (a, b)]
    broken = [{i for runs in e.values() for r in runs for i in r['invariants_failed']} for e in (a, b)]
    classes = ['+'.join(c for c in CLASSES if c in e) for e in (a, b)]
    note = ' [%s vs %s]' % tuple(classes) if classes[0] != classes[1] else ''
    if words[0] != words[1]:
        if len(words[0]) == 1 and len(words[1]) == 1:
            return '**%s -> %s**%s' % (words[0][0], words[1][0], note)
        return '**mixed: %s -> %s**%s' % ('/'.join(words[0]), '/'.join(words[1]), note)
    parts = []
    if broken[0] - broken[1]:
        parts.append('no longer broken: ' + ' '.join(sorted(broken[0] - broken[1])))
    if broken[1] - broken[0]:
        parts.append('newly broken: ' + ' '.join(sorted(broken[1] - broken[0])))
    if parts:
        return '**%s, %s**%s' % ('/'.join(words[0]), '; '.join(parts), note)
    return ('same' if len(words[0]) == 1 else 'same mix') + note


def table(records, system, versions=None, platform=None, trials=False):
    """(versions, [(row key, {version: {class: records}}, change text)])."""
    have = versions_of(records, system)
    if not have:
        raise ValueError('no records for system %r; systems: %s'
                         % (system, ', '.join(sorted({r['system'] for r in records}))))
    for v in versions or []:
        if v not in have:
            raise ValueError('no records for %s %r; versions: %s' % (system, v, ', '.join(have)))
    cols = list(versions or have)
    rows = {}
    for r in records:
        v = r['version'] or 'unknown'
        if r['system'] != system or v not in cols or r['class'] not in CLASSES:
            continue
        if (r['class'] == 'trial' and not trials) or (platform and r['platform'] != platform):
            continue
        rows.setdefault(row_key(r), {}).setdefault(v, {}).setdefault(r['class'], []).append(r)
    out = []
    for key in sorted(rows, key=lambda k: (fault_key(k[0]),) + k[1:]):
        cells = rows[key]
        if versions and len(cols) == 2:
            ch = change(cells.get(cols[0]), cells.get(cols[1]))
        else:
            # between neighbouring releases that have data; untagged builds are shown but not ordered
            seq = [v for v in cols if v in cells and version_key(v)[0] == 0]
            ch = '; '.join('%s to %s: %s' % (x, y, change(cells[x], cells[y])) for x, y in zip(seq, seq[1:])
                           if not change(cells[x], cells[y]).startswith('same'))
            if not ch:
                ch = 'same' if len(seq) > 1 else 'one release only'
        out.append((key, cells, ch))
    return cols, out


def row_label(key, params_vary):
    fault, reviewer, option, platform, construct, params = key
    bits = [fault, reviewer, option, platform, 'construct' if construct else '']
    if params_vary and params != '{}':
        bits.append(params)
    return ' / '.join(b for b in bits if b)


def render(system, cols, rows):
    seen = Counter(k[:5] for k, _, _ in rows)
    head = ['fault / variant / platform'] + cols + ['change']
    lines = ['%s: verdict counts (runs with the verdict / runs), broken invariants in brackets' % system, '',
             '| %s |' % ' | '.join(head), '|%s' % (' --- |' * len(head))]
    for key, cells, ch in rows:
        label = row_label(key, seen[key[:5]] > 1)
        lines.append('| %s |' % ' | '.join([label] + [entry_text(cells.get(v, {})) for v in cols] + [ch]))
    return '\n'.join(lines).replace('UNENFORCED*', 'UNENFORCED\\*') + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('system', nargs='?')
    ap.add_argument('versions', nargs='*', help='none or "all": every version; else exactly two')
    ap.add_argument('--records', nargs='+', help='default: records/round*.jsonl')
    ap.add_argument('--platform', choices=('macos', 'linux'))
    ap.add_argument('--include-trials', action='store_true')
    ap.add_argument('--list', action='store_true')
    a = ap.parse_args(argv)
    records = load(a.records or sorted(glob.glob(os.path.join(HERE, 'round*.jsonl'))))
    if a.list or not a.system:
        for s in sorted({r['system'] for r in records}):
            print('%s: %s' % (s, ', '.join(versions_of(records, s))))
        return 0
    versions = None if a.versions in ([], ['all']) else a.versions
    if versions and len(versions) != 2:
        ap.error('give two versions, "all", or none')
    try:
        cols, rows = table(records, a.system, versions, a.platform, a.include_trials)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    sys.stdout.write(render(a.system, cols, rows))
    return 0


if __name__ == '__main__':
    sys.exit(main())
