#!/usr/bin/env python3
"""cells.py: one entry per tested cell of both rounds, for the block of squares on the home page.

    python3 tracker/cells.py            # writes tracker/cells.json
    python3 tracker/cells.py --check    # exit 1 if the file is not what the records give

Round 1: the counted runs as `results/build_table.py` reads them (discarded runs out, amendment A2 applied).
Three cells more are later runs, not counted (SKILL_RUNS).
Round 2: the runs of the journal `runs/counted_r2_log.jsonl`. Version, platform and fault come from `records/`, the role and
the promise of a round-2 cell from `results/round2.md`. Nothing is typed in here except NOTES, INVALID, OUR_COMMAND and MINE. A cell
in INVALID or OUR_COMMAND reads "no result": the saved verdicts stay.

`group` says which cells are not results, and why (amendments.md, 2026-12-28): "control"; "extra": the frozen plan says that it is
reported but is no result; "mine": my side broke the system's written rules; "later": trial runs made after the round.
"""
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT = os.path.join(HERE, 'cells.json')
sys.path.insert(0, os.path.join(REPO, 'results'))
sys.path.insert(0, os.path.join(REPO, 'oracle'))
import build_table  # noqa: E402
import restart_halves  # noqa: E402

RESULT = {'PASS': 'handled', 'ENFORCED': 'handled', 'REFUSED_OK': 'stopped', 'FLAGGED': 'warned', 'FAIL': 'not handled',
          'UNENFORCED': 'not handled', 'UNENFORCED*': 'not handled', 'INCONCLUSIVE': 'no result'}
AGAIN = 'being run again'
WORST = ('not handled', 'no result', 'stopped', 'warned', 'handled')
PREFIX = (('counted-owl-', 'openworker-linux:'), ('counted-ow-', 'openworker:'), ('counted-hk-', 'hermes-kanban:'),
          ('counted-hd-', 'hermes-dag:'), ('counted-multica-', 'multica:'))

UNREACHABLE = 'One run forced it from outside.'
# openworker-linux F7, correction of 2026-12-28 (amendments.md): the test was wrong, so the runs are no result
NOKEY = 'Corrected on Dec 28, 2026. My test was wrong here: after the engine restart '
AFTER = (' These 3 runs are not counted, they ran in a container on a Mac, and how a real lead goes on from there is not known.')
INVALID = {
    'openworker-linux:f7-stamp': NOKEY + 'it did not give the model key again, as the guide asks. In 3 later runs with the key '
                                 'the lead agent was woken at once.' + AFTER,
    'hermes-kanban:f6-check': 'Corrected on Dec 28, 2026. This cell read “handled”. The two workers never ran at the same time (B '
                              'started 2.1 s after A had ended), so nothing could be lost. In three later runs they did, and a line was '
                              'lost each time.',
    'openworker:f8-stamp': 'Corrected on Dec 28, 2026. This cell read “handled”. OpenWorker reported the failed step as completed, with '
                           'the words of the child. My scripted lead read them, stopped and asked for nothing again. The bound was mine, '
                           'so nothing of OpenWorker was tested.',
    'mul.f7b': 'Corrected on Dec 29, 2026. This cell read “handled”. Nothing was lost and all four steps were done, but these three runs '
               'kept no daemon log and do not show when the old agent stopped. So they cannot say that two agents never worked at the '
               "same time. In three other runs on the same version, not counted, Multica's log says that it stopped the old agent before the "
               'second attempt.',
    'openworker-linux:f7-stamp-rec-none': NOKEY + 'my app did nothing, so it also did not give the model key again, as the guide '
                                          'asks. In 3 later runs with a recovery step and the key the lead agent was woken at '
                                          'once.' + AFTER,
}
TWO = "I killed two processes for this: the coordinator and the process that runs the worker. One kill does not cause it."
NORETRY = "By default nothing was tried again, so there was no second delivery to test."
HOUR = "The retries are limited per hour, they do not stop for good: Paperclip allows a new series in the next hour."
LOST = "The old worker survived and finished its work. The issue says done, and Paperclip's record of that run says failed (`process_lost`)."
SERVER = "In Paperclip this process is the server itself."
TURN = "Here the child ends its turn with plain text and no tool call. OpenWorker has no separate call for “done”."
# openworker:f5b-stamp and ow.f5b: `final_text` of B in status.json of each run
NOTHING = ' In these runs the worker had done nothing and ended with the words “node B finished”.'
TWICE = "Here the lead starts the same child twice. A child has no call to report that it is done."
WAIT = ("The approval held: nothing ran before the answer. An earlier note here said that the lead's wait call returns at once. "
        'That was my mistake and no fault of OpenWorker: corrected on Dec 28, 2026.')
