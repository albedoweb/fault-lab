# Why does Gas City 1.5.3 start a crashing pool agent more often on Linux than on macOS?

Issue gastownhall/gascity#10273. Written before any run of Gas City in this folder.

## What the code says (tag v1.5.3, 586ec41)

- Counters live in the metadata of the session bead: `wake_attempts` (death < 30 s after wake, pause at 5),
  `churn_count` (death after 30 s and before 5 min, pause at 3); pause 5 min.
  `cmd/gc/session_reconcile.go:661-842`, `cmd/gc/session_types.go:314-385`, `internal/session/lifecycle_exits.go`.
- On every tick `cleanupDeadRuntimeSessionCorpses` runs BEFORE the reconcile (`cmd/gc/city_runtime.go:903,1331`).
  For a dead pane it calls `sp.Stop(name)` and, if that works, closes the session bead as `dead-runtime`
  (`cmd/gc/session_beads.go:3172-3300`). A closed bead takes its counters with it; the next start gets a new bead.
  If `Stop` fails, the sweep skips the session (`continue`), the reconcile then sees the death and counts it.
- `Stop` reads the pane with `#{pane_pid}\t#{pane_dead}` and requires exactly two fields
  (`internal/runtime/tmux/tmux.go:3386-3406`, called from `KillSessionWithProcessesExcluding`, `tmux.go:1256`;
  an error is returned by `teardownSessionProcessPlan`).

## Seen before this run (not part of the trial)

- Host macOS, tmux 3.8a, one dead pane made by hand: `pane_pid=[] pane_dead=1`. The output is then one field, `1`.
- Supervisor logs of our earlier macOS runs: `cleaning dead runtime session ...: observing pane before process
  snapshot: unexpected pane process state "1"`.

## H1 (main): the difference is the tmux version, not the kernel

tmux 3.8a (Homebrew) gives no `pane_pid` for a dead pane, so `Stop` fails, the bead stays and the counters grow.
The tmux of a Linux distribution (here Debian 12, 3.3a) gives the pid, so `Stop` works, the bead is closed and the
count is lost.

| Record | Confirms H1 | Refutes H1 |
|---|---|---|
| Probe: dead pane, distro tmux 3.3a, Linux | pid and `1` | empty pid |
| Probe: dead pane, tmux 3.8a built from source, same Linux | empty pid | pid and `1` |
| `supervisor.log` of the trial (3.3a) | `cleaned dead runtime session` + `closing session bead ... as dead-runtime` | `unexpected pane process state "1"` |
| Session beads, snapshot every 5 s | a new bead id for each start, closed with `dead-runtime`; counters never reach the limit | one bead lives through several deaths |
| Start times | no gap near 300 s | a 300 s pause |

## H2 (alternative): the sweep works on Linux too, or not, and something else resets the counts

If the log shows the sweep failing, or one bead survives but `wake_attempts`/`churn_count` go back to 0, or starts
pause in spite of closed beads, H1 is wrong or incomplete.

## Limits of this trial

- One 20-minute trial with the distro tmux. It does not run Gas City with tmux 3.8a on Linux: H1's other half
  (3.8a on Linux gives pauses) stays a prediction. The probe only shows what tmux itself prints.
- linux/arm64 here, x86_64 in the report we answer. Their tmux version is not stated.
- Steps: those of the comment of 2026-12-28T08:05Z, default `max_restarts`; `claude` is a do-nothing stub.
  Added around them: snapshots every 5 s. Network: none. Official release binaries of gc 1.5.3, bd 1.3.2, dolt 2.6.0.
- tmux 3.8a source is one download more than the task listed; it is used only for the probe.

## Changes after the trial started (2026-12-28, about 17:21 UTC)

- `gc bd list --all` leaves session beads out; the 5 s snapshot in `trial.sh` therefore holds only the work item.
  A second sampler (`harness/sessions.sh`, with `--include-infra`) was started by `docker exec` in the running trial,
  writing `sessions.jsonl`. The shakedown has no session records. `trial.sh` itself was not changed.
- `harness/summary.py` changed to read `sessions.jsonl`.
- Shakedown (3 min, same distro tmux): 6 starts, no pause, 0 `unexpected pane process state` in the log.
  It is not the trial.

## Second trial, written before it runs (lead, 2026-12-28)

Same image, same `trial.sh`, same 20 minutes; the only change is tmux 3.8a first in PATH (`run38.sh`).
`versions.txt` must say `tmux 3.8a`, else the trial is void.
- H1 confirmed: `unexpected pane process state "1"` in the log, one session bead lives through several deaths, and at least one gap near 300 s.
- H1 refuted: no gap near 300 s and beads closed as `dead-runtime`, as with 3.3a.
- Anything else: "not explained"; no third trial.
One trial per tmux version shows a cause in the code at work; it is no rate.
