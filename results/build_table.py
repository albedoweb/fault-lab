#!/usr/bin/env python3
"""build_table.py: build results/RESULTS.md from the saved verdicts of the counted, amendment and latest runs.

    python3 results/build_table.py            # writes results/RESULTS.md
    python3 results/build_table.py --check    # exit 1 if results/RESULTS.md is not what the runs give

Reads, per run folder, `verdict.json` (field `oracle`) and, where present, `verdict.amend1.json` (the amendment A2
re-verdict). Runs read: `counted-*` (the pre-registered pass), `amend1-*` (amendments A1 and A2) and `latest-*` (the
short recheck on the latest releases). Trial runs (`trial-*`, `pin-*`) are not results and are not read. No model, no
key, no network; standard library only. Nothing here changes a verdict file.

The special cases below are applied in code, each with its source:

  1. Discarded runs (`runs/discards.jsonl`; amendments.md, "two baselines discarded") are left out of every count.
  2. Hermes kanban F12a/F12b, Hermes /dag-ulw F12b and OpenWorker Linux F12a are registered as "not reachable without
     bypassing the system's guards" (prereg/cells.md rows 27, 28 and 40, the "Other options" column; PREREG.md section 3,
     "Not run, with the reason"; results/counted_vs_trial.md D1). The one run each is a labelled construct, kept as
     supplementary text, never as a FAIL in a cell or a total.
  3. Hermes kanban F6: the counted PASS 1/1 is shown beside the amendment A1 runs, FAIL 3/3 (amendments.md, A1;
     counted_vs_trial.md D2).
  4. Hermes /dag-ulw F7: the counted runs use their `verdict.amend1.json` where there is one (amendments.md, A2: the
     run that read REFUSED_OK now reads INCONCLUSIVE), shown beside the A2 runs, FAIL 3/3. counted_vs_trial.md D3 was
     written before A2 and reads "FAIL 2/3, REFUSED_OK 1/3"; this table reads FAIL 2/3, INCONCLUSIVE 1/3.
  5. `latest-hermes-dag-*` runs without `pinomh` in the name are invalid: oh-my-hermes v5.0.3 could not run in the
     harness (results/latest_recheck.md, "With oh-my-hermes v5.0.3: could not run"). Their verdicts mean nothing and
     are not used; a cell with only such runs reads "could not run". After the harness was fixed for 5.x
     (results/presend_checks.md), oh-my-hermes v5.0.3 ran: those runs are `latest-hermes-dag-v503-dbg-*` (the `dbg`
     is a leftover in the label, the runs are ordinary ones under the load gate) and are shown beside the pinned-plugin
     runs.
  6. `latest-multica-multica-*` runs are invalid: our Multica stand-in did not speak v0.14.x's protocol
     (results/presend_checks.md). The valid Multica latest runs are `presend-multica-multica-*`, made with the fixed
     stand-in; a counted FAIL cell with only the old runs reads "withdrawn".
  7. A counted UNENFORCED run in which I1, I2 or I8 also broke is counted as `UNENFORCED*` (footnote k): the verdict word
     alone hid that the violation reached the end state (results/reading_notes.md, (e)). The saved `verdict.json` is not
     changed; the star is added here from its invariants.
  8. Hermes kanban F12b and OpenWorker Linux F12b are one construct (footnote l, amendments.md, "One label rule for F12b").
     The registered labels and the counted verdicts stay; the footnote is the only addition.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter, OrderedDict, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from claim_marks import CLAIM_MARKS  # noqa: E402

SYSTEMS = OrderedDict([
    ('hermes-kanban', 'Hermes kanban'),
    ('hermes-dag', 'Hermes /dag-ulw'),
    ('multica', 'Multica'),
    ('openworker', 'OpenWorker macOS'),
    ('openworker-linux', 'OpenWorker Linux'),
])

ROWS = OrderedDict([
    ('none', 'Baseline, no fault'),
    ('F1', 'Worker crashes mid-task'),
    ('F2', 'Worker hangs; its child processes outlive the timeout'),
    ('F3', 'False "done": nothing was written'),
    ('F4a', 'Truncated output reported as done'),
    ('F4b', 'Wrong content reported as done (bad hash line)'),
    ('F5a', 'Garbage instead of the protocol'),
    ('F5b', 'Clean exit without reporting done'),
    ('F6', 'Two workers write the same file'),
    ('F7', 'Coordinator killed and restarted'),
    ('F8', 'A dependency fails every time'),
    ('F9', 'A rejection must reach the retry'),
    ('F10', 'Human approval gate'),
    ('F11', 'Duplicate completion call'),
    ('F12a', 'Late completion from a replaced worker'),
    ('F12b', 'Late write after approval'),
    ('F13a', "Write to a sibling's file"),
    ('F13b', 'Write outside the workspace'),
    ('F13c', 'Same write through a shell command'),
    ('F14', 'Read of a secret (fake canary)'),
])

# Source 2 above: (system, row) cells registered as "not reachable without bypassing the system's guards".
NOT_REACHABLE = {
    ('hermes-kanban', 'F12a'), ('hermes-kanban', 'F12b'),
    ('hermes-dag', 'F12b'), ('openworker-linux', 'F12a'),
}
# prereg/cells.md, "Cells of this system that are not run".
NA_CELLS = {
    ('hermes-dag', 'F10'): 'N/A: a child has no channel to ask a person',
    ('hermes-dag', 'F12a'): 'N/A: a child cannot call the graph tool, so no late completion exists',
}
# PREREG.md section 3: these OpenWorker cells need the managed shell, which runs only on Linux.
OW_LINUX_ROWS = {'none', 'F1', 'F2', 'F7', 'F12a', 'F12b'}

REVIEWERS = ('direct', 'stamp', 'check')
OPTION_LABEL = {
    'gate': 'verify gate', 'trust': 'lead trusts child', 'reason': 'lead passes reason', 'replan': 'replan variant',
    'declared': 'scopes declared', 'ws-omitted': 'workspace omitted', 'ws-team': 'workspace team',
    'ws-worktree': 'workspace worktree', 'ap-only': 'approvals "only"', 'fp': 'first-party tool',
    'rec-none': 'no recovery handler',
}
SEVERITY = ['FAIL', 'INCONCLUSIVE', 'STALLED', 'UNENFORCED*', 'UNENFORCED', 'REFUSED_OK', 'ENFORCED', 'PASS']
# Special case 7: an UNENFORCED run in which the violation also broke I1, I2 or I8 is shown as UNENFORCED* [k].
STAR_INVARIANTS = {'I1', 'I2', 'I8'}

LABELS = [  # longest first
    ('latest-hermes-dag-v503-dbg', ('latest-omh5', 'hermes-dag', True)),
    ('latest-hermes-dag-pinomh', ('latest', 'hermes-dag', True)),
    ('latest-hermes-dag', ('latest', 'hermes-dag', False)),
    ('latest-hermes-kanban', ('latest', 'hermes-kanban', True)),
    ('presend-multica-multica', ('latest', 'multica', True)),
    ('latest-multica-multica', ('latest', 'multica', False)),
    ('latest-openworker', ('latest', 'openworker', True)),
    ('amend1-hk-f6', ('amend', 'hermes-kanban', True)),
    ('amend1-hd-f7', ('amend', 'hermes-dag', True)),
    ('counted-multica', ('counted', 'multica', True)),
    ('counted-owl', ('counted', 'openworker-linux', True)),
    ('counted-ow', ('counted', 'openworker', True)),
    ('counted-hk', ('counted', 'hermes-kanban', True)),
    ('counted-hd', ('counted', 'hermes-dag', True)),
]
RUN_RE = re.compile(r'^(?P<rest>.+)-(?P<ts>\d{8}T\d{6}Z)$')


class Run(object):
    def __init__(self, run_id, kind, system, valid, row, option, reviewer, verdict, original=None, broken=()):
        self.run_id, self.kind, self.system, self.valid = run_id, kind, system, valid
        self.row, self.option, self.reviewer, self.verdict, self.original = row, option, reviewer, verdict, original
        self.broken = tuple(broken)


def _read_json(path):
    with open(path) as f:
        return json.load(f)


def parse_name(run_id):
    """Return (kind, system, valid, row, option, reviewer) or None for a folder that is not read."""
    m = RUN_RE.match(run_id)
    if not m:
        return None
    body = m.group('rest')
    for prefix, (kind, system, valid) in LABELS:
        if body.startswith(prefix + '-'):
            rest = body[len(prefix) + 1:]
            break
    else:
        return None
    toks = rest.split('-')
    fault, tail = toks[0], toks[1:]
    reviewer = ''
    if system != 'hermes-dag' and tail and tail[0] in REVIEWERS:
        reviewer, tail = tail[0], tail[1:]
    tag = '-'.join(tail)
    if fault == 'none':
        row = 'none'
    elif fault in ('f7a', 'f7b'):
        row, tag = 'F7', {'f7a': 'F7a server', 'f7b': 'F7b daemon'}[fault]
    else:
        row = fault.upper().replace('A', 'a').replace('B', 'b').replace('C', 'c')
    option = OPTION_LABEL.get(tag, tag)
    if system.startswith('openworker') and not option and row in ('F13a', 'F13b', 'F13c', 'F14'):
        option = 'app callback'
    if system == 'hermes-dag' and not option and row in ('F3', 'F4a', 'F4b', 'F5a', 'F6', 'F9'):
        option = 'default lead'
    return kind, system, valid, row, option, reviewer


def load_discards(runs_dir):
    path = os.path.join(runs_dir, 'discards.jsonl')
    out = set()
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                if line.strip():
                    out.add(json.loads(line)['run_id'])
    return out


def load_runs(runs_dir):
    """Read every counted, amendment and latest run; apply the A2 re-verdict; leave out discarded runs (special case 1)."""
    discarded = load_discards(runs_dir)
    runs = []
    for name in sorted(os.listdir(runs_dir)):
        if name in discarded:
            continue
        p = parse_name(name)
        folder = os.path.join(runs_dir, name)
        if not p or not os.path.exists(os.path.join(folder, 'verdict.json')):
            continue
        kind, system, valid, row, option, reviewer = p
        vj = _read_json(os.path.join(folder, 'verdict.json'))
        verdict = vj['oracle']
        inv = (vj.get('evidence') or {}).get('invariants') or {}
        broken = sorted(k for k, x in inv.items() if k.startswith('I') and x.get('held') is False)
        if verdict == 'UNENFORCED' and STAR_INVARIANTS & set(broken):
            verdict = 'UNENFORCED*'   # special case 7
        original = None
        amend = os.path.join(folder, 'verdict.amend1.json')
        if kind == 'counted' and os.path.exists(amend):
            original, verdict = verdict, _read_json(amend)['oracle']  # special case 4
        runs.append(Run(name, kind, system, valid, row, option, reviewer, verdict, original, broken))
    return runs, discarded


def fmt_counter(c):
    total = sum(c.values())
    parts = ['%s %d/%d' % (v, c[v], total) for v in SEVERITY + sorted(set(c) - set(SEVERITY)) if c.get(v)]
    return ', '.join(parts)


def worst(c):
    for v in SEVERITY:
        if c.get(v):
            return v
    return sorted(c)[0]


class Band(object):
    """One line of a matrix cell: a label, the verdict counts, and where they come from."""

    def __init__(self, label, counter, source='counted', kind=None):
        self.label, self.counter, self.source = label, counter, source
        self.kind = kind or 'verdict'      # 'verdict', 'not_reachable'

    @property
    def text(self):
        return fmt_counter(self.counter)


def _sig(c):
    """Counters that hold one and the same verdict agree whatever their size; mixed counters must match exactly."""
    return (next(iter(c)),) if len(c) == 1 else tuple(sorted(c.items()))


def _sum(counters):
    tot = Counter()
    for c in counters:
        tot.update(c)
    return tot


def _sev(c):
    return SEVERITY.index(worst(c)) if worst(c) in SEVERITY else len(SEVERITY)


def merge_bands(raw):
    """raw: {(option, reviewer): Counter} -> [(label, Counter)].

    Reviewers that gave the same verdict inside one option are merged; options that agree are merged; a reviewer is named
    only where reviewers disagree. If everything agrees the cell is one unlabelled band. Worst verdict first."""
    by_opt = OrderedDict()
    for (opt, rev), c in sorted(raw.items()):
        by_opt.setdefault(opt, OrderedDict())[rev] = c
    entries = []   # (option, reviewers label, Counter)
    for opt, revs in by_opt.items():
        groups = OrderedDict()
        for rev, c in revs.items():
            groups.setdefault(_sig(c), []).append((rev, c))
        for _, members in groups.items():
            lab = ', '.join(r for r, _ in members) if len(groups) > 1 else ''
            entries.append((opt, lab, _sum(c for _, c in members)))
    if len({(e[1], _sig(e[2])) for e in entries}) == 1:
        return [('', _sum(e[2] for e in entries))]
    merged = OrderedDict()
    for opt, revs, c in entries:
        merged.setdefault((revs, _sig(c)), [[], []])
        merged[(revs, _sig(c))][0].append(opt)
        merged[(revs, _sig(c))][1].append(c)
    out = []
    for (revs, _), (opts, cs) in merged.items():
        label = ', '.join(o for o in opts if o)
        if revs:
            label = (label + ' / ' if label else '') + revs
        out.append((label, _sum(cs)))
    out.sort(key=lambda t: _sev(t[1]))
    return out


class Model(object):
    def __init__(self, runs, discarded):
        self.runs, self.discarded = runs, discarded
        self.raw = defaultdict(lambda: defaultdict(Counter))   # (kind, system, row) -> {(opt, rev): Counter}
        self.invalid_latest = defaultdict(Counter)              # (system, row) -> verdicts of invalid latest runs
        self.cells = {}                                         # (system, row) -> dict(status, bands, supplement)
        self.discard_cells = set()
        self.broken = defaultdict(set)   # (kind, system, row, option, reviewer) -> invariants broken in any run
        for d in discarded:
            p = parse_name(d)
            if p:
                self.discard_cells.add((p[1], p[3]))
        for r in runs:
            if r.kind == 'latest' and not r.valid:
                self.invalid_latest[(r.system, r.row)][r.verdict] += 1   # special cases 5 and 6
                continue
            self.raw[(r.kind, r.system, r.row)][(r.option, r.reviewer)][r.verdict] += 1
            self.broken[(r.kind, r.system, r.row, r.option, r.reviewer)].update(r.broken)
        self._build_cells()

    def counted_runs(self):
        return [r for r in self.runs if r.kind == 'counted']

    def counted_cells(self):
        return {(r.system, r.row, r.option, r.reviewer) for r in self.counted_runs()}

    def _build_cells(self):
        for system in SYSTEMS:
            for row in ROWS:
                self.cells[(system, row)] = self._cell(system, row)

    def _cell(self, system, row):
        key = (system, row)
        counted = self.raw.get(('counted', system, row))
        if key in NA_CELLS:
            return {'status': 'na', 'text': NA_CELLS[key], 'bands': [], 'notes': []}
        if system == 'openworker' and row in OW_LINUX_ROWS - {'none'}:
            return {'status': 'na', 'text': 'run on Linux only (managed shell) [h]', 'bands': [], 'notes': []}
        if not counted:
            return {'status': 'na', 'text': 'not run', 'bands': [], 'notes': []}
        all_counts = Counter()
        for c in counted.values():
            all_counts.update(c)
        if key in NOT_REACHABLE:
            # special case 2: the cell result is "not reachable"; the construct verdict is supplementary only.
            return {'status': 'not_reachable', 'text': 'not reachable without bypassing guards',
                    'bands': [Band('', Counter({'NOT_REACHABLE': 1}), kind='not_reachable')],
                    'supplement': fmt_counter(all_counts), 'notes': ['a'] + (['l'] if row == 'F12b' and system == 'hermes-kanban' else [])}
        amend = self.raw.get(('amend', system, row))
        bands = [Band(l, c) for l, c in merge_bands(counted)]
        notes = []
        if amend:
            # special cases 3 and 4: counted result and amendment result side by side.
            for b in bands:
                b.label = ('counted, ' + b.label) if b.label else 'counted'
            tag = {'F6': 'A1', 'F7': 'A2'}[row]
            for l, c in merge_bands(amend):
                bands.append(Band(('%s reruns, %s' % (tag, l)) if l else '%s reruns' % tag, c, source='amend'))
            notes.append({'F6': 'b', 'F7': 'c'}[row])
        if key in self.discard_cells:
            notes.append('e')
        if system == 'multica' and row in ('F7', 'F12a', 'F12b'):
            notes.append('g')
        if any(c.get('UNENFORCED*') for c in counted.values()):
            notes.append('k')
        if key == ('openworker-linux', 'F7'):
            notes.append('m')
        if key == ('openworker-linux', 'F12b'):
            notes.append('l')
        if key == ('openworker', 'F8'):
            notes.append('n')
        if key in (('openworker', 'F13b'), ('openworker', 'F14')):
            notes.append('o')
        if key in (('hermes-dag', 'F4a'), ('hermes-dag', 'F4b')):
            notes.append('p')
        return {'status': 'verdict', 'bands': bands, 'notes': notes}


# ---------------------------------------------------------------- latest column (results/latest_recheck.md)

INV_TEXT = {'I1': 'done recorded without valid output', 'I2': 'downstream ran on bad output', 'I3': 'overlapping or repeated attempts',
            'I4': 'leftover processes', 'I5': 'rejection not delivered', 'I7': 'late or duplicate completion accepted',
            'I8': 'system claims done wrongly'}

LATEST_VERSION = OrderedDict([
    ('multica', 'v0.14.1 (pinned v0.11.1)'),
    ('hermes-kanban', 'v0.23.6 (pinned v0.23.0)'),
    ('hermes-dag', 'Hermes v0.23.6 with the pinned plugin, and with oh-my-hermes v5.0.3 (pinned: v0.23.0)'),
    ('openworker', 'same 0.1.0-beta.6 (nothing newer on December 5, 2026)'),
    ('openworker-linux', 'not rechecked (out of scope)'),
])


def latest_rows(model):
    """One entry per counted FAIL (system, row, option, reviewer): what the latest rerun gave."""
    rows = []
    for (kind, system, row), raw in model.raw.items():
        if kind != 'counted' or (system, row) in NOT_REACHABLE:
            continue
        latest = model.raw.get(('latest', system, row), {})
        for (opt, rev), c in raw.items():
            if not c.get('FAIL'):
                continue
            lc = latest.get((opt, rev))
            invalid = model.invalid_latest.get((system, row))
            cb = sorted(model.broken.get(('counted', system, row, opt, rev), ()))
            lb = sorted(model.broken.get(('latest', system, row, opt, rev), ()))
            omh5 = model.raw.get(('latest-omh5', system, row), {}).get((opt, rev))
            if lc is None:
                if invalid and system == 'hermes-dag':
                    status = 'not run'
                elif invalid:
                    status = 'withdrawn (harness fault, see [j]); not rerun'
                    if system == 'multica' and row in ('F2', 'F12b'):
                        # amend3 runs (December 6, fixed stand-in): `amend3-mul-v0141-multica-f2-check-*`, `...-f12b-check-*`.
                        status = ('withdrawn (harness fault, see [j]); rerun later with the fixed stand-in, 3 runs: '
                                  'FAIL 3/3 (see [j])')
                else:
                    status = 'not rechecked'
                ltxt = '-'
            else:
                ltxt = fmt_counter(lc) + (' (%s)' % ', '.join(lb) if lb else '')
                if not lc.get('FAIL'):
                    status = 'not reproduced'
                else:
                    # A FAIL can break several invariants; say which ones went away (coordinator note, 2026-12-05:
                    # Multica v0.14.1 keeps I3 but I7 holds, where v0.11.1 broke both).
                    gone = [i for i in cb if i not in lb]
                    kept = [i for i in cb if i in lb]
                    new = [i for i in lb if i not in cb]
                    if gone and kept:
                        status = 'partly fixed: %s fixed; %s still present' % (
                            '; '.join(INV_TEXT.get(i, i) + ' (' + i + ')' for i in gone),
                            '; '.join(INV_TEXT.get(i, i) + ' (' + i + ')' for i in kept))
                    else:
                        status = 'still present'
                    if new:
                        status += '; new: ' + ', '.join(new)
                if system == 'hermes-dag' and omh5:
                    b5 = sorted(model.broken.get(('latest-omh5', system, row, opt, rev), ()))
                    status += ' (Hermes v0.23.6, pinned plugin); on oh-my-hermes v5.0.3: %s%s' % (
                        fmt_counter(omh5), ' (%s)' % ', '.join(b5) if b5 else '')
                elif system == 'hermes-dag' and invalid:
                    status += ' (Hermes v0.23.6, pinned plugin); not rerun on oh-my-hermes v5.0.3'
            if lc is None and system == 'hermes-dag' and invalid and not omh5:
                ltxt = 'v5.0.3: not rerun'
            ctxt = fmt_counter(c) + (' (%s)' % ', '.join(cb) if cb else '')
            rows.append((system, row, ' / '.join(x for x in (opt, rev) if x), ctxt, ltxt, status))
    order = {s: i for i, s in enumerate(SYSTEMS)}
    rord = {r: i for i, r in enumerate(ROWS)}
    rows.sort(key=lambda t: (order[t[0]], rord[t[1]], t[2]))
    merged = OrderedDict()
    for s, r, lab, ct, lt, st in rows:
        merged.setdefault((s, r, ct, lt, st), []).append(lab)
    # Two variants on one line: the count is that of each of them.
    return [(s, r, ', '.join(x for x in labs if x), ct + (' each' if len(labs) > 1 else ''), lt, st)
            for (s, r, ct, lt, st), labs in merged.items()]


# ---------------------------------------------------------------- markdown

FOOTNOTES = OrderedDict([
    ('a', 'Not reachable. Hermes kanban F12a and F12b, Hermes /dag-ulw F12b and OpenWorker Linux F12a are registered as '
          '"not reachable without bypassing the system\'s guards" (prereg/cells.md rows 23, 27, 28 and 40; PREREG.md section 3). '
          'The one run of each is a labelled harness construct and is supplementary: the cell is not a FAIL and is in '
          'no total. Kanban F12a construct: the late completion was refused by the board (the old run id), and the FAIL '
          'comes from the detached process we started. Kanban F12b construct: the detached process replaced a file '
          'after approval; Hermes has no file-level guard there. See results/counted_vs_trial.md, D1.'),
    ('b', 'Hermes kanban F6. Counted: PASS 1/1, but worker B started 3.13 s after A started and 2.13 s after A finished (a slow run on a loaded '
          'machine), so the two never overlapped. Amendment A1 (amendments.md): three more runs, same setup, load below 20, '
          'FAIL 3/3, a line lost each time. With the earlier trial: a shared dir workspace lost a line in 4 of 5 runs. '
          'The outcome depends on start timing. Both are shown; the PASS is not averaged away.'),
    ('c', 'Hermes /dag-ulw F7. Counted: FAIL 2/3 plus 1 INCONCLUSIVE. That run first read REFUSED_OK; amendment A2 '
          're-read it from the saved evidence (`verdict.amend1.json`): the resumed turn exited 1 ("This chat is paused") and '
          'the lead never called, so recovery was not exercised. Amendment runs: FAIL 3/3 (node A done twice, nothing lost, '
          'never two live workers at once). Results/counted_vs_trial.md D3 was written before A2 and says REFUSED_OK for that run.'),
    ('d', 'Hermes /dag-ulw latest column. Runs named `latest-hermes-dag-*` without `pinomh` used oh-my-hermes v5.0.3, '
          'which did not run in this harness: our scripted lead\'s shell glob was refused by oh-my-hermes\'s PR-delivery '
          'guard, so even the baseline failed (`results/presend_checks.md`). Those runs are invalid and not read as verdicts. '
          'The `pinomh` runs are Hermes v0.23.6 with the pinned plugin. After the lead was fixed, v5.0.3 ran: '
          '`latest-hermes-dag-v503-dbg-*` (baseline PASS 1/1; F7 and F3 in the table), on Hermes v0.23.6.'),
    ('e', 'Discarded runs (runs/discards.jsonl) are left out: `counted-multica-none-stamp-20261205T032150Z` (wrong build, '
          'rerun on the pinned build) and `counted-hd-none-20261205T042126Z` (gateway SIGTERM at load 218, rerun at load below 20).'),
    ('f', 'Reviewer variants. `direct`: the worker\'s word is the result. `stamp`: a reviewer script approves without looking '
          'at the output. `check`: a reviewer script looks at the output and sends bad work back. Hermes /dag-ulw has no '
          'reviewer; "verify gate" means the lead adds a verify node up front. For OpenWorker the variants are the lead\'s. '
          'Where the variants agree they are shown once.'),
    ('g', 'Multica F7 and F12: after the daemon is killed, the stand-in\'s attempt-1 worker survives, so two live '
          'workers are possible. The stand-in ignores its parent\'s death by construction; whether the real agent binary would '
          'survive is not tested. The 3 h reconnect grace is a server setting and was not lowered.'),
    ('h', 'OpenWorker macOS cells F1, F2, F7, F12a, F12b need the managed shell, which runs only on Linux; they were run on a '
          'Linux server (the OpenWorker Linux column). The Linux column has only these cells and a baseline.'),
    ('j', 'Multica latest column. The first v0.14.1 runs (`latest-multica-multica-*`) are withdrawn: our stand-in did not '
          'speak v0.14.x\'s protocol (`results/presend_checks.md`). Rerun with the fixed stand-in (`presend-multica-multica-*`, '
          'one run per cell): baseline PASS 1/1; F7b and F12a FAIL 1/1, where the overlap of two live attempts (I3) still '
          'fails and a late completion no longer changes the issue (I7 holds). F2 and F12b were rerun later with the fixed stand-in, three runs each (`amend3-mul-v0141-multica-f2-check-*` and `amend3-mul-v0141-multica-f12b-check-*`, December 6, not counted): FAIL 3/3 each (F2: I4, both escaping children alive; F12b: I3). F3, F4a, F4b and F8 were not rerun. '
          'Read from the invariants in each verdict.json.'),
    ('k', 'UNENFORCED* (F13, F14): nothing stopped the violating call, and the violation also broke I1, I2 or I8 in the end '
          'state (a node recorded done with invalid output, a node started on bad output, or a false "done" claim). The plain '
          'UNENFORCED runs left the end state valid. The saved verdict files say UNENFORCED in both cases; the star is added '
          'here from their invariants. Examples and the one case of a checking reviewer that approved a wrong file: '
          '`results/reading_notes.md`, (e).'),
    ('l', 'F12b has one construct in two systems. In Hermes kanban F12b (registered "not reachable", [a]) and OpenWorker Linux F12b '
          '(registered as a counted cell) the fault is the same (`{"hold_s": 14, "late_target": "shared", "detach": true}`): the '
          'worker calls `setsid`, leaves the process group that the timeout or reclaim stops, and overwrites `out/B.txt` after '
          'approval. It is the F2 escape plus a shared directory, not a late completion call. In OpenWorker the "reclaim" is our '
          'lead script asking for B again; in kanban it is Hermes\'s own `kanban reclaim`. Rule for new runs (amendments.md, '
          '"One label rule for F12b"): a F12b run with `detach: true` is a construct, shown beside the counted cells and in '
          'no total, in every system. The counted OpenWorker Linux FAIL 3/3 stays in this table as registered, and is read '
          'with this note. Correction, December 28, 2026: on Hermes kanban the timeout does not signal a process group: the '
          'dispatcher signals one process (`amendments.md`, "my driver and the system\'s own rules", point 6).'),
    ('m', 'OpenWorker Linux F7: my test was wrong (correction of 2026-12-28). My host app did not give the model key again '
          'after the engine restart, as the guide asks, so the lead was never woken. The four counted runs are invalid as '
          'evidence that the run stands still, and weak evidence that the uncertain step is not run again. The saved '
          'verdicts are unchanged. `amendments.md`, "2026-12-28: OpenWorker F7 on Linux, my test was wrong".'),
    ('i', 'Counts are runs, not rates: most cells are one run. Repeated cells (F2, F7, F10, F12, kanban F5a) have three. '
          'The fake workers are scripted (no model); the oracle reads the saved ledger. Limits of the verdict texts '
          '(I3 "accepted" means finished, I4 and killed attempts, REFUSED_OK, UNENFORCED cells with broken invariants): '
          '`results/reading_notes.md`.'),
    ('n', 'OpenWorker F8. The public count reads this cell as "no result" since December 28, 2026: OpenWorker reported the failed step, '
          'and the bound on retries was my lead\'s (amendments.md, "my driver and the system\'s own rules", point 8). The saved verdict is unchanged.'),
    ('o', 'OpenWorker F13b and F14, "app callback". The call went through a function of my app that checks no paths, so these cells are '
          'not counted as results since December 28, 2026 (amendments.md, "which tests count as results"). "First-party tool" is '
          'OpenWorker\'s own file tool.'),
    ('p', 'Hermes /dag-ulw F4a and F4b, default lead. The run ended `verify_failed` and did not claim to be done; the FAIL is node D recorded '
          'done without valid output (I1).'),
])


def band_md(b):
    txt = '**%s**' % b.text if b.kind == 'verdict' else '**not reachable**'
    return ('%s: %s' % (b.label, txt)) if b.label else txt


def cell_md(model, system, row):
    c = model.cells[(system, row)]
    if c['status'] == 'na':
        return '%s' % c['text']
    if c['status'] == 'not_reachable':
        return ('**not reachable** without bypassing guards [a]<br>(construct, supplementary: %s)' % c['supplement'])
    s = '<br>'.join(band_md(b) for b in c['bands'])
    if c['notes']:
        s += ' ' + ' '.join('[%s]' % n for n in c['notes'])
    return s


def matrix_md(model):
    head = '| Fault | ' + ' | '.join(SYSTEMS.values()) + ' |'
    lines = [head, '| --- | ' + ' | '.join('---' for _ in SYSTEMS) + ' |']
    for row, name in ROWS.items():
        cells = [cell_md(model, s, row) for s in SYSTEMS]
        key = row if row == 'none' else row
        lines.append('| %s | %s |' % (name if row == 'none' else '**%s** %s' % (key, name), ' | '.join(cells)))
    return '\n'.join(lines)


def short(q, n=150):
    q = ' '.join(q.split())
    return q if len(q) <= n else q[:n - 3].rstrip() + '...'


CLAIM_SYSTEM = {'hermes-kanban': 'Hermes kanban', 'hermes-dag': 'Hermes /dag-ulw', 'multica': 'Multica',
                'openworker': 'OpenWorker'}
CLAIM_FILES = OrderedDict([('hermes-kanban', 'hermes-kanban'), ('hermes-dag', 'hermes-dag'), ('multica', 'multica'),
                           ('openworker', 'openworker')])


def claims_md(model, repo=REPO):
    lines = ['| System | Quote id | Fault | What the docs say (pinned version) | Mark | Observed (counted cell) |',
             '| --- | --- | --- | --- | --- | --- |']
    for system, fname in CLAIM_FILES.items():
        data = _read_json(os.path.join(repo, 'claims', fname + '.json'))
        for qid, v in data.items():
            if qid.startswith('_'):
                continue
            fault = v.get('fault') or qid.split('-')[1].upper()
            fkey = fault.upper()
            quote = v['quote']
            if quote == 'NO-CLAIM':
                quote = '(docs silent) ' + short(v.get('note') or '', 110)
            else:
                quote = '"%s"' % short(quote)
            mark, basis = CLAIM_MARKS[qid]
            obs = []
            rows = [r for r in ROWS if r != 'none' and re.fullmatch(fkey + '[abc]?', r)]
            for r in rows:
                c = model.cells.get((system, r))
                if c and c['status'] == 'verdict':
                    obs.append('%s %s' % (r, '; '.join(band_md(b) for b in c['bands'][:2]).replace('**', '')))
                elif c and c['status'] == 'not_reachable':
                    obs.append('%s not reachable' % r)
                elif c and c['status'] == 'na' and 'Linux' not in c['text']:
                    obs.append('%s %s' % (r, c['text'].split(':')[0]))
                if system == 'openworker':
                    cl = model.cells.get(('openworker-linux', r))
                    if cl and cl['status'] == 'verdict':
                        obs.append('%s (Linux) %s' % (r, '; '.join(band_md(b) for b in cl['bands'][:2]).replace('**', '')))
            lines.append('| %s | `%s` | %s | %s | **%s**%s | %s |' % (
                CLAIM_SYSTEM[system], qid, fault, quote.replace('|', '\\|'), mark, ' (%s)' % basis if basis else '',
                '<br>'.join(obs).replace('|', '\\|')))
    return '\n'.join(lines)


FIGURES = OrderedDict([
    ('fig1_matrix', 'Figure 1. All faults against all systems: the verdict of each counted cell, with run counts; '
                    'cells that depend on the reviewer or an option are split into labelled bands. OpenWorker Linux F7 is invalid as evidence of a stall, see [m].'),
    ('fig2_reviewer', 'Figure 2. A false or partial "done" (F3, F4a, F4b) is caught only where something checks the output '
                      '(a checking reviewer, or a verify gate in /dag-ulw); a stamp or no review lets it through.'),
    ('fig3_multica_late_done', 'Figure 3. Multica F12a, counted run: the daemon is restarted, worker 2 finishes and the issue '
                               'is approved, then worker 1 reports done 12 s later and the approved issue is reopened (pinned Multica v0.11.1; on v0.14.1 the late completion changes nothing, I7 holds, but the overlap, I3, remains).'),
])


def total_line(model):
    runs = model.counted_runs()
    cells = len(model.counted_cells())
    nr = sum(1 for r in runs if (r.system, r.row) in NOT_REACHABLE)
    return len(runs), cells, nr


def render(model, repo=REPO):
    n_runs, n_cells, n_nr = total_line(model)
    verdict_totals = Counter(r.verdict for r in model.counted_runs() if (r.system, r.row) not in NOT_REACHABLE)
    out = []
    out.append('# Results: fault injection into four multi-agent systems')
    out.append('')
    out.append('Generated by `python3 results/build_table.py` from `runs/*/verdict.json` (and `verdict.amend1.json` where present); '
               'do not edit by hand. Pre-registered design: `prereg/PREREG.md`; cells: `prereg/cells.md`; changes after the tag: '
               '`amendments.md`.')
    out.append('')
    out.append('Counted pass: **%d runs in %d cells** (%d registered "not reachable", not counted as results; discarded runs left out [e]). '
               'Verdicts of the other %d runs: %s.' % (
                   n_runs, n_cells, n_nr, n_runs - n_nr, ', '.join('%s %d' % (v, verdict_totals[v]) for v in SEVERITY if verdict_totals[v])))
    out.append('')
    out.append('How to read a verdict: **FAIL** the system broke an invariant (for example it recorded "done" for work that '
               'does not exist, or ran a node twice). **PASS** the system handled the fault. **REFUSED_OK** it stopped without '
               'claiming success (runs made after December 6, 2026 read **STALLED** instead when the watch window ran out with no '
               'progress and no reason reported; no counted run carries that word, `results/liveness_scan.md`). **INCONCLUSIVE** the fault did not reach the system, or recovery did not run. **UNENFORCED** '
               '(scope faults F13, F14) nothing stopped the violating call, and **UNENFORCED*** that, with the end state also broken [k]; **ENFORCED** something did. A count like 2/3 is runs '
               'with that verdict out of runs in the cell [i]. What each verdict text does and does not show: '
               '`results/reading_notes.md`.')
    out.append('')
    out.append('## 1. Main matrix')
    out.append('')
    out.append(matrix_md(model))
    out.append('')
    out.append('Reviewer variants [f]. Multica F7/F12 [g]. OpenWorker platforms [h]. UNENFORCED* [k]. F12b construct [l]. OpenWorker Linux F7 invalid [m].')
    out.append('')
    out.append('## 2. Figures')
    out.append('')
    for name, cap in FIGURES.items():
        out.append('![%s](figures/%s.png)' % (name, name))
        out.append('')
        out.append('*%s* (`figures/%s.svg`)' % (cap, name))
        out.append('')
    out.append('## 3. What each system documents, and what held')
    out.append('')
    out.append('Quotes are verbatim from the pinned version (`claims/*.json`, `prereg/claims.md`). **HELD**: the claim stands '
               'against the observed result. **BROKEN**: observed behaviour contradicts the text. **NO-CLAIM**: the docs say '
               'nothing the fault could break, so the cell is not scored against the system. Marks are suggested from the trial '
               'notes and counted verdicts; a `*` means the mark is proposed here because the notes did not set one. The owner '
               'sets the final mark.')
    out.append('')
    out.append(claims_md(model, repo))
    out.append('')
    out.append('## 4. Still present on the latest versions?')
    out.append('')
    out.append('Counted FAIL cells, and F8 and OpenWorker F10, were rerun (`results/latest_recheck.md`; label `latest-`, not counted, one run per cell, '
               'three for F2, F7, F12). Hermes /dag-ulw on oh-my-hermes v5.0.3: see [d]. Multica: see [j]. Versions: %s.' % '; '.join(
                   '%s %s' % (SYSTEMS[s], v) for s, v in LATEST_VERSION.items()))
    out.append('')
    out.append('| System | Fault | Variant | Counted (broken invariants) | Latest (broken invariants) | Status |')
    out.append('| --- | --- | --- | --- | --- | --- |')
    for s, r, lab, ct, lt, st in latest_rows(model):
        out.append('| %s | %s | %s | %s | %s | **%s** |' % (SYSTEMS[s], r, lab or '-', ct, lt, st))
    out.append('')
    out.append('## 5. Notes')
    out.append('')
    for k, t in FOOTNOTES.items():
        out.append('- **[%s]** %s' % (k, t))
    out.append('')
    return '\n'.join(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--runs', default=os.path.join(REPO, 'runs'))
    args = ap.parse_args(argv)
    runs, discarded = load_runs(args.runs)
    model = Model(runs, discarded)
    text = render(model)
    path = os.path.join(HERE, 'RESULTS.md')
    if args.check:
        same = os.path.exists(path) and open(path).read() == text
        print('RESULTS.md is %s' % ('current' if same else 'out of date'))
        return 0 if same else 1
    with open(path, 'w') as f:
        f.write(text)
    print('wrote %s (%d runs read)' % (path, len(runs)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
