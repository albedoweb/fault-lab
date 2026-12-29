#!/usr/bin/env python3
"""Puppetmaster #338: the job is stopped for some seconds and continued; a finished step runs a second time."""
import json
import os
import shlex
import signal
import sys

sys.dont_write_bytecode = True     # nothing is written beside the scripts
import pm_common as pm  # noqa: E402

VERSIONS = ('1.57.5', '1.57.6')
STOP_S = 25
KEYS = ('stopped', 'ended_in_pause', 'exit', 'starts', 'ends')
PLAN = ('start one shell step that takes 5 s, stop the job (kill -STOP on its process group) for %d s, continue it, and '
        'count how often the step started. About 35 s per version after the install.' % STOP_S)


def judge(r):
    missing = pm.missing_keys(r, KEYS)
    if missing:
        return pm.no_result('record of ' + ', '.join(missing))
    if not r['stopped']:
        return pm.no_result('proof that the job was stopped')
    if not r['ended_in_pause']:
        return pm.no_result('the end of the command during the stop')
    if r['exit'] != 0:
        return pm.no_result('a run that ends with exit 0 (it was %s)' % r['exit'])
    if r['starts'] == 1 and r['ends'] == 1:
        return pm.RIGHT
    if r['starts'] == 2:
        return pm.WRONG
    return pm.no_result('one or two starts of the step (saw %s starts, %s ends)' % (r['starts'], r['ends']))


def scenario(box, r):
    os.mkdir(box.path('ws'))
    if box.call(['git', '-C', box.path('ws'), 'init', '-q'], 'git.log', 30) != 0:
        box.say('git init failed: ' + (box.read('git.log') or '')[-300:])
        return
    steps = shlex.quote(box.path('steps'))
    box.write('step.sh', 'echo "start $$" >> %s; sleep 5; echo "end, exit 0" >> %s\n' % (steps, steps))
    box.write('cfg.json', json.dumps({'goal': 'toy', 'workers': [{'role': 'B', 'instruction': 'run the step', 'adapter': 'shell',
              'payload': {'command': ['/bin/sh', box.path('step.sh')], 'cwd': box.path('ws')}}]}))
    run = box.start([box.path('venv', 'bin', 'puppetmaster'), 'run', 'toy', '--config', box.path('cfg.json')], 'run.log',
                    cwd=box.path('ws'), env={'PUPPETMASTER_STATE_DIR': box.path('state')})
    if not box.until(lambda: box.read('steps'), 30):
        box.say('the step did not start: ' + (box.read('run.log') or '')[-300:])
        return
    box.say('the step has started: ' + box.read('steps').strip())
    box.scan()
    os.killpg(run.pid, signal.SIGSTOP)      # run.pid is the group of the job that I started
    r['stopped'] = box.until(lambda: box.stopped(run.pid), 5)
    rows = box.scan()
    box.say('kill -STOP on process group %d; stopped processes of it: %s. Waiting %d s.'
            % (run.pid, sorted(p for p in box.mine if box.alive(p, rows) and rows[p][1].startswith('T')), STOP_S))
    box.sleep(STOP_S)
    before = box.read('steps') or ''
    r['ended_in_pause'] = 'end, exit 0' in before
    box.say('before the job is continued, the step has written: %s' % before.split('\n')[:-1])
    os.killpg(run.pid, signal.SIGCONT)
    r['exit'] = box.finish(run, 120)
    after = (box.read('steps') or '').splitlines()
    r['starts'] = sum(line.startswith('start ') for line in after)
    r['ends'] = sum(line.startswith('end,') for line in after)
    box.say('kill -CONT; exit code of the run: %s' % r['exit'])
    box.say('at the end the step has written: %s (%d starts)' % (after, r['starts']))


if __name__ == '__main__':
    sys.exit(pm.main('338', 'a finished step runs again after the job was stopped', PLAN, VERSIONS, scenario, judge))
