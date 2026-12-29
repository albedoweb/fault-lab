#!/usr/bin/env python3
"""oh-my-hermes, coordinator killed (F7): was the old worker gone before the second one started?

The harness wrote two process tables of each run (adapters/hermes_dag/adapter.py, `_snap`): one just before it killed the
coordinator, one after. They were not published with the runs. This script puts them into the run folders, with home
paths and long keys replaced, and adds `old_worker_gone.json`: the old worker's process number, the time of both tables
and whether the number is in them. It changes no other file and no verdict.

    python3 oracle/worker_tables.py RAW_RUNS_FOLDER...    copy from the raw runs (only possible on the machine that ran them)
    python3 oracle/worker_tables.py --check               recompute every old_worker_gone.json from the published tables
"""
import glob
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLES = ('ps_at_kill.txt', 'ps_after_kill.txt')


def clean(text):
    text = re.sub(r'/Users/[^/\s]+/projects/fault-lab(?:-public)?', '$FAULT_LAB', text)
    text = re.sub(r'/Users/[^/\s]+', '$HOME', text)
    return re.sub(r'\b[0-9a-f]{20,}\b', '<key>', text)


def ledger(folder):
    with open(os.path.join(folder, 'ledger.jsonl')) as f:
        return [json.loads(line) for line in f if line.strip()]


def pids(folder, name):
    with open(os.path.join(folder, name)) as f:
        return {line.split()[0]: line.split()[3] for line in f if len(line.split()) > 3}


def judge(folder, times):
    """`times`: when each table was taken. No worker in the first table, or no second start: `gone_before_second_start` is null."""
    times = [round(t, 1) for t in times]  # as they are stored, so that --check counts from the same numbers
    rows = ledger(folder)
    hung = [r for r in rows if r['event'] == 'start' and r.get('fault') == 'F7']
    if not hung:
        return None
    old = hung[0]
    later = [r for r in rows if r['event'] == 'start' and r['node'] == old['node'] and r['ts'] > old['ts']]
    pid = str(old['pid'])
    at, after = (pids(folder, n) for n in TABLES)
    living = lambda t: pid in t and not t[pid].startswith('Z')
    gone = None
    if later and living(at) and times[1] < later[0]['ts']:
        gone = not living(after)
    sec = lambda t: round(t - old['ts'], 1)
    return {'node': old['node'], 'old_worker_pid': old['pid'], 'table_times': times,
            'seconds_after_its_start': {'table_at_kill': sec(times[0]), 'table_after_kill': sec(times[1]),
                                        'second_start': sec(later[0]['ts']) if later else None},
            'in_table_at_kill': living(at), 'in_table_after_kill': living(after), 'gone_before_second_start': gone}


def write(folder, out):
    with open(os.path.join(folder, 'old_worker_gone.json'), 'w') as f:
        json.dump(out, f, indent=1)
        f.write('\n')


def main(args):
    if args == ['--check']:
        bad = 0
        found = sorted(glob.glob(os.path.join(REPO, 'r*', '**', 'old_worker_gone.json'), recursive=True))
        for p in found:
            with open(p) as f:
                have = json.load(f)
            if judge(os.path.dirname(p), have['table_times']) != have:
                bad += 1
                print('differs:', os.path.relpath(p, REPO))
        print('%d records, %d differ' % (len(found), bad))
        return 1 if bad or not found else 0
    public = glob.glob(os.path.join(REPO, 'runs', '*')) + glob.glob(os.path.join(REPO, 'rechecks', '*', '*'))
    for folder in sorted(public):
        for raw in (os.path.join(a, os.path.basename(folder)) for a in args):
            if not all(os.path.exists(os.path.join(raw, n)) for n in TABLES):
                continue
            with open(os.path.join(raw, 'ledger.jsonl'), 'rb') as a, open(os.path.join(folder, 'ledger.jsonl'), 'rb') as b:
                same = [json.loads(x).get('ts') for x in a if x.strip()] == [json.loads(x).get('ts') for x in b if x.strip()]
            if not same:
                sys.exit('another run under the same name: ' + os.path.basename(folder))
            for n in TABLES:
                with open(os.path.join(raw, n)) as f, open(os.path.join(folder, n), 'w') as g:
                    g.write(clean(f.read()))
            out = judge(folder, [os.path.getmtime(os.path.join(raw, n)) for n in TABLES])
            if out is None:
                for n in TABLES:
                    os.remove(os.path.join(folder, n))
                continue
            write(folder, out)
            print(os.path.basename(folder), out['gone_before_second_start'])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