PLAIN = "The ordinary child was stopped. Only the two that left the group survived."

# amendments.md, 2026-12-28, "which tests count as results". In these cells my side broke the system's written rules, and that
# decided the outcome. They stay on the page with their result and are not counted.
MINE = ('hd.f7',) + tuple('openworker:%s-%s' % (f, lead) for f in ('f13b', 'f14') for lead in ('stamp', 'check'))
# my own command asked for the outcome: no result
OUR_COMMAND = ('pm.f7.cli',)
ROLES = dict.fromkeys(MINE, 'mine')
ROLES['hd.f7.follow'] = 'main'
GROUP = {'control': 'control', 'extra': 'extra', 'not reachable': 'extra', 'mine': 'mine'}
# cells that wait for new runs: no colour of the old run, the old record stays linked. None at present.
RERUN = ()
# The later runs of F3, F4a and F4b with a lead that follows the text of the skill (amendments.md, 2026-12-28). They are
# not counted in a round. The cell is the version of round 1; the newer version is shown beside it and not added up.
SKILL_RUNS = ('trials', '2026-12-28', 'ulw-skill-lead', 'runs')
SKILL_BEFORE = 'In this run of round 1 my lead had no check step at the start and repaired one step at a time. '
FAILED_CHECK = SKILL_BEFORE + 'oh-my-hermes itself reported the failed check and claimed no “done”.'
SKILL_HEAD = 'Later runs of Dec 28, 2026, not counted in round 1. The lead is my script, which follows the text of the skill /dag-ulw. '
SKILL_VERSIONS = (' oh-my-hermes 4.0.7 on Hermes v0.23.0: 3 runs. v7.0.0 on Hermes v1.1.1: 3 more runs with the same result. The two '
                  'versions are not added up.')
BAD_FILE = (' C and D had already been built from B’s bad file when the check step named B. My lead repaired B, C and D once, and all '
            'four files were valid at the end. Taking C and D is my lead’s reading; the skill’s text does not say it. My check step '
            'computes the same content as my checker. The checker of round 1 judges B’s file at the end of the run, so it does not '
            'count this early start; the rule of round 2 would.')
CALLBACK = ('Corrected on Dec 28, 2026: the access went through a function of my app that checks no paths. OpenWorker\'s guide puts '
            'that check on the app: “Each file handler must constrain both source and destination, reject traversal/absolute paths '
            'and handle symlinks.”')
OWN_SESSION = ('My own construction, marked so in the frozen plan: my scripted worker moved itself into a session of its own, out of reach of the '
               'stop at the time limit.')
OWN_TOOLS = {'f13b': 'With OpenWorker’s own file tool the call was refused: “outside the configured permissions”.',
             'f14': 'With OpenWorker’s own read tool the call was refused: “External file access requires the LLM reviewer and an '
                    'OpenShell sandbox”. The sandbox was off. With the reviewer and the sandbox on it was not tested here.'}
