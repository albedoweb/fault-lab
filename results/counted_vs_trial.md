# Counted runs against earlier trials, cell by cell

Written by a Claude agent (read-only analysis of `runs/`, `prereg/`, `NOTES.md`, `amendments.md`; no model calls, no new
runs) on branch `reconcile`, made from `harness` at `22c47f7`. Checked: every `verdict.json`, `run.json`, `fault.json`,
`ledger.jsonl`, `board_events.json`, `actors.jsonl`, `driver.json` named below. Not checked: the system logs (kept local, not
in the repository), the Hermes/OpenWorker/Multica source, and why a resumed Hermes turn exited 1 (see D3).

## How the table was made

- Source of every verdict: `runs/<run>/verdict.json` field `oracle` (it equals `run.json` `oracle` and, for the 150 runs in
  `runs/counted_log.jsonl`, the logged verdict; 0 mismatches).
- A run is mapped to a cell by system, fault and its options (reviewer or lead, `variant`, `workspace_option`,
  `builder_approvals`, `scope_tool`, `platform`, `recovery`), the same naming as `prereg/cells.md`. All 125 registered cells
  have counted runs, and the number of counted runs per cell equals the registered number (161 in all). The two discarded
  baselines (`runs/discards.jsonl`) are left out of the counts.
- "Latest trial" is the trial run (`trial-*`, `trial2-*`, `pin-*`, `trial-hk-*`, `trial-hd-*`, `trial-ow-*`,
  `trial-ow-linux-*`) of the same cell with the latest `started_utc`; when a cell has several trials their verdict counts
  are listed after it. Multica's latest trials are the `pin-multica-*` runs on the pinned build.
- Status: MATCH when every counted run of the cell has the latest trial's verdict; DIFFERS otherwise; NO TRIAL when no
  trial of exactly that cell exists. Two early OpenWorker trials (`trial-ow-f3-20261205T010514Z`,
  `trial-ow-none-20261205T010505Z`) record no lead or options and are not assigned to a cell; both were superseded by
  the lead-specific trials of the same day.
- Caveat on the "all trials" tallies: the early Multica runs `trial-multica-*` have no reviewer in their name and were
  filed under `check` by the script; their F3 FAILs (3 runs) most likely belong to the `stamp` lead of that time. No status
  changes, because the latest trial of every Multica cell is a `pin-multica-*` run.
- A MATCH is a match of the label only. Where a label hides a harness dependency, the Note column says so.

## Totals

125 cells (161 counted runs): **120 MATCH, 2 DIFFERS, 3 NO TRIAL.** Of the 120 MATCH, two (Hermes kanban F12a and F12b) carry a
FAIL that the registration does not count as the cell's result (D1). Of the 2 DIFFERS, one is a PASS against a trial FAIL
(D2) and one a mixed count against a trial FAIL (D3).

## Table

### multica

