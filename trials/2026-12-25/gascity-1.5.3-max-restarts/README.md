# Gas City: a step that crashes its agent every time is started again past `max_restarts` (December 25 and 26, 2026, UTC)

Records behind [gastownhall/gascity#10273](https://github.com/gastownhall/gascity/issues/10273). Three sentences of the
report were not exact; I corrected them in [a comment](https://github.com/gastownhall/gascity/issues/10273#issuecomment-8138420064) after
going through these files again. The number of starts and their times did not change.

**These are trial runs, not counted, and not part of round 1 or round 2.** Scripted worker, no model. A few runs show that
something happened; they are not a rate.

Tested: Gas City v1.5.3 with bd 1.3.2, Dolt 2.6.0, tmux 3.8a and flock 0.4.0. The versions are the ones `scripts/install.sh` and
`scripts/build_flock.sh` fetch; the run files themselves do not carry them. System: macOS, arm64; the macOS version and the Python
version (`/usr/bin/python3`) are not recorded.

## What was done

A formula with four steps: A, then B beside C, then D. One pool agent `worker` whose `start_command` is `scripts/worker.py`. It
claims a step, does it and reports it done. On step B it sends itself SIGKILL, every time it takes B. `max_restarts` and
`restart_window` are not set, so the documented defaults apply (5 restarts in an hour). One setting is not the default of a new
city: `max_active_sessions = 2`. The script started the formula with `gc sling worker flg --formula` and watched for 20 minutes
(it would also have stopped at 15 starts of B).

## Results

| Run | First start of B (UTC) | Starts of B | Time on the step at the kill, s | Process age at the kill, s | Churn quarantines set | Pauses of 5 min or more, s | B at the end | Starts of D |
|---|---|---|---|---|---|---|---|---|
| die_ctl1 | Dec 25 20:27 | 1 | no kill | no kill | 0 | none | closed | 1 |
| die1 | Dec 25 20:28 | 9 | 15.4 to 23.8 | 25.0 | 3 | 358, 360 | in_progress | 0 |
| die2 | Dec 25 23:55 | 12 | 0.0 to 23.9 | 25.0 to 220.7 | 2 | 330 | in_progress | 0 |
| die3 | Dec 26 01:57 | 10 | 14.3 to 23.6 | 25.0 | 2 | 358, 359 | in_progress | 0 |

Seconds from the first start of B, each start (the same lists as in the issue):

```
die1: 0 59 119 477 539 598 958 1018 1079
die2: 0 212 244 330 391 451 511 570 900 961 1020 1080
die3: 0 59 120 478 546 582 659 1018 1080 1140
```

`die_ctl1` is the control: the same city with no fault. A, B, C and D start once each and the graph closes with `pass`.

The long pauses follow a "context-churn" quarantine of the worker session, five minutes long, which Gas City writes into the
session record (`events.excerpt.jsonl`: `sleep_reason`, `quarantined_until`). After it ends, the starts go on. A quarantine set near
the end of a run has no pause after it in the table. The first gap of `die2` (212 s) is not such a pause.

## The time of the kill

The issue says that the script "works for 25 seconds" and then kills itself. That is not exact. The script kills itself when its
**process** is 25 seconds old, not 25 seconds after it took the step. All 31 starts of B in the three runs end in a kill: 30 at a
process age of 25.0 s and 1 at 220.7 s. The 30 came after 14 to 24 s on the step. The one is the second start of `die2`: a process
that was already older than 25 s took the step and died at once.

## What Gas City said

- The step is `in_progress` in the last copy of the bead store in all three runs. In `die2` it was not so all the time: at 23:59:03 UTC Gas City
  had set it back to `open`, and 30 s later it was claimed again.
- `die2` has one event `session.stranded`: a pool session "terminated without clean drain; 1 in-progress work bead(s) stranded",
  and the bead it names is B. It also has one `execution.step_stalled`, about the workflow root, which the other worker held.
- The supervisor output has lines like "cleaning dead runtime session" (`supervisor.excerpt.log`).
- In the kept events and supervisor lines I found nothing about `max_restarts` or about too many restarts. I did not run
  `gc status` or another command that shows a user the state of a city, and I did not look at a dashboard.

## Why, as far as I read the code

This part is from reading the source, not from these runs. At v1.5.3 and at `main` `fc004cb5` the crash tracker is created in
`cmd/gc/city_runtime.go` and `isQuarantined` is read in `cmd/gc/api_state.go`; I found calls of `recordStart` only in
`cmd/gc/crash_tracker_test.go`. The documented behavior is in `engdocs/architecture/health-patrol.md`.

## Seen by somebody else, on three systems (December 28, 2026)

`kyoto-bonsai` ran this with their own script and
[reported it in the issue](https://github.com/gastownhall/gascity/issues/10273#issuecomment-8143707362). These are their numbers, not
mine; I have not checked them. Their agent is killed 25 s after it takes the step. Starts in 20 minutes, one number per run:

| Gas City, Linux x86_64, tmux | limit not set (5) | limit 1 | limit 0 | Pauses |
|---|---|---|---|---|
| 1.5.3 | 22, 27, 24 | 22, 26 | 27, 25 | none |
| `main` at `fc8d43e33b16`, legacy reconciler | 38, 39, 38 | 38, 38 | 39, 40 | 4 in an hour, after minute 44 |
| `main` at `fc8d43e33b16`, v2 reconciler | 13, 10, 10 | 10, 12 | 10, 10 | 3 in 20 minutes |

So the setting changed nothing there either, also when it was set by hand to 1 or 0. They saw the same on macOS and on Windows. By their reading:

- `recordStart` lost its callers in commit `3388c3aa1` and has had none since v0.13.0;
- `max_restarts` still limits one other thing, the breaker for named sessions (`session_circuit_breaker = true`, not under v2);
- four pages promise more than the setting does: `health-patrol.md`, `controller.md`, `config.md` and `gastown-config-recipes.md`.

On macOS they saw pauses like the ones above, on Linux none with 1.5.3, and left the reason open.

I then ran their steps on Linux, one trial for each of two tmux versions: 37 starts and no pause with tmux 3.3a, 17 starts and two pauses with tmux 3.8a, the version of
my macOS runs. The records and the reason, as far as I read the code, are in [`trials/2026-12-28/gascity-1.5.3-linux-tmux`](../../2026-12-28/gascity-1.5.3-linux-tmux/README.md).

## Not tried

By me: a real model. Other releases. Another runtime provider than tmux. `max_restarts` or `restart_window` set by hand. A run of
an hour or more. An agent that is not a pool. (The section above has other releases, the limit set by hand, and an hour, as `kyoto-bonsai` reports them.)

## What is here

- `runs/die1`, `die2`, `die3`, `die_ctl1`, each:
  - `ledger.jsonl`: written by the worker: each process start, claim, start of a step, kill. `t` is Unix time.
  - `actors.jsonl`, `commands.log`: what the runner did and what `gc` answered. `fault.json`: the fault. `verdict.json`: the
    verdict written at the end of the run.
  - `city.toml`: the file given to `gc init`; `city.generated.toml`: the city's own file after that; `flg.toml`: the formula.
  - `beads.json`: the last copy of the store, cut down to the four steps, the workflow root and the session records.
  - `events.excerpt.jsonl`: from Gas City's event log, the session events, the starts and stalls of steps, the events about B,
    and the updates of a session record that carry `context-churn`.
  - `supervisor.excerpt.log`: the lines of the supervisor output with `status=`, `unexpected pane process state`,
    `execution-claim-nudge` or `outcome=provider_error`.
- `scripts/`: `run.py` (one run of one case), `worker.py`, `cases.py` and `cases2.py` (the case `die` is in `cases2.py`),
  `verdict.py` and `verdict2.py`, as committed at `a333f220` in my local repository (a branch
  that is not public); the files do not record which commit ran them.
  `die_ctl1` and `die1` started before that commit; between the two states `worker.py` and `run.py` differ only in parts these
  cases do not use. `chain2.sh` and `batch4.sh` show how runs were started; they also start other cases, and use a helper, not
  here, that lets only one run go at a time. `install.sh` and `build_flock.sh` make the lab. The plan, written before the runs,
  covers more cases than this one; its part about `die` is in `PLAN-die.md`. It predicted that `die` would fail, for another reason than the one above.
- `check.py`: recounts the table, the lists and the sentence about the kills from `runs/`, and fails if they differ from this file
  or from the issue. `python3 check.py`

Replacements in the files under `runs/`: `$LAB` the lab folder; `$REPO` the copy of this repository that the scripts ran from;
`$USER_HOME` my home folder; `$UID` my user number in a folder name; `<wall-NNN>` a local date and time as a text (the start time
of a process), the same number for the same text; `<token-NN>` a random token of a session, the same number for the same token.
Times in the event log had the local offset and are written in UTC. `beads.json` was also written again after it was cut down.
The scripts are unchanged.

Left out: databases, sockets, the homes of the runs, work and output folders, installs and binaries, the full event log and
supervisor output, the other records in the bead store (mostly Gas City's own periodic orders), process lists, the product's own
files.

## How to repeat

By hand: the steps are in the issue; to get the timing of these runs, kill the worker when its process is 25 s old. With the
scripts: put the `.py` files into `probes/gas_city/` of this repository, make a lab folder with the files of `install.sh` and
`build_flock.sh` under `scripts/`, run both, then `FL_GC_LAB=<lab folder> python3 probes/gas_city/run.py die` (and `die_ctl`).
I have not repeated the runs from a clean machine.
