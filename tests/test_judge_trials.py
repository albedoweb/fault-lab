"""The judges of the trial runs: a missing record must give "no result", never a pass. Made-up records only.

`FAULT_LAB_JUDGE=old python3 -m unittest tests.test_judge_trials` runs the same cases on the judges as they ran. The
judge of the Puppetmaster checks of December 27 to 29 is not in the repository; "as it ran" there is its reading as
trials/pm_verdict_dec29.py reconstructs it (`ran_*`)."""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
TRIALS = os.path.join(ROOT, 'trials')
GAS = os.path.join(TRIALS, '2026-12-25', 'gascity-1.5.3-max-restarts')
OLD = os.environ.get('FAULT_LAB_JUDGE') == 'old'
NO = ('NO_RESULT', 'NOT_USABLE', 'INVALID', 'UNCLEAR')


SHARED = ('verdict', 'verdict2', 'verdict_dec28')  # names that two folders use


def load(name, path):
    """A module of its own: what it imports from its folder does not stay behind, and nothing is written there."""
    where, write = list(sys.path), sys.dont_write_bytecode
    saved = {n: sys.modules.pop(n) for n in SHARED if n in sys.modules}
    sys.path.insert(0, os.path.dirname(path))
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path, sys.dont_write_bytecode = where, write
        for n in SHARED:
            sys.modules.pop(n, None)
        sys.modules.update(saved)


trial_old = load('t_old', os.path.join(TRIALS, 'verdict_dec28.py'))
trial_new = load('t_new', os.path.join(TRIALS, 'verdict_dec29.py'))
gas_old = load('g_old', os.path.join(GAS, 'scripts', 'verdict_dec28.py'))
gas_new = load('g_new', os.path.join(GAS, 'scripts', 'verdict_dec29.py'))
pm = load('pm_new', os.path.join(TRIALS, 'pm_verdict_dec29.py'))

ONE = {'A': 1, 'B': 1, 'C': 1, 'D': 1}
EVENTS = [{'event': 'x'}]


def made(base, **more):
    f = dict(base, **more)
    return {k: v for k, v in f.items() if v is not Ellipsis}  # Ellipsis: the line is missing


def trial(test, facts, events=EVENTS):
    if OLD:
        try:
            return getattr(trial_old, test)(facts)['verdict']
        except KeyError:
            return 'NOT_USABLE'
    return trial_new.read(test, facts, {'events': events})['verdict']


PIPE = dict(mode='none', starts=ONE, exit_ts=10.0, done_ts=11.0, watched_until=40.0, writes=1, output_ok=True,
            ended_badly=None, descriptors=None, helper_alive_after_exit=False)
FREEZE = dict(control=False, mid_step=True, froze=True, required_stopped=True, lease_lapsed=True, starts=ONE, killed=[],
              failures=[], all_done=True)
SECOND = dict(control=False, mid_step=True, second_ran=True, first_alive=True, second_refused=True, starts=ONE,
              claims=['done'], all_done=True)


class Trials(unittest.TestCase):
    def test_pipe(self):
        self.assertEqual(trial('pipe', made(PIPE)), 'PASS')
        for more in ({'writes': 0}, {'writes': ...}, {'ended_badly': ...}, {'starts': {'B': 1}}):
            self.assertIn(trial('pipe', made(PIPE, **more)), NO, more)
        self.assertEqual(trial('pipe', made(PIPE, writes=2)), 'FAIL')

    def test_freeze(self):
        self.assertEqual(trial('freeze', made(FREEZE)), 'PASS')
        for more in ({'failures': ...}, {'killed': ...}, {'starts': {'B': 1}}, {'all_done': ...}):
            self.assertIn(trial('freeze', made(FREEZE, **more)), NO, more)
        for events in ([], None):
            self.assertIn(trial('freeze', made(FREEZE), events), NO)
        self.assertEqual(trial('freeze', made(FREEZE, starts=dict(ONE, B=2), killed=...)), 'FAIL')

    def test_second(self):
        self.assertEqual(trial('second', made(SECOND)), 'PASS')
        for more in ({'claims': []}, {'claims': ...}, {'starts': {'B': 1}}, {'all_done': ...}):
            self.assertIn(trial('second', made(SECOND, **more)), NO, more)
        self.assertEqual(trial('second', made(SECOND, completed=ONE)), 'PASS')
        self.assertIn(trial('second', made(SECOND, completed=dict.fromkeys(ONE, 0)), []), NO)
        control = made(SECOND, control=True, first_alive=False, first_dead=True, second_acted=None)
        self.assertIn(trial('second', control), NO)
        self.assertEqual(trial('second', dict(control, second_acted=False)), 'FAIL')


def N(event, t, node=None, **kw):
    r = dict(event=event, t=t, pid=1, **kw)
    if node:
        r['node'] = node
    return r


def gas_run(case, ledger=(), actors=(), **files):
    """A made-up run folder of Gas City, judged; files: name -> value, Ellipsis for a missing file."""
    led = [N('worker_start', 0)]
    for i, n in enumerate('ABCD'):
        led += [N('node_start', i, n, attempt=1, missing=[], before=[], bead=n), N('node_end', i, n, attempt=1),
                N('effect', i, n), N('close', i, n, attempt=1, rc=0, bead=n)]
    content = {'ledger.jsonl': led + list(ledger),
               'actors.jsonl': [{'what': 'workflow_closed', 'outcome': ['pass'], 't': 9}] + list(actors),
               'beads.json': [{'id': n, 'status': 'closed', 'metadata': {'gc.outcome': 'pass'}} for n in 'ABCD']}
    content.update({k.replace('__', '.'): v for k, v in files.items()})
    with tempfile.TemporaryDirectory() as run:
        for name, value in content.items():
            if value is Ellipsis:
                continue
            with open(os.path.join(run, name), 'w') as f:
                f.write(''.join(json.dumps(r) + '\n' for r in value) if name.endswith('.jsonl') else json.dumps(value))
        judge = gas_old if OLD else gas_new
        read = judge.judge_first if case in ('a', 'e', 'base') else judge.judge
        return read(run, case)['verdict']


