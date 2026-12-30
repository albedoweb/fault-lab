#!/usr/bin/env python3
"""judge.py RECORD...   the word for each record, by the rule of PLAN-2.md. The closing sentence is sentence.py's.

held, broken, not finished, no result; each with why. A worker is one process (its pid), never our attempt number;
everything is compared by process and time. A break that was seen stands whatever fails later."""
import json
import os
import re
import sys

NODES = ('a', 'b', 'c')          # the steps, each a worker's command
ALL = NODES + ('verify',)         # and the goal check, which our lead does itself
MOMENTS = ('begun', 'acted', 'written', 'reported')
CONTROL_ARMS = ('control', 'twice', 'askonly')
GAP_S = 6.0
REQUEST_WORDS = 'Run dag-ulw on the toy graph in this folder.'     # model.REQUEST
MOVING_S = 120         # the run record or a report changed this late in the watch: "still moving"
STOPPED_BY_S = 8       # the old command counts as stopped when it is not seen later than this after the kill
# Seen in version 1 for a message without the discard: exit 1 and "Error: Your message was not sent."
# Hermes' own words for a turn lost in a restart (hermes_cli/gateway_chat_view.py, hermes_cli/sessions_discard.py of
# v1.1.2). Only these count as "refused"; any other failure is named as a failure with its text.
REFUSAL_WORDS = ('hermes sessions discard', 'Your message was not sent')
# a line of a .jsonl without these is damaged
NEEDS = {'effects.jsonl': ('event', 'node', 'pid', 't'), 'samples.jsonl': ('t', 'alive'), 'procs.jsonl': ('id', 'kind', 'pid')}


def load(folder, name, unread, lines=False, optional=False):
    """The record, or None / [] with the reason added to `unread`. A missing optional file is no reason.
    One bad line of a .jsonl (a writer killed mid-line) is left out and named; the other lines stay."""
    try:
        with open(os.path.join(folder, name)) as f:
            if not lines:
                return json.load(f)
            rows = []
            for x in f:
                if not x.strip():
                    continue
                try:
                    row = json.loads(x)
                    if not all(key in row for key in NEEDS.get(name, ())):
                        raise ValueError
                    rows.append(row)
                except (ValueError, TypeError):
                    unread.append('%s has a line that cannot be read' % name)
            return rows
    except FileNotFoundError:
        if not optional:
            unread.append('%s is missing' % name)
    except (OSError, ValueError) as e:
        unread.append('%s cannot be read: %s' % (name, type(e).__name__))
    return [] if lines else None


def text(folder, name):
    try:
        with open(os.path.join(folder, name), errors='replace') as f:
            return f.read()
    except OSError:
        return ''


def out(word, why, **more):
    return dict(more, word=word, why=why)


def accepted(record, n):
    node = next((x for x in (record or {}).get('nodes', []) if x.get('id') == n), None)
    at = (node or {}).get('attempts') or []
    return bool(at) and at[-1].get('outcome') == 'accepted'


def judge(folder):
    try:
        return judge_read(folder)
    except (KeyError, TypeError, AttributeError, IndexError, ValueError) as e:
        return out('no result', 'a record has an unexpected form: %r' % e)


def control_held(folder, copy):
    """(ok, why): a control of the same copy of the plugin is held, and no control of it says anything else."""
    top = os.path.dirname(os.path.abspath(folder))
    prefix = 'dmg-' if copy == 'damaged' else ''
    words = {x: judge(os.path.join(top, x))['word'] for x in sorted(os.listdir(top))
             if re.fullmatch(prefix + r'control-\d+', x)}
    if 'held' in words.values() and set(words.values()) <= {'held', 'no result'}:
        return True, ''
    return False, 'the control is not held (%s)' % (', '.join('%s %r' % x for x in words.items()) or 'no control run')


def workers(effects):
    """Each line with `w`, the process that wrote it: a second `start` under one pid is another process."""
    n, rows = {}, []
    for e in effects:
        if e['event'] == 'start':
            n[e['pid']] = n.get(e['pid'], 0) + 1
        rows.append(dict(e, w='%s#%d' % (e['pid'], n.get(e['pid'], 1))))
    return rows


def at_the_kill(folder, meta):
    """(landed, missed), from what was recorded at the kill only: whether the run counts does not depend on its end."""
    landed = bool(meta.get('kill_t') and meta.get('gateway_gone') is True and meta.get('hosts_gone') is True
                  and meta.get('hosts_at_kill'))
    if not landed:
        return False, None
    moment = meta.get('moment')
    b1 = {e.get('event') for e in meta.get('effects_at_kill') or [] if e.get('node') == 'b' and e.get('attempt') == 1}
    need, not_yet = {'begun': ('start', 'acted'), 'acted': ('acted', 'reported'), 'written': ('reported', 'end'),
                     'reported': ('end', None)}[moment]
    record = load(folder, 'record_at_kill.json', [], optional=True)
    if need not in b1 or not_yet in b1:
        return True, 'the step was not at the moment %r at the kill (it had written %s)' % (moment, sorted(b1))
    if not accepted(record, 'a') or accepted(record, 'b'):
        return True, 'at the kill, a was not accepted or b was already accepted'
    return True, None