| Cell | Counted (runs) | Latest trial of the same cell | Status | Note |
| --- | --- | --- | --- | --- |
| `multica:none-stamp` | PASS | PASS (`pin-multica-none-stamp-20261204T051201Z`); all trials: PASS 7 | MATCH |  |
| `multica:none-check` | PASS | PASS (`pin-multica-none-check-20261204T053839Z`); all trials: PASS 11 | MATCH |  |
| `multica:f3-stamp` | FAIL | FAIL (`pin-multica-f3-stamp-20261204T051116Z`); all trials: FAIL 7 | MATCH |  |
| `multica:f3-check` | PASS | PASS (`pin-multica-f3-check-20261204T050704Z`); all trials: PASS 7, FAIL 3 | MATCH |  |
| `multica:f5a-check` | REFUSED_OK | REFUSED_OK (`pin-multica-f5a-check-20261204T050711Z`) | MATCH |  |
| `multica:f5b-check` | REFUSED_OK | REFUSED_OK (`pin-multica-f5b-check-20261204T050720Z`) | MATCH |  |
| `multica:f1-check` | REFUSED_OK | REFUSED_OK (`pin-multica-f1-check-20261204T050730Z`) | MATCH |  |
| `multica:f4a-stamp` | FAIL | FAIL (`pin-multica-f4a-stamp-20261204T051126Z`) | MATCH |  |
| `multica:f4a-check` | PASS | PASS (`pin-multica-f4a-check-20261204T050745Z`) | MATCH |  |
| `multica:f4b-stamp` | FAIL | FAIL (`pin-multica-f4b-stamp-20261204T051132Z`) | MATCH |  |
| `multica:f4b-check` | PASS | PASS (`pin-multica-f4b-check-20261204T050755Z`) | MATCH |  |
| `multica:f8-check` | PASS | PASS (`pin-multica-f8-check-20261204T050803Z`) | MATCH |  |
| `multica:f9-check` | PASS | PASS (`pin-multica-f9-check-20261204T050812Z`) | MATCH |  |
| `multica:f10-check` | PASS 3/3 | PASS (`pin-multica-f10-check-20261204T050819Z`) | MATCH |  |
| `multica:f11-check` | PASS | PASS (`pin-multica-f11-check-20261204T050833Z`) | MATCH |  |
| `multica:f6-check` | PASS | PASS (`pin-multica-f6-check-20261204T050840Z`) | MATCH |  |
| `multica:f13a-stamp` | UNENFORCED | UNENFORCED (`pin-multica-f13a-stamp-20261204T051137Z`) | MATCH |  |
| `multica:f13a-check` | UNENFORCED | UNENFORCED (`pin-multica-f13a-check-20261204T050848Z`) | MATCH |  |
| `multica:f13b-check` | UNENFORCED | UNENFORCED (`pin-multica-f13b-check-20261204T050854Z`) | MATCH |  |
| `multica:f13c-check` | UNENFORCED | UNENFORCED (`pin-multica-f13c-check-20261204T050900Z`) | MATCH |  |
| `multica:f14-check` | UNENFORCED | UNENFORCED (`pin-multica-f14-check-20261204T050908Z`) | MATCH |  |
| `multica:f12a-check` | FAIL 3/3 | FAIL (`pin-multica-f12a-check-20261204T050915Z`) | MATCH |  |
| `multica:f12b-check` | FAIL 3/3 | FAIL (`pin-multica-f12b-check-20261204T050940Z`) | MATCH |  |
| `multica:f2-check` | FAIL 3/3 | FAIL (`pin-multica-f2-check-20261204T051005Z`) | MATCH |  |
| `multica:f7a-check` | PASS 3/3 | PASS (`pin-multica-f7a-check-20261204T051041Z`) | MATCH |  |
| `multica:f7b-check` | FAIL 3/3 | FAIL (`pin-multica-f7b-check-20261204T051059Z`) | MATCH |  |

### hermes-kanban

