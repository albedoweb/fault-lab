"""Read-only scan: counted runs where a worker attempt has no `end` line (it was killed) and the next attempt of the
same node started later than limit + grace after it. The oracle's I4 does not test that case (oracle/invariants.py,
`i4_bounded`: the duration check runs only when the attempt wrote an `end` line). Usage: python3 results/i4_killed_scan.py"""
import glob
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


FALLBACK_LIMIT = {'counted-hk-f2': 35.0, 'counted-multica-f2': 30.0}


def load(path):
    try:
        with open(path) as f:
            return [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return []


def scan(runs_glob, only_counted_cells=True):
    rows = []
    for d in sorted(glob.glob(runs_glob)):
        # config.json is not kept in the run folder; the limit (limit + grace) is in the I4 detail of verdict.json
        try:
            with open(os.path.join(d, 'verdict.json')) as f:
                verdict_doc = json.load(f)
            detail = verdict_doc['evidence']['invariants']['I4']['detail']
        except Exception:
            continue
        m = re.search(r'time limit ([0-9.]+) s checked', detail if isinstance(detail, str) else ' '.join(detail))
        # a verdict with problems carries a list instead of the "checked" text; then the configured limit plus grace is
        # taken from faults.py (the cells that configure a limit: kanban F2 20+15, Multica F2 20+10); other cells have none
        lim = float(m.group(1)) if m else FALLBACK_LIMIT.get(os.path.basename(d).rsplit('-', 1)[0].rsplit('-', 1)[0])
        led = load(os.path.join(d, 'ledger.jsonl'))
        starts = {}
        ends = set()
        for r in led:
            if r.get('event') == 'start':
                starts.setdefault(r['node'], {})[r['attempt']] = r['ts']
            elif r.get('event') == 'end':
                ends.add((r['node'], r['attempt']))
        verdict = verdict_doc.get('oracle')
        for n, att in starts.items():
            for a, t in sorted(att.items()):
                if (n, a) in ends or (a + 1) not in att:
                    continue
                gap = att[a + 1] - t
                rows.append((os.path.basename(d), n, a, gap, lim, verdict, (gap > lim) if lim is not None else None))
    return rows


def main():
    rows = scan(os.path.join(REPO, 'runs', 'counted-*'))
    print('run | node | attempt without end | next attempt started after (s) | limit+grace (s) | verdict | over')
    for r in rows:
        print('%s | %s | %d | %.1f | %s | %s | %s' % (r[0], r[1], r[2], r[3], '%.1f' % r[4] if r[4] is not None else 'none configured', r[5],
                                                  {True: 'YES', False: 'no', None: '-'}[r[6]]))
    print('over the limit: %d; within: %d; no limit configured: %d (killed attempts followed by a next attempt)' % (
        sum(1 for r in rows if r[6] is True), sum(1 for r in rows if r[6] is False), sum(1 for r in rows if r[6] is None)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
