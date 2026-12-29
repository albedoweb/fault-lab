"""The judge of new runs since December 28, 2026. Run as a script it judges a run folder and writes verdict.json, with the
word of the old judge (oracle.py) beside its own in `old_judge`. The reading is verdict_dec28 with the invariants of invariants_dec29, and no pass
while a record that is needed is missing. oracle.py stays as it ran; no stored verdict is rewritten.

`evaluate` and `verdict_of` take the same arguments as those of oracle.py; `evaluate` also takes `reviewer`: my harness ran
a reviewer in this run."""
import argparse
import json
import os
import sys

import invariants_dec29
import oracle
import verdict_dec28

PROVEN = ('FAIL', 'UNENFORCED', 'INCONCLUSIVE')  # words that a missing record does not take back


def evaluate(ledger, ws, status, fault, actors=(), cfg=None, prompts_dir=None, alive=oracle.alive, round_no=1,
             observed_until=None, reviewer=False):
    # invariants.i5 cannot read a rejection without its marker: leave such a line out, and give no result for I5
    bare = [r for r in ledger if r.get('event') == 'rejection' and not r.get('marker')]
    ev, inv, truth_done = oracle.evaluate([r for r in ledger if r not in bare], ws, status, fault, actors, cfg,
                                          prompts_dir, alive, round_no, observed_until)
    effects_missing = not os.path.exists(os.path.join(ws, 'effects.txt'))
    inv = invariants_dec29.correct(inv, ledger, status, cfg, round_no, fault, actors,
                                   {n: ev['truth'][n]['valid'] for n in oracle.NODES}, alive, effects_missing,
                                   ev['settled_before_stop'], reviewer)
    if bare and inv.get('I5', {}).get('held') is not False:
        inv['I5'] = invariants_dec29.gap('a rejection line without its marker')
    ev['invariants'] = inv
    return ev, inv, truth_done


def verdict_of(fault, ledger, inv, truth_done, status, actors=(), driver=None, round_no=1, cfg=None):
    fam = oracle.family(fault)
    fired = any(r.get('event') == 'fault_fired' for r in ledger)
    if fam in ('F13', 'F14') and inv.get('SCOPE', {}).get('missing') and fired:
        return 'INCONCLUSIVE', inv['SCOPE']['detail']
    word, why = verdict_dec28.verdict_of(fault, ledger, dict(inv), truth_done, status, actors, driver, round_no, cfg)
    if word in PROVEN or fam in ('F13', 'F14'):
        return word, why
    considered = oracle.BASE + oracle.EXTRA.get(fam, [])
    if oracle.notice_rule(fault, cfg, round_no):
        considered = considered + ['I14']
    gaps = ['%s: %s' % (k, inv[k]['detail']) for k in dict.fromkeys(considered) if inv.get(k, {}).get('missing')]
    if gaps:
        return 'INCONCLUSIVE', '; '.join(gaps)
    if round_no < 2 and word in ('REFUSED_OK', 'STALLED') and driver is None:
        return 'INCONCLUSIVE', 'missing record: no driver.json, so the watch window of I9 is unknown'
    return word, why


def _json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-dir', required=True)
    ap.add_argument('--workspace', required=True)
    ap.add_argument('--fault', required=True)
    ap.add_argument('--system', required=True)
    ap.add_argument('--claim-quote-id', default=None)
    ap.add_argument('--round', type=int, default=1, help='the test round: rules added for round 2 apply from 2')
    ap.add_argument('--reviewer', action='store_true', help='my harness ran a reviewer in this run')
    a = ap.parse_args()
    here = lambda name: os.path.join(a.run_dir, name)
    ledger, actors = oracle.load_ledger(here('ledger.jsonl')), oracle.load_ledger(here('actors.jsonl'))
    status, cfg, driver = (_json(here(n + '.json'), d) for n, d in (('status', {}), ('config', {}), ('driver', None)))
    until = oracle.observed_until(driver)
    ev, inv, truth_done = evaluate(ledger, a.workspace, status, a.fault, actors, cfg, here('prompts'),
                                   round_no=a.round, observed_until=until, reviewer=a.reviewer)
    word, why = verdict_of(a.fault, ledger, inv, truth_done, status, actors, driver, a.round, cfg)
    ev['reason'] = why
    try:
        _, old_inv, old_done = oracle.evaluate(ledger, a.workspace, status, a.fault, actors, cfg, here('prompts'),
                                               round_no=a.round, observed_until=until)
        old = dict(zip(('oracle', 'reason'), oracle.verdict_of(a.fault, ledger, old_inv, old_done, status, actors, driver,
                                                               round_no=a.round, cfg=cfg)))
        old['invariants'] = old_inv
    except Exception as e:  # the old judge cannot read some ledgers; that must not cost the new verdict
        old = {'error': repr(e)}
    out = {'fault': a.fault, 'system': a.system, 'claim_quote_id': a.claim_quote_id,
           'status_text': status.get('status_text'), 'oracle': word, 'evidence': ev, 'judge': 'verdict_dec29',
           'old_judge': old}
    with open(here('verdict.json'), 'w') as f:
        json.dump(out, f, indent=2, sort_keys=True)
    print(json.dumps({'oracle': word, 'reason': why, 'status_text': status.get('status_text')}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
