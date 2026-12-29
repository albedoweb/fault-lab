"""The rules of trials/verdict_dec28.py with one rule more: a missing record gives NO_RESULT, never a pass.

The earlier readings stay as they are; no stored verdict is rewritten (see AUDIT-MISSING.md). A failure that a line
proves stays a failure, also when another line is missing. NOT_USABLE stays NOT_USABLE.

`read(test, facts, rec)`: test is pipe, freeze or second; rec = {'events': the system's own event log as a list, or None}."""
import importlib.util
import os

_spec = importlib.util.spec_from_file_location(
    'trial_verdict_dec28', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'verdict_dec28.py'))
before = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(before)
NODES = before.as_it_ran.NODES


def none(*why):
    return {'verdict': 'NO_RESULT', 'reasons': list(why)}


def _lacks(test, f, rec):
    """What a pass would rest on and is not there."""
    lack = []
    starts = f.get('starts') or {}
    unstarted = [n for n in NODES if not starts.get(n)]
    if unstarted:
        lack.append('no start of %s on record' % ', '.join(unstarted))
    if test == 'pipe':
        if not f.get('writes'):
            lack.append('no line that B wrote its output')
        if 'ended_badly' not in f:
            lack.append("no record of the system's word for how the attempt ended")
        return lack
    if 'all_done' not in f:
        lack.append('no record whether the graph finished')
    if test == 'freeze':  # "nothing recorded as failure" is read from the system's event log
        if not rec.get('events'):
            lack.append("the system's event log is missing or empty")
        lack += ['no record of %s' % k for k in ('failures', 'killed') if k not in f]
        return lack
    if not f.get('claims'):
        lack.append('no final claim on record')
    if 'completed' in f and not all((f['completed'] or {}).get(n) for n in NODES):  # a board: its events say it
        lack.append('no completion of every card in the event log')
    return lack


def read(test, f, rec):
    try:
        out = getattr(before, test)(f)
    except KeyError as e:
        return none('no record of %s' % e)
    if out['verdict'] == 'NOT_USABLE':
        return out
    if test == 'second' and f.get('control') and f.get('second_acted') is None:
        return none('control: no record whether the second command did anything', 'the old reading: ' + out['verdict'])
    if out['verdict'] == 'FAIL':
        absent = 'all_done' not in f
        if absent and all(r == 'the graph did not finish' or r.startswith('the second') for r in out['reasons']):
            return none('no record whether the graph finished', 'the old reading: FAIL')
        return out
    lack = _lacks(test, f, rec)
    return none(*lack, 'the old reading: ' + out['verdict']) if lack else out


def pipe(f, rec=None):
    return read('pipe', f, rec or {})


def freeze(f, rec=None):
    return read('freeze', f, rec or {})


def second(f, rec=None):
    return read('second', f, rec or {})
