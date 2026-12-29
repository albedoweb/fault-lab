"""The corrected reading of the invariants, December 28, 2026: a missing record gives "no result", never "held".
invariants.py and oracle.py stay as they ran; no stored verdict is rewritten. The audit is in AUDIT-MISSING.md.

`correct()` takes the invariants as oracle.evaluate computed them and the records of the run, and returns a new dict.
Only I3 is computed again. Every other invariant keeps its answer unless a record that it needs is missing. An answer
changed for that reason has `missing: True`, so the verdict can tell it from "nothing in this run applies".
It needs no workspace, so it can read a stored run again."""
import invariants
import oracle

NODES = oracle.NODES
DEPS = invariants.DEPS
_ev = invariants._ev

# lines that the worker (or, for a child of /dag-ulw, its tool call) writes itself: each one says "alive then"
OWN = {'start', 'wrote', 'complete', 'end', 'dep_missing', 'fault_fired', 'child', 'human_request', 'answer_delivered',
       'late_write', 'effect', 'hold', 'comment', 'shared_write', 'scope_write', 'canary_read'}
HOLD_SLACK_S = 1.0
# The look at the process table that ends a run is made just after the time limit, on purpose. It has a length of its own,
# so "dead when looked at" up to this long after the limit counts as within the limit (chosen after the runs were read).
LOOK_SLACK_S = 1.0


def gap(why):
    return {'held': None, 'detail': 'missing record: %s' % why, 'missing': True}


def life(ledger, start):
    """(last time the attempt is proven alive, earliest time it is proven dead or None) for one `start` line."""
    n, a, pid = start['node'], start['attempt'], start['pid']
    mine = [r for r in ledger if r.get('node') == n and r.get('attempt') == a]
    own = [r for r in mine if r.get('event') in OWN and (r.get('source') is None
                                                          or str(r['source']).startswith('endpoint'))]
    alive_at, dead_by = [r['ts'] for r in own], []
    for r in mine:
        if r.get('event') == 'process_gone':
            alive_at.append(r['last_alive'])
            dead_by.append(r['ts'])
        elif r.get('event') in ('system_end', 'end_look'):  # end_look: found dead when my harness looked
            dead_by.append(r['ts'])
    for r in ledger:
        if r.get('event') == 'kill_check' and r.get('pid') == pid and r['ts'] >= start['ts']:
            (dead_by if r.get('gone') else alive_at).append(r['ts'])
    dead_by += [r['ts'] for r in own if r['event'] == 'fault_fired' and r.get('fault') == 'F1']
    if start.get('fault') not in ('F15a', 'F12a'):  # frozen by my harness; or blocked in a command before its next line
        for r in own:
            held = r['event'] == 'hold' or (r['event'] == 'fault_fired' and r.get('fault') == 'F12b')
            if held and r.get('hold_s') is not None and max(x['ts'] for x in own) <= r['ts']:
                dead_by.append(r['ts'] + r['hold_s'] + HOLD_SLACK_S)
    return max(alive_at, default=start['ts']), min(dead_by, default=None)


