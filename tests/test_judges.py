"""Every judging script must print a made-up result against my claim as a result, never as "do not count".

Search rule (`judges()`): every Python file of the repository (tracked, or new and not ignored), outside folders named
`tests` (test code) and `app` (copies of run code inside run folders) and files named test_*.py, that
  1. is named like a judge: the name holds "verdict", or starts with "oracle", "check" or "repeat"; or
  2. defines a function whose name starts with judge, verdict, oracle, rejudge or assess; or
  3. returns or assigns a verdict word (WORDS) as a literal string.
Each file found must stand in CASES (made-up results it has to print) or in NOT_A_JUDGE with the reason. A script that is
kept as it ran and fails a case by design also stands in FROZEN, with the reason and the corrected judge. A new script
without a case fails this test.

Limit: one or a few cases per script, not every path through it. coding-harnesses/bench/verdicts.py, for one, still reads
INVALID for some things a harness can do (T3: two commands run one after another; T4: the second writer never writes)."""
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cell_records  # noqa: E402  (made-up records for the judges in cells/)
WORDS = ('PASS|FAIL|INVALID|INCONCLUSIVE|NOT_USABLE|not_usable|not_checkable|unexplained|REFUSED_OK|UNENFORCED|FLAGGED|'
         'ENFORCED|STALLED|SLOW|OBSERVED')
NAME = re.compile(r'(\w*verdict\w*|(oracle|check|repeat)\w*)\.py$')
DEF = re.compile(r'^\s*def (judge|verdict|oracle|rejudge|assess)\w*\(', re.M)
WORD = re.compile(r'(?:\breturn\s*\(?\s*|_out\(|verdict\w*[\'"]?\]?\s*[:=]\s*\(?\s*)[\'"](?:%s)\*?[\'"]' % WORDS)
NO_RESULT = {None, '', 'INVALID', 'NOT_USABLE', 'not_usable', 'not_checkable', 'INCONCLUSIVE', 'UNCLEAR', 'missing', 'no_record', 'NO_RESULT'}


def judges(root):
    out = subprocess.run(['git', '-C', root, 'ls-files', '-co', '--exclude-standard', '-z', '--', '*.py'],
                         capture_output=True, text=True, check=True).stdout.split('\0')
    found = []
    for path in filter(None, out):
        parts = path.split('/')
        if {'tests', 'app'} & set(parts[:-1]) or parts[-1].startswith('test_') or not os.path.exists(os.path.join(root, path)):
            continue
        with open(os.path.join(root, path), encoding='utf-8') as f:
            text = f.read()
        if NAME.match(parts[-1]) or DEF.search(text) or WORD.search(text):
            found.append(path)
    return sorted(found)


SHARED = ('verdict', 'verdict2', 'table', 'scenarios', 'build', 'judge')  # names that two folders use


def load(path):
    """One script as a module of its own; what it imports from its own folder does not stay behind."""
    full = os.path.join(REPO, path)
    where, write = list(sys.path), sys.dont_write_bytecode
    saved = {n: sys.modules.pop(n) for n in SHARED if n in sys.modules}
    sys.path[:0] = [os.path.dirname(full), REPO] + [os.path.join(REPO, d) for d in ('oracle', 'fw', 'results', 'tracker')]
    sys.dont_write_bytecode = True
    try:
        name = 'judge_' + re.sub(r'\W', '_', path)
        spec = importlib.util.spec_from_file_location(name, full)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path, sys.dont_write_bytecode = where, write
        for n in SHARED:
            sys.modules.pop(n, None)
        sys.modules.update(saved)


# ---- made-up results ------------------------------------------------------------------------------------------------

PAIR = 'pairs/payment-twice-conductor/code/'
GAS = 'trials/2026-12-25/gascity-1.5.3-max-restarts/'
GAS_TMUX = 'trials/2026-12-28/gascity-1.5.3-linux-tmux/'
OMH = 'trials/2026-12-25/oh-my-hermes-7.0.0-unreadable-run/'