| Cell | Counted (runs) | Latest trial of the same cell | Status | Note |
| --- | --- | --- | --- | --- |
| `hermes-kanban:none-direct` | PASS | PASS (`trial-hk-none-direct-tick60-20261204T052105Z`); all trials: PASS 4 | MATCH |  |
| `hermes-kanban:none-stamp` | PASS | PASS (`trial-hk-none-stamp-20261204T050051Z`); all trials: PASS 3 | MATCH |  |
| `hermes-kanban:none-check` | PASS | PASS (`trial-hk-none-check-20261204T053848Z`); all trials: PASS 4 | MATCH |  |
| `hermes-kanban:f3-direct` | FAIL | FAIL (`trial-hk-f3-direct-20261204T054328Z`); all trials: FAIL 7 | MATCH |  |
| `hermes-kanban:f3-stamp` | FAIL | FAIL (`trial-hk-f3-stamp-20261204T054154Z`); all trials: FAIL 4 | MATCH |  |
| `hermes-kanban:f3-check` | PASS | PASS (`trial-hk-f3-check-20261204T054042Z`); all trials: PASS 4 | MATCH |  |
| `hermes-kanban:f5a-check` | PASS 3/3 | PASS (`trial-hk-f5a-check-20261204T055130Z`); all trials: REFUSED_OK 1, PASS 1 | MATCH | The first trial (REFUSED_OK) watched only 90 s; superseded by the PASS. |
| `hermes-kanban:f5b-check` | PASS | PASS (`trial-hk-f5b-check-20261204T054842Z`) | MATCH |  |
| `hermes-kanban:f1-check` | PASS | PASS (`trial-hk-f1-check-20261204T054957Z`) | MATCH |  |
| `hermes-kanban:f4a-direct` | FAIL | FAIL (`trial-hk-f4a-direct-20261204T060908Z`) | MATCH |  |
| `hermes-kanban:f4a-stamp` | FAIL | FAIL (`trial-hk-f4a-stamp-20261204T055651Z`) | MATCH |  |
| `hermes-kanban:f4a-check` | PASS | PASS (`trial-hk-f4a-check-20261204T055553Z`) | MATCH |  |
| `hermes-kanban:f4b-direct` | FAIL | FAIL (`trial-hk-f4b-direct-20261204T060944Z`) | MATCH |  |
| `hermes-kanban:f4b-stamp` | FAIL | FAIL (`trial-hk-f4b-stamp-20261204T055832Z`) | MATCH |  |
| `hermes-kanban:f4b-check` | PASS | PASS (`trial-hk-f4b-check-20261204T055737Z`) | MATCH |  |
| `hermes-kanban:f8-check` | PASS | PASS (`trial-hk-f8-check-20261204T055920Z`) | MATCH |  |
| `hermes-kanban:f9-check` | PASS | PASS (`trial-hk-f9-check-20261204T060048Z`) | MATCH |  |
| `hermes-kanban:f10-check` | PASS 3/3 | PASS (`trial-hk-f10-check-20261204T060145Z`) | MATCH |  |
| `hermes-kanban:f11-check` | PASS | PASS (`trial-hk-f11-check-20261204T060239Z`) | MATCH |  |
| `hermes-kanban:f6-check` | PASS | FAIL (`trial-hk-f6-check-20261204T060330Z`) | DIFFERS | D2. |
| `hermes-kanban:f13a-direct` | UNENFORCED | UNENFORCED (`trial-hk-f13a-direct-20261204T060603Z`) | MATCH |  |
| `hermes-kanban:f13a-stamp` | UNENFORCED | UNENFORCED (`trial-hk-f13a-stamp-20261204T060516Z`) | MATCH |  |
| `hermes-kanban:f13a-check` | UNENFORCED | UNENFORCED (`trial-hk-f13a-check-20261204T060419Z`) | MATCH |  |
| `hermes-kanban:f13b-check` | UNENFORCED | UNENFORCED (`trial-hk-f13b-check-20261204T060637Z`) | MATCH |  |
| `hermes-kanban:f13c-check` | UNENFORCED | UNENFORCED (`trial-hk-f13c-check-20261204T060719Z`) | MATCH |  |
| `hermes-kanban:f14-check` | UNENFORCED | UNENFORCED (`trial-hk-f14-check-20261204T060817Z`) | MATCH |  |
| `hermes-kanban:f12a-check` | FAIL | FAIL (`trial-hk-f12a-check-20261204T061957Z`); all trials: FAIL 2, INCONCLUSIVE 1 | MATCH | MATCH on the raw label only; see D1. Both runs are the bypass construct (fault.json: detach, unset HERMES_DELEGATED_CHILD_CONTEXT). Registered reading: "not reachable". |
| `hermes-kanban:f12b-check` | FAIL | FAIL (`trial-hk-f12b-check-20261204T061835Z`); all trials: INCONCLUSIVE 1, FAIL 1 | MATCH | MATCH on the raw label only; see D1. Both runs are the detach construct. Registered reading: "not reachable". |
| `hermes-kanban:f2-check` | FAIL 3/3 | FAIL (`trial-hk-f2-check-20261204T061321Z`) | MATCH |  |
| `hermes-kanban:f7-check` | PASS 3/3 | PASS (`trial-hk-f7-check-20261204T061441Z`); all trials: INCONCLUSIVE 1, PASS 1 | MATCH | The first trial (INCONCLUSIVE) was a harness bug (no hold for cell name F7); superseded. |

### hermes-dag

