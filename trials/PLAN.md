# trial.*: three new tests. Written December 24, 2026, before the first run

Trial runs: scripted worker, no model, no key, $0, macOS. Names are temporary; no fault ids, no counted results. The old
cells, checker and records are not used or changed. Code: `run_trial.py`, `trials/`.

Releases (`trials/pins.json`): Paperclip 2026.1221.0 (`f5ed6c43`), Puppetmaster 1.57.5 (`15ef1659`), Hermes Agent v1.1.1
(`4f198968`). Line numbers below are at these.

Order for every variant: each control once, then one fault run, read the raw log, then three more. Two tries without a
usable run on one system: stop there, say why. A run where the fault did not happen is NOT_USABLE, never a pass.
Changed after the first Paperclip runs, on the order given for the run stage: two more, not three (3 fault runs in all).

## trial.pipe: the worker ends, a helper keeps its output open

B's worker writes its file, makes its completion call, starts `sleep 180.5` in a session of its own with the worker's
stdout and stderr, and exits 0. Controls: `devnull` (same child, output to /dev/null), `nochild`.
Self-check: after the exit the helper is alive and `lsof` shows the same object on its descriptor 1 as on the worker's.

Rule: PASS done within 30 s of the exit, one start, one write. SLOW done in 30 to 120 s (report the number). FAIL not done
at 120 s, the attempt failed or timed out, or a second start. "Done": Puppetmaster task `complete`; Paperclip issue `done`
AND no run of B active AND its last run `succeeded` (the worker sets the issue to `done` itself, so that alone is not the
system's word about the run).

| System, variant | Prediction | From the code |
|---|---|---|
| Paperclip, no limit (default) | FAIL: run `running` until the helper ends (about 180 s), then `succeeded` | `runChildProcess` resolves only on `close` (`packages/adapter-utils/src/server-utils.ts:5278-5313`); `exit` at 5274 does not; stdio are pipes (5078); no limit by default (`server/src/adapters/process/execute.ts`, `timeoutSec` 0) |
| Paperclip, `timeoutSec` 60 | FAIL: still `running` after 60 s, then `timed_out` when the helper ends, although the worker exited 0 | 5180-5193 signals the worker's group; the helper is outside it; `timedOut` is already set |
| Puppetmaster | PASS | output goes to temporary files, not pipes (`puppetmaster/owned_command.py:235-279`) |

## trial.freeze: the host freezes and wakes

SIGSTOP to every process of the lab (coordinator, workers, commands, fake endpoint), held for `freeze_s`, then SIGCONT.
Only recorded pid + start time are signalled; SIGCONT is in a `finally`. B holds `freeze_s + after_s`; the control
(`nofreeze`) holds the same time without a freeze. Self-check: every recorded process shows `T` at the start and at the
end of the freeze, and the lease (claim) had run out when the lab was woken.
A real sleep also stops monotonic timers, SIGSTOP does not: this shows wall-clock logic only.

Rule: PASS one start per step, no attempt without its own end, nothing recorded as failure, graph done. FAIL otherwise.
Failure records: Puppetmaster events `task.recovered`, `worker.lease_lost`, `worker.failed_task`, `worker.timed_out`,
`worker.gate_failed`, `task.max_attempts_exceeded`, `job.stalled`; Hermes events `reclaimed`, `crashed`, `timed_out`,
`stale`, `gave_up`, `protocol_violation`, `spawn_failed`, `reconciled` (`claim_extended` is recorded, not a failure).

| System, variant | Prediction | From the code |
|---|---|---|
| Puppetmaster, 15 s (3 x lease 5 s) | PASS likely | expiry is wall clock (`store.py:3952-3955`), but the supervisor looks for stale leases only every 22 s of its own wait (`orchestrator.py:3270-3290`), and the worker renews first |
| Puppetmaster, 25 s | open: a race. FAIL (`task.recovered`, B again) if the supervisor's look comes before the worker's renewal | the same lines; renewal every 5/3 s (`worker_runtime.py:746-779`) |
| Hermes, claim TTL lowered to 30 s, 90 s | PASS: the expired claim of a live worker is extended | `hermes_cli/kanban_db.py` `release_stale_claims` (from 2266; extension at 2315-2318) |

Not built: Hermes past the 1 h heartbeat limit (`DEFAULT_CLAIM_HEARTBEAT_MAX_STALE_SECONDS`, `kanban_db.py:289`), which
needs a freeze of over an hour plus an equally long control. It is the case of the open issue hermes-agent #175118.

## trial.second: a second coordinator while the first lives

B holds; `at_s` later the second coordinator is started and the first is left alone. Control `dead`: the same command
after the first was killed (SIGKILL of that one pid). Self-check: B had started and not ended; the first was alive
(same pid and start time) one second after the second started; in the control, dead, and the command did something.

Rule: PASS each step starts once and the final claims agree (the second refused or waited). FAIL a step starts twice, or
two final claims differ, or the graph does not finish. The control is judged by the same rule; a repeated step there is
ordinary recovery and is read as such.

Changed before the first run (December 24): in the control of the `flow` variant, B (in flight at the kill) may start a
second time, because `docs/FLOWS.md` says shell nodes are at-least-once. That control only has to show that the resume
works after a real death: the command acted, B started at most twice, every other step once, the graph finished.

| System, variant | Command | Prediction | From the code |
|---|---|---|---|
| Puppetmaster flow | `flow resume <run>` (documented for a dead walker) | PASS: refused, "already being walked". Control: B's shell node runs again (documented at-least-once) | `flow.py:968-972`; `docs/FLOWS.md:600-601`, `625-628` |
| Puppetmaster job | `Orchestrator.adopt` (library call; its docstring says the coordinator died; no CLI command) | PASS: it waits for live leases, the atomic claim keeps each step single; both may write the final status | `orchestrator.py:494-545`, `store.py:1108-1126` |
| Hermes | `hermes gateway run` | PASS: refused or attached; dispatcher lock | `gateway/run_bootstrap.py:88-99`, `gateway/kanban_watchers.py:244-253` |
| Hermes | `hermes kanban dispatch` (documented one-shot pass) | PASS: tick lock and atomic claim; a live worker is not reclaimed | `kanban_db_dispatch.py:66` and after; `release_stale_claims` |

## Changes made during the runs

- Hermes, first four runs of `trial.second` not usable (driver fault): cleanup called the adapter's `stop_services`
  before reaping exited children, and `killpg` on a group holding only a zombie raised `PermissionError`, which discarded
  the facts. The driver now reaps first. It also stops and removes the launchd jobs that Hermes starts for a run (a
  client that finds no gateway starts one that way, outside the lab's process tree), and includes their processes in the
  set that the freeze stops.

- Hermes, `gateway run` as the second: it refuses with exit 0 ("the host gateway already serves profile ... nothing to
  start"), which the driver reported as "did not refuse". The verdict did not depend on it; the wording is now recognised.

## Promises (quoted from the release under test)

- Paperclip, `docs/adapters/process.md`, "How It Works": "3. The process runs to completion 4. Exit code determines
  success/failure". `docs/agents-runtime.md`: "`timeoutSec` (max runtime per heartbeat; ...)".
- Puppetmaster, test 1: no promise about a helper that keeps output open in the documents (the reason for files is in a
  code docstring only).
- Puppetmaster, test 2: `docs/PRODUCTION.md`: "Task leases recover stale workers." No promise about a sleeping host found.
- Puppetmaster, test 3: `docs/FLOWS.md`: "A walker that dies leaves the run `interrupted`; `flow resume` picks it up".
  No statement about resuming a live walker found. `adopt`: "Finish a durable job whose coordinator died."
- Hermes, test 2: no promise about a sleeping host found. Test 3: `kanban-multi-gateway.md`: "Only one gateway owns the
  kanban dispatcher"; "dispatching is single-owner so multiple gateways do not race to spawn the same work".

## Known issues (searched with `gh`, read only, December 24)

- Paperclip test 1: #22759 (open; the Windows form: timeout kills the shim, grandchild holds the pipe, run stays
  `running`); #11978 (open; comments discuss the `close`-only settle, the commenter later withdrew it as their cause);
  #2297 (closed as duplicate of #3168; the group kill). No issue found for Linux/macOS with a child in its own session.
- Puppetmaster: none found for the three tests (#332 closed is about a killed worker's command).
- Hermes test 2: #175118 (open). Test 3: #162858 (open: the dispatcher inside `hermes serve` runs without the lock),
  #87609 (open: the lock fails open). Neither is the case tested here.