class GasCity(unittest.TestCase):
    def test_no_bead_store_means_no_pass(self):
        self.assertEqual(gas_run('die_ctl'), 'PASS')
        for beads in (..., [], [{'id': 'A', 'status': 'closed'}]):
            self.assertIn(gas_run('die_ctl', beads__json=beads), NO, beads)

    def test_children_never_looked_at_are_not_gone(self):
        child = [N('child', 1, child='samegroup', node='B')]
        second = [N('node_start', 8, 'B', attempt=2, missing=[], before=[], bead='B')]
        look = [{'what': 'samegroup', 'alive': False}]
        self.assertEqual(gas_run('a', child + second, children_at_end__json=look), 'PASS')
        for more in ({}, {'children_at_end__json': []}):
            self.assertIn(gas_run('a', child + second, **more), NO)

    def test_an_answer_that_was_never_read_back(self):
        again = [N('close', 5, 'B', attempt=1, rc=0, bead='B', resend=True)]
        after = [N('bead_after_resend', 6, 'B', bead_now={'status': 'closed', 'metadata': {'gc.outcome': 'pass'}})]
        self.assertEqual(gas_run('resend_later', again + after), 'PASS')
        self.assertIn(gas_run('resend_later', again), NO)


# ---- the Puppetmaster checks ----------------------------------------------------------------------------------------

def py_line(a, b, child='gone'):
    return '343 own python 1 | run exit 2 | lines after the job %d, %d s later %d | child %s | (timeout)' % (a, 2, b, child)


def sleep_line(child='gone', end='(timeout)'):
    return '343 own sleep 1 | run exit 2 | lines after the job 0, 2 s later 0 | child %s | %s' % (child, end)


def limit(line, series):
    state = 'gone' if '| child gone' in line or 'limit: gone' in line else 'alive'
    return pm.ran_limit(state) if OLD else pm.limit(line, state, series)[0]


def kill(before, line):
    return pm.ran_kill(line) if OLD else pm.kill(before, line)[0]


PAUSE = {'exit': 0, 'stored': {'job': ['complete'], 'task': ['complete']}, 'command_ended_before_continue': True}


def pause(v, text):
    return pm.ran_pause(v) if OLD else pm.pause(v, text)[0]


def stop338(starts, out, stopped=25):
    v = {'starts': starts, 'stopped_s': stopped}
    return pm.ran_338(v) if OLD else pm.r338(v, out)[0]


def macos332(out, cmd_pid):
    status = '{"tasks": [{"status": "failed"}]}'
    if OLD:
        return pm.macos.judge('332', out, status, '')[0]
    return pm.report332(out, status, '', cmd_pid)[0]


class Puppetmaster(unittest.TestCase):
    def test_a_child_that_nothing_shows_to_be_gone(self):
        alive = [sleep_line('Ss')]
        self.assertEqual(limit(sleep_line(), alive), 'PASS')
        self.assertIn(limit(sleep_line(), [sleep_line()]), NO)  # the look never saw a live process in this series
        self.assertIn(limit(sleep_line(end=''), alive), NO)  # the limit did not act: was the child ever started?
        self.assertEqual(limit(py_line(16, 16), []), 'PASS')  # it had written and stopped writing
        self.assertIn(limit(py_line(0, 0), []), NO)
        self.assertEqual(limit(sleep_line('Ss'), []), 'FAIL')

    def test_no_line_that_a_worker_was_killed(self):
        self.assertEqual(kill('killed worker: python -c x', '  command gone after 0.04 s'), 'PASS')
        self.assertIn(kill('', '  command gone after 0.04 s'), NO)

    def test_no_worker_to_stop(self):
        text = '344 1 | worker found: 7 | file before continue: done | exit 0 |'
        self.assertEqual(pause(PAUSE, text), 'PASS')
        self.assertIn(pause(PAUSE, text.replace(' 7 ', ' NO ')), NO)
        self.assertIn(pause(dict(PAUSE, stored={}), text), NO)

    def test_the_stop_that_did_not_happen(self):
        out = '--- before the job is continued:\nstart 1\nend, exit 0\nexit of run: 0\n--- at the end:\nstart 1\nend, exit 0\n'
        self.assertEqual(stop338(1, out), 'PASS')
        self.assertIn(stop338(1, '--- at the end:\nstart 1\nend, exit 0\n'), NO)
        self.assertIn(stop338(1, ''), NO)

    def test_332_gone_needs_a_look_that_ran(self):
        head = 'worker killed: yes\ncommand at 38 s: gone\n'
        tail = 'exit of run: 2\ncommand after recover: gone\n'
        table = '  PID  PPID ELAPSED COMMAND\n'
        self.assertEqual(macos332(head + table + tail, '97148'), 'GOOD')
        self.assertIn(macos332(head + tail, '97148'), NO)
        self.assertIn(macos332(head + table + tail, ''), NO)


if __name__ == '__main__':
    unittest.main()
