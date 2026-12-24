# Fault-test result records, schema 1

One JSON object per run, one per line (JSONL). `records/round<N>.jsonl` is made by `python3 records/build.py`
(`--check` tells whether it is current); `python3 records/compare.py SYSTEM V1 V2` compares versions.
A missing value is `null` and `null_reasons` says why; nothing is guessed.

| Field | Meaning | Why, if not obvious |
| --- | --- | --- |
| `schema` | 1 | |
| `run_id` | run folder name; unique with `round` | |
| `round` | test round, 1 for the published runs | |
| `system` | `multica`, `hermes-kanban`, `hermes-dag`, `openworker` | |
| `version` | the label compared: `v0.11.1`; `v0.23.0+omh4.0.7` for /dag-ulw (host and plugin both matter); `0.1.0-beta.6`; a bare commit for an untagged build | |
| `commits` | component name to commit | |
| `platform` | `macos` or `linux` | |
| `fault` | `none`, `F1` ... `F14` (`F7a`, `F7b` kept apart) | |
| `reviewer` | `direct`, `stamp`, `check`, or null | |
| `option` | other setup differences, e.g. `verify gate`, `workspace team`, `plain child added`, `real claude binary` | |
| `params` | fault parameters without the per-run random ones | a changed `hold_s` or `detach` is a different experiment |
| `class` | `counted`, `amendment`, `trial`, `supplementary` (rechecks on later releases, registered constructs), `discarded` (discards and runs broken by the harness) | |
| `class_reason` | why supplementary or discarded | a reader must not have to search for it |
| `construct` | true for "not reachable without bypassing guards" and F12b with `detach` | never pooled with real cells |
| `label` | run label (`counted-hk`, `amend3-...`, `latest-...`) | tells the registered pass apart, so the published totals can be recomputed |
| `verdict` | the oracle's word, with `UNENFORCED*` and the A2 re-verdict as in `results/build_table.py`; round 2 adds `FLAGGED` (warned the operator, did nothing else) | |
| `verdict_original` | the word before the A2 re-verdict, else null | the change stays visible |
| `invariants_failed` | e.g. `["I3","I7"]` | |
| `date_utc` | start of the run | |
| `evidence` | path of the run folder, relative to the repository | |
| `timers` | `ref` to the table of lowered timers and `recorded`, the values the run record holds | |
| `harness_commit` | harness that made the run | verdict rules changed during round 1 |
| `visibility` | `public` or `private` | security findings stay private until disclosed |
| `null_reasons` | field to reason | |

## Private records

A run is private if its `run.json` has `"visibility"` other than `"public"`, or its id is in the file given with
`--private-list`. In rounds after 1 a run with no `visibility` is private. `build.py` leaves private records out;
`--include-private --out FILE` writes them, only outside the repository. The private list and the evidence of a private
run must not be committed here either.

`records/round2_published.txt` names the round-2 runs the owner published on December 23, 2026. They are public in
`round2.jsonl`; their `run.json` still says `private`, as when the run was made. Security runs cannot be listed there.

## What `compare.py` keeps apart

One row per (fault, reviewer, option, platform, construct, params); classes are counted apart inside an entry;
discarded runs are not shown, trials only with `--include-trials`. `no data` means no run, not a pass. A change marked
`[counted vs supplementary]` compares runs of different standing.
