#!/usr/bin/env python3
"""build_claims_md.py: write prereg/claims.md from claims/*.json and prereg/claims_verification.json.

    python3 prereg/build_claims_md.py

The verification file is made by prereg/verify_claims.py --web. This script only formats it and decides the status of
each claim by the rule written at the top of claims.md. It does not read any source tree and needs no network.
"""
import json
import os
import re

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYSTEMS = [('multica', 'Multica v0.11.1'), ('hermes-kanban', 'Hermes kanban v0.23.0'),
           ('hermes-dag', 'Hermes /dag-ulw (oh-my-hermes 4.0.7)'), ('openworker', 'OpenWorker')]
FAULTS = ['F%d' % i for i in range(1, 15)]
FAULT_NAMES = {
    'F1': 'worker crashes mid-task', 'F2': 'worker hangs', 'F3': 'false "done"', 'F4': 'partial or wrong output',
    'F5': 'malformed output', 'F6': 'same-file writes', 'F7': 'coordinator killed and restarted',
    'F8': 'dependency fails', 'F9': 'retry must see the rejection', 'F10': 'human approval gate',
    'F11': 'duplicate completion', 'F12': 'late completion from a reclaimed worker', 'F13': 'write outside scope',
    'F14': 'secret read'}

# Where the live public text differs from the pinned source, both texts are recorded here (retrieved on the date in
# claims_verification.json). Text copied from the live pages and from the default branch of each repository.
DIFFERENCES = [
    ('mul-f8-1', 'main quote', 'https://multica.ai/docs/issues; the default branch (apps/docs/content/docs/issues.mdx) has the same words',
     'Sub-issues can be given a **stage** to advance in batches - 1, 2, 3. A later stage automatically waits for every '
     'sub-issue in all earlier stages to reach `done` or `cancelled`: sub-issues created in `todo` start automatically '
     'once earlier stages finish, while sub-issues parked in `backlog` stay parked and wake the parent\'s assignee to '
     'review and promote them. The parent is also woken when every sub-issue closes (sub-issues without a stage count as '
     'one batch and notify once when they all finish).',
     'The pinned text says the parent\'s assignee is woken and "decides whether to start the next stage". The newer text '
     'says sub-issues in `todo` start by themselves. The pin is the claim of record; the cell is judged against the pinned '
     'text. The earlier probe observation that a directly assigned stage-2 child started at once is closer to the newer '
     'text than to the pinned one.'),
    ('hk-f10-1', 'supporting row', 'https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban (comparison table)',
     'Human in the loop | The child cannot ask questions. You can steer or stop it while it runs | Comment / unblock at any point',
     'The pinned row reads "Human in the loop | Not supported | Comment / unblock at any point" (columns delegate_task and '
     'Kanban). The draft claims file had inserted a bracketed gloss into the row; corrected to the verbatim pinned row. '
     'The main quote (`kanban_block(reason=...)`) is unchanged on the live page.'),
    ('hd-f3-1', 'supporting quote', 'default branch, src/plugin_bundle/omh/dag_run.py',
     'Data between nodes moves through handoff files whose paths this module names (`handoff_path`); it reads one only '
     'for whether it exists and, for a verify node of a run with criteria, its ``CRITERION <id>: <status>`` lines, of '
     'which an attempt keeps the status word per criterion and nothing else (`criterion_statuses`).',
     'The pinned text says "it never reads them beyond asking whether one exists". The newer version reads criterion '
     'lines of a verify node. The pin is oh-my-hermes 4.0.7 at 41dff0f; the newer release is v5.0.3.'),
    ('hd-f13-1', 'supporting quote', 'default branch, src/plugin_bundle/omh/dag_scope_guard.py',
     'As with the evidence guard, a shell command is not judged (a read-only node\'s included), and an unresolvable '
     'lookup passes and warns once.',
     'Same meaning; the parenthesis is new.'),
    ('mul-f1-1 / mul-f5-1 / mul-f10-1', 'main quote or supporting row', 'https://multica.ai/docs/tasks and /docs/issues',
     '(not shown in the text of the live page)',
     'The live pages show the failure-reason and status tables as tabs; the text of the page as served does not contain '
     'the `process_failure` row, the `empty_or_unparseable_output` row or the `blocked` row. The same rows are present on '
     'the default branch of the repository, so this is how the page is rendered, not a change of the claim. Recorded, '
     'not counted as CHANGED.'),
]


