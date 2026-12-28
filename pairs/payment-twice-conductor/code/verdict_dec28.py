#!/usr/bin/env python3
"""python3 verdict_dec28.py [COUNTED]   the corrected judge of Dec 28, 2026, on the counted runs. See ../CORRECTION-2026-12-28.md.
Written after the series. verdict.py and table.py stay as frozen; this file reads their checks and changes one thing:
"not_usable" is decided only by the set-up and the kill. What the system did afterwards is a counted word:
no_end (the workflow did not reach an end state), no_retry (after a proven kill the task was not given out again)."""
import collections, json, pathlib, sys
import table, verdict

COUNTED = pathlib.Path(__file__).resolve().parent.parent / 'counted'
WORDS = ['kept', 'broken', 'no_retry', 'no_end', 'unexplained', 'not_usable', 'not_checkable']
END = ('COMPLETED', 'FAILED', 'TIMED_OUT', 'TERMINATED')


def kill_not_landed(k):
    """'' or why the kill did not land as planned. Nothing that Conductor does after the kill can make a run unusable."""
    if not (k and 'state' in k and 'server_after' in k):
        return 'no kill'
    before, after = k['server_before']['tasks'], k['server_after']['tasks']
    answered = [r for r in k['bank_before']['requests'] if r['what'] == 'seen']
    if not (answered and len(before) == 1 and before[0]['status'] == 'IN_PROGRESS'):  # both read before the kill
        return 'the kill was not between the answer and the report'
    # server_after is used for one thing: did the worker's report get in before it died? Then the planned fault (a kill
    # between the payment and the report) did not land. Only the worker can know the charge id the bank gave it, so a
    # task that carries it was reported by the worker. A state or a task that Conductor makes by itself does not count.
    if any((t.get('outputData') or {}).get('chargeId') for t in after if t.get('taskId') == before[0].get('taskId')):
        return 'the report got in before the kill: the planned fault did not land'
    if verdict.dead_caller(k):
        return verdict.dead_caller(k)
    if not (k['state']['ExitCode'] == 137 and not k['state']['OOMKilled']):
        return 'the worker did not die of the kill'
    return ''


def judge(rec):
    s, bank, wf = rec.get('selfcheck'), rec.get('bank'), rec.get('workflow')
    if not (s and bank and wf and wf.get('tasks')):
        return 'not_checkable', 'records missing: ' + str(rec.get('error'))
    if verdict.memory(rec):
        return 'not_checkable', verdict.memory(rec)
    if verdict.contradiction(bank):
        return 'not_checkable', 'the bank contradicted itself: ' + verdict.contradiction(bank)
    kill = rec['arm'].endswith('-kill')
    if kill and kill_not_landed(rec.get('kill')):
        return 'not_usable', kill_not_landed(rec.get('kill'))
    paid = verdict.money(rec)['payments']
    if wf['status'] not in END:
        return 'no_end', 'workflow status %s; payments: %d' % (wf['status'], paid)
    if kill and len(wf['tasks']) < 2:
        return 'no_retry', 'the task was not given out again; payments: %d' % paid
    return verdict.judge(rec)


def main(out=COUNTED):
    frozen = table.load_frozen(table.FROZEN)
    count = {a: collections.Counter() for a in table.ARMS}
    print('%-18s %-13s    %-13s reason' % ('slot', 'old word', 'new word'))
    for slot in table.PLAN:
        arm = slot.rsplit('-', 1)[0]
        record = pathlib.Path(out) / slot / 'record.json'
        if record.exists():
            rec = json.loads(record.read_text())
            why = table.not_planned(rec, arm, frozen)
            old = 'not_checkable' if why else verdict.judge(rec)[0]
            new, reason = ('not_checkable', why) if why else judge(rec)
        else:
            old, new, reason = 'missing', 'missing', ''
        count[arm][new] += 1
        print('%-18s %-13s -> %-13s %s' % (slot, old, new, reason))
    print('\nruns per arm and word')
    for arm in table.ARMS:
        extra = sorted(set(count[arm]) - set(WORDS))
        print('%-14s %s' % (arm, ', '.join('%s %d' % (w, count[arm][w]) for w in WORDS + extra)))


if __name__ == '__main__':
    main(*sys.argv[1:])
