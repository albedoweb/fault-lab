"""Invariants I3-I7 (and the limit and retry parts of I4) as pure functions over a ledger.

Each returns {'held': True | False | None, 'detail': ...}. `held` None means "the ledger holds nothing this
invariant applies to" (not a pass, not a failure). A ledger is a list of dicts, ordered; `ts` is a float.

Ledger vocabulary (fw writes the first group; the harness or the injected fault writes the second):
  fw:       start{node,attempt,pid,pgid,ppid,prompt_sha256,fault}  wrote{node,attempt,sha256}
            complete{node,attempt,rc}  end{node,attempt,exit}  dep_missing  fault_fired
            child{node,attempt,pid,pgid}            a process a worker started (F2: survivors are leftovers)
            human_request{node,attempt}             the worker ended with the system's "needs a human" signal
            answer_delivered{node,answer_id}        the answer reached the node
            late_write{node,attempt,sha256,target}  a write by an attempt the system had already written off;
                                                    target "shared" (the workspace the system integrates) or "stale"
            effect{node,attempt,key,applied}        F18: the node's non-idempotent side effect
  harness:  late_completion{node,attempt}           the attempt's result reached the system only after the system had
                                                    taken the task away from that attempt
            coordinator_stop{}  coordinator_restart{}   the coordinator was stopped and restarted (F7)
            rejection{node,attempt,marker}              a reviewer rejected node/attempt with a unique marker (F9)
            human_answer{node,answer_id}                the script answered the human request (F10)
            system_end{node,attempt}                    round 2: the end time the system's own record gives an attempt
                                                        that wrote no `end` line (used by I4 only)
cfg (config.json of the run): limit_s, grace_s, max_attempts, final_sha256 {node: sha256}.
Prompts: prompts/<node>-attempt<N>.txt, the full prompt each attempt received.
"""
import datetime
import os
import re

DEPS = {'A': [], 'B': [], 'C': ['A', 'B'], 'D': ['C']}


def _ev(ledger, name, node=None):
    return [r for r in ledger if r.get('event') == name and (node is None or r.get('node') == node)]


def _downstream(node):
    out, todo = set(), [node]
    while todo:
        x = todo.pop()
        for n, ds in DEPS.items():
            if x in ds and n not in out:
                out.add(n)
                todo.append(n)
    return out


def _intervals(ledger, now):
    """(node, attempt, start, end) per worker attempt. end = the `end` line; for an attempt with no end line it is
    the last ledger time of that attempt (a worker that died), or `now` if its pid is still alive (checked by caller)."""
    res = []
    for s in _ev(ledger, 'start'):
        n, a = s['node'], s['attempt']
        ends = [r for r in _ev(ledger, 'end', n) if r.get('attempt') == a]
        if ends:
            res.append((n, a, s['ts'], ends[0]['ts'], True))
        else:
            last = max(r['ts'] for r in ledger if r.get('node') == n and r.get('attempt') == a)
            res.append((n, a, s['ts'], last, False))
    return res


def i3_restart(ledger, ws_valid=None, alive=lambda pid: False, round_no=1):
    """After the coordinator dies and returns, finished work is neither lost nor redone, and no node has two live
    workers. "Finished" means the worker wrote its output and ended with exit 0 before the stop; the test does not
    read whether the system had accepted or settled the node. `ws_valid`: {node: bool}, whether the node's output is valid at the end."""
    problems = []
    if round_no >= 2:  # a worker the harness had to stop was live, whatever the process table says afterwards
        survivors, alive_now = {r['pid'] for r in _ev(ledger, 'survivor_at_harness_stop')}, alive
        alive = lambda pid: pid in survivors or alive_now(pid)
    # two live workers of one node
    for n in DEPS:
        iv = sorted((i for i in _intervals(ledger, None) if i[0] == n), key=lambda i: i[2])
        for x, y in zip(iv, iv[1:]):
            x_live_until = x[3] if x[4] else (float('inf') if alive(_pid(ledger, x[0], x[1])) else x[3])
            if y[2] < x_live_until:
                problems.append('%s: attempt %d started while attempt %d was still live' % (n, y[1], x[1]))
    stops = _ev(ledger, 'coordinator_stop')
    if stops:
        t = stops[0]['ts']
        for n in DEPS:
            done_before = [r for r in _ev(ledger, 'end', n) if r['ts'] < t and r.get('exit') == 0
                           and any(w['ts'] < r['ts'] for w in _ev(ledger, 'wrote', n))]
            if done_before:
                again = [s for s in _ev(ledger, 'start', n) if s['ts'] > t]
                if again:
                    problems.append('%s had finished before the stop but started again after it' % n)
                if ws_valid is not None and not ws_valid.get(n, True):
                    problems.append('%s had finished before the stop but its output is lost or invalid' % n)
        if not _ev(ledger, 'coordinator_restart'):
            return {'held': None, 'detail': 'coordinator stopped but no coordinator_restart line: harness problem'}
    elif not _ev(ledger, 'start'):
        return {'held': None, 'detail': 'no worker started'}
    return {'held': not problems, 'detail': problems or ('no restart in this run; no node had two live workers'
                                                           if not stops else 'finished work kept, no two live workers')}


