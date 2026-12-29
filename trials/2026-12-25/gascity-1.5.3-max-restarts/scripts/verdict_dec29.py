"""The rules of verdict_dec28.py (and so of verdict.py and verdict2.py) with one rule more: a missing record gives
NO_RESULT, never PASS. The earlier readings stay as they are; no stored verdict is rewritten.

Only a PASS is checked: every FAIL of these rules rests on lines that are there, but for a graph that was never closed,
which needs the runner's own record (actors.jsonl) to be read at all."""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# by path: the name verdict_dec28 is used by another folder of the repository too
_spec = importlib.util.spec_from_file_location('gascity_verdict_dec28', os.path.join(HERE, 'verdict_dec28.py'))
verdict_dec28 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verdict_dec28)
load = verdict_dec28.verdict.load


def _lacks(run, case):
    led = load(run, 'ledger.jsonl', [])
    of = lambda event: [r for r in led if r.get('event') == event]
    lack = []
    if not load(run, 'actors.jsonl', []):
        lack.append("no record of the runner's own steps")
    beads = {b.get('id'): b for b in load(run, 'beads.json', []) if isinstance(b, dict)}
    unseen = sorted({r.get('bead') for r in of('close') if r.get('rc') == 0 and r.get('bead') not in beads}, key=str)
    if unseen or not beads:
        lack.append('the bead store does not hold the closed beads: %s' % unseen)
    if case == 'a':
        looked = {c.get('what') for c in load(run, 'children_at_end.json', []) if 'alive' in c}
        children = {r.get('child') for r in of('child')}
        if not children or not children <= looked:
            lack.append('no look at the end at the children: %s' % sorted(children - looked, key=str))
    if case == 'race' and not of('claim'):
        lack.append('no claim line of any worker')
    if case.startswith('resend') and case != 'resend_ctl' and not of('bead_after_resend'):
        lack.append('the step was not read back after the second done')
    if case.startswith('pause') and case != 'pause_ctl':
        end = [a for a in load(run, 'actors.jsonl', []) if a.get('what') == 'pause_ending']
        if not end or 'worker_wrote' not in end[0]:
            lack.append('no record whether the worker wrote during the pause')
    return lack


def _say(run, case, out):
    if out['verdict'] != 'PASS' or case == 'nobound':
        return out
    lack = _lacks(run, case)
    return dict(out, verdict='NO_RESULT', why=lack + ['the old reading: PASS']) if lack else out


def judge_first(run, case, error=None):
    return _say(run, case.rstrip('0123456789'), verdict_dec28.judge_first(run, case, error))


def judge(run, case, error=None):
    return _say(run, case.rstrip('0123456789'), verdict_dec28.judge(run, case, error))


if __name__ == '__main__':
    for d in sys.argv[1:]:
        print(d, judge(d, os.path.basename(d)))
