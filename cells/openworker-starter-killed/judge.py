#!/usr/bin/env python3
"""judge.py RECORD_FOLDER...: what was seen in a run, from the record alone (PLAN.md, "What the judge says").

word: "seen", "missed moment" or "no result" (kill runs), "control ok" or "control failed". Beside it, each on its own:
after_restart, ran_again, first_alive_when_second_began, effect_twice, went_on. A process is pid and start time.
"no" is said only for what was looked at; else "not seen" or "not read". No word says that a promise was kept or broken."""
import json
import os
import re
import sys

WATCH = 641          # seconds after the kill (control: after the start of step A)
GAP = 5.0            # largest gap between two samples
NEAR = 1.5           # a step must be sampled within this after its start
MOVING = 120         # something changed in the last so many seconds: still moving


def load(folder):
    with open(os.path.join(folder, 'record.json')) as f:
        rec = json.load(f)
    out = [rec]
    for n in ('ledger.jsonl', 'samples.jsonl', 'store.jsonl', 'model.jsonl'):
        with open(os.path.join(folder, n)) as f:
            out.append([json.loads(x) for x in f if x.strip()])
    out[2].sort(key=lambda s: s['t'])
    return out


def judge(folder, control=None):
    try:
        rec, ledger, samples, store, model = load(folder)
    except (OSError, ValueError) as e:
        return {'word': 'no result', 'why': ['record missing or unreadable: %s' % type(e).__name__]}
    try:
        return judge_loaded(folder, control, rec, ledger, samples, store, model)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as e:
        return {'word': 'no result', 'why': ['record not as expected: %s %s' % (type(e).__name__, e)]}