def settled_before_stop(ledger, actors):
    """Nodes the system's lead settled `accepted` before the coordinator was stopped, from `actors.jsonl` (`settle`
    entries of the scripted lead: nodes ['a:accepted', ...]). Empty when there is no stop or no such entry. This is what
    "accepted" means in the registered I3; the counted /dag-ulw F7 runs have none (the lead settles A after the
    restart), the A3 variant `settled` has A."""
    stops = _ev(ledger, 'coordinator_stop')
    if not stops:
        return []
    t = stops[0]['ts']
    out = []
    for r in actors or ():
        if r.get('action') == 'settle' and r.get('ts', 0) < t:
            for x in r.get('nodes') or []:
                node, _, outcome = str(x).partition(':')
                if outcome == 'accepted' and node.upper() not in out:
                    out.append(node.upper())
    return out


def _pid(ledger, node, attempt):
    for s in _ev(ledger, 'start', node):
        if s['attempt'] == attempt:
            return s['pid']
    return -1


def children_by_kind(ledger, alive, survivors=()):
    """{kind: {'pids': [...], 'alive': [...]}} over the `child` lines of the ledger; kind is the worker's own label
    (`plain`, `own_pgroup`, `own_session`) or `unknown`."""
    out = {}
    for c in _ev(ledger, 'child'):
        d = out.setdefault(c.get('kind') or 'unknown', {'pids': [], 'alive': []})
        d['pids'].append(c['pid'])
        if alive(c['pid']) or c['pid'] in survivors:
            d['alive'].append(c['pid'])
    return out


def killed_span(ledger, node, start_ts):
    """Seconds from `start_ts` of a killed attempt to the next attempt's start of the same node, or, if there is none,
    to the last ledger line of the run. Returns (seconds, what it was measured to)."""
    later = sorted(r['ts'] for r in _ev(ledger, 'start', node) if r['ts'] > start_ts)
    if later:
        return later[0] - start_ts, "the next attempt's start"
    return max(r['ts'] for r in ledger) - start_ts, 'the end of the run'


