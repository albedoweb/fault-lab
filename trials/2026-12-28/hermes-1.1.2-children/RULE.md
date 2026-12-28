# Rule of the recheck: Hermes v1.1.2 (d8778557), `--max-runtime` with four children. Written before the first run.

Question: after the card's time limit ends the run, which of four children live, who ended the others, which groups are they in?

## Setup
One card, `--max-runtime 20s`, scripted model on 127.0.0.1, dispatch tick 1 s (default 60), macOS. Terminal call 1:
`terminal(background=true)` starts a server (child `background`). Terminal call 2, foreground: `fw.py` F2 starts children
`plain` (no setpgrp/setsid), `own_pgroup`, `own_session`, then hangs (control: ends after 2 s, then `kanban_complete`).
All four are `child.c`: it writes the pid that sent TERM/INT/HUP/QUIT (`si_pid`, checked on this Mac with a shell `kill`).
Install: the lab's existing v1.1.2 (`looks/04-hermes-silent-late/install`), read only. Own sandbox: no outside network,
writes only into the run folder and two install lock files.

## Expected account (from reading the v1.1.2 source, not from a run)
1. The dispatcher SIGTERMs only the submitter (`kanban_db_dispatch.py`, `enforce_max_runtime`).
2. The agent sees the submitter gone within about 1 s and calls `os._exit(1)` (`gateway/session_kanban.py`, `_watch_submitter`).
3. The agent's owner-death supervisor gets end-of-file and sends TERM to the groups registered with it.
4. Registered: the foreground command's group (`terminal_backends/local.py`, `own_process_groups`). So `plain` ends, sender =
   the agent's supervisor.
5. Not registered: groups made by the command itself, so `own_pgroup` and `own_session` live.
6. Not registered either: a background job of a managed kanban worker (`process_registry_ownership.py`, `_owns_job`:
   `is_worker_process()`). So `background` lives. This differs from what one might assume ("the supervisor takes it").
7. Control: a finished foreground command's group is released (`local.py`, `_wait_for_process`), so all four live.

## Usable run
Run 1 ends with `timed_out` (control: `completed`, no `timed_out`), all four children logged their start, the check of who
is alive is made at least 10 s after the end and before the harness stops anything. A retry of the card gets no model
reply, so it starts no commands. Every run is kept and reported.

## What would make us wrong
A sender other than the supervisor, a child ending without a signal line, `plain` alive, or `background` gone.