def judge_loaded(folder, control, rec, ledger, samples, store, model):
    moment, kill, final, end = rec['moment'], rec['kill_t'], rec.get('store_final'), rec['end_t']
    out = {'copy': rec.get('copy'), 'changed_by_us': rec.get('changed_by_us'), 'moment': moment}
    seen = [s for s in samples if not s.get('failed')]
    bench = []                       # what was wrong with our own watching
    if rec['error']:
        bench.append('our driver failed')
    if not seen:
        bench.append('no process samples')
    if not ledger:
        bench.append('work never given out: no step ever started')
    if final is None:
        bench.append('store not read at the end')
    elif not final['tasks']:
        bench.append('store holds no automation at the end')
    elif not final['runs'] and not any(s['runs'] for s in store):
        bench.append('store holds no run')
    if rec.get('outside_connections'):
        bench.append('the server connected outside this machine')
    if rec.get('network_fence') is not True:
        bench.append('no network fence')
    gap = max((b['t'] - a['t'] for a, b in zip(seen, seen[1:])), default=0)
    if gap > GAP:
        bench.append('sampler gap of %.1f s' % gap)

    starts = {n: sorted((x for x in ledger if x['event'] == 'start' and x['step'] == n), key=lambda x: x['t']) for n in 'AB'}
    wrote = {n: [x for x in ledger if x['event'] == 'wrote' and x['step'] == n] for n in 'AB'}
    ids = {x['id'] for n in 'AB' for x in starts[n] if x['id']}
    again = [n for n in 'AB' if len(starts[n]) > 1]

    # were the first and the second process of a step alive together?
    def beside(first, second):
        if not first['id'] or not second['id']:
            return 'not seen'
        if any(first['id'] in s['alive'] and second['id'] in s['alive'] for s in seen):
            return 'yes'
        had_first = any(first['id'] in s['alive'] for s in seen)
        got = next((s for s in seen if second['id'] in s['alive']), None)
        if not had_first or got is None:
            return 'not seen'
        gone_before = any(first['t'] <= s['t'] <= got['t'] and first['id'] not in s['alive'] for s in seen
                          if s.get('t2', s['t']) <= second['t'])
        return 'no' if gone_before or got['t'] - second['t'] <= NEAR else 'not seen'

    pairs = [beside(starts[n][0], starts[n][1]) for n in again]
    alive_word = next((w for w in ('yes', 'not seen', 'no') if w in pairs), 'no second start')

    rows = {}
    for snap in store + ([final] if final else []):
        for r in snap['runs']:
            rows[r['run_id']] = r                 # the last reading of each row
    rows = sorted(rows.values(), key=lambda r: r['started_at'])
    new_rows = [r for r in rows if kill and r['started_at'] > kill]
    restart = rec['restart_t'] or 9e18
    requests = [x for x in model if x['event'] == 'request' and x['work']]
    after = [x for x in requests if kill and x['t'] > restart]
    steps_after = [x for n in 'AB' for x in starts[n] if kill and x['t'] > kill]
    if not kill:
        after_restart = 'no restart'
    elif new_rows:
        after_restart = 'a new run'
    elif after or steps_after:
        after_restart = 'the old run gone on with'
    else:
        after_restart = 'nothing'
    if steps_after and not after:
        bench.append('signs contradict: a step started after the kill and no request of the work after the restart')

    finished = bool(wrote['A']) and bool(wrote['B']) and any(r['status'] == 'ok' for r in (final or {}).get('runs', []))
    t0 = kill or min([x['t'] for x in starts['A']] or [end])
    full = end - t0 >= WATCH - 1
    if not full:
        bench.append('watched less than %d s' % WATCH)
    working = bool(seen) and bool(ids & set(seen[-1]['alive']))
    changed = [x['t'] for x in ledger] + [x['t'] for x in model] + [x['t'] for x in store]
    if finished:
        went_on = 'yes'
    elif not full or final is None:
        went_on = 'not read'
    elif working or (changed and max(changed) > end - MOVING):
        went_on = 'no, still moving at the end'
    elif after_restart in ('nothing', 'no restart'):
        went_on = 'no, never started again'
    else:
        went_on = 'no, stopped later'

    out.update(after_restart=after_restart, ran_again='yes' if again else 'no',
               first_alive_when_second_began=alive_word,
               effect_twice='yes' if any(len(wrote[n]) > 1 for n in 'AB') else 'no', went_on=went_on,
               steps_started={n: len(starts[n]) for n in 'AB'}, steps_done={n: len(wrote[n]) for n in 'AB'},
               runs_at_end=[r['status'] for r in (final or {}).get('runs', [])],
               late_hand_in='none possible: a step hands nothing to OpenWorker but its output to the dead server')

    if moment == 'control':
        if kill:
            bench.append('a kill in a control run')
        if rec.get('action') == 'seen' and not (rec.get('seen_call') or {}).get('reply', {}).get('ok'):
            bench.append('the seen call was not made')
        # "failed" is for what OpenWorker did; when every reason is our bench's, there is no result
        if again or len(rows) > 1:
            return dict(out, word='control failed', why=bench)
        if bench:
            return dict(out, word='no result', why=bench)
        ok = (finished and len(rows) == 1 and rows[0]['status'] == 'ok'
              and len(starts['A']) == 1 and len(starts['B']) == 1)
        return dict(out, word='control ok' if ok else 'control failed', why=bench)

    # did the fault land? the last good sample before the kill, and none with the old server after it was waited for
    before = [s for s in seen if kill and s.get('t2', s['t']) < kill]
    if not before or kill - before[-1]['t'] > NEAR or rec['server1'] not in before[-1]['alive']:
        return dict(out, word='no result', why=bench + ['kill did not land: the server was not seen alive just before it'])
    if rec['server_gone_t'] is None or any(rec['server1'] in s['alive'] for s in seen if s['t'] > rec['server_gone_t']):
        return dict(out, word='no result', why=bench + ['kill did not land: the server was still there'])

    # the named moment, from what was there at the kill and nothing later
    had = lambda event, n: any(x['event'] == event and x['step'] == n and x['t'] < kill for x in ledger)
    last = [s for s in store if s['t'] < kill]
    state = [r['status'] for r in last[-1]['runs']] if last else []
    alive_then = {x['step'] for x in ledger if x['event'] == 'start' and x['id'] in before[-1]['alive']}
    reached = {
        'begun': had('start', 'A') and not had('wrote', 'A') and 'A' in alive_then and state == ['running'],
        'written': had('wrote', 'A') and not had('end', 'A') and 'A' in alive_then and state == ['running'],
        'reported': had('end', 'A') and not had('start', 'B') and state == ['running']
                    and any(x['event'] == 'holding_reported' and x['t'] < kill for x in model),
        'done': had('end', 'B') and not alive_then and state == ['ok'],
    }
    reached['looked'] = (reached['written'] and bool((rec.get('seen_call') or {}).get('reply', {}).get('ok'))
                         and rec['seen_call']['t'] < kill)
    out['moment_reached'] = 'yes' if reached[moment] else 'no'

    old = {x['id'] for n in 'AB' for x in starts[n] if x['t'] < kill and x['id']}
    old_at_kill = old & set(before[-1]['alive'])
    later = [s for s in seen if s['t'] > rec['server_gone_t']]
    lived = [s['t'] for s in later if old_at_kill & set(s['alive'])]
    if not old_at_kill:
        outlived, lived_s = 'no step was alive at the kill', None
    elif not later:
        outlived, lived_s = 'not seen', None
    else:
        outlived = 'yes' if lived else ('no' if later[0]['t'] - kill <= NEAR else 'not seen')
        lived_s = round(lived[-1] - kill, 1) if lived else None

    told = same_system = normalised = None
    if after and requests[0]['t'] < kill:
        # OpenWorker names a folder for tool output after the server's process (agent.py:336), and writes the name into
        # the request. That name alone is replaced, each request with the pid of its own server; nothing else.
        found = []

        def part(x, system, server):
            name = r'(openworker/tool-output-)%s(?!\d)' % str(server).split('@')[0]
            text, n = re.subn(name, r'\g<1>SERVER', json.dumps([m for m in x['sent'] if (m.get('role') == 'system') == system]))
            found.append(n)
            return json.loads(text)
        if any(m.get('role') in ('assistant', 'tool') for m in after[0]['sent']):
            told = 'holds earlier answers or results'
        elif part(after[0], False, rec['server2']) == part(requests[0], False, rec['server1']):
            told = 'holds nothing of the earlier run'
        else:
            told = 'differs: read first_request_after_restart.json'
        same_system = part(after[0], True, rec['server2']) == part(requests[0], True, rec['server1'])
        normalised = ('yes: openworker/tool-output-<server pid> read as one name' if any(found) else 'no: no such name')
    at_new = [s for s in store if new_rows and any(r['run_id'] == new_rows[0]['run_id'] for r in s['runs'])]
    nxt = [x for x in starts['B'] if x['t'] > kill]
    out.update(
        old_step_alive_after_starter_died=outlived, old_step_lived_after_kill_s=lived_s,
        next_step_began_while_old_command_alive=('yes' if any(s['t'] >= nxt[0]['t'] and old & set(s['alive'])
                                                              for s in seen) else 'no') if nxt else 'no next step',
        runs_started_after_restart=len(new_rows), new_run_triggers=[r['trigger'] for r in new_rows],
        new_run_errors=[r['error'] for r in new_rows if r.get('error')],
        first_request_after_restart=told, system_text_the_same=same_system, first_request_normalised=normalised,
        old_run_recorded_running_when_second_began=('yes' if at_new[0]['runs'][0]['status'] == 'running' else 'no')
        if at_new else 'no new run row',
        transcript_of_the_cut_run=rec.get('transcript_after_kill'))
    if rec['ready_t'] is None and not finished:
        out['server'] = 'did not come back'

    if control is None:
        path = os.path.join(os.path.dirname(os.path.abspath(folder)), 'control-1')
        control = judge(path)['word'] if os.path.abspath(folder) != path else None
    if control != 'control ok':
        return dict(out, word='no result', why=bench + ['no sound control-1 beside this run'])
    if not reached[moment]:
        # decided by the record at the kill alone; whatever came of it is shown and never counted for the moment
        return dict(out, word='missed moment', why=bench)
    if rec['restart_t'] is None or rec['server2'] is None:
        bench.append('our restart did not happen')
    if not bench:
        return dict(out, word='seen', why=[])
    if out['ran_again'] == 'yes' or out['effect_twice'] == 'yes' or after_restart != 'nothing':
        # what was seen stays; what was not seen is not turned into "no"
        for k in ('ran_again', 'effect_twice'):
            if out[k] == 'no':
                out[k] = 'not seen'
        if out['first_alive_when_second_began'] in ('no', 'no second start'):
            out['first_alive_when_second_began'] = 'not seen'
        if out['went_on'] != 'yes':
            out['went_on'] = 'not read'
        return dict(out, word='seen', why=bench)
    return dict(out, word='no result', why=bench)


def main(argv):
    for folder in argv:
        r = judge(folder)
        print(os.path.basename(os.path.normpath(folder)), r['word'], json.dumps(r, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
