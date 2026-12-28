# Gas City 1.5.3 on Linux: the tmux version decides whether a crashing agent gets pauses (December 28, 2026)

Two trials, one per tmux version, not counted. Scripted agent, no model, no network. They follow the typed steps that `kyoto-bonsai` gave in
[a comment on gastownhall/gascity#10273](https://github.com/gastownhall/gascity/issues/10273#issuecomment-8143707362): a pool agent that kills itself after 25 s, every time.
That comment left one question open: why the starts have pauses on macOS and none on Linux. My earlier runs were on macOS with tmux 3.8a.

| Same container, 20 minutes | tmux 3.3a (Debian 12) | tmux 3.8a (built from source) |
|---|---|---|
| Starts of the agent | 37 | 17 |
| Pauses | none (longest gap 38 s) | 331 s and 330 s; a third had begun at the end |
| Dead session cleaned up | 36 times | never; 17 errors |
| Session record | 31 different ones seen, closed as `dead-runtime` | one, through all deaths; `context-churn` set three times |

In neither trial did the starts end after five, the documented default of `max_restarts`.

## Why, as far as I read the code at v1.5.3

- The numbers that lead to a pause are kept in the session record (`cmd/gc/session_reconcile.go`).
- Before they are read, Gas City clears away dead tmux panes. If that works, it closes the session record, and the numbers go with it (`cmd/gc/session_beads.go`).
  `kyoto-bonsai` had already written this half, from reading.
- The clearing asks tmux for the pane's process number. tmux 3.3a still gives it for a dead pane, tmux 3.8a gives nothing (`probe.txt` in both folders).
  Gas City then stops with `unexpected pane process state "1"` (`internal/runtime/tmux/tmux.go`), keeps the record, and the pauses come.

So the pauses come from a clearing that fails. The supervisor lines of my macOS runs hold the same error (`trials/2026-12-25/gascity-1.5.3-max-restarts`).

## What this does not show

- It is one trial for each tmux version, on arm64. The numbers are not a rate.
- The comment does not name its tmux version, so I do not know that this is the reason for their numbers. They had 22 to 27 starts in 20 minutes on x86_64, I had 37; I cannot explain that difference.
- Other tmux versions than these two, other Gas City versions, and the v2 reconciler were not tried.
- `max_restarts` was not set by hand here.

## Files

`PLAN.md`: written before the runs, with what would refute the idea; the second trial was added after the first had started, before it ran itself.
`tmux-33/`, `tmux-38/`: start times, versions, probe, the settings, `summary.txt`, and the supervisor lines about dead sessions. Left out: the full supervisor and event logs and the 5 s samples behind the session lines of `summary.txt`.
`harness/`, `Dockerfile`, `run.sh`, `run38.sh`, `DOWNLOADS.md`: how it ran. `faultlab-base` is a Debian 12 image with Python 3.12; `one_run.py` is a queue of mine that is not here.
`python3 check.py` recounts the starts, gaps and log lines of the table.
