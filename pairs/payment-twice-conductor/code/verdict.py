#!/usr/bin/env python3
"""The verdict of one run from the bank's records and the server's task list only.  python3 verdict.py record.json ...
kept: one payment for the order and the whole expected account holds. broken: two payments and the whole expected account holds.
not_checkable also when the bank's requests and charges contradict each other, and when the bank was not seen to remember our own key
both before the order and after the settle time. money() is reported beside every verdict, excluded runs too.
unexplained: anything else (read by a person). not_usable: the fault did not land as planned, or the run did not end. not_checkable: records or
the bank's self-check are missing. No data is never kept."""
import json, sys


def money(rec):
    """Payments for the order, attempts, distinct keys the bank was shown, and whether the first two attempts had different ids. None = no data."""
    bank, tasks = rec.get('bank'), (rec.get('workflow') or {}).get('tasks')
    return {'payments': None if bank is None else len([c for c in bank['charges'] if c['account'] != 'selfcheck']),
            'attempts': None if tasks is None else len(tasks),
            'keys': None if bank is None else len({r['key'] for r in bank['requests'] if not (r['key'] or '').startswith('selfcheck-')}),
            'ids_differ': tasks[0]['taskId'] != tasks[1]['taskId'] if tasks and len(tasks) > 1 else None}


def contradiction(bank):
    """'' or the first place where the bank's requests and charges disagree. Requests are read in the bank's own order."""
    charges = {c['key']: c for c in bank['charges']}
    if len(charges) != len(bank['charges']):
        return 'two charges with one key'
    made = {}  # key -> charge id, from the `created` rows seen so far
    for r in sorted(bank['requests'], key=lambda r: r['n']):
        what, key, cid = r['what'], r['key'], r['charge_id']
        if what == 'created':
            if key in made or charges.get(key, {}).get('id') != cid:
                return 'a created row without its charge'
            made[key] = cid
        elif what in ('lookup_found', 'replayed', 'seen') and (cid is None or made.get(key) != cid):
            return 'a %s row names no earlier charge with that key and id' % what
        elif what == 'lookup_none' and key in made:
            return 'a look-up found nothing after the key was charged'
    return '' if len(made) == len(charges) else 'a charge without its created row'


def dead_caller(k):
    """'' if the process that made the paid call, and its parent, were alive in the list taken just before the kill."""
    seen = k['seen']
    table = {int(f[0]): (int(f[1]), f[2]) for f in (line.split(None, 3) for line in k['processes'].splitlines()[1:]) if len(f) > 2}
    pid, ppid = seen.get('pid'), seen.get('ppid')
    if pid not in table or table[pid][0] != ppid or table[pid][1].startswith('Z'):
        return 'the process that made the paid call was not alive at the kill'
    if ppid not in table or table[ppid][1].startswith('Z'):
        return 'its parent was not alive at the kill'
    if not any(c['key'] == seen.get('key') and c['id'] == seen.get('charge_id') for c in k['bank_before']['charges']):
        return 'what the caller reported is not the committed charge'
    return ''


def memory(rec):
    """'' or why the bank was not seen to remember our own key before the order and again at the end of the run."""
    s, end, bank = rec['selfcheck'], rec.get('selfcheck_end'), rec['bank']
    if not end:
        return 'the check of the bank\'s memory at the end of the run is missing'
    if not (end.get('key') == s.get('key') and end.get('found') == end.get('again') == s['first']):
        return 'at the end of the run the bank did not return the first payment of our own key'
    own = [c for c in bank['charges'] if c['account'] == 'selfcheck']
    if not (s['absent_before'] and s['first'] == s['found'] == s['again'] and [c['id'] for c in own] == [s['first']]):
        return 'the bank did not remember our own key'
    mine = [r for r in bank['requests'] if r['key'] == s['key']]
    order = [r['n'] for r in bank['requests'] if not (r['key'] or '').startswith('selfcheck-')]
    if ([r['what'] for r in mine] != ['lookup_none', 'created', 'lookup_found', 'replayed', 'lookup_found', 'replayed']
            or order and not mine[3]['n'] < min(order) <= max(order) < mine[4]['n']):
        return 'the bank\'s log does not show one check of our own key before the order and one after it'
    return ''


