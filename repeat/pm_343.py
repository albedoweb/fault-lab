#!/usr/bin/env python3
"""Puppetmaster #343: a step hits its time limit, and a child process in its own session runs on.

The versions differ: Linux was fixed in 1.58.0, macOS in 1.59.0.
"""
import datetime
import json
import os
import platform
import sys
import time

sys.dont_write_bytecode = True     # nothing is written beside the scripts
import pm_common as pm  # noqa: E402

VERSIONS = ('1.58.0', '1.59.0') if platform.system() == 'Darwin' else ('1.57.9', '1.58.0')
CHILD_S, LIMIT_S = 47, 3
KEYS = ('child_alive_in_step', 'own_session', 'exit', 'timed_out', 'alive_after', 'looked_after_s')
PLAN = ('run one step with a %d s limit that starts `/bin/sleep %d` in its own session and then waits 60 s; 2 s after the '
        'run ends, look whether that `sleep` is alive. About 10 s per version after the install.' % (LIMIT_S, CHILD_S))
STEP = '''import subprocess, sys, time
p = subprocess.Popen(['/bin/sleep', '%d'], start_new_session=True)
open(sys.argv[1], 'w').write('%%d\\n' %% p.pid)
time.sleep(60)
''' % CHILD_S


def judge(r):
    missing = pm.missing_keys(r, KEYS)
    if missing:
        return pm.no_result('record of ' + ', '.join(missing))
    if not (r['child_alive_in_step'] and r['own_session']):
        return pm.no_result('proof that the child was running in its own session')
    if r['exit'] == 0 or not r['timed_out']:
        return pm.no_result('a step that hit its time limit (exit %s)' % r['exit'])
    if r['alive_after']:
        return pm.WRONG
    if r['looked_after_s'] >= CHILD_S - 5:
        return pm.no_result('a look early enough: the child ends by itself after %d s' % CHILD_S)
    return pm.RIGHT


def scenario(box, r):
    box.write('step.py', STEP)
    box.write('c.json', json.dumps({'workers': [{'role': 'explore', 'adapter': 'shell', 'instruction': 'step', 'payload': {
        'command': [box.python, box.path('step.py'), box.path('pid')], 'timeout_seconds': LIMIT_S}}]}))
    run = box.start([box.python, '-m', 'puppetmaster', '--state-dir', box.path('state'), '--backend', 'sqlite', 'run', 'limit',
                     '--config', box.path('c.json'), '--worker-mode', 'inline', '--disable-memory'], 'run.log')
    if not box.until(lambda: (box.read('pid') or '').endswith('\n'), 30, 0.05):
        box.say('the step did not start: ' + (box.read('run.log') or '')[-300:])
        return
    child, born = int(box.read('pid')), time.time()
    rows = box.scan()
    r['child_alive_in_step'] = box.alive(child, rows)
    try:
        r['own_session'] = os.getsid(child) == child
    except ProcessLookupError:
        r['own_session'] = False
    box.say('the step started child pid %d (`sleep %d`), alive: %s, leader of its own session: %s'
            % (child, CHILD_S, r['child_alive_in_step'], r['own_session']))
    r['exit'] = box.finish(run, 60)
    lines = (box.read('run.log') or '').strip().splitlines()
    r['timed_out'] = bool(lines) and '(timeout)' in lines[-1]
    box.say('%s UTC: the run ended with exit %s; last line: %s' % (
        datetime.datetime.now(datetime.timezone.utc).strftime('%H:%M:%S'), r['exit'], lines[-1][-160:] if lines else 'none'))
    box.sleep(2)
    r['alive_after'] = box.alive(child)
    r['looked_after_s'] = time.time() - born
    box.say('2 s later, %.0f s after the child started: child %d is %s'
            % (r['looked_after_s'], child, 'ALIVE' if r['alive_after'] else 'gone'))


if __name__ == '__main__':
    sys.exit(pm.main('343', "a child in its own session runs on after the step's time limit", PLAN, VERSIONS, scenario, judge))
