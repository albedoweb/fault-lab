#!/usr/bin/env python3
"""Paperclip #11978: the server is killed and started again while a `process` agent works; its time limit is not applied
any more. (The report is by others; the steps are those of my comment in it. I know of no release with a fix.)"""
import signal
import sys
import time

sys.dont_write_bytecode = True     # nothing is written beside the scripts
import pc_common as pc  # noqa: E402
import pm_common as pm  # noqa: E402

FOUND = '2026.1214.0'
LIMIT, GRACE, LOOK = 20, 15, 80     # `timeoutSec`, Paperclip's default `graceSec`, and when I look, s after the start
WORK = 600                          # the worker would go on this long
KEYS = ('child_alive_before_kill', 'server_killed', 'child_survived', 'restarted', 'looked_after_s',
        'child_alive_at_look', 'run_status')
PLAN = ('one agent with `timeoutSec` %d whose command sleeps %d s; kill -9 the server about 1.5 s after the command '
        'started, start it again on the same database about 5 s later, and look %d s after the start.' % (LIMIT, WORK, LOOK))


def judge(r):
    missing = pm.missing_keys(r, KEYS)
    if missing:
        return pc.could_not_test('record of ' + ', '.join(missing))
    if not all(r[k] for k in ('child_alive_before_kill', 'server_killed', 'child_survived', 'restarted')):
        return pc.could_not_test('proof that the server was killed and restarted while the command went on')
    if not LIMIT + GRACE <= r['looked_after_s'] < WORK:
        return pc.could_not_test('a look between the limit and the end of the command (looked after %.0f s)'
                                 % r['looked_after_s'])
    if r['child_alive_at_look']:
        return pc.WRONG
    if r['run_status'] not in pc.OPEN:
        return pc.RIGHT
    return pc.could_not_test('a clear case: the command is gone and the run is still %r' % r['run_status'])


def scenario(box, r):
    box.write('worker.py', 'import os, time\nopen(%r, "w").write(str(os.getpid()))\ntime.sleep(%d)\n'
              % (box.path('worker.pid'), WORK))
    agent = box.agents([{'command': sys.executable, 'args': [box.path('worker.py')], 'timeoutSec': LIMIT}])[0]
    run = box.wake(agent)
    if not box.until(lambda: box.number('worker.pid') is not None, 60):
        box.say('the command did not start; the run is `%s`' % box.run_record(run).get('status'))
        return
    began, worker = time.time(), box.number('worker.pid')
    box.sleep(1.5)
    rows = box.scan()
    r['child_alive_before_kill'] = box.alive(worker, rows) and box.path('worker.py') in rows[worker][3]
    if not r['child_alive_before_kill']:
        box.say('pid %d is not shown to be the command of this folder; I do not kill the server' % worker)
        return
    box.say('the command runs, pid %d; `timeoutSec` is %d' % (worker, LIMIT))
    server = box.server.pid
    box.signal(server, signal.SIGKILL)
    r['server_killed'] = box.finish(box.server, 30) is not None
    box.sleep(2)
    r['child_survived'] = box.alive(worker)
    box.say('kill -9 sent to the server (pid %d); gone: %s; command still alive: %s' % (server, r['server_killed'], r['child_survived']))
    box.sleep(3)
    box.start_server()
    r['restarted'] = True
    box.sleep(max(0, began + LOOK - time.time()))
    r['looked_after_s'] = time.time() - began
    r['child_alive_at_look'] = box.alive(worker)
    record = box.run_record(run)
    r['run_status'] = record.get('status')
    box.say('%.0f s after the start: command %d is %s; the run is `%s` %s: %s'
            % (r['looked_after_s'], worker, 'ALIVE' if r['child_alive_at_look'] else 'gone', r['run_status'],
               record.get('errorCode') or '', record.get('error') or ''))


if __name__ == '__main__':
    sys.exit(pc.main('11978', 'after a server restart the time limit of a running agent is not applied', PLAN, FOUND,
                     scenario, judge))
