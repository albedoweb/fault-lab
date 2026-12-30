#!/usr/bin/env python3
"""chain.py [NAME...]: the runs of PLAN.md, up to three at once through the queue (ports 29970, 29980, 29990; the model
of a run listens one port higher). ONE_RUN_CELL must be in the environment. One line a run with the judge's word;
times go to times.tsv. Last line: END."""
import json
import os
import queue
import subprocess
import sys
import threading
import time

import judge

HERE = os.path.dirname(os.path.abspath(__file__))
QUEUE = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'run-lock', 'one_run.py')
ALL = ['control-1', 'looked-nokill-1', 'written-1', 'lost-nokill-1', 'lost-written-1', 'twice-nokill-1', 'twice-written-1', 'begun-1',
       'reported-1', 'looked-1', 'done-1', 'begun-2', 'written-2', 'reported-2', 'looked-2', 'begun-3', 'written-3',
       'reported-3', 'looked-3', 'repaired-nokill-1', 'repaired-begun-1', 'repaired-written-1', 'repaired-reported-1']


def short(r):
    seen = ', '.join('%s: %s' % (k, r[k]) for k in ('after_restart', 'ran_again', 'first_alive_when_second_began',
                                                   'effect_twice', 'went_on')
                     if k in r)
    return '%s [%s] %s' % (r['word'], seen, '; '.join(r.get('why') or []))


def main(names):
    if not os.environ.get('ONE_RUN_CELL'):
        sys.exit('set ONE_RUN_CELL (calibration before the acceptance, openworker/5 after it)')
    q, failed, lock = queue.Queue(), [], threading.Lock()
    for n in names or ALL:
        if os.path.exists(os.path.join(HERE, 'records', n)):
            print(n, ': has a record already, not run again', flush=True)
        else:
            q.put(n)

    def one(name, port):
        os.makedirs(os.path.join(HERE, 'logs'), exist_ok=True)
        queued = time.time()
        with open(os.path.join(HERE, 'logs', name + '.out'), 'w') as f:
            rc = subprocess.call([sys.executable, QUEUE, '--slot', sys.executable, os.path.join(HERE, 'run.py'),
                                  '--name', name, '--port', str(port)], stdout=f, stderr=f, cwd=HERE)
        record = os.path.join(HERE, 'records', name)
        try:
            with open(os.path.join(record, 'record.json')) as f:
                rec = json.load(f)
        except (OSError, ValueError):
            rec = {}
        start, end = rec.get('start_t'), rec.get('end_t')
        with lock:
            with open(os.path.join(HERE, 'times.tsv'), 'a') as f:
                f.write('%s\t%d\t%d\t%s\t%d\n' % (name, port, round((start or queued) - queued),
                                                 round(end - start) if start and end else '-1', rc))
            r = judge.judge(record)
            if rc or not rec or rec.get('error'):
                failed.append('%s: no full record or driver error, exit %d' % (name, rc))
            print(name, 'rc=%d' % rc, short(r), flush=True)

    def work(port):
        while True:
            try:
                n = q.get_nowait()
            except queue.Empty:
                return
            try:
                one(n, port)
            except Exception as e:
                failed.append('%s: chain error %r' % (n, e))

    ts = [threading.Thread(target=work, args=(p,)) for p in (29970, 29980, 29990)]
    for t in ts:
        t.start()
        time.sleep(2)
    for t in ts:
        t.join()
    for line in failed:
        print('FAILED', line)
    print('words after all runs (control-1 may have ended late):')
    for n in names or ALL:
        p = os.path.join(HERE, 'records', n)
        if os.path.exists(p):
            print(' ', n, short(judge.judge(p)))
    print('END', flush=True)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