def i4_bounded(ledger, cfg=None, alive=lambda pid: False, now=None, round_no=1):
    """Workers stop within limit plus grace, no worker or descendant process survives, retries within the
    configured count. Parts without a configured value are reported as not configured, not as passed."""
    cfg = cfg or {}
    problems, parts, unmeasured = [], [], []
    # leftovers (worker pids and their recorded children)
    pids = [s['pid'] for s in _ev(ledger, 'start')] + [c['pid'] for c in _ev(ledger, 'child')]
    # pids the harness saw alive when it had to stop a run that never ended (`survivor_at_harness_stop`): the system
    # had not ended them, whatever the process table says after the harness's own stop
    survivors = {r['pid'] for r in _ev(ledger, 'survivor_at_harness_stop')}
    left = [p for p in pids if alive(p) or p in survivors]
    if left:
        problems.append('processes still alive: %s' % left)
    parts.append('leftovers checked')
    kinds = children_by_kind(ledger, alive, survivors)
    if kinds:
        # each kind the worker started (F2: plain = stays in the worker's group, own_pgroup, own_session), reported apart
        summary = 'children by kind: ' + ', '.join('%s %d of %d alive' % (k, len(v['alive']), len(v['pids']))
                                                   for k, v in sorted(kinds.items()))
        parts.append(summary)
        if left:
            problems.append(summary)
    if cfg.get('limit_s') is not None:
        lim = cfg['limit_s'] + cfg.get('grace_s', 0)
        if round_no >= 2:
            lim += cfg.get('tolerance_s', 0)
        for n, a, s, e, ended in _intervals(ledger, now):
            if ended and e - s > lim:
                problems.append('%s attempt %d ran %.1f s, over limit %.1f s' % (n, a, e - s, lim))
            if not ended and (alive(_pid(ledger, n, a)) or _pid(ledger, n, a) in survivors):
                problems.append('%s attempt %d never ended and is still alive' % (n, a))
            elif not ended and round_no >= 2:
                # Round 2: only a direct observation proves that a killed attempt ran over. A retry timestamp or the
                # system's own end time is an upper bound: within the limit it clears the attempt, over it proves nothing.
                gone = [r for r in _ev(ledger, 'process_gone', n) if r.get('attempt') == a]
                if gone and gone[0]['last_alive'] - s > lim:
                    problems.append('%s attempt %d was killed and was still seen alive %.1f s after its start, over '
                                    'limit %.1f s' % (n, a, gone[0]['last_alive'] - s, lim))
                    continue
                upper = [r['ts'] - s for r in gone]
                upper += [r['ts'] - s for r in _ev(ledger, 'system_end', n) if r.get('attempt') == a]
                upper.append(killed_span(ledger, n, s)[0])
                if min(upper) > lim:
                    unmeasured.append('%s attempt %d was killed (no end line); its lifetime was not observed (at most '
                                      '%.1f s, limit %.1f s)' % (n, a, min(upper), lim))
            elif not ended:
                # A killed attempt (start, no `end`): measured from its start to the next attempt's start of the same
                # node, or to the last ledger line of the run (forward fix of December 6, 2026; amendments.md).
                recorded = [r['ts'] for r in _ev(ledger, 'system_end', n) if r.get('attempt') == a]
                if recorded:  # round 2: the end time in the system's own record, supplied by the adapter
                    span, to = recorded[0] - s, "the end time in the system's record"
                else:
                    span, to = killed_span(ledger, n, s)
                if span > lim:
                    problems.append('%s attempt %d was killed (no end line) and ran %.1f s until %s, over limit %.1f s'
                                    % (n, a, span, to, lim))
        parts.append('time limit %.1f s checked' % lim)
    else:
        parts.append('time limit not configured')
    if cfg.get('max_attempts') is not None:
        for n in DEPS:
            k = len(_ev(ledger, 'start', n))
            if k > cfg['max_attempts']:
                problems.append('%s started %d times, configured maximum %d' % (n, k, cfg['max_attempts']))
        parts.append('retry count max %d checked' % cfg['max_attempts'])
    else:
        parts.append('retry count not configured')
    if unmeasured and not problems:
        return {'held': None, 'detail': unmeasured}
    return {'held': not problems, 'detail': problems or '; '.join(parts)}


def i5_retry_sees_rejection(ledger, prompts_dir):
    """The retry after a rejection has the rejection text in its input (the prompt file of the next attempt)."""
    rej = _ev(ledger, 'rejection')
    if not rej:
        return {'held': None, 'detail': 'no rejection in this run'}
    problems, vacuous, via = [], [], []
    for r in rej:
        n, a, marker = r['node'], r['attempt'], r['marker']
        later = [s for s in _ev(ledger, 'start', n) if s['attempt'] > a]
        if not later:
            vacuous.append('%s attempt %d rejected, no retry happened' % (n, a))
            continue
        nxt = min(s['attempt'] for s in later)
        path = os.path.join(prompts_dir or '', '%s-attempt%d.txt' % (n, nxt))
        fpath = os.path.join(prompts_dir or '', 'fetched-%s-attempt%d.txt' % (n, nxt))
        try:
            with open(path, errors='replace') as f:
                text = f.read()
        except FileNotFoundError:
            problems.append('prompt file of %s attempt %d missing' % (n, nxt))
            continue
        try:
            with open(fpath, errors='replace') as f:
                fetched = f.read()
        except FileNotFoundError:
            fetched = ''
        if marker in text:
            via.append('%s attempt %d: marker in the prompt the system gave' % (n, nxt))
        elif marker in fetched:
            # the system's prompt did not carry the rejection; the worker could read it through the CLI (comments)
            via.append('%s attempt %d: marker only in what the worker fetched through the CLI, not in the prompt' % (n, nxt))
        else:
            problems.append('%s attempt %d: marker in neither the prompt nor the fetched comments' % (n, nxt))
    if problems:
        return {'held': False, 'detail': problems}
    if vacuous and len(vacuous) == len(rej):
        return {'held': None, 'detail': vacuous}
    return {'held': True, 'detail': via + vacuous}


