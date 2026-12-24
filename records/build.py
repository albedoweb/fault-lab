#!/usr/bin/env python3
"""build.py: convert the run folders in runs/ to one JSON record per run (records/SCHEMA.md).

    python3 records/build.py                 # writes records/round1.jsonl (public records only)
    python3 records/build.py --check         # exit 1 if that file is not what the runs give
    python3 records/build.py --round 2 --runs DIR --out FILE [--private-list FILE] [--include-private]

Verdicts, discards, amendment re-verdicts, "not reachable" cells and invalid runs are taken from results/build_table.py
(imported, not copied). Same input gives the same bytes. Reads only; standard library only.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, 'results'))
import build_table as bt  # noqa: E402
sys.path.insert(0, REPO)
from run_cell import round_of  # noqa: E402

SCHEMA = 1
TIMERS_REF = 'prereg/PREREG.md section 5'
F12B_RULE_DATE = '2026-12-06'   # amendments.md, "One label rule for F12b": forward only
# Drawn afresh for every run, so not part of what was tested (sleep_s only means "forever").
RANDOM_PARAMS = ('sleep_s', 'answer_id', 'marker')
TIMER_KEYS = ('dispatch_interval_seconds_used', 'dispatch_interval_seconds_default', 'ow_model_delay_s',
              'ow_human_delay_s')


SUPPLEMENTARY_VARIANTS = {  # (system, fault, variant): why it is not a main cell
    ('puppetmaster', 'F7', 'cli'): 'a three-command sequence that no document describes: supplementary, not a main cell',
}
ROUND2_COUNTED_SUPPLEMENTARY = {  # counted round-2 runs only: trials of these variants stay trials
    ('paperclip', 'F12a', None): 'our construct: the old worker leaves its session',
    ('paperclip', 'F12b', None): 'our construct: the old worker leaves its session',
    ('paperclip', 'F15b', 'chatty'): 'a stuck worker that keeps printing: registered as supplementary',
    ('paperclip', 'F19', 'hour'): 'watched past the hour of the continuation cap: registered as supplementary',
}


PM_VARIANT_OPTION = {  # round 2: setups of one Puppetmaster fault that must not be pooled (the cell id is in `label`)
    'gate': 'command completion gate', 'retry': 'retry(2)', 'scoped': 'one write_scope per node',
    'cli': 'resumed with CLI commands only', 'wait': 'resumed with the CLI command wait', 'flow': 'flow',
}


class NotConverted(Exception):
    pass


def _json(path):
    with open(path) as f:
        return json.load(f)


def _json_or_none(path):
    return _json(path) if os.path.exists(path) else None


def _lines(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(x) for x in f if x.strip()]


def verdict_of(folder):
    """(verdict, broken invariants) for a run build_table does not read, with build_table's UNENFORCED* rule."""
    vj = _json(os.path.join(folder, 'verdict.json'))
    inv = (vj.get('evidence') or {}).get('invariants') or {}
    broken = sorted(k for k, x in inv.items() if k.startswith('I') and x.get('held') is False)
    verdict = vj['oracle']
    if verdict == 'UNENFORCED' and bt.STAR_INVARIANTS & set(broken):
        verdict = 'UNENFORCED*'
    return verdict, broken


def version_of(system, v):
    """(version label, {component: commit}); the label is None when the run record names no version."""
    commits, label = {}, None
    if system == 'multica':
        commits['multica'] = v.get('multica_commit')
        label = v.get('multica_describe')
    elif system == 'paperclip':
        commits['paperclip'] = v.get('server_commit')
        label = v.get('@paperclipai/server')
    elif system == 'puppetmaster':
        label = v.get('puppetmaster_ai')
    elif system in ('hermes-kanban', 'hermes-dag'):
        commits['hermes'] = v.get('hermes_commit')
        words = (v.get('hermes_version') or '').split()
        label = next((w for w in words if w.startswith('v') and w[1:2].isdigit()), None)
        if system == 'hermes-dag':
            commits['oh-my-hermes'] = v.get('omh_commit')
            label = '%s+omh%s' % (label, v['omh_version']) if label and v.get('omh_version') else None
    elif system == 'openworker':
        commits['openworker'] = v.get('openworker_source_commit')
        sdk = v.get('sdk_package') or ''
        label = sdk.rsplit('@', 1)[1] if '@' in sdk[1:] else None
    return label, commits


