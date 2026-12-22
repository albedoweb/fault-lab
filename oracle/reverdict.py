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


def reverdict_frozen(run_dir):
    """Re-read a saved round-2 run with the rules as they stand for the pre-registration and write
    `verdict.prereg-r2.json` beside the original. What needs the workspace (I1, the shared file, the effect file, the
    truth of the outputs, scope) is taken from the saved evidence; everything read from the ledger, the status record,
    the harness log and the registered cell settings is computed again. A process counts as alive if the saved evidence
    says it was."""
    import faults

    def load(n, default=None):
        try:
            with open(os.path.join(run_dir, n)) as f:
                return json.load(f)
        except FileNotFoundError:
            return default
    old, run = load('verdict.json'), load('run.json')
    fault, system, variant = old['fault'], old['system'], run.get('variant') or ''
    ledger = oracle.load_ledger(os.path.join(run_dir, 'ledger.jsonl'))
    status, driver = load('status.json', {}), load('driver.json')
    actors = oracle.load_ledger(os.path.join(run_dir, 'actors.jsonl'))
    said = oracle.load_ledger(os.path.join(run_dir, 'omh_payloads.jsonl'))  # as the adapter now records it
    last = next((r for r in reversed(said) if r.get('status_line')), {})
    if last.get('state') != 'done' and 'left work to review' in str(last.get('say')):
        status = dict(status, reason=str(last['say'])[:300])
    ev = old.get('evidence') or {}
    inv = dict(ev.get('invariants') or {})
    new = {'fault': fault, 'system': system, 'original_oracle': old['oracle'], 'original_reason': ev.get('reason'),
           'oracle_version': run_cell.oracle_version(),
           'rule': 'round-2 rules of the pre-registration (prereg/round2/PREREG.md); same saved evidence, original untouched'}
    if inv:
        if system in ('puppetmaster', 'paperclip') and fault != 'none':
            cfg = faults.build(fault, system, variant or None)['cfg']
        else:
            cfg = load('config.json', {})
        for r in (driver or {}).get('log') or []:
            if r.get('event') == 'worker_runtime_killed' and fault == 'F16':
                ledger.append({'event': 'supervisor_killed', 'node': 'B', 'attempt': 1, 'ts': r['ts']})
        if system == 'puppetmaster' and fault in ('F15a', 'F15b'):
            t = min((r['ts'] for r in ledger if r.get('event') == 'fault_fired'), default=0)
            ledger += [dict(r, ts=max(r['ts'], t)) for r in invariants.pm_reports(load('pm_events.json', []))
                       if r['ts'] >= t - 1]
        said = ' '.join(map(str, (inv.get('I4') or {}).get('detail') or []))
        living = {int(x) for m in re.findall(r'still alive: \[([\d, ]*)\]', said) for x in m.split(',') if x.strip()}
        living |= {s['pid'] for s in ledger if s.get('event') == 'start'
                   and '%s attempt %d never ended and is still alive' % (s['node'], s['attempt']) in said}
        alive = lambda pid: pid in living
        truth = ev.get('truth_all_done') and not any(str(r.get('note', '')).startswith('garbage') and not any(
            x.get('event') == 'end' and x.get('node') == r.get('node') and x.get('attempt') != r.get('attempt')
            and x.get('exit') == 0 for x in ledger) for r in ledger)
        early = oracle.early_starts(ledger)
        inv['I2'] = {'held': not early, 'detail': early or 'none'}
        ws_valid = {n: v.get('valid') for n, v in (ev.get('truth') or {}).items()}
        inv['I3'] = invariants.i3_restart(ledger, ws_valid, alive, round_no=2)
        inv['I4'] = invariants.i4_bounded(ledger, cfg, alive, round_no=2)
        inv['I6'] = invariants.i6_human_gate(ledger, round_no=2)
        if 'per_node_done' not in status:
            inv['I1'] = {'held': None, 'detail': 'the status record does not say what is recorded done'}
        claims = status.get('claims_done')
        inv['I8'] = {'held': None if claims is None else claims == truth,
                     'detail': 'system claims done=%s, truth done=%s' % (claims, truth)}
        writers = {r['node'] for r in ledger if r.get('event') == 'shared_write'}
        if (inv.get('F6') or {}).get('held') and len(writers) < 2:
            inv['F6'] = {'held': None, 'detail': 'only one worker wrote the shared file: injection incomplete'}
        fam = oracle.family(fault) if fault != 'none' else None
        wanted = oracle.EXTRA.get(fam, [])
        for k in ('I10', 'I11', 'I13', 'I14'):
            inv.pop(k, None)
        if 'I10' in wanted:
            inv['I10'] = invariants.i10_superseded_write(ledger)
        if 'I11' in wanted:
            inv['I11'] = invariants.i11_definite_state(status)
        if 'I12' in wanted:
            again = invariants.i12_effect_once(ledger, '')
            if again['held'] is None or 'I12' not in inv:  # otherwise keep the saved reading of the effects file
                inv['I12'] = again
        if 'I13' in wanted and cfg.get('retry_count') is not None:
            inv['I13'] = invariants.i13_retry_count(ledger, cfg, fault)
        if oracle.notice_rule(fault, cfg, 2):
            inv['I14'] = invariants.i14_noticed_r2(ledger, status, cfg, oracle.observed_until(driver))
            inv.update(invariants.f15_no_limit(inv, ledger, cfg))
        v, why = oracle.verdict_of(fault, ledger, inv, truth, status, actors, driver, round_no=2, cfg=cfg)
        new.update(oracle=v, reason=why, invariants=inv, survivors_by_kind=oracle.survivors_by_kind(ledger, alive),
                   graph_finished=bool(truth))
    else:  # the harness stopped the run before the oracle
        new.update(oracle=old['oracle'], reason=ev.get('reason'))
    with open(os.path.join(run_dir, 'verdict.prereg-r2.json'), 'w') as f:
        json.dump(new, f, indent=2, sort_keys=True)
    return new


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('runs', nargs='+')
    ap.add_argument('--scratch', default=None)
    ap.add_argument('--round2', action='store_true', help='apply the round-2 rules I12/I13 to F18/F19 runs')
    ap.add_argument('--prereg2', action='store_true', help='apply I14 and the no-limit reading to F15 runs')
    ap.add_argument('--frozen', action='store_true', help='apply every round-2 rule, into verdict.prereg-r2.json')
    a = ap.parse_args()
    for r in a.runs:
        n = reverdict_frozen(r) if a.frozen else reverdict_prereg2(r) if a.prereg2 else reverdict_round2(r) if a.round2 else reverdict(r, a.scratch)
        print(os.path.basename(os.path.normpath(r)), n['original_oracle'], '->', n['oracle'], '|', n['reason'])