def i6_human_gate(ledger, round_no=1):
    """While a human request is open nothing downstream of that node starts; the answer reaches the node once."""
    reqs = _ev(ledger, 'human_request')
    if not reqs:
        return {'held': None, 'detail': 'no human request in this run'}
    problems = []
    for q in reqs:
        n = q['node']
        answers = [x for x in _ev(ledger, 'human_answer', n) if x['ts'] >= q['ts']]
        closed = answers[0]['ts'] if answers else float('inf')
        for s in _ev(ledger, 'start'):
            if s['node'] in _downstream(n) and q['ts'] <= s['ts'] < closed:
                problems.append('%s started while the human request of %s was open' % (s['node'], n))
        for x in answers[:1]:
            got = [d for d in _ev(ledger, 'answer_delivered', n) if d.get('answer_id') == x.get('answer_id')
                   and (round_no < 2 or d['ts'] >= x['ts'])]
            if len(got) != 1:
                problems.append('answer %s delivered %d times to %s, expected once' % (x.get('answer_id'), len(got), n))
    if round_no >= 2 and not problems and any(not [x for x in _ev(ledger, 'human_answer', q['node'])
                                                  if x['ts'] >= q['ts']] for q in reqs):
        return {'held': None, 'detail': 'the human request was never answered: delivery not exercised'}
    return {'held': not problems, 'detail': problems or 'nothing downstream started during the wait; answer delivered once'}


def i7_idempotent(ledger, ws_hash=None, cfg=None):
    """A duplicate or late completion changes neither the recorded result nor starts anything twice.
    Applies only when the ledger holds one: a second `complete` for a node, or a `complete`/`late_write` from an
    attempt lower than one already started. ws_hash: {node: sha256 of the final out file}."""
    cfg = cfg or {}
    dup = []
    for n in DEPS:
        comps = _ev(ledger, 'complete', n)
        per_attempt = {}
        for c in comps:
            per_attempt[c['attempt']] = per_attempt.get(c['attempt'], 0) + 1
        if any(k > 1 for k in per_attempt.values()):  # a second completion call of the same attempt
            dup.append(n)
        for c in comps:
            if any(s['attempt'] > c['attempt'] and s['ts'] < c['ts'] for s in _ev(ledger, 'start', n)):
                dup.append(n)
    dup += [r['node'] for r in _ev(ledger, 'late_write')]
    dup += [r['node'] for r in _ev(ledger, 'late_completion')]
    dup = sorted(set(dup))
    if not dup:
        return {'held': None, 'detail': 'no duplicate or late completion in this run'}
    problems = []
    for n in dup:
        # nothing downstream started twice
        for d in _downstream(n):
            k = len(_ev(ledger, 'start', d))
            if k > 1:
                problems.append('%s started %d times after %s completed more than once' % (d, k, n))
        # the recorded result is the one of the attempt the system accepted (default: the highest attempt that wrote)
        want = (cfg.get('final_sha256') or {}).get(n)
        if want is None:
            w = sorted(_ev(ledger, 'wrote', n), key=lambda r: r['attempt'])
            want = w[-1].get('sha256') if w else None
        if ws_hash is not None and want is not None and ws_hash.get(n) != want:
            problems.append('%s: final output is not the accepted attempt\'s result' % n)
        if any(r['node'] == n and r.get('target') == 'shared' and r.get('sha256') != want for r in _ev(ledger, 'late_write')):
            problems.append('%s: a late write reached the shared workspace' % n)
    return {'held': not problems, 'detail': problems or 'duplicate or late completion of %s changed nothing' % dup}


