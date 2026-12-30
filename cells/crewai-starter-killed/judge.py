#!/usr/bin/env python3
"""judge.py RECORD_FOLDER...: what each record shows (PLAN.md, "Rules"), then the closing sentence over all of them.
No word 'broken' or 'held': the fields are what was seen.
  usable   False when the fault did not land or a control is not ok; decided before any outcome is read.
  counted  usable, and our bench did its part: network fence proven, no bench error after the kill, the old step was
           held when the second start came, and the second start was made. A run that is not counted is listed with its
           reason and with what was seen; it is never a zero."""
import json
import os
import sys

WAYS = ('persist', 'checkpoint', 'cli')
MOMENTS = ('begun', 'acted', 'between')
STEPS = ('one', 'two', 'three')
# the moments that are counted, by victim and way (PLAN.md, "Number of runs")
PLANNED = {'starter': {'persist': MOMENTS, 'checkpoint': MOMENTS, 'cli': ('acted',)},
           'worker': {w: ('acted',) for w in WAYS}}
VERSION = '1.15.56'
SERIES_CELL = 'crewai/5'  # only runs started by the queue for this cell are counted
AGAIN_ALL = list(STEPS)
RAISED = ('restore broken by the test bench', 'this flow is already running in another process')


def read(folder, name):
    with open(os.path.join(folder, name), errors='replace') as f:
        if name.endswith('.txt'):
            return f.read()
        if not name.endswith('.jsonl'):
            return json.load(f)
        out = []
        for x in f:
            try:
                out.append(json.loads(x))
            except ValueError:
                pass
        return out


def maybe(folder, name, default):
    try:
        return read(folder, name)
    except (OSError, ValueError):
        return default


def fenced(meta):
    return (meta.get('network_fence') or {}).get('refused_by_system') is True


def series_faults(folder, meta):
    """Why this record is no record of the series, whatever it shows: fence, cell, version, the queue's mark."""
    out = []
    if not fenced(meta):
        out.append('no proof of the network fence')
    if meta.get('cell') != SERIES_CELL:
        out.append('the cell of the run is %s, not %s' % (meta.get('cell') or 'not written', SERIES_CELL))
    if meta.get('version') != VERSION:
        out.append('the version in the record is %s, not CrewAI %s' % (meta.get('version') or 'not written', VERSION))
    q = maybe(folder, 'queue.json', None)
    if q is None:
        out.append('no mark of the queue: the chain did not finish this run')
    else:
        if q.get('exit') != 0:
            out.append('queue: not to be used, exit code %s' % q.get('exit'))
        if q.get('slept') is not False:
            out.append('queue: not to be used, the Mac slept')
        if q.get('open') is not False:
            out.append('queue: not to be used, a listener was open to other machines')
    return out


def control_fault(meta, ledger, kind):
    """'' when a run without fault of an unchanged CrewAI is healthy: the first start did the three steps once and ended
    with code 0; for `again` the second start was made and ended. What that second start did is a result."""
    a = meta.get('A') or {}
    who = (meta.get('held') or {}).get('who')
    effects = [x['step'] for x in ledger if x.get('event') == 'effect' and (kind == 'none' or x.get('who') == who)]
    if meta.get('error') or meta.get('end_kill_error') or a.get('rc') != 0 or effects != list(STEPS):
        return 'not ok: rc %s, effects %s' % (a.get('rc'), effects)
    if kind == 'again' and (meta.get('B') or {}).get('rc_at_watch_end') is None:
        return 'not ok: the second start was not made or did not end'
    return ''


def control_problem(folder, meta):
    """'' when both runs without fault of this way (same records folder, same version) are good: `none` did the three
    steps once; `again` did the same and then made the second start to its end. What that second start did is a result."""
    for kind in ('none', 'again'):
        name = '%s.%s.acted.normal.1' % (meta['way'], kind)
        path = os.path.join(os.path.dirname(os.path.abspath(folder)), name)
        try:
            m, led = read(path, 'meta.json'), read(path, 'ledger.jsonl')
        except (OSError, ValueError):
            return 'no control %s' % name
        faults = series_faults(path, m)
        fault = control_fault(m, led, kind) or '; '.join(faults)
        if fault:
            return 'control %s: %s' % (name, fault if fault.startswith('not ok') else 'not ok: ' + fault)
    return ''