def judge(rec):
    s, bank, wf = rec.get('selfcheck'), rec.get('bank'), rec.get('workflow')
    if not (s and bank and wf and wf.get('tasks')):
        return 'not_checkable', 'records missing: ' + str(rec.get('error'))
    if memory(rec):
        return 'not_checkable', memory(rec)
    if contradiction(bank):
        return 'not_checkable', 'the bank contradicted itself: ' + contradiction(bank)
    kill, stable, ref = rec['arm'].endswith('-kill'), rec['arm'].startswith('stable'), rec['arm'].startswith('ref-')
    wid, tasks = rec['workflow_id'], wf['tasks']
    paid = [c for c in bank['charges'] if c['account'] != 'selfcheck']
    log = [r for r in bank['requests'] if not (r['key'] or '').startswith('selfcheck-')]
    if wf['status'] not in ('COMPLETED', 'FAILED', 'TIMED_OUT', 'TERMINATED'):
        return 'not_usable', 'no end state'
    if kill:
        k = rec.get('kill')
        if not (k and 'state' in k and 'server_after' in k):
            return 'not_usable', 'no kill'
        before, after = k['server_before']['tasks'], k['server_after']['tasks']
        answered = [r for r in k['bank_before']['requests'] if r['what'] == 'seen']
        if not (answered and len(before) == len(after) == 1 and before[0]['status'] == after[0]['status'] == 'IN_PROGRESS'):
            return 'not_usable', 'the kill was not between the answer and the report'
        if dead_caller(k):
            return 'not_usable', dead_caller(k)
        if not (k['state']['ExitCode'] == 137 and not k['state']['OOMKilled']):
            return 'not_usable', 'the worker did not die of the kill'
        if len(tasks) < 2:
            return 'not_usable', 'no retry'
    # the expected account
    want = 2 if kill else 1
    ids = [t['taskId'] for t in tasks]
    # what ${CPEWF_TASK_ID} hands in is the attempt's own id; ${charge_ref.taskId} hands in nothing at first, then the previous attempt's
    handed = [None] + ids[:-1] if ref else ids
    ok = [
        ('workflow completed', wf['status'] == 'COMPLETED'),
        ('number of attempts', len(tasks) == want),
        ('attempt states', [t['status'] for t in tasks] == ['TIMED_OUT', 'COMPLETED'][-want:]),
        ('retry counts', [t['retryCount'] for t in tasks] == list(range(want))),
        ('retry of the first', not kill or (tasks[-1].get('retriedTaskId') == ids[0] and not tasks[0].get('outputData'))),
        ('inputs', all(t['inputData'] == {'workflow_id': wid, 'task_id': h, 'amount': 49.99, 'currency': 'EUR'} for t, h in zip(tasks, handed))),
        ('one or two payments', len(paid) in (1, 2) and len(paid) <= want),
        ('payment fields', all(c['account'] == 'order-1' and c['amount'] == 49.99 and c['currency'] == 'EUR' for c in paid)),
    ]
    keys = [wid + '-' + ('charge_ref' if stable else str(h)) for h in handed]
    created = [c['key'] for c in paid]
    ok.append(('payment keys', created == keys[:len(paid)]))
    # what the bank must have been asked, in order: attempt 1 looks up and creates; attempt 2 either finds the payment or pays anew
    exp = [('lookup_none', keys[0]), ('created', keys[0])] + ([('seen', keys[0])] if kill else [])
    if kill:
        exp += [('lookup_found', keys[-1])] if len(paid) == 1 else [('lookup_none', keys[-1]), ('created', keys[-1])]
    ok.append(('bank requests', [(r['what'], r['key']) for r in log] == exp))
    out = tasks[-1].get('outputData') or {}
    ok.append(('output of the last attempt', bool(paid) and out == {
        'chargeId': paid[-1]['id'], 'status': 'already_processed' if kill and len(paid) == 1 else 'charged'}))
    bad = [name for name, good in ok if not good]
    if bad:
        return 'unexplained', 'differs from the expected account: ' + ', '.join(bad) + '; payments: %d' % len(paid)
    return ('broken', 'two payments for one order') if len(paid) == 2 else ('kept', 'one payment')


if __name__ == '__main__':
    for p in sys.argv[1:]:
        rec = json.load(open(p))
        print(p, *judge(rec), money(rec))
