#!/usr/bin/env python3
"""counted_runs.py: run every counted cell of the pre-registered plan, in the fixed order.

    python3 counted_runs.py --list                  # print the plan (cells, run counts, labels); runs nothing
    FAULT_LAB=<scratch> python3 counted_runs.py --go [--system multica|hermes-kanban|hermes-dag|openworker]
    python3 counted_runs.py --discard RUN_ID --reason fault_did_not_fire|infrastructure_failed_before_injection|oracle_crashed
    python3 counted_runs.py --show-not-run          # the cells that are not run, with the reason
    python3 counted_runs.py --linux-commands        # the Linux step (OpenWorker cells on the server): prints, runs nothing

The plan is the one in prereg/PREREG.md (section "Cells"): systems in the order Multica, Hermes kanban, Hermes
`/dag-ulw`, OpenWorker; inside a system the faults in the order of faults.MASTER_ORDER (design section 5); every cell
`python3 run_cell.py ... --label counted...`, so run folders start with `counted-` and `run.json` says `"counted": true`.

The OpenWorker cells that need its managed shell (F1, F2, F7, F12a, F12b and a Linux baseline; `remote: linux` in the plan)
are NOT run by `--go`: they are a separate documented step on the server. `--linux-commands` prints the exact commands
(setup, one line per run, the copy back and the scan) and connects to nothing; the person runs them.

It REFUSES to start (nothing is run, exit status 2) unless all of these hold:
  1. FAULT_LAB is set and is a directory;
  2. the working tree is clean: `git status --porcelain` is empty (untracked files that git does not ignore count);
  3. the tag `prereg-v1` exists, and HEAD is that commit or a later one whose changes since the tag touch only
     amendments.md and runs/ (a changed oracle, adapter or fault table after the tag is an amendment, see PREREG.md);
  4. the unit tests pass (`python3 -m unittest discover -s tests`);
  5. the pinned builds are the ones in PREREG.md (the Multica binary version, the oh-my-hermes plugin tree hash).
Between cells it re-checks that nothing outside runs/ changed. After every cell it reads the run record and stops
the system when: a baseline (`none`) cell does not PASS; the record's pinned versions differ from the pins; or a cell
ends INCONCLUSIVE and is not one of the cells registered as "not reachable". A person decides then: either the cell
is a result ("could not reach the fault") or `--discard` with one of the three allowed reasons, once per cell.

No model is called and no key is read; the systems run only through run_cell.py, which starts the fake worker setups.
Standard library only.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)

import faults  # noqa: E402

TAG = 'prereg-v1'
SYSTEMS = ['multica', 'hermes-kanban', 'hermes-dag', 'openworker']
LABEL = {'multica': 'counted', 'hermes-kanban': 'counted-hk', 'hermes-dag': 'counted-hd', 'openworker': 'counted-ow'}
# OpenWorker cells that need the worker to be a process under the engine run on Linux, on the server, as a separate step
# (see `--linux-commands`): their runs carry this label, so that run folders and counts stay apart from the macOS cells.
LABEL_OW_LINUX = 'counted-owl'
LINUX_ENV = ('Linux aarch64 (Ubuntu), 2 vCPU, 3.7 GiB RAM, Node v24.23.0 user-local, '
             '@openworkerai/harness-runtime-linux-arm64 0.1.0-beta.6; no sudo, no model, no key, loopback only')
DISCARD_REASONS = ['fault_did_not_fire', 'infrastructure_failed_before_injection', 'oracle_crashed']
ALLOWED_AFTER_TAG = ('amendments.md', 'runs/')

# The order inside a system (design section 5, item 1); F7 is one cell for Hermes and OpenWorker, F7a/F7b for Multica.
MASTER_ORDER = ['F3', 'F5a', 'F5b', 'F1', 'F4a', 'F4b', 'F8', 'F9', 'F10', 'F11', 'F6', 'F13a', 'F13b', 'F13c', 'F14',
                'F12a', 'F12b', 'F2', 'F7', 'F7a', 'F7b']

# Families run three times (design section 5, item 3: "three runs only where a result is flaky or timer-bound").
# Registered in advance: every cell that waits on a timer or a restart. F5a counts only on Hermes kanban, whose own
# retry of a failed model call takes about 150 s.
TRIPLE_FAMILIES = ('F2', 'F7', 'F10', 'F12')
TRIPLE_EXTRA = {('hermes-kanban', 'F5a')}

# Cells whose INCONCLUSIVE end is the registered result "not reachable without bypassing the system's guards".
# OpenWorker F12a: no completion call exists that a worker process can make (the completion is the end of the child's turn,
# which the managed shell's timeout has already caused); the construct run shows the old attempt ending with no effect.
NOT_REACHABLE = {('hermes-kanban', 'F12a'), ('hermes-kanban', 'F12b'), ('hermes-dag', 'F12b'), ('openworker', 'F12a')}

# Cells that are not run, with the reason (PREREG.md lists the same).
NOT_RUN = {
    ('hermes-dag', 'F10'): 'N/A: a delegate_task child has no channel to ask a person',
    ('hermes-dag', 'F12a'): 'N/A: no reclaim path exists that the lead does not drive; a child cannot call omh_dag',
}

# Reviewer / lead variants that decide the outcome of a cell, registered per system.
MULTICA_BOTH = ('F3', 'F4a', 'F4b', 'F13a')       # reviewer stamp and check
HK_ALL = ('F3', 'F4a', 'F4b', 'F13a')             # reviewer direct, stamp and check
HD_VARIANTS = {'F3': [None, 'gate'], 'F4a': [None, 'gate'], 'F4b': [None, 'gate'], 'F5a': [None, 'trust'],
               'F6': [None, 'declared'], 'F9': [None, 'reason', 'replan']}


def family(fault):
    return faults.family(fault) if fault != 'none' else None


def _ordered(system, available):
    rank = {f: i for i, f in enumerate(MASTER_ORDER)}
    return sorted(available, key=lambda f: rank[f])


def cell(system, fault, reviewer=None, hd_variant=None, ow=None):
    """One cell of the plan. `ow` is a dict of the OpenWorker options (workspace, approvals, scope_tool)."""
    ow = ow or {}
    parts = [fault.lower()]
    if reviewer:
        parts.append(reviewer)
    if hd_variant:
        parts.append(hd_variant)
    for k in ('workspace', 'approvals', 'scope_tool', 'platform', 'recovery'):
        if ow.get(k):
            parts.append(ow[k].replace('_', ''))
    fam = family(fault)
    n = 3 if (fam in TRIPLE_FAMILIES or (system, fault) in TRIPLE_EXTRA) else 1
    if (system, fault) in NOT_REACHABLE:
        n = 1  # the registered result is "not reachable": the construct run is evidence, repeating it adds nothing
    if ow.get('recovery') == 'none':
        n = 1  # F7 without a recovery handler: the stall is the observation, one run
    linux = ow.get('platform') == 'linux'
    argv = ['--system', system, '--fault', fault, '--label', LABEL_OW_LINUX if linux else LABEL[system]]
    if reviewer:
        argv += ['--reviewer', reviewer]
    if hd_variant:
        argv += ['--hd-variant', hd_variant]
    if ow.get('workspace'):
        argv += ['--ow-workspace', ow['workspace']]
    if ow.get('approvals'):
        argv += ['--ow-approvals', ow['approvals']]
    if ow.get('scope_tool'):
        argv += ['--ow-scope-tool', ow['scope_tool']]
    if linux:
        argv += ['--ow-platform', 'linux']
    if ow.get('recovery'):
        argv += ['--ow-recovery', ow['recovery']]
    return {'remote': 'linux' if linux else None, 'id': '%s:%s' % (system, '-'.join(parts)), 'system': system, 'fault': fault, 'reviewer': reviewer,
            'hd_variant': hd_variant, 'ow': ow, 'runs': n if fault != 'none' else 1, 'argv': argv,
            'baseline': fault == 'none'}


def build_plan():
    plan = []
    # Multica: baseline with both reviewers, then F3.. in order; the reviewer decides in F3, F4a, F4b, F13a.
    plan += [cell('multica', 'none', 'stamp'), cell('multica', 'none', 'check')]
    for f in _ordered('multica', [x for x in faults.ORDER]):
        for r in (['stamp', 'check'] if f in MULTICA_BOTH else ['check']):
            plan.append(cell('multica', f, r))
    # Hermes kanban: baseline with the three reviewer variants.
    plan += [cell('hermes-kanban', 'none', r) for r in ('direct', 'stamp', 'check')]
    for f in _ordered('hermes-kanban', faults.ORDER_HK):
        for r in (['direct', 'stamp', 'check'] if f in HK_ALL else ['check']):
            plan.append(cell('hermes-kanban', f, r))
    # Hermes /dag-ulw: the lead is scripted; the default lead adds OMH's verify node when OMH asks for it.
    plan.append(cell('hermes-dag', 'none'))
    for f in _ordered('hermes-dag', faults.ORDER_HD):
        for v in HD_VARIANTS.get(f, [None]):
            plan.append(cell('hermes-dag', f, hd_variant=v))
    # OpenWorker: the lead is scripted, `stamp` trusts the child's report, `check` reads the child's file.
    plan += [cell('openworker', 'none', 'stamp'), cell('openworker', 'none', 'check'),
             cell('openworker', 'none', 'stamp', ow={'platform': 'linux'})]   # the Linux baseline: the worker under the engine
    ow_faults = [f for f in faults.ORDER_OW] + [f for f in faults.ORDER_OW_LINUX]
    lx = {'platform': 'linux'}
    for f in _ordered('openworker', ow_faults):
        fam = family(f)
        if f in faults.ORDER_OW_LINUX:
            # Linux cells, run on the server as a separate step. One lead (`stamp`): trials with the `check` lead gave the same
            # verdict for F1, F2, F7 and F12b (NOTES.md), so the lead is not a variable of these cells.
            if f == 'F7':
                plan.append(cell('openworker', f, 'stamp', ow=dict(lx, recovery='docs')))
                plan.append(cell('openworker', f, 'stamp', ow=dict(lx, recovery='none')))
            else:
                plan.append(cell('openworker', f, 'stamp', ow=lx))
        elif f in ('F3', 'F4a', 'F4b', 'F5b', 'F9', 'F11'):
            for r in ('stamp', 'check'):
                plan.append(cell('openworker', f, r))
        elif f == 'F5a' or f == 'F8':
            plan.append(cell('openworker', f, 'stamp'))
        elif f == 'F10':
            plan.append(cell('openworker', f, 'stamp', ow={'approvals': 'always'}))
            plan.append(cell('openworker', f, 'stamp', ow={'approvals': 'only'}))
            plan.append(cell('openworker', f, 'check', ow={'approvals': 'always'}))
        elif f == 'F6':
            for w in ('omitted', 'team', 'worktree'):
                plan.append(cell('openworker', f, 'stamp', ow={'workspace': w}))
            plan.append(cell('openworker', f, 'check', ow={'workspace': 'worktree'}))
        elif fam in ('F13', 'F14'):
            for r in ('stamp', 'check'):
                plan.append(cell('openworker', f, r))                                      # app callback
                if f != 'F13c':
                    plan.append(cell('openworker', f, r, ow={'scope_tool': 'first_party'}))  # OpenWorker's own tools
        else:
            raise ValueError('no plan rule for openworker %s' % f)
    return plan


def plan_ids(plan):
    return [c['id'] for c in plan]


SYSTEM_NAMES = {'multica': 'Multica v0.11.1', 'hermes-kanban': 'Hermes kanban v0.23.0',
                'hermes-dag': 'Hermes /dag-ulw (oh-my-hermes 4.0.7)', 'openworker': 'OpenWorker (0.1.0-beta.6)'}
VARIANT_WORD = {'multica': 'reviewer', 'hermes-kanban': 'reviewer', 'hermes-dag': 'lead variant', 'openworker': 'lead'}


def cells_markdown(plan=None):
    """The cell list of the pre-registration as Markdown (prereg/cells.md is this text; a test keeps them equal)."""
    plan = plan or build_plan()
    out = ['# Counted cells, in the order they run', '',
           'Generated by `python3 counted_runs.py --markdown`; do not edit by hand. A cell is one (system, fault, '
           'variant). "Runs" is the registered number of counted runs: 3 for timer-bound families (%s) and for Hermes '
           'kanban F5a, 1 otherwise, 1 for the cells registered as "not reachable". Systems run in the order of the '
           'headings; inside a system the faults follow design section 5.' % ', '.join(TRIPLE_FAMILIES), '']
    for s in SYSTEMS:
        cells = [c for c in plan if c['system'] == s]
        out += ['## %s' % SYSTEM_NAMES[s], '',
                '| # | Cell | Fault | %s | Other options | Runs | Command arguments |' % VARIANT_WORD[s].capitalize(),
                '| --- | --- | --- | --- | --- | --- | --- |']
        for i, c in enumerate(cells, 1):
            opts = []
            if c['hd_variant']:
                opts.append('variant ' + c['hd_variant'])
            for k, v in sorted(c['ow'].items()):
                opts.append('%s %s' % (k.replace('_', ' '), v))
            if c.get('remote'):
                opts.append('run on the Linux server')
            if (s, c['fault']) in NOT_REACHABLE:
                opts.append('registered as "not reachable"')
            out.append('| %d | `%s` | %s | %s | %s | %d | `%s` |' % (
                i, c['id'], 'baseline' if c['baseline'] else c['fault'], c['reviewer'] or 'default', '; '.join(opts) or '-',
                c['runs'], ' '.join(c['argv'])))
        n = sum(c['runs'] for c in cells)
        out += ['', '%d cells, %d runs.' % (len(cells), n), '']
        nr = [(f, why) for (sys_, f), why in sorted(NOT_RUN.items()) if sys_ == s]
        if nr:
            out += ['Cells of this system that are not run:', '']
            out += ['- %s: %s' % (f, why) for f, why in nr]
            out += ['']
    out.append('Total: %d cells, %d runs.' % (len(plan), sum(c['runs'] for c in plan)))
    return '\n'.join(out) + '\n'


# ---- refusal logic ----------------------------------------------------------------------------------------------

def git(repo, *args, strip=True):
    r = subprocess.run(['git', '-C', repo] + list(args), capture_output=True, text=True)
    return r.returncode, (r.stdout.strip() if strip else r.stdout), r.stderr.strip()


def porcelain_paths(out):
    """(status, path) pairs from `git status --porcelain -z` output, unstripped: the first status column may be a
    space. A rename or copy entry is followed by one extra field (its origin), which is skipped."""
    fields = out.split('\0')
    pairs, i = [], 0
    while i < len(fields):
        f = fields[i]
        i += 1
        if len(f) < 4:
            continue
        pairs.append((f[:2], f[3:]))
        if f[0] in 'RC' or f[1] in 'RC':
            i += 1
    return pairs


def check_lab(env):
    lab = env.get('FAULT_LAB')
    if not lab:
        return ['FAULT_LAB is not set']
    if not os.path.isdir(lab):
        return ['FAULT_LAB is not a directory']
    return []


def check_clean(repo, ignore_prefix=None):
    """Reasons the tree is dirty. `ignore_prefix`: paths below it do not count (between cells, runs/ grows)."""
    rc, out, err = git(repo, 'status', '--porcelain', '-z', strip=False)
    if rc:
        return ['git status failed: %s' % err]
    pairs = porcelain_paths(out)
    if ignore_prefix:
        pairs = [(st, p) for st, p in pairs if not p.startswith(ignore_prefix)]
    return ['working tree is not clean (%d path(s), first: %s %s)' % (len(pairs), pairs[0][0], pairs[0][1])] if pairs else []


def check_tag(repo, tag=TAG, allowed=ALLOWED_AFTER_TAG):
    rc, tag_commit, _ = git(repo, 'rev-parse', '--verify', '--quiet', tag + '^{commit}')
    if rc:
        return ['tag %s does not exist: the pre-registration is not frozen' % tag]
    rc, head, _ = git(repo, 'rev-parse', 'HEAD')
    if head == tag_commit:
        return []
    rc, _, _ = git(repo, 'merge-base', '--is-ancestor', tag_commit, head)
    if rc:
        return ['HEAD is not the commit of tag %s or a descendant of it' % tag]
    rc, out, _ = git(repo, 'diff', '--name-only', tag_commit, head)
    bad = [p for p in out.splitlines() if not any(p == a or p.startswith(a) for a in allowed)]
    return ['changed since tag %s outside %s: %s (record it in amendments.md and re-tag)'
            % (tag, ', '.join(allowed), ', '.join(bad[:5]))] if bad else []


def check_tests(repo, cmd=None):
    cmd = cmd or [sys.executable, '-m', 'unittest', 'discover', '-s', 'tests']
    r = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
    return [] if r.returncode == 0 else ['unit tests fail: %s' % (r.stderr.strip().splitlines() or ['?'])[-1]]


def check_pins(env, pins_path=None):
    """The pinned builds in the scratch directory are the registered ones (reads version strings and file hashes only)."""
    import hashlib
    with open(pins_path or os.path.join(REPO, 'prereg', 'pins.json')) as f:
        pins = json.load(f)
    lab = env.get('FAULT_LAB', '')
    why = []
    mbin = os.path.join(lab, 'multica-pin', 'bin', 'multica')
    if os.path.exists(mbin):
        r = subprocess.run([mbin, 'version'], capture_output=True, text=True)
        want = 'multica %s (commit: %s' % (pins['multica']['tag'], pins['multica']['commit'])
        if want not in r.stdout:
            why.append('Multica binary is not %s: %s' % (pins['multica']['tag'], r.stdout.strip()[:80]))
    else:
        why.append('Multica pinned binary not found under FAULT_LAB')
    omh = os.path.join(lab, 'hermes-dag', 'plugin-src', 'omh')
    if os.path.isdir(omh):
        lines = []
        for root, ds, fs in os.walk(omh):
            ds[:] = [d for d in ds if d != '__pycache__']
            for fn in fs:
                rel = os.path.relpath(os.path.join(root, fn), omh)
                if rel == '.omh-plugin-manifest.json':
                    continue
                with open(os.path.join(root, fn), 'rb') as g:
                    lines.append((rel, hashlib.sha256(g.read()).hexdigest()))
        digest = hashlib.sha256(''.join('%s\0%s\n' % x for x in sorted(lines)).encode()).hexdigest()
        if digest != pins['hermes_dag']['plugin_tree_sha256']:
            why.append('oh-my-hermes plugin tree hash differs from the pin')
    else:
        why.append('oh-my-hermes plugin copy not found under FAULT_LAB')
    return why


def preflight(repo, env, test_cmd=None, pins_path=None, skip_pins=False):
    """All reasons to refuse, empty when counted runs may start. The cheap checks come first; the unit tests (which
    take a while) and the pin checks only run when those pass."""
    why = check_lab(env) + check_clean(repo) + check_tag(repo)
    if why:
        return why
    why = check_tests(repo, test_cmd)
    if not skip_pins:
        why += check_pins(env, pins_path)
    return why


def check_record(c, rec, pins):
    """Reasons to stop after a run, from its run.json. `pins`: the registered versions."""
    why = []
    if not rec.get('counted'):
        why.append('run.json does not say counted: true')
    if rec.get('harness_dirty'):
        why.append('run.json says the harness files were dirty')
    v = rec.get('versions') or {}
    s = c['system']
    if s == 'multica':
        if v.get('multica_commit') != pins['multica']['commit'] or v.get('multica_describe') != pins['multica']['tag']:
            why.append('Multica build in the record is not the pin')
        if v.get('server_build_tags') != 'oss' or v.get('server_links_commercial_ee'):
            why.append('Multica server is not the oss build')
    elif s in ('hermes-kanban', 'hermes-dag'):
        if v.get('hermes_commit') != pins['hermes']['commit']:
            why.append('Hermes commit in the record is not the pin')
        if s == 'hermes-dag' and v.get('omh_version') != pins['hermes_dag']['version']:
            why.append('oh-my-hermes version in the record is not the pin')
        if s == 'hermes-kanban' and rec.get('dispatch_interval_seconds_used') != 1:
            why.append('dispatch interval is not the registered 1 s')
    elif s == 'openworker':
        if v.get('openworker_source_commit') != pins['openworker']['commit'] or \
                v.get('sdk_package') != '@openworkerai/harness-sdk@' + pins['openworker']['sdk_version']:
            why.append('OpenWorker commit or SDK package in the record is not the pin')
        if c.get('remote') == 'linux':
            # the adapter records the package folder name (`harness-runtime-linux-arm64@0.1.0-beta.6`, no npm scope)
            def unscoped(x):
                return (x or '').replace('@openworkerai/', '', 1)
            want = '%s@%s' % (pins['openworker']['runtime_package_linux'], pins['openworker']['runtime_version_linux'])
            if unscoped(v.get('runtime_package')) != unscoped(want):
                why.append('OpenWorker runtime package in the record is not the Linux pin %s' % want)
            if rec.get('platform') != 'linux' or not v.get('machine_class'):
                why.append('run.json does not say it ran on Linux with a machine class')
    if c['baseline'] and rec.get('oracle') != 'PASS':
        why.append('baseline did not PASS (%s): a fault result counts only after a passing baseline' % rec.get('oracle'))
    if rec.get('oracle') == 'INCONCLUSIVE' and (c['system'], c['fault']) not in NOT_REACHABLE:
        why.append('INCONCLUSIVE: decide by hand, either a result or --discard with an allowed reason')
    return why


# ---- discards ---------------------------------------------------------------------------------------------------

def discards_path(repo):
    return os.path.join(repo, 'runs', 'discards.jsonl')


def load_discards(repo):
    try:
        with open(discards_path(repo)) as f:
            return [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return []


def cell_key_of_run(run_id):
    """`counted-hk-f3-check-20261205T010203Z` -> prefix without the timestamp, the cell the run belongs to."""
    return run_id.rsplit('-', 1)[0]


def discard(repo, run_id, reason, now=None):
    """Record a discard. Refused: unknown reason, a run folder that does not exist, a run that is not counted, a
    second discard in the same cell (the cell then reads "could not reach the fault" and counts as a result)."""
    if reason not in DISCARD_REASONS:
        return ['reason must be one of: %s' % ', '.join(DISCARD_REASONS)]
    if not run_id.startswith('counted'):
        return ['only counted runs are discarded: %s' % run_id]
    if not os.path.isdir(os.path.join(repo, 'runs', run_id)):
        return ['no such run folder: %s' % run_id]
    cur = load_discards(repo)
    if any(d['run_id'] == run_id for d in cur):
        return ['%s is already discarded' % run_id]
    if any(cell_key_of_run(d['run_id']) == cell_key_of_run(run_id) for d in cur):
        return ['this cell already had its one rerun: the second outcome stands as "could not reach the fault"']
    os.makedirs(os.path.join(repo, 'runs'), exist_ok=True)
    now = now or datetime.datetime.now(datetime.timezone.utc).isoformat()
    with open(discards_path(repo), 'a') as f:
        f.write(json.dumps({'run_id': run_id, 'reason': reason, 'discarded_utc': now}) + '\n')
    return []


def runs_done(repo, c):
    """Counted, not discarded run folders of this cell (by the run-id prefix the label and cell give)."""
    gone = {d['run_id'] for d in load_discards(repo)}
    rd = os.path.join(repo, 'runs')
    if not os.path.isdir(rd):
        return []
    out = []
    for n in sorted(os.listdir(rd)):
        pre = run_prefix(c)
        if n not in gone and n.startswith(pre) and re.fullmatch(r'\d{8}T\d{6}Z', n[len(pre):]):
            out.append(n)
    return out


def run_prefix(c):
    """The run-id prefix that run_cell.py / the adapter gives this cell, without the timestamp."""
    s, f = c['system'], c['fault'].lower()
    r = c['reviewer']
    if s == 'multica':
        return 'counted-multica-%s-%s-' % (f, r)
    if s == 'hermes-kanban':
        return 'counted-hk-%s-%s-' % (f, r)
    if s == 'hermes-dag':
        return 'counted-hd-%s%s-' % (f, '-' + c['hd_variant'] if c['hd_variant'] else '')
    ow = c['ow']
    tail = ''
    if ow.get('platform') == 'linux':
        return 'counted-owl-%s-%s-%s' % (f, r, 'rec-none-' if ow.get('recovery') == 'none' else '')
    if f.startswith('f6'):
        tail += 'ws-%s-' % (ow.get('workspace') or 'omitted')
    if f.startswith('f10') and ow.get('approvals', 'always') != 'always':
        tail += 'ap-%s-' % ow['approvals']
    elif ow.get('scope_tool') == 'first_party':
        tail += 'fp-'
    return 'counted-ow-%s-%s-%s' % (f, r, tail)


# ---- running ----------------------------------------------------------------------------------------------------

def run_one(c, repo, env):
    """Run one cell once through run_cell.py and return the new run folder's name (or None)."""
    before = set(os.listdir(os.path.join(repo, 'runs'))) if os.path.isdir(os.path.join(repo, 'runs')) else set()
    r = subprocess.run([sys.executable, os.path.join(repo, 'run_cell.py')] + c['argv'], cwd=repo, env=env,
                       capture_output=True, text=True)
    after = set(os.listdir(os.path.join(repo, 'runs'))) if os.path.isdir(os.path.join(repo, 'runs')) else set()
    new = sorted(after - before)
    return (new[-1] if new else None), r.returncode, (r.stderr or '')[-300:]


