#!/usr/bin/env python3
"""Paperclip #27243: the command of a `process` agent exits 0 and leaves a background program that holds its output; the run
stays `running`, or with a time limit ends as `timed_out`. (I know of no release with a fix.)"""
import shlex
import sys

sys.dont_write_bytecode = True     # nothing is written beside the scripts
import pc_common as pc  # noqa: E402
import pm_common as pm  # noqa: E402

FOUND = '2026.1221.0'
PROGRAM, LIMIT = 60, 20             # the background program is `sleep 60`; the time limit of the second agent, s
KEYS = ('held', 'shell_gone', 'program_alive', 'status', 'limit_held', 'limit_shell_gone', 'limit_status',
        'control_held', 'control_status')
PLAN = ('three agents, each runs `nohup sleep %d &` in /bin/sh and exits 0: one without a time limit, one with '
        '`timeoutSec` %d, and as a control one with the output of the program sent to /dev/null. About %d s after the '
        'start of the server.' % (PROGRAM, LIMIT, PROGRAM + 10))


def judge(r):
    missing = pm.missing_keys(r, KEYS)
    if missing:
        return pc.could_not_test('record of ' + ', '.join(missing))
    if not all(r[k] for k in ('held', 'shell_gone', 'limit_held', 'limit_shell_gone', 'control_held')):
        return pc.could_not_test('proof that each command ended and had left its program running')
    if r['control_status'] != 'succeeded':
        return pc.could_not_test('a control that works: with the output in /dev/null the run is %r' % r['control_status'])
    if (r['status'] == 'running' and r['program_alive']) or r['limit_status'] == 'timed_out':
        return pc.WRONG
    if r['status'] == 'succeeded' and r['limit_status'] == 'succeeded':
        return pc.RIGHT
    return pc.could_not_test('a clear case: run %r (program alive=%s), run with the limit %r'
                             % (r['status'], r['program_alive'], r['limit_status']))


def script(box, name, redirect=''):
    """The command of the report, plus notes for this script: the two process ids, and that the program was there."""
    f = lambda part: shlex.quote(box.path(name + '.' + part))
    return ('echo $$ > %s; nohup sleep %d %s & p=$!; echo $p > %s; echo ok; sleep 1; kill -0 $p && echo $p > %s'
            % (f('shell'), PROGRAM, redirect, f('program'), f('held')))


def scenario(box, r):
    names = ('plain', 'limit', 'control')
    configs = [{'command': '/bin/sh', 'args': ['-c', script(box, 'plain')]},
               {'command': '/bin/sh', 'args': ['-c', script(box, 'limit')], 'timeoutSec': LIMIT},
               {'command': '/bin/sh', 'args': ['-c', script(box, 'control', '>/dev/null 2>&1')]}]
    runs = dict(zip(names, (box.wake(a) for a in box.agents(configs))))
    box.say('three agents woken')

    def adopt():
        """The programs outlive their shells, so I note their ids while I can, to end them later."""
        for name in names:
            pid = box.number(name + '.program')
            rows = box.table()
            if pid in rows and rows[pid][3] == 'sleep %d' % PROGRAM:
                box.mine.setdefault(pid, rows[pid][2])

    def all_held():
        adopt()
        return all(box.number(n + '.held') for n in names)
    if not box.until(all_held, 60, 0.3):
        box.say('not every command got to its end; files there: %s' % [n for n in names if box.number(n + '.held')])
    box.sleep(8)
    rows = box.scan()
    for name, key in zip(names, ('held', 'limit_held', 'control_held')):
        r[key] = box.number(name + '.held') is not None
    shell = {n: box.number(n + '.shell') for n in names}
    r['shell_gone'] = bool(shell['plain']) and shell['plain'] not in rows
    r['limit_shell_gone'] = bool(shell['limit']) and shell['limit'] not in rows
    program = box.number('plain.program')
    r['program_alive'] = program is not None and box.alive(program)
    r['status'] = box.run_record(runs['plain']).get('status')
    r['control_status'] = box.run_record(runs['control']).get('status')
    box.say('8 s after the commands ended their last line. No limit: shell gone %s, program alive %s, run is `%s`.'
            % (r['shell_gone'], r['program_alive'], r['status']))
    box.say('control (output to /dev/null): run is `%s`' % r['control_status'])

    def ended(name):
        return box.run_record(runs[name]).get('status') not in pc.OPEN
    if box.until(lambda: ended('limit'), PROGRAM + 30, 1):
        record = box.run_record(runs['limit'])
        r['limit_status'] = record.get('status')
        box.say('the run with `timeoutSec` %d ended as `%s` %s' % (LIMIT, r['limit_status'], record.get('error') or ''))
    else:
        box.say('the run with the limit had not ended after %d s' % (PROGRAM + 30))
    if box.until(lambda: ended('plain'), PROGRAM + 30, 1):
        record = box.run_record(runs['plain'])
        box.say('the run without a limit ended as `%s`, from %s to %s (not judged)'
                % (record.get('status'), record.get('startedAt'), record.get('finishedAt')))


if __name__ == '__main__':
    sys.exit(pc.main('27243', 'the command has exited, and the run stays open', PLAN, FOUND, scenario, judge))