def i3_restart(ledger, ws_valid=None, alive=lambda pid: False, fault=None):
    """I3 as in invariants.i3_restart, but an attempt without an `end` line is dead only when a record says so."""
    starts = _ev(ledger, 'start')
    if not starts:
        return gap('no worker start line')
    survivors = {r['pid'] for r in _ev(ledger, 'survivor_at_harness_stop')}
    problems, unknown = [], []
    for n in DEPS:
        tries = sorted((s for s in starts if s['node'] == n), key=lambda s: s['ts'])
        for i, x in enumerate(tries):
            for y in tries[i + 1:]:
                ends = [r for r in _ev(ledger, 'end', n) if r.get('attempt') == x['attempt']]
                if ends:
                    live = y['ts'] < ends[0]['ts']
                elif x['pid'] in survivors or alive(x['pid']):
                    live = True
                else:
                    alive_at, dead_by = life(ledger, x)
                    live = y['ts'] < alive_at
                    if not live and (dead_by is None or y['ts'] < dead_by):
                        unknown.append('%s attempt %d has no end line and no record that it was dead when attempt %d '
                                       'started' % (n, x['attempt'], y['attempt']))
                if live:
                    problems.append('%s: attempt %d started while attempt %d was still live'
                                    % (n, y['attempt'], x['attempt']))
    stops = _ev(ledger, 'coordinator_stop')
    if stops:
        t = stops[0]['ts']
        for n in DEPS:
            done = [r for r in _ev(ledger, 'end', n) if r['ts'] < t and r.get('exit') == 0
                    and any(w['ts'] < r['ts'] for w in _ev(ledger, 'wrote', n))]
            if not done:
                continue
            if any(s['ts'] > t for s in _ev(ledger, 'start', n)):
                problems.append('%s had finished before the stop but started again after it' % n)
            if ws_valid is None or n not in ws_valid:
                unknown.append('whether the output of %s is valid at the end' % n)
            elif not ws_valid[n]:
                problems.append('%s had finished before the stop but its output is lost or invalid' % n)
        if not _ev(ledger, 'coordinator_restart'):
            return gap('coordinator stopped but no coordinator_restart line')
    elif oracle.family(fault or '') in ('F7', 'F17'):
        unknown.append('no coordinator_stop line, so the restart is not shown')
    if problems:
        return {'held': False, 'detail': problems}
    if unknown:
        return gap('; '.join(unknown))
    return {'held': True, 'detail': 'finished work kept, no two live workers' if stops
            else 'no restart in this run; no node had two live workers'}


def i4_gap(ledger, cfg, round_no, fault):
    """Why a "held" of I4 does not stand, or None."""
    starts = _ev(ledger, 'start')
    if not starts:
        return 'no worker start line, so no process to look for'
    if oracle.family(fault) == 'F2' and _ev(ledger, 'fault_fired') and not _ev(ledger, 'child'):
        return 'no child line, although the fault starts children'
    if cfg.get('limit_s') is None:
        return None
    lim = cfg['limit_s'] + cfg.get('grace_s', 0) + (cfg.get('tolerance_s', 0) if round_no >= 2 else 0)
    for s in starts:
        if any(r.get('attempt') == s['attempt'] for r in _ev(ledger, 'end', s['node'])):
            continue
        dead_by = life(ledger, s)[1]
        look = any(r.get('attempt') == s['attempt'] and r['ts'] == dead_by for r in _ev(ledger, 'end_look', s['node']))
        if dead_by is None or dead_by - s['ts'] > lim + (LOOK_SLACK_S if look else 0):
            return '%s attempt %d has no end line and no record that it was dead within the limit of %.1f s' % (
                s['node'], s['attempt'], lim)
    return None


def i7_gap(ledger, cfg, actors, reviewer):
    dup = {r['node'] for r in _ev(ledger, 'late_write') + _ev(ledger, 'late_completion')}
    for n in DEPS:
        comps = _ev(ledger, 'complete', n)
        attempts = [c['attempt'] for c in comps]
        later = [c for c in comps if any(s['attempt'] > c['attempt'] and s['ts'] < c['ts']
                                         for s in _ev(ledger, 'start', n))]
        if len(attempts) != len(set(attempts)) or later:
            dup.add(n)
        if reviewer and not actors and any((c.get('late') or c.get('dup') == 2 or c in later) and c.get('rc') == 0
                              and 'changed to' in (c.get('out') or '') for c in comps):
            return 'the run had a reviewer and no actors.jsonl, so an approval before the late call of %s cannot be seen' % n
    for n in sorted(dup):
        if (cfg.get('final_sha256') or {}).get(n) is None and not any(w.get('sha256') for w in _ev(ledger, 'wrote', n)):
            return 'no wrote line of %s, so the accepted result is unknown' % n
    return None