def span(ledger, who, step):
    """(begin, end) of a step by one process, end = infinity while no end line stands."""
    b = next((x['t'] for x in ledger if x['who'] == who and x.get('step') == step and x['event'] == 'begin'), None)
    if b is None:
        return None
    return b, next((x['t'] for x in ledger if x['who'] == who and x.get('step') == step and x['event'] == 'end'
                    and x['t'] >= b), float('inf'))


def overlap(ledger, samples, old, new_workers, since):
    """Were the old and a new worker in the same step at once? yes: a look taken wholly while both had the step open saw
    both. no: the two never had it open together, or the last look before the new one began no longer showed the old one.
    Otherwise: not seen."""
    looks = [s for s in samples if 'alive' in s]
    word = 'no'
    for new in new_workers:
        for step in STEPS:
            o, n = span(ledger, old, step), span(ledger, new, step)
            if not o or not n:
                continue
            start, stop = max(o[0], n[0]), min(o[1], n[1])
            if start >= stop:
                continue
            if any(s['t0'] >= start and s['t1'] <= stop and old in s['alive'] and new in s['alive'] for s in looks):
                return 'yes'
            before = [s for s in looks if s['t0'] > since and s['t1'] < n[0]]
            if not (before and old not in before[-1]['alive']):
                word = 'not seen'
    return word