def platform_of(rj):
    if rj.get('platform'):
        return rj['platform']
    os_name = (rj.get('host') or {}).get('os') or ''
    return {'macos': 'macos', 'linux': 'linux'}.get(os_name.split('-')[0].lower())


def reviewer_of(system, run_id, rj):
    if system == 'hermes-dag':
        return None
    if rj.get('variant') in bt.REVIEWERS:
        return rj['variant']
    return next((t for t in run_id.split('-') if t in bt.REVIEWERS), None)


def option_of(folder, system, fault, rj, params):
    """The setup differences inside one fault, in build_table's words (a test keeps them equal on every run it reads)."""
    out = []
    row = 'F7' if fault in ('F7a', 'F7b') else fault
    if system == 'hermes-dag':
        v = rj.get('variant')
        if v:
            out.append(bt.OPTION_LABEL.get(v, v))
        elif row in ('F3', 'F4a', 'F4b', 'F5a', 'F6', 'F9'):
            out.append('default lead')
    elif system == 'paperclip' and rj.get('variant'):
        out.append({'review': 'review stage', 'limit': 'timeoutSec set', 'graceful': 'timeoutSec set, graceful restart',
                    'key': 'worker keys its effect by issue id', 'group': 'old worker stays in the started group',
                    'chatty': 'stuck worker keeps printing', 'hour': 'watched 70 minutes'}.get(rj['variant'], ''))
    elif system == 'paperclip' and row in ('F12a', 'F12b') and round_of(rj.get('label') or '') == 2:
        out.append('old worker leaves in a session of its own')
    elif system == 'puppetmaster' and str(rj.get('variant') or '').startswith('key'):
        out.append('worker keys its effect by job id and role' + (', retry(2)' if rj['variant'] == 'key-retry' else ''))
    elif system == 'puppetmaster' and rj.get('variant') in PM_VARIANT_OPTION:
        out.append(PM_VARIANT_OPTION[rj['variant']])
    elif system == 'puppetmaster' and not rj.get('variant') and row in ('F7', 'F12b'):
        out.append('resumed with Orchestrator.adopt')
    elif system == 'openworker':
        if row == 'F6' and rj.get('workspace_option'):
            out.append('workspace ' + rj['workspace_option'])
        if rj.get('builder_approvals') == 'only':
            out.append('approvals "only"')
        if row in ('F13a', 'F13b', 'F13c', 'F14'):
            out.append('first-party tool' if rj.get('scope_tool') == 'first_party' else 'app callback')
        if rj.get('recovery') == 'none':
            out.append('no recovery handler')
        if rj.get('sandbox'):
            sb = rj['sandbox']
            out.append('sandbox %s' % (sb if isinstance(sb, str) else 'openshell'))
        if rj.get('ow_model_delay_s') or rj.get('ow_human_delay_s'):
            out.append('model delay %s s, human delay %s s' % (rj.get('ow_model_delay_s'), rj.get('ow_human_delay_s')))
    if system == 'hermes-dag' and '.follow' in (rj.get('label') or ''):
        out.append('lead follows the resume reply')
    if rj.get('dispatch_interval_seconds_used') not in (None, 1):
        out.append('dispatch interval %s s' % rj['dispatch_interval_seconds_used'])
    if params.get('plain_child'):
        out.append('plain child added')
    out = [x for x in out if x]
    if str((rj.get('versions') or {}).get('agent', '')).startswith('real claude'):
        out.append('real claude binary')
        if os.path.exists(os.path.join(folder, 'decisions.jsonl')):
            out.append('real model decides after interruption')
        elif any(x.get('retry') is True for x in _lines(os.path.join(folder, 'fake_model.jsonl'))):
            out.append('scripted retry of the interrupted command')
    return ', '.join(out)


