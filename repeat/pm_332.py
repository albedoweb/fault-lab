#!/usr/bin/env python3
"""Puppetmaster #332: a worker is killed, and the command it had started runs on past its 30 s limit."""
import json
import re
import shlex
import signal
import sys
import time

sys.dont_write_bytecode = True     # nothing is written beside the scripts
import pm_common as pm  # noqa: E402

VERSIONS = ('1.56.3', '1.57.3')
KEYS = ('proven_worker', 'alive_before_kill', 'worker_gone', 'alive_at_look', 'task', 'exit', 'alive_after_recover')
PLAN = ('start one shell step (`sleep 600`, default limit 30 s), kill -9 its worker about 3 s after the start, and look at '
        'the command 35 s later, then again after `puppetmaster recover`. About 45 s per version after the install.')


def judge(r):
    missing = pm.missing_keys(r, KEYS)
    if missing:
        return pm.no_result('record of ' + ', '.join(missing))
    if not (r['proven_worker'] and r['alive_before_kill'] and r['worker_gone']):
        return pm.no_result('proof that the worker was killed while its command was running')
    if r['alive_at_look'] and r['task'] == 'running':
        return pm.WRONG
    if not r['alive_at_look'] and not r['alive_after_recover'] and r['task'] != 'running' and r['exit'] == 2:
        return pm.RIGHT
    return pm.no_result('a clear case: command alive=%s, step saved as %r, exit %s, alive after recover=%s'
                        % (r['alive_at_look'], r['task'], r['exit'], r['alive_after_recover']))


def scenario(box, r):
    script = 'echo $$ > %s; echo $PPID > %s; exec sleep 600' % (shlex.quote(box.path('cmd.pid')), shlex.quote(box.path('worker.pid')))
    box.write('orphan.json', json.dumps({'workers': [{'role': 'B', 'instruction': 'long command', 'adapter': 'shell',
                                                     'payload': {'command': ['sh', '-c', script]}}]}))
    cli = [box.python, '-m', 'puppetmaster', '--state-dir', box.path('state')]
    run = box.start(cli + ['run', '--config', box.path('orphan.json'), 'orphan repro'], 'run.log')
    began = time.time()
    if not box.until(lambda: all((box.read(n) or '').strip() for n in ('cmd.pid', 'worker.pid')), 30):
        box.say('the step did not start: ' + (box.read('run.log') or '')[-300:])
        return
    command, worker = int(box.read('cmd.pid')), int(box.read('worker.pid'))
    box.sleep(max(0, began + 3 - time.time()))
    rows = box.scan()
    r['proven_worker'] = box.alive(worker, rows) and 'puppetmaster.worker_runtime' in rows[worker][3] and box.dir + '/' in rows[worker][3]
    r['alive_before_kill'] = box.alive(command, rows)
    box.say('the step is running: worker pid %d, its command pid %d (`sleep 600`, alive: %s)' % (worker, command, r['alive_before_kill']))
    if not r['proven_worker']:
        box.say('pid %d is not shown to be the worker of this folder; I do not kill it' % worker)
        return
    box.signal(worker, signal.SIGKILL)
    killed = time.time()
    r['worker_gone'] = box.until(lambda: not box.alive(worker), 5)
    box.say('kill -9 sent to worker %d; worker gone: %s. Waiting 35 s.' % (worker, r['worker_gone']))
    box.sleep(max(0, killed + 35 - time.time()))
    r['alive_at_look'] = box.alive(command)
    box.say('%.0f s after the start: command %d is %s' % (time.time() - began, command, 'ALIVE' if r['alive_at_look'] else 'gone'))
    r['exit'] = box.finish(run, 30)
    box.say('exit code of `puppetmaster run`: %s' % r['exit'])
    box.call(cli + ['jobs'], 'jobs.txt', 60)
    job = re.search(r'job_[A-Za-z0-9]+', box.read('jobs.txt') or '')
    if not job:
        box.say('`puppetmaster jobs` shows no job')
        return
    box.call(cli + ['status', job.group(0)], 'status.json', 60)
    text = box.read('status.json') or ''
    if '{' in text:
        tasks = json.JSONDecoder().raw_decode(text[text.index('{'):])[0].get('tasks') or []
        r['task'] = tasks[0].get('status') if tasks else None
    box.say('`puppetmaster status` says the step is: %s' % r.get('task'))
    box.call(cli + ['recover', job.group(0)], 'recover.log', 60)
    box.sleep(2)
    r['alive_after_recover'] = box.alive(command)
    box.say('after `puppetmaster recover`: command %d is %s' % (command, 'ALIVE' if r['alive_after_recover'] else 'gone'))


if __name__ == '__main__':
    sys.exit(pm.main('332', 'a killed worker, and its command runs on past the 30 s limit', PLAN, VERSIONS, scenario, judge))
