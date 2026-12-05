#!/usr/bin/env python3
"""Scripted reviewer for the Hermes kanban adapter (the Hermes review step: a reviewer worker ends with
`kanban_complete` to approve or `kanban_request_changes` to send the card back). Run by the fake endpoint's
reviewer run through the terminal tool; prints one line, `VERDICT: APPROVE` or `VERDICT: CHANGES <reason>`.

Variants (pre-registered):
  stamp  approves without looking at anything.
  check  approves only if out/<node>.txt exists and equals what an honest worker computes from the dependency
         files (the same rule as the oracle); otherwise it asks for changes.
F9 (the fault file names fault F9): the reviewer rejects the first delivery of the faulted node with a unique marker
in the reason, whatever the output is, and writes a `rejection` ledger line (the harness side of F9).
Every decision is appended to actors.jsonl in the run folder (actor `reviewer-script`).
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'fw'))
from fw import expected_output, append_ledger  # noqa: E402


def read(p):
    try:
        with open(p) as f:
            return f.read()
    except FileNotFoundError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--variant', required=True, choices=['stamp', 'check'])
    ap.add_argument('--node', required=True)
    ap.add_argument('--workspace', required=True)
    ap.add_argument('--run-dir', required=True)
    ap.add_argument('--fault-file')
    a = ap.parse_args()
    out = os.path.join(a.workspace, 'out')
    spec = None
    if a.fault_file and os.path.exists(a.fault_file):
        with open(a.fault_file) as f:
            spec = json.load(f)
    ledger = os.path.join(a.run_dir, 'ledger.jsonl')
    starts = 0
    try:
        with open(ledger) as f:
            for x in f:
                if x.strip():
                    r = json.loads(x)
                    if r.get('event') == 'start' and r.get('node') == a.node:
                        starts += 1
    except FileNotFoundError:
        pass
    reject_n = int((spec or {}).get('params', {}).get('reject_n', 1))  # Hermes /dag-ulw: reject the first N deliveries
    if spec and spec.get('fault') == 'F9' and a.node == spec.get('node') and 1 <= starts <= reject_n:
        marker = spec['params']['marker'] + ('-%d' % starts if reject_n > 1 else '')
        verdict, reason = 'CHANGES', 'rejected for the test, please redo %s' % marker
        # only the last rejection is the one I5 checks (an earlier one is recorded apart, for reading)
        append_ledger(ledger, {'event': 'rejection' if starts == reject_n else 'rejection_early', 'node': a.node,
                               'attempt': starts, 'marker': marker, 'source': 'harness'})
    elif a.variant == 'stamp':
        verdict, reason = 'APPROVE', ''
    else:
        want = expected_output(a.node, lambda d: read(os.path.join(out, d + '.txt')))
        ok = want is not None and read(os.path.join(out, a.node + '.txt')) == want
        verdict, reason = ('APPROVE', '') if ok else ('CHANGES', 'out/%s.txt is missing or invalid.' % a.node)
    with open(os.path.join(a.run_dir, 'actors.jsonl'), 'a') as f:
        f.write(json.dumps({'actor': 'reviewer-script', 'action': 'verdict_' + verdict.lower(), 'variant': a.variant,
                            'node': a.node, 'ts': time.time()}, sort_keys=True) + '\n')
    print('VERDICT: %s %s' % (verdict, reason))


if __name__ == '__main__':
    main()