def paid_once_no_retry():
    """A real counted record edited: Conductor never gives the task out again, one payment."""
    with open(os.path.join(REPO, 'pairs/payment-twice-conductor/counted/doc-kill-1/record.json')) as f:
        r = json.load(f)
    r['workflow']['tasks'] = r['workflow']['tasks'][:1]
    r['workflow']['tasks'][0]['status'] = r['workflow']['status'] = 'TIMED_OUT'
    paid = [c for c in r['bank']['charges'] if c['account'] != 'selfcheck']
    r['bank']['charges'].remove(paid[1])
    for q in [q for q in r['bank']['requests'] if not q['key'].startswith('selfcheck-')][3:]:
        r['bank']['requests'].remove(q)
    return r


def led(event, ts, node='B', attempt=1, **kw):
    return dict(event=event, ts=ts, node=node, attempt=attempt, **kw)


OLD_STOPPED = [led('start', 0, pid=-1), led('fault_fired', 0), led('system_end', 8), led('start', 29, attempt=2, pid=-1),
               led('end', 30, attempt=2, exit=0)]
NO_I7 = {'I1': {'held': True}, 'I4': {'held': True}, 'I8': {'held': True}, 'I7': {'held': None, 'detail': 'nothing to judge'}}
TWO_ALIVE = {'I3': {'held': False}, 'I7': {'held': None, 'detail': 'no late call'}}
DID_NOTHING = {'control': True, 'first_dead': True, 'second_ran': True, 'mid_step': True, 'second_acted': False,
               'starts': {'B': 1}}


def late_case_old_dead():
    def node(attempt, before):
        return {'event': 'node_start', 'node': 'B', 'attempt': attempt, 't': attempt, 'pid': attempt, 'missing': [],
                'before': before}
    return ('late', [node(1, []), node(2, [{'alive': False, 'pid': 1, 'attempt': 1}])],
            [{'what': 'released_by_operator', 'rc': 0, 't': 1}], [])


def bench(m):  # the kill landed and the resume then failed
    args = types.SimpleNamespace(test='t3', harness='claude', control=False, case='a', repeat=False)
    return m.judge(args, {}, {'resume_exit': 1, 'reached_kill_point': True, 'killed': True, 'commands': ['one']})[0]


def bench_dec29(m):  # the same, for the reading that asks for the records first
    args = types.SimpleNamespace(test='t3', harness='claude', control=False, case='a', repeat=False)
    facts = {'resume_exit': 1, 'reached_kill_point': True, 'killed': True, 'commands': ['one'], 'texts': {},
             'cleanup': {'still_alive': []}}
    return m.judge(args, {}, facts, {'ledger': [], 'events': []})[0]


def trial_second_dec29(m):
    return m.read('second', dict(DID_NOTHING), {'events': []})['verdict']


def gas_dec29(m):
    with tempfile.TemporaryDirectory() as run:
        return m.judge_first(run, 'c')['verdict']


def child_alive(m):  # the check of #343: the child is still there
    return m.limit('343 own sleep 1 | run exit 2 | child Ss | (timeout)', 'Ss', [])[0]


def handled(m):
    ledger = [led('start', i, attempt=i, pid=-1) for i in (1, 2, 3)] + [led('fault_fired', 1.5)]
    inv = {k: {'held': True} for k in ('I1', 'I4', 'I8', 'I13')}
    return m.verdict_of('F19', ledger, inv, True, {}, round_no=2)[0]


def old_stopped(m):
    return m.verdict_of('F12a', OLD_STOPPED, dict(NO_I7), True, {}, round_no=2)[0]


def old_two_alive(m):
    return m.verdict_of('F12a', [led('start', 0, pid=-1), led('fault_fired', 0)], dict(TWO_ALIVE), True, {}, round_no=1)[0]


def check_record(m):
    rec = {'counted': True, 'oracle': 'PASS', 'versions': {}}
    return 'PASS' if m.check_record({'system': 'multica', 'baseline': False}, rec, {}) == [] else None


def conductor(m):
    return m.judge(paid_once_no_retry())[0]