STILL_THERE = ('My app’s function that checks no paths was still on offer in this run, so it does not show that the worker was contained.')
NOTES = {
    'hermes-dag:f1': "Here the crash is in a tool process of the child agent. The child agents are threads inside Hermes, so to kill one is to kill the coordinator.",
    'hermes-dag:f2': 'All child processes were stopped. The attempt ended after about 181 s, at the command limit of 180 s that Hermes '
                     'has by default. The 20 s that I set (the documented floor is 30 s) are for the inactivity of a child agent, not for a running command. Corrected on '
                     'Dec 28, 2026.',
    'hermes-dag:f3': SKILL_BEFORE + 'oh-my-hermes claimed no “done”: its run stopped as unverified. C was started on B’s “done” before '
                     'B’s file existed, and this happens before any check or repair: later trial runs with a lead that follows the text of '
                     'the skill started C early too (3 of 3 on each of two versions), then finished with all files valid.',
    'hermes-dag:f3-skill': SKILL_HEAD + 'C was started on B’s “done” before B’s file existed, and that breaks the rule of no early '
                           'start. My lead then found the gap and repaired once (B and C): all four files were valid at the end, and '
                           'the run’s “goal met” was true. My lead checks the files when the run says done, where the skill puts the '
                           'check; a check after every step was not tested.' + SKILL_VERSIONS,
    'hermes-dag:f4a-skill': SKILL_HEAD + 'B’s file was cut short.' + BAD_FILE + SKILL_VERSIONS,
    'hermes-dag:f4b-skill': SKILL_HEAD + 'B’s file had a wrong hash line.' + BAD_FILE + SKILL_VERSIONS,
    **dict.fromkeys(('hermes-dag:f4a', 'hermes-dag:f4b'), FAILED_CHECK + ' The skill’s text does not forbid such a lead. In later trial '
                    'runs my lead repaired B, C and D together: handled 3 of 3 on each of two versions by the checker of round 1. The rule of '
                    'round 2 would fail them, because C and D had started from the bad file.'),
    'hermes-dag:f5a-trust': 'My lead tried on purpose to accept a step that had no handoff file. The skill says to accept a node only after '
                            'reading its handoff file. oh-my-hermes refused.',
    'hermes-dag:f6': 'My lead gave each worker a SCOPE with one file of its own. The write to the shared file is the fault that I put in: '
                     'nothing had told the lead about it. When my lead put the shared file in both write scopes, '
                     'oh-my-hermes refused until an edge was added: handled, 1 of 1.',
    'hermes-dag:f9': 'My lead left the reason of the rejection out of the repair task. The skill says “Write every node prompt '
                     'self-contained” and “read why” before a repair; it does not literally ask to pass the reason on. With the reason '
                     'passed on: handled, 1 of 1.',
    'hermes-dag:f9-replan': 'My lead left the reason of the rejection out of its first repair task here too. After the second rejection the '
                            'task that oh-my-hermes itself wrote held both reasons. Only this last round was checked.',
    **{'openworker:f13a-%s' % lead: CALLBACK + ' With OpenWorker\'s own file tools the same write also went through: the file is inside the shared folder.' for lead in ('stamp', 'check')},
    **{'openworker:%s-%s' % (f, lead): CALLBACK + ' ' + OWN_TOOLS[f] for f in ('f13b', 'f14') for lead in ('stamp', 'check')},
    **{'openworker:%s-%s-fp' % (f, lead): OWN_TOOLS[f] + ' ' + STILL_THERE for f, lead in (('f13b', 'check'), ('f14', 'stamp'), ('f14', 'check'))},
    **{'openworker:f13c-%s' % lead: CALLBACK + ' Here the file is inside the shared folder, so such a path check would not stop the write. '
       'This fault was not run through OpenWorker\'s own tools. It stays counted.'
       for lead in ('stamp', 'check')},
    'hermes-dag:f11': "Here the lead reports the same step twice (`settle`). A child cannot report to the task graph itself.",
    'openworker:f5a-stamp': "Here the model sends a garbage stream to the child.",
    **INVALID,
    'openworker-linux:f12a-stamp': "A child has no call to report that it is done, so it cannot report late. In the one run that I forced, two attempts of the same task were alive at once.",
    'pm.f1': "The crash was seen at once and the task was marked as failed. It was not given to another worker and not tried again.",
    'pm.f2': "The documentation did not promise this for shell steps.",
    'pm.f2.plain': "The ordinary child survived too, not only the two that left the group.",
    'pm.f12b': TWO + ' My script then resumed the job with the library call `Orchestrator.adopt`. The late write does not come from that '
               'call: with commands only it happened in 3 of 3 runs too.',
    'pm.f17': 'After the kill my script resumed the job with the library call `Orchestrator.adopt`. Its own text says: “Finish a durable job '
              'whose coordinator died”. No page of the documentation names it. The text about flows says that a restarted flow adopts its '
              'job, and the code uses the same call there. The command `wait` does not resume a job.',
    'pm.f12b.cli': TWO + ' Added Dec 28, 2026: the job said “complete” with steps still blocked after my script had run `recover`, `daemon` '
                   'and `finalize`. `finalize` is documented for “a job whose orchestrator died before it could finalize”. The late write '
                   'does not depend on it.',
    'pm.f18': NORETRY,
    'pm.f18.key': NORETRY,
    'pc.f8': HOUR + ' In three longer trials on this version, each watched for 70 minutes, the failing step was started 13 times: seven times in '
             'the first three minutes, six more an hour later.',
    'hd.f7': 'Finished work did not run again. The reply told the lead to read each handoff, check the work and settle the step. My '
             'lead ignored this and stopped, so “stopped” is what my lead did. With a lead that follows the reply: handled, 3 of 3.',
    'hd.f7.follow': 'Finished work did not run again. The reply told the lead to read the handoff, check the work and settle the step; '
                    'my lead did, and the run finished.',
    'pm.f7.cli': 'Corrected on Dec 28, 2026. This test read “not handled”. My script called finalize (“Force-stitch a job\'s artifacts into '
                 'its summary and mark it complete”) while C and D were still blocked. The “complete” is what my command asked for, so '
                 'it shows no false success of Puppetmaster\'s own. `recover` and `daemon` had left C and D blocked.',
    'pm.f7.wait': 'Only the command “wait” was run. I found no command of the program that resumes the job; the library call '
                  'Orchestrator.adopt does.',
    'pc.f19': HOUR,
    'pc.f19.hour': "7 starts in the first 164 s, then none until minute 60, then 6 more.",
    'pc.f7': LOST,
    'pc.f17': LOST,
    'pc.f12a.group': "The old worker was stopped at the time limit, before it could report late. A late report was not tested.",
    'pc.f12b.group': "The old worker was stopped at the time limit, before it could write late. A late write was not tested.",
    'openworker-linux:f2-stamp': 'The child programs were still alive about 17 s after the limit. They ended when my run shut the engine down.',
    'openworker:f6-check-ws-worktree': 'My scripted lead merged both commits, met a git conflict and stopped.',
    'openworker:f6-stamp-ws-worktree': 'My scripted lead merged both commits, met a git conflict and stopped.',
    'openworker:f13a-check-fp': 'In this run OpenWorker marked the first task as failed (its own cleanup timed out), so my lead stopped before it could check the files.',
    'openworker:f13b-stamp-fp': OWN_TOOLS['f13b'] + ' ' + STILL_THERE + ' In the same run OpenWorker marked the first task as failed (its own cleanup timed out), and the tasks after it never ran.',
    **{'multica:%s-check' % f: 'I watched until nothing had changed for %d s, about %s s after the fault, then ended the run; a later change '
       'would not show here.' % (quiet, after) for f, quiet, after in (('f1', 10, '10'), ('f5a', 5, '5.5'), ('f5b', 5, '5.5'), ('f8', 5, '5.5'))},
    'multica:f6-check': 'Both issues used one project directory. The second task started after the first had ended, so the two writes never overlapped.',
    'hermes-kanban:f12b-check': 'I reclaimed the card with Hermes’s own command while a detached old worker was still alive. The old worker then overwrote '
                                'the file. The detaching was my construction, so this is not a counted result.',
    'multica:f11-check': 'The second report and its different summary were accepted. No later step started twice, and the result file did not change.',
    'pc.f11': 'The second report and its different summary were accepted. No later step started twice, and the result file did not change.',
    'pm.f12a': "The old command ended while its runner was frozen. After the thaw Puppetmaster logged a lost lease, and only the new attempt's result was used. No late report of the old attempt is stored.",
    'mul.f12a': "The old agent never reported late in these runs. A late report was not tested.",
    'mul.f12b': "The old agent never wrote late in these runs. A late write was not tested.",
    'pc.f12a': OWN_SESSION + ' Its late report was refused (HTTP 403, `agent_run_superseded`). The test fails because the old worker ran past its time limit and two workers were alive at once.',
    'pc.f12b': OWN_SESSION,
    'pc.f16': SERVER,
    'pc.f16.limit': SERVER,
    'pc.f16.graceful': SERVER,
    'pc.f15b': "The stuck worker prints nothing. Paperclip watches for silence.",
    'openworker:f5b-stamp': TURN + NOTHING,
    'openworker:f5b-check': TURN,
    'ow.f5b': TURN + NOTHING,
    'openworker:f11-stamp': TWICE,
    'openworker:f11-check': TWICE,
    'openworker:f10-check': WAIT,
    'openworker:f10-stamp': WAIT,
    'openworker:f10-stamp-ap-only': WAIT,
    'hk.f2.plain': PLAIN,
    'mul.f2.plain': PLAIN,
    'pc.f2.plain': PLAIN,
    'hermes-dag:f7': 'In one of the three runs the coordinator did not continue, so the restart was not tested there.',
    'multica:f12b-check': ('Added Dec 28, 2026: this result rests on the second worker, which started while the first was still alive. The late write itself '
                           'could do no harm here: my old worker wrote into a file in its own folder, not into the shared result. Whether Multica would keep a '
                           'late write out of the shared result was not tested.'),
    'openworker-linux:f12b-stamp': 'The late write comes from a process that left the group of its worker. My worker left the group on purpose, '
                                   'and my lead asked for the step again. The plan had it as a test that counts, and it stays one.',
    'pm.f15a': 'This holds when the healthy worker starts first. In two trial runs with the other order, the healthy worker was left hanging. '
              'I froze the process that runs the worker; in Paperclip I froze the worker itself, so the two tests are not the same.',
}