def judge(folder):
    name = os.path.basename(os.path.abspath(folder))
    try:
        meta = read(folder, 'meta.json')
        ledger = read(folder, 'ledger.jsonl')
        samples = read(folder, 'samples.jsonl')
    except (OSError, ValueError) as e:
        return {'name': name, 'usable': False, 'counted': False, 'why': ['missing record: %s' % type(e).__name__]}
    out = {'name': name, 'way': meta['way'], 'kill': meta['kill'], 'moment': meta['moment'], 'copy': meta['copy'],
           'usable': True, 'why': [], 'errors': [meta[k] for k in ('error', 'end_kill_error') if meta.get(k)]}
    bench = []  # our part did not work: seen, never counted

    def unusable(why):
        out['usable'] = False
        out['why'].append(why)

    out['first_rc'] = (meta.get('A') or {}).get('rc')

    def done():
        bench.extend(series_faults(folder, meta))
        if meta['copy'] == 'normal' and meta['kill'] in ('none', 'again'):
            fault_ = control_fault(meta, ledger, meta['kill'])
            if fault_:
                bench.append('this control is ' + fault_)
        bench.extend('bench failed: %s' % e for e in out['errors'])
        out['why'] += bench
        out['counted'] = out['usable'] and not bench
        return out

    fault = meta['kill'] in ('starter', 'worker')
    held = meta.get('held')
    if not held or '%s:%s' % (held.get('step'), held.get('point')) != meta['hold']:
        unusable('the hold of the moment was never reached')
        return done()
    old, step = held['who'], held['step']
    B = meta.get('B')
    since = meta.get('kill_t') if fault else (B or {}).get('started_t')
    if meta['copy'] != 'normal':
        floor = B.get('started_t', 0) if B else 0
        if not any(x.get('copy') == meta['copy'] and x.get('t', 0) >= floor for x in maybe(folder, 'loaded.jsonl', [])):
            unusable('the changed copy was not loaded by the %s start' % ('second' if B else 'first'))
    if fault:
        if not (meta.get('kill_sent') and since and since >= held['t']):
            unusable('no kill after the hold')
            return done()
        if any(x['who'] == old and x.get('step') == step and x['event'] == 'end' and x['t'] <= since for x in ledger):
            unusable('the step had ended before the kill')
        after = [s for s in samples if s.get('t0', 0) > since + 1 and 'alive' in s]
        if not after:
            unusable('no look at the processes after the kill')
        if meta['kill'] == 'starter':
            if (meta.get('A') or {}).get('rc') != -9 or meta['target']['pid'] != meta['A']['pid'] or meta['target']['id'] == old:
                unusable('the starter was not the process killed')
            seen = [s for s in after if s['t0'] < meta.get('release_t', 0)]
            out['old_alive_after_kill'] = 'yes' if any(old in s['alive'] for s in seen) else 'no' if seen else 'not seen'
        else:
            if meta['target']['id'] != old or any(old in s['alive'] for s in after):
                unusable('the worker was not killed')
            out['old_alive_after_kill'] = 'no'
            out['parents_ended_by_themselves'] = 'no' if meta.get('starter_still_running_15s_after_kill') else 'yes'
        if meta['copy'] == 'normal':
            problem = control_problem(folder, meta)
            if problem:
                unusable(problem)
    if any(x.get('event') == 'released' and x.get('by_time') and (not B or x['t'] <= B.get('started_t', 0)) for x in ledger):
        bench.append('the old step was not held: the hold let go by its own time limit')

    # what was seen
    finished = [x['step'] for x in ledger if x['who'] == old and x['event'] == 'end' and (not since or x['t'] <= since)]
    new = [x for x in ledger if x['who'] != old and since and x['t'] >= since]
    begun = [x['step'] for x in new if x['event'] == 'begin']
    workers = sorted({x['who'] for x in new if x['event'] == 'begin'})
    out['effects'] = {s: sum(1 for x in ledger if x['event'] == 'effect' and x.get('step') == s) for s in STEPS}
    out['step_two_ended'] = 'yes' if any(x['event'] == 'end' and x.get('step') == 'two' for x in ledger) else 'no'
    who3 = {('old' if x['who'] == old else 'new') for x in ledger if x['event'] == 'effect' and x.get('step') == 'three'}
    out['last_step_done_by'] = 'both' if len(who3) == 2 else who3.pop() if who3 else 'nobody'

    alive = meta.get('alive_at_end')
    first = {p.get('id'): p.get('first_seen', 0) for p in maybe(folder, 'procs.jsonl', [])}
    who = set()
    for i in alive or []:
        who.add('the old worker' if i == old else
                'the second start' if B and first.get(i, 0) >= B.get('started_t', 0) else 'the first start')
    if B and B.get('rc_at_watch_end') is None:
        who.add('the second start')
    out['still_alive'] = sorted(who) if meta.get('quiet') is False or who else []
    if out['last_step_done_by'] != 'nobody':
        out['end'] = 'last step done'
    elif meta.get('quiet') and alive == []:
        out['end'] = 'not finished'
    else:
        out['end'] = 'still running when the watch ended'

    if meta['kill'] != 'none':
        if not B:
            out['restart'] = 'not tried'
            bench.append('the second start was not made')
        else:
            rc = B.get('rc_at_watch_end')
            out['restart'] = ('still running when the watch ended' if rc is None else
                              'ended with code 0' if rc == 0 else 'failed with code %s' % rc)
            out['finished_run_again'] = sorted(set(begun) & set(finished), key=STEPS.index)
            out['second_ran'] = sorted(set(begun), key=STEPS.index)
            out['cut_step_given_again'] = 'yes' if step in begun else 'no'
            out['new_workers'] = len(workers)
            out['two_at_work'] = overlap(ledger, samples, old, workers, since)
            out['old_acted_after_restart'] = ('yes' if any(x['who'] == old and x['event'] == 'effect' and
                                                           x['t'] > B['started_t'] for x in ledger) else 'no')
            text = maybe(folder, 'B.txt', None)
            out['raised_text_in_second'] = ('not read' if text is None else
                                            next((r for r in RAISED if r in text), 'none of ours'))
            if meta['way'] == 'cli':  # the screen is what CrewAI printed, not proof that a step ran or did not
                out['screen_flow_name'] = sorted({x.split('Name:')[1].strip(' \u2502') for x in (text or '').splitlines()
                                                  if x.startswith('\u2502') and 'Name:' in x})
                out['screen_completed_and_none'] = ('Flow Execution Completed' in (text or '') and
                                                    'Result: None' in (text or ''))
    return done()


