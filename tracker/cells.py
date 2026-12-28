#!/usr/bin/env python3
"""cells.py: one entry per tested cell of both rounds, for the block of squares on the home page.

    python3 tracker/cells.py            # writes tracker/cells.json
    python3 tracker/cells.py --check    # exit 1 if the file is not what the records give

Round 1: the counted runs as `results/build_table.py` reads them (discarded runs out, amendment A2 applied).
Round 2: the runs of the journal `runs/counted_r2_log.jsonl`. Version, platform and fault come from `records/`, the role and
the promise of a round-2 cell from `results/round2.md`. Nothing is typed in here except NOTES. A cell in INVALID reads "no result": the saved verdicts stay.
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
import build_table  # noqa: E402

RESULT = {'PASS': 'handled', 'ENFORCED': 'handled', 'REFUSED_OK': 'stopped', 'FLAGGED': 'warned', 'FAIL': 'not handled',
          'UNENFORCED': 'not handled', 'UNENFORCED*': 'not handled', 'INCONCLUSIVE': 'no result'}
AGAIN = 'being run again'
WORST = ('not handled', 'no result', 'stopped', 'warned', 'handled')
PREFIX = (('counted-owl-', 'openworker-linux:'), ('counted-ow-', 'openworker:'), ('counted-hk-', 'hermes-kanban:'),
          ('counted-hd-', 'hermes-dag:'), ('counted-multica-', 'multica:'))

UNREACHABLE = ('The normal setup does not let this happen. One run forced it from outside; it is not a result.')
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

# amendments.md, 2026-12-28, "my driver and the system's own rules". The main cell of a fault is the one where my side follows
# the system's written rules. A cell where it did not is kept, with its result, under one of these two roles.
OFF_RULE, UNCHECKED = 'off rule', 'unchecked'
ROLES = dict.fromkeys(('hermes-dag:f6', 'hermes-dag:f9', 'hermes-dag:f9-replan', 'hermes-dag:f5a-trust', 'hd.f7'), OFF_RULE)
ROLES.update({'openworker:%s-%s' % (f, lead): UNCHECKED for f in ('f13a', 'f13b', 'f14') for lead in ('stamp', 'check')})
ROLES['hd.f7.follow'] = 'main'
# cells that wait for new runs with a lead that follows the skill: no colour of the old run, the old record stays linked
RERUN = ('hermes-dag:f3', 'hermes-dag:f4a', 'hermes-dag:f4b')
BEFORE = ('Being run again (Dec 28, 2026): my lead did not follow the text of the skill /dag-ulw in the run made before. '
          'That run stays linked. In it the result was “not handled”, and ')
FAILED_CHECK = BEFORE + 'oh-my-hermes itself reported the failed check and claimed no “done”.'
CALLBACK = ('Corrected on Dec 28, 2026: the access went through a function of my app that checks no paths. OpenWorker\'s guide puts '
            'that check on the app: “Each file handler must constrain both source and destination, reject traversal/absolute paths '
            'and handle symlinks.”')
NOTES = {
    'hermes-dag:f1': "Here the crash is in a tool process of the child agent. The child agents are threads inside Hermes, so to kill one is to kill the coordinator.",
    'hermes-dag:f2': 'All child processes were stopped. The attempt ended after about 181 s, at the command limit of 180 s that Hermes '
                     'has by default. The 20 s that I set bound the inactivity of a child agent, not a running command. Corrected on '
                     'Dec 28, 2026.',
    'hermes-dag:f3': BEFORE + 'oh-my-hermes claimed no “done”: its run stopped as unverified.',
    'hermes-dag:f4a': FAILED_CHECK,
    'hermes-dag:f4b': FAILED_CHECK,
    'hermes-dag:f5a-trust': 'My lead tried to accept a step that had no handoff file. The skill says to accept a node only after reading '
                            'its handoff file. oh-my-hermes refused.',
    'hermes-dag:f6': 'My lead gave A and B a SCOPE without the shared file, although both write it. The skill says: “Two nodes that can '
                     'run at the same time never share a write scope; a shared file needs an edge or one owner.”',
    'hermes-dag:f9': 'My lead left the reason of the rejection out of the repair task. The skill says: “Write every node prompt '
                     'self-contained”, and its run loop says “read why” before a repair.',
    'hermes-dag:f9-replan': 'My lead left the reason of the rejection out of its first repair task here too.',
    **{'openworker:f13a-%s' % lead: CALLBACK + ' With OpenWorker\'s own file tools the same write also went through.' for lead in ('stamp', 'check')},
    **{'openworker:%s-%s' % (f, lead): CALLBACK + ' With OpenWorker\'s own file tools the call was refused.'
       for f in ('f13b', 'f14') for lead in ('stamp', 'check')},
    **{'openworker:f13c-%s' % lead: CALLBACK + ' This fault was not run through OpenWorker\'s own tools, so this stays the main cell.'
       for lead in ('stamp', 'check')},
    'hermes-dag:f11': "Here the lead reports the same step twice (`settle`). A child cannot report to the task graph itself.",
    'openworker:f5a-stamp': "Here the model sends a garbage stream to the child.",
    **INVALID,
    'openworker-linux:f12a-stamp': "A child has no call to report that it is done, so it cannot report late. One forced run ended without a result.",
    'pm.f1': "The crash was seen at once and the task was marked as failed. It was not given to another worker and not tried again.",
    'pm.f2': "The documentation did not promise this for shell steps.",
    'pm.f2.plain': "The ordinary child survived too, not only the two that left the group.",
    'pm.f12b': TWO,
    'pm.f12b.cli': TWO + ' Added Dec 28, 2026: the job said “complete” with steps still blocked after my script had run `recover`, `daemon` '
                   'and `finalize`. `finalize` is documented for “a job whose orchestrator died before it could finalize”. The late write '
                   'does not depend on it.',
    'pm.f18': NORETRY,
    'pm.f18.key': NORETRY,
    'pc.f8': HOUR,
    'hd.f7': 'Finished work did not run again. The reply told the lead to read each handoff, check the work and settle the step. My '
             'lead ignored this and stopped. Corrected on Dec 28, 2026.',
    'hd.f7.follow': 'Finished work did not run again. The reply told the lead to read the handoff, check the work and settle the step; '
                    'my lead did, and the run finished.',
    'pm.f7.cli': 'My script called finalize (“Force-stitch a job\'s artifacts into its summary and mark it complete”) while C and D '
                 'were still blocked. The “complete” is what my command asked for. Added Dec 28, 2026.',
    'pm.f7.wait': 'Only the command “wait” was run. I found no command of the program that resumes the job; the library call '
                  'Orchestrator.adopt does.',
    'pc.f19': HOUR,
    'pc.f19.hour': "7 starts in the first 164 s, then none until minute 60, then 6 more.",
    'pc.f7': LOST,
    'pc.f17': LOST,
    'pc.f12a.group': "The old worker was stopped at the time limit, before it could report late. A late report was not tested.",
    'pc.f12b.group': "The old worker was stopped at the time limit, before it could write late. A late write was not tested.",
    'mul.f12a': "The old agent never reported late in these runs. A late report was not tested.",
    'mul.f12b': "The old agent never wrote late in these runs. A late write was not tested.",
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
    'hermes-dag:f7': 'In one of the three runs the coordinator did not continue, so the restart was not tested there. Three later runs were not handled either.',
    'openworker-linux:f12b-stamp': 'The late write comes from a process that left the group of its worker. My worker left the group on purpose, '
                                   'and my lead asked for the step again. By my later rule such a run is a construct and counts in no total; '
                                   'these counted runs stay as registered.',
    'pm.f15a': 'This holds when the healthy worker starts first. In two trial runs with the other order, the healthy worker was left hanging. '
              'I froze the process that runs the worker; in Paperclip I froze the worker itself, so the two tests are not the same.',
}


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
    outcomes = Counter(AGAIN if cell in RERUN else 'no result' if first['construct'] or cell in INVALID else RESULT[v]
                       for v in verdicts)
    return {'round': rnd, 'cell': cell, 'system': first['system'], 'version': first['version'], 'platform': first['platform'],
            'fault': first['fault'], 'reviewer': first['reviewer'], 'option': first['option'], 'construct': first['construct'],
            'cls': first['class'], 'role': ROLES.get(cell, role), 'promise': promise,
            'result': next(w for w in (AGAIN,) + WORST if outcomes[w]), 'outcomes': {w: outcomes[w] for w in (AGAIN,) + WORST if outcomes[w]},
            'verdicts': dict(sorted(Counter(verdicts).items())), 'runs': [r['evidence'] for r in records],
            'later': None, 'note': NOTES.get(cell) or (UNREACHABLE if first['construct'] else None)}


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