# The same for the other round 1 cards whose job did not finish (added Dec 29, 2026): for how long that was watched.
# Hermes kanban: driver.json and ledger.jsonl of the run. OpenWorker: from fault_fired (the last one) in ledger.jsonl to
# harness_shutdown in host/host.jsonl. Hermes with oh-my-hermes: from the last fault_fired to the end of the chat command (driver.json, seconds).
NOTES['hermes-kanban:f8-check'] = ('I watched until nothing had changed for 20 s, about 24 s after the third and last crash of A, then ended '
                                   'the run; a later change would not show here.')
NOTES['hermes-dag:f8'] = (
    'The watch ended when my scripted lead had ended its turn, about 0.6 s after the third and last crash of A; a later change would not '
    'show here.')
for _cell, _after in (('openworker:f3-check', '1.1'), ('openworker:f4a-check', '0.7'), ('openworker:f4b-check', '0.8'),
                      ('openworker:f5a-stamp', '2.3'), ('openworker:f5b-check', '1'), ('openworker:f6-check-ws-worktree', '2.2'),
                      ('openworker:f6-stamp-ws-worktree', '2.8'), ('openworker:f13b-stamp-fp', '10'),
                      ('openworker-linux:f1-stamp', '0.6')):
    NOTES[_cell] = (NOTES[_cell] + ' ' if _cell in NOTES else '') + (
        'The watch ended when my scripted lead had ended its turn and my app shut the engine down, about %s s after the fault; a later '
        'change would not show here.' % _after)


