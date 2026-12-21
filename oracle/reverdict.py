#!/usr/bin/env python3
"""reverdict.py: re-read saved evidence of finished runs with the current oracle rules (amendment A2) and write
`verdict.amend1.json` beside the original. The original `verdict.json` is never touched.

    python3 oracle/reverdict.py RUN_DIR [RUN_DIR ...] [--scratch FAULT_LAB]

Inputs per run: ledger.jsonl, actors.jsonl, status.json, driver.json and the saved `verdict.json` (its evidence holds
the invariants and the truth flag computed when the run was made; the workspace itself is not needed). With --scratch,
the text of the resume turn (`chat2.out` in the scratch run folder, if it was kept there) is added, home path replaced.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import invariants  # noqa: E402
import oracle  # noqa: E402
import run_cell  # noqa: E402


def reverdict(run_dir, scratch=None):
    def load(n, default=None):
        try:
            with open(os.path.join(run_dir, n)) as f:
                return json.load(f)
        except Exception:
            return default
    old = load('verdict.json')
    ev = old['evidence']
    status = load('status.json', {})
    ledger = oracle.load_ledger(os.path.join(run_dir, 'ledger.jsonl'))
    actors = oracle.load_ledger(os.path.join(run_dir, 'actors.jsonl'))
    driver = load('driver.json')
    v, why = oracle.verdict_of(old['fault'], ledger, ev['invariants'], ev['truth_all_done'], status, actors, driver)
    new = {'fault': old['fault'], 'system': old['system'], 'oracle': v, 'reason': why,
           'original_oracle': old['oracle'], 'original_reason': ev.get('reason'),
           'rule': 'amendment A2 (amendments.md, 2026-12-05); same saved evidence, original verdict.json untouched'}
    if scratch:
        p = os.path.join(scratch, 'runs', os.path.basename(os.path.normpath(run_dir)), 'chat2.out')
        if os.path.exists(p):
            with open(p) as f:
                new['resume_turn_output'] = f.read().replace(scratch, '$FAULT_LAB').replace(os.path.expanduser('~'), '<HOME>')
    with open(os.path.join(run_dir, 'verdict.amend1.json'), 'w') as f:
        json.dump(new, f, indent=2, sort_keys=True)
    return new


def reverdict_prereg2(run_dir):
    """Re-read a saved F15 run with I14 (noticed) and the no-limit reading of I4 and I11, and write
    `verdict.r2prereg.json` beside the original."""
    def load(n, default=None):
        try:
            with open(os.path.join(run_dir, n)) as f:
                return json.load(f)
        except FileNotFoundError:
            return default
    old = load('verdict.json')
    ledger = oracle.load_ledger(os.path.join(run_dir, 'ledger.jsonl'))
    status, cfg = load('status.json', {}), load('config.json', {})
    extra = invariants.pm_reports(load('pm_events.json', []))
    if extra:  # Puppetmaster's event times have whole seconds: never before the fault line
        t = min((r['ts'] for r in ledger if r.get('event') == 'fault_fired'), default=0)
        extra = [dict(r, ts=max(r['ts'], t)) for r in extra if r['ts'] >= t - 1]
    ledger += extra
    inv = dict(old['evidence']['invariants'])
    inv['I14'] = invariants.i14_noticed(ledger, status)
    changed = invariants.f15_no_limit(inv, ledger, cfg)
    inv.update(changed)
    v, why = oracle.verdict_of(old['fault'], ledger, inv, old['evidence']['truth_all_done'], status)
    new = {'fault': old['fault'], 'system': old['system'], 'oracle': v, 'reason': why,
           'original_oracle': old['oracle'], 'original_reason': old['evidence'].get('reason'),
           'I14': inv['I14'], 'I4': inv.get('I4'), 'I11': inv.get('I11'), 'oracle_version': run_cell.oracle_version(),
           'rule': 'round-2 pre-registration rules for F15 (I14; NOTES.md); same saved evidence, original verdict.json untouched'}
    with open(os.path.join(run_dir, 'verdict.r2prereg.json'), 'w') as f:
        json.dump(new, f, indent=2, sort_keys=True)
    return new


def reverdict_round2(run_dir):
    """Re-read a saved F18/F19 run with the round-2 rules on I12 (no second delivery = not exercised) and I13 (the
    configured retry count), and write `verdict.r2rules.json` beside the original. The retry count comes from the
    run.json the run saved (`drive.on_fail` = `retry(n)`)."""
    def load(n, default=None):
        try:
            with open(os.path.join(run_dir, n)) as f:
                return json.load(f)
        except FileNotFoundError:
            return default
    old, run = load('verdict.json'), load('run.json')
    ledger = oracle.load_ledger(os.path.join(run_dir, 'ledger.jsonl'))
    inv = dict(old['evidence']['invariants'])
    m = re.fullmatch(r'retry\((\d+)\)', (run.get('drive') or {}).get('on_fail') or '')
    cfg = {'retry_count': int(m.group(1))} if m else {}
    if oracle.family(old['fault']) == 'F18':
        again = invariants.i12_effect_once(ledger, '')
        if again['held'] is None:  # otherwise keep the saved reading of the effects file
            inv['I12'] = again
    if cfg:
        inv['I13'] = invariants.i13_retry_count(ledger, cfg)
    v, why = oracle.verdict_of(old['fault'], ledger, inv, old['evidence']['truth_all_done'], load('status.json', {}))
    new = {'fault': old['fault'], 'system': old['system'], 'oracle': v, 'reason': why,
           'original_oracle': old['oracle'], 'original_reason': old['evidence'].get('reason'), 'retry_count': cfg.get('retry_count'),
           'I12': inv.get('I12'), 'I13': inv.get('I13'), 'oracle_version': run_cell.oracle_version(),
           'rule': 'round-2 rules I12 and I13 (NOTES.md); same saved evidence, original verdict.json untouched'}
    with open(os.path.join(run_dir, 'verdict.r2rules.json'), 'w') as f:
        json.dump(new, f, indent=2, sort_keys=True)
    return new


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('runs', nargs='+')
    ap.add_argument('--scratch', default=None)
    ap.add_argument('--round2', action='store_true', help='apply the round-2 rules I12/I13 to F18/F19 runs')
    ap.add_argument('--prereg2', action='store_true', help='apply I14 and the no-limit reading to F15 runs')
    a = ap.parse_args()
    for r in a.runs:
        n = reverdict_prereg2(r) if a.prereg2 else reverdict_round2(r) if a.round2 else reverdict(r, a.scratch)
        print(os.path.basename(os.path.normpath(r)), n['original_oracle'], '->', n['oracle'], '|', n['reason'])
