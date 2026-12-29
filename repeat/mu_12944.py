#!/usr/bin/env python3
"""Multica #12944: the daemon is killed and started again while an agent works; a second agent starts on the same issue
while the first is still working."""
import os
import signal
import sys
import time

sys.dont_write_bytecode = True     # nothing is written beside the scripts
import mu_common as mu  # noqa: E402
import pm_common as pm  # noqa: E402

FOUND = 'v0.11.1'
KEYS = ('agent_alive_before_kill', 'daemon_killed', 'agent_survived_kill', 'daemon_restarted', 'second_attempt',
        'first_alive_at_second')
PLAN = ('one issue for one agent that works 45 s; kill -9 the process group of the daemon while it works, start the daemon '
        'again, and look at the first agent at the moment the second one starts.')


def judge(r):
    missing = pm.missing_keys(r, KEYS)
    if missing:
        return mu.could_not_test('record of ' + ', '.join(missing))
    if not all(r[k] for k in ('agent_alive_before_kill', 'daemon_killed', 'agent_survived_kill', 'daemon_restarted')):
        return mu.could_not_test('proof that the daemon was killed and restarted while the agent went on')
    if not r['second_attempt']:
        return mu.could_not_test('a second attempt after the restart')
    return mu.WRONG if r['first_alive_at_second'] else mu.RIGHT


def scenario(box, r):
    box.write_agent('work')
    box.start_daemon()
    issue = box.give_work()
    if not box.until(lambda: box.number('attempt-1') is not None, 90, 0.2):
        box.say('the agent did not start; Multica says the runs are: ' + box.runs(issue))
        return
    agent = box.number('attempt-1')
    box.sleep(3)
    daemon = box.daemon.pid
    r['agent_alive_before_kill'] = box.alive(agent) and box.alive(daemon) and os.getpgid(agent) != os.getpgid(daemon)
    if not r['agent_alive_before_kill']:
        box.say('the agent (pid %d) is not shown to run in a group of its own; I do not kill the daemon' % agent)
        return
    os.killpg(daemon, signal.SIGKILL)     # box.start made the daemon the leader of its own group
    r['daemon_killed'] = box.finish(box.daemon, 30) is not None
    box.sleep(0.5)
    r['agent_survived_kill'] = box.alive(agent)
    box.say('kill -9 sent to the group of the daemon (pid %d); gone: %s; first agent (pid %d) still alive: %s'
            % (daemon, r['daemon_killed'], agent, r['agent_survived_kill']))
    box.start_daemon()
    r['daemon_restarted'] = True
    r['second_attempt'] = box.until(lambda: box.number('attempt-2') is not None, 120, 0.1)
    if not r['second_attempt']:
        box.say('no second attempt started; Multica says the runs are: ' + box.runs(issue))
        return
    r['first_alive_at_second'] = box.alive(agent)
    box.say('the second attempt started; the first agent is %s%s' % (
        'STILL ALIVE' if r['first_alive_at_second'] else 'gone',
        '' if r['first_alive_at_second'] else ' (it had %sfinished its work)' % ('' if box.read('done-1') is not None else 'not ')))
    box.say('Multica says the runs are: ' + box.runs(issue))


if __name__ == '__main__':
    sys.exit(mu.main('12944', 'after a daemon crash a second agent starts beside the first', PLAN, FOUND, scenario, judge))