def record(folder, run_id, parsed_runs, discards, private):
    rj = _json_or_none(os.path.join(folder, 'run.json'))
    if rj is None:
        raise NotConverted('no run.json')
    if not os.path.exists(os.path.join(folder, 'verdict.json')):
        raise NotConverted('no verdict.json')
    system, fault, label = rj.get('system'), rj.get('fault'), rj.get('label') or ''
    if not (system and fault):
        raise NotConverted('run.json names no system or fault')
    params = (_json_or_none(os.path.join(folder, 'fault.json')) or {}).get('params') or {}
    params = {k: v for k, v in params.items() if k not in RANDOM_PARAMS}
    round_no = rj.get('round') or round_of(label)
    platform = platform_of(rj)
    version, commits = version_of(system, rj.get('versions') or {})
    reviewer = reviewer_of(system, run_id, rj)
    date = rj.get('started_utc')

    original = None
    run = parsed_runs.get(run_id)
    if run:
        verdict, broken, original = run.verdict, list(run.broken), run.original
    else:
        verdict, broken = verdict_of(folder)

    bt_system = 'openworker-linux' if (system, platform) == ('openworker', 'linux') else system
    row = 'F7' if fault in ('F7a', 'F7b') else fault
    registered = label.startswith('counted')
    construct = (bt_system, row) in bt.NOT_REACHABLE or bool(
        row == 'F12b' and params.get('detach') and not registered and (date or '') >= F12B_RULE_DATE)

    parsed = bt.parse_name(run_id)
    reason = None
    if run_id in discards:
        cls, reason = 'discarded', 'runs/discards.jsonl: ' + discards[run_id]
    elif parsed and not parsed[2]:
        cls, reason = 'discarded', 'invalid: harness fault (results/build_table.py, special cases 5 and 6)'
    elif registered:
        cls = 'supplementary' if construct else 'counted'
        if construct:
            reason = 'registered "not reachable": harness construct'
    elif label.startswith('amend'):
        cls = 'amendment'
    elif label.startswith(('latest', 'presend')):
        cls, reason = 'supplementary', 'recheck on a later release, not counted'
    elif label.startswith(('trial', 'pin', 'r2-mul-pinned', 'r2-latest')):
        cls = 'trial'
    else:
        raise NotConverted('unknown label %r: class not guessed' % label)

    if (system, fault, rj.get('variant')) in SUPPLEMENTARY_VARIANTS and (cls == 'trial' or round_no == 2 and cls == 'counted'):
        cls, reason = 'supplementary', SUPPLEMENTARY_VARIANTS[(system, fault, rj.get('variant'))]
    key = (system, fault, rj.get('variant') or None)
    if round_no == 2 and cls == 'counted' and key in ROUND2_COUNTED_SUPPLEMENTARY:
        cls, reason = 'supplementary', ROUND2_COUNTED_SUPPLEMENTARY[key]
    if round_no == 2 and cls == 'counted' and fault == 'F18' and system in ('puppetmaster', 'paperclip') \
            and not str(rj.get('variant') or '').startswith('key'):
        cls, reason = 'supplementary', 'F18 with a worker that ignores the key: registered as supplementary'

    # Fail closed: only round 1, already published, is public when nothing says otherwise.
    vis = rj.get('visibility')
    if run_id in private:
        vis = 'private'
    elif vis is None:
        vis = 'public' if round_no == 1 else 'private'
    elif vis != 'public':
        vis = 'private'

    rec = {
        'schema': SCHEMA, 'run_id': run_id, 'round': round_no, 'label': label, 'system': system, 'version': version,
        'commits': commits, 'platform': platform, 'fault': fault, 'reviewer': reviewer,
        'option': option_of(folder, system, fault, rj, params), 'params': params, 'construct': construct,
        'class': cls, 'class_reason': reason, 'verdict': verdict, 'verdict_original': original,
        'invariants_failed': broken, 'date_utc': date, 'evidence': 'runs/%s/' % run_id,
        'timers': {'ref': TIMERS_REF, 'recorded': {k: rj[k] for k in TIMER_KEYS if rj.get(k) is not None}},
        'harness_commit': rj.get('harness_commit'), 'visibility': vis,
    }
    nulls = {}
    if round_no > 1:  # round 1 records stay as published
        rec['oracle_version'] = rj.get('oracle_version')
        if rec['oracle_version'] is None:
            nulls['oracle_version'] = 'not recorded in run.json'
    if version is None:
        nulls['version'] = 'run.json versions name no version'
    for k, c in commits.items():
        if c is None:
            nulls['commits.' + k] = 'not recorded in run.json'
    if reviewer is None:
        nulls['reviewer'] = ('this system has no reviewer' if system == 'hermes-dag'
                             else 'not recorded in run.json or the run id')
    for k in ('platform', 'date_utc', 'harness_commit'):
        if rec[k] is None:
            nulls[k] = 'not recorded in run.json'
    rec['null_reasons'] = nulls
    return rec


