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
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle  # noqa: E402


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


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('runs', nargs='+')
    ap.add_argument('--scratch', default=None)
    a = ap.parse_args()
    for r in a.runs:
        n = reverdict(r, a.scratch)
        print(os.path.basename(os.path.normpath(r)), n['original_oracle'], '->', n['oracle'], '|', n['reason'])