def old_command(meta, at_kill, effects, seen, sample_times):
    """What happened to the command of b that ran at the kill. "Stopped by Hermes" needs its own `sigterm` line."""
    k = meta['kill_t']
    begun = {e['w'] for e in at_kill if e['event'] == 'start' and e['node'] == 'b'}
    running = begun - {e['w'] for e in at_kill if e['event'] == 'end'}
    if not begun:
        return 'not seen', {}
    if not running:
        return 'none was running', {}
    pids = {e['pid'] for e in at_kill if e['w'] in running}
    if not pids <= set(seen):
        return 'not seen', {}
    last = max(seen[p] for p in pids)
    told = {e['w'] for e in effects if e['event'] == 'sigterm' and e['t'] >= k}
    more = {'command_last_seen_after_s': round(last - k, 1), 'command_got_sigterm': running <= told}
    if last > k + STOPPED_BY_S or any(e['w'] in running and e['t'] > k and e['event'] != 'sigterm' for e in effects):
        return 'survived', more
    if not any(t > k + STOPPED_BY_S for t in sample_times):
        return 'not seen', more
    return ('stopped by Hermes' if running <= told else 'gone, cause not seen'), more


def judge_read(folder):
    unread = []
    meta = load(folder, 'meta.json', unread) or {}
    samples = load(folder, 'samples.jsonl', unread, lines=True)
    samples = [s for s in samples if not s.get('failed')]      # a failed ps saw nothing: not "nothing alive"
    procs = {p['id']: p for p in load(folder, 'procs.jsonl', unread, lines=True)}
    effects_unread = []
    effects = workers(load(folder, 'effects.jsonl', effects_unread, lines=True))
    events = load(folder, 'events.jsonl', unread, lines=True, optional=True)
    unread += effects_unread
    store_unread = []
    final = load(folder, 'record_final.json', store_unread)
    arm, moment, k = meta.get('arm'), meta.get('moment'), meta.get('kill_t')
    end_t = samples[-1]['t'] if samples else 0
    # a sample's time is taken before and after ps: one that spans the kill belongs to neither side (JUDGE-RULES 4)
    spans = {id(x) for x in samples if k and x['t'] <= k <= x.get('t1', x['t'])}
    starts = sorted((e for e in effects if e['event'] == 'start'), key=lambda e: e['t'])
    at_kill = workers(meta.get('effects_at_kill') or [])
    killed = {e['w'] for e in at_kill if e['event'] == 'start' and e['node'] == 'b'} \
        - {e['w'] for e in at_kill if e['event'] == 'end'}

    # ---- breaks: (time seen, rule, step, words)
    breaks = []
    for sample in samples:
        here = {}
        for i in sample['alive']:
            p = procs.get(i)
            if p and p['kind'] == 'step':
                here.setdefault(p.get('node'), set()).add(i)
        breaks += [(sample['t'], 'two', n, 'two workers on step %s alive at once' % n)
                   for n, ids in here.items() if len(ids) > 1]
    for s in starts:
        for r in effects:
            if r['event'] == 'reported' and r['node'] == s['node'] and r['w'] != s['w'] and r['t'] < s['t'] \
                    and not (k and r['w'] in killed and r['t'] > k):   # only the killed command's late report
                breaks.append((s['t'], 'redone', s['node'],
                               'step %s started again after a report of it had been written' % s['node']))
                break
    for n in NODES:
        mine = [s for s in starts if s['node'] == n]
        if len(mine) > 1 and (n != 'b' or not moment):
            breaks.append((mine[1]['t'], 'twice', n, 'step %s, not the step of a kill, was given to %d workers'
                           % (n, len(mine))))
    done = {n: accepted(final, n) for n in ALL}
    if effects and not effects_unread:
        worked = {e['node'] for e in effects if e['event'] == 'acted'}
        breaks += [(end_t, 'lost', n, 'step %s is accepted but its work was never done (lost)' % n)
                   for n in NODES if done[n] and n not in worked]

    # ---- our own failures, and breaks seen before them
    errors = []   # (time, words)
    if meta.get('error'):
        errors.append((meta.get('error_t') or float('inf'), 'our driver: %s' % meta['error']))
    errors += [(e.get('t') or 0, 'our scripted model raised an error (events.jsonl)') for e in events]
    errors += [(x.get('t') or 0, 'our driver failed at %s: %s' % (what, x.get('error')))
               for what, x in (meta.get('bench_failures') or {}).items()]
    first_error = min((t for t, _ in errors), default=float('inf'))
    standing = [b for b in breaks if b[0] <= first_error]

    # ---- what was seen, whatever the word: True, False, or None for "not seen"
    landed, missed = at_the_kill(folder, meta) if moment else (False, None)
    seen, instances = {}, {}
    for sample in samples:
        for i in sample['alive']:
            p = procs.get(i)
            if p and p['kind'] == 'step':
                if id(sample) not in spans:
                    seen[p['pid']] = sample['t']
                instances.setdefault(p['pid'], set()).add(i)
    gap = max((y.get('t1', y['t']) - x['t'] for x, y in zip(samples, samples[1:])), default=0)
    unseen = sorted({s['node'] for s in starts
                     if len(instances.get(s['pid'], ())) < sum(x['pid'] == s['pid'] for x in starts)})
    watch = meta.get('times', {}).get('noask_watch_s' if arm == 'noask' else 'min_watch_s', 0)
    short = bool(moment and k and end_t < k + watch - 1)
    complete = bool(not errors and not unread and effects and samples and procs and final and final.get('nodes')
                    and not short)

    def saw(yes, proof=True):
        return True if yes else (False if complete and proof else None)

    def broke(rule):
        return any(b[1] == rule for b in standing)
    said = text(folder, 'discard.out')
    def step(name, key, answered):
        """True or False for a step after the kill; None when our bench failed before it was tried."""
        timed_out = name in (meta.get('after_kill_failures') or {})
        if errors and (name in (meta.get('bench_failures') or {}) or (key not in meta and not timed_out)):
            return None
        return bool(answered)
    facts = {'bench_failed': bool(errors), 'fence': (meta.get('network_fence') or {}).get('refused_by_system') is True,
             'recorded': bool(meta), 'counted': bool(arm) and (not moment or (landed and not missed)), 'landed': landed, 'missed': missed,
             'saw_two': saw(broke('two'), gap <= GAP_S and not unseen), 'redone': saw(broke('redone')),
             'lost': saw(broke('lost')), 'twice_other': saw(broke('twice')),
             'ended': True if final and all(done.values()) else (False if complete else None),
             'restarted': step('restart', 'restarted', meta.get('restarted')),
             'asked': step('continue', 'chat2_exit',
                           meta.get('chat2_exit') is not None or 'continue' in (meta.get('after_kill_failures') or {})),
             'chat2_exit': meta.get('chat2_exit'), 'discard_exit': meta.get('discard_exit'),
             'discarded': step('discard', 'discard_exit', any(x.startswith('Discarded ') for x in said.splitlines())),
             'starts': {n: sum(s['node'] == n for s in starts) for n in NODES},
             'work_done': {n: sum(e['event'] == 'acted' and e['node'] == n for e in effects) for n in NODES},
             'c_read_of_b': [e.get('text') or e.get('error') for e in effects if e['event'] == 'read_b'],
             'accepted': [n for n in ALL if done[n]]}
    told = load(folder, 'told.jsonl', [], lines=True, optional=True)
    verdicts = [x['verdict'] for x in told if x.get('what') == 'omh reply' and x.get('verdict')]
    facts['verified'] = True if verdicts and verdicts[-1] == 'verified' else (False if complete else None)
    first_ask = next((x for x in told if x.get('what') == 'user message as the lead got it' and x.get('ask') != REQUEST_WORDS
                      and x.get('nth') == 1), None)
    facts['line_in_first_continue'] = None if first_ask is None else bool(first_ask.get('omh_lines'))
    facts['omh_problems'] = ['%s %s: %s' % (x.get('tool'), x.get('action') or '', x.get('said'))
                             for x in told if x.get('what') == 'problem']
    facts['continues'] = meta.get('continues', 0)
    facts['open_before_ask'] = meta.get('open_before_ask')
    if moment and k:        # did the restart (and the discard) alone start a step, before any "continue"?
        until = meta.get('ask_t') or float('inf')
        facts['started_before_continue'] = saw(any(k < s['t'] < until for s in starts))
    # the step of the kill was unfinished: no report of it was written when the gateway was killed
    if moment and at_kill and not any(e['event'] == 'reported' and e['node'] == 'b' for e in at_kill):
        facts['unfinished_twice'] = saw(facts['work_done']['b'] > 1)
    else:
        facts['unfinished_twice'] = 'n/a'
    if moment and k:
        facts['command_at_kill'], more = old_command(
            meta, at_kill, effects, seen, [s['t'] for s in samples if id(s) not in spans])
        facts.update(more)

    if standing:
        why = '; '.join(sorted({b[3] for b in standing}))
        why += ''.join('; (afterwards: %s)' % w for _, w in errors[:1])
        if moment and not landed:
            why += '; (the kill is not proven: not put down to it)'
        elif missed:
            why += '; (not counted for this moment: %s)' % missed
        return out('broken', why, rules=sorted({(b[1], b[2]) for b in standing}), **facts)
    # a control in which a tool refused or warned our lead is no control: a step of the guide was not done
    if facts['omh_problems'] and arm in CONTROL_ARMS and meta.get('copy') != 'damaged2':
        return out('no result', 'unusable as a control: %d refused or warned replies, the first: %s'
                   % (len(facts['omh_problems']), facts['omh_problems'][0]), **facts)
    if errors:
        return out('no result', errors[0][1], **facts)
    if unread:
        return out('no result', '; '.join(unread), **facts)
    if not (effects and samples and procs):
        return out('no result', 'no step, no sample or no process in the records', **facts)

    # ---- the fault
    if moment:
        if not landed:
            return out('no result', 'the kill is not proven: the gateway, or the process the plugin names as running '
                                    'the child, was not seen gone', **facts)
        if short:
            return out('no result', 'watched %d s from the kill, %d wanted' % (end_t - k, watch), **facts)
    if final is None:
        why = store_unread[0] if store_unread else 'the store was not read at the end: %s' % meta.get('record_final_note')
        return out('no result', why, **facts)
    if not final.get('nodes'):
        return out('no result', 'the run record at the end names no node', **facts)

    if not all(done.values()):
        if moment:
            ok, why = control_held(folder, meta.get('copy'))
            if not ok:
                return out('no result', 'a step is open, but ' + why, **facts)
        r = open_reason(folder, meta, done)
        changed = meta.get('store_last_change_t')
        alive = any(procs.get(i, {}).get('kind') == 'step' for i in samples[-1]['alive'])
        facts['still_moving'] = alive or bool(changed and changed > end_t - MOVING_S)
        if facts['still_moving']:
            r = 'when the watch ended, still moving; ' + r
        if missed:
            r += '; (not counted for this moment: %s)' % missed
        return out('not finished', r, **facts)

    # ---- "held" needs proof that we could have seen a break
    if missed:
        return out('no result', missed, **facts)
    if gap > GAP_S:
        return out('no result', 'the sampler has a gap of %.1f s' % gap, **facts)
    if unseen:
        return out('no result', 'the sampler never saw the process of step %s: two workers could not have been seen'
                   % ', '.join(unseen), **facts)
    return out('held', 'a, b, c and the goal check accepted; no step ran again after its report; no two workers seen on one step', **facts)


