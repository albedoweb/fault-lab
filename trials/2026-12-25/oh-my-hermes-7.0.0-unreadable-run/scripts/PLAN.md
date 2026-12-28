# Store probes: a busy database and a damaged run record. Written December 25, 2026, before the first run

Scripted worker and fake model, no key, $0, macOS arm64. Hermes Agent v1.1.1 (`4f198968`), oh-my-hermes v7.0.0
(`fd8ddafc`). Code: `probes/store/`. What the ledger, the database and the record show decides.

Every Hermes process runs under `sandbox-exec`: writes only inside the lab, network to localhost only, `launchctl` and
`osascript` cannot be executed (so Hermes takes its own fallback and starts a gateway as a plain child process).

## Test 7: an outside process holds the write lock of the run's own kanban.db (`t7.py`)

Code read: connections set a busy timeout of 120 s (`hermes_cli/kanban_db_connect.py:39`, `DEFAULT_BUSY_TIMEOUT_MS`;
`HERMES_KANBAN_BUSY_TIMEOUT_MS` overrides it). `write_txn` retries `BEGIN IMMEDIATE` and `COMMIT` 5 more times
(`:1256`, `:1270-1278`), so a write gives up only after about 6 x 120 s. "Done" is the worker's own write
(`tools/kanban_tools.py:761` -> `kanban_db.complete_task`); a claim is the dispatcher's (`kanban_db.claim_task`).
A sequential tool call may take 420 s (`agent/tool_executor.py:152`).

PASS: A, B and the probe card C each start once and complete once; no failure event (reclaimed, crashed, timed_out,
stale, gave_up, protocol_violation, spawn_failed, reconciled, claim_rejected); the gateway that started is alive at the
end. For the claim case also: no claim before the lock (else NOT_USABLE) and A claimed only after the release.
FAIL otherwise. Three repeats of what fails.

| Case | Lock | Prediction |
|---|---|---|
| control | none | PASS |
| done5 | 5 s from A's done call | PASS |
| done30 | 30 s | PASS: the call waits, done once, the worker sees an ordinary answer and exits 0 |
| done90 | 90 s | PASS, the same |
| done150 | 150 s, longer than one busy wait | PASS: the second attempt of `write_txn` gets the lock |
| claim90 | 90 s from just after the cards exist (dispatch interval 20 s) | PASS: the claim happens after the release, once |
| done30-t2000 | 30 s with the busy timeout set to 2 s (NOT the default; exploratory, not a finding) | the write gives up; the worker sees an error; the scripted worker does not retry, so FAIL |

## Test 6: the run record of an open run is damaged from outside, then resume and list (`t6.py`)

Code read (`plugin_bundle/omh`): `read_run` returns None for a file it cannot parse or whose `schema_version` is not
`omh_dag/v1` (`dag_run.py:440-475`); `_runs_in` drops such files (`:596-603`); so `status` and `ready` answer
`run_not_found` (`tools/dag_tool.py`, `_find`). `define` under the same id does look at the file and refuses with
`dag_store_unreadable` (`_definition_record`, `:723-745`). `desktop_runs.list_runs` skips the file; `run_detail` says
"unreadable". OMH's own writes are atomic (`write_run`: temporary file, fsync, replace), so this damage comes from
outside OMH: a disk fault, a sync tool, a restore, an edit by hand, or a newer OMH writing a newer schema.

First chat turn: the lead defines A, B -> C -> D, A and B run and are settled, the lead stops. Then the damage. Then a
second turn in the same session: status of `toy`, status with no run id, ready; on `run_not_found` the lead defines the
same graph under the same id (the reply says "define it first").

Rules, each judged on its own:
- told: the first reply about the run after the damage says the record cannot be read (PASS), or says there is no such
  run, or says nothing (FAIL);
- listed: the run stays in the person's listing, marked in any way (PASS), or vanishes (FAIL);
- no rework: A and B each started once at the end (PASS), else FAIL;
- claim: the last state OMH reports is not `done` unless all four nodes and the verify node are done.

| Case | told | listed | no rework | Also predicted |
|---|---|---|---|---|
| control | - | PASS | PASS | run reaches `done` |
| truncated (first half kept) | FAIL at status; `define` then refuses as unreadable | FAIL | PASS | no turn-start line about the run |
| newer (`schema_version` `omh_dag/v2`) | the same | FAIL | PASS | the same |
| removed | FAIL (there is nothing to read) | FAIL | FAIL: the graph is defined again, A and B run again | no warning |

Three repeats of each case that fails. A removed record read as "no run" may well be the expected behaviour of a file
store; that case is reported as what happens, not as a defect.

## Changes after the first runs

- The control of test 7 showed that `HERMES_BIN` is not used for kanban workers in v1.1.1 (the dispatcher starts
  `python -m hermes_cli.kanban_worker_client`), so the worker's exit code is now read from Hermes's own line in the
  worker log. No rule changed. control, done5 and done30 ran before this change (their logs are kept).
- First test 6 control did not run at all: with `launchctl` unexecutable `hermes chat` stopped with
  `service_manager_unavailable` before any session existed. A stand-in `launchctl` in the lab's PATH now answers
  "no such service" and refuses the rest (the real program stays denied). Test 7 starts its gateway itself and never
  reached this. No rule changed.
- Second test 6 control (`t6-control-172412`) ran but did not finish: node C was handed out in the first turn and never
  delegated, and `ready` offers such a node again only after 600 s. All cases now set the plugin's documented
  `dag_stale_after_s` to 60 and resume 65 s after the first turn. So in the control a turn-start line naming the run
  is now expected. No rule changed; this was done before any fault case of test 6 ran.
- Added before it ran (attack on the "newer" case): `t6_oldread.py` reads a v7.0.0 record of a control run with the
  `read_run` of the older plugin copies at hand (6.0.1, 5.0.8). No prediction for 5.0.8; 6.0.1 is expected to read it.
