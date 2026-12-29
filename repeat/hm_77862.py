#!/usr/bin/env python3
"""Hermes Agent #77862: a kanban card reaches its time limit, the worker is stopped, and processes it had started run on
beside the retry. (The report is by somebody else; the steps are those of my comment in it. I know of no release with a fix.)"""
import json
import os
import re
import sqlite3
import sys
import threading
import time

sys.dont_write_bytecode = True     # nothing is written beside the scripts
import hm_common as hm  # noqa: E402
import pm_common as pm  # noqa: E402

NEWEST = 'v1.1.2'       # the newest release I ran this for
LIMIT = 20              # `--max-runtime` of the card, s
TICK = 60               # kanban.dispatch_interval_seconds, the default of Hermes (my recorded runs used 1)
WORK = 600              # the command and its children would go on this long
LOOK = 10               # I look this long after I see the card time out, s
NO_FIX = 'I know of no release with a fix (December 28, 2026; the newest release then was %s).' % NEWEST
KINDS = ('plain', 'own_pgroup', 'own_session')
KEYS = ('children_started', 'own_groups', 'timed_out', 'retry_running', 'looked_after_s', 'plain_alive',
        'own_pgroup_alive', 'own_session_alive')

WORKER = '''import os, subprocess, sys, time, json
here = os.path.dirname(os.path.abspath(__file__))
how = {'plain': {}, 'own_pgroup': {'preexec_fn': os.setpgrp}, 'own_session': {'start_new_session': True}}
pids = {k: subprocess.Popen([sys.executable, os.path.join(here, 'child.py'), k], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw).pid for k, kw in how.items()}
with open(os.path.join(here, 'children.tmp'), 'w') as f:
    json.dump(pids, f)
os.replace(f.name, os.path.join(here, 'children.json'))
time.sleep(%d)
''' % WORK


def judge(r):
    missing = pm.missing_keys(r, KEYS)
    if missing:
        return hm.could_not_test('record of ' + ', '.join(missing))
    if not all(r[k] for k in ('children_started', 'own_groups', 'timed_out', 'retry_running')):
        return hm.could_not_test('proof that the children ran, that the card timed out and that a retry started')
    if r['looked_after_s'] < LOOK - 1:
        return hm.could_not_test('a look %d s after the time limit (looked after %.0f s)' % (LOOK, r['looked_after_s']))
    if r['plain_alive']:
        return hm.could_not_test('a control that works: the plain child of the command is still alive')
    return hm.WRONG if r['own_pgroup_alive'] or r['own_session_alive'] else hm.RIGHT


class Model:
    """The scripted model: the first run of the card starts the command; a later run gets no answer, so it starts nothing."""

    def __init__(self, command, hold=WORK):
        self.command, self.hold = command, hold
        self.first_requests, self.lock = 0, threading.Lock()

    def reply(self, body):
        tools = [t['function']['name'] for t in (body.get('tools') or [])]
        if 'kanban_complete' not in tools:
            return hm.text('done')
        if any(m.get('tool_calls') for m in body.get('messages', [])):
            return hm.text('done')
        with self.lock:
            self.first_requests += 1
            first = self.first_requests == 1
        if not first:
            time.sleep(self.hold)
            return hm.text('done')
        return hm.tool_call('terminal', {'command': self.command}, 'call_fg')


def board(box, sql):
    try:
        c = sqlite3.connect('file:%s?mode=ro' % box.path('hermes', 'kanban.db'), uri=True, timeout=1)
        try:
            return c.execute(sql).fetchall()
        finally:
            c.close()
    except sqlite3.Error:
        return []


def timed_out(box):
    return bool(board(box, "SELECT 1 FROM task_events WHERE kind = 'timed_out'"))