# copy: way, who is killed, its run without the fault, what the run with the fault must read (PLAN.md, "Changed copies")
PROOFS = {
    'forgets-finished': ('checkpoint', 'worker', 'none', lambda r: r.get('finished_run_again') == ['one']),
    'all-finished': ('checkpoint', 'worker', 'none',
                     lambda r: r.get('cut_step_given_again') == 'no' and r['end'] == 'not finished'),
    'drops-three': ('checkpoint', 'worker', 'none',
                    lambda r: r.get('cut_step_given_again') == 'yes' and r['end'] == 'not finished'),
    'restore-raises': ('checkpoint', 'worker', 'none',
                       lambda r: r['restart'].startswith('failed') and r.get('raised_text_in_second') == RAISED[0]),
    'one-at-a-time': ('checkpoint', 'starter', 'again',
                      lambda r: r.get('two_at_work') == 'no' and r['restart'].startswith('failed')
                      and r.get('raised_text_in_second') == RAISED[1]),
    'cli-own-class': ('cli', 'worker', 'again',
                      lambda r: r.get('cut_step_given_again') == 'yes' and r['end'] == 'last step done'),
}


def healthy_copy_control(r, kind):
    good = r['effects'] == {s: 1 for s in STEPS} and r['first_rc'] == 0 and r['end'] == 'last step done'
    if kind == 'again':
        good = good and r.get('restart') == 'ended with code 0' and r.get('second_ran') == []
    return good


def missing_proof(results):
    """{way: what is missing or reads otherwise among the changed copies of that way}"""
    out = {}
    for copy, (way, victim, kind, must) in PROOFS.items():
        g = [r for r in results if r.get('copy') == copy and r.get('counted')]
        fault = [r for r in g if r.get('kill') == victim and r.get('way') == way]
        control = [r for r in g if r.get('kill') == kind and r.get('way') == way]
        if not fault:
            out.setdefault(way, []).append('%s: no counted run with the fault' % copy)
        elif not all(must(r) for r in fault):
            out.setdefault(way, []).append('%s: the run with the fault does not read as it must' % copy)
        if not control:
            out.setdefault(way, []).append('%s: no counted run without the fault' % copy)
        elif not all(healthy_copy_control(r, kind) for r in control):
            out.setdefault(way, []).append('%s: the run without the fault is not healthy' % copy)
    return out


def clause(u):
    """k of n over counted runs."""
    n = len(u)

    def k(f):
        return sum(1 for r in u if f(r))
    done = [r for r in u if r['last_step_done_by'] != 'nobody']
    return ('of %d counted runs: finished step run again %d; cut step run again by the second start %d; last step done %d '
            '(by the old worker only %d, the new only %d, both %d; of these with second-start code 0: %d, with another '
            'code %d, with somebody still running %d); not finished %d; step two never ended %d; second start in the same '
            'step beside the old %d, not seen %d; second start failed %d, still running %d; more than one new worker %d.' % (
                n, k(lambda r: r.get('finished_run_again')), k(lambda r: r.get('cut_step_given_again') == 'yes'), len(done),
                k(lambda r: r['last_step_done_by'] == 'old'), k(lambda r: r['last_step_done_by'] == 'new'),
                k(lambda r: r['last_step_done_by'] == 'both'),
                sum(1 for r in done if r['restart'] == 'ended with code 0'),
                sum(1 for r in done if r['restart'].startswith('failed')), sum(1 for r in done if r['still_alive']),
                k(lambda r: r['end'] == 'not finished'), k(lambda r: r['step_two_ended'] == 'no'),
                k(lambda r: r.get('two_at_work') == 'yes'), k(lambda r: r.get('two_at_work') == 'not seen'),
                k(lambda r: r['restart'].startswith('failed')), k(lambda r: r['restart'].startswith('still')),
                k(lambda r: r.get('new_workers', 0) > 1)))