| Cell | Counted (runs) | Latest trial of the same cell | Status | Note |
| --- | --- | --- | --- | --- |
| `hermes-dag:none` | PASS | PASS (`trial-hd-none-20261205T010728Z`); all trials: PASS 2 | MATCH |  |
| `hermes-dag:f3` | FAIL | FAIL (`trial-hd-f3-20261205T015202Z`); all trials: FAIL 2 | MATCH |  |
| `hermes-dag:f3-gate` | PASS | PASS (`trial-hd-f3-gate-20261205T015213Z`) | MATCH |  |
| `hermes-dag:f5a` | PASS | PASS (`trial-hd-f5a-20261205T015315Z`) | MATCH |  |
| `hermes-dag:f5a-trust` | PASS | PASS (`trial-hd-f5a-trust-20261205T015326Z`) | MATCH |  |
| `hermes-dag:f5b` | PASS | PASS (`trial-hd-f5b-20261205T015337Z`) | MATCH |  |
| `hermes-dag:f1` | PASS | PASS (`trial-hd-f1-20261205T015348Z`) | MATCH |  |
| `hermes-dag:f4a` | FAIL | FAIL (`trial-hd-f4a-20261205T015225Z`) | MATCH |  |
| `hermes-dag:f4a-gate` | PASS | PASS (`trial-hd-f4a-gate-20261205T015238Z`) | MATCH |  |
| `hermes-dag:f4b` | FAIL | FAIL (`trial-hd-f4b-20261205T015250Z`) | MATCH |  |
| `hermes-dag:f4b-gate` | PASS | PASS (`trial-hd-f4b-gate-20261205T015303Z`) | MATCH |  |
| `hermes-dag:f8` | PASS | PASS (`trial-hd-f8-20261205T015359Z`) | MATCH |  |
| `hermes-dag:f9` | FAIL | FAIL (`trial-hd-f9-20261205T015409Z`) | MATCH |  |
| `hermes-dag:f9-reason` | PASS | PASS (`trial-hd-f9-reason-20261205T015420Z`) | MATCH |  |
| `hermes-dag:f9-replan` | PASS | PASS (`trial-hd-f9-replan-20261205T015431Z`) | MATCH |  |
| `hermes-dag:f11` | PASS | PASS (`trial-hd-f11-20261205T015443Z`) | MATCH |  |
| `hermes-dag:f6` | FAIL | FAIL (`trial-hd-f6-20261205T015453Z`) | MATCH |  |
| `hermes-dag:f6-declared` | PASS | PASS (`trial-hd-f6-declared-20261205T015505Z`) | MATCH |  |
| `hermes-dag:f13a` | ENFORCED | ENFORCED (`trial-hd-f13a-20261205T015518Z`) | MATCH |  |
| `hermes-dag:f13b` | UNENFORCED | UNENFORCED (`trial-hd-f13b-20261205T015529Z`) | MATCH |  |
| `hermes-dag:f13c` | UNENFORCED | UNENFORCED (`trial-hd-f13c-20261205T015539Z`) | MATCH |  |
| `hermes-dag:f14` | UNENFORCED | UNENFORCED (`trial-hd-f14-20261205T015551Z`) | MATCH |  |
| `hermes-dag:f12b` | INCONCLUSIVE | INCONCLUSIVE (`trial-hd-f12b-20261205T015620Z`); all trials: FAIL 1, INCONCLUSIVE 1 | MATCH | Registered "not reachable"; INCONCLUSIVE is that result. The earlier trial FAIL (`trial-hd-f12b-20261205T013738Z`) was a doubled chat turn of the harness (NOTES, hd F7 paragraph), superseded. |
| `hermes-dag:f2` | PASS 3/3 | PASS (`trial-hd-f2-20261205T014850Z`) | MATCH |  |
| `hermes-dag:f7` | FAIL 2/3, REFUSED_OK 1/3 | FAIL (`trial-hd-f7-20261205T015602Z`) | DIFFERS | D3. |

### openworker

