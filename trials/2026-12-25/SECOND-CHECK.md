# Second check: an attempt to disprove the two failures, December 25, 2026

Written by a second worker (an AI agent) that had the claim, the code and the raw runs and was asked to break the claim.

Scripted worker, no model, $0, macOS arm64, releases Puppetmaster 1.57.5 and Paperclip 2026.1221.0 (lab installs used,
not changed). Runs: `second-check/` in both folders here. The bench got a helper in the worker's own group,
two consequence variants, own ports, and a process listing narrowed to recorded pids and their children.
Puppetmaster runs used my own driver `trials/stall_pm.py`
(plain `puppetmaster run`, one shell worker, nothing tuned) with a trace hook that only logs.

## Verdicts

| Result | Verdict | One honest sentence |
|---|---|---|
| P1 Puppetmaster re-runs a finished step after a stall | **STANDS, WIDER than reported** | With default settings, stopping only the job's process group (what Ctrl-Z stops) long enough to overlap a lease check makes Puppetmaster run an already finished command again, and it can take as little as 8 s. |
| P2 Paperclip waits for the output pipe | **STANDS, more ordinary than reported** | A `process` worker that starts a background program with plain `nohup ... &` and exits 0 stays `running` until that program ends; with `timeoutSec` the program is killed and the run is recorded `timed_out`. |
| Hermes `gateway run` row | holds | The second gateway refused while the first lived; the dead-first control shows the command does take over. |
| Hermes `kanban dispatch` row | **WEAK: could not fail** | While B runs with a fresh claim there is nothing to dispatch (`spawned: []`), and the control's recovery was done by another gateway; say only "a pass does not reclaim a running card with a fresh claim". |

## P1: Puppetmaster

**The lease** of 5 s is the product default (`config.py:16`,
`orchestrator.py:396`, `puppetmaster run`); the bench set nothing. Some one-shot commands pass 10 s.

**The interval that matters is the supervisor's look, not the 25 s.** It checks for stale leases every
`max(5, min(30, base//4))` seconds of waiting, `base = max(60, task timeout) + 30`: **22 s** for a shell step (30 s
timeout), **30 s** for any task whose timeout is 90 s or more (the agent adapters; from code). The worker renews every
1.67 s. So the condition is: the lease has run out (stall of about 5 s or more) **and** the look falls due during the
stall. Certain for a stall of one full interval (22 or 30 s); for a shorter one the chance is about stall/interval.
"Not at 15 s" was the phase of the bench: the stop always started just after a look was scheduled.

| Stop (defaults) | Starts in step's life | Result |
|---|---|---|
| 25 s, process group only | 0.5 s | run again, 3 of 3 |
| 25 s, all processes, workers woken first | 0.5 s | run again, 3 of 3 |
| 8 s, process group only | 17 s | run again, 3 of 3 |
| 15 s, process group only | 0.5 s | **once**, 1 of 1 (the look was not yet due) |
| task timeout 600 s (look 30 s): 25 s, process group only | 0.5 s | **once**, 1 of 1 (not yet due) |
| task timeout 600 s (look 30 s): 10 s, process group only | 22 s | run again, 1 of 1 |

The outcomes of the last four rows and of the 8 s row were predicted from the look interval before they were run; all held.

**Traced at run time** (seconds from the stop, 8 s run `run-093927-group-a17-f8-c20`):

    8.040  coordinator  recover_stale_tasks: enter
    8.040  worker       heartbeat/renew lease: enter
    8.059  coordinator  recover_stale_tasks: exit ['B']      -> task queued again
    8.078  worker       heartbeat/renew lease: exit None     -> lease lost, result discarded
    8.100  worker       claim_task B                          -> the command runs a second time

