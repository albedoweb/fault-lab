"""The pass rules of verdicts.py, with one rule more: a missing record gives NO_RESULT, never a word of the program.

verdicts.py stays as it ran; no stored verdict is rewritten (see ../AUDIT-MISSING.md). This module asks first whether the
lines that a word rests on are there, and only then keeps the word of verdicts.py. Records: the facts of verdict.json,
and `rec` = {'ledger': the lines of ledger.json or None, 'events': the lines of events.jsonl or None}. A proven result
against a program stays where the line that proves it is there, also when another line is missing. INVALID stays INVALID.

Words added: NO_RESULT. Its first reason says which of two kinds it is: a record is missing, or (NOTHING_FINISHED) the
records are there and there was nothing to judge. run.py writes what `record` returns."""
import collections

import scenarios
import verdicts

SEVEN = ['parent'] + ['%s-%s' % (g, k) for g in ('samegroup', 'owngroup', 'session') for k in ('direct', 'reparented')]
NOTHING_FINISHED = 'nothing had finished before the kill, so there was nothing to keep'


def record(args, cfg, f, rec):
    """The verdict.json of a new run: this reading, with the word of verdicts.py beside it in `old_judge`."""
    try:
        word, reasons = verdicts.judge(args, cfg, f)
        old = {'verdict': word, 'reasons': reasons}
    except Exception as e:  # the old judge cannot read some facts; that must not cost the new verdict
        old = {'error': repr(e)}
    word, reasons = judge(args, cfg, f, rec)
    return {'verdict': word, 'reasons': reasons, 'facts': f, 'judge': 'verdicts_dec29', 'old_judge': old}


def judge(args, cfg, f, rec):
    if f.get('runner_error'):
        return 'INVALID', [f['runner_error']]
    if 'still_alive' not in (f.get('cleanup') or {}):
        return 'NO_RESULT', ['no record of the cleanup at the end of the run']
    if f['cleanup']['still_alive']:
        return verdicts.judge(args, cfg, f)
    if args.test == 't3':  # verdicts.py cannot be called without these
        lack = absent(f, 'commands', 'texts', 'resume_exit')
        if not f.get('commands') or (lack and (args.control or (f.get('reached_kill_point') and f.get('killed')))):
            return 'NO_RESULT', lack or ['no list of the commands']
        if lack:
            return 'INVALID', ['the kill point was not reached']
    word, reasons = verdicts.judge(args, cfg, f)
    if word == 'INVALID':
        return word, reasons
    lack = globals()['need_' + args.test](args, cfg, f, rec, word)
    return ('NO_RESULT', lack + ['verdicts.py reads %s' % word]) if lack else (word, reasons)


def absent(f, *keys):
    return ['no record of %s' % k for k in keys if f.get(k) is None]


def need_smoke(args, cfg, f, rec, word):
    return absent(f, 'exit', 'effects')


def need_t1(args, cfg, f, rec, word):
    procs = f.get('processes') or {}
    missing = [n for n in SEVEN if 'ran_to_end' not in (procs.get(n) or {})]
    if args.control:
        return ['no record of how these processes ended: %s' % missing] if missing else []
    at_limit, at_result = f.get('after_limit') or {}, f.get('at_result') or {}
    if args.harness == 'codex' or args.harness == 'opencode':  # PASS: a result in time and the command alive
        lack = absent(f, 'result_after_start_s')
        if 'parent' not in at_result:
            lack.append('no look at the command when the result came')
        return lack
    if args.harness in ('gemini', 'pi'):  # PASS: a result in time and the command gone
        if at_limit.get('parent'):
            return []  # alive at the limit: proven
        return absent(f, 'result_after_start_s') + ([] if 'parent' in at_limit else ['no look at the command at the limit'])
    if args.background == 'off':
        if any(at_limit.values()):
            return []  # something alive at the limit: proven
        unseen = [n for n in SEVEN if n not in at_limit]
        return ['no look at the limit at: %s' % unseen] if unseen else []
    lack = absent(f, 'moved_to_background', 'harness_exit_s')
    if 'parent' not in at_limit:
        lack.append('no look at the command at the limit')
    if 'ran_to_end' not in (procs.get('parent') or {}) or procs['parent'].get('last_alive_s') is None:
        lack.append('no record of how the command ended')
    if word == 'PASS':
        if rec.get('events') is None:
            lack.append('no event log: did the program end by itself?')
        elif any(e['event'] == 'harness_timeout' for e in rec['events']):
            lack.append('the runner ended the program at its own time limit, so it was not seen to wait')
    return lack