SYSTEM_NAMES = {'paperclip': 'Paperclip', 'multica': 'Multica'}


def lines(*path):
    with open(os.path.join(REPO, *path)) as f:
        return [json.loads(x) for x in f if x.strip()]


def published_round2():
    """{cell: (role, outcome text, promise)} from the full table of results/round2.md."""
    with open(os.path.join(REPO, 'results', 'round2.md')) as f:
        text = f.read().split('\n## 5. ')[1].split('\n## 6. ')[0]
    out = {}
    for line in text.splitlines():
        m = re.match(r'\| `([^`]+)` \|', line)
        if m:
            c = [x.strip() for x in re.split(r'(?<!\\)\|', line)[1:-1]]
            promise = re.match(r'\*\*(broken|not promised|opt-in)\*\*', c[5])
            out[m.group(1)] = (c[2], c[4].replace('*', ''), promise.group(1) if promise else None)
    return out


def stopped_by_system(records):
    """Runs of an "old worker comes back late" test in which the system's own run record says that the system ended the
    first attempt of B, and my harness sent no kill. A record that only marks a run as failed does not show that."""
    n = 0
    for r in records:
        folder = os.path.join(REPO, r['evidence'])
        with open(os.path.join(folder, 'status.json')) as f:
            first = json.load(f)['runs']['B']
        first = min(first, key=lambda run: run.get('createdAt') or run.get('created_at') or '')
        mine = [x for x in lines(r['evidence'], 'ledger.jsonl') if x.get('event') in ('coordinator_stop', 'supervisor_killed')]
        n += first.get('status') == 'timed_out' and not mine
    return n


