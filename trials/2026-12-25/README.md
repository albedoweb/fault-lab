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
- **Paperclip.** Only the `process` adapter. Not shown for `claude_local` or any other adapter. The steps after this one were not
  held up in the first check, because the worker marks its own issue as done; what is wrong is the state of the run.
- In the first check the background program was in a session of its own, so the time limit did not stop it: the run ended after about
  182 s, still as `timed_out`. In the second check it was in the worker's process group and was killed at 60 s.

## What the second check corrected

A second worker got the claim and tried to break it: [`SECOND-CHECK.md`](SECOND-CHECK.md).

- The lease of 5 s was first called a setting of the test. It is the default.
- "15 s is safe" was wrong. It was the moment of the stop; 8 s is enough at another moment.
- For Paperclip an ordinary `nohup ... &` is enough; no separate session is needed.

It made four more kinds of run that are not in the table. `groupwake`: the tester woke the agent a second time while the first run was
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

In a run folder: `verdict.json` or `result.json` (the outcome), `ledger.jsonl` or `ledger` (every start and end of a step, written by the step
itself), `facts.json`, `status.json`, `after.json`, `events.json` (what the system says). Home folder, lab path, login and host name are
replaced. Left out: databases, work folders and Paperclip's `server.log`.

The plan also covers Hermes Agent and other cases for Puppetmaster. Those runs did not fail and are not included. One of them, the Hermes
`kanban dispatch` case, could not have failed as it was built, so it says nothing.

The code is as it was used by the second check. Compared with the first check, the bench got a background program in the worker's
own group and it lists only its own processes.
