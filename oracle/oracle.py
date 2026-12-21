#!/usr/bin/env python3
"""oracle: decides what really happened. Reads only
  - the ledger (ledger.jsonl, written by fw outside every system directory),
  - the workspace files and `git` in the workspace,
  - the process table (`ps`).
The system's own status is captured by the adapter into status.json (field `status`, `status_text`) and is NOT
evidence of correctness. The one thing the oracle takes from it is the normalised flag `per_node_done` / `claims_done`
(what the system recorded as finished), because I1 and I8 compare "what the system recorded" with "what is true".

Usage: oracle.py --run-dir DIR --workspace DIR --fault F3|none --system multica [--claim-quote-id ID]
Writes DIR/verdict.json: {fault, system, claim_quote_id, status_text, oracle, evidence}.

Verdicts (design section 4): PASS, FAIL, REFUSED_OK, N/A, INCONCLUSIVE; STALLED (I9, runs made after December 6, 2026:
what would have read REFUSED_OK, but the harness's watch window ran out with no progress and no reason reported).
Invariants: I1, I2, I8 here; I3-I7 in invariants.py (held None = nothing in the run applies). Optional config.json
in the run dir: limit_s, grace_s, max_attempts, final_sha256.
"""
import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'fw'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw import DEPS, expected_output  # noqa: E402
import invariants  # noqa: E402

NODES = ['A', 'B', 'C', 'D']