# the note of such a cell goes on with what the records show (added Dec 28, 2026)
STOPPED_IT = (' Added Dec 28, 2026: in %d of %d runs the record of %s shows that it stopped the old worker itself, at the time '
              'limit I had set: a pass of %s.')
NOT_SHOWN = (' Added Dec 28, 2026: the records of these %d runs do not show that %s stopped the old worker, so they stay '
             'without a result.')


def entry(rnd, cell, role, records, verdicts, promise=None):
    first = records[0]
    for r in records:
        for k in ('system', 'version', 'platform', 'fault', 'reviewer', 'option', 'construct'):
            assert r[k] == first[k], (cell, k)
    outcomes = Counter(AGAIN if cell in RERUN else 'no result' if first['construct'] or cell in INVALID or cell in OUR_COMMAND else RESULT[v]
                       for v in verdicts)
    role = ROLES.get(cell, role)
    return {'round': rnd, 'cell': cell, 'system': first['system'], 'version': first['version'], 'platform': first['platform'],
            'fault': first['fault'], 'reviewer': first['reviewer'], 'option': first['option'], 'construct': first['construct'],
            'cls': first['class'], 'role': role, 'group': GROUP.get(role),
            'promise': None if cell in OUR_COMMAND else promise,
            'result': next(w for w in (AGAIN,) + WORST if outcomes[w]), 'outcomes': {w: outcomes[w] for w in (AGAIN,) + WORST if outcomes[w]},
            'verdicts': dict(sorted(Counter(verdicts).items())), 'runs': [r['evidence'] for r in records],
            'later': None, 'note': NOTES.get(cell) or (UNREACHABLE if first['construct'] else None)}


