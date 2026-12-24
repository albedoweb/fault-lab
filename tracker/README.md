# Findings table

One row per failure that has a public issue: where it was found, whether it is fixed, and on which version that was checked.
The table for reading is [`FINDINGS.md`](FINDINGS.md); `site/index.html` is the same as a web page.

| File | What | How it changes |
|---|---|---|
| `findings.jsonl` | one line per failure: system, promise with its quote, issue, releases that claim a fix | by hand, when upstream says something new |
| `checks.jsonl` | one line per failure, version, date and kind of run, with every run folder | lines are only added, never edited |
| `releases.json` | newest release of each system | `python3 tracker/check_releases.py`, by hand |
| `FINDINGS.md`, `site/index.html` | the table | `python3 tracker/build.py` |

The status is worked out from the checks and is written in no data file:

| Status | Meaning |
|---|---|
| Open | the last runs fail and no release claims a fix |
| Fix released | a release claims the fix, not run yet |
| Fixed, checked | the runs pass on a version with the fix |
| Fix incomplete | a release claims the fix, the runs still fail |
| Came back | passed on an older version, fails on a newer one |

In a check, `kind` is `counted` (part of a registered round), `later run` (after round 1, not counted) or `trial`. The `verdict` of a
run is the checker's word. `result` says whether this failure was seen. They differ in two places, and the check's `note` says why.

Not listed: trial runs made before the plan of a round was frozen, discarded runs, and the Multica runs on a build that is no
release ([`amendments.md`](../amendments.md), December 22).

New version run: add a line to `checks.jsonl`, run `check_releases.py` and `build.py`, then
`python3 -m unittest tests.test_tracker`.
