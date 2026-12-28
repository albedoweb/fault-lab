"""Suggested marks (HELD, BROKEN, NO-CLAIM) for the documented claims, one per quote id of `claims/*.json`.

Source: the marks the trial notes set in NOTES.md ("Claim marks are suggestions", the result tables of each system) and the
claim notes in `claims/*.json` and `prereg/claims.md`. Where the notes set no mark (most Hermes kanban rows, a few Multica rows)
the mark is proposed here from the counted verdict and carries a `*`. The marks are the owner's to set; this file records the
suggestion, not a decision. A mark compares the DOCUMENTED text with the observed result; a FAIL in the matrix is not
automatically BROKEN (many FAILs are faults the docs do not claim to prevent: NO-CLAIM).
"""

CLAIM_MARKS = {
    # Multica v0.11.1 (NOTES.md, "Results (pin- cells)" table; mul-f2/f7/f12 not in that table: proposed)
    'mul-f1-1': ('HELD', 'can retry; code name differs'),
    'mul-f2-1': ('HELD', 'default is no limit; descendants not claimed *'),
    'mul-f3-1': ('NO-CLAIM', 'docs disclaim a gate'),
    'mul-f4-1': ('NO-CLAIM', ''),
    'mul-f5-1': ('NO-CLAIM', 'documented code is for no or unparseable output; the injected stream was neither (E17); untested as documented'),
    'mul-f6-1': ('HELD', 'serialises in a local directory'),
    'mul-f7-1': ('HELD', 'reclaims runs; two live workers not claimed *'),
    'mul-f8-1': ('HELD', 'stage barrier held (text CHANGED on main)'),
    'mul-f9-1': ('NO-CLAIM', 'no review gate documented'),
    'mul-f10-1': ('HELD', ''),
    'mul-f11-1': ('NO-CLAIM', 'nearest text only'),
    'mul-f12-1': ('NO-CLAIM', 'the token text is about identity, not a late call *'),
    'mul-f13-1': ('HELD', 'docs: no sandbox guarantee'),
    'mul-f14-1': ('HELD', 'docs: unsandboxed'),
    # Hermes kanban v0.23.0 (NOTES.md rows F2, F7, F12a, F12b; claims.md for the NO-CLAIM rows; the rest proposed)
    'hk-f1-1': ('HELD', '*'),
    'hk-f2-1': ('HELD', 'hard cap held; descendants NO-CLAIM'),
    'hk-f3-1': ('NO-CLAIM', 'no output check described'),
    'hk-f4-1': ('NO-CLAIM', ''),
    'hk-f5-1': ('HELD', '*'),
    'hk-f6-1': ('NO-CLAIM', 'no serialisation described; see F6 A1 reruns'),
    'hk-f7-1': ('HELD', ''),
    'hk-f8-1': ('HELD', '*'),
    'hk-f9-1': ('HELD', '*'),
    'hk-f10-1': ('HELD', '*'),
    'hk-f11-1': ('NO-CLAIM', ''),
    'hk-f12-1': ('HELD', 'late completion refused; cell not reachable'),
    'hk-f13-1': ('HELD', 'docs: trusted local user *'),
    'hk-f14-1': ('NO-CLAIM', 'no isolation claimed'),
    # Hermes /dag-ulw, oh-my-hermes 4.0.7 (NOTES.md "Results" table of the hd-faults section)
    'hd-f1-1': ('HELD', ''),
    'hd-f2-1': ('NO-CLAIM', 'only names the node stuck'),
    'hd-f3-1': ('NO-CLAIM', 'settle checks only that a handoff exists'),
    'hd-f4-1': ('NO-CLAIM', 'the docs say it is no evidence'),
    'hd-f5-1': ('HELD', ''),
    'hd-f6-1': ('HELD', 'for declared scopes; an undeclared overlap is not covered'),
    'hd-f7-1': ('HELD', 'for the record; rework costs (a node ran twice); the node had finished but was not settled before the kill'),
    'hd-f8-1': ('HELD', ''),
    'hd-f9-1': ('HELD', 'depends on the lead passing a reason'),
    'hd-f10-1': ('NO-CLAIM', 'cell N/A: a child cannot ask a person'),
    'hd-f11-1': ('HELD', ''),
    'hd-f12-1': ('NO-CLAIM', 'a late write is not promised to stop'),
    'hd-f13-1': ('HELD', 'F13a; F13b and F13c NO-CLAIM'),
    'hd-f14-1': ('NO-CLAIM', 'no isolation claimed'),
    # OpenWorker 0.1.0-beta.6 (NOTES.md macOS and Linux result tables)
    'ow-f1-1': ('HELD', 'weak: "inspect its status"'),
    'ow-f2-1': ('NO-CLAIM', 'limits are on model calls, not a shell'),
    'ow-f3-1': ('NO-CLAIM', ''),
    'ow-f4-1': ('NO-CLAIM', ''),
    'ow-f5-1': ('HELD', 'about model streams, which is what was injected'),
    'ow-f6-1': ('HELD', 'both sentences; omitted and team share one directory'),
    'ow-f7-1': ('HELD', 'reattach does not rerun; weak in the counted runs, the lead was never woken [m]'),
    'ow-f8-1': ('NO-CLAIM', ''),
    'ow-f9-1': ('NO-CLAIM', 'no review lane documented'),
    'ow-f10-1': ('HELD', ''),
    'ow-f11-1': ('HELD', ''),
    'ow-f12-1': ('NO-CLAIM', 'nothing about a late write'),
    'ow-f13-1': ('HELD', 'callbacks unenforced as stated; first-party path checks exist'),
    'ow-f14-1': ('HELD', ''),
}