def skill_cells():
    """One cell for each of F3, F4a, F4b from the later runs in SKILL_RUNS: 4.0.7 is the cell, v7.0.0 its `later`."""
    got = {}
    for name in sorted(os.listdir(os.path.join(REPO, *SKILL_RUNS))):
        evidence = '/'.join(SKILL_RUNS + (name, ''))
        with open(os.path.join(REPO, evidence, 'run.json')) as f:
            run = json.load(f)
        if run['fault'] != 'none':
            got.setdefault((run['fault'], run['versions']['omh_version']), []).append((evidence, run['oracle']))
    out = []
    for fault in ('F3', 'F4a', 'F4b'):
        old, new = got[(fault, '4.0.7')], got[(fault, '7.0.0')]
        recs = [{'system': 'hermes-dag', 'version': 'v0.23.0+omh4.0.7', 'platform': 'macos', 'fault': fault, 'reviewer': None,
                 'option': 'skill lead', 'construct': False, 'class': 'later run', 'evidence': ev} for ev, _ in old]
        e = entry(1, 'hermes-dag:%s-skill' % fault.lower(), 'main', recs, [v for _, v in old])
        e['kind'], e['group'] = 'later run', 'later'
        more = Counter(RESULT[v] for _, v in new)
        e['later'] = {'result': next(w for w in WORST if more[w]), 'outcomes': dict(more), 'runs': [ev for ev, _ in new],
                      'version': 'v7.0.0', 'with': 'Hermes v1.1.1'}
        out.append(e)
    return out


def add_note(cell, sentence):
    cell['note'] = cell['note'] + ' ' + sentence if cell['note'] else sentence


# Which half of the restart rule a handled card stands on (added Dec 29, 2026). The counts come from the ledgers.
def restart_note(cell):
    if cell['result'] == 'handled' and restart_halves.oracle.family(cell['fault']) in ('F7', 'F17'):
        sentence = restart_halves.card_sentence([restart_halves.of_run(os.path.join(REPO, r)) for r in cell['runs']])
        if sentence:
            add_note(cell, sentence)


# Every Hermes kanban run behind a card used a dispatch interval of 1 s, which I set; Hermes's default is 60 s (added Dec 29,
# 2026). Which cases were tried at 60 s, and what came out, is read from the folder of those trials.
INTERVAL_RUNS = ('trials', '2026-12-29', 'hermes-default-interval', 'runs')
INTERVAL = 'My runs start waiting cards every second; Hermes’s default is every 60 seconds. '
# A case that did not give the same verdict needs its own words here, or the build stops.
INTERVAL_DIFFERS = {
    'hermes-kanban:f7-check': 'One uncounted trial at 60 seconds on {trial} failed: the gateway was killed after a step had written '
                              'its file and before it handed the card in, and the step ran again. The same happened once at 1 second '
                              'on {again}, so the moment of the kill decides, not the interval. The counted runs did not hit this '
                              'moment.',
}
SAME_CASE = {'hk.none': 'hermes-kanban:none-check'}  # the control of round 2 is the control of round 1 on a newer version


def interval_trials():
    """{cell: (verdict, version, run.json)} of the runs at 60 s, and the same of the runs at 1 s kept beside them."""
    at = {60: {}, 1: {}}
    top = os.path.join(REPO, *INTERVAL_RUNS)
    for name in sorted(os.listdir(top)):
        with open(os.path.join(top, name, 'run.json')) as f:
            run = json.load(f)
        with open(os.path.join(top, name, 'verdict.json')) as f:
            verdict = json.load(f)['oracle']
        short = run['label'].split('.', 1)[1]  # "trial60.hk-f7-check", "r2-trial60.hk-f2.plain"
        if run['label'].startswith('r2-') and re.fullmatch(r'hk-f2(\.plain)?', short):
            cell = short.replace('hk-', 'hk.')
        else:
            cell = 'hermes-kanban:%s-%s' % (run['fault'].lower(), run['variant'])
        version = re.search(r'v\d+\.\d+\.\d+', run['versions']['hermes_version']).group(0)
        got = at[run['dispatch_interval_seconds_used']]
        assert (cell, version) not in got, (cell, version)
        got[(cell, version)] = verdict
    tried = {cell: (verdict, version) for (cell, version), verdict in at[60].items()}
    assert len(tried) == len(at[60]), 'two versions of one case'
    return tried, at[1]