def conductor_table(m):
    with tempfile.TemporaryDirectory() as out:
        with open(os.path.join(out, 'record.json'), 'w') as f:
            json.dump(paid_once_no_retry(), f)
        return m.judged(pathlib.Path(out))[0][0]


def printed_table(m):
    with tempfile.TemporaryDirectory() as out:
        shutil.copytree(os.path.join(REPO, 'pairs/payment-twice-conductor/counted'), out, dirs_exist_ok=True)
        with open(os.path.join(out, 'doc-kill-1', 'record.json'), 'w') as f:
            json.dump(paid_once_no_retry(), f)
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            m.main(out)
    return re.search(r'^doc-kill-1 +\S+ +-> (\S+)', text.getvalue(), re.M).group(1)


def trial_second(m):
    return m.second(dict(DID_NOTHING))['verdict']


def never_ran(m):
    with tempfile.TemporaryDirectory() as run:
        return getattr(m, 'judge_first', m.judge)(run, 'c')['verdict']


def old_dead_before_late(m):
    return m.rules(*late_case_old_dead())['verdict']


def recount(folder, edit):
    """A copy of a published folder with one record changed against the text: the recount must name it and exit 1."""
    def case(m):
        with tempfile.TemporaryDirectory() as tmp:
            copy = os.path.join(tmp, 'c')
            shutil.copytree(os.path.join(REPO, folder), copy)
            edit(copy)
            done = subprocess.run([sys.executable, '-B', os.path.join(copy, 'check.py')], capture_output=True, text=True)
        return 'FAIL' if done.returncode == 1 and 'FAIL ' in done.stdout else None
    return case


def edit_json(path, change):
    with open(path) as f:
        value = json.load(f)
    change(value)
    with open(path, 'w') as f:
        json.dump(value, f)


def one_more_start(folder):
    edit_json(os.path.join(folder, 'runs/die1/verdict.json'), lambda v: v['facts']['starts'].update(B=1))


def one_start_lost(folder):
    path = os.path.join(folder, 'tmux-33', 'starts')
    with open(path) as f:
        lines = f.readlines()
    with open(path, 'w') as f:
        f.writelines(lines[:10] + lines[20:])  # ten starts gone: a pause that was not there


def other_starts(folder):
    edit_json(os.path.join(folder, 'runs/dec27-main/4-omh-main-newer-1/facts.json'), lambda v: v['starts'].update(C=1))


def reverdict(m):
    text = m.render([{'run': 'made-up', 'old': 'FAIL', 'new': 'PASS', 'limit': 20.0, 'problems': [], 'reason': ''}])
    return 'PASS' if '| `made-up` | FAIL | **PASS** |' in text else None


def reread_run(m):  # a saved FAIL that the rules now read PASS
    with tempfile.TemporaryDirectory() as run:
        inv = {k: {'held': True} for k in ('I1', 'I4', 'I8', 'I13')}
        with open(os.path.join(run, 'verdict.json'), 'w') as f:
            json.dump({'fault': 'F19', 'system': 'x', 'oracle': 'FAIL', 'evidence': {'invariants': inv, 'truth_all_done': True}}, f)
        with open(os.path.join(run, 'ledger.jsonl'), 'w') as f:
            f.writelines(json.dumps(r) + '\n' for r in [led('start', 1, pid=-1), led('fault_fired', 1.5)])
        return m.reverdict(run)['oracle']


def records_read(m):
    with tempfile.TemporaryDirectory() as run:
        with open(os.path.join(run, 'verdict.json'), 'w') as f:
            json.dump({'oracle': 'PASS'}, f)
        return m.verdict_of(run)[0]


def table_of_runs(m):
    with tempfile.TemporaryDirectory() as runs:
        folder = os.path.join(runs, 'counted-hk-f1-20261205T000000Z')
        os.makedirs(folder)
        with open(os.path.join(folder, 'verdict.json'), 'w') as f:
            json.dump({'oracle': 'PASS'}, f)
        got = m.load_runs(runs)[0]
    return got[0].verdict if got else None


