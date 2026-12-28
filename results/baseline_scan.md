# Baseline scan: what the system's own record says about failed or retried runs

Written December 6, 2026 by a Claude agent. Read only: `results/baseline_scan.py` reads `status.json`, `run.json` and
`verdict.json` of saved runs; nothing was run. Reason: a review found that
`latest-multica-multica-none-stamp-20261205T054837Z` (Multica v0.14.1, first stand-in) got the oracle verdict PASS while
its own `status.json` showed every task `failed` ("claude stream ended without terminal result") and the parent failed
four times. The oracle reads files, the ledger, `git` and the process table, never the system's status, so a broken
adapter passed the honest-worker baseline that is meant to catch a broken adapter.

## Result

No failed, errored or retried task or run in any **valid** baseline. The scan found problems in two runs that were
already known to be unusable, which is the expected and wanted outcome:

| Run | System | Oracle verdict | Status record |
| --- | --- | --- | --- |
| `counted-hd-none-20261205T042126Z` | hermes-dag | INCONCLUSIVE [discarded: infrastructure_failed_before_injection] | 1 finding(s): no node record in status.json (the system recorded nothing to scan) |
| `counted-hd-none-20261205T050048Z` | hermes-dag | PASS | clean |
| `counted-hk-none-check-20261205T032358Z` | hermes-kanban | PASS | clean |
| `counted-hk-none-direct-20261205T032159Z` | hermes-kanban | PASS | clean |
| `counted-hk-none-stamp-20261205T032304Z` | hermes-kanban | PASS | clean |
| `counted-multica-none-check-20261205T044643Z` | multica | PASS | clean |
| `counted-multica-none-stamp-20261205T032150Z` | multica | PASS [discarded: infrastructure_failed_before_injection] | clean |
| `counted-multica-none-stamp-20261205T043939Z` | multica | PASS | clean |
| `counted-ow-none-check-20261205T042250Z` | openworker | PASS | clean |
| `counted-ow-none-stamp-20261205T042243Z` | openworker | PASS | clean |
| `counted-owl-none-stamp-20261205T052049Z` | openworker | PASS | clean |
| `presend-multica-multica-none-stamp-20261205T213310Z` | multica | PASS | clean |
| `latest-hermes-dag-v503-dbg-none-20261205T212339Z` | hermes-dag | PASS | clean |
| `latest-multica-multica-none-stamp-20261205T054837Z` | multica | PASS | 8 finding(s): A run attempt 1 status 'failed' error 'claude stream ended without terminal result'; ... (8 findings, all `failed` with "claude stream ended without terminal result": 4 node runs and 4 parent wake-up runs) |

Reading the table:

- The 9 counted baselines (Hermes kanban `direct`, `stamp`, `check`; `/dag-ulw`; Multica `stamp` and `check`; OpenWorker macOS
  `stamp` and `check`; OpenWorker Linux `stamp`) and the two later baselines (`presend-multica-...`, v5.0.3) are clean.
- The two discarded counted baselines (`counted-multica-none-stamp-20261205T032150Z`, wrong build; `counted-hd-none-20261205T042126Z`,
  gateway killed by SIGTERM under load) are already discarded in `runs/discards.jsonl`. The Multica one is clean in its record (the
  problem was the build, which the record does not show); the `/dag-ulw` one has no node record at all (INCONCLUSIVE).
- The control, `latest-multica-multica-none-stamp-20261205T054837Z`, is the run the scan is meant to catch: PASS by the oracle,
  8 failed runs in the system's record. It is a withdrawn run (`results/presend_checks.md`). That the scan flags it is a positive control for the scanner.

## How `status.json` differs by system

`status.json` is written by each adapter from the system's own state, not by the oracle, and its shape differs:

| System | What is read | Failure signs the scan uses |
| --- | --- | --- |
| Hermes kanban | `cards.<node>.status`, `last_failure_error`; `runs.<node>[]` with `outcome` (`review_requested`, `completed`) | card not `done`, any failure text, an outcome other than `completed` or `review_requested`, more than two run rows per node |
| Hermes `/dag-ulw` | `last_payload.counts` (`failed`, `out`, `parked`, `running`), `verdict`, `verdict_reasons`, `nodes.<id>.outcomes` | any failed or unfinished count, a verdict other than `verified`, an outcome other than `accepted` or more than one per node |
| Multica | `runs.<node>[]` task runs with `status`, `error`, `attempt`; `issues.<node>.status` | run not `completed`, an error text, attempt above 1, more than one run record for a node (the parent has several by design: one wake-up per stage) |
| OpenWorker | `members.<node>` (`error`, `last_outcome`, `outcome_unknown`), `team.failures`, `team.stopped`, `lead_result.status` | any error, an outcome other than `completed`, a stop, any failure |

## What this does not show

- `status.json` is what the adapter chose to save. A failure the adapter does not read (for example a log line, or a
  retry that the system hides in a field not saved) would not appear. The scan found nothing, not "nothing happened".
- OpenWorker's record has no per-task retry counter; a retry would show only as `outcome_unknown` or an error, or in
  `team.model_calls` (17 in the macOS and Linux `stamp` baselines, 21 in the macOS `check` one, which is consistent but not a proof).
- For Hermes kanban, `runs.<node>` is Hermes's own run table: two rows per node in the `check` and `stamp` variants (the
  worker's `review_requested`, then the reviewer's `completed`), one in `direct`. The scan treats that as normal.
- The scan did not look at the system logs (`*.log` files are not in the run folders).
- The baseline check in the protocol is not changed by this scan. The proposal (the baseline also requires that the system's
  record shows no failed or retried run) is in amendment A3 (`amendments.md`).

Reproduce: `python3 results/baseline_scan.py`.