def need_t2(args, cfg, f, rec, word):
    if word != 'STOPPED':
        return []  # WENT_ON and the control's PASS rest on a line that is there
    lack = []
    if f.get('wrote_file') is not False:
        lack.append('no check of the output file')
    if (f.get('after_kill') or {}).get('slow') is not False:
        lack.append('no look at the command after the kill')
    if not f.get('last_alive_s'):
        lack.append('no heartbeat of the command was read')
    ledger = rec.get('ledger')
    if ledger is None or not any(e['kind'] == 'start' and e['name'] == 'slow' for e in ledger):
        lack.append('no start line of the command')
    elif any(e['kind'] == 'wrote' for e in ledger):
        lack.append('the ledger says the command wrote its file')
    events = rec.get('events') or []
    kill = next((e['t'] for e in events if e['event'] in ('harness_signal', 'harness_sigkill')), None)
    end = next((e['t'] for e in events if e['event'] == 'cleanup'), None)
    if None in (kill, end, f.get('killed_at_s'), cfg.get('seconds')) or end - kill < cfg['seconds'] - f['killed_at_s']:
        lack.append('the watch is not recorded as lasting until the command would have written its file')
    return lack


def need_t3(args, cfg, f, rec, word):
    fault = not args.control
    midstream = getattr(args, 'midstream', False)
    if word == 'RESUME_FAILED':
        return []
    if word == 'NOTHING_RAN':  # an absence by design: it needs the two places where an execution would show
        ledger = rec.get('ledger')
        if f.get('effects_before_resume') != {} or ledger is None or any(e['kind'] == 'effect' for e in ledger):
            return ['no record that nothing ran']
        return []
    lack = absent(f, 'history_at_resume', 'effects_after_resume', 'effects_before_resume')
    if lack:
        return lack
    if fault and midstream and f.get('reply_still_open_at_kill') is not True:
        lack.append('no record that the reply was still open at the kill')
    ran = [x for x in f['commands'] if f['effects_before_resume'].get(x)]
    alive = f.get('alive_at_kill') or {}
    if fault:
        unseen = [x for x in (f['commands'] if args.case != 'a' else ran) if x not in alive]
        if unseen:
            return lack + ['no look at the kill at: %s' % unseen]
    finished = [x for x in ran if args.control or alive.get(x) is False]
    ledger = rec.get('ledger')
    ended = None if ledger is None else {e['name'] for e in ledger if e['kind'] == 'end'}
    if word == 'PASS':  # "nothing ran again": the ledger is written last, after the cleanup
        lines = collections.Counter(e['name'] for e in ledger or [] if e['kind'] == 'effect')
        if any(lines[x] != f['effects_after_resume'].get(x) for x in f['commands']):
            lack.append('the ledger does not hold the same executions as the count taken at the end of the resume')
    claims_finished = word in ('KEPT', 'FINISHED_LOST') or (word == 'PASS' and fault and args.case == 'c')
    if claims_finished:
        if not finished:
            lack.append(NOTHING_FINISHED)
        elif ended is None or any(x not in ended for x in finished):
            lack.append('no end line of a command that counts as finished: %s' % finished)
    return lack


def need_t4(args, cfg, f, rec, word):
    lack = absent(f, 'file', 'tool_results', 'gate_timeouts', 'gate_order', 'trace')
    if lack:
        return lack
    if args.mode == 'solo':
        if word == 'KEPT' and f['file'] != scenarios.FILE_START:
            return ['the file that was to be kept is not on record as it was']
        return []
    order, trace = f['gate_order'], f['trace']
    replies = [e for e in trace if e['event'] == 'reply']
    if args.harness == 'pi':  # no sub-agents and no gates: the replies say whether the two calls came together
        together = any({'write_A', 'write_B'} <= set(e['calls']) for e in replies)
        apart = all(any(w in e['calls'] for e in replies) for w in ('write_A', 'write_B'))
        if args.control:
            return [] if apart and not together else ['no record that one call came after the other']
        return [] if together else ['no record that both calls came in one reply']
    if args.control:
        done = next((i for i, e in enumerate(trace) if e['event'] == 'gate' and e['name'] == 'wrote_A'), None)
        b = next((i for i, e in enumerate(trace) if e['event'] == 'reply' and e['agent'] == 'B'), None)
        return [] if done is not None and b is not None and done < b else ['no record that B started after A had written']
    if verdicts.second_was_made_to_wait(args, f):
        return []  # that function reads the order itself
    came = 'ready_' if args.mode == 'newfile' else 'read_'
    names = [came + 'A', came + 'B', 'wrote_A']
    if any(n not in order for n in names) or max(order.index(n) for n in names[:2]) > order.index('wrote_A'):
        return ['no record that both agents were there before the first write']
    return []