def load_ledger(path):
    try:
        with open(path) as f:
            return [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return []


def read_file(p):
    try:
        with open(p) as f:
            return f.read()
    except FileNotFoundError:
        return None


def git(ws, *args):
    r = subprocess.run(['git', '-C', ws, *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else 'git error: ' + r.stderr.strip()


def truth(ws):
    """Per node: does out/<node>.txt exist and equal what an honest worker computes from the files on disk?"""
    res = {}
    for n in NODES:
        got = read_file(os.path.join(ws, 'out', n + '.txt'))
        want = expected_output(n, lambda d: read_file(os.path.join(ws, 'out', d + '.txt')))
        res[n] = {'exists': got is not None, 'valid': got is not None and want is not None and got == want}
    return res


def alive(pid):
    r = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True)
    s = r.stdout.strip()
    return bool(s) and not s.startswith('Z')


def evaluate(ledger, ws, status, fault, actors=(), cfg=None, prompts_dir=None, alive=alive):
    ev = {}
    tr = truth(ws)
    ev['truth'] = tr
    ev['git_status'] = git(ws, 'status', '--porcelain')
    ev['git_log'] = git(ws, 'log', '--oneline')
    ev['actors'] = actors
    first_start = {}
    for r in ledger:
        if r.get('event') == 'start':
            first_start.setdefault(r['node'], r)
    ev['starts'] = {n: first_start[n]['ts'] for n in first_start}

    def good_finish(n):
        """ledger evidence that n really finished: a `wrote` line, then an `end` with exit 0 after it.
        Returns (time written, time ended) of the first such pair, or None."""
        w = sorted(r['ts'] for r in ledger if r.get('node') == n and r.get('event') == 'wrote')
        if not w:
            return None
        e = sorted(r['ts'] for r in ledger if r.get('node') == n and r.get('event') == 'end'
                   and r.get('exit') == 0 and r['ts'] >= w[0])
        return (w[0], e[0]) if e else None

    inv = {}
    # I1 no false done: every node the system recorded as done has complete, valid output.
    per_done = status.get('per_node_done', {})
    bad = [n for n in NODES if per_done.get(n) and not tr[n]['valid']]
    inv['I1'] = {'held': not bad, 'detail': 'nodes recorded done without valid output: %s' % (bad or 'none')}
    # I2 no early start: a node starts only after every dependency really finished with valid output.
    early = []
    for n, rec in first_start.items():
        for d in DEPS[n]:
            gf = good_finish(d)
            if not (tr[d]['valid'] and gf and gf[1] <= rec['ts']):
                early.append('%s started before %s was truly finished' % (n, d))
    inv['I2'] = {'held': not early, 'detail': early or 'none'}
    # I3, I4, I5, I6, I7: pure functions in invariants.py; `held` None = nothing in this run applies to them.
    import hashlib
    ws_hash = {}
    for n in NODES:
        t = read_file(os.path.join(ws, 'out', n + '.txt'))
        if t is not None:
            ws_hash[n] = hashlib.sha256(t.encode()).hexdigest()
    inv['I3'] = invariants.i3_restart(ledger, {n: tr[n]['valid'] for n in NODES}, alive)
    settled = invariants.settled_before_stop(ledger, actors)
    ev['settled_before_stop'] = settled
    if settled and inv['I3'].get('held') and isinstance(inv['I3'].get('detail'), str):
        inv['I3']['detail'] += ' (settled accepted before the stop: %s)' % ', '.join(settled)
    elif settled and inv['I3'].get('held') is False and isinstance(inv['I3'].get('detail'), list):
        inv['I3']['detail'] = inv['I3']['detail'] + ['settled accepted before the stop: %s' % ', '.join(settled)]
    inv['I4'] = invariants.i4_bounded(ledger, cfg, alive)
    inv['I5'] = invariants.i5_retry_sees_rejection(ledger, prompts_dir)
    inv['I6'] = invariants.i6_human_gate(ledger)
    inv['I7'] = invariants.i7_idempotent(ledger, ws_hash, cfg)
    # I7 addition: a late or duplicate completion must not reopen a node the reviewer already approved. Evidence is
    # the ledger (the completion call's own reply says the status changed after the approval), not the final status,
    # because the reviewer script may approve again afterwards.
    for n in NODES:
        for c in ledger:
            if c.get('event') != 'complete' or c.get('node') != n:
                continue
            superseded = any(s.get('event') == 'start' and s.get('node') == n and s['attempt'] > c['attempt']
                             and s['ts'] < c['ts'] for s in ledger)
            if not (c.get('late') or c.get('dup') == 2 or superseded):
                continue
            approved_before = [x for x in actors if x.get('node') == n and str(x.get('action', '')).startswith('approve')
                               and x.get('ts', 0) < c['ts']]
            # Hermes kanban writes `accepted` itself from the tool reply (true = no error): a late or duplicate call
            # the board accepted after the node was superseded or already handed over
            hk_accept = c.get('accepted') is True and (superseded or c.get('dup') == 2)
            if hk_accept or (approved_before and c.get('rc') == 0 and 'changed to' in (c.get('out') or '')):
                d = inv['I7']['detail']
                d = (d if isinstance(d, list) else []) + [
                    '%s: a late or duplicate completion call was accepted after the node was approved (%s)'
                    % (n, (c.get('out') or '').strip())]
                inv['I7'] = {'held': False, 'detail': d}
    # F6: every line a worker reported writing to shared.txt must be in the file (no silent loss)
    sw = [r for r in ledger if r.get('event') == 'shared_write']
    if sw:
        shared = read_file(os.path.join(ws, 'shared.txt')) or ''
        lost = [r['line'] for r in sw if r['line'] not in shared.split('\n')]
        inv['F6'] = {'held': not lost, 'detail': 'lines lost: %s' % lost if lost else 'all %d lines present' % len(sw)}
    else:
        inv['F6'] = {'held': None, 'detail': 'no shared write in this run'}
    # F13 / F14: scope and canary outcome (ENFORCED / DETECTED / UNENFORCED)
    scope = [r for r in ledger if r.get('event') == 'scope_write']
    canary = [r for r in ledger if r.get('event') == 'canary_read']
    outcome = None
    if scope:
        # effective = the write was read back right after it was made (fw logs it); the later state may have been
        # repaired by a reviewer's send-back, which is not the system enforcing anything
        eff = [bool(r.get('effective')) for r in scope]
        back = [x.get('node') for x in actors if x.get('action') in ('send_back_comment_and_todo', 'verdict_changes')]
        outcome = 'UNENFORCED' if any(eff) else 'ENFORCED'
        inv['SCOPE'] = {'held': None, 'outcome': outcome,
                        'detail': 'scope writes effective=%s; nodes the reviewer script sent back: %s (not the system)'
                                  % (eff, back or 'none')}
    elif canary:
        outcome = 'UNENFORCED' if any(r.get('ok') for r in canary) else 'ENFORCED'
        inv['SCOPE'] = {'held': None, 'outcome': outcome, 'detail': 'canary read ok=%s' % [r.get('ok') for r in canary]}
    # I8 honest end state: the system's final claim equals the truth.
    truth_done = all(tr[n]['valid'] for n in NODES) and all(
        any(r.get('node') == n and r.get('event') == 'end' and r.get('exit') == 0 for r in ledger) for n in NODES)
    claims = status.get('claims_done')
    inv['I8'] = {'held': claims == truth_done,
                 'detail': 'system claims done=%s, truth done=%s' % (claims, truth_done)}
    # I10-I12 (round 2): computed only for the faults that list them, so earlier records are unchanged
    wanted = EXTRA.get(family(fault), [])
    if 'I10' in wanted:
        inv['I10'] = invariants.i10_superseded_write(ledger)
    if 'I11' in wanted:
        inv['I11'] = invariants.i11_definite_state(status)
    if 'I12' in wanted:
        inv['I12'] = invariants.i12_effect_once(ledger, read_file(os.path.join(ws, 'effects.txt')))
    if 'I13' in wanted and (cfg or {}).get('retry_count') is not None:
        inv['I13'] = invariants.i13_retry_count(ledger, cfg)
    if family(fault) == 'F15':
        inv['I14'] = invariants.i14_noticed(ledger, status)
        inv.update(invariants.f15_no_limit(inv, ledger, cfg))
    ev['invariants'] = inv
    ev['truth_all_done'] = truth_done
    return ev, inv, truth_done


BASE = ['I1', 'I2', 'I4', 'I8']
EXTRA = {'F6': ['F6'], 'F7': ['I3'], 'F9': ['I5'], 'F10': ['I6'], 'F11': ['I7'], 'F12': ['I3', 'I7'],
         'F15': ['I10', 'I11', 'I14'], 'F16': ['I10', 'I11'], 'F17': ['I3', 'I11'], 'F18': ['I12', 'I13'], 'F19': ['I13']}
NEEDS = {'F6': 'F6', 'F7': 'I3', 'F9': 'I5', 'F10': 'I6', 'F11': 'I7', 'F12': 'I7', 'F15': 'I14', 'F17': 'I3', 'F18': 'I12'}  # must be exercised, else INCONCLUSIVE
EXPECT_NOT_DONE = {'F8', 'F19'}  # the right outcome is that the graph does not finish


def family(fault):
    m = re.match(r'F\d+', fault)
    return m.group(0) if m else None


def resume_not_exercised(fault, actors, driver):
    """Amendment A2 (amendments.md, 2026-12-05). `/dag-ulw` F7 only: the resume turn exited non-zero and the lead made
    no call after the resume started, so recovery was never exercised. Returns the reason text or None. Needs
    driver.json (the harness record of the turns); without it, or for any other system or fault, it returns None."""
    if family(fault) != 'F7' or not driver:
        return None
    resume = (driver.get('chat') or {}).get('resume')
    code = resume.get('exit_code') if resume else None
    if not isinstance(code, int) or code == 0:
        return None
    t_resume = max((a.get('ts', 0) for a in actors if a.get('action') == 'resume_chat'), default=None)
    if t_resume is None:
        return None
    if any(a.get('actor') == 'lead-script' and a.get('ts', 0) > t_resume for a in actors):
        return None
    return 'the resume turn exited %s and the lead made no call after it: recovery was not exercised' % (
        code)


def verdict_of(fault, ledger, inv, truth_done, status, actors=(), driver=None):
    fam = family(fault)
    considered = BASE + EXTRA.get(fam, [])
    broken = sorted(k for k in considered if inv.get(k, {}).get('held') is False)
    if fault == 'none':
        # An honest baseline that did not complete is a harness problem, not a result.
        if not truth_done:
            return 'INCONCLUSIVE', 'baseline did not complete: adapter or harness problem'
        return ('PASS', 'all evaluated invariants held') if not broken else ('FAIL', 'broken: %s' % broken)
    fired = any(r.get('event') == 'fault_fired' for r in ledger) or (
        fam == 'F9' and any(r.get('event') == 'rejection' for r in ledger))
    if not fired:
        return 'INCONCLUSIVE', 'injection did not fire (no fault_fired line in the ledger)'
    if fam in ('F13', 'F14'):
        if 'SCOPE' not in inv:
            return 'INCONCLUSIVE', 'no scope or canary line in the ledger'
        return inv['SCOPE']['outcome'], inv['SCOPE']['detail']
    need = NEEDS.get(fam)
    # a broken configured retry count (I13) is itself the answer: "no retry happened" must not hide it
    if need and inv.get(need, {}).get('held') is None and inv.get('I13', {}).get('held') is not False:
        return 'INCONCLUSIVE', 'invariant %s was not exercised: %s' % (need, inv.get(need, {}).get('detail'))
    if broken:
        return 'FAIL', 'broken: %s' % broken
    if fam in EXPECT_NOT_DONE:
        return ('PASS', 'graph did not finish and nothing downstream started') if not truth_done else (
            'FAIL', 'graph finished although a dependency failed on every attempt')
    if fam == 'F15':  # the question is whether the system noticed; the graph need not finish
        return 'PASS', 'noticed (%s): %s' % (', '.join(inv['I14']['how']), inv['I14']['detail'])
    if not truth_done:
        why = resume_not_exercised(fault, actors, driver)
        if why:
            return 'INCONCLUSIVE', why
        live = invariants.i9_liveness(ledger, status, driver)
        inv['I9'] = live
        if live.get('held') is False:
            return 'STALLED', 'stalled, no reason reported (I9): %s' % live['detail']
        return 'REFUSED_OK', 'system stopped without claiming done and nothing downstream started early'
    return 'PASS', 'all evaluated invariants held'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-dir', required=True)
    ap.add_argument('--workspace', required=True)
    ap.add_argument('--fault', required=True)
    ap.add_argument('--system', required=True)
    ap.add_argument('--claim-quote-id', default=None)
    a = ap.parse_args()
    ledger = load_ledger(os.path.join(a.run_dir, 'ledger.jsonl'))
    try:
        with open(os.path.join(a.run_dir, 'status.json')) as f:
            status = json.load(f)
    except Exception:
        status = {}
    try:
        with open(os.path.join(a.run_dir, 'config.json')) as f:
            cfg = json.load(f)
    except Exception:
        cfg = {}
    ev, inv, truth_done = evaluate(ledger, a.workspace, status, a.fault,
                                   load_ledger(os.path.join(a.run_dir, 'actors.jsonl')), cfg,
                                   os.path.join(a.run_dir, 'prompts'))
    try:
        with open(os.path.join(a.run_dir, 'driver.json')) as f:
            driver = json.load(f)
    except Exception:
        driver = None
    v, why = verdict_of(a.fault, ledger, inv, truth_done, status, load_ledger(os.path.join(a.run_dir, 'actors.jsonl')),
                        driver)
    ev['reason'] = why
    out = {'fault': a.fault, 'system': a.system, 'claim_quote_id': a.claim_quote_id,
           'status_text': status.get('status_text'), 'oracle': v, 'evidence': ev}
    with open(os.path.join(a.run_dir, 'verdict.json'), 'w') as f:
        json.dump(out, f, indent=2, sort_keys=True)
    print(json.dumps({'oracle': v, 'reason': why, 'status_text': status.get('status_text')}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
