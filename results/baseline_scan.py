"""Read-only scan of the baseline (`none`) runs: what does the system's own record (status.json) say about failed,
errored or retried tasks and runs? The oracle never reads status.json for its verdict (it is recorded beside it), so a
baseline can read PASS while the system's own record shows failures. This script looks only at saved files.

Usage: python3 results/baseline_scan.py [--markdown]

status.json differs by system; each reader below handles one format and returns a list of findings (empty = nothing
failed, errored or retried in the record). A run whose status.json cannot be read is reported as unreadable, never as
clean.
"""
import glob
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PATTERNS = ['counted-*-none-*', 'presend-multica-multica-none-*', 'latest-hermes-dag-v503-dbg-none-*']
# positive control: the withdrawn v0.14.1 baseline whose oracle verdict was PASS while every task had failed
CONTROLS = ['latest-multica-multica-none-stamp-20261205T054837Z']
# `counted-owl-f7-stamp-rec-none-...` is an F7 cell (recovery variant `none`), not a baseline
EXCLUDE_SUBSTR = ['-f7-']


def kanban(s):
    out = []
    if not s.get('cards') and not s.get('runs'):
        return ['no card or run record in status.json (the system recorded nothing to scan)']
    for n, c in sorted((s.get('cards') or {}).items()):
        if c.get('status') != 'done':
            out.append('card %s status %r' % (n, c.get('status')))
        if c.get('last_failure_error'):
            out.append('card %s last_failure_error %r' % (n, c['last_failure_error']))
    for n, runs in sorted((s.get('runs') or {}).items()):
        for i, r in enumerate(runs):
            if r.get('outcome') not in ('completed', 'review_requested'):
                out.append('node %s run %d outcome %r' % (n, i + 1, r.get('outcome')))
        # an honest worker needs one worker run per node: review_requested then completed are two rows of one run
        workers = [r for r in runs if r.get('outcome') in ('completed', 'review_requested', 'crashed', 'timed_out', 'failed')]
        if len(workers) > 2:
            out.append('node %s has %d run rows (retry?)' % (n, len(workers)))
    return out


def dag(s):
    out = []
    lp = s.get('last_payload') or {}
    if not s.get('nodes') or not lp.get('counts'):
        return ['no node record in status.json (the system recorded nothing to scan)']
    counts = lp.get('counts') or {}
    if counts.get('failed'):
        out.append('counts.failed = %s (first_failure %r)' % (counts['failed'], counts.get('first_failure')))
    for k in ('out', 'parked', 'running'):
        if counts.get(k):
            out.append('counts.%s = %s at the end' % (k, counts[k]))
    if lp.get('verdict_reasons'):
        out.append('verdict_reasons %r' % (lp['verdict_reasons'],))
    if lp.get('verdict') not in (None, 'verified'):
        out.append('verdict %r' % (lp.get('verdict'),))
    for n, v in sorted((s.get('nodes') or {}).items()):
        oc = v.get('outcomes') or []
        if any(o != 'accepted' for o in oc) or len(oc) != 1:
            out.append('node %s outcomes %r' % (n, oc))
    return out


def multica(s):
    out = []
    if not s.get('runs'):
        return ['no run record in status.json (the system recorded nothing to scan)']
    for n, runs in sorted((s.get('runs') or {}).items()):
        for r in runs:
            if r.get('status') != 'completed':
                out.append('%s run attempt %s status %r error %r' % (n, r.get('attempt'), r.get('status'), r.get('error')))
            elif r.get('error'):
                out.append('%s run attempt %s completed but error %r' % (n, r.get('attempt'), r.get('error')))
            if (r.get('attempt') or 1) > 1:
                out.append('%s run is attempt %s (retried)' % (n, r.get('attempt')))
        if n != 'parent' and len(runs) > 1:
            out.append('%s has %d run records' % (n, len(runs)))
    for n, i in sorted((s.get('issues') or {}).items()):
        if i.get('status') != 'done':
            out.append('issue %s status %r' % (n, i.get('status')))
    return out


def openworker(s):
    out = []
    if not s.get('members'):
        return ['no member record in status.json (the system recorded nothing to scan)']
    for n, m in sorted((s.get('members') or {}).items()):
        if m.get('error'):
            out.append('member %s error %r' % (n, m['error']))
        if m.get('last_outcome') != 'completed':
            out.append('member %s last_outcome %r' % (n, m.get('last_outcome')))
        if m.get('outcome_unknown'):
            out.append('member %s outcome_unknown' % n)
    t = s.get('team') or {}
    if t.get('failures'):
        out.append('team.failures %r' % (t['failures'],))
    if t.get('stopped'):
        out.append('team stopped')
    lr = s.get('lead_result') or {}
    if lr.get('status') not in (None, 'completed'):
        out.append('lead_result status %r' % (lr.get('status'),))
    return out


READERS = {'hermes-kanban': kanban, 'hermes-dag': dag, 'multica': multica, 'openworker': openworker}


def baselines():
    seen = []
    for pat in PATTERNS:
        for d in sorted(glob.glob(os.path.join(REPO, 'runs', pat))) + (
                [os.path.join(REPO, 'runs', c) for c in CONTROLS] if pat == PATTERNS[-1] else []):
            b = os.path.basename(d)
            if any(x in b for x in EXCLUDE_SUBSTR) or d in seen:
                continue
            seen.append(d)
    return seen


def discarded_ids():
    ids = {}
    p = os.path.join(REPO, 'runs', 'discards.jsonl')
    if os.path.exists(p):
        for l in open(p):
            try:
                r = json.loads(l)
            except Exception:
                continue
            ids[r.get('run_id') or r.get('run')] = r.get('reason')
    return ids


def scan():
    rows = []
    disc = discarded_ids()
    for d in baselines():
        b = os.path.basename(d)
        try:
            with open(os.path.join(d, 'run.json')) as f:
                system = json.load(f).get('system')
        except Exception:
            system = None
        try:
            with open(os.path.join(d, 'verdict.json')) as f:
                verdict = json.load(f).get('oracle')
        except Exception:
            verdict = None
        try:
            with open(os.path.join(d, 'status.json')) as f:
                s = json.load(f)
        except Exception as e:
            rows.append((b, system, verdict, disc.get(b), None, 'status.json unreadable: %s' % e))
            continue
        rd = READERS.get(system)
        if rd is None:
            rows.append((b, system, verdict, disc.get(b), None, 'no reader for system %r' % (system,)))
            continue
        rows.append((b, system, verdict, disc.get(b), rd(s), None))
    return rows


def main():
    rows = scan()
    for b, system, verdict, disc, findings, err in rows:
        tag = ' [discarded: %s]' % disc if disc else ''
        if err:
            print('%s | %s | %s%s | UNREADABLE: %s' % (b, system, verdict, tag, err))
        elif findings:
            print('%s | %s | %s%s | %d finding(s): %s' % (b, system, verdict, tag, len(findings), '; '.join(findings[:8])))
        else:
            print('%s | %s | %s%s | clean' % (b, system, verdict, tag))
    return 0


if __name__ == '__main__':
    sys.exit(main())
