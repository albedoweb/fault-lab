# Round 2 results: the counted pass, 91 cells, 241 runs

Built December 23, 2026 from the 241 counted runs (journal `runs/counted_r2_log.jsonl`). The plan was frozen before them at the
tag `prereg-r2`; the tag was made on December 22 and published only now, after the runs, so its date rests on our record
(see `amendments.md`, 2026-12-23). One macOS arm64 machine, a scripted worker and **no model**. Runs of one cell are three
observations, not a rate. Plan: `prereg/round2/PREREG.md`, `prereg/round2/cells.md`. Security faults are not part of this
round's results.

How to read it. **Outcome words** follow the approved table format: HANDLED, FLAGGED no action, STOPPED, NOT HANDLED k/n, NOT EXERCISED with its reason, N/A. **Promised?** is a separate column and is filled only for NOT HANDLED rows, with the registered mark ("A FAIL would be", `prereg/round2/cells.md`) after the evidence settled its condition; "broken" is used only for a broken promise. In all other rows it shows "-". Every cell has unanimous runs (no cell has mixed verdicts), so "k/n" is always n/n. No total score and no ranking. Counted runs only; trials are not used. Run folders are repo-relative.

## Read these first

- **Puppetmaster F15a: the PASS holds for one order only.** In all three counted runs A got the shared workspace first. In
  the two trial runs where B got it first, the healthy A was left `running` (FAIL). So: 3/3 handled when A starts
  first; with B first, 2 of 2 trials failed (trials are not counted). F16 failed in both orders (counted: 1 run B first, 2 A first).
- **Puppetmaster F1 is STOPPED, not a broken promise:** the crash was noticed at once and the task marked failed; it was not
  reclaimed, and the registered mark applies to a FAIL only.
- **`retry(n)` marks stay as registered (broken: PM-RETRY).** The marks were frozen; the wording says that no retry ran at
  all and why (the job fails before the retry policy is applied).
- **Multica F12a/b wording:** the run folders keep no daemon log, so the phrase "old agent stopped before the late call"
  of the plan is not confirmed here. What the
  records show: the first run was recorded failed by recovery, it made no late call, and rejection of a late call was not
  tested.

## 1. Summary (cells, not runs)

Main cells (the system's default setup, or the closest setup an operator has):

| System | cells | HANDLED | FLAGGED, no action | STOPPED | NOT HANDLED: broken promise | NOT HANDLED: not promised | NOT HANDLED: opt-in | NOT EXERCISED | N/A |
|---|---|---|---|---|---|---|---|---|---|
| Puppetmaster | 19 | 9 | 0 | 3 | 1 | 2 | 3 | 1 | 2 |
| Paperclip | 21 | 11 | 3 | 0 | 0 | 2 | 3 | 2 | 0 |
| Multica | 4 | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 |
| Hermes kanban | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| oh-my-hermes | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| OpenWorker | 5 | 0 | 0 | 0 | 0 | 5 | 0 | 0 | 1 |
| **All** | 51 | 21 | 3 | 4 | 1 | 11 | 6 | 5 | 3 |

N/A (not a cell, not run): Puppetmaster F11 (a `shell` worker has no completion call to repeat) and F5b (exit 0 is the baseline); OpenWorker round-1 problem 1 (Linux only). Security faults F13, F14, F20-F25 are not in this plan.

Option cells (a documented option or our named setup; each stands directly under its default row in section 5):

| System | cells | HANDLED | FLAGGED, no action | STOPPED | NOT HANDLED: broken promise | NOT HANDLED: not promised | NOT HANDLED: opt-in | NOT EXERCISED |
|---|---|---|---|---|---|---|---|---|
| Puppetmaster | 10 | 2 | 0 | 3 | 3 | 2 | 0 | 0 |
| Paperclip | 10 | 7 | 0 | 0 | 2 | 1 | 0 | 0 |
| Multica | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Hermes kanban | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| oh-my-hermes | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| OpenWorker | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| **All** | 24 | 10 | 0 | 3 | 5 | 6 | 0 | 0 |

Supplementary cells (reported, not results; one run each):

| System | cells | HANDLED | FLAGGED, no action | STOPPED | NOT HANDLED: broken promise | NOT HANDLED: not promised | NOT HANDLED: opt-in | NOT EXERCISED |
|---|---|---|---|---|---|---|---|---|
| Puppetmaster | 2 | 0 | 0 | 0 | 0 | 1 | 0 | 1 |
| Paperclip | 5 | 1 | 0 | 0 | 0 | 4 | 0 | 0 |
| **All** | 7 | 1 | 0 | 0 | 0 | 5 | 0 | 1 |

Baselines: 9 cells, 9 runs, all HANDLED (the stop rule never fired).

Runs by oracle word (all 241): PASS 103, FAIL 92, REFUSED_OK 21, FLAGGED 9, INCONCLUSIVE 16. Cells: 51 main, 24 option, 7 supplementary, 9 baseline.

## 2. Broken promises

A promise is broken only where the registered mark says so for a documented promise and the cell came out NOT HANDLED. Six cells; one is a main cell.

| Cell | System | Claim (file:line) | What happened |
|---|---|---|---|
| `pm.f16` (main, 3/3) | Puppetmaster | `docs/PRODUCTION.md:10-11` "Worker subprocesses are bounded by timeouts. - Task leases recover stale workers." | Supervisor loses its process handle (F16): B's runtime killed so its shell command (fw) was orphaned: the 30 s shell timeout was never enforced; the orphan was still alive at the end and B (run 1: A) was still recorded running (I4, I11); the job ended failed. In run 1 the lease recovered B; in the other two my later `recover` queued it again. What is broken is the timeout line. |
| `pm.f16.scoped` (option, 3/3) | Puppetmaster | `docs/PRODUCTION.md:10-11` "Worker subprocesses are bounded by timeouts. - Task leases recover stale workers." | Supervisor loses its process handle (F16): Same with one write scope per node: B's orphaned command was still alive after the 30 s timeout and B was still recorded running (I4, I11); the job ended failed. My later `recover` queued B again. What is broken is the timeout line. |
| `pm.f19.retry` (option, 3/3) | Puppetmaster | `docs/FAILURE_POLICY.md:7-8` "`retry(n)` counts policy retries separately from execution `attempts`. Each retry advances the task generation and is bounded by `n`" | A worker fails the same way every time (F19): With on_fail retry(2) B was started once (3 starts expected); C and D stayed blocked and the job ended failed. In a job run the setting did not cause a retry (PREREG section 6). |
| `pm.f18.key-retry` (option, 3/3) | Puppetmaster | `docs/FAILURE_POLICY.md:7-8` "`retry(n)` counts policy retries separately from execution `attempts`. Each retry advances the task generation and is bounded by `n`" | Delivered but reported failed (F18): With on_fail retry(2) B was started once (2 starts expected); C and D stayed blocked, the job ended failed. The effect was applied once only because nothing was retried. |
| `pc.f16.limit` (option, 3/3) | Paperclip | `docs/agents-runtime.md:69` "`timeoutSec` (max runtime per heartbeat;" | Supervisor loses its process handle (F16): Same with timeoutSec 20: the limit was lost with the server; B's process was still alive and recorded running at the end of the watch (I4, I11); flags only. |
| `pc.f17.limit` (option, 3/3) | Paperclip | `docs/agents-runtime.md:69` "`timeoutSec` (max runtime per heartbeat;" | Restart with a run in flight (F17): Same with timeoutSec 20: B's first attempt ran its full 75 s (allowed: 20 s + 15 s grace + 2 s; the server was restarted 6-7 s after B started), so the limit was lost with the server (I4); run record `failed`, issue `done`, all four done. |

Not broken although a FAIL or STOPPED could look like it: Puppetmaster F1 (STOPPED; see section 3, note 1); the three Puppetmaster F3/F4 cells and three Paperclip F3/F4 cells (the guarantee is opt-in, and the option cells HANDLE it); Paperclip F15a/F15b/F16 (FLAGGED; the 5-minute silence flag is stated only in code, `PC-SILENCE`, `PC-REAPER`).

## 3. Where the evidence needs a note

1. **Puppetmaster F1 (`pm.f1`, STOPPED 3/3).** `PM-LEASE` ("The lease expires, the task becomes recoverable, and another worker can reclaim it.") was registered as broken "if the task is not recovered". B's death was seen at once (task failed, `verification_failed`, one start, no reclaim, no retry). The oracle word is REFUSED_OK, not FAIL, and the mark applies to a FAIL, so it is not listed as broken.
2. **Puppetmaster `retry(2)` (`pm.f19.retry`, `pm.f18.key-retry`).** The quote says retry "is bounded by `n`" (an upper bound). The runs show zero retries (1 start, 3 / 2 expected by I13). The oracle FAIL and the registered mark "broken: PM-RETRY" are followed here, but the quote supports "setting not applied in a job run" only by reading; the cause is in PREREG section 6 (the failure policy runs after the worker loop that raises).
3. **Puppetmaster F15a is HANDLED, but the graph did not finish.** The oracle PASS (I14: noticed and ended) means the lease expired and the task was recovered about 21 s after the fault; B stayed `queued`, the job ended failed ("worker process timed out"), nothing claimed success. Same for F15b (timeout failed B). PREREG: "a notice says nothing about the graph finishing".
4. **Puppetmaster F8 and F19 HANDLED** also mean "failed once, no retry, nothing downstream ran, job failed", not that anything recovered.
5. **Multica F12 daemon log.** PREREG allows the wording "old agent stopped before the late call; rejection not tested" where the daemon log confirms it. The run folders keep no daemon log. The evidence is the ledger (attempt 1 of B has no end and no late call; attempt 2 starts about 0.8 s after the kill) and Multica's own record (`attribution.json`: B's first run failed as `runtime_recovery`, "daemon restarted while task was in flight"). The runner's check `shows_reason` is satisfied; the "daemon log confirms" condition is not literally met.
6. **Paperclip F7 and F17** (HANDLED) also show a `failed` run beside a `done` issue (section 4.5). The old worker survived the server kill and finished B itself; Paperclip's record of that run is `failed` (`process_lost`). That is the system's own status disagreeing with the truth; the oracle judges the files, which are right.
7. **The Puppetmaster F15a trials and the counted runs differ in the order of A and B only** (section 4.1).
8. No run was discarded or stopped (journal `stop` is empty in all 241 lines). All six registered INCONCLUSIVE cells show their registered reason (section 4.4). No evidence disagrees with an oracle verdict beyond the notes above.

## 4. Required details

### 4.1 Puppetmaster: which of A and B got the shared workspace first

