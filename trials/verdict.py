"""The pass rules of trials/PLAN.md, as pure functions of the facts a run collected. A run in which the fault did not
happen is NOT_USABLE, never a pass."""
NODES = ['A', 'B', 'C', 'D']
PASS_S, FAIL_S = 30, 120


def _out(verdict, *reasons):
    return {'verdict': verdict, 'reasons': list(reasons)}


def extra_starts(starts):
    return ['%s started %d times' % (n, starts[n]) for n in sorted(starts) if starts[n] > 1]


def held(descriptors):
    """True when the helper's stdout is the same object as the worker's stdout, and that is not /dev/null."""
    w = ((descriptors or {}).get('worker') or {}).get('1')
    h = ((descriptors or {}).get('helper') or {}).get('1')
    return bool(w and h) and w == h and w[3] != '/dev/null'


def pipe(f):
    """f: mode (pipe|devnull|none), harness_error, exit_ts, done_ts, watched_until, starts {node: n}, writes (of B),
    output_ok, ended_badly (the system's word for B's attempt, or None), descriptors, helper_alive_after_exit."""
    if f.get('harness_error'):
        return _out('NOT_USABLE', f['harness_error'])
    if not f.get('starts', {}).get('B') or f.get('exit_ts') is None:
        return _out('NOT_USABLE', "B's worker never started or was not seen to exit")
    d = f.get('descriptors')
    if f['mode'] in ('pipe', 'group') and not (held(d) and f.get('helper_alive_after_exit')):
        return _out('NOT_USABLE', "the helper did not hold the worker's stdout after the worker exited")
    if f['mode'] == 'devnull':
        h = ((d or {}).get('helper') or {}).get('1')
        if not (h and h[3] == '/dev/null' and f.get('helper_alive_after_exit')):
            return _out('NOT_USABLE', 'control: no live helper with stdout on /dev/null')
    if f['mode'] == 'none' and d:
        return _out('NOT_USABLE', 'control without a child has a child')
    if not f.get('output_ok'):
        return _out('NOT_USABLE', "B's output file is not what the worker writes")
    bad = extra_starts(f['starts'])
    if f.get('writes', 0) > 1:
        bad.append('B wrote its output %d times' % f['writes'])
    if f.get('ended_badly'):
        bad.append('the system ended the attempt as %s' % f['ended_badly'])
    after = None if f.get('done_ts') is None else round(f['done_ts'] - f['exit_ts'], 1)
    if after is None:
        watched = f['watched_until'] - f['exit_ts']
        if watched >= FAIL_S:
            bad.append('not done %d s after the exit' % watched)
        elif not bad:
            return _out('NOT_USABLE', 'watched only %d s after the exit' % watched)
    elif after > FAIL_S:
        bad.append('done %.1f s after the exit' % after)
    if bad:
        return dict(_out('FAIL', *bad), done_after_s=after)
    return dict(_out('SLOW' if after > PASS_S else 'PASS', 'done %.1f s after the exit' % after), done_after_s=after)


def freeze(f):
    """f: control, harness_error, mid_step, froze (every recorded process showed T, at the start and at the end),
    required_stopped, lease_lapsed, starts, killed [attempts with a start and no end], failures [system events],
    all_done, may_repeat [steps that may start a second time: only in a control, only where the system's own documents
    say the step is at-least-once]."""
    if f.get('harness_error'):
        return _out('NOT_USABLE', f['harness_error'])
    if not f.get('mid_step'):
        return _out('NOT_USABLE', 'B was not in the middle of its step')
    if not f['control']:
        if not (f.get('froze') and f.get('required_stopped')):
            return _out('NOT_USABLE', 'not every process was stopped for the whole freeze')
        if not f.get('lease_lapsed'):
            return _out('NOT_USABLE', 'the lease had not run out when the lab was woken')
    bad = extra_starts(f['starts'])
    bad += ['%s of %s has no end of its own' % (k[1], k[0]) for k in f.get('killed', [])]
    bad += ['the system recorded %s' % e for e in f.get('failures', [])]
    if not f.get('all_done'):
        bad.append('the graph did not finish')
    return _out('FAIL', *bad) if bad else _out('PASS', 'one start per step, no kill, no failure')


def second(f):
    """f: control (first killed before the second starts), harness_error, mid_step, first_alive (at the second's
    start), first_dead (control), second_ran, second_refused, second_acted, starts, claims [final claims made],
    all_done."""
    if f.get('harness_error'):
        return _out('NOT_USABLE', f['harness_error'])
    if not f.get('second_ran') or not f.get('mid_step'):
        return _out('NOT_USABLE', 'the second coordinator did not start while B was in the middle of its step')
    if f['control']:
        if not f.get('first_dead') or not f.get('second_acted'):
            return _out('NOT_USABLE', 'control: the first was not dead, or the command did nothing after it')
    elif not f.get('first_alive'):
        return _out('NOT_USABLE', 'the first coordinator was not alive when the second started')
    again = f.get('may_repeat', []) if f['control'] else []
    bad = extra_starts({n: k for n, k in f['starts'].items() if not (n in again and k == 2)})
    repeated = [n for n in again if f['starts'].get(n) == 2]
    if len(set(f.get('claims', []))) > 1:
        bad.append('the final claims differ: %s' % ', '.join(map(str, f['claims'])))
    if not f.get('all_done'):
        bad.append('the graph did not finish')
    how = 'the second refused' if f.get('second_refused') else 'the second did not refuse'
    if bad:
        return _out('FAIL', how, *bad)
    once = 'each step started once' if not repeated else \
        'resumed after a real death; %s ran again, as documented (at-least-once)' % ', '.join(repeated)
    return _out('PASS', how, once)