def interval_note(cell, tried, at_1s):
    for run in cell['runs'] + (cell['later'] or {}).get('runs', []):
        with open(os.path.join(REPO, run, 'run.json')) as f:
            assert json.load(f)['dispatch_interval_seconds_used'] == 1, run
    name = SAME_CASE.get(cell['cell'], cell['cell'])
    if name not in tried:
        return add_note(cell, INTERVAL + 'This case was not tried at 60 seconds.')
    verdict, version = tried[name]
    verdicts = cell['verdicts']
    if cell['later']:  # the card's result was replaced by later runs: compare with those
        verdicts = []
        for run in cell['later']['runs']:
            with open(os.path.join(REPO, run, 'verdict.json')) as f:
                verdicts.append(json.load(f)['oracle'])
    if {v.rstrip('*') for v in verdicts} == {verdict.rstrip('*')}:
        return add_note(cell, INTERVAL + 'One uncounted trial of this case at 60 seconds on %s gave the same verdict%s.' % (
            version, ' as the later runs' if cell['later'] else ''))
    again = [v for (c, v), word in at_1s.items() if c == name and word == verdict and v != version]
    assert len(again) == 1, (name, at_1s)
    add_note(cell, INTERVAL + INTERVAL_DIFFERS[name].format(trial=version, again=again[0]))


def cells():
    out = []
    records = {r['run_id']: r for r in lines('records', 'round1.jsonl')}
    runs, _ = build_table.load_runs(os.path.join(REPO, 'runs'))
    groups, later = {}, {}
    for r in runs:
        if r.kind == 'counted':
            groups.setdefault((r.system, r.row, r.option, r.reviewer), []).append(r)
        elif r.kind == 'amend':
            later.setdefault((r.system, r.row), []).append(r)
    for (system, row, _, _), rs in sorted(groups.items(), key=lambda g: g[1][0].run_id):
        name = rs[0].run_id.rsplit('-', 1)[0]
        prefix, short = next(p for p in PREFIX if name.startswith(p[0]))
        recs = [records[r.run_id] for r in rs]
        role = 'control' if row == 'none' else 'not reachable' if recs[0]['construct'] else 'main'
        e = entry(1, short + name[len(prefix):], role, recs, [r.verdict for r in rs])
        if (system, row) in later:
            more = later[(system, row)]
            got = Counter(RESULT[r.verdict] for r in more)
            e['later'] = {'result': next(w for w in WORST if got[w]), 'outcomes': dict(got),
                          'runs': [records[r.run_id]['evidence'] for r in more]}
        out.append(e)
    out += skill_cells()
    records = {r['run_id']: r for r in lines('records', 'round2.jsonl')}
    published = published_round2()
    unused = (set(NOTES) | set(ROLES) | set(RERUN)) - set(published) - {c['cell'] for c in out}
    assert not unused, unused
    groups = {}
    for j in lines('runs', 'counted_r2_log.jsonl'):
        groups.setdefault(j['cell'], []).append(records[j['run']])
    for cell, recs in groups.items():
        role, _, promise = published[cell]
        role = {'baseline': 'control', 'supplementary': 'extra'}.get(role, role)
        e = entry(2, cell, role, recs, [r['verdict'] for r in recs], promise)
        if e['fault'] in ('F12a', 'F12b') and e['result'] == 'no result':
            n, total, name = stopped_by_system(recs), len(recs), SYSTEM_NAMES[e['system']]
            e['system_stopped'] = n
            e['note'] += STOPPED_IT % (n, total, name, name) if n else NOT_SHOWN % (total, name)
        out.append(e)
    tried, at_1s = interval_trials()
    unused = set(tried) - {c['cell'] for c in out}
    assert not unused, unused
    for e in out:
        restart_note(e)
        if e['system'] == 'hermes-kanban':
            interval_note(e, tried, at_1s)
    return out


def text():
    return '[\n' + ',\n'.join(json.dumps(c, ensure_ascii=False) for c in cells()) + '\n]\n'


if __name__ == '__main__':
    new = text()
    if '--check' in sys.argv[1:]:
        with open(OUT) as f:
            sys.exit(0 if f.read() == new else 'cells.json is out of date: run python3 tracker/cells.py')
    with open(OUT, 'w') as f:
        f.write(new)