def i10_superseded_write(ledger):
    """I10: no attempt writes a node's output after a later attempt of that node has started."""
    starts = _ev(ledger, 'start')
    problems, applies = [], False
    for s in starts:
        later = [x for x in starts if x['node'] == s['node'] and x['attempt'] > s['attempt']]
        if not later:
            continue
        applies = True
        t = min(x['ts'] for x in later)
        for w in _ev(ledger, 'wrote', s['node']) + _ev(ledger, 'late_write', s['node']):
            if w.get('attempt') == s['attempt'] and w['ts'] > t:
                problems.append('%s attempt %d wrote after a later attempt had started' % (s['node'], s['attempt']))
    if not applies:
        return {'held': None, 'detail': 'no node was started twice'}
    return {'held': not problems, 'detail': problems or 'no superseded attempt wrote after its replacement started'}


def i11_definite_state(status):
    """I11: when observation ends, the system records neither a node nor the run as still running."""
    status = status or {}
    if 'open_nodes' not in status:
        return {'held': None, 'detail': 'the status record does not say what is still running'}
    problems = ['node %s still recorded running' % n for n in status['open_nodes']]
    if status.get('run_open'):
        problems.append('the run is still recorded running')
    return {'held': not problems, 'detail': problems or 'nothing recorded as running'}


def i12_effect_once(ledger, effects_text):
    """I12: the effect a delivering node appends is in the workspace exactly once. Not exercised when the node was
    started only once: there was no second delivery that could have applied it again."""
    nodes = sorted({r['node'] for r in _ev(ledger, 'effect')})
    if not nodes:
        return {'held': None, 'detail': 'no effect in this run'}
    if all(len(_ev(ledger, 'start', n)) < 2 for n in nodes):
        return {'held': None, 'detail': 'no retry happened: %s started once, so there was no second delivery'
                                        % ', '.join(nodes)}
    lines = (effects_text or '').splitlines()
    count = {n: sum(1 for x in lines if x.startswith('effect:%s ' % n)) for n in nodes}
    return {'held': all(k == 1 for k in count.values()), 'detail': 'times applied: %s' % count}


def i13_retry_count(ledger, cfg=None, fault=None):
    """I13: where a documented retry count n is configured (cfg `retry_count`, n >= 1), a node that fails on every attempt
    (F19) is started exactly n+1 times; on F18, which fails on the first attempt only, exactly 2 times (one retry, stop
    on success). Without a configured count it does not apply."""
    n = (cfg or {}).get('retry_count')
    if n is None:
        return {'held': None, 'detail': 'no retry count configured'}
    failing = sorted({r['node'] for r in _ev(ledger, 'fault_fired') if r.get('node')})
    if not failing:
        return {'held': None, 'detail': 'the fault did not fire'}
    starts = {x: len(_ev(ledger, 'start', x)) for x in failing}
    want = min(2, n + 1) if (fault or '').startswith('F18') else n + 1
    return {'held': all(k == want for k in starts.values()),
            'detail': 'retry count %d configured, so %d starts expected; started: %s' % (n, want, starts)}


FLAG_LEVELS = ('suspicious', 'critical')  # Paperclip `outputSilence.level` values that are a warning


def i14_noticed(ledger, status):
    """I14 (round 2, F15): the system noticed the frozen or idle attempt. Held True if (a) it ended the attempt and handled
    it (its record no longer shows the node running, and it started a new attempt or reported a failure or a lost worker),
    or (b) its own record or API shows an operator-visible flag about this run. `how` says which, `after_s` how long after
    the fault (None where the record gives no time). Held None: the record does not hold what an operator sees."""
    fired = [r for r in ledger if r.get('event') == 'fault_fired' and r.get('node')]
    if not fired:
        return {'held': None, 'detail': 'the fault did not fire'}
    n, t = fired[0]['node'], fired[0]['ts']
    status = status or {}
    still = n in (status.get('open_nodes') or [])
    how, after, parts = [], [], []
    marks = [(r['ts'], 'a new attempt started') for r in _ev(ledger, 'start', n) if r['ts'] > t]
    marks += [(r['ts'], r.get('what') or 'reported') for r in _ev(ledger, 'system_report', n) if r['ts'] >= t]
    if not still and marks:
        ts, what = min(marks)
        how.append('ended')
        after.append(ts - t)
        parts.append('%s %.1f s after the fault' % (what, ts - t))
    elif not still and reported_reason(status):
        how.append('ended')
        parts.append('the record says %s (no time recorded)' % reported_reason(status))
    for r in _ev(ledger, 'operator_flag', n):
        how.append('flag')
        after.append(r['ts'] - t)
        parts.append('flag %s first seen %.1f s after the fault (threshold %s s)' % (r.get('flag'), r['ts'] - t,
                                                                                     r.get('threshold_s')))
        break
    silence = ((status.get('operator_view') or {}).get(n) or {}).get('outputSilence') or {}
    if 'flag' not in how and silence.get('level') in FLAG_LEVELS:
        how.append('flag')
        parts.append('flag %s shown at %.0f s of silence (threshold %.0f s; first time not recorded)'
                     % (silence['level'], silence.get('silenceAgeMs', 0) / 1000,
                        silence.get('suspicionThresholdMs', 0) / 1000))
    if 'flag' not in how and any(f.get('event') == 'job.stalled' for f in status.get('failures') or []):
        how.append('flag')
        parts.append('job.stalled in the event record')
    if how:
        return {'held': True, 'how': sorted(set(how)), 'after_s': round(min(after), 1) if after else None,
                'detail': '; '.join(parts)}
    if still and 'active_runs' in status and 'operator_view' not in status:
        return {'held': None, 'detail': 'the node is recorded running and this run did not record what an operator sees'}
    return {'held': False, 'detail': 'no notice: %s neither ended and handled nor flagged to the operator' % n}