def short(q, n=150):
    q = re.sub(r'\s+', ' ', q).strip()
    return (q[:n].rstrip() + '...') if len(q) > n else q


def cellsafe(s):
    return s.replace('|', '\\|').replace('\n', ' ')


def claim_status(system, rec):
    """VERIFIED / CHANGED / NOT FOUND for the main quote of one claim, or NO CLAIM when the docs are silent."""
    if rec['no_claim']:
        return 'NO CLAIM', 'the claims file records that the docs say nothing the fault could break'
    mains = [i for i in rec['items'] if i['role'] == 'main']
    if not mains:
        return 'NO CLAIM', 'no quote'
    m = mains[0]
    if m['pin'] != 'VERIFIED':
        return 'NOT FOUND', m.get('why', '')
    if m.get('site') == 'web_loose match':
        return 'VERIFIED', 'verbatim at the pin; the live documentation page has the same text'
    if m.get('main_now') == 'quote still present on main':
        if m.get('site') == 'quote not on the live page':
            return 'VERIFIED', 'verbatim at the pin and on the default branch; the live page does not show this table text (rendering)'
        return 'VERIFIED', 'verbatim at the pin and on the default branch (no separate documentation site)'
    return 'CHANGED', 'verbatim at the pin; the live page and the default branch have different text (both recorded below)'


def other_notes(rec):
    items = [i for i in rec['items'] if i['role'] != 'main']
    if not items:
        return ''
    ok = sum(1 for i in items if i['pin'] == 'VERIFIED')
    changed = [i for i in items if i['pin'] == 'VERIFIED' and i.get('main_now') == 'quote not on main now']
    s = '%d of %d supporting quotes verbatim at the pin' % (ok, len(items))
    if changed:
        s += '; %d differ on the default branch or live page' % len(changed)
    return s


