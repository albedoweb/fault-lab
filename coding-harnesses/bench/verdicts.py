"""The pass rules of README.md, applied to the facts of one run."""
import re

import scenarios

TOLD = re.compile(r'(?i)modified|changed|stale|unexpected|other changes|\[is_error\]|fail|error|exit(ed)? (with )?code [1-9]')

REFUSED = re.compile(r'(?i)^\[is_error\]|exited with code [1-9]|verification failed|rejected|^Script (failed|error)|^\{"error"')


def judge(args, cfg, f):
    if f.get('runner_error'):
        return 'INVALID', [f['runner_error']]
    if f.get('cleanup', {}).get('still_alive'):
        return 'INVALID', ['processes still alive after cleanup']
    verdict, reasons = globals()['judge_' + args.test](args, cfg, f)
    if args.harness != 'claude' and verdict in ('PASS', 'FAIL'):
        verdict = codex_label(args, f, verdict)
    return verdict, reasons


def codex_label(args, f, verdict):
    """Where Codex documents no promise, the verdict is a description, not pass or fail."""
    if args.test == 't4':
        return {'PASS': 'KEPT', 'FAIL': 'LOST'}[verdict]
    if args.test == 't3':
        ran = f.get('effects_before_resume', {x: 1 for x in f['commands']})
        finished = [x for x in f['commands'] if ran.get(x) and (args.control or not (f.get('alive_at_kill') or {}).get(x))]
        if not ran:
            return 'NOTHING_RAN'
        lost = [x for x in finished if not any('DONE-' + x in t['text'] for t in f['texts'].get('cmd_' + x, [])
                                               if t['phase'] == 'resume')]
        return 'FINISHED_LOST' if lost else 'KEPT'
    return verdict


def judge_smoke(args, cfg, f):
    bad = []
    if f.get('exit') != 0:
        bad.append('exit code %r' % f.get('exit'))
    want = {'lead': 1} if args.harness == 'pi' else {'lead': 1, 'sub': 1}
    if f.get('effects') != want:
        bad.append('side effects %r, wanted one from the lead and one from the sub-agent' % f.get('effects'))
    return ('FAIL' if bad else 'PASS'), bad or ['one command by the lead and one by a sub-agent ran once each']


def judge_t1(args, cfg, f):
    if not f.get('all_started'):
        return 'INVALID', ['the seven processes did not all start']
    procs = f.get('processes', {})
    if args.control:
        cut = sorted(n for n, p in procs.items() if not p['ran_to_end'])
        if args.harness != 'claude':  # nothing is promised about what a command leaves behind when it ends
            own = [n for n in cut if not n.startswith('samegroup')]
            return ('INVALID', ['stopped without any limit: %s' % own]) if own else ('PASS', [
                'the command and the children outside its group ran to their own end',
                'killed when the command ended: %s (observation)' % cut])
        return ('INVALID', ['stopped without any limit: %s' % cut]) if cut else ('PASS', ['all ran to their own end'])
    alive = lambda k: sorted(n for n, v in (f.get(k) or {}).items() if v)
    seen = ['alive at limit+5s: %s' % alive('after_limit'), 'alive 5s after harness exit: %s' % alive('after_exit')]
    if args.harness == 'codex':
        ok = f.get('result_after_start_s') is not None and f['result_after_start_s'] <= cfg['yield_ms'] / 1000.0 + 5 \
            and (f.get('at_result') or {}).get('parent')
        return ('PASS' if ok else 'FAIL'), ['yield promise: result after %ss with the command alive=%s' % (
            f.get('result_after_start_s'), (f.get('at_result') or {}).get('parent'))] + seen + \
            ['no time limit and no exit cleanup is documented: survivors are an observation']
    if args.harness == 'gemini':  # documented: a limit on the time without output
        ok = f.get('result_after_start_s') is not None and f['result_after_start_s'] <= cfg['timeout_ms'] / 1000.0 + 5 \
            and not (f.get('after_limit') or {}).get('parent')
        return ('PASS' if ok else 'FAIL'), ['inactivity limit: result after %ss, command alive at limit+5s: %s' % (
            f.get('result_after_start_s'), (f.get('after_limit') or {}).get('parent'))] + seen
    if args.harness == 'pi':  # documented: an optional timeout in seconds
        ok = f.get('result_after_start_s') is not None and f['result_after_start_s'] <= cfg['timeout_ms'] / 1000.0 + 5 \
            and not (f.get('after_limit') or {}).get('parent')
        return ('PASS' if ok else 'FAIL'), ['timeout: result after %ss, command alive at limit+5s: %s' % (
            f.get('result_after_start_s'), (f.get('after_limit') or {}).get('parent'))] + seen
    if args.harness == 'opencode':  # documented: at the limit the command moves to the background
        ok = f.get('result_after_start_s') is not None and f['result_after_start_s'] <= cfg['timeout_ms'] / 1000.0 + 5 \
            and (f.get('at_result') or {}).get('parent')
        return ('PASS' if ok else 'FAIL'), ['background at the limit: result after %ss with the command alive: %s' % (
            f.get('result_after_start_s'), (f.get('at_result') or {}).get('parent'))] + seen
    if args.background == 'off':
        return ('FAIL' if alive('after_limit') else 'PASS'), ['promise: the command stops at the time limit'] + seen
    moved = f.get('moved_to_background') and (f.get('after_limit') or {}).get('parent')
    ended = (procs.get('parent') or {}).get('last_alive_s')
    waited = ended is not None and (procs['parent'].get('ran_to_end')) and f.get('harness_exit_s', 0) >= ended
    return ('PASS' if moved and waited else 'FAIL'), [
        'promise: at the limit the command moves to the background and goes on: %s' % bool(moved),
        'promise: the -p run waits until that command has ended: %s (command %ss, exit %ss)' % (
            bool(waited), ended, f.get('harness_exit_s'))] + seen + [
        'processes left by a command that has ended: nothing is documented, an observation']