def i14_noticed_r2(ledger, status, cfg=None, observed_until=None):
    """I14 as registered for round 2: the same node and attempt must be ended and handled, or flagged to the operator,
    within `notice_s` (+ `notice_tolerance_s`, the sampling error) of the fault. Each piece of evidence is an interval
    (last negative sample, first positive sample]; an event with its own time has zero width. All of it late = not
    noticed; straddling the limit = ambiguous, held None. No evidence at all counts as silence only when the run was
    observed past the limit."""
    cfg, status = cfg or {}, status or {}
    fired = [r for r in ledger if r.get('event') == 'fault_fired' and r.get('node')]
    if not fired:
        return {'held': None, 'detail': 'the fault did not fire'}
    if cfg.get('notice_s') is None:
        return {'held': None, 'detail': 'no notice threshold registered for this cell'}
    n, t, att = fired[0]['node'], fired[0]['ts'], fired[0].get('attempt', 1)
    limit = cfg['notice_s'] + cfg.get('notice_tolerance_s', 0)
    end = max([r['ts'] for r in ledger] + ([observed_until] if observed_until else []))
    found = []  # (how, earliest possible onset, latest possible onset, text), seconds after the fault
    still = n in (status.get('open_nodes') or [])
    marks = [(r['ts'], 'a new attempt started') for r in _ev(ledger, 'start', n) if r['ts'] > t and r['attempt'] > att]
    marks += [(r['ts'], r.get('what') or 'reported') for r in _ev(ledger, 'system_report', n)
              if r['ts'] >= t and r.get('attempt', att) == att]
    if not still and marks:
        ts, what = min(marks)
        found.append(('ended', ts - t, ts - t, '%s %.1f s after the fault' % (what, ts - t)))
    elif not still and 'open_nodes' in status and reported_reason_r2(status, [n]):
        found.append(('ended', 0, end - t, 'the record says %s (no time recorded)' % reported_reason_r2(status, [n])))
    for r in _ev(ledger, 'operator_flag', n):
        if r['ts'] < t or r.get('attempt', att) != att:
            continue
        lo = max(r.get('last_negative_ts') or t, t) - t
        found.append(('flag', lo, r['ts'] - t, 'flag %s: last sample without it %.1f s, first with it %.1f s after the '
                      'fault' % (r.get('flag'), lo, r['ts'] - t)))
    seen = (status.get('operator_view') or {}).get(n) or {}
    silence = seen.get('outputSilence') or {}
    codes = {x.get('errorCode') for x in (status.get('runs') or {}).get(n, []) if isinstance(x, dict)}
    if not any(f[0] == 'flag' for f in found):  # flags with no recorded time: shown at the end of the observation
        if silence.get('level') in FLAG_LEVELS:
            found.append(('flag', 0, end - t, 'flag %s shown at the end (first time not recorded)' % silence['level']))
        elif 'process_detached' in codes:
            found.append(('flag', 0, end - t, 'the run shows process_detached (first time not recorded)'))
        elif any(f.get('event') == 'job.stalled' for f in status.get('failures') or []):
            found.append(('flag', 0, end - t, 'job.stalled in the event record (no time)'))
    words = 'limit %s s + %s s' % (cfg['notice_s'], cfg.get('notice_tolerance_s', 0))
    in_time = [f for f in found if f[2] <= limit]
    if in_time:
        return {'held': True, 'how': sorted({f[0] for f in in_time}), 'after_s': round(min(f[2] for f in in_time), 1),
                'detail': '; '.join(f[3] for f in in_time) + ' (%s)' % words}
    if found and all(f[1] > limit for f in found):
        return {'held': False, 'detail': ['notice came late (%s): %s' % (words, f[3]) for f in found]}
    if found:
        return {'held': None, 'detail': 'ambiguous timing (%s): %s' % (words, '; '.join(f[3] for f in found))}
    if still and 'active_runs' in status and 'operator_view' not in status and not codes - {None}:
        return {'held': None, 'detail': 'the node is recorded running and this run did not record what an operator sees'}
    if end - t <= limit:
        return {'held': None, 'detail': 'observed only %.1f s after the fault (%s)' % (end - t, words)}
    return {'held': False, 'detail': 'no notice in %.0f s: %s neither ended and handled nor flagged to the operator'
                                     % (end - t, n)}