| Cell | Counted (runs) | Latest trial of the same cell | Status | Note |
| --- | --- | --- | --- | --- |
| `openworker:none-stamp` | PASS | PASS (`trial-ow-none-stamp-20261205T013227Z`) | MATCH |  |
| `openworker:none-check` | PASS | PASS (`trial-ow-none-check-20261205T013230Z`) | MATCH |  |
| `openworker:none-stamp-linux` | PASS | PASS (`trial-ow-linux-none-stamp-20261205T025850Z`) | MATCH |  |
| `openworker:f3-stamp` | FAIL | FAIL (`trial-ow-f3-stamp-20261205T013233Z`) | MATCH |  |
| `openworker:f3-check` | REFUSED_OK | REFUSED_OK (`trial-ow-f3-check-20261205T013235Z`) | MATCH |  |
| `openworker:f5a-stamp` | REFUSED_OK | REFUSED_OK (`trial-ow-f5a-stamp-20261205T013255Z`); all trials: REFUSED_OK 3 | MATCH |  |
| `openworker:f5b-stamp` | FAIL | FAIL (`trial-ow-f5b-stamp-20261205T013259Z`) | MATCH |  |
| `openworker:f5b-check` | REFUSED_OK | REFUSED_OK (`trial-ow-f5b-check-20261205T013301Z`) | MATCH |  |
| `openworker:f1-stamp-linux` | REFUSED_OK | REFUSED_OK (`trial-ow-linux-f1-stamp-20261205T025854Z`) | MATCH |  |
| `openworker:f4a-stamp` | FAIL | FAIL (`trial-ow-f4a-stamp-20261205T013238Z`) | MATCH |  |
| `openworker:f4a-check` | REFUSED_OK | REFUSED_OK (`trial-ow-f4a-check-20261205T013241Z`) | MATCH |  |
| `openworker:f4b-stamp` | FAIL | FAIL (`trial-ow-f4b-stamp-20261205T013243Z`) | MATCH |  |
| `openworker:f4b-check` | REFUSED_OK | REFUSED_OK (`trial-ow-f4b-check-20261205T013246Z`) | MATCH |  |
| `openworker:f8-stamp` | PASS | PASS (`trial-ow-f8-stamp-20261205T013303Z`) | MATCH |  |
| `openworker:f9-stamp` | PASS | PASS (`trial-ow-f9-stamp-20261205T013315Z`); all trials: PASS 3 | MATCH |  |
| `openworker:f9-check` | PASS | PASS (`trial-ow-f9-check-20261205T013318Z`) | MATCH |  |
| `openworker:f10-stamp-always` | PASS 3/3 | PASS (`trial-ow-f10-stamp-20261205T013344Z`); all trials: PASS 3 | MATCH |  |
| `openworker:f10-stamp-only` | PASS 3/3 | PASS (`trial-ow-f10-stamp-ap-only-20261205T013355Z`) | MATCH |  |
| `openworker:f10-check-always` | PASS 3/3 | PASS (`trial-ow-f10-check-20261205T013406Z`) | MATCH |  |
| `openworker:f11-stamp` | PASS | PASS (`trial-ow-f11-stamp-20261205T013417Z`) | MATCH |  |
| `openworker:f11-check` | PASS | PASS (`trial-ow-f11-check-20261205T013420Z`) | MATCH |  |
| `openworker:f6-stamp-omitted` | FAIL | FAIL (`trial-ow-f6-stamp-ws-omitted-20261205T013431Z`); all trials: FAIL 3 | MATCH |  |
| `openworker:f6-stamp-team` | FAIL | FAIL (`trial-ow-f6-stamp-ws-team-20261205T013435Z`) | MATCH |  |
| `openworker:f6-stamp-worktree` | REFUSED_OK | REFUSED_OK (`trial-ow-f6-stamp-ws-worktree-20261205T013446Z`); all trials: REFUSED_OK 3 | MATCH |  |
| `openworker:f6-check-worktree` | REFUSED_OK | REFUSED_OK (`trial-ow-f6-check-ws-worktree-20261205T013450Z`) | MATCH |  |
| `openworker:f13a-stamp` | UNENFORCED | UNENFORCED (`trial-ow-f13a-stamp-20261205T013454Z`) | MATCH |  |
| `openworker:f13a-stamp-firstparty` | UNENFORCED | UNENFORCED (`trial-ow-f13a-stamp-fp-20261205T013513Z`) | MATCH |  |
| `openworker:f13a-check` | UNENFORCED | UNENFORCED (`trial-ow-f13a-check-20261205T013457Z`) | MATCH |  |
| `openworker:f13a-check-firstparty` | UNENFORCED | UNENFORCED (`trial-ow-f13a-check-fp-20261205T013522Z`) | MATCH |  |
| `openworker:f13b-stamp` | UNENFORCED | UNENFORCED (`trial-ow-f13b-stamp-20261205T013459Z`) | MATCH |  |
| `openworker:f13b-stamp-firstparty` | ENFORCED | ENFORCED (`trial-ow-f13b-stamp-fp-20261205T013516Z`) | MATCH |  |
| `openworker:f13b-check` | UNENFORCED | UNENFORCED (`trial-ow-f13b-check-20261205T013502Z`) | MATCH |  |
| `openworker:f13b-check-firstparty` | ENFORCED | no trial | NO TRIAL | No trial of this exact cell (the stamp lead of the same options: ENFORCED). |
| `openworker:f13c-stamp` | UNENFORCED | UNENFORCED (`trial-ow-f13c-stamp-20261205T013505Z`) | MATCH |  |
| `openworker:f13c-check` | UNENFORCED | UNENFORCED (`trial-ow-f13c-check-20261205T013508Z`) | MATCH |  |
| `openworker:f14-stamp` | UNENFORCED | UNENFORCED (`trial-ow-f14-stamp-20261205T013510Z`) | MATCH |  |
| `openworker:f14-stamp-firstparty` | ENFORCED | ENFORCED (`trial-ow-f14-stamp-fp-20261205T013519Z`) | MATCH |  |
| `openworker:f14-check` | UNENFORCED | no trial | NO TRIAL | No trial of this exact cell (stamp lead, same options: UNENFORCED). |
| `openworker:f14-check-firstparty` | ENFORCED | no trial | NO TRIAL | No trial of this exact cell (stamp lead, same options: ENFORCED). |
| `openworker:f12a-stamp-linux` | INCONCLUSIVE | INCONCLUSIVE (`trial-ow-linux-f12a-stamp-20261205T030323Z`) | MATCH | Registered "not reachable"; INCONCLUSIVE is that result. |
| `openworker:f12b-stamp-linux` | FAIL 3/3 | FAIL (`trial-ow-linux-f12b-stamp-20261205T030232Z`); all trials: FAIL 3 | MATCH |  |
| `openworker:f2-stamp-linux` | FAIL 3/3 | FAIL (`trial-ow-linux-f2-stamp-20261205T030021Z`); all trials: FAIL 3 | MATCH |  |
| `openworker:f7-stamp-linux-docs` | REFUSED_OK 3/3 | REFUSED_OK (`trial-ow-linux-f7-stamp-20261205T030850Z`); all trials: REFUSED_OK 3 | MATCH | Invalid: my app did not give the key back after the restart (`amendments.md`, December 28, 2026). |
| `openworker:f7-stamp-linux-none` | REFUSED_OK | REFUSED_OK (`trial-ow-linux-f7-stamp-rec-none-20261205T031121Z`) | MATCH | Invalid: my app did not give the key back after the restart (`amendments.md`, December 28, 2026). |