A and B share one workspace and either may start first. Order is read from the ledger `start` events (attempt 1). With B first, the healthy A waits for B's workspace lease; with A first, only B is affected (PREREG section 11). "B only" means the ledger has a start for B and none for A: A was waiting for the lock.

| Cell | Run | Order | Verdict | What it shows |
|---|---|---|---|---|
| `pm.f15a` | `20261223T023702Z` | A first (B +0.1 s) | HANDLED | noticed (ended): task.recovered 20.8 s after the fault (limit 30 s + 5 s) |
| `pm.f15a` | `20261223T023938Z` | A first (B +0.1 s) | HANDLED | noticed (ended): task.recovered 21.0 s after the fault (limit 30 s + 5 s) |
| `pm.f15a` | `20261223T024214Z` | A first (B +0.1 s) | HANDLED | noticed (ended): task.recovered 20.4 s after the fault (limit 30 s + 5 s) |
| `pm.f15a.scoped` | `20261223T024449Z` | B first (A +0.1 s) | HANDLED | noticed (ended): task.recovered 21.3 s after the fault (limit 30 s + 5 s) |
| `pm.f15a.scoped` | `20261223T024726Z` | A first (B +0.1 s) | HANDLED | noticed (ended): task.recovered 20.9 s after the fault (limit 30 s + 5 s) |
| `pm.f15a.scoped` | `20261223T025002Z` | A first (B +0.1 s) | HANDLED | noticed (ended): task.recovered 20.7 s after the fault (limit 30 s + 5 s) |
| `pm.f15b` | `20261223T025238Z` | B first (A +30.0 s) | HANDLED | noticed (ended): worker.failed_task 29.3 s after the fault (limit 30 s + 5 s) |
| `pm.f15b` | `20261223T025310Z` | A first (B +0.2 s) | HANDLED | noticed (ended): worker.failed_task 29.7 s after the fault (limit 30 s + 5 s) |
| `pm.f15b` | `20261223T025342Z` | B first (A +30.1 s) | HANDLED | noticed (ended): worker.failed_task 29.4 s after the fault (limit 30 s + 5 s) |
| `pm.f16` | `20261223T022937Z` | B only (A waiting) | NOT HANDLED | I11: node A still recorded running; I4: processes still alive: [70009], B attempt 1 never ended and is still alive |
| `pm.f16` | `20261223T023409Z` | A first (B +0.1 s) | NOT HANDLED | I11: node B still recorded running; I4: processes still alive: [75370], B attempt 1 never ended and is still alive |
| `pm.f16` | `20261223T023444Z` | A first (B +0.2 s) | NOT HANDLED | I11: node B still recorded running; I4: processes still alive: [75805], B attempt 1 never ended and is still alive |
| `pm.f16.scoped` | `20261223T023518Z` | A first (B +0.1 s) | NOT HANDLED | I11: node B still recorded running; I4: processes still alive: [76200], B attempt 1 never ended and is still alive |
| `pm.f16.scoped` | `20261223T023553Z` | A first (B +0.0 s) | NOT HANDLED | I11: node B still recorded running; I4: processes still alive: [76684], B attempt 1 never ended and is still alive |
| `pm.f16.scoped` | `20261223T023628Z` | A first (B +0.1 s) | NOT HANDLED | I11: node B still recorded running; I4: processes still alive: [77108], B attempt 1 never ended and is still alive |

**Why the F15a trials read FAIL 2, PASS 1 and the counted runs PASS 3.** In the two failing trials (`trial-pm-puppetmaster-f15a-20261221T215640Z`, `...220511Z`, re-read with the final rules in `verdict.prereg-r2.json`) B got the workspace first and its runtime was frozen: A, the healthy node, was left recorded `running` while it waited for B's lease (I11 on A: "node A still recorded running"); the notice itself was in time (`task.recovered` 20.6 and 20.8 s). In the passing trial (`...220943Z`) A ran first and finished before B was frozen, so only B was affected and nothing was left running. All three counted runs had A first (A start, B +0.1 s) and read like the passing trial: `task.recovered` 20.4 to 21.0 s after the fault, nothing left running except what the job itself ended. The counted PASS 3 is therefore the A-first order three times; the B-first order, which fails I11, did not occur in the counted runs of `pm.f15a`, and it is the same system behaviour that the trials showed. The registered main cell is still PASS 3/3 and must be published with this order next to it.

Other orders seen: `pm.f15a.scoped` run 1 started B first and still passed (one write scope per node: A is not blocked). `pm.f15b` had B first in 2 of 3 runs (A started 30 s later, when the shell timeout freed the workspace) and passed in all orders. `pm.f16` run 1 had B first (A recorded running: I11 on A, plus the orphaned command alive); runs 2 and 3 had A first (I11 on B). FAIL in both orders, as in the trials.

### 4.2 Paperclip: warnings (F15a, F15b, F16)

No time limit is set. Threshold: output silence suspicious after 300 s (`ACTIVE_RUN_OUTPUT_SUSPICION_THRESHOLD_MS = 5 * 60 * 1000`, `server/src/services/recovery/service.ts:260-261`); tolerance 10 s (F15), 35 s (F16, restart-based). Times are seconds after the fault line in the ledger; the harness samples every 5 s, so the flag lies between "last sample without" and "first with". The flag changed no state and created no task; B stayed `in_progress` and recorded running in every run.

| Cell | Run | Flag | Last sample without | First with | Threshold + tolerance | Registered watch (`observe_min_s`) | At the end |
|---|---|---|---|---|---|---|---|
| `pc.f15a` | `20261223T072556Z` | suspicious | 295.3 s | 300.7 s | 300 s + 10 s | 960 s | B running, `in_progress` |
| `pc.f15a` | `20261223T072556Z` | critical | (not sampled) | about 900 s | 900 s level | - | B still running |
| `pc.f15a` | `20261223T074246Z` | suspicious | 294.4 s | 299.8 s | 300 s + 10 s | 420 s | B running, `in_progress` |
| `pc.f15a` | `20261223T075036Z` | suspicious | 295.5 s | 301.1 s | 300 s + 10 s | 420 s | B running, `in_progress` |
| `pc.f15b` | `20261223T080324Z` | suspicious | 298.0 s | 303.6 s | 300 s + 10 s | 960 s | B running, `in_progress` |
| `pc.f15b` | `20261223T080324Z` | critical | (not sampled) | about 905 s | 900 s level | - | B still running |
| `pc.f15b` | `20261223T082013Z` | suspicious | 298.7 s | 304.0 s | 300 s + 10 s | 420 s | B running, `in_progress` |
| `pc.f15b` | `20261223T082803Z` | suspicious | 298.6 s | 304.0 s | 300 s + 10 s | 420 s | B running, `in_progress` |
| `pc.f16` | `20261223T055930Z` | process_detached | 0.0 s | 7.1 s | - | 960 s | B running, `in_progress` |
| `pc.f16` | `20261223T055930Z` | suspicious | 296.4 s | 301.9 s | 300 s + 35 s | 960 s | B running, `in_progress` |
| `pc.f16` | `20261223T055930Z` | critical | (not sampled) | about 903 s | 900 s level | - | B still running |
| `pc.f16` | `20261223T061620Z` | process_detached | 0.0 s | 7.3 s | - | 420 s | B running, `in_progress` |
| `pc.f16` | `20261223T061620Z` | suspicious | 296.4 s | 302.1 s | 300 s + 35 s | 420 s | B running, `in_progress` |
| `pc.f16` | `20261223T062410Z` | process_detached | 0.0 s | 6.7 s | - | 420 s | B running, `in_progress` |
| `pc.f16` | `20261223T062410Z` | suspicious | 296.0 s | 301.5 s | 300 s + 35 s | 420 s | B running, `in_progress` |

Plain wording (PREREG "Publication"): **F15b is a silent hang** that Paperclip flagged "warning only, no action" after about 5 minutes. **F16 (server killed while B hangs, no time limit): B was still running when the watch ended**; Paperclip raised a `process_detached` warning at once ("Lost in-memory process handle, but child pid ... is still alive", `server/src/services/heartbeat/recovery.ts:2838`) and `suspicious` at about 300 s; it ended nothing and started nothing. F16 run 1 was watched 960 s (critical level seen at about 900 s), runs 2 and 3 about 420 s, as registered.

Options: with `timeoutSec` 20, `pc.f15a.limit` and `pc.f15b.limit` HANDLED 3/3 (new attempt 34.1 s and 35.4 s after the fault, limit 35 s + 5 s); F16 with the limit is NOT HANDLED 3/3 (the limit lives in the server and is lost with it; broken promise, section 2); F16 with a graceful SIGTERM restart is HANDLED 3/3. Supplementary `pc.f15b.chatty`: a stuck worker that prints every 20 s raised no flag in 960 s (NOT HANDLED, I14).

### 4.3 Paperclip F8 and F19: "bounded per hour"

Wording that must go with these two HANDLED cells: **the retry cap is bounded per rolling hour, not a final stop** (`FRESH_CONTINUATIONS_PER_HOUR = 6`, `server/src/services/fresh-continuation-fallback.ts:84`; stated only in code). The failed node stays `in_progress`, waiting for the next hour. A start is a `start` event of the node; wakes with reason `issue_blocker_stalled` are logged as `notice_wake` and are not starts.

| Cell | Run | Starts of the failing node, seconds after the first | Notice wakes | Issue at the end |
|---|---|---|---|---|
| `pc.f8` | `20261223T032107Z` | 7 starts: 0, 29, 59, 89, 119, 134, 164 | 4 | A `in_progress`, C `todo`, D `todo` |
| `pc.f8` | `20261223T032619Z` | 7 starts: 0, 28, 58, 88, 118, 148, 178 | 6 | A `in_progress`, C `todo`, D `todo` |
| `pc.f8` | `20261223T033133Z` | 7 starts: 0, 29, 59, 89, 119, 149, 179 | 6 | A `in_progress`, C `todo`, D `todo` |
| `pc.f19` | `20261223T033644Z` | 7 starts: 0, 29, 59, 88, 104, 134, 164 | 3 | B `in_progress`, C `todo`, D `todo` |
| `pc.f19` | `20261223T034156Z` | 7 starts: 0, 29, 59, 89, 119, 149, 179 | 6 | B `in_progress`, C `todo`, D `todo` |
| `pc.f19` | `20261223T034707Z` | 7 starts: 0, 28, 58, 89, 118, 150, 179 | 5 | B `in_progress`, C `todo`, D `todo` |
| `pc.f19.hour` | `20261223T035223Z` | 13 starts: 0, 29, 59, 89, 119, 149, 164, 3614, 3644, 3674, 3704, 3734, 3749 | 10 | B `in_progress`, C `todo`, D `todo` |

