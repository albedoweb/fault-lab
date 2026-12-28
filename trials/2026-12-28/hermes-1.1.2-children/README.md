# Hermes v1.1.2: which processes are left after `--max-runtime`, December 28, 2026 (UTC)

**These are trial runs, not counted, and not part of round 1 or round 2.** Scripted model, no real model, one Mac. A few runs show
that something happened; they are not a rate.

**What was asked.** A card has a time limit, and the limit ends the run. Which of four child processes live, who ended the
others, and which process groups are they in? [`RULE.md`](RULE.md) was written before the first run.

- Hermes Agent [v1.1.2](https://github.com/NousResearch/hermes-agent/releases/tag/v1.1.2), commit `d8778557`. macOS 26.7, arm64.
- One card with `--max-runtime 20s`. Dispatch tick 1 s (the default is 60 s).
- The first terminal call is `terminal(background=true)` and starts `background`. The second runs in the foreground: it starts
  `plain`, `own_pgroup` and `own_session`, then hangs. In the control it ends after 2 s and the card is completed.
- All four are [`child.c`](child.c). It writes down the pid that sent TERM, INT, HUP or QUIT.

## Result

| Child | Started by | 3 runs with the hang | Control, 1 run (card completed before the limit) |
| --- | --- | --- | --- |
| `plain` | foreground command, the command's group | gone, 3 of 3: SIGTERM, sent by the agent's `process_supervisor.sh` | alive |
| `own_pgroup` | foreground command, own group | alive, 3 of 3 | alive |
| `own_session` | foreground command, own session | alive, 3 of 3 | alive |
| `background` | `terminal(background=true)` | alive, 3 of 3, no signal written | alive |

The look was 11.73, 10.13 and 10.15 s after I saw the run end as `timed_out`. In the control it was 19.69 s after the card was
completed (10 s after the moment the limit would have struck).

**The retry.** In all three runs the card was claimed again in the second it timed out. At the look, the agent of the second run
was alive, and so were `background`, `own_pgroup` and `own_session` of the first. My scripted model holds the retry's first
request, so the retry started no commands of its own.

## How I read it

The first point of each pair is in the records; the second comes from reading the v1.1.2 source.

- The card's run ends as `timed_out`, and the event names the submitter's pid. The one signal `plain` got came from the agent's
  supervisor, not from the gateway. In the source, the dispatcher signals the submitter only; the agent sees it gone and exits;
  the supervisor then ends the process groups registered with it.
- In the control, the agent and its supervisor were gone at the look and `plain` was alive. In the source, the group of a
  foreground command that has finished is released (`terminal_backends/local.py`, `_wait_for_process`).
- `background` outlived the limit. In the source this is on purpose for a managed kanban worker:
  `terminal_backends/process_registry_ownership.py`, `_owns_job`, says such jobs are adopted by the next turn's worker. After a
  timeout it still runs beside the retry. Whether the retry adopts it was not tested.
- `own_pgroup` and `own_session` left the group that was registered, and nothing signalled them.

The tracker line for this is [#77862](../../../tracker/FINDINGS.md#hermes-77862).

## Limits

- Scripted model, dispatch tick 1 s, one Mac, three runs with the hang and one control.
- A SIGKILL cannot be written down by the child program.
- Whether Hermes cleans up later than the look was not watched. My harness stopped what was left after the look.

## What each number rests on

One folder for each run: `runs/c1` (control), `runs/h1`, `h2`, `h3`.

| Claim | File in each run folder |
| --- | --- |
| Alive or gone, pids, groups, when the look was made, the retry's agent | `alive.json` |
| Who sent which signal | `children.jsonl`; the sender's pid has its role in `alive.json` |
| `timed_out` or `completed`, the submitter's pid, the second claim | `events.json` |
| The command's own account of what it started | `ledger.jsonl`, `fault.json` |
| The processes of the run, sampled about every 0.2 s | `ps.jsonl` |
| Version tag, times, what my harness stopped at the end | `report.txt` |
| Hermes settings | `config.yaml` |
| The dispatcher's own count of spawns and timeouts | `dispatcher-log-lines.txt` |

The commit and the macOS version are not written in the run records; I read them from the install and from the Mac.

## Scripts, and what is changed or left out

`run.py` (one run), `series.sh` (control first, then three runs), `model.py` (the scripted model), `fw.py` (the foreground
command), `child.c`. They are as they ran and will not run from this folder: they expect my run queue in `../run-lock/` and the
installed Hermes in `../looks/04-hermes-silent-late/install`, which are not here. Build the child with
`cc -o build/child child.c`.

In the records, the folder that held the test's folder is written `$LAB`, my home folder `~`, the machine name `HOST`.
Start times in `alive.json` and `ps.jsonl` and the log lines are converted to UTC. Left out: Hermes's homes, work folders, raw
copies, the other logs, the sandbox file and the databases.