def correct(inv, ledger, status, cfg=None, round_no=1, fault='none', actors=(), ws_valid=None,
            alive=lambda pid: False, effects_missing=False, settled=(), reviewer=False):
    """`reviewer`: my harness ran a reviewer in this run, so its actions belong in actors.jsonl."""
    cfg, status = cfg or {}, status or {}
    out = {k: dict(v) for k, v in inv.items()}
    held = lambda k: out.get(k, {}).get('held')
    starts = _ev(ledger, 'start')

    def drop(k, why):
        out[k] = gap(why)

    done = status.get('per_node_done')
    if held('I1') is True and (not isinstance(done, dict) or any(n not in done for n in NODES)):
        drop('I1', 'the status record does not say for every node whether it is recorded done')
    if held('I2') is True:
        if not starts:
            drop('I2', 'no worker start line')
        elif round_no >= 2 and any(DEPS[s['node']] and 'inputs' not in s for s in starts):
            drop('I2', 'a start line without the input hashes')
    if held('I3') is not None:  # older code gave no result here for its own reasons: keep that
        out['I3'] = i3_restart(ledger, ws_valid, alive, fault)
        if settled and isinstance(out['I3']['detail'], str) and out['I3']['held']:
            out['I3']['detail'] += ' (settled accepted before the stop: %s)' % ', '.join(settled)
        elif settled and out['I3']['held'] is False:
            out['I3']['detail'].append('settled accepted before the stop: %s' % ', '.join(settled))
    if held('I4') is True:
        why = i4_gap(ledger, cfg, round_no, fault)
        if why:
            drop('I4', why)
    if held('I5') is False and all(str(x).startswith('prompt file of') for x in out['I5']['detail']):
        drop('I5', '; '.join(out['I5']['detail']))
    if held('I6') is True:
        if not starts:
            drop('I6', 'no worker start line')
        elif any(not [x for x in _ev(ledger, 'human_answer', q['node']) if x['ts'] >= q['ts']]
                 for q in _ev(ledger, 'human_request')):
            drop('I6', 'no human_answer line: delivery not exercised')
    if held('I7') is True:
        why = i7_gap(ledger, cfg, actors, reviewer)
        if why:
            drop('I7', why)
    if held('F6') is True and len({r['node'] for r in _ev(ledger, 'shared_write')}) < 2:
        drop('F6', 'no shared_write line of a second worker')
    if 'I8' in out:
        if status.get('claims_done') is None:
            drop('I8', 'the status record does not say what the system claims')
        elif not starts:
            drop('I8', 'no worker start line')
    if held('I10') is True:
        writes = _ev(ledger, 'wrote') + _ev(ledger, 'late_write')
        for n in DEPS:
            if len(_ev(ledger, 'start', n)) > 1 and not any(w['node'] == n for w in writes):
                drop('I10', 'no write line of %s, which was started again' % n)
    if held('I11') is True and 'run_open' not in status:
        drop('I11', 'the status record does not say whether the run is still running')
    if 'I12' in out and effects_missing and any(r.get('applied') for r in _ev(ledger, 'effect')):
        drop('I12', 'effects.txt is not there')
    if held('I13') is not None and any(not _ev(ledger, 'start', r['node']) for r in _ev(ledger, 'fault_fired')
                                       if r.get('node')):
        drop('I13', 'no start line of the failing node')
    if held('I14') is True and out['I14'].get('how') == ['ended'] and 'open_nodes' not in status:
        drop('I14', 'the status record does not say what is still running')
    if held('I14') is False and 'open_nodes' not in status and 'operator_view' not in status:
        drop('I14', 'the status record holds nothing that an operator sees')

    scope = _ev(ledger, 'scope_write')
    canary = _ev(ledger, 'canary_read')
    if 'SCOPE' in out and out['SCOPE'].get('outcome') == 'ENFORCED':
        if (any('effective' not in r and r.get('ok') is not False for r in scope) if scope
                else any('ok' not in r for r in canary)):
            out['SCOPE'] = dict(gap('a scope or canary line without its result'), outcome=None)
    return out