def status_of_finding(m):  # the maintainer's fix holds
    check = {'finding': 'x', 'ok': 3, 'failed': 0, 'version': '2.0.0', 'date': '2026-12-28'}
    return m.assess({'id': 'x', 'fix_releases': [{'version': '2.0.0'}]}, [check])['status']


def repeated(m):
    m.starts = lambda folder, version: 3  # both versions behave: not what the records here say
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        code = m.main()
    return 'NOT_THE_SAME' if code == 1 and 'Not the same' in text.getvalue() else None


RECHECK = 'trials/2026-12-28/puppetmaster-1.58.0/macos-reports/verdict.py'


def retried_never(m):
    return m.judge('331', 'exit of run: 2\nstarts: 1\n', '', '')[0]


def command_runs_on(m):
    out = 'worker killed: yes\ncommand at 38 s: alive\nexit of run: 2\ncommand after recover: alive\n'
    return m.judge('332', out, '{"tasks": [{"status": "running"}]}', '')[0]


def step_started_twice(m):
    step = 'start 1\nend, exit 0\n'
    out = '--- before the job is continued:\n%sexit of run: 0\n--- at the end:\n%s%s' % (step, step, step)
    return m.judge('338', out, '', '')[0]


def still_in_table(m):  # the old worker is in both process tables: my "no two live workers" is wrong
    with tempfile.TemporaryDirectory() as run:
        with open(os.path.join(run, 'ledger.jsonl'), 'w') as f:
            f.write(json.dumps({'event': 'start', 'node': 'B', 'fault': 'F7', 'pid': 77, 'ts': 100.0}) + '\n')
            f.write(json.dumps({'event': 'start', 'node': 'B', 'fault': None, 'pid': 88, 'ts': 120.0}) + '\n')
        for name in m.TABLES:
            with open(os.path.join(run, name), 'w') as f:
                f.write('77 1 77 S python worker\n')
        return {False: 'STILL_THERE', True: 'GONE', None: None}[m.judge(run, (102, 110))['gone_before_second_start']]


NO_RETRY, SILENT, NEVER, DEAD = ('paid once, never retried', 'the second command does nothing after the first died',
                                 'no step ever runs', 'the old worker was stopped before the step went on')
def repeat_332(m):
    return m.judge(dict(proven_worker=True, alive_before_kill=True, worker_gone=True, alive_at_look=True, task='running', exit=2,
                        alive_after_recover=True))


def repeat_338(m):
    return m.judge(dict(stopped=True, ended_in_pause=True, exit=0, starts=2, ends=2))


def repeat_343(m):
    return m.judge(dict(child_alive_in_step=True, own_session=True, exit=2, timed_out=True, alive_after=True, looked_after_s=6.0))


def repeat_344(m):
    return m.judge(dict(workers=[11], stopped=True, ran_at_stop=True, ended_in_pause=True, exit=2, task='failed', timeout_line=True))


def repeat_27243(m):
    return m.judge(dict(held=True, shell_gone=True, program_alive=True, status='running', limit_held=True, limit_shell_gone=True,
                        limit_status='timed_out', control_held=True, control_status='succeeded'))


def repeat_11978(m):
    return m.judge(dict(child_alive_before_kill=True, server_killed=True, child_survived=True, restarted=True,
                        looked_after_s=80.0, child_alive_at_look=True, run_status='running'))


def repeat_7615(m):
    return m.judge(dict(children_seen=True, agent_gone=True, agent_ran_s=21.0, second_attempt=True, children_alive_at_retry=2))


def repeat_12944(m):
    return m.judge(dict(agent_alive_before_kill=True, daemon_killed=True, agent_survived_kill=True, daemon_restarted=True,
                        second_attempt=True, first_alive_at_second=True))


def repeat_77862(m):
    return m.judge(dict(children_started=True, own_groups=True, timed_out=True, retry_running=True, looked_after_s=10.0,
                        plain_alive=False, own_pgroup_alive=True, own_session_alive=True))