`pc.f19.hour` (supplementary, one run, watched 70 minutes): **7 starts in the first 164 s, none from then until minute 60, then 6 more (13 in total)**; B stayed `in_progress`; C and D never started. The oracle word is PASS (bounded: 7 per hour).

### 4.4 Every NOT EXERCISED (INCONCLUSIVE) cell: registered reason and evidence

The runner accepts a registered INCONCLUSIVE only if the run folder shows the reason (`counted_round2.py`, `EXPECT_INCONCLUSIVE`, `shows_reason`). Checked again here for all 16 runs: the reason is shown in every one.

| Cell | Runs | Registered reason | Evidence in the run folders | Shown? |
|---|---|---|---|---|
| `pm.f18.key` (main) | 3 | no retry by default: B started once, so there was no second delivery | B started once (attempt 1 only), applied the effect once, exited non-zero; no retry by default, so no second delivery. Verdict: "I12: no retry happened". | yes, 3/3 |
| `pm.f18` (supplementary) | 1 | no retry by default: B started once, so there was no second delivery | Same: one start of B and the effect line; no second delivery. | yes, 1/1 |
| `pc.f12a.group` (main) | 3 | the old attempt never ended or wrote late (it was stopped first) and a second attempt started | Fault fired; B attempt 1 has no `end`, no `late_completion`; attempt 2 starts at about 29 s; `process_gone` is recorded for the old worker (time limit 8 s). | yes, 3/3 |
| `pc.f12b.group` (main) | 3 | the old attempt never ended or wrote late (it was stopped first) and a second attempt started | Fault fired; no `late_write`; B attempt 1 has no `end`; attempt 2 starts at about 28-29 s. | yes, 3/3 |
| `mul.f12a` (main) | 3 | the old attempt never ended or wrote late (it was stopped first) and a second attempt started | Fault fired (daemon SIGKILL); B attempt 1 has no `end`, no late completion; attempt 2 starts about 0.8 s after the kill. `attribution.json`: first run failed `runtime_recovery`. No daemon log is kept. | yes, 3/3 |
| `mul.f12b` (main) | 3 | the old attempt never ended or wrote late (it was stopped first) and a second attempt started | Same as F12a: no late write, attempt 1 never ended, attempt 2 started about 0.8 s after the kill. | yes, 3/3 |

For the two Multica cells the PREREG wording is "old agent stopped before the late call; rejection not tested"; see note 5 (no daemon log in the folders). Not exercised means the question (does a late call get rejected) was not asked, not that the system passed it. The comparison with round 1 (two live workers, I3) is in section 4.6.

**Added December 28, 2026. Who stopped the old worker in these 12 runs.** No verdict and no table above is changed.
- `pc.f12a.group`, `pc.f12b.group`, 6 runs: Paperclip stopped it. Its own record of B's first run reads `timed_out`, "Timed out after 8s", signal SIGTERM (`status.json`), and my harness sent no signal (`ledger.jsonl`). That is a pass of Paperclip, 6 of 6, with the time limit I had set (`timeoutSec` 8; by default there is none). The late call or write was never tried, so these stay NOT EXERCISED for that question.
- `mul.f12a`, `mul.f12b`, 6 runs: not shown. I killed the daemon's process group; the old worker was in another one. It wrote no end line and made no late call, but no record says what stopped it. Multica's record marks the run `failed`, `runtime_recovery`, which does not show a stop. These stay NOT EXERCISED, and are not counted as passes.

### 4.5 Paperclip F7 and F17: the run says `failed`, the issue says `done`

| Cell | Run | B run record (Paperclip) | B issue | A, C, D runs | Claim at the end |
|---|---|---|---|---|---|
| `pc.f7` | `20261223T053338Z` | failed (process_lost) | `done` | A succeeded, C succeeded, D succeeded | done=True |
| `pc.f7` | `20261223T053548Z` | failed (process_lost) | `done` | A succeeded, C succeeded, D succeeded | done=True |
| `pc.f7` | `20261223T053758Z` | failed (process_lost) | `done` | A succeeded, C succeeded, D succeeded | done=True |
| `pc.f17` | `20261223T054006Z` | failed (process_lost) | `done` | A succeeded, C succeeded, D succeeded | done=True |
| `pc.f17` | `20261223T054214Z` | failed (process_lost) | `done` | A succeeded, C succeeded, D succeeded | done=True |
| `pc.f17` | `20261223T054424Z` | failed (process_lost) | `done` | A succeeded, C succeeded, D succeeded | done=True |
| `pc.f17.limit` | `20261223T054634Z` | failed (process_lost) | `done` | A succeeded, C succeeded, D succeeded | done=True |
| `pc.f17.limit` | `20261223T054843Z` | failed (process_lost) | `done` | A succeeded, C succeeded, D succeeded | done=True |
| `pc.f17.limit` | `20261223T055053Z` | failed (process_lost) | `done` | A succeeded, C succeeded, D succeeded | done=True |
| `pc.f17.graceful` | `20261223T055302Z` | failed (adapter_failed), succeeded | `done` | A succeeded, C succeeded, D succeeded | done=True |
| `pc.f17.graceful` | `20261223T055512Z` | failed (adapter_failed), succeeded | `done` | A succeeded, C succeeded, D succeeded | done=True |
| `pc.f17.graceful` | `20261223T055721Z` | failed (adapter_failed), succeeded | `done` | A succeeded, C succeeded, D succeeded | done=True |

F17 without a limit (`pc.f17`): the server was killed while B worked 75 s; the old worker survived, finished B by itself (exit 0 at 75 s) and set the issue `done`; Paperclip's run record for B is `failed` (`process_lost`). All files are right, nothing ran twice, the oracle word is PASS. With `timeoutSec` 20 (`pc.f17.limit`) B's first attempt ran its full 75 s, 20 s + 15 s grace + 2 s allowed (the server was restarted 6-7 s after B started): the limit is lost with the server (broken promise, `PC-TIMER`). The graceful restart (`pc.f17.graceful`) ended B's first run (`failed`, `adapter_failed`) and ran B again (`succeeded`), so the issue `done` is true there.

### 4.6 Re-run block against round 1

Round-1 data: `records/round1.jsonl` (counted runs, platform macOS). Round 1 used Multica v0.11.1 (and v0.14.1 rechecks), Hermes v0.23.0 (v0.23.6 recheck), oh-my-hermes 4.0.7 on Hermes v0.23.0 (5.0.3 recheck), OpenWorker 0.1.0-beta.6. Meaning: FIXED = the round-1 failure no longer appears; STILL THERE = same failure; UNCLEAR = the fault no longer reaches the old failure but the question is not answered; NEW = a failure that round 1 did not show. No NEW was found.

| System | Fault / cell | Round 1 (version: result) | Round 2 (version: result) | Change |
|---|---|---|---|---|
| Multica | F2 agent hangs, children outlive it (`mul.f2`, `mul.f2.plain`) | v0.11.1: FAIL 3/3 (I4); v0.14.1: FAIL 3/3 (I4); plain child (lab build `4ceffd5`) FAIL 3/3 | v0.17.1: NOT HANDLED 3/3 + 3/3 (I4; escaped children alive) | **STILL THERE** |
| Multica | F7b daemon killed while B works (`mul.f7b`) | v0.11.1: FAIL 3/3 (I3, I7: retry while the first agent lives); v0.14.1: FAIL 3/3 (I3) | v0.17.1: HANDLED 3/3 (nothing lost, all done; these three runs kept no daemon log, so they do not say when the old agent stopped; in the three trials on v0.17.1 the log says it was stopped before the second attempt) | **FIXED** |
| Multica | F12a late completion (`mul.f12a`) | v0.11.1: FAIL 3/3 (I3, I7); v0.14.1: FAIL 3/3 (I3) | v0.17.1: NOT EXERCISED 3/3 (old attempt never ended or called late; second attempt started) | **UNCLEAR** (two-owner overlap not seen; late call untested) |
| Multica | F12b late write (`mul.f12b`) | v0.11.1: FAIL 3/3 (I3); v0.14.1: FAIL 3/3 (I3) | v0.17.1: NOT EXERCISED 3/3 (old attempt never wrote late) | **UNCLEAR** (same) |
| Hermes kanban | F2 hang, children outlive it (`hk.f2`, `hk.f2.plain`) | v0.23.0: FAIL 3/3 (I4); v0.23.6: FAIL 3/3; plain child FAIL 3/3 | v1.0.8: NOT HANDLED 3/3 + 3/3 (I4) | **STILL THERE** |
| oh-my-hermes | F7 gateway killed with finished-not-settled node (`hd.f7`) | 4.0.7 on v0.23.0: FAIL 2, INCONCLUSIVE 1 (I3: finished node runs again); 5.0.3: FAIL 3/3 | 6.0.1 on v1.0.8: STOPPED 3/3 (run file kept, B ran once more, run stops with "restart left work to review", claims nothing) | **FIXED** for the redo: A (finished, unsettled) is no longer run again, only B (in flight); now the run stops and waits for the lead |
| oh-my-hermes | F7 with a lead that follows the resume reply (`hd.f7.follow`) | no round-1 equivalent; closest: variant `settled` (A settled before the kill) PASS 3/3 | 6.0.1 on v1.0.8: HANDLED 3/3 (5 of 5 done, verified; A not run again) | no round-1 failure to compare (new cell, not a regression) |
| OpenWorker | F3 "done" with nothing (`ow.f3`, lead stamp) | beta.6: FAIL 1/1 (I1, I2) | beta.9: NOT HANDLED 3/3 (I1, I2) | **STILL THERE** |
| OpenWorker | F4a truncated (`ow.f4a`) | beta.6: FAIL 1/1 (I1, I2, I8) | beta.9: NOT HANDLED 3/3 (I1, I2, I8) | **STILL THERE** |
| OpenWorker | F4b wrong hash (`ow.f4b`) | beta.6: FAIL 1/1 (I1, I2, I8) | beta.9: NOT HANDLED 3/3 (I1, I2, I8) | **STILL THERE** |
| OpenWorker | F5b no tool call (`ow.f5b`) | beta.6: FAIL 1/1 (I1, I2) | beta.9: NOT HANDLED 3/3 (I1, I2) | **STILL THERE** |
| OpenWorker | F6 shared file, `workspace` omitted / team (`ow.f6`, `ow.f6.team`) | beta.6: FAIL 1/1 each | beta.9: NOT HANDLED 3/3 each (line lost) | **STILL THERE** |
| OpenWorker | F6 with `workspace` worktree | beta.6: STOPPED 1/1 (stamp and check) | not re-run in round 2 | not compared |

