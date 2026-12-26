# Predictions, written before the first run (2026-12-25 local time, 2026-12-26 UTC, after reading the source diff)

Copied from the predictions file of this job: the rows of the runs published here.

Source: 1.57.6 adds a flock per claim (`session_lease.hold_claim`), recovery needs a stale lease AND a free lock
(`is_task_abandoned`), and the coordinator does not count its own pause against the worker time limit.
1.57.6 -> 1.57.9 changes nothing in lease, lock or recovery code.

| Case | Version | Prediction |
|---|---|---|
| repro, 25 s pause | 1.57.5, 1 run | step starts 2 times, run exit 0 (known failure) |
| repro, 25 s pause | 1.57.6, 1.57.9, 3 each | starts 1 time, exit 0 |
| repro, no pause | 1.57.6, 1.57.9, 1 each | starts 1 time, exit 0 |
| A: only coordinator paused 25 s | 1.57.9, 3 | starts 1, job complete |
| B: only worker paused 25 s | 1.57.9, 3 | starts 1, job complete (lock held, not taken) |
| C: coordinator paused, worker killed | 1.57.9, 3 (1.57.5, 1 as reference) | starts 2, job complete, no hang |
| D1: coordinator killed, worker lives, adopt() | 1.57.9, 3 | starts 1, complete; lock open in the worker only, not in the command; `recover` takes nothing |
| D2: coordinator and worker killed, command lives, adopt() | 1.57.9, 3 | lock free at once (not inherited); given out again after the lease; old command stopped; starts 2, ends 1 |
| E: all three killed, lock file left, adopt() | 1.57.9, 3 | given out again, starts 2, ends 1, complete; the old lock file may stay (nobody is blocked by it) |
| table tests (#331, #332) | 1.57.9 | pm.none PASS, f19.retry PASS 3/3, f18.key-retry PASS 3/3, f16 and f16.scoped REFUSED_OK |

`adopt()` is the library's restart of a job whose coordinator died (used by flow resume; `run` jobs have no CLI for it).