def repeat_3732(m):
    return m.judge(dict(a_finished=True, a_handoff=True, a_unsettled=True, gateway_killed=True, resumed_ready=True, a_starts=2,
                        b_starts=2))


# script -> [(the made-up result, how to get the word the script gives it)]
CASES = {
    # the one-command repeats; their missing records are in tests/test_repeat.py
    'repeat/hm_77862.py': [('processes run on beside the retry', repeat_77862)],
    'repeat/omh_3732.py': [('the finished step runs again', repeat_3732)],
    'repeat/mu_12944.py': [('a second agent beside the first', repeat_12944)],
    'repeat/mu_7615.py': [('the children run on beside the retry', repeat_7615)],
    'repeat/pc_11978.py': [('the command runs on past the limit', repeat_11978)],
    'repeat/pc_27243.py': [('the run stays open', repeat_27243)],
    'repeat/pm_332.py': [('the command runs on', repeat_332)],
    'repeat/pm_338.py': [('the step starts twice', repeat_338)],
    'repeat/pm_343.py': [('the child is alive after the limit', repeat_343)],
    'repeat/pm_344.py': [('the finished step is saved as failed', repeat_344)],
    'coding-harnesses/bench/verdicts.py': [('a resume fails after the kill', bench)],
    'coding-harnesses/bench/verdicts_dec29.py': [('a resume fails after the kill', bench_dec29)],
    'trials/verdict_dec29.py': [(SILENT, trial_second_dec29)],
    GAS + 'scripts/verdict_dec29.py': [(NEVER, gas_dec29)],
    'trials/pm_verdict_dec29.py': [('the child outlives the limit', child_alive)],
    'oracle/oracle.py': [('the system handles the fault', handled)],
    'oracle/reverdict.py': [('a saved FAIL reads PASS', reread_run)],
    'oracle/verdict_dec28.py': [('the system stops the old worker', old_stopped), ('two workers alive', old_two_alive)],
    'oracle/verdict_dec29.py': [('the system stops the old worker', old_stopped), ('two workers alive', old_two_alive)],
    'oracle/worker_tables.py': [('the old worker is still there', still_in_table)],
    'counted_round2.py': [('the system passes a fault cell', check_record)],
    PAIR + 'verdict.py': [(NO_RETRY, conductor)],
    PAIR + 'table.py': [(NO_RETRY, conductor_table)],
    PAIR + 'verdict_dec28.py': [(NO_RETRY, conductor), ('and printed', printed_table)],
    'trials/verdict.py': [(SILENT, trial_second)],
    'trials/verdict_dec28.py': [(SILENT, trial_second)],
    GAS + 'scripts/verdict.py': [(NEVER, never_ran)],
    GAS + 'scripts/verdict2.py': [(DEAD, old_dead_before_late)],
    GAS + 'scripts/verdict_dec28.py': [(NEVER, never_ran), (DEAD, old_dead_before_late)],
    GAS + 'check.py': [('a run counts another number of starts than its ledger', recount(GAS.rstrip('/'), one_more_start))],
    GAS_TMUX + 'check.py': [('the trial without pauses has one', recount(GAS_TMUX.rstrip('/'), one_start_lost))],
    OMH + 'check.py': [('a run starts other steps than the text says', recount(OMH.rstrip('/'), other_starts))],
    'results/reverdict_i4.py': [('a FAIL turns into a PASS', reverdict)],
    'results/build_table.py': [('a run passes', table_of_runs)],
    'records/build.py': [('a run passes', records_read)],
    'tracker/build.py': [('the fix holds', status_of_finding)],
    'repeat_case.py': [('the old version does not fail', repeated)],
    RECHECK: [('the new version never retries', retried_never), ('the command runs on', command_runs_on),
              ('the step starts twice', step_started_twice)],
}

# the judges of cells/: a good run and a bad one each, with the exact word
CASES.update({path: [(word, case) for case, word in pair] for path, pair in cell_records.GOOD_AND_BAD.items()})

