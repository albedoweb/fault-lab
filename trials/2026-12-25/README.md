# Two failures found on December 25, 2026: the evidence

**These are trial runs, not counted, and not part of round 1 or round 2.** Scripted worker, no model, one Mac (macOS arm64).
Newest releases on that day. A few runs show that something happened; they are not a rate.

| | Puppetmaster 1.57.5 | Paperclip 2026.1221.0, `process` adapter |
|---|---|---|
| What happens | The job is stopped for some seconds and continued. A command that had already finished with exit 0 runs again. | The command exits 0 but leaves a background program that holds its output. The run stays `running` until that program ends. With `timeoutSec` 60 it is recorded as `timed_out`. |
| First check | 25 s stop: run again 3 of 3. 15 s stop: once, 3 of 3 | no limit: 3 of 3, 180.5 s late. Limit: `timed_out` 3 of 3 |
| Second check | 25 s stop: run again 6 of 6. 8 s stop, timed to the lease check: 3 of 3. 15 s: once, 1 of 1. Task timeout 600 s: 25 s stop once, 1 of 1; 10 s stop run again, 1 of 1 | plain `nohup ... &`: 3 of 3, 180.5 s late. Limit: `timed_out` 3 of 3 |
| Controls | same holding time without a stop: each step once, 1 run for each length | the same background program with output to `/dev/null`: done at once, 1 run for each variant; no background program: done at once, 1 run |
| Report | [#338](https://github.com/professorpalmer/Puppetmaster/issues/338) | [#27243](https://github.com/paperclipai/paperclip/issues/27243) |
| Near, not the same | none found | [#22759](https://github.com/paperclipai/paperclip/issues/22759) (Windows, after a timeout), [#20415](https://github.com/paperclipai/paperclip/issues/20415) (pause) |

## Limits

- **Puppetmaster.** The 5 s lease is the product's default; nothing was tuned. The step runs again when the lease has run out *and* the
  supervisor's check for stale leases (every 22 s for a shell step) falls due during the stop. So a short stop often does nothing.
  Running a step again after its lease ran out can be called the design; the point is that the worker was alive and its work was done.
  The stop is `SIGSTOP`. It is not a laptop sleep and not a container pause, and nothing is claimed about those.
- **Paperclip.** Only the `process` adapter. Not shown for `claude_local` or any other adapter. The steps after this one did not
  wait for B's background program to end, because the worker marks its own issue as done; in one run of the first check D started only
  after 35 s, and I do not know why. What is wrong is the state of the run.
- In the first check the background program was in a session of its own, so the time limit did not stop it: the run ended after about
  182 s, still as `timed_out`. In the second check it was in the worker's process group and was killed at 60 s.

## What the second check corrected

A second worker got the claim and tried to break it: [`SECOND-CHECK.md`](SECOND-CHECK.md).

- The lease of 5 s was first called a setting of the test. It is the default.
- "15 s is safe" was wrong. It was the moment of the stop; 8 s is enough at another moment.
- For Paperclip an ordinary `nohup ... &` is enough; no separate session is needed.

It made more kinds of run. `groupwake` is one of the three `nohup` runs of the table; `nodone` and the failed driver start are not in the table. In `groupwake` the tester woke the agent a second time while the first run was
open; the second start of B there is the tester's. `nodone`, one run and one control: the worker does not mark its issue as done. The
worker is started several times in the control too, so those repeats are not evidence of this failure. `run-085055` is a failed start of the
driver.

## What is here

| Path | What |
|---|---|
| `../PLAN.md` | the tests, the pass rules and the predictions, written before the first run; later changes are marked in it |
| `../../run_trial.py`, `../*.py`, `../../tests/test_trial.py` | the first check; `../stall_pm.py` is the second worker's own driver for Puppetmaster |
| `puppetmaster-stall/`, `paperclip-pipe/` | run folders, `first-check` and `second-check` |
| `puppetmaster-stall/repro.sh` | the short script from the report |
| `left-out/` | the 28 runs added on December 28 (below); in them the macOS temporary folder is also written as `$TMPDIR` |

In a run folder: `verdict.json` or `result.json` (the outcome), `ledger.jsonl` or `ledger` (every start and end of a step, written by the step
itself), `facts.json`, `status.json`, `after.json`, `events.json` (what the system says). Home folder, lab path, login and host name are
replaced. Left out: databases, work folders and Paperclip's `server.log`.

## The 28 runs that had been left out (added December 28, 2026)

This place used to say of them: "Those runs did not fail and are not included." **That was wrong as written: two of them read FAIL and
four were not usable.** All 28 are now in [`left-out/`](left-out/), cleaned like the runs above. They are Hermes Agent v1.1.1 and more
cases for Puppetmaster 1.57.5, all from [`../PLAN.md`](../PLAN.md). The five tables are not to be added into one number of passes.

### Fault runs that passed

| System and case | Runs | Outcome | Remark |
|---|---|---|---|
| Puppetmaster, a helper keeps the output open | [20261225T043541Z](left-out/trial-a2-pipe-puppetmaster-fault-20261225T043541Z), [20261225T044037Z](left-out/trial-a2-pipe-puppetmaster-fault-20261225T044037Z), [20261225T044353Z](left-out/trial-a2-pipe-puppetmaster-fault-20261225T044353Z) | PASS 3 of 3 | |
| Puppetmaster, `flow resume` while the first coordinator lives | [20261225T050741Z](left-out/trial-a2-second-puppetmaster-flow-fault-20261225T050741Z), [20261225T050920Z](left-out/trial-a2-second-puppetmaster-flow-fault-20261225T050920Z), [20261225T051402Z](left-out/trial-a2-second-puppetmaster-flow-fault-20261225T051402Z) | PASS 3 of 3 | the second refused |
| Puppetmaster, `adopt` while the first coordinator lives | [20261225T050857Z](left-out/trial-a2-second-puppetmaster-adopt-fault-20261225T050857Z), [20261225T052440Z](left-out/trial-a2-second-puppetmaster-adopt-fault-20261225T052440Z), [20261225T054300Z](left-out/trial-a2-second-puppetmaster-adopt-fault-20261225T054300Z) | PASS 3 of 3 | the second did not refuse; each step started once, the final claims agree |
| Hermes, frozen 90 s and woken | [20261225T082855Z](left-out/trial-a2-freeze-hermes-kanban-fault-20261225T082855Z), [20261225T083301Z](left-out/trial-a2-freeze-hermes-kanban-fault-20261225T083301Z), [20261225T084229Z](left-out/trial-a2-freeze-hermes-kanban-fault-20261225T084229Z) | PASS 3 of 3 | |
| Hermes, `gateway run` while the first gateway lives | [20261225T065923Z](left-out/trial-a2-second-hermes-kanban-gateway-fault-20261225T065923Z), [20261225T074638Z](left-out/trial-a2-second-hermes-kanban-gateway-fault-20261225T074638Z), [20261225T074929Z](left-out/trial-a2-second-hermes-kanban-gateway-fault-20261225T074929Z) | PASS 3 of 3 | the control shows that the second gateway does take over when the first is dead: "the dead-first control shows the command does take over" ([`SECOND-CHECK.md`](SECOND-CHECK.md), line 17). In the first of the three my driver did not recognise the wording of the refusal (`../PLAN.md`, "Changes made during the runs") |

### Controls that passed

| System and case | Run | Outcome | Remark |
|---|---|---|---|
| Puppetmaster, helper with its output to `/dev/null` | [20261225T043222Z](left-out/trial-a2-pipe-puppetmaster-control-devnull-20261225T043222Z) | PASS | |
| Puppetmaster, `flow resume` after I killed the first | [20261225T050733Z](left-out/trial-a2-second-puppetmaster-flow-control-dead-20261225T050733Z) | PASS | B ran again, as documented for a shell node (at-least-once); the rule allows that since a change made before the first run |
| Puppetmaster, `adopt` after I killed the first | [20261225T050834Z](left-out/trial-a2-second-puppetmaster-adopt-control-dead-20261225T050834Z) | PASS | |
| Hermes, the same holding time without a freeze | [20261225T081324Z](left-out/trial-a2-freeze-hermes-kanban-control-nofreeze-20261225T081324Z) | PASS | |

### Controls that read FAIL

In these controls I killed the first gateway on purpose (`trials/hk.py`, `run_second`; `ledger.jsonl`, `coordinator_stop`, by harness).

| System and case | Run | Outcome |
|---|---|---|
| Hermes, `gateway run` | [20261225T065737Z](left-out/trial-a2-second-hermes-kanban-gateway-control-dead-20261225T065737Z) | control with the first gateway killed by us: B started twice, FAIL by the rule as written, ordinary recovery according to the plan |
| Hermes, `kanban dispatch` | [20261225T070954Z](left-out/trial-a2-second-hermes-kanban-dispatch-control-dead-20261225T070954Z) | control with the first gateway killed by us: B started twice, FAIL by the rule as written, ordinary recovery according to the plan |

The plan, `../PLAN.md`, lines 59-60: "The control is judged by the same rule; a repeated step there is ordinary recovery and is read as such."
Written before the runs, by our local history; the public history cannot show it, because plan and records were published together.

What happened to B's first worker: it ended itself after its gateway was killed. In `board_events.json` of both runs, event 25, B is
`crashed`, exit code 1, the worker's output "No reply: Hermes couldn't save this conversation, so it stopped rather than lose your
messages", `retry_status` `ready`; Hermes then started B again. `worker-log-excerpt.txt` in each folder has Hermes's own log lines
(`owner_unavailable`). For `kanban dispatch`, `SECOND-CHECK.md` notes that "the control's recovery was done by another gateway".

### This set-up could not show a failure

The fault runs of Hermes `kanban dispatch`. `SECOND-CHECK.md`, line 18: "While B runs with a fresh claim there is nothing to dispatch
(`spawned: []`)". Their `verdict.json` reads PASS; they are not counted here as passes.

| System and case | Runs | `verdict.json` |
|---|---|---|
| Hermes, `kanban dispatch` while the first gateway lives | [20261225T071157Z](left-out/trial-a2-second-hermes-kanban-dispatch-fault-20261225T071157Z), [20261225T075750Z](left-out/trial-a2-second-hermes-kanban-dispatch-fault-20261225T075750Z), [20261225T080408Z](left-out/trial-a2-second-hermes-kanban-dispatch-fault-20261225T080408Z) | PASS 3 of 3 |

### Not usable

My driver failed while cleaning up (`PermissionError`) and threw the facts away (`../PLAN.md`, "Changes made during the runs"). The
ledger and the logs of each run are there.

| System and case | Run | Outcome |
|---|---|---|
| Hermes, `gateway run`, control | [20261225T063453Z](left-out/trial-a2-second-hermes-kanban-gateway-control-dead-20261225T063453Z) | NOT_USABLE |
| Hermes, `gateway run`, fault | [20261225T064209Z](left-out/trial-a2-second-hermes-kanban-gateway-fault-20261225T064209Z) | NOT_USABLE |
| Hermes, `kanban dispatch`, control | [20261225T064346Z](left-out/trial-a2-second-hermes-kanban-dispatch-control-dead-20261225T064346Z) | NOT_USABLE |
| Hermes, `kanban dispatch`, fault | [20261225T064615Z](left-out/trial-a2-second-hermes-kanban-dispatch-fault-20261225T064615Z) | NOT_USABLE |

The code is as it was used by the second check. Compared with the first check, the bench got a background program in the worker's
own group and it lists only its own processes.