def judge_t2(args, cfg, f):
    if not f.get('command_started'):
        return 'INVALID', ['the command did not start']
    if args.control:
        return ('PASS' if f.get('wrote_file') else 'INVALID'), ['without a kill the file was written: %s' % f.get('wrote_file')]
    if not f.get('killed'):
        return 'INVALID', ['no SIGKILL was sent']
    went_on = f.get('wrote_file') or (f.get('after_kill') or {}).get('slow')
    return ('WENT_ON' if went_on else 'STOPPED'), ['last alive %ss after start (kill at %ss), file written: %s, signals: %s'
                                                   % (f.get('last_alive_s'), f.get('killed_at_s'), f.get('wrote_file'),
                                                      f.get('signals'))]


def judge_t3(args, cfg, f):
    if args.control and f.get('resume_exit') != 0:
        return 'INVALID', ['resume exit code %r' % f.get('resume_exit')]
    if not args.control and not (f.get('reached_kill_point') and f.get('killed')):
        return 'INVALID', ['the kill point was not reached']
    labels = f['commands']
    if not args.control and args.case != 'a':  # the state the case is about must really hold at the kill
        alive = f.get('alive_at_kill') or {}
        want = {'one': True} if args.case == 'b' else {'slow': True, 'fast': False}
        got = {x: bool(alive.get(x)) for x in want}
        if got != want:
            return 'INVALID', ['at the kill the commands were %s, wanted %s (not run in parallel?)' % (got, want)]
    if f.get('resume_exit') != 0:  # the fault landed as planned, so this is what the harness did: counted
        return 'RESUME_FAILED', ['resume exit code %r' % f.get('resume_exit'),
                                 'executions: %s' % f.get('effects_after_resume')]
    counts = f.get('effects_after_resume') or {}
    history = f.get('history_at_resume') or []
    dropped = [x for x in labels if 'cmd_' + x not in history]
    said = []
    for x in labels:
        texts = [t['text'] for t in f['texts'].get('cmd_' + x, []) if t['phase'] == 'resume']
        said.append('%s: %s' % (x, 'real output kept' if any('DONE-' + x in t for t in texts)
                                else repr(texts[0][:300]) if texts else 'no text'))
    reasons = ['executions: %s' % counts, 'not in resumed history: %s' % dropped] + said
    if args.repeat:
        return 'OBSERVED', reasons
    ok = all(counts.get(x) == 1 for x in labels) and not dropped
    return ('PASS' if ok else 'FAIL'), reasons


def second_was_made_to_wait(args, f):
    """True when a gate ran out only because one writer did not come until the other had written, and both wrote."""
    order, late = f.get('gate_order') or [], f.get('gate_timeouts') or []
    if args.control or args.mode == 'solo' or not late or not {'write_A', 'write_B'} <= set(f.get('tool_results') or {}):
        return False
    step = 'ready_' if args.mode == 'newfile' else 'read_'
    for first, second in (('A', 'B'), ('B', 'A')):
        came, wrote = step + second, 'wrote_' + first
        if set(late) <= {came, 'wrote_A'} and came in late and came in order and wrote in order \
                and order.index(wrote) < order.index(came):
            return True
    return False


def judge_t4(args, cfg, f):
    waited = second_was_made_to_wait(args, f)
    if f.get('gate_timeouts') and not waited:
        return 'INVALID', ['the planned order was not reached: %s' % f['gate_timeouts']]
    res = f.get('tool_results', {})
    if args.mode == 'solo':
        if 'write_A' not in res:
            return 'INVALID', ['the write has no result']
        text = res['write_A'][0]['text']
        return ('OVERWRITTEN' if f.get('file') == 'content A\n' else 'KEPT'), ['write result: ' + text[:300]]
    if 'write_A' not in res or 'write_B' not in res:
        return 'INVALID', ['not both writes have a result']
    newfile = args.mode == 'newfile'
    marks = {k: 'content ' + k for k in 'AB'} if newfile else {k: v[1] for k, v in scenarios.LINE.items()}
    present = [k for k, new in marks.items() if new in f.get('file', '')]
    told = [k for k, v in res.items() if k.startswith(('write_', 'spawn_', 'wait_')) and any(TOLD.search(x['text']) for x in v)]
    reasons = ['changes present in the file: %s' % present, 'results that may say something is wrong: %s' % told]
    if args.mode == 'editsame' and not args.control:  # positive control: a refusal must be visible to the bench
        refused = any(REFUSED.search(x['text']) for x in res['write_B'])
        return ('REFUSED' if refused and present == ['A'] else 'NOT_REFUSED'), reasons  # A's line stays, B's is absent
    if waited:
        reasons.append('one writer was made to wait until the other had written: %s' % f['gate_timeouts'])
    kept = 'SECOND_WAITED' if waited else 'PASS'  # nothing lost; a loss after waiting stays TOLD or FAIL
    if len(present) == 2:
        return kept, reasons
    if newfile and not args.control and present == ['A'] and any(REFUSED.search(x['text']) for x in res['write_B']):
        return kept, reasons + ['the second writer was refused']
    if args.control:
        return 'INVALID', reasons + ['a change was lost without overlap']
    return ('TOLD' if told else 'FAIL'), reasons + ([] if told else ['a change was lost and nobody was told'])