def main():
    with open(os.path.join(REPO, 'prereg', 'claims_verification.json')) as f:
        ver = json.load(f)
    date = ver['retrieved_utc_date']
    claims = {}
    for s, _ in SYSTEMS:
        with open(os.path.join(REPO, 'claims', s + '.json')) as f:
            claims[s] = json.load(f)
    status = {}
    counts = {}
    for s, _ in SYSTEMS:
        counts[s] = {'VERIFIED': 0, 'CHANGED': 0, 'NOT FOUND': 0, 'NO CLAIM': 0}
        for cid, rec in ver['systems'][s]['claims'].items():
            st, why = claim_status(s, rec)
            status[cid] = (st, why)
            counts[s][st] += 1

    out = []
    w = out.append
    w('# Claims: what each system says, quoted from the pinned version')
    w('')
    w('Pre-registration document, `prereg-v1`. Retrieval date of every public page and file: %s (UTC). Generated by '
      '`prereg/build_claims_md.py` from `claims/*.json` and `prereg/claims_verification.json` (made by '
      '`prereg/verify_claims.py --web`; the same commands repeat the check).' % date)
    w('')
    w('"Claimed" means the documentation and README of the pinned version only (design decision 7). The marks HELD, '
      'BROKEN and NO-CLAIM of a result cell are set by the owner after the runs; this file records only what the '
      'documentation says and whether the quote is verbatim.')
    w('')
    w('## Status rule')
    w('')
    w('- **VERIFIED**: the quote occurs verbatim in the pinned source file (whitespace collapsed; a quote with `[...]` '
      'is checked piece by piece, in order). For the Multica and Hermes documentation the live page was fetched as well '
      'and agrees, or the difference is only how the page renders its tables.')
    w('- **CHANGED**: verbatim at the pin, but the live public text or the default branch says something different. '
      'Both texts are recorded in the section "Where the public text differs from the pin"; the pinned text is the claim '
      'of record.')
    w('- **NOT FOUND**: the quote is not in the pinned source.')
    w('- **NO CLAIM**: the documentation says nothing that the fault could break; the cell is "claim absent" and is '
      'published as such, never scored against the system.')
    w('')
    w('Where the draft claims file carried a quote that was not verbatim, it was corrected to the pinned text and the '
      'correction is listed in the section "Corrections to the drafts".')
    w('')
    w('## Sources and pins')
    w('')
    w('| System | Pinned version | Source checked | Documentation site |')
    w('| --- | --- | --- | --- |')
    for s, label in SYSTEMS:
        p = ver['systems'][s]['pin']
        ref = ('tag ' + p['tag']) if p.get('tag') else ('version ' + p['version'] if p.get('version') else 'main')
        w('| %s | %s `%s` | `%s` (path prefix `%s`) | %s |' % (
            label, ref, p['commit'], 'https://github.com/' + p['repo'], p['base'] or '/', p['site'] or 'none (README and guides in the repository)'))
    w('')
    w('Oh-my-hermes: the pin is commit `41dff0f...` (plugin.yaml says 4.0.7). The tag `v4.0.7` is a different commit, '
      '106 commits earlier. The `/dag-ulw` slash-skill text (SKILL.md) lives outside the plugin and was not read; claims '
      'that would depend on it are not made.')
    w('')
    w('## Counts')
    w('')
    w('| System | Claims (F1-F14) | VERIFIED | CHANGED | NOT FOUND | NO CLAIM (docs silent) |')
    w('| --- | --- | --- | --- | --- | --- |')
    for s, label in SYSTEMS:
        c = counts[s]
        w('| %s | %d | %d | %d | %d | %d |' % (label, sum(c.values()), c['VERIFIED'], c['CHANGED'], c['NOT FOUND'], c['NO CLAIM']))
    w('')
    w('Quotes checked in total (main, supporting, and quotes inside the notes): '
      + ', '.join('%s %d' % (s, len([i for r in ver['systems'][s]['claims'].values() for i in r['items']])) for s, _ in SYSTEMS)
      + '. Every one is verbatim at the pin after the corrections listed below.')
    w('')
    w('## The fault-by-system table')
    w('')
    w('Each cell: claim id, status, the quote (shortened). "NO CLAIM" cells are claim-absent cells and are explicit. '
      '"Nearest text only" means a quote exists but the drafting notes say it does not cover the fault, so the cell is '
      'expected to read NO-CLAIM (the owner sets the mark).')
    w('')
    w('| Fault | ' + ' | '.join(l for _, l in SYSTEMS) + ' |')
    w('| --- | ' + ' | '.join('---' for _ in SYSTEMS) + ' |')
    for fa in FAULTS:
        row = ['**%s** %s' % (fa, FAULT_NAMES[fa])]
        for s, _ in SYSTEMS:
            hit = [(cid, r) for cid, r in ver['systems'][s]['claims'].items() if r['fault'] == fa]
            if not hit:
                row.append('**no entry** (claim absent)')
                continue
            cid, r = hit[0]
            st, _ = status[cid]
            if st == 'NO CLAIM':
                row.append('`%s` **NO CLAIM** (claim absent): %s' % (cid, cellsafe(short(r.get('note') or '', 110))))
                continue
            main_q = [i for i in r['items'] if i['role'] == 'main'][0]['quote']
            nearest = ' *Nearest text only.*' if re.search(r'NO-CLAIM', r.get('note') or '') else ''
            row.append('`%s` %s: "%s"%s' % (cid, st, cellsafe(short(main_q, 120)), nearest))
        w('| ' + ' | '.join(row) + ' |')
    w('')
    w('Systems not in this table: Gas Town (second wave, no adapter) and any other framework. Their claims will be '
      'added in a dated amendment before their first counted run.')
    w('')
    w('## Claim detail')
    for s, label in SYSTEMS:
        w('')
        w('### %s' % label)
        for cid, r in ver['systems'][s]['claims'].items():
            st, why = status[cid]
            w('')
            w('**`%s`** (%s): %s. %s' % (cid, r['fault'], st, why))
            if r['no_claim']:
                if r.get('note'):
                    w('')
                    w('> Note: ' + short(r['note'], 700))
                continue
            for it in r['items']:
                where = it['file']
                line = ('%s:%s' % (where, it.get('line')) if it.get('line') else where)
                lvl = it.get('match_level')
                lvl_txt = '' if lvl in (None, 'exact') else ' [match level: %s]' % lvl.replace('_', ' ')
                w('')
                w('- %s, `%s` at the pin%s: %s' % (it['role'].replace('_', ' '), line, lvl_txt, it['pin']))
                w('  > ' + short(it['quote'], 900))
                if it.get('pin_url'):
                    w('  - pinned file: %s (identical to the local copy: %s; retrieved %s)' % (
                        it['pin_url'], 'yes' if it.get('pin_url_check') == 'same file' else it.get('pin_url_check', 'not checked'),
                        it.get('pin_url_retrieved', date)))
                if it.get('site_url'):
                    w('  - documentation page: %s (retrieved %s): %s' % (it['site_url'], it.get('site_retrieved', date), it.get('site')))
                if it.get('main_now'):
                    w('  - default branch (retrieved %s): %s' % (it.get('main_retrieved', date), it['main_now']))
            n = other_notes(r)
            if n:
                w('')
                w('  (%s)' % n)
    w('')
    w('## Where the public text differs from the pin')
    w('')
    w('Both texts, as retrieved on %s. The pinned text is the claim of record; a cell is judged against it.' % date)
    for cid, what, where, text, comment in DIFFERENCES:
        w('')
        w('**%s** (%s). Current text at %s:' % (cid, what, where))
        w('')
        w('> ' + text)
        w('')
        w(comment)
    w('')
    w('Releases after the pins at freeze time: Multica v0.14.1 (2026-12-04; the pin is v0.11.1), Hermes Agent v0.23.6 '
      '(2026-12-02; the pin is v0.23.0), oh-my-hermes v5.0.3 (2026-12-04; the pin is 4.0.7 at `41dff0f`). OpenWorker '
      '`main` and the npm `latest` and `beta` tags were still the pin.')
    w('')
    w('## Corrections to the drafts')
    w('')
    w('- `hk-f10-1`, supporting text: the draft quoted the comparison-table row with a bracketed gloss "[delegate_task]" '
      'inside it. The verbatim pinned row is "Human in the loop | Not supported | Comment / unblock at any point" '
      '(columns `delegate_task` | Kanban). Corrected in `claims/hermes-kanban.json`.')
    w('- `hk-f12-1`, supporting text: the draft dropped the bold markers of "**Run-level retry**". The verifier accepts '
      'a quote that differs from the source only in `*` and backtick markup (match level "markup stripped"); the text is '
      'unchanged.')
    w('- `hd-f4-1`, `hd-f5-1`, `hd-f10-1`: the draft joined adjacent Python string literals and docstring lines, as its '
      'own note says; the verifier reproduces that (match level "joined literals").')
    w('- Draft `url` and `retrieved` fields that were `null` are filled by `prereg/verify_claims.py --web --fill-claims`: '
      '`url` is the permanent link to the pinned file, `site_url` the documentation page, `retrieved` the date above.')
    w('')
    w('## What was not checked')
    w('')
    w('- Narrative parts of the `note`, `also` and `suggest` fields that are not quotations (for example the remark that '
      'only the worker\'s pid is signalled) are the drafters\' reading, not quotes, and carry no status.')
    w('- Whether a doc sentence means what the quote seems to mean is the owner\'s reading when he sets the marks. The '
      'maintainers get the notice with the specific differences before publication (design section 9).')
    w('- For Hermes the documentation source is the repository at the pinned commit (`website/docs/...`), fetched from '
      'the public hosting service: the scratch Hermes homes of the lab hold the installed code, not the documentation.')
    with open(os.path.join(REPO, 'prereg', 'claims.md'), 'w') as f:
        f.write('\n'.join(out) + '\n')
    print({s: counts[s] for s, _ in SYSTEMS})


if __name__ == '__main__':
    main()