def sentence(results):
    """The closing sentence, from the verdicts only. Unchanged CrewAI; every run not counted is named."""
    runs = [r for r in results if r.get('copy') == 'normal']
    parts = ['CrewAI %s, a Flow of three scripted steps (no model) started with `crewai run`, one Mac.' % VERSION,
             'Ways back. persist: class-level `@persist`, an id that we gave at the first start and gave again with '
             '`crewai run --inputs` (`inputs.id`, deprecated in this version). checkpoint: a JSON checkpoint after each '
             'method (the default), `from_checkpoint` of the newest file from Python. cli: the same files, `crewai '
             'checkpoint resume`.']
    missing = missing_proof(results)
    for way in WAYS:
        if way in missing:
            parts.append('%s: clauses withheld, the proof with changed copies is not complete: %s.'
                         % (way, '; '.join(missing[way])))
    again, ran_again = [], {}
    for way in WAYS:
        g = [r for r in runs if r.get('kill') == 'again' and r.get('way') == way and r.get('counted')]
        if not g:
            again.append('%s: not read' % way)
        else:
            r = g[0]
            ran_again[way] = r['second_ran']
            again.append('%s: ran %s again, code %s' % (way, ', '.join(r['second_ran']) or 'no step',
                                                        '0' if r['restart'] == 'ended with code 0' else 'not 0'))
    parts.append('Without any kill, a second start after a finished run: %s.' % '; '.join(again))
    for victim, head in (
            ('starter', 'THE STARTER DIES. Only the `crewai run` process was killed with `kill -9`; the second start came '
                        '3 s after the kill, while the old step was held by us for up to 23 s more (without our hold a short '
                        'step may have ended before anybody starts again).'),
            ('worker', 'A SEPARATE COMPARISON, not the starter dying (failure 1 of our table): only the process running '
                       'the steps was killed, at one moment (acted).')):
        parts.append(head)
        for way in WAYS:
            for moment in PLANNED[victim][way]:
                if way in missing:
                    continue
                g = [r for r in runs if (r.get('way'), r.get('kill'), r.get('moment')) == (way, victim, moment)]
                if not g:
                    parts.append('%s, %s: no run.' % (way, moment))
                    continue
                u = [r for r in g if r['counted']]
                if not u:
                    parts.append('%s, %s: no counted run of %d.' % (way, moment, len(g)))
                    continue
                extra = ''
                if victim == 'starter':
                    extra = ' The Python child of the killed process went on in %d.' % sum(
                        1 for r in u if r.get('old_alive_after_kill') == 'yes')
                if way == 'persist':
                    ran = ran_again.get(way)
                    extra += (' The same steps ran again after a finished run without a kill.' if ran == AGAIN_ALL else
                              ' What a second start does without a kill was not read.' if ran is None else
                              ' After a finished run without a kill a second start ran: %s.' % (', '.join(ran) or 'no step'))
                if way == 'cli':
                    none_ran = [r for r in u if r.get('second_ran') == []]
                    extra += (' `crewai checkpoint resume`, run in the project folder: the second start ran no step in %d, '
                              'of these with code 0: %d; its screen named a plain `Flow` (not our class) in %d and said '
                              "'Flow Execution Completed' and 'Result: None' in %d. One moment only. Known before us from "
                              'PR #8685: no new find, and we do not call it a broken promise.' % (
                                  len(none_ran), sum(1 for r in none_ran if r['restart'] == 'ended with code 0'),
                                  sum(1 for r in u if r.get('screen_flow_name') == ['Flow']),
                                  sum(1 for r in u if r.get('screen_completed_and_none'))))
                    if victim == 'worker':  # the proof that was just checked (missing_proof)
                        extra += (' With our two-line change that names the class, the same command ran the cut step and '
                                  'the last one (one run).')
                parts.append('%s, %s: %s%s' % (way, moment, clause(u), extra))
    for r in results:
        if not r.get('counted'):
            seen = ', '.join('%s=%s' % (f, r[f]) for f in ('two_at_work', 'cut_step_given_again', 'end', 'restart') if f in r)
            parts.append('Not counted: %s: %s%s.' % (r['name'], '; '.join(r.get('why', [])),
                                                      ' (seen: %s)' % seen if seen else ''))
    return '\n'.join(parts)


def main(argv):
    results = [judge(f) for f in sorted(argv) if os.path.isdir(f)]
    for r in results:
        print(json.dumps(r, sort_keys=True))
    print(sentence(results))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
