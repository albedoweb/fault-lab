"""The reading of a run from December 28, 2026 on: verdict_dec28 with the invariants of invariants_dec29, and no pass
while a record that is needed is missing. oracle.py stays as it ran; no stored verdict is rewritten.

`evaluate` and `verdict_of` take the same arguments as those of oracle.py; `evaluate` also takes `reviewer`: my harness ran
a reviewer in this run."""
import os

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