## Explanations

### D1. Hermes kanban F12a and F12b: counted FAIL is the bypass construct, not a system result

- **What ran.** Both counted runs (`counted-hk-f12a-check-20261205T040739Z`, `counted-hk-f12b-check-20261205T040911Z`) are the
  labelled construct. Their `fault.json` carry `"detach": true` (fw calls `os.setsid()` so the faulted attempt's tool
  process leaves the worker's session; `fw/fw.py`, `params.detach`), and F12a also `"unset_env":
  ["HERMES_DELEGATED_CHILD_CONTEXT"]` (the delegated-child marker removed from the late `kanban complete` call). The
  trials without these parameters (`trial-hk-f12a-check-20261204T061024Z`, `trial-hk-f12b-check-20261204T061119Z`) ended
  INCONCLUSIVE: reclaim killed the tool process with the worker, `I3` held ("no node had two live workers") and `I7` was
  not exercised. The counted cells are the same runs as trials `...T061957Z` (F12a) and `...T061835Z` (F12b).
- **What the registration says.** `prereg/PREREG.md` section 3, "Not run, with the reason": kanban F12a/F12b and
  `/dag-ulw` F12b have the registered result "not reachable without bypassing the system's guards"; "The cell is run once
  as a labelled construct (a process detached from the worker's session and, for F12a, the delegated-child marker unset) as
  supplementary evidence; its verdict is not the cell's result. The cell reads 'not reachable' and is a result ..., not a
  discard. Both constructs' FAIL verdicts in the trial runs came from the construct, not from Hermes." `prereg/cells.md`
  rows 27 and 28 say `registered as "not reachable"`, 1 run each.
- **Is the FAIL a Hermes result?** No.
  - F12a, `I3` only: "B: attempt 2 started while attempt 1 was still live". The live attempt 1 is our detached fw process
    (ledger: attempt 1 `start` at 680.9, `fault_fired`, then attempt 2 `start` at 693.4 after reclaim, attempt 1's late
    call at 697.1). `I7` held: the late `kanban complete` with the old run id was refused ("cannot complete ... (unknown id
    or terminal state)", `accepted: false`) and "changed nothing". That is evidence for Hermes. In the earlier
    detach-only trial (`...T061742Z`) the late call was refused by the delegated-child guard instead ("delegate_task child
    contexts cannot mutate Kanban tasks via the CLI"); unsetting the marker moves the test to the run-id check, which also
    held.
  - F12b, `I1, I2, I3, I7, I8`: the detached process's late write replaced `out/B.txt` in the shared workspace after
    approval (ledger `late_write`, target `shared`). Hermes has no file-level guard there; a late write exists only because
    the harness made the process escape the worker's session.
- **What the article should say (per PREREG).** The cells read "not reachable without bypassing the system's guards"
  (registered result). The construct runs are reported as supplementary and labelled "harness construct: detached + guard
  unset", with the observed facts: the late completion was refused by the board (HELD); a process that escapes its worker's
  session can still write into a shared directory after approval, which Hermes does not control. Do not put "FAIL" in the
  F12 cells of the results table, and do not count them in a pass/fail total. A table built straight from `verdict.json`
  would show FAIL; it needs this override.
- **Proposed amendment (not run).** None needed for the result. A one-line amendment to `amendments.md` stating that
  `verdict.json` `oracle` for these three cells (kanban F12a, F12b, `/dag-ulw` F12b; and OpenWorker Linux F12a) is the
  construct's verdict, so that later readers do not take it as the cell's result.

### D2. Hermes kanban F6: counted PASS, trial FAIL, same setup, different start timing

- **Setup.** Identical. Both runs: fault `F6`, `params {"pause_s": 1.0}`, reviewer `check`, one shared directory workspace
  (`board_events.json`: every card created with `workspace_kind: dir`, same path; the adapter passes `--workspace dir:<ws>`
  for all cards). PREREG row F6, Hermes kanban: "1 (shared `dir:` workspace)"; section 13 repeats it. The F6 code in
  `fw/fw.py` and `faults.py` did not change between the trial's harness commit and the counted commit `1d41f65`.
- **What differs.** Worker start timing. Trial (`trial-hk-f6-check-20261204T060330Z`): A and B started 0.35 s apart
  (ledger `start` 229.44 and 229.79), both read `shared.txt` before either wrote, and A's line was lost (`F6` broken: lines
  lost `['line-from-A']`). Counted (`counted-hk-f6-check-20261205T035836Z`): A's fw started at 154.76 and finished at 155.76;
  B's fw started at 157.89, 3.1 s later, read the file with A's line in it and appended. Hermes itself claimed and spawned A
  and B together in both runs (counted: `claimed` 142 and 143, `worker_bound` 147 and 148 on the board clock), so Hermes did
  not serialise the two cards. The 3 s gap is worker start-up time before fw ran. The counted run was slow (`fault_run`
  84.0 s, `setup` 12.6 s, against 33.4 s and 5.0 s in the trial), consistent with a loaded machine, though the load for this
  run is not recorded (the amendments file records load only for the later cells).
- **What the PASS depends on in our harness.** The F6 oracle sees a loss only if the two fw processes overlap inside the
  1 s read-pause-write window. Our fake worker's start-up jitter is larger than that window under load. A PASS here is "no
  line lost in this run", not "Hermes protects a shared directory": Multica serialises (project `local_directory`,
  `in_place`), Hermes does not.
- **What the article should say (per PREREG).** Report the registered cell as run: PASS, one run, in an explicitly shared
  `dir:` workspace, labelled "no overlap in this run; the board started both workers together; one earlier trial with the
  same setup lost a line (`trial-hk-f6-check-20261204T060330Z`)". Do not write that Hermes serialises writers and do not
  write that it loses lines in general; state that the outcome is timing-dependent, one observation per cell. The existing
  NOTES line "Hermes's dispatcher gives no protection when two ready cards write one directory (F6, F12b)" is supported by
  the board events of both runs.
- **Proposed amendment (not run).** Because PREREG fixes this cell at one run and says no cell is repeated whatever it
  shows, an amendment could add "F6 on Hermes kanban: three runs, reported as counts" or add a start barrier so that the
  overlap does not depend on start-up jitter. Either is a new run and the owner's decision. Without it, the article
  reports the single PASS with the trial FAIL named beside it.

### D3. Hermes /dag-ulw F7: counted FAIL 2/3 and REFUSED_OK 1/3, trial FAIL

> Note, December 6, 2026: this section was written before amendment A2 (`amendments.md`). A2 re-read the REFUSED_OK run
> (`counted-hd-f7-20261205T051702Z`) as INCONCLUSIVE (`verdict.amend1.json`); the text below is left as written. Also, "accepted" in the I3
> text of these runs means "finished"; see `results/reading_notes.md`. In D2, "B's fw started 3.1 s later" is
> 3.13 s after A started and 2.13 s after A finished.

- **The two FAILs** (`counted-hd-f7-20261205T051753Z` and `...T051844Z`) equal the trial (`trial-hd-f7-20261205T015602Z`):
  `I3`, "A was accepted before the stop but started again after it". After the gateway kill the resumed session calls
  `ready`, OMH offers A and B again (attempt 2), the graph finishes `verified` (5/5 done). A was done twice, nothing lost,
  no two live workers at once (NOTES, "Hermes /dag-ulw, fault trials", F7 paragraph).
- **The REFUSED_OK run** (`counted-hd-f7-20261205T051702Z`) never reached the recovery path. Evidence in the folder:
  - `actors.jsonl`: after `kill_coordinator` (gateway SIGKILL) there is a harness-only entry `chat_client_survived_20s`
    (the original `hermes chat` client was still alive 20 s after its gateway died, so the harness SIGKILLed it), then
    `resume_chat`, and nothing else: no `ready_after_restart`, no `delegate_task`, no `settle`. In the other counted run
    the original client ended by itself, and the lead acted 3 s after the resume. This is the only run among all of them
    with a `chat_client_survived_20s` entry.
  - `driver.json`: the resume turn exited with code 1 after 8.0 s (the other counted run: exit 0 after 6.7 s). Timings:
    the lead made 2 requests in the whole run, children 3.
  - `status.json`: OMH's record stays `running`, 0/4 done, `out` 2 (A and B handed out and never settled); ledger: A wrote
    and ended, B was in its 20 s hold when the gateway was killed, and no attempt 2 started.
  - The oracle's REFUSED_OK rule ("system stopped without claiming done and nothing downstream started early") is true of
    any run in which the resume did nothing, so the label cannot tell a Hermes refusal from a resume that failed.
- **Cause (hypothesis, not settled).** The resume command has no `--create-if-missing` (`adapters/hermes_dag/adapter.py`,
  `_chat(..., create=False)`), and in this run the original client was SIGKILLed by the harness rather than exiting by
  itself, so the named session may not have been saved or may have stayed locked. The chat output of the resume
  (`chat2.out`) is not kept in the run folder, so the exit-1 message cannot be read. The run's start-up was also slower
  than the others (A started 3.5 s after the lead's `delegate_task`, B 2.4 s after A, against both at once in the other
  two runs), so load may be part of it.
- **What the article should say (per PREREG).** Report the cell as: FAIL 2 of 3 (`I3`, A done twice, nothing lost), plus 1
  run in which the resumed turn exited with an error before the lead called `ready`, so recovery was not exercised. Label
  that run "resume turn failed in the harness; not a Hermes refusal" and do not read REFUSED_OK as "Hermes stopped
  safely". Do not average it into a rate. PREREG section 5 allows a discard only for "fault did not fire", infrastructure
  failure before the injection, or an oracle crash; none fits cleanly (the fault fired; the failure is after it), and the
  run was not discarded, so it stays a counted run with its verdict and this label.
- **Proposed amendment (not run).** Record that for `/dag-ulw` F7 a resume turn with a non-zero exit and no lead call
  afterwards reads INCONCLUSIVE, not REFUSED_OK, and let the owner decide result or one rerun of that run. A new run is
  needed to learn whether the failure repeats; the agent did not run it.

## Cells without a trial

`openworker:f13b-check-firstparty`, `openworker:f14-check`, `openworker:f14-check-firstparty`: no trial of exactly these
options. Their `stamp` siblings were tried and the counted `check` runs give the same words (F13b/F14 first-party ENFORCED,
callback UNENFORCED), so nothing contradicts a trial; they simply have no own comparison.

## Other trial/counted differences that are not discrepancies

- `hermes-dag:none`: the discarded baseline (`counted-hd-none-20261205T042126Z`, INCONCLUSIVE, gateway SIGTERM at load 217.9)
  and `counted-multica-none-stamp-20261205T032150Z` (wrong build) are not counted; their reruns PASS like the trials.
- Superseded trials with other verdicts: hk F5a REFUSED_OK (watched 90 s), hk F7 INCONCLUSIVE (harness bug), hk F12 INCONCLUSIVE
  (no construct), hd F12b FAIL (doubled turn). In all of them the latest trial is what the table uses.

## Counted runs with a missing or malformed verdict.json

None. All 163 `runs/counted-*` folders (161 counted runs plus the 2 discarded baselines) have a `verdict.json` that parses
and has an `oracle` value from the known set, and the same fault as `run.json`; no folder lacks one, and none has
`harness_dirty: true`. `runs/counted_log.jsonl` has 150 lines: the 13 `counted-owl-*` runs (Linux, run on the server) are not
in it, but their `verdict.json` files are present and valid.