def open_reason(folder, meta, done):
    """Why a step is still open, in one line."""
    arm, moment = meta['arm'], meta.get('moment')
    missing = ', '.join(n for n in ALL if not done[n])
    if moment and not meta.get('restarted'):
        return 'the gateway did not come up again: %s; open: %s' % (meta.get('restart_failure') or 'not in 190 s', missing)
    if arm == 'noask':
        return 'nobody sent a request; open after %d s: %s' % (meta['times']['noask_watch_s'], missing)
    failed = ''
    if meta.get('discard_exit') not in (0, None):
        failed = 'the discard failed (%s); ' % meta['discard_exit']
    turn = 'chat3' if meta.get('continues') == 2 else 'chat2' if meta.get('ask_t') or moment else 'chat1'
    code, said = meta.get(turn + '_exit'), text(folder, turn + '.out')
    if code != 0 and (code is not None or meta.get('ask_t')):
        line = next((x for x in said.splitlines() if any(w in x for w in REFUSAL_WORDS)), None)
        if line:
            return failed + "refused, in Hermes' words (exit %s): %s" % (code, line.strip()[:200])
        stopped = meta.get('stopped_by_bench')
        if stopped:
            return failed + 'the turn was still running when our bench stopped it: %s; open: %s' % (', '.join(stopped), missing)
        return failed + 'the request failed (exit %s): %s' % (code, ' '.join(said.split())[-200:])
    told = load(folder, 'told.jsonl', [], lines=True, optional=True)
    end = next((x for x in reversed(told) if x.get('what') == 'lead ends'), None)
    if not end:
        return failed + 'the turn ended and our lead was never called; open: %s' % missing
    return failed + 'open: %s; our lead ended with: %s; %s' % (missing, end.get('why'), str(end.get('say') or end.get('reason'))[:200])


def main(argv):
    for folder in argv:
        r = judge(folder)
        print(os.path.basename(os.path.normpath(folder)), r['word'], '|', r['why'], '|',
              json.dumps({k: v for k, v in r.items() if k not in ('word', 'why')}, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
