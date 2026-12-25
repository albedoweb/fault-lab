#!/usr/bin/env python3
"""cells.py: one entry per tested cell of both rounds, for the block of squares on the home page.

    python3 tracker/cells.py            # writes tracker/cells.json
    python3 tracker/cells.py --check    # exit 1 if the file is not what the records give

Round 1: the counted runs as `results/build_table.py` reads them (discarded runs out, amendment A2 applied).
Round 2: the runs of the journal `runs/counted_r2_log.jsonl`. Version, platform and fault come from `records/`, the role and
the promise of a round-2 cell from `results/round2.md`. Nothing is typed in here except NOTES.
"""
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT = os.path.join(HERE, 'cells.json')
sys.path.insert(0, os.path.join(REPO, 'results'))
import build_table  # noqa: E402

RESULT = {'PASS': 'handled', 'ENFORCED': 'handled', 'REFUSED_OK': 'stopped', 'FLAGGED': 'warned', 'FAIL': 'not handled',
          'UNENFORCED': 'not handled', 'UNENFORCED*': 'not handled', 'INCONCLUSIVE': 'no result'}
WORST = ('not handled', 'no result', 'stopped', 'warned', 'handled')
PREFIX = (('counted-owl-', 'openworker-linux:'), ('counted-ow-', 'openworker:'), ('counted-hk-', 'hermes-kanban:'),
          ('counted-hd-', 'hermes-dag:'), ('counted-multica-', 'multica:'))

UNREACHABLE = ('The normal setup does not let this happen. One run forced it from outside; it is not a result.')
NOTES = {
    'hermes-kanban:f6-check': 'In this run the two workers never overlapped, so nothing could be lost. In three later runs they did, and a line was lost each time.',
    'hermes-dag:f7': 'In one of the three runs the coordinator did not continue, so the restart was not tested there. Three later runs were not handled either.',
    'openworker-linux:f12b-stamp': 'The late write comes from a process that left the group of its worker.',
    'pm.f15a': 'This holds when the healthy worker starts first. In two trial runs with the other order, the healthy worker was left hanging.',
}


def lines(*path):
    with open(os.path.join(REPO, *path)) as f:
        return [json.loads(x) for x in f if x.strip()]


def published_round2():
    """{cell: (role, outcome text, promise)} from the full table of results/round2.md."""
    with open(os.path.join(REPO, 'results', 'round2.md')) as f:
        text = f.read().split('\n## 5. ')[1].split('\n## 6. ')[0]
    out = {}
    for line in text.splitlines():
        m = re.match(r'\| `([^`]+)` \|', line)
        if m:
            c = [x.strip() for x in re.split(r'(?<!\\)\|', line)[1:-1]]
            promise = re.match(r'\*\*(broken|not promised|opt-in)\*\*', c[5])
            out[m.group(1)] = (c[2], c[4].replace('*', ''), promise.group(1) if promise else None)
    return out


def entry(rnd, cell, role, records, verdicts, promise=None):
    first = records[0]
    for r in records:
        for k in ('system', 'version', 'platform', 'fault', 'reviewer', 'option', 'construct'):
            assert r[k] == first[k], (cell, k)
    outcomes = Counter('no result' if first['construct'] else RESULT[v] for v in verdicts)
    return {'round': rnd, 'cell': cell, 'system': first['system'], 'version': first['version'], 'platform': first['platform'],
            'fault': first['fault'], 'reviewer': first['reviewer'], 'option': first['option'], 'construct': first['construct'],
            'cls': first['class'], 'role': role, 'promise': promise,
            'result': next(w for w in WORST if outcomes[w]), 'outcomes': {w: outcomes[w] for w in WORST if outcomes[w]},
            'verdicts': dict(sorted(Counter(verdicts).items())), 'runs': [r['evidence'] for r in records],
            'later': None, 'note': UNREACHABLE if first['construct'] else NOTES.get(cell)}


def cells():
    out = []
    records = {r['run_id']: r for r in lines('records', 'round1.jsonl')}
    runs, _ = build_table.load_runs(os.path.join(REPO, 'runs'))
    groups, later = {}, {}
    for r in runs:
        if r.kind == 'counted':
            groups.setdefault((r.system, r.row, r.option, r.reviewer), []).append(r)
        elif r.kind == 'amend':
            later.setdefault((r.system, r.row), []).append(r)
    for (system, row, _, _), rs in sorted(groups.items(), key=lambda g: g[1][0].run_id):
        name = rs[0].run_id.rsplit('-', 1)[0]
        prefix, short = next(p for p in PREFIX if name.startswith(p[0]))
        recs = [records[r.run_id] for r in rs]
        role = 'control' if row == 'none' else 'not reachable' if recs[0]['construct'] else 'main'
        e = entry(1, short + name[len(prefix):], role, recs, [r.verdict for r in rs])
        if (system, row) in later:
            more = later[(system, row)]
            got = Counter(RESULT[r.verdict] for r in more)
            e['later'] = {'result': next(w for w in WORST if got[w]), 'outcomes': dict(got),
                          'runs': [records[r.run_id]['evidence'] for r in more]}
        out.append(e)
    records = {r['run_id']: r for r in lines('records', 'round2.jsonl')}
    published = published_round2()
    unused = set(NOTES) - set(published) - {c['cell'] for c in out}
    assert not unused, unused
    groups = {}
    for j in lines('runs', 'counted_r2_log.jsonl'):
        groups.setdefault(j['cell'], []).append(records[j['run']])
    for cell, recs in groups.items():
        role, _, promise = published[cell]
        role = {'baseline': 'control', 'supplementary': 'extra'}.get(role, role)
        out.append(entry(2, cell, role, recs, [r['verdict'] for r in recs], promise))
    return out


def text():
    return '[\n' + ',\n'.join(json.dumps(c, ensure_ascii=False) for c in cells()) + '\n]\n'


if __name__ == '__main__':
    new = text()
    if '--check' in sys.argv[1:]:
        with open(OUT) as f:
            sys.exit(0 if f.read() == new else 'cells.json is out of date: run python3 tracker/cells.py')
    with open(OUT, 'w') as f:
        f.write(new)