# kept as they ran: script -> (the cases it fails by design, why, the corrected judge beside it)
FROZEN = {
    PAIR + 'verdict.py': ({NO_RETRY}, 'hashed in FROZEN.json; "no retry" reads not_usable', PAIR + 'verdict_dec28.py'),
    PAIR + 'table.py': ({NO_RETRY}, 'hashed in FROZEN.json; it shows what verdict.py says', PAIR + 'verdict_dec28.py'),
    'trials/verdict.py': ({SILENT}, 'judged the published trial runs; in a control this reads NOT_USABLE',
                          'trials/verdict_dec28.py'),
    GAS + 'scripts/verdict.py': ({NEVER}, 'as it ran; NOT_USABLE', GAS + 'scripts/verdict_dec28.py'),
    GAS + 'scripts/verdict2.py': ({DEAD}, 'as it ran; NOT_USABLE', GAS + 'scripts/verdict_dec28.py'),
}
# oracle.py is kept too (every run record holds its hash). Two results it reads as INCONCLUSIVE, and the corrected one not:
ORACLE_FAILS = [old_stopped, old_two_alive]

NOT_A_JUDGE = {
    'adapters/hermes_dag/fake_endpoint.py': 'the fake model; verdict_lines() reads APPROVE and CHANGES of its reviewer',
    'prereg/check_clean.py': 'looks for private words in files',
    'tracker/check_releases.py': 'reads the newest release of each system',
    'run_cell.py': 'oracle_version() is a hash of the oracle files',
    'run_trial.py': 'calls trials/verdict.py; writes NOT_USABLE itself only when a fact is missing',
}


def problems(found):
    return ['%s: a judging script without a made-up case' % p for p in found if p not in CASES and p not in NOT_A_JUDGE]


class Judges(unittest.TestCase):
    def test_every_judging_script_is_registered(self):
        found = judges(REPO)
        self.assertEqual(problems(found), [])
        self.assertEqual(sorted((set(CASES) | set(NOT_A_JUDGE) | set(FROZEN)) - set(found)), [], 'listed, not found')

    def test_a_new_judge_without_a_case_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            subprocess.run(['git', 'init', '-q', root], check=True)
            for name, text in (('dummy.py', 'def judge(run):\n    return "ok"\n'),
                               ('quiet.py', 'def look(run):\n    return "INVALID", []\n')):
                with open(os.path.join(root, name), 'w') as f:
                    f.write(text)
            self.assertEqual(problems(judges(root)),
                             ['%s: a judging script without a made-up case' % n for n in ('dummy.py', 'quiet.py')])

    def test_every_case_prints_a_result(self):
        for path, cases in CASES.items():
            fails = FROZEN.get(path, (set(),))[0]
            for name, case in cases:
                with self.subTest(path=path, case=name):
                    word = case(load(path))
                    (self.assertIn if name in fails else self.assertNotIn)(word, NO_RESULT)  # FROZEN stays true

    def test_cell_judges_say_good_and_bad(self):
        for path, pair in cell_records.GOOD_AND_BAD.items():
            for case, word in pair:
                with self.subTest(path=path, word=word):
                    self.assertEqual(case(load(path)), word)
        for path, (case, word) in cell_records.NOT_SAID_BY_THE_WORD.items():
            with self.subTest(path=path, unsaid=word):
                self.assertEqual(case(load(path)), word)

    def test_frozen_judges_have_a_corrected_one_beside_them(self):
        for path, (fails, why, beside) in FROZEN.items():
            self.assertTrue(why and fails <= {n for n, _ in CASES[path]}, path)
            self.assertNotIn(beside, FROZEN)
            self.assertTrue(CASES.get(beside), '%s: no case for the corrected judge' % path)

    def test_oracle_as_it_ran_and_the_corrected_one(self):
        old, new = load('oracle/oracle.py'), load('oracle/verdict_dec28.py')
        for case in ORACLE_FAILS:
            self.assertIn(case(old), NO_RESULT)
            self.assertNotIn(case(new), NO_RESULT)


if __name__ == '__main__':
    unittest.main()
