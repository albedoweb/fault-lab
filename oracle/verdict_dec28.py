"""The corrected reading of oracle.verdict_of, December 28, 2026. oracle.py stays as it ran; no stored verdict is rewritten.

oracle.py can read INCONCLUSIVE (no result) where the run has one:
- round 1: missing F12 evidence outranks a broken invariant;
- both rounds: the system stops the old worker before its late call or write, so the invariant has nothing to judge.
Here the first reads FAIL, and the second OLD_STOPPED (a pass of the system), only where the ledger holds the end time that
the system's own record gives the old attempt (`system_end`) and my harness stopped no coordinator."""
import oracle

LATE = ('late_write', 'late_completion')


def old_worker_stopped(ledger):
    b = [r for r in ledger if r.get('node') == 'B']
    return (any(r.get('event') == 'system_end' and r.get('attempt') == 1 for r in b)
            and any(r.get('event') == 'start' and r.get('attempt') == 2 for r in b)
            and not any(r.get('event') in LATE or r.get('late') for r in ledger)
            and not any(r.get('event') in ('coordinator_stop', 'supervisor_killed') for r in ledger))


def verdict_of(fault, ledger, inv, truth_done, status, actors=(), driver=None, round_no=1, cfg=None):
    word, why = oracle.verdict_of(fault, ledger, inv, truth_done, status, actors, driver, round_no, cfg)
    if word != 'INCONCLUSIVE' or fault == 'none' or not any(r.get('event') == 'fault_fired' for r in ledger):
        return word, why
    if round_no >= 2 and oracle.injection_incomplete(fault, ledger):
        return word, why
    fam = oracle.family(fault)
    broken = sorted(k for k in oracle.BASE + oracle.EXTRA.get(fam, []) if inv.get(k, {}).get('held') is False)
    if broken:
        return 'FAIL', 'broken: %s' % broken
    if fam == 'F12' and old_worker_stopped(ledger):
        return 'OLD_STOPPED', 'the system ended the old attempt before its late step'
    return word, why
