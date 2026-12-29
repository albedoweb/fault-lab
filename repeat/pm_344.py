#!/usr/bin/env python3
"""Puppetmaster #344 (macOS with Python 3.15): a command that ended while the job was stopped is recorded as failed."""
import json
import platform
import shlex
import signal
import sqlite3
import sys
import time

sys.dont_write_bytecode = True     # nothing is written beside the scripts
import pm_common as pm  # noqa: E402

VERSIONS = ('1.57.9', '1.58.0')
LIMIT_S, STOP_S = 20, 40
KEYS = ('workers', 'stopped', 'ran_at_stop', 'ended_in_pause', 'exit', 'task', 'timeout_line')
PLAN = ('run one step that takes 6 s with a %d s limit, stop `puppetmaster run` and its worker (kill -STOP) 3 s after the '
        'start for %d s, continue them, and read how the step was recorded. About 50 s per version after the install.'
        % (LIMIT_S, STOP_S))


def condition(system=None, python=None):
    system, python = system or platform.system(), python or sys.version_info[:2]
    if system != 'Darwin' or tuple(python) < (3, 15):
        return 'macOS with Python 3.15 (this is %s with Python %d.%d)' % ((system,) + tuple(python))
    return None


def judge(r):
    missing = pm.missing_keys(r, KEYS)
    if missing:
        return pm.no_result('record of ' + ', '.join(missing))
    if not (r['workers'] and r['stopped']):
        return pm.no_result('proof that the run and its worker were stopped')
    if not (r['ran_at_stop'] and r['ended_in_pause']):
        return pm.no_result('a command that was running at the stop and ended during it')
    if r['exit'] == 0 and r['task'] == 'complete':
        return pm.RIGHT
    if r['exit'] not in (0, None) and r['task'] == 'failed' and r['timeout_line']:
        return pm.WRONG
    return pm.no_result('a clear case: exit %s, step saved as %r, timeout in the last line=%s'
                        % (r['exit'], r['task'], r['timeout_line']))


def scenario(box, r):
    state = box.path('state')
    box.write('cfg.json', json.dumps({'workers': [{'role': 'A', 'instruction': 'a', 'adapter': 'shell', 'payload': {
        'command': ['sh', '-c', 'sleep 6; echo done > ' + shlex.quote(box.path('A-result'))], 'timeout_seconds': LIMIT_S}}]}))
    began = time.time()
    run = box.start([box.path('venv', 'bin', 'puppetmaster'), 'run', 'toy', '--config', box.path('cfg.json')], 'run.log',
                    env={'PUPPETMASTER_STATE_DIR': state})

    def find(*words):
        rows = box.scan()
        return [p for p in box.mine if box.alive(p, rows) and all(w in rows[p][3] for w in words)]

    box.sleep(3)
    box.until(lambda: find('puppetmaster.worker_runtime', state) and find('A-result'), 20)
    workers = find('puppetmaster.worker_runtime', state)
    command = [p for p in find('A-result') if p not in workers]
    r['workers'] = workers
    r['ran_at_stop'] = bool(command) and box.read('A-result') is None
    if not workers:
        box.say('no worker found: ' + (box.read('run.log') or '')[-300:])
        return
    for pid in [run.pid] + workers:
        box.signal(pid, signal.SIGSTOP)
    r['stopped'] = box.until(lambda: all(box.stopped(p) for p in [run.pid] + workers), 5)
    box.say('%.0f s after the start: kill -STOP on run %d and worker %s (stopped: %s); command %s running. Waiting %d s.'
            % (time.time() - began, run.pid, workers, r['stopped'], command, STOP_S))
    box.sleep(STOP_S)
    r['ended_in_pause'] = (box.read('A-result') or '').strip() == 'done'
    box.say('before the job is continued, the file of the command says: %r' % (box.read('A-result') or '').strip())
    for pid in [run.pid] + workers:
        box.signal(pid, signal.SIGCONT)
    r['exit'] = box.finish(run, 90)
    lines = (box.read('run.log') or '').strip().splitlines()
    r['timeout_line'] = bool(lines) and '(timeout)' in lines[-1]
    box.say('kill -CONT; exit code of the run: %s; last line: %s' % (r['exit'], lines[-1][-160:] if lines else 'none'))
    db = sqlite3.connect('file:%s?mode=ro' % box.path('state', 'state.sqlite3'), uri=True)
    try:
        tasks = [json.loads(row[0]) for row in db.execute('SELECT data FROM tasks')]
    finally:
        db.close()
    r['task'] = tasks[0].get('status') if len(tasks) == 1 else None
    box.say('the step is saved in the state database as: %s' % r['task'])


if __name__ == '__main__':
    sys.exit(pm.main('344', 'a command that ended during a stop is recorded as failed (timeout)', PLAN, VERSIONS,
                     scenario, judge, condition))