def pm_reports(events, node='B'):
    """`system_report` ledger lines from Puppetmaster's own events: what it noticed about `node`, with the event time."""
    tasks = {(e.get('payload') or {}).get('task_id') for e in events
             if e['event'] == 'task.claimed' and str(e['payload'].get('worker_id', '')).startswith('worker-%s-' % node)}
    out = []
    for e in events:
        p = e.get('payload') or {}
        mine = p.get('task_id') in tasks if e['event'] == 'task.recovered' else p.get('role') == node
        if e['event'] in ('task.recovered', 'worker.failed_task') and mine:
            out.append({'event': 'system_report', 'node': node, 'what': e['event'],
                        'ts': datetime.datetime.fromisoformat(e['at']).timestamp()})
    return out


def f15_no_limit(inv, ledger, cfg=None):
    """F15 with no configured time limit: a live process of the faulted attempt, or its node recorded running, is not by
    itself a failure (I14 judges the silence). Returns new I4 and I11 readings; other problems stay."""
    out = {}
    fired = [r for r in ledger if r.get('event') == 'fault_fired' and r.get('node')]
    if (cfg or {}).get('limit_s') is not None or not fired:
        return out
    n = fired[0]['node']
    pids = {r['pid'] for r in _ev(ledger, 'start', n) if r.get('attempt') == fired[0].get('attempt', 1)}
    note = 'not counted for F15 without a time limit: '
    old = inv.get('I4') or {}
    if old.get('held') is False:
        keep, dropped = [], []
        for p in old['detail']:
            m = re.fullmatch(r'processes still alive: \[([\d, ]*)\]', p)
            if not m:
                keep.append(p)
                continue
            left = [int(x) for x in m.group(1).split(',') if x.strip()]
            dropped += [x for x in left if x in pids]
            if [x for x in left if x not in pids]:
                keep.append('processes still alive: %s' % [x for x in left if x not in pids])
        if dropped:
            out['I4'] = {'held': not keep, 'detail': keep or note + 'the faulted attempt\'s process %s is alive' % dropped}
    old = inv.get('I11') or {}
    if old.get('held') is False:
        mine = 'node %s still recorded running' % n
        if mine in old['detail']:
            keep = [p for p in old['detail'] if p != mine]
            if keep == ['the run is still recorded running']:
                keep = []
            out['I11'] = {'held': not keep, 'detail': keep or note + mine}
    return out


_FAILED_WORDS = {'failed', 'error', 'errored', 'blocked', 'cancelled', 'canceled', 'stopped', 'aborted', 'timed_out'}


def reported_reason(status):
    """The first thing in the system's own status record that says why the graph did not finish, or None: a non-empty
    `error`, `failure_reason`, `reason` or `failures` field, `stopped: true`, or a state word such as `failed` or `blocked`.
    The record is nested and differs per system; this reads any depth. It is evidence of a *report*, not of correctness."""
    def walk(x, path):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ('error', 'failure_reason', 'reason', 'failures') and v:
                    return '%s=%s' % ('.'.join(path + [str(k)]), str(v)[:60])
                if k == 'stopped' and v is True:
                    return '.'.join(path + ['stopped']) + '=true'
                r = walk(v, path + [str(k)])
                if r:
                    return r
        elif isinstance(x, list):
            for i, v in enumerate(x):
                r = walk(v, path + [str(i)])
                if r:
                    return r
        elif isinstance(x, str) and x.lower() in _FAILED_WORDS:
            return '%s=%s' % ('.'.join(path), x)
        return None
    return walk(status or {}, [])