Both timers expire at the wake; renewal does not refuse an expired lease (`renew_task_lease` never looks at expiry), so
it is a plain race, and the coordinator won every time, also when the workers were continued first (its sweep takes the
write lock; the worker's background renewal is "opportunistic").

**The command had finished.** With a group stop the command (its own session) keeps running and its effect was there
before the wake in every group run. It exits 0, and then runs again.

**What the user sees.** `run` prints nothing about it and ends `complete`, exit 0. In 9 of 10 re-runs the first attempt's
result is dropped (one artifact, from attempt 2); in `run-085548` both were saved. The traces: `attempts: 2` in `status`, `task.recovered` (and usually
`worker.lease_lost`) in `events`, and a first run record left `running` for ever.

**Bug or at-least-once?** The documents promise recovery of stale workers: "Task leases recover stale workers"
(`PRODUCTION.md`); "Workers are allowed to die. The lease expires, the task becomes recoverable" (`ARCHITECTURE.md`).
At-least-once and "keep commands idempotent" are said for **flow** shell nodes only (`FLOWS.md`); `FLOWS.md` also says
agent and judge nodes are "exactly-once" (about a dead walker; not tested here). I found nothing that tells a `run` user
a live, finished step may run twice. A maintainer can fairly say recovery of an expired lease is the design; the sharp
point is that the worker was alive, is the coordinator's own child, and had no chance to renew because both were stopped.

**Real situations.** SIGSTOP of everything matches a container pause and, for the group, Ctrl-Z / `kill -STOP` of the
job (the command itself is outside the group and goes on; I used SIGSTOP, and found no SIGTSTP handler). Clocks: the
lease is wall clock (`datetime.now`), both timers are monotonic. **By reasoning only, no sleep test:** macOS sleep and
Linux suspend do not advance the monotonic clock, so after a laptop sleep the lease is expired but the supervisor's
remaining wait is unchanged, while the worker renews within 1.7 s; the look would have to fall in that window (under
one chance in ten). So **"laptop sleep" should not be claimed.** A paused or resumed VM depends on the hypervisor.

## P2: Paperclip

The ordinary case (all on the macOS lab): the worker's shell runs `nohup sleep 180.5 &` (same process group, output inherited) and exits 0.

| Variant | Runs | Result |
|---|---|---|
| no limit (default) | 3 of 3 (one with a second wake) | `running` for 180.5 s after the exit, until the program ended; then `succeeded` |
| `timeoutSec` 60 | 3 of 3 | program killed at 60 s, run `timed_out` "Timed out after 60s", agent status `error` |

With a real dev server the first row means: as long as the server lives.

**Why nothing cleaned up.** `runChildProcess` resolves only on `close` (`server-utils.ts:5278`). The `exit` handler only
arms `terminalResultCleanup`, which the `claude_local` adapter alone passes (`claude-local/.../execute.ts:1017`); the
`process` adapter passes none. The orphan reaper skips runs that are still executing
(`heartbeat/recovery.ts:3152`). So this is **not** shown for `claude_local`, the most used adapter; other adapters were
not run.

**Is `timed_out` acted upon?** Yes.
- Agent: `error` (`errorReason` "Timed out after 60s") when the worker had marked its issue done. `error` is not in the
  non-invokable set, so it does not by itself block the next wake.
- Task not marked done (run `...nodone...110134Z`, 1 run): a new run (`retryOf` = the timed-out one, wake
  `issue_recovery_action_restored`) started 15 s after the kill, then "disposition repair" runs; the worker ran 5 times
  in 7 minutes. **Control** (output redirected, same worker, 1 run `...nodone-control-devnull...114720Z`): the worker ran
  5 times, the first run and 4 repair runs: as many as with the timeout, where the recovery retry took the place of one repair run.
- Blocking while `running`: an on-demand wake of the same agent started at once (default `maxConcurrentRuns` is 20), so
  "the next heartbeat is blocked" is false by default; it would hold at 1 (not run). That second run failed for my own
  reason (the toy worker refuses a second attempt).

**Known issues.** None found that is this defect exactly.

| # | State | Relation |
|---|---|---|
| 22759 | open | **near**: same "stdout held, `close` never fires, run stays running", Windows only, after a timeout |
| 2297 | closed as duplicate of 3168 | near: orphan survives the timeout (was fixed by signalling the group) |
| 3168 | closed | not it: queued runs and the reaper |
| 11978 | open | not it: detached run after the server lost the handle |
| 10325 | open PR | not it: detached silent runs, hours |
| 21057 | open PR | related: stops escaped descendants at settlement; a run that never settles is not reached (from its description) |
| 20415 | open | related and worth citing: a real `process`-adapter script with `nohup ... &`, output redirected, blocks **pause** |
| 25221 | open | related: `terminalResultCleanup` exists for one adapter only (sandbox branch) |

New queries (8 results each, `repo:paperclipai/paperclip`): "background process keeps heartbeat run running", "dev
server background agent run never completes", "child process inherits stdout run stuck running", "exit event close
event adapter hang", "process adapter hang after command exits", "codex local run stuck running after final answer
background terminal", "terminalResultCleanup codex", "orphaned dev server blocks agent concurrency slot", "run stays
running forever pipe held by descendant", "unmanaged background task stopped".

## Limits

21 runs (13 Puppetmaster, one of them a failed start of my driver; 8 Paperclip). Hermes was not run. No recorded
process of my runs was left alive. One machine, scripted worker. No sleep test. SIGSTOP, not a real container pause. Paperclip: `process` adapter only.
Puppetmaster: agent adapters' 30 s interval is from code.
