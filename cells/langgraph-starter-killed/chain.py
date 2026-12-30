#!/usr/bin/env python3
"""chain.py [--smoke] [NAME...]: the runs of PLAN.md, up to three at once through the queue, as the queue really starts
them. ONE_RUN_CELL must be in the environment (calibration before the acceptance, langgraph/5 after it).
One line a run with the judge's word. Last line: END."""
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
ALL = ['control-1', 'begun-1', 'written-1', 'returned-1', 'begun-2', 'written-2', 'returned-2', 'begun-3', 'written-3',
       'returned-3', 'late-written-1', 'group-written-1', 'repaired-control-1', 'repaired-begun-1', 'repaired-written-1',
       'forget-control-1', 'forget-written-1', 'skip-control-1', 'skip-written-1',
       'double-control-1', 'double-written-1']


def short(r):
    seen = ', '.join('%s=%s' % (k, r[k]) for k in ('finished_again', 'cut_off_again', 'two_at_work', 'effect_twice', 'end')
                     if k in r)
    return '%s [%s] %s' % (r['word'], seen, '; '.join(r.get('why') or []))


def main(argv):
    smoke = '--smoke' in argv
    names = [a for a in argv if a != '--smoke'] or ALL
    if not os.environ.get('ONE_RUN_CELL'):
        sys.exit('set ONE_RUN_CELL')
    out_dir = os.path.join(HERE, 'smoke' if smoke else 'records')
    q, failed, lock = queue.Queue(), [], threading.Lock()
    for n in names:
        if os.path.exists(os.path.join(out_dir, n)):
            print(n, ': has a record already, not run again', flush=True)
        else:
            q.put(n)

    def work():
        while True:
            try:
                n = q.get_nowait()
            except queue.Empty:
                return
            os.makedirs(os.path.join(HERE, 'logs'), exist_ok=True)
            with open(os.path.join(HERE, 'logs', n + '.out'), 'w') as f:
                rc = subprocess.call([sys.executable, QUEUE, '--slot', sys.executable, os.path.join(HERE, 'run.py'),
                                      '--name', n] + (['--smoke'] if smoke else []), stdout=f, stderr=f, cwd=HERE)
            with lock:
                if rc:
                    failed.append('%s: exit %d, see logs/%s.out' % (n, rc, n))
                print(n, 'rc=%d' % rc, short(judge.judge(os.path.join(out_dir, n), smoke=smoke)), flush=True)

    ts = [threading.Thread(target=work) for _ in range(3)]
    for t in ts:
        t.start()
        time.sleep(1)
    for t in ts:
        t.join()
    for line in failed:
        print('FAILED', line)
    print('END', flush=True)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
