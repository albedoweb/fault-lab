#!/usr/bin/env python3
"""Multica #7615: an agent is stopped at its time limit; processes it had started outside its process group run on next to
the retry. (The report is by others; it is about cancelling. These are the steps of my own test, with the time limit.)"""
import os
import sys
import time

sys.dont_write_bytecode = True     # nothing is written beside the scripts
import mu_common as mu  # noqa: E402
import pm_common as pm  # noqa: E402

FOUND = 'v0.11.1'
LIMIT = 20              # `--agent-timeout` of the daemon, s (by default there is no limit)
KEYS = ('children_seen', 'agent_gone', 'agent_ran_s', 'second_attempt', 'children_alive_at_retry')
PLAN = ('one issue for one agent; the agent starts two `sleep 600`, one in a process group and one in a session of its '
        'own, and hangs; the daemon stops it after %d s; when the retry starts I look at the two `sleep`s.' % LIMIT)


def judge(r):
    missing = pm.missing_keys(r, KEYS)
    if missing:
        return mu.could_not_test('record of ' + ', '.join(missing))
    if not r['children_seen']:
        return mu.could_not_test('proof that the two children ran outside the process group of the agent')
    if not r['agent_gone'] or r['agent_ran_s'] < LIMIT - 2:
        return mu.could_not_test('proof that the agent was stopped at its time limit (ran %.0f s, gone: %s)'
                                 % (r['agent_ran_s'], r['agent_gone']))
    if not r['second_attempt']:
        return mu.could_not_test('a retry of the run')
    return mu.WRONG if r['children_alive_at_retry'] > 0 else mu.RIGHT


def scenario(box, r):
    box.write_agent('children')
    box.start_daemon(['--agent-timeout', '%ds' % LIMIT])
    issue = box.give_work()
    if not box.until(lambda: box.number('attempt-1') and box.read('children'), 90, 0.2):
        box.say('the agent did not start; Multica says the runs are: ' + box.runs(issue))
        return
    began, agent = time.time(), box.number('attempt-1')
    kids = [int(x) for x in box.read('children').split()]
    rows = box.scan()
    for pid in kids:
        if pid in rows and rows[pid][3] == 'sleep 600':
            box.add(pid)
    r['children_seen'] = len(kids) == 2 and box.alive(agent) and all(
        box.alive(p) and os.getpgid(p) != os.getpgid(agent) for p in kids)
    box.say('the agent runs (pid %d) with two children outside its process group: %s' % (agent, r['children_seen']))
    gone = box.until(lambda: not box.alive(agent), LIMIT + 60, 0.2)
    r['agent_ran_s'], r['agent_gone'] = time.time() - began, gone
    box.say('after %.0f s the agent is %s' % (r['agent_ran_s'], 'gone' if gone else 'STILL ALIVE'))
    r['second_attempt'] = box.until(lambda: box.number('attempt-2') is not None, 90, 0.2)
    if not r['second_attempt']:
        box.say('no retry started; Multica says the runs are: ' + box.runs(issue))
        return
    box.sleep(5)
    r['children_alive_at_retry'] = sum(box.alive(p) for p in kids)
    box.say('5 s after the retry started: %d of the 2 children of the first attempt are alive' % r['children_alive_at_retry'])
    box.say('Multica says the runs are: ' + box.runs(issue))


if __name__ == '__main__':
    sys.exit(mu.main('7615', 'processes of a stopped agent run on next to the retry', PLAN, FOUND, scenario, judge))
