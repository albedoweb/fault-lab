"""The Puppetmaster checks of December 27 to 29: the reading that gives NO_RESULT for a missing record.

The verdict.json of these runs was made "by a script" from one line of a log; that script is not in the repository. The
`ran_*` functions are its rules as I reconstruct them from the stored files; the re-reading says for every run whether
they give the stored word. The other functions ask first for the lines that the word rests on. For the reports run again
on macOS the script is there (puppetmaster-1.58.0/macos-reports/verdict.py) and `report332` adds to it.

Each corrected function returns (word, reasons). No stored verdict is rewritten (see AUDIT-MISSING.md)."""
import importlib.util
import os
import re
import sys

_spec = importlib.util.spec_from_file_location('pm_macos_reports', os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '2026-12-28', 'puppetmaster-1.58.0', 'macos-reports', 'verdict.py'))
macos = importlib.util.module_from_spec(_spec)
_write, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # no __pycache__ among the run folders
_spec.loader.exec_module(macos)
sys.dont_write_bytecode = _write

ALIVE = re.compile(r'\| child +(?!gone|pid)\S|after the limit: ALIVE')  # a look that found the child


def ran_kill(line):
    return 'PASS' if 'command gone' in line else 'FAIL'


def ran_limit(child_state):
    return 'PASS' if child_state == 'gone' else 'FAIL'  # otherwise the state that `ps` gave


def ran_pause(v):
    good = v.get('exit') == 0 and (v.get('stored') or {}).get('task', ['complete']) == ['complete']
    return 'PASS' if good else 'FAIL'


def ran_338(v):
    return 'PASS' if v.get('starts') == 1 else 'FAIL'


def kill(before, line):
    """before: the line of the log in front of `line`."""
    if not before.startswith('killed worker:'):
        return 'NO_RESULT', ['no line that a worker was killed']
    if 'command gone' not in line and 'command ' not in line:
        return 'NO_RESULT', ['no line about the command']
    return ran_kill(line), [line.strip()]


def limit(line, child_state, series):
    """series: the lines of the logs that the same script wrote, in which the look has to have found a process once."""
    if child_state != 'gone':
        return 'FAIL', ['the child was found alive']
    if '(timeout)' not in line:
        return 'NO_RESULT', ['no record that the limit acted, so none that the child was started']
    ticks = re.search(r'lines after the job (?:ended )?(\d+), 2 s later +(\d+)', line)
    if ' python ' in line and ticks:
        a, b = map(int, ticks.groups())
        if a and a == b:
            return 'PASS', ['the child had written %d lines and wrote no more' % a]
        if not a:
            return 'NO_RESULT', ['no line that the child ever wrote']
    if not any(ALIVE.search(x) for x in series):
        return 'NO_RESULT', ['the look for the child is not shown to work: it found no process in any run of this series']
    return 'PASS', ['the child was not found; the same look found a live one in this series']


def pause(v, text):
    """text: the line(s) of the log that verdict.json quotes."""
    lack = []
    if not re.search(r'worker found: \d', text):
        lack.append('no worker was found to stop')
    if 'file before continue: done' not in text or v.get('command_ended_before_continue') is not True:
        lack.append('no record that the command ended while the job was stopped')
    stored = v.get('stored') or {}
    if v.get('exit') is None or not stored.get('job') or not stored.get('task'):
        lack.append('no exit code or no saved state')
    return ('NO_RESULT', lack) if lack else (ran_pause(v), ['exit %s, saved %s' % (v['exit'], stored['task'])])


def r338(v, out):
    """out: what the script printed for this run."""
    if '--- at the end:' not in out:
        return 'NO_RESULT', ['no record of the steps at the end']
    starts = len(re.findall('^start ', out.split('--- at the end:')[1], re.M))
    if starts != v.get('starts') or not starts:
        return 'NO_RESULT', ['the start lines do not say what verdict.json says']
    if v.get('stopped_s') and starts == 1:
        before = out.split('exit of run:')[0]
        if '--- before the job is continued:' not in before or 'end, exit 0' not in before:
            return 'NO_RESULT', ['no record of the step during the stop']
    return ran_338(v), ['started %d times' % starts]


def report332(out, status, why, cmd_pid):
    """verdict.py of the macOS reports, with "gone" only when the table of processes was printed and the command of
    the step (its pid in cmd.pid) is not in it. verdict.py takes the script's word "gone", which the script also
    prints when it never read the command's start time."""
    word, seen = macos.judge('332', out, status, why)
    if word != 'GOOD':
        return word, [str(seen)]
    if not cmd_pid.strip():
        return 'NO_RESULT', ['no pid of the command: it is not recorded that it ran']
    table = re.search(r'^ +PID +PPID +ELAPSED +COMMAND *\n((?: *\d+ .*\n)*)', out, re.M)
    if not table:
        return 'NO_RESULT', ['no table of processes was printed: no record of the look']
    if re.search(r'^ *%s ' % cmd_pid.strip(), table.group(1), re.M):
        return 'NO_RESULT', ['the word says gone and the table shows the command']
    return word, ['the table of the look does not hold pid %s' % cmd_pid.strip()]