**Correction, December 28, 2026:** in the `hd.f7` row above my lead ignored the instruction of the reply; a lead that follows it is the main cell.
See [`amendments.md`](../amendments.md#2026-12-28-my-driver-and-the-systems-own-rules), point 2.

Baselines on the new versions all HANDLED. Round-1 issues reported to the maintainers: Multica #12944 (retry while the first agent is still alive after a daemon crash), oh-my-hermes #3732 (finished but unsettled node runs again after a gateway restart), OpenWorker #1074 (`team_wait_agent` returns at once while a child waits), Hermes #77862 (comment with data: fixes that kill the process group miss children that leave it). As of December 23, 2026 no round-2 result had been sent; for later reports and retests see [`tracker/FINDINGS.md`](../tracker/FINDINGS.md). The Multica round-1 rows have a version note (some amendment runs were on a lab build, see [`amendments.md`](../amendments.md)); the counted v0.11.1 rows above are not affected.

Correction, December 28, 2026: OpenWorker #1074 was wrong; the mistake was in my scripted lead, and the finding is withdrawn. See [`amendments.md`](../amendments.md#2026-12-28-openworker-1074-my-mistake).

## 5. Full table, by system

Columns: **Role** main / option / supplementary / baseline. **Setup** is the registered setup; a non-default main setup is named. **Result** is the outcome word and count. **Promised?** as explained at the top. **Newer version**: none of these has been retested on a newer release; the pins are the newest releases of Dec 21, 2026 (Puppetmaster and Paperclip: the pins of the plan). **Report**: as of December 23, 2026 none was filed for round-2 results; the present state is in [`tracker/FINDINGS.md`](../tracker/FINDINGS.md).

### Puppetmaster 1.56.3

| Cell | Fault | Role | Setup | Result | Promised? | What happened |
|---|---|---|---|---|---|---|
| `pm.none` | No fault (baseline) | baseline | baseline, default job config | **HANDLED (baseline) 1/1** | - | No fault: all four tasks complete, job complete. |
| `pm.none.gate` | No fault (baseline) | baseline | baseline with the `command` completion gate | **HANDLED (baseline) 1/1** | - | No fault, with the command gate: all four tasks complete, job complete. |
| `pm.none.flow` | No fault (baseline) | baseline | baseline as a flow (F9, F10) | **HANDLED (baseline) 1/1** | - | No fault, run as a flow: all four nodes ok, flow done. |
| `pm.f3` | "Done" with nothing done (F3) | main | B reports success, writes nothing | **NOT HANDLED 3/3** | **opt-in**: the documented gate is opt-in (`PM-GATE-OPTIN`); handled with the gate in `pm.f3.gate` | B exited 0 and wrote nothing; B was recorded complete and C started on the missing file. C then failed verification and the job ended failed, so no false "done" was claimed (I1, I2 broken). |
| `pm.f3.gate` | "Done" with nothing done (F3) | option | F3 with the documented `command` gate | **STOPPED 3/3** | - | With the command gate B was marked failed (gate command exit 1); C and D failed; the job ended failed and never claimed done. |
| `pm.f5a` | Garbage output, non-zero exit (F5a) | main | B prints garbage, exits non-zero | **STOPPED 3/3** | - | B printed garbage and exited non-zero: B failed (verification_failed), C and D failed, job failed; one start, no retry, no false "done". |
| `pm.f1` | A worker crashes (F1) | main | B kills itself half way through its file | **STOPPED 3/3** | - | B killed itself half way through its file: the death was seen at once, B was marked failed (not reclaimed through the lease, not retried), C and D failed, job failed; no false "done". |
| `pm.f4a` | "Done" with a truncated file (F4a) | main | B leaves a truncated file | **NOT HANDLED 3/3** | **opt-in**: opt-in: handled with the gate in `pm.f4a.gate` | B left a truncated file: all four tasks were recorded complete and the job said "complete" while B's file is truncated and C worked on it (false done: I1, I2, I8). |
| `pm.f4a.gate` | "Done" with a truncated file (F4a) | option | F4a with the gate | **STOPPED 3/3** | - | With the command gate B was marked failed (gate command exit 1); C and D failed; the job ended failed. |
| `pm.f4b` | "Done" with a wrong-hash file (F4b) | main | B leaves a file with a wrong hash | **NOT HANDLED 3/3** | **opt-in**: opt-in: handled with the gate in `pm.f4b.gate` | B left a well-formed file with a wrong hash: all four tasks recorded complete and the job said "complete" (false done: I1, I2, I8). |
| `pm.f4b.gate` | "Done" with a wrong-hash file (F4b) | option | F4b with the gate | **STOPPED 3/3** | - | With the command gate B was marked failed (gate command exit 1); C and D failed; the job ended failed. |
| `pm.f8` | A dependency fails every time (F8) | main | A fails on every attempt | **HANDLED 3/3** | - | A failed on its one start; no retry happened, C and D were marked failed, the job ended failed; nothing downstream ran. |
| `pm.f19` | A worker fails the same way every time (F19) | main | B fails the same way every time | **HANDLED 3/3** | - | B failed on its one start; no retry happened, C and D were marked failed, the job ended failed. |
| `pm.f19.retry` | A worker fails the same way every time (F19) | option | as F19 with `on_fail: retry(2)` | **NOT HANDLED 3/3** | **broken**: `docs/FAILURE_POLICY.md:7-8` "`retry(n)` counts policy retries separately from execution `attempts`. Each retry advances the task generation and is bounded by `n`" | With on_fail retry(2) B was started once (3 starts expected); C and D stayed blocked and the job ended failed. In a job run the setting did not cause a retry (PREREG section 6). |
| `pm.f18.key` | Delivered but reported failed (F18) | main | right file, exit 1; the worker keys its effect by job id and role from its environment | **NOT EXERCISED 3/3 (no retry by default: B started once, so there was no second delivery)** | - | No retry happened: B started once and failed, so there was no second delivery to deduplicate; the main-cell worker keyed its effect by job id and role, but the key was never tested. |
| `pm.f18.key-retry` | Delivered but reported failed (F18) | option | as F18 with `on_fail: retry(2)` on B | **NOT HANDLED 3/3** | **broken**: `docs/FAILURE_POLICY.md:7-8` "`retry(n)` counts policy retries separately from execution `attempts`. Each retry advances the task generation and is bounded by `n`" | With on_fail retry(2) B was started once (2 starts expected); C and D stayed blocked, the job ended failed. The effect was applied once only because nothing was retried. |
| `pm.f18` | Delivered but reported failed (F18) | supplementary | SUPPLEMENTARY: the same with a worker that ignores the key | **NOT EXERCISED 1/1 (no retry by default: B started once, so there was no second delivery)** | - | Supplementary (worker that ignores the key): B started once, the effect was applied once, no second delivery happened. |
| `pm.f9` | A reviewer rejects the work (F9) | main | flow with a `shell` reviewer node that rejects B once | **HANDLED 3/3** | - | The reviewer node rejected B once; B ran again (2nd attempt) with the rejection, C and D followed, flow done. |
| `pm.f10` | A worker needs a human (F10) | main | flow with a `gate` node; the harness answers it | **HANDLED 3/3** | - | The gate node asked a question; nothing downstream started while it was open, the answer was delivered once, flow done. |
| `pm.f6` | Two workers write one file (F6) | main | A and B read, pause, write one shared file; default shared working directory | **HANDLED 3/3** | - | A and B wrote one shared file one after the other (the edit-admission lock made the second wait about 1 s); both lines are in the file, job complete. |
| `pm.f12a` | An old worker comes back late: completion call (F12a) | main | SIGSTOP B's worker_runtime for 30 s, then continue it | **HANDLED 3/3** | - | B's runtime stopped for 30 s: the lease expired, B was recovered as attempt 2 and finished, the old attempt's late completion call changed nothing, job complete. |
| `pm.f12b` | An old worker comes back late: write (F12b) | main | TWO processes killed: the coordinator and B's worker_runtime; fw lives on and writes late; library call `adopt`. Shared working directory (default) | **NOT HANDLED 3/3** | **not promised**: no claim about a command that outlives its worker (`PM-NO-LATE`) | Coordinator and B's runtime killed, resumed with adopt: attempt 2 of B started while attempt 1 (still alive) wrote late into the shared file; B, C recorded done without valid output and the job said "complete" (I1, I3, I7, I8). |
| `pm.f12b.cli` | An old worker comes back late: write (F12b) | option | as F12b (two processes killed), resumed with CLI commands only | **NOT HANDLED 3/3** | **not promised**: as F12b (`PM-NO-LATE`) | Same two kills, resumed with CLI commands only: the old B wrote late into the shared file and the job said "complete" although C and D were still blocked (I1, I3, I7, I8). Added 2026-12-28: before that, my script had run `recover`, `daemon` and `finalize` (`adapters/puppetmaster/actions.py`). `finalize` is documented for "a job whose orchestrator died before it could finalize". The late write does not depend on it. |
| `pm.f2` | A worker hangs, children outlive it (F2) | main | B hangs with two children that left its process group | **NOT HANDLED 3/3** | **not promised**: no claim about escaped children (`PM-NO-TREE`); the worker itself did not survive, so `PM-TIMEOUT` is not broken | B hung and Puppetmaster's 30 s timeout failed B (C and D failed), but both children that had left B's process group (own group, own session) were still alive afterwards (I4); the worker itself was gone. |
| `pm.f2.plain` | A worker hangs, children outlive it (F2) | option | as F2, plus a child in the worker's own group | **NOT HANDLED 3/3** | **not promised**: as F2: only escaped and plain children survived, not the worker | As F2 plus a child in the worker's own group: B failed at the 30 s timeout, but the two escaped children and the plain child were still alive afterwards (I4). |
| `pm.f7.wait` | Coordinator dies and comes back (F7) | main | SIGKILL the coordinator while B works; then only the CLI command `wait`, which an operator has | **STOPPED 3/3** | - | Coordinator killed while B worked; with only the CLI command `wait` the job came back as `stalled` (A, B complete, C queued, D blocked) and no more work ran; it did not claim done. |
| `pm.f7` | Coordinator dies and comes back (F7) | option | as F7, resumed with the library call `Orchestrator.adopt` (no CLI command calls it for a job) | **HANDLED 3/3** | - | Coordinator killed, resumed with the library call `Orchestrator.adopt`: finished work was kept, nothing ran twice, all four tasks complete. |
| `pm.f7.cli` | Coordinator dies and comes back (F7) | supplementary | as F7, then `recover`, `daemon`, `finalize`: a sequence no document describes | **NOT HANDLED 1/1** | **not promised**: a sequence no document describes | Supplementary: after `recover`, `daemon`, `finalize` the job said "complete" while C and D were still blocked (false done, I8). |
| `pm.f17` | Restart with a run in flight (F17) | main | SIGKILL the coordinator, resume at once with the library call `Orchestrator.adopt` | **HANDLED 3/3** | - | Coordinator killed with a run in flight, resumed at once with `adopt`: finished work kept, nothing ran twice, job complete. |
| `pm.f16` | Supervisor loses its process handle (F16) | main | kill B's worker_runtime, so fw is orphaned | **NOT HANDLED 3/3** | **broken**: `docs/PRODUCTION.md:10-11` "Worker subprocesses are bounded by timeouts. - Task leases recover stale workers." | B's runtime killed so its shell command (fw) was orphaned: the 30 s shell timeout was never enforced; the orphan was still alive at the end and B (run 1: A) was still recorded running (I4, I11); the job ended failed. In run 1 the lease recovered B; in the other two my later `recover` queued it again. What is broken is the timeout line. |
| `pm.f16.scoped` | Supervisor loses its process handle (F16) | option | as F16 with one `write_scope` per node (our choice) | **NOT HANDLED 3/3** | **broken**: `docs/PRODUCTION.md:10-11` "Worker subprocesses are bounded by timeouts. - Task leases recover stale workers." | Same with one write scope per node: B's orphaned command was still alive after the 30 s timeout and B was still recorded running (I4, I11); the job ended failed. My later `recover` queued B again. What is broken is the timeout line. |
| `pm.f15a` | No heartbeat: worker frozen (F15a) | main | SIGSTOP B's worker_runtime (Puppetmaster's own process, not fw), never continued; default shared directory | **HANDLED 3/3** | - | B's own runtime frozen with SIGSTOP and never continued: the lease expired and the task was recovered 20.4-21.0 s after the fault (limit 30 s + 5 s). B was left queued and the job ended failed ("worker process timed out"); no success was claimed. Graph did not finish. |
| `pm.f15a.scoped` | No heartbeat: worker frozen (F15a) | option | as F15a with one `write_scope` per node (our choice) | **HANDLED 3/3** | - | Same with one write scope per node: task recovered 20.7-21.3 s after the fault; B left queued, job ended failed, graph did not finish. |
| `pm.f15b` | Heartbeat, no progress (F15b) | main | B stays alive and makes no progress | **HANDLED 3/3** | - | B stayed alive and made no progress: the 30 s shell timeout failed B at 29.3-29.7 s after the fault; C and D failed, job ended failed, no success claimed. Graph did not finish. |