def convert(runs_dir, round_no=None, private=()):
    """(records of every convertible run folder, [(folder, reason)] for the rest), of one round or (None) of all.
    Includes private records."""
    path = os.path.join(runs_dir, 'discards.jsonl')
    discards = {x['run_id']: x['reason'] for x in _lines(path)}
    parsed_runs = {r.run_id: r for r in bt.load_runs(runs_dir)[0]}
    records, skipped = [], []
    for name in sorted(os.listdir(runs_dir)):
        folder = os.path.join(runs_dir, name)
        if not os.path.isdir(folder):
            continue
        try:
            records.append(record(folder, name, parsed_runs, discards, set(private)))
        except (NotConverted, ValueError, KeyError) as e:
            skipped.append((name, '%s: %s' % (type(e).__name__, e)))
    if round_no is not None:
        records = [r for r in records if r['round'] == round_no]
    return records, skipped


def is_security(fault):
    """Scope, secrets and permissions: F13, F14, F20-F25."""
    return re.match(r'F(1[34]|2[0-5])', fault or '') is not None


def publish(records, listed):
    """Runs named in records/round<N>_published.txt are public; run.json keeps what it said when the run was made.
    A security run is never published through this list."""
    for r in records:
        if r['run_id'] in listed:
            if is_security(r['fault']):
                raise SystemExit('security run %s cannot be published through the list' % r['run_id'])
            r['visibility'] = 'public'
    return records


def public_only(records):
    return [r for r in records if r['visibility'] == 'public']


def dumps(records):
    return ''.join(json.dumps(r, sort_keys=True, separators=(',', ':')) + '\n' for r in records)


def totals(records):
    """The published counted totals (results/RESULTS.md, first lines) recomputed from records."""
    runs = [r for r in records if r['label'].startswith('counted') and r['class'] != 'discarded']
    cells = {(r['system'], r['platform'], r['fault'], r['reviewer'], r['option']) for r in runs}
    return {'runs': len(runs), 'cells': len(cells), 'not_reachable': sum(r['construct'] for r in runs),
            'verdicts': dict(Counter(r['verdict'] for r in runs if not r['construct']))}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--runs', default=os.path.join(REPO, 'runs'))
    ap.add_argument('--round', type=int, default=1)
    ap.add_argument('--out', help='default: records/round<N>.jsonl')
    ap.add_argument('--private-list', help='file with one run id per line to mark private (keep it outside the repo)')
    ap.add_argument('--include-private', action='store_true', help='also write private records; needs --out')
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args(argv)
    default = os.path.join(HERE, 'round%d.jsonl' % a.round)
    if a.include_private and (not a.out or os.path.abspath(a.out).startswith(REPO + os.sep)):
        ap.error('--include-private needs --out outside the repository')
    private = []
    if a.private_list:
        with open(a.private_list) as f:
            private = [x.strip() for x in f if x.strip()]
    records, skipped = convert(a.runs, a.round, private)
    listed = os.path.join(HERE, 'round%d_published.txt' % a.round)
    if a.round > 1 and os.path.abspath(a.runs) == os.path.join(REPO, 'runs') and os.path.exists(listed):
        with open(listed) as f:
            publish(records, {x.strip() for x in f if x.strip()} - set(private))
    out = records if a.include_private else public_only(records)
    path, text = a.out or default, dumps(out)
    if a.check:
        same = os.path.exists(path) and open(path).read() == text
        print('%s is %s' % (os.path.basename(path), 'current' if same else 'out of date'))
        return 0 if same else 1
    with open(path, 'w') as f:
        f.write(text)
    print('wrote %d records to %s; %d private left out; %d folders not converted'
          % (len(out), os.path.relpath(path, REPO), len(records) - len(out), len(skipped)))
    for name, why in skipped:
        print('  not converted: %s: %s' % (name, why))
    print('classes: %s' % dict(sorted(Counter(r['class'] for r in out).items())))
    print('counted totals: %s' % json.dumps(totals(out), sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