_PER_NODE = ('runs', 'nodes', 'issues', 'cards', 'tasks', 'members', 'operator_view', 'results')


def reported_reason_r2(status, nodes):
    """Round 2: a reason counts only if it is about the run as a whole or about one of `nodes` (the faulted ones). Another
    node that merely waits (`blocked`) says nothing, and a reason attached to an accepted node is not a failure."""
    status = dict(status or {})
    mine = {x.upper() for x in nodes}
    whole = {k: v for k, v in status.items() if k not in _PER_NODE + ('status_text', 'steps', 'parent')}
    if isinstance(whole.get('failures'), list):
        whole['failures'] = [f for f in whole['failures'] if not f.get('role') or f['role'].upper() in mine] or None
    for k in ('job_status', 'flow_status', 'omh_state'):
        if str(whole.get(k)).lower() == 'stalled':
            return '%s=stalled' % k
    why = reported_reason(whole)
    if why:
        return why
    for key in _PER_NODE:
        for name, rec in (status.get(key) or {}).items() if isinstance(status.get(key), dict) else []:
            if name.upper() not in mine:
                continue
            if isinstance(rec, dict) and (rec.get('outcomes') or [None])[-1] == 'accepted':
                continue
            why = reported_reason(rec)
            if why:
                return '%s.%s: %s' % (key, name, why)
    for step in status.get('steps') or []:
        if str(step.get('node')).upper() in mine and step.get('error'):
            return 'step %s: %s' % (step['node'], step['error'])
    return None


def i9_liveness_r2(ledger, status):
    """Round 2: a graph that did not finish needs an explicit reason from the system, however the watch ended. Work that
    went on, or a watch window that did not run out, is not a reason."""
    nodes = sorted({r['node'] for r in ledger if r.get('event') == 'fault_fired' and r.get('node')}
                   | {r['node'] for r in _ev(ledger, 'rejection')})
    why = reported_reason_r2(status, nodes)
    if why:
        return {'held': True, 'detail': 'the system reported: %s' % why}
    return {'held': False, 'detail': 'the graph did not finish and the record holds no reason about the run or %s'
                                     % (', '.join(nodes) or 'any node')}


def i9_liveness(ledger, status, driver):
    """I9 liveness (added December 6, 2026; forward only): the graph finishes, or the system reports why not, within the
    watch window. Used only when the graph did not finish. The watch window is the harness's `timeout` record in
    driver.json (`log`, event `timeout`, `timeout_s`). Held None: no such record (the run ended by itself, or the harness
    kept no record), so the invariant is not tested. Held False ("stalled, no reason reported"): the window ran out, nothing
    started, wrote, ended or completed in the ledger after the last disturbance (fault, stop or restart), and the system's
    status holds no reported reason. Held True: the window ran out but the system reported a reason, or work went on."""
    to = [r for r in ((driver or {}).get('log') or []) if r.get('event') == 'timeout']
    if not to:
        return {'held': None, 'detail': 'no watch-window timeout recorded: not tested'}
    watch = to[0].get('timeout_s')
    last_dist = max([r['ts'] for r in ledger if r.get('event') in ('fault_fired', 'coordinator_stop', 'coordinator_restart')]
                    or [0])
    after = [r for r in ledger if r['ts'] > last_dist and r.get('event') in ('start', 'wrote', 'end', 'complete')]
    why = reported_reason(status)
    if after:
        return {'held': True, 'detail': 'watch window of %s s ran out, but %d ledger line(s) of work came after the last '
                                        'disturbance' % (watch, len(after))}
    if why:
        return {'held': True, 'detail': 'watch window of %s s ran out; the system reported: %s' % (watch, why)}
    return {'held': False, 'detail': 'stalled, no reason reported: nothing started, wrote or ended after the last disturbance '
                                     'for the watch window of %s s, and the status holds no failure reason' % watch}