def scenario(box, args, r):
    problem = box.install(args.version)
    if problem:
        return problem
    os.mkdir(box.path('work'))
    box.write('worker.py', WORKER)
    box.write('child.py', 'import time\ntime.sleep(%d)\n' % WORK)
    model = Model('%s %s' % (box.python, box.path('worker.py')))
    server = hm.serve(model.reply)
    box.write('hermes/config.yaml', hm.base_config(server.server_address[1])
              + 'agent:\n  max_turns: 8\nterminal:\n  backend: local\n  timeout: %d\n'
                'kanban:\n  dispatch_interval_seconds: %d\n' % (max(180, 3 * args.tick), args.tick))
    box.say('dispatcher interval: %d s (the default of Hermes is %d s)' % (args.tick, TICK))
    for command in (['init'], ['create', 'node A', '--body', 'NODE: A', '--assignee', 'default', '--workspace',
                               'dir:' + box.path('work'), '--max-runtime', '%ds' % LIMIT, '--json']):
        code, out = box.output([box.hermes, 'kanban'] + command, 120, cwd=box.path('work'))
        if code != 0:
            return '`hermes kanban %s` (exit %s): %s' % (command[0], code, out[-300:])
    box.start([box.hermes, 'gateway', 'run', '--quiet'], 'gateway.out', cwd=box.path('work'))
    box.say('one card with `--max-runtime %ds`; the gateway with its dispatcher is started' % LIMIT)

    if not box.until(lambda: box.read('children.json') is not None, 180 + args.tick, 0.3):
        box.say('the command did not start; board events: %s' % board(box, 'SELECT kind FROM task_events'))
        return None
    children = json.loads(box.read('children.json'))
    rows = box.table()
    for kind in KINDS:
        pid = children.get(kind)
        if pid in rows and box.path('child.py') in rows[pid][3]:
            box.mine.setdefault(pid, rows[pid][2])
    r['children_started'] = all(box.alive(children.get(k)) for k in KINDS)
    try:
        r['own_groups'] = (os.getpgid(children['own_pgroup']) == children['own_pgroup']
                           and os.getsid(children['own_session']) == children['own_session']
                           and os.getpgid(children['plain']) != children['plain'])
    except (OSError, KeyError):
        r['own_groups'] = False
    box.say('the command started three children: %s' % ', '.join('%s pid %s' % (k, children.get(k)) for k in KINDS))

    if not box.until(lambda: timed_out(box), 2 * args.tick + 90, 0.3):
        box.say('no `timed_out` on the board after %d s' % (2 * args.tick + 90))
        r['timed_out'] = False
        return None
    seen = time.time()
    r['timed_out'] = True
    box.say('the card timed out')
    box.until(lambda: model.first_requests >= 2, args.tick + 90, 0.3)
    r['retry_running'] = model.first_requests >= 2 and len(board(box, 'SELECT id FROM task_runs')) >= 2
    box.say('the retry asks the model: %s' % r['retry_running'])
    box.sleep(max(0, seen + LOOK - time.time()))
    rows = box.scan()
    for kind in KINDS:
        r[kind + '_alive'] = box.alive(children.get(kind), rows)
    r['looked_after_s'] = time.time() - seen
    box.say('%.0f s after I saw the time limit: %s' % (r['looked_after_s'], ', '.join(
        '%s %s' % (k, 'ALIVE' if r[k + '_alive'] else 'gone') for k in KINDS)))
    told = re.findall(r'kanban dispatcher: embedded in gateway \(interval=([0-9.]+)s\)', box.read('hermes/logs/gateway.log') or '')
    box.say('interval in the dispatcher\'s own log: %s' % (told[-1] + ' s' if told else 'no such line'))
    return None


def main(argv=None):
    args = hm.arguments('Hermes Agent #77862: processes of a timed-out kanban worker run on', NEWEST,
                        'Hermes release tag (default: %s, the newest I ran this for)' % NEWEST,
                        lambda ap: ap.add_argument('--tick', type=int, default=TICK,
                                                   help='dispatcher interval in s (default %d, as Hermes; my records: 1)' % TICK),
                        argv)
    plan = ('a kanban card with a %d s time limit; its command starts a plain child, one in its own process group and one in'
            ' its own session, then hangs. %d s after the card times out I look which are alive. Dispatcher interval %d s.'
            % (LIMIT, LOOK, args.tick))
    head = 'Hermes Agent %s, #77862 (reported by somebody else)\n%s/issues/77862\n%s' % (args.version, hm.REPO_URL, NO_FIX)
    return hm.main(head, plan, args, scenario, judge)


if __name__ == '__main__':
    sys.exit(main())