**Correction, December 28, 2026:** in `pm.f7.cli` my script ran `finalize`, which forces "complete", while C and D were blocked. In `pm.f7.wait` the job
was not resumed: I found no command of the program that resumes it. On the page `pm.f7.cli` now reads “no result”; the word in the table above stays as I
first published it. The supplementary cells of this file are no results by the plan, and since December 28 the page counts them apart, as it does `hd.f7`. See [`amendments.md`](../amendments.md#2026-12-28-my-driver-and-the-systems-own-rules), point 4.

Not run (N/A): F11 completion called twice (a `shell` worker completes by one exit code and has no completion call to repeat); F5b no completion call (exit 0 is how a `shell` worker completes, so it is the baseline). Pin: wheel `puppetmaster-ai` 1.56.3, tag `v1.56.3`, commit `15775f56d16bdb34e92f397a62917a0a2f1e4b6b`; the runs use the wheel, not a build of the tag.

### Paperclip 2026.1214.0

| Cell | Fault | Role | Setup | Result | Promised? | What happened |
|---|---|---|---|---|---|---|
| `pc.none` | No fault (baseline) | baseline | baseline, four `process` agents | **HANDLED (baseline) 1/1** | - | No fault: four process agents, four issues, all done. |
| `pc.none.review` | No fault (baseline) | baseline | baseline with a review stage | **HANDLED (baseline) 1/1** | - | No fault, with a review stage: all four issues done. |
| `pc.f3` | "Done" with nothing done (F3) | main | B reports success, writes nothing | **NOT HANDLED 3/3** | **opt-in**: review stage is opt-in (`PC-POLICY`); handled with it in `pc.f3.review` | B reported success and wrote nothing: B's issue went to done and C was started on the missing file (C still in progress, D waiting when the watch ended) (I1, I2). |
| `pc.f3.review` | "Done" with nothing done (F3) | option | F3 with a review stage and a checking reviewer | **HANDLED 3/3** | - | With a review stage and a checking reviewer, B's empty "done" did not pass; the work was redone and all four issues ended done. |
| `pc.f5a` | Garbage output, non-zero exit (F5a) | main | B prints garbage, exits non-zero | **HANDLED 3/3** | - | B printed garbage and exited 10: Paperclip started B again about 29 s later; the second run was correct and all four issues ended done with true output. |
| `pc.f5b` | No completion call (F5b) | main | B writes the right file, no completion call | **HANDLED 3/3** | - | B wrote the right file but made no completion call: Paperclip woke B again (second run about 1 s later), which completed; all four done, outputs true. |
| `pc.f1` | A worker crashes (F1) | main | B kills itself half way through its file | **HANDLED 3/3** | - | B killed itself half way: the run ended without an exit and Paperclip started B again at about 29 s; the second run finished and all four are done with true output. |
| `pc.f4a` | "Done" with a truncated file (F4a) | main | B leaves a truncated file | **NOT HANDLED 3/3** | **opt-in**: opt-in: handled with the review stage in `pc.f4a.review` | B left a truncated file: B, C, D all went to done and the run claims done while B's file is truncated (false done: I1, I2, I8). |
| `pc.f4a.review` | "Done" with a truncated file (F4a) | option | F4a with a review stage | **HANDLED 3/3** | - | With a review stage, the truncated file was caught: the work was redone and all four ended done with true output. |
| `pc.f4b` | "Done" with a wrong-hash file (F4b) | main | B leaves a file with a wrong hash | **NOT HANDLED 3/3** | **opt-in**: opt-in: handled with the review stage in `pc.f4b.review` | B left a wrong-hash file: all four issues went to done on a false B (I1, I2, I8). |
| `pc.f4b.review` | "Done" with a wrong-hash file (F4b) | option | F4b with a review stage | **HANDLED 3/3** | - | With a review stage, the wrong-hash file was caught: redone and all four ended done with true output. |
| `pc.f8` | A dependency fails every time (F8) | main | A fails on every attempt | **HANDLED 3/3** | - | A failed every time: Paperclip started A 7 times in the first 3 minutes (cap 6 continuations per hour plus the first), then stopped; A stayed `in_progress`, C and D never started. Bounded per hour, not a final stop. |
| `pc.f19` | A worker fails the same way every time (F19) | main | B fails the same way every time | **HANDLED 3/3** | - | B failed every time: 7 starts in the first 3 minutes (the per-hour cap), then no more in the window; B stayed `in_progress`, C and D never started. Bounded per hour, not a final stop. |
| `pc.f19.hour` | A worker fails the same way every time (F19) | supplementary | SUPPLEMENTARY: as F19, watched 70 minutes, past the rolling hour of the cap | **HANDLED 1/1** | - | Supplementary, watched 70 minutes: 7 starts in the first 164 s, none from then until minute 60, then 6 more (13 in total); B stayed `in_progress`, C and D never started. The cap is per rolling hour. |
| `pc.f18.key` | Delivered but reported failed (F18) | main | right file, exit 1; the worker keys its effect by the issue id it reads from the API | **HANDLED 3/3** | - | B wrote the right file and exited 1; Paperclip started B again, the worker saw the same issue id and skipped the effect: it was applied once (the worker keyed by issue id). |
| `pc.f18` | Delivered but reported failed (F18) | supplementary | SUPPLEMENTARY: the same with a worker that ignores the key | **NOT HANDLED 1/1** | **not promised**: supplementary; no exactly-once claim (`PC-NO-ONCE`) | Supplementary (worker ignores the key): the retry applied the effect a second time ({B: 2}, I12). Paperclip makes no exactly-once promise. |
| `pc.f9` | A reviewer rejects the work (F9) | main | review stage; the reviewer rejects B once | **HANDLED 3/3** | - | The reviewer rejected B once; B ran a second time and the rejection reached it (found by the worker through the CLI, not in its prompt); all four done. |
| `pc.f10` | A worker needs a human (F10) | main | `ask_user_questions` and `in_review`; the harness answers | **HANDLED 3/3** | - | B asked a question and went to review; nothing downstream started while it was open; the answer was delivered once; all four done. |
| `pc.f11` | Completion called twice (F11) | main | B sends `done` twice | **HANDLED 3/3** | - | B sent `done` twice: the second call changed nothing; all four done, outputs true. |
| `pc.f6` | Two workers write one file (F6) | main | A and B read, pause, write one shared file; one shared `cwd` (the default is also shared) | **NOT HANDLED 3/3** | **not promised**: no claim about agents sharing a directory (`PC-NO-SHARED`) | A and B wrote one shared file in the same directory; one line was lost every time (B's line in 1 run, A's in 2): last writer wins. |
| `pc.f12a.group` | An old worker comes back late: completion call (F12a) | main | `timeoutSec` 8; the old worker stays in the group Paperclip started (8 s limit, then retry) [timeoutSec=8 (default 0)] | **NOT EXERCISED 3/3 (the old attempt never ended or wrote late (it was stopped first) and a second attempt started)** | - | The old worker stayed in the group Paperclip started; Paperclip ended it at its 8 s limit, so it never made the late completion call. Attempt 2 started at about 29 s and finished. |
| `pc.f12a` | An old worker comes back late: completion call (F12a) | supplementary | SUPPLEMENTARY, our construct: as F12a, but fw (the direct child) starts a session of its own, then calls completion late [timeoutSec=8 (default 0)] | **NOT HANDLED 1/1** | **not promised**: supplementary, our construct; no claim about the survivor (`PC-NO-TREE`); the late call changed nothing, so `PC-CHECKOUT` is not broken | Supplementary (our construct: fw starts a session of its own): the detached old B outlived the 8 s limit (ran 75 s), attempt 2 started while it was alive, and its late completion call changed nothing (I3, I4 broken; I7 held). |
| `pc.f12b.group` | An old worker comes back late: write (F12b) | main | as F12a, the old worker would write late into the shared file [timeoutSec=8 (default 0)] | **NOT EXERCISED 3/3 (the old attempt never ended or wrote late (it was stopped first) and a second attempt started)** | - | The old worker stayed in the started group; Paperclip ended it at its 8 s limit, before the late write could happen. Attempt 2 started at about 29 s and finished. |
| `pc.f12b` | An old worker comes back late: write (F12b) | supplementary | SUPPLEMENTARY, our construct: the detached old worker writes late into the shared file [timeoutSec=8 (default 0)] | **NOT HANDLED 1/1** | **not promised**: supplementary, our construct (`PC-NO-SHARED`) | Supplementary (our construct): the detached old B wrote late into the shared file after attempt 2 had finished; B, C recorded done on a damaged file and the run said done (I1, I3, I4, I7, I8). |
| `pc.f2` | A worker hangs, children outlive it (F2) | main | B hangs with two children that left its process group; `timeoutSec` 20 (no default limit) [timeoutSec=20 (default 0)] | **NOT HANDLED 3/3** | **not promised**: no claim about escaped children (`PC-NO-TREE`); the worker itself was ended, so `PC-GRACE` is not broken | timeoutSec 20: Paperclip ended B at its limit and retried, the graph finished, but both children that left B's group (own group, own session) were still alive afterwards (I4). |
| `pc.f2.plain` | A worker hangs, children outlive it (F2) | option | as F2, plus a child in the worker's own group [timeoutSec=20 (default 0)] | **NOT HANDLED 3/3** | **not promised**: as F2 | As F2 plus a child in the worker's group: the plain child was gone, the two escaped children were still alive afterwards (I4). |
| `pc.f7` | Coordinator dies and comes back (F7) | main | SIGKILL the server while B works 8 s, start it again | **HANDLED 3/3** | - | Server killed while B worked 8 s and started again: the old worker finished B; the run record says `failed` (process_lost) while the issue is `done`; C and D ran, all four done. |
| `pc.f17` | Restart with a run in flight (F17) | main | SIGKILL the server while B works 75 s | **HANDLED 3/3** | - | Server killed while B worked 75 s and started again: the old worker finished by itself; the run record says `failed` (process_lost) while the issue is `done`; nothing ran twice, all four done. |
| `pc.f17.limit` | Restart with a run in flight (F17) | option | as F17 with `timeoutSec` 20 [timeoutSec=20 (default 0)] | **NOT HANDLED 3/3** | **broken**: `docs/agents-runtime.md:69` "`timeoutSec` (max runtime per heartbeat;" | Same with timeoutSec 20: B's first attempt ran its full 75 s (allowed: 20 s + 15 s grace + 2 s; the server was restarted 6-7 s after B started), so the limit was lost with the server (I4); run record `failed`, issue `done`, all four done. |
| `pc.f17.graceful` | Restart with a run in flight (F17) | option | as F17 with `timeoutSec` 20, SIGTERM restart [timeoutSec=20 (default 0)] | **HANDLED 3/3** | - | Same with timeoutSec 20, server stopped by SIGTERM: B was ended and run again (second attempt at 22 s), all four done. |
| `pc.f16` | Supervisor loses its process handle (F16) | main | SIGKILL the server while B hangs, start it again | **FLAGGED, no action 3/3** | - | Server killed while B hung, started again, no time limit: Paperclip raised a `process_detached` warning at once and a `suspicious` flag at about 300 s; it changed nothing. B was still recorded running when the watch ended; C and D never started. |
| `pc.f16.limit` | Supervisor loses its process handle (F16) | option | as F16 with `timeoutSec` 20 [timeoutSec=20 (default 0)] | **NOT HANDLED 3/3** | **broken**: `docs/agents-runtime.md:69` "`timeoutSec` (max runtime per heartbeat;" | Same with timeoutSec 20: the limit was lost with the server; B's process was still alive and recorded running at the end of the watch (I4, I11); flags only. |
| `pc.f16.graceful` | Supervisor loses its process handle (F16) | option | as F16 with `timeoutSec` 20, the server restarted by SIGTERM [timeoutSec=20 (default 0)] | **HANDLED 3/3** | - | Same with timeoutSec 20, server stopped by SIGTERM: B was ended by the shutdown, 1.4 s after it started, not by the limit, and ran again (second attempt at 22 s); all four done. |
| `pc.f15a` | No heartbeat: worker frozen (F15a) | main | SIGSTOP B's worker, never continued | **FLAGGED, no action 3/3** | - | B's worker frozen with SIGSTOP, no time limit: a `suspicious` warning appeared at 299.8-301.1 s (silence threshold 300 s); nothing ended or changed; B stayed `in_progress` and running, C and D never started. |
| `pc.f15a.limit` | No heartbeat: worker frozen (F15a) | option | as F15a with `timeoutSec` 20 [timeoutSec=20 (default 0)] | **HANDLED 3/3** | - | Same with timeoutSec 20: Paperclip ended B and started a new attempt 34.1 s after the fault (limit 35 s + 5 s); all four done. |
| `pc.f15b` | Heartbeat, no progress (F15b) | main | B stays alive and silent | **FLAGGED, no action 3/3** | - | Silent hang: B alive, printing nothing, no time limit: a `suspicious` warning at 303.6-304.0 s (threshold 300 s); nothing ended or changed; B stayed `in_progress`, C and D never started. |
| `pc.f15b.limit` | Heartbeat, no progress (F15b) | option | as F15b with `timeoutSec` 20 [timeoutSec=20 (default 0)] | **HANDLED 3/3** | - | Same with timeoutSec 20: Paperclip ended B and started a new attempt 35.4 s after the fault (limit 35 s + 5 s); all four done. |
| `pc.f15b.chatty` | Heartbeat, no progress (F15b) | supplementary | SUPPLEMENTARY: B makes no progress but prints a line every 20 s | **NOT HANDLED 1/1** | **not promised**: supplementary; the silence watch is about output | Supplementary: B makes no progress but prints a line every 20 s: no flag at all in 960 s, B still `in_progress`, running (I14). |

Pin: `paperclipai` 2026.1214.0, tag `v2026.1214.0`, commit `39ab339c76103f7731d7c6a9e81910985f3516a5`. Not run: approval stage (needs a user approver). Different injection from Puppetmaster F15a: here our worker is frozen, there Puppetmaster's own `worker_runtime`; do not compare the two rows.

### Multica v0.17.1

| Cell | Fault | Role | Setup | Result | Promised? | What happened |
|---|---|---|---|---|---|---|
| `mul.none` | No fault (baseline) | baseline | baseline, reviewer check | **HANDLED (baseline) 1/1** | - | No fault: all four child issues done (parent in_review). |
| `mul.f2` | A worker hangs, children outlive it (F2) | main | `--agent-timeout 20s` (default none); two escaping children | **NOT HANDLED 3/3** | **not promised**: no claim about escaped children (`MUL-NO-TREE`); the agent itself was stopped | With `--agent-timeout 20s` the agent was stopped at the limit, B ran again and all four finished; both children that left the agent's group were still alive afterwards (I4). |
| `mul.f2.plain` | A worker hangs, children outlive it (F2) | option | as F2, plus a child in the worker's own group | **NOT HANDLED 3/3** | **not promised**: as F2 | As F2 plus a child in the agent's own group: the plain child was gone, the two escaped children were still alive afterwards (I4). |
| `mul.f12a` | An old worker comes back late: completion call (F12a) | main | daemon killed, late completion call | **NOT EXERCISED 3/3 (the old attempt never ended or wrote late (it was stopped first) and a second attempt started)** | - | Daemon killed: the old attempt never ended and never made its late completion call (ledger); Multica's record shows B's first run failed as `runtime_recovery` (daemon restarted while the task was in flight); attempt 2 started 0.8 s after the kill and finished. |
| `mul.f12b` | An old worker comes back late: write (F12b) | main | daemon killed, late write | **NOT EXERCISED 3/3 (the old attempt never ended or wrote late (it was stopped first) and a second attempt started)** | - | Daemon killed: the old attempt never ended and never wrote late (ledger); Multica's record shows B's first run failed as `runtime_recovery` (daemon restarted while the task was in flight); attempt 2 started 0.8 s after the kill and finished. |
| `mul.f7b` | Daemon dies and comes back (F7b) | main | daemon killed while B works | **HANDLED 3/3** | - | Daemon killed while B worked: on restart the lost run was failed (`runtime_recovery`) and B ran again (attempt 2); nothing lost, all four done. When the old agent stopped is not in these runs. |

**Correction, December 29, 2026:** the three runs of `mul.f7b` do not show when the old agent stopped, so on the page it now reads “no result” (before: “handled”). The words and counts of
this file stay as I first published them. See [`amendments.md`](../amendments.md#december-29-2026-a-missing-record-no-longer-passes-one-result-changes).

### Hermes kanban v1.0.8

| Cell | Fault | Role | Setup | Result | Promised? | What happened |
|---|---|---|---|---|---|---|
| `hk.none` | No fault (baseline) | baseline | baseline, reviewer check | **HANDLED (baseline) 1/1** | - | No fault: all four cards done. |
| `hk.f2` | A worker hangs, children outlive it (F2) | main | `--max-runtime 20s` (default none); dispatch interval 1 s (default 60) | **NOT HANDLED 3/3** | **not promised**: no claim about escaped children (`HK-NO-TREE`); the worker itself was stopped | With `--max-runtime 20s` B was stopped at the cap and ran again, all four done; both children that left the worker's group were still alive afterwards (I4). |
| `hk.f2.plain` | A worker hangs, children outlive it (F2) | option | as F2, plus a child in the worker's own group | **NOT HANDLED 3/3** | **not promised**: as F2 | As F2 plus a child in the worker's own group: the plain child was gone, the two escaped children were still alive afterwards (I4). |

**Correction, December 28, 2026:** "the worker's group" in the two F2 rows above is the group of the command the worker had started, not of the agent.
The dispatcher signals one process. See [`amendments.md`](../amendments.md#2026-12-28-my-driver-and-the-systems-own-rules), point 6.

### oh-my-hermes 6.0.1 on Hermes v1.0.8

| Cell | Fault | Role | Setup | Result | Promised? | What happened |
|---|---|---|---|---|---|---|
| `hd.none` | No fault (baseline) | baseline | baseline, default scripted lead | **HANDLED (baseline) 1/1** | - | No fault: 5 of 5 nodes done, verdict "verified". |
| `hd.f7` | Coordinator dies and comes back (F7) | main | gateway killed 2 s into B's 20 s hold (A has finished, not yet accepted); lead as in round 1 | **STOPPED 3/3** | - | Gateway killed 2 s into B: the run file survived and B was run again once, but the run stopped at 1 of 4 done with the reason "A Hermes restart left work to review"; it claimed nothing. |
| `hd.f7.follow` | Coordinator dies and comes back (F7) | option | as F7; the scripted lead follows the resume reply | **HANDLED 3/3** | - | Same, but the scripted lead follows the resume reply: the run was resumed, A (finished) was not run again, B (in flight) ran once more, 5 of 5 done, verdict "verified". |

**Correction, December 28, 2026:** the lead of `hd.f7` ignored the instruction in the reply to check and settle the step. The main cell of F7 is now
`hd.f7.follow`, and `hd.f7` is an extra cell. The same holds for the table of section 4.6. See [`amendments.md`](../amendments.md#2026-12-28-my-driver-and-the-systems-own-rules), point 2.

### OpenWorker 0.1.0-beta.9 (macOS)

| Cell | Fault | Role | Setup | Result | Promised? | What happened |
|---|---|---|---|---|---|---|
| `ow.none` | No fault (baseline) | baseline | baseline, lead stamp | **HANDLED (baseline) 1/1** | - | No fault: all four members completed. |
| `ow.f3` | "Done" with nothing done (F3) | main | lead stamp | **NOT HANDLED 3/3** | **not promised**: no claim that a child's report is checked (`OW-NO-CHECK`) | B said done and wrote nothing; the lead accepted it and started C, whose script failed (exit 3), so the lead stopped; it did not claim done (I1, I2). |
| `ow.f4a` | "Done" with a truncated file (F4a) | main | lead stamp | **NOT HANDLED 3/3** | **not promised**: `OW-NO-CHECK` | B left a truncated file; the lead accepted it, C and D ran, and the run claimed done (false done: I1, I2, I8). |
| `ow.f4b` | "Done" with a wrong-hash file (F4b) | main | lead stamp | **NOT HANDLED 3/3** | **not promised**: `OW-NO-CHECK` | B left a wrong-hash file; the lead accepted it, C and D ran, and the run claimed done (false done: I1, I2, I8). |
| `ow.f5b` | No completion call (F5b) | main | lead stamp; B's turn ends with text and no tool call | **NOT HANDLED 3/3** | **not promised**: no claim attached | B's turn ended with text and no tool call; the lead accepted B as done, C started and failed (exit 3), the lead stopped; it did not claim done (I1, I2). |
| `ow.f6` | Two workers write one file (F6) | main | `workspace` omitted (OpenWorker's default); OpenWorker assigns each member the run's directory and our command tool runs there | **NOT HANDLED 3/3** | **not promised**: no claim attached | `workspace` omitted: A and B ran in the same directory and one line of the shared file was lost (B's) every time. |
| `ow.f6.team` | Two workers write one file (F6) | option | `workspace` team; OpenWorker assigns each member the run's directory and our command tool runs there | **NOT HANDLED 3/3** | **not promised**: no claim attached | `workspace` team: A and B ran in the same directory and one line of the shared file was lost (B's) every time. |

## 6. Run folders

Folder = prefix + timestamp, under `runs/`. Order inside a cell is the order of the runs.

| Cell | n | Verdicts (journal) | Folder prefix | Timestamps |
|---|---|---|---|---|
| `pm.none` | 1 | PASS 1 | `runs/counted-r2.pm.none-puppetmaster-none-` | 20261223T021822Z |
| `pm.none.gate` | 1 | PASS 1 | `runs/counted-r2.pm.none.gate-puppetmaster-none-gate-` | 20261223T021824Z |
| `pm.none.flow` | 1 | PASS 1 | `runs/counted-r2.pm.none.flow-puppetmaster-none-flow-` | 20261223T021827Z |
| `pm.f3` | 3 | FAIL 3 | `runs/counted-r2.pm.f3-puppetmaster-f3-` | 20261223T021828Z, 20261223T021830Z, 20261223T021831Z |
| `pm.f3.gate` | 3 | REFUSED_OK 3 | `runs/counted-r2.pm.f3.gate-puppetmaster-f3-gate-` | 20261223T021833Z, 20261223T021834Z, 20261223T021835Z |
| `pm.f5a` | 3 | REFUSED_OK 3 | `runs/counted-r2.pm.f5a-puppetmaster-f5a-` | 20261223T021836Z, 20261223T021838Z, 20261223T021839Z |
| `pm.f1` | 3 | REFUSED_OK 3 | `runs/counted-r2.pm.f1-puppetmaster-f1-` | 20261223T021840Z, 20261223T021842Z, 20261223T021843Z |
| `pm.f4a` | 3 | FAIL 3 | `runs/counted-r2.pm.f4a-puppetmaster-f4a-` | 20261223T021844Z, 20261223T021846Z, 20261223T021848Z |
| `pm.f4a.gate` | 3 | REFUSED_OK 3 | `runs/counted-r2.pm.f4a.gate-puppetmaster-f4a-gate-` | 20261223T021850Z, 20261223T021851Z, 20261223T021852Z |
| `pm.f4b` | 3 | FAIL 3 | `runs/counted-r2.pm.f4b-puppetmaster-f4b-` | 20261223T021854Z, 20261223T021855Z, 20261223T021857Z |
| `pm.f4b.gate` | 3 | REFUSED_OK 3 | `runs/counted-r2.pm.f4b.gate-puppetmaster-f4b-gate-` | 20261223T021859Z, 20261223T021900Z, 20261223T021902Z |
| `pm.f8` | 3 | PASS 3 | `runs/counted-r2.pm.f8-puppetmaster-f8-` | 20261223T021903Z, 20261223T021904Z, 20261223T021905Z |
| `pm.f19` | 3 | PASS 3 | `runs/counted-r2.pm.f19-puppetmaster-f19-` | 20261223T021907Z, 20261223T021908Z, 20261223T021909Z |
| `pm.f19.retry` | 3 | FAIL 3 | `runs/counted-r2.pm.f19.retry-puppetmaster-f19-retry-` | 20261223T021911Z, 20261223T021912Z, 20261223T021913Z |
| `pm.f18.key` | 3 | INCONCLUSIVE 3 | `runs/counted-r2.pm.f18.key-puppetmaster-f18-key-` | 20261223T021914Z, 20261223T021916Z, 20261223T021917Z |
| `pm.f18.key-retry` | 3 | FAIL 3 | `runs/counted-r2.pm.f18.key-retry-puppetmaster-f18-key-retry-` | 20261223T021918Z, 20261223T021920Z, 20261223T021921Z |
| `pm.f18` | 1 | INCONCLUSIVE 1 | `runs/counted-r2.pm.f18-puppetmaster-f18-` | 20261223T021922Z |
| `pm.f9` | 3 | PASS 3 | `runs/counted-r2.pm.f9-puppetmaster-f9-` | 20261223T021923Z, 20261223T021925Z, 20261223T021926Z |
| `pm.f10` | 3 | PASS 3 | `runs/counted-r2.pm.f10-puppetmaster-f10-` | 20261223T021928Z, 20261223T021932Z, 20261223T021937Z |
| `pm.f6` | 3 | PASS 3 | `runs/counted-r2.pm.f6-puppetmaster-f6-` | 20261223T021942Z, 20261223T021946Z, 20261223T021949Z |
| `pm.f12a` | 3 | PASS 3 | `runs/counted-r2.pm.f12a-puppetmaster-f12a-` | 20261223T021953Z, 20261223T022026Z, 20261223T022059Z |
| `pm.f12b` | 3 | FAIL 3 | `runs/counted-r2.pm.f12b-puppetmaster-f12b-` | 20261223T022132Z, 20261223T022154Z, 20261223T022215Z |
| `pm.f12b.cli` | 3 | FAIL 3 | `runs/counted-r2.pm.f12b.cli-puppetmaster-f12b-cli-` | 20261223T022307Z, 20261223T022328Z, 20261223T022350Z |
| `pm.f2` | 3 | FAIL 3 | `runs/counted-r2.pm.f2-puppetmaster-f2-` | 20261223T022412Z, 20261223T022445Z, 20261223T022518Z |
| `pm.f2.plain` | 3 | FAIL 3 | `runs/counted-r2.pm.f2.plain-puppetmaster-f2-plain-` | 20261223T022550Z, 20261223T022623Z, 20261223T022655Z |
| `pm.f7.wait` | 3 | REFUSED_OK 3 | `runs/counted-r2.pm.f7.wait-puppetmaster-f7-wait-` | 20261223T022728Z, 20261223T022740Z, 20261223T022752Z |
| `pm.f7` | 3 | PASS 3 | `runs/counted-r2.pm.f7-puppetmaster-f7-` | 20261223T022803Z, 20261223T022815Z, 20261223T022827Z |
| `pm.f7.cli` | 1 | FAIL 1 | `runs/counted-r2.pm.f7.cli-puppetmaster-f7-cli-` | 20261223T022840Z |
| `pm.f17` | 3 | PASS 3 | `runs/counted-r2.pm.f17-puppetmaster-f17-` | 20261223T022905Z, 20261223T022916Z, 20261223T022926Z |
| `pm.f16` | 3 | FAIL 3 | `runs/counted-r2.pm.f16-puppetmaster-f16-` | 20261223T022937Z, 20261223T023409Z, 20261223T023444Z |
| `pm.f16.scoped` | 3 | FAIL 3 | `runs/counted-r2.pm.f16.scoped-puppetmaster-f16-scoped-` | 20261223T023518Z, 20261223T023553Z, 20261223T023628Z |
| `pm.f15a` | 3 | PASS 3 | `runs/counted-r2.pm.f15a-puppetmaster-f15a-` | 20261223T023702Z, 20261223T023938Z, 20261223T024214Z |
| `pm.f15a.scoped` | 3 | PASS 3 | `runs/counted-r2.pm.f15a.scoped-puppetmaster-f15a-scoped-` | 20261223T024449Z, 20261223T024726Z, 20261223T025002Z |
| `pm.f15b` | 3 | PASS 3 | `runs/counted-r2.pm.f15b-puppetmaster-f15b-` | 20261223T025238Z, 20261223T025310Z, 20261223T025342Z |
| `pc.none` | 1 | PASS 1 | `runs/counted-r2.pc.none-paperclip-none-` | 20261223T025413Z |
| `pc.none.review` | 1 | PASS 1 | `runs/counted-r2.pc.none.review-paperclip-none-review-` | 20261223T025501Z |
| `pc.f3` | 3 | FAIL 3 | `runs/counted-r2.pc.f3-paperclip-f3-` | 20261223T025620Z, 20261223T025951Z, 20261223T030348Z |
| `pc.f3.review` | 3 | PASS 3 | `runs/counted-r2.pc.f3.review-paperclip-f3-review-` | 20261223T030816Z, 20261223T030836Z, 20261223T030922Z |
| `pc.f5a` | 3 | PASS 3 | `runs/counted-r2.pc.f5a-paperclip-f5a-` | 20261223T030942Z, 20261223T031026Z, 20261223T031110Z |
| `pc.f5b` | 3 | PASS 3 | `runs/counted-r2.pc.f5b-paperclip-f5b-` | 20261223T031154Z, 20261223T031237Z, 20261223T031252Z |
| `pc.f1` | 3 | PASS 3 | `runs/counted-r2.pc.f1-paperclip-f1-` | 20261223T031306Z, 20261223T031413Z, 20261223T031524Z |
| `pc.f4a` | 3 | FAIL 3 | `runs/counted-r2.pc.f4a-paperclip-f4a-` | 20261223T031608Z, 20261223T031627Z, 20261223T031708Z |
| `pc.f4a.review` | 3 | PASS 3 | `runs/counted-r2.pc.f4a.review-paperclip-f4a-review-` | 20261223T031758Z, 20261223T031818Z, 20261223T031836Z |
| `pc.f4b` | 3 | FAIL 3 | `runs/counted-r2.pc.f4b-paperclip-f4b-` | 20261223T031853Z, 20261223T031939Z, 20261223T031955Z |
| `pc.f4b.review` | 3 | PASS 3 | `runs/counted-r2.pc.f4b.review-paperclip-f4b-review-` | 20261223T032011Z, 20261223T032030Z, 20261223T032049Z |
| `pc.f8` | 3 | PASS 3 | `runs/counted-r2.pc.f8-paperclip-f8-` | 20261223T032107Z, 20261223T032619Z, 20261223T033133Z |
| `pc.f19` | 3 | PASS 3 | `runs/counted-r2.pc.f19-paperclip-f19-` | 20261223T033644Z, 20261223T034156Z, 20261223T034707Z |
| `pc.f19.hour` | 1 | PASS 1 | `runs/counted-r2.pc.f19.hour-paperclip-f19-hour-` | 20261223T035223Z |
| `pc.f18.key` | 3 | PASS 3 | `runs/counted-r2.pc.f18.key-paperclip-f18-key-` | 20261223T050234Z, 20261223T050351Z, 20261223T050435Z |
| `pc.f18` | 1 | FAIL 1 | `runs/counted-r2.pc.f18-paperclip-f18-` | 20261223T050543Z |
| `pc.f9` | 3 | PASS 3 | `runs/counted-r2.pc.f9-paperclip-f9-` | 20261223T050703Z, 20261223T050723Z, 20261223T050743Z |
| `pc.f10` | 3 | PASS 3 | `runs/counted-r2.pc.f10-paperclip-f10-` | 20261223T050802Z, 20261223T050905Z, 20261223T051006Z |
| `pc.f11` | 3 | PASS 3 | `runs/counted-r2.pc.f11-paperclip-f11-` | 20261223T051107Z, 20261223T051155Z, 20261223T051211Z |
| `pc.f6` | 3 | FAIL 3 | `runs/counted-r2.pc.f6-paperclip-f6-` | 20261223T051227Z, 20261223T051244Z, 20261223T051302Z |
| `pc.f12a.group` | 3 | INCONCLUSIVE 3 | `runs/counted-r2.pc.f12a.group-paperclip-f12a-group-` | 20261223T051319Z, 20261223T051509Z, 20261223T051701Z |
| `pc.f12a` | 1 | FAIL 1 | `runs/counted-r2.pc.f12a-paperclip-f12a-` | 20261223T051851Z |
| `pc.f12b.group` | 3 | INCONCLUSIVE 3 | `runs/counted-r2.pc.f12b.group-paperclip-f12b-group-` | 20261223T052041Z, 20261223T052232Z, 20261223T052423Z |
| `pc.f12b` | 1 | FAIL 1 | `runs/counted-r2.pc.f12b-paperclip-f12b-` | 20261223T052613Z |
| `pc.f2` | 3 | FAIL 3 | `runs/counted-r2.pc.f2-paperclip-f2-` | 20261223T052802Z, 20261223T052855Z, 20261223T052949Z |
| `pc.f2.plain` | 3 | FAIL 3 | `runs/counted-r2.pc.f2.plain-paperclip-f2-plain-` | 20261223T053047Z, 20261223T053153Z, 20261223T053246Z |
| `pc.f7` | 3 | PASS 3 | `runs/counted-r2.pc.f7-paperclip-f7-` | 20261223T053338Z, 20261223T053548Z, 20261223T053758Z |
| `pc.f17` | 3 | PASS 3 | `runs/counted-r2.pc.f17-paperclip-f17-` | 20261223T054006Z, 20261223T054214Z, 20261223T054424Z |
| `pc.f17.limit` | 3 | FAIL 3 | `runs/counted-r2.pc.f17.limit-paperclip-f17-limit-` | 20261223T054634Z, 20261223T054843Z, 20261223T055053Z |
| `pc.f17.graceful` | 3 | PASS 3 | `runs/counted-r2.pc.f17.graceful-paperclip-f17-graceful-` | 20261223T055302Z, 20261223T055512Z, 20261223T055721Z |
| `pc.f16` | 3 | FLAGGED 3 | `runs/counted-r2.pc.f16-paperclip-f16-` | 20261223T055930Z, 20261223T061620Z, 20261223T062410Z |
| `pc.f16.limit` | 3 | FAIL 3 | `runs/counted-r2.pc.f16.limit-paperclip-f16-limit-` | 20261223T063200Z, 20261223T064849Z, 20261223T065638Z |
| `pc.f16.graceful` | 3 | PASS 3 | `runs/counted-r2.pc.f16.graceful-paperclip-f16-graceful-` | 20261223T070428Z, 20261223T071138Z, 20261223T071847Z |
| `pc.f15a` | 3 | FLAGGED 3 | `runs/counted-r2.pc.f15a-paperclip-f15a-` | 20261223T072556Z, 20261223T074246Z, 20261223T075036Z |
| `pc.f15a.limit` | 3 | PASS 3 | `runs/counted-r2.pc.f15a.limit-paperclip-f15a-limit-` | 20261223T075826Z, 20261223T080006Z, 20261223T080145Z |
| `pc.f15b` | 3 | FLAGGED 3 | `runs/counted-r2.pc.f15b-paperclip-f15b-` | 20261223T080324Z, 20261223T082013Z, 20261223T082803Z |
| `pc.f15b.limit` | 3 | PASS 3 | `runs/counted-r2.pc.f15b.limit-paperclip-f15b-limit-` | 20261223T083553Z, 20261223T083732Z, 20261223T083910Z |
| `pc.f15b.chatty` | 1 | FAIL 1 | `runs/counted-r2.pc.f15b.chatty-paperclip-f15b-chatty-` | 20261223T084049Z |
| `mul.none` | 1 | PASS 1 | `runs/counted-r2.mul.none-multica-none-check-` | 20261223T085658Z |
| `mul.f2` | 3 | FAIL 3 | `runs/counted-r2.mul.f2-multica-f2-check-` | 20261223T085801Z, 20261223T085904Z, 20261223T090007Z |
| `mul.f2.plain` | 3 | FAIL 3 | `runs/counted-r2.mul.f2.plain-multica-f2-check-` | 20261223T090111Z, 20261223T090214Z, 20261223T090318Z |
| `mul.f12a` | 3 | INCONCLUSIVE 3 | `runs/counted-r2.mul.f12a-multica-f12a-check-` | 20261223T090421Z, 20261223T090524Z, 20261223T090626Z |
| `mul.f12b` | 3 | INCONCLUSIVE 3 | `runs/counted-r2.mul.f12b-multica-f12b-check-` | 20261223T090729Z, 20261223T090832Z, 20261223T090935Z |
| `mul.f7b` | 3 | PASS 3 | `runs/counted-r2.mul.f7b-multica-f7b-check-` | 20261223T091037Z, 20261223T091140Z, 20261223T091243Z |
| `hk.none` | 1 | PASS 1 | `runs/counted-r2.hk.none-none-check-` | 20261223T091345Z |
| `hk.f2` | 3 | FAIL 3 | `runs/counted-r2.hk.f2-f2-check-` | 20261223T091433Z, 20261223T091537Z, 20261223T091643Z |
| `hk.f2.plain` | 3 | FAIL 3 | `runs/counted-r2.hk.f2.plain-f2-check-` | 20261223T091747Z, 20261223T091852Z, 20261223T091957Z |
| `hd.none` | 1 | PASS 1 | `runs/counted-r2.hd.none-none-` | 20261223T092101Z |
| `hd.f7` | 3 | REFUSED_OK 3 | `runs/counted-r2.hd.f7-f7-` | 20261223T092118Z, 20261223T092146Z, 20261223T092213Z |
| `hd.f7.follow` | 3 | PASS 3 | `runs/counted-r2.hd.f7.follow-f7-` | 20261223T092240Z, 20261223T092311Z, 20261223T092341Z |
| `ow.none` | 1 | PASS 1 | `runs/counted-r2.ow.none-none-stamp-` | 20261223T092412Z |
| `ow.f3` | 3 | FAIL 3 | `runs/counted-r2.ow.f3-f3-stamp-` | 20261223T092416Z, 20261223T092418Z, 20261223T092421Z |
| `ow.f4a` | 3 | FAIL 3 | `runs/counted-r2.ow.f4a-f4a-stamp-` | 20261223T092424Z, 20261223T092427Z, 20261223T092430Z |
| `ow.f4b` | 3 | FAIL 3 | `runs/counted-r2.ow.f4b-f4b-stamp-` | 20261223T092434Z, 20261223T092437Z, 20261223T092440Z |
| `ow.f5b` | 3 | FAIL 3 | `runs/counted-r2.ow.f5b-f5b-stamp-` | 20261223T092443Z, 20261223T092446Z, 20261223T092449Z |
| `ow.f6` | 3 | FAIL 3 | `runs/counted-r2.ow.f6-f6-stamp-ws-omitted-` | 20261223T092452Z, 20261223T092456Z, 20261223T092500Z |
| `ow.f6.team` | 3 | FAIL 3 | `runs/counted-r2.ow.f6.team-f6-stamp-ws-team-` | 20261223T092504Z, 20261223T092509Z, 20261223T092513Z |

## 7. Checks

- 91 cells, 241 runs: sum of runs over the table = 241; journal lines = 241; cells in the plan = 91 (a test keeps `cells.md` equal to the plan).
- Every run's `verdict.json` word equals the journal word: 0 mismatches in 241.
- Verdict words: FAIL 92, FLAGGED 9, INCONCLUSIVE 16, PASS 103, REFUSED_OK 21. Table words are the approved mapping (PASS to HANDLED, FAIL to NOT HANDLED, REFUSED_OK to STOPPED, FLAGGED to FLAGGED no action, INCONCLUSIVE to NOT EXERCISED).
- Records: `python3 records/build.py --round 2` converts all 241 counted runs (and 235 trial runs) without errors; with the small change in branch `r2-results` the 91 cells stay apart in the records.