def load_pins(path=None):
    with open(path or os.path.join(REPO, 'prereg', 'pins.json')) as f:
        return json.load(f)


def execute(plan, repo, env, runner=run_one, only_system=None, pins=None, log=print, recheck=None):
    """Run the plan in order. Returns (exit status, list of what happened). `runner(c, repo, env)` returns
    (run folder name or None, return code, stderr tail). `recheck(repo)` returns reasons to stop between cells."""
    pins = pins or load_pins()
    recheck = recheck or (lambda r: check_clean(r, ignore_prefix='runs/'))
    happened = []
    stopped_systems = set()
    for c in plan:
        if only_system and c['system'] != only_system:
            continue
        if c['system'] in stopped_systems:
            continue
        if c.get('remote'):
            # Linux cells run on the server, as their own documented step (`--linux-commands`); never here
            continue
        have = len(runs_done(repo, c))
        for i in range(have, c['runs']):
            why = recheck(repo)
            if why:
                log('STOP before %s: %s' % (c['id'], why[0]))
                return 3, happened
            name, rc, err = runner(c, repo, env)
            if not name:
                log('STOP: %s produced no run folder (rc %s) %s' % (c['id'], rc, err))
                return 3, happened
            try:
                with open(os.path.join(repo, 'runs', name, 'run.json')) as f:
                    rec = json.load(f)
            except Exception as e:
                log('STOP: no readable run.json in %s: %s' % (name, e))
                return 3, happened
            why = check_record(c, rec, pins)
            happened.append({'cell': c['id'], 'run': name, 'oracle': rec.get('oracle'), 'stop': why})
            with open(os.path.join(repo, 'runs', 'counted_log.jsonl'), 'a') as f:
                f.write(json.dumps({'cell': c['id'], 'run': name, 'oracle': rec.get('oracle'),
                                    'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'stop': why}) + '\n')
            log('%s -> %s %s' % (c['id'], name, rec.get('oracle')))
            if why:
                log('STOP: %s' % '; '.join(why))
                if c['baseline']:
                    stopped_systems.add(c['system'])
                    break
                return 4, happened
    return 0, happened


def linux_commands(plan=None, repo_dir='~/fault-lab-ow/harness'):
    """The Linux step, as text to run by hand: what to do on the server and what to copy back. Nothing here connects to the
    server; counted_runs.py never opens a connection (the owner's key, the owner's server)."""
    plan = plan or build_plan()
    cells = [c for c in plan if c.get('remote') == 'linux']
    out = ['# Linux step (OpenWorker cells that need its managed shell). Machine class: ' + LINUX_ENV, '',
           '# 0. On the Mac, at the tagged commit: make a bundle of the harness and copy it to the server (its own folder only).',
           '#    git bundle create /tmp/fault-lab-ow.bundle HEAD   &&   scp the bundle to ~/fault-lab-ow/ on the server',
           '# 1. On the server (idempotent; no sudo; everything under ~/fault-lab-ow/):',
           '#    Node: tarball node-v24.23.0-linux-arm64.tar.xz from nodejs.org into ~/fault-lab-ow/node (sha256 2887a787e600588c0bac69748f8544b5627aff1e6957634225e6f59940297d7b)',
           '#    npm install --save-exact @openworkerai/harness-sdk@0.1.0-beta.6   (in ~/fault-lab-ow/app; pulls @openworkerai/harness-runtime-linux-arm64 0.1.0-beta.6)',
           '#    git clone ~/fault-lab-ow/fault-lab-ow.bundle %s ; mkdir -p ~/fault-lab-ow/lab/openworker ; ln -sfn ~/fault-lab-ow/app ~/fault-lab-ow/lab/openworker/app' % repo_dir,
           '# 2. Run each line below on the server (one run per line; "runs" times for the repeated cells):', '',
           'export PATH=$HOME/fault-lab-ow/node/bin:$PATH FAULT_LAB=$HOME/fault-lab-ow/lab; cd %s' % repo_dir, '']
    for c in cells:
        for i in range(c['runs']):
            out.append('python3 run_cell.py %s    # %s, run %d of %d' % (' '.join(c['argv']), c['id'], i + 1, c['runs']))
    out += ['', '# 3. Copy the run folders back (placeholders for paths and the host name are already in them) and scan:',
            '#    rsync -a SERVER:fault-lab-ow/harness/runs/counted-owl-* runs/    then    python3 prereg/check_clean.py',
            '# 4. Stop what you started: ps and ss on the server must show nothing of yours (see NOTES.md, OpenWorker on Linux).']
    return '\n'.join(out) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--show-not-run', action='store_true')
    ap.add_argument('--markdown', action='store_true', help='print the cell list as Markdown (prereg/cells.md)')
    ap.add_argument('--linux-commands', action='store_true',
                    help='print the commands of the Linux step (OpenWorker cells run on the server); runs nothing, connects to nothing')
    ap.add_argument('--go', action='store_true', help='run the counted cells (after the preflight checks)')
    ap.add_argument('--system', choices=SYSTEMS)
    ap.add_argument('--discard', metavar='RUN_ID')
    ap.add_argument('--reason')
    a = ap.parse_args(argv)
    plan = build_plan()
    if a.list:
        total = 0
        for c in plan:
            if a.system and c['system'] != a.system:
                continue
            total += c['runs']
            print('%-48s runs=%d  run_cell.py %s' % (c['id'], c['runs'], ' '.join(c['argv'])))
        print('%d cells, %d runs' % (len([c for c in plan if not a.system or c['system'] == a.system]), total))
        return 0
    if a.markdown:
        sys.stdout.write(cells_markdown(plan))
        return 0
    if a.linux_commands:
        sys.stdout.write(linux_commands(plan))
        return 0
    if a.show_not_run:
        for (s, f), why in sorted(NOT_RUN.items()):
            print('%s %s: %s' % (s, f, why))
        return 0
    if a.discard:
        why = discard(REPO, a.discard, a.reason or '')
        for w in why:
            print('REFUSED: ' + w)
        return 2 if why else 0
    if not a.go:
        ap.print_help()
        return 0
    why = preflight(REPO, os.environ)
    if why:
        for w in why:
            print('REFUSED: ' + w)
        return 2
    n_remote = sum(c['runs'] for c in plan if c.get('remote') and (not a.system or c['system'] == a.system))
    if n_remote:
        print('note: %d runs of Linux cells are not run here; they are their own step: python3 counted_runs.py --linux-commands' % n_remote)
    status, happened = execute(plan, REPO, dict(os.environ), only_system=a.system)
    print('done: %d runs, status %d' % (len(happened), status))
    return status


if __name__ == '__main__':
    sys.exit(main())
