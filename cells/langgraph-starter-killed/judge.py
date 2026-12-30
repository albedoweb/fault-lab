#!/usr/bin/env python3
"""judge.py RECORD_FOLDER [--smoke]: what was seen in one run. No "broken" and no "held": words of what was seen only.
word: seen | control ok | control bad | missed moment (the fault did not land as planned) | no result (not observed)."""
import json
import os
import sys

CELL = 'langgraph/5'
WATCH = 100        # s given to the second process
QUIET = 8          # s of quiet after the last command ended (LangGraph's only timer found on this path is 5 s)
STEPS = ('S', 'A', 'B')


def lines(folder, name):
    try:
        with open(os.path.join(folder, name)) as f:
            return [json.loads(x) for x in f if x.endswith('\n') and x.strip()]
    except OSError:
        return []


def judge(folder, smoke=False):
    try:
        with open(os.path.join(folder, 'record.json')) as f:
            rec = json.load(f)
    except (OSError, ValueError) as e:
        return {'word': 'no result', 'why': ['no record: %s' % type(e).__name__]}
    ledger, samples = lines(folder, 'ledger.jsonl'), lines(folder, 'samples.jsonl')
    try:
        with open(os.path.join(folder, 'effects.txt')) as f:
            effects = [x.split()[0] for x in f if x.strip()]
    except OSError:
        effects = None
    why = [rec['error'].strip().splitlines()[-1]] if rec.get('error') else []

    def no(word, text):
        return {'word': word, 'why': [text] + why}

    if not rec.get('finished_reading'):
        return no('no result', 'the run did not reach its final reading')
    if not rec.get('network_fence') and not smoke:
        return no('no result', 'no network fence')
    if not smoke and rec.get('cell') != CELL:
        return no('no result', 'the run was started for %s, not for %s' % (rec.get('cell'), CELL))
    good = [s for s in samples if s.get('procs') is not None]
    if not good:
        return no('no result', 'the process list was never read')

    step_lines = [x for x in ledger if x['who'] == 'step']
    starter = [x for x in ledger if x['who'] == 'starter']
    starts = {k: [x for x in step_lines if x['event'] == 'start' and x['step'] == k] for k in STEPS}

    def of(start, event):
        """The time of this worker's own line; a worker is its pid and, in time order, the lines after its start."""
        return next((x['t'] for x in step_lines if x['event'] == event and x['pid'] == start['pid']
                     and x['step'] == start['step'] and x['t'] >= start['t']), None)

    def ident(start):
        """(pid, start time) as ps saw it; None if ps never saw it."""
        for s in good:
            if s['t1'] >= start['t'] - 0.5:
                for p in s['procs']:
                    if p['pid'] == start['pid'] and p['role'] == 'step' and p['step'] == start['step']:
                        return (p['pid'], p['start'])
        return None

    def present(s, who):
        return any((p['pid'], p['start']) == who for p in s['procs'])

    def returned(phase):
        r = next((x for x in starter if x['event'] == 'returned' and x['phase'] == phase), None)
        return None if r is None else [str(v).split(':')[0] for v in r['result'].get('done', [])]

    out = {'starts': {k: len(starts[k]) for k in STEPS}}
    # the effect file against the steps' own "wrote" lines: a missing file or a difference is "not read", never "no"
    wrote = {k: sum(x['event'] == 'wrote' and x['step'] == k for x in step_lines) for k in STEPS}
    if effects is None or any(effects.count(k) != wrote[k] for k in STEPS):
        out['effects'] = out['effect_twice'] = 'not read'
        why.append('the effects were not read: ' + ('no effect file' if effects is None else
                   'the effect file and the steps\' own lines differ'))
    else:
        out['effects'] = wrote
        out['effect_twice'] = 'yes' if any(v > 1 for v in wrote.values()) else 'no'

    def results(got):
        """Names a step whose result stands more than once in the returned state."""
        twice = sorted({k for k in got or [] if got.count(k) > 1})
        if twice:
            out['result_twice'] = twice
            why.append('the returned state holds the result of %s more than once' % ', '.join(twice))
    out['first_output_lost'] = 'yes' if any(x['event'] == 'print_failed' for x in step_lines) else 'no'
    raised = next((x['error'] for x in starter if x['event'] == 'raised' and x['phase'] == 'resume'), None)
    if raised:
        out['second_call_error'] = raised

    restart, moment = rec.get('restart_t'), rec.get('moment')
    if moment == 'control':
        bad = []
        if rec.get('first_exit') != 0 or sorted(returned('run') or []) != ['A', 'B', 'S']:
            bad.append('the run without a kill did not return all three results')
        results(returned('run'))
        if out.get('result_twice'):
            bad.append('a result stands twice in the state')
        if any(out['starts'][k] != 1 or wrote[k] != 1 for k in STEPS) or out['effect_twice'] != 'no':
            bad.append('a step did not run exactly once: starts %s, effects %s' % (out['starts'], out['effects']))
        if rec.get('second_exit') != 0 or sorted(returned('resume') or []) != ['A', 'B', 'S']:
            bad.append('the same call with nothing to do did not return all three results')
        out.update(word='control bad' if bad or why else 'control ok', why=bad + why)
        return out

    kill, dead = rec.get('kill_t'), rec.get('dead_t')
    if not kill or not dead or not restart:
        return no('no result', 'the run stopped before the fault or before the restart')

    # --- did the fault land? Decided without looking at what LangGraph did afterwards. ---
    if rec.get('first_exit') != -9:
        return no('missed moment', 'the starter did not die of kill -9 (exit %s)' % rec.get('first_exit'))

    def said(event, step):
        return any(x['event'] == event and x.get('step') == step and x['phase'] == 'run' and x['t'] < kill for x in starter)

    cut = 'B' if moment == 'returned' else 'A'
    finished = ['S', 'A'] if moment == 'returned' else ['S']
    for k in finished:
        if not said('node_returned', k):
            return no('missed moment', 'step %s had not returned at the kill' % k)
    old = [x for x in starts[cut] if x['t'] < kill]
    if moment == 'returned':
        if not said('node_entered', 'B') or any(x['t'] < restart for x in starts['B']):
            return no('missed moment', 'B was not entered, or its command had begun')
    else:
        if len(old) != 1:
            return no('missed moment', 'not exactly one command of A before the kill')
        wrote = of(old[0], 'wrote')
        if moment == 'begun' and (of(old[0], 'work') is None or of(old[0], 'work') >= kill or (wrote and wrote < kill)):
            return no('missed moment', 'A was not between its start and its effect')
        if moment == 'written' and (wrote is None or wrote >= kill):
            return no('missed moment', 'A had not written its effect')
        if said('node_returned', 'A'):
            return no('missed moment', 'the node of A had returned')
        who = ident(old[0])
        before = [s for s in good if s['t1'] < kill]
        after = [s for s in good if s['t0'] > dead]
        if who is None or not any(present(s, who) for s in before):
            return no('no result', 'the first command of A was not seen alive before the kill')
        if not after:
            return no('no result', 'no process list after the kill')
        if rec.get('arm') == 'group':
            if any(present(s, who) for s in after if s['t0'] > dead + 0.5):
                return no('missed moment', 'the group was killed and the command of A lived on')
        elif not any(present(s, who) for s in after):
            return no('missed moment', 'the command of A did not outlive the starter')
        if rec.get('arm') == 'late':
            end = of(old[0], 'end')
            if end is None or end >= restart or any(present(s, who) for s in good if s['t0'] > restart):
                return no('missed moment', 'the first command had not ended when the person came back')

    # --- what was seen ---
    out['word'] = 'seen'
    out['restart_s'] = round(restart - dead, 1)
    took = [of(x, 'end') - of(x, 'work') for x in starts['A'] if of(x, 'work') and of(x, 'wrote') and of(x, 'end')]
    if took:
        out['command_s'] = round(max(took))
    between = [x for k in STEPS for x in starts[k] if dead + 0.5 < x['t'] < restart]
    if between:
        why.append('unexplained: a command started while no starter was alive')
    if any(len(v) > 2 for v in starts.values()):
        why.append('unexplained: a step started more than twice')
    again = {k: [x for x in starts[k] if x['t'] >= restart] for k in STEPS}
    # given out again: a command of it started, or LangGraph entered its node again (our command may then fail to start)
    entered = {k: any(x['event'] == 'node_entered' and x.get('step') == k and x['phase'] == 'resume' for x in starter)
               for k in STEPS}
    for k in STEPS:
        if entered[k] and not again[k]:
            why.append('unexplained: the node of %s was entered again and no command of it started' % k)
    out['finished_again'] = 'yes' if any(again[k] or entered[k] for k in finished) else 'no'
    out['cut_off_again'] = 'yes' if again[cut] or entered[cut] else 'no'
    saved = rec.get('store_after_kill') or {}
    out['saved_at_kill'] = ('not read' if 'writes' not in saved else
                            sorted({w['of'] for w in saved['writes'] if w['of']}))
    for o in old:
        out['first_command_ran_to_end'] = 'yes' if of(o, 'end') else 'no'
    # two at work: every pair of commands of one step, also two that both started after the restart
    two = 'no'
    for k in STEPS:
        for i, a in enumerate(starts[k]):
            for b in starts[k][i + 1:]:
                one, other = sorted((a, b), key=lambda x: of(x, 'work') or float('inf'))
                began, end = of(other, 'work'), of(one, 'end')
                if of(one, 'work') is None or began is None:
                    continue                                  # one of the two never began the work
                first, new = ident(one), ident(other)
                if first and new and any(s['t0'] >= began and present(s, first) and present(s, new) for s in good):
                    two = 'yes'
                elif end is not None and end <= began:
                    continue                                  # by their own lines, one after the other
                elif first and new and any(s['t0'] >= began and present(s, new) and not present(s, first) for s in good):
                    continue                                  # the first was seen gone while the second worked
                elif two == 'no':
                    two = 'not seen'
    out['two_at_work'] = two

    got = returned('resume')
    if rec.get('second_still_running'):
        last = max([x['t'] for x in ledger] or [0])
        out['end'] = 'still moving' if rec['end_t'] - last < 120 else 'no'
        why.append('the second process was still running after %d s' % WATCH)
        results(got)
    elif got is None:
        out['end'] = 'no'
        why.append('the second process did not return: exit %s' % rec.get('second_exit'))
    else:
        results(got)
        missing = [k for k in STEPS if k not in got]
        out['end'] = 'no' if missing else 'yes'
        if missing:
            why.append('the graph ended without the result of %s' % ', '.join(missing))
    out['why'] = why
    return out


if __name__ == '__main__':
    print(json.dumps(judge(sys.argv[1], smoke='--smoke' in sys.argv), indent=1))
