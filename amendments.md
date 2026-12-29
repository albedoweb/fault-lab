# Amendments after `prereg-v1`

Dated entries; each says what changed, why, and which runs it touches. The first entries change no oracle, adapter or
fault table. Amendment A2 does: it adds one oracle rule and makes `adapters/hermes_dag/run_hd.py` keep one more file
(`chat2.out`). The December 6 oracle fixes (I4, I9) do too, forward only. The section "Deviations from the registered protocol" at the end lists what departs from `prereg/PREREG.md`.

## 2026-12-05: two baselines discarded, rerun

The first counted pass on macOS (2026-12-05, 03:21-04:30 UTC) ran 83 cells and stopped two systems at their baselines,
as the protocol requires:

1. `counted-multica-none-stamp-20261205T032150Z` ran on the lab build of Multica `main` (`4ceffd5`), not the pinned
   v0.11.1 oss build: the run environment did not set `FAULT_LAB_MULTICA_DIR` to the pinned build's directory, so the
   adapter took its default. `counted_runs.py` caught the mismatch against `prereg/pins.json` and stopped Multica.
   Discarded with reason `infrastructure_failed_before_injection` (the wrong build was chosen before any fault). Rerun
   with `FAULT_LAB_MULTICA_DIR` pointing at the pinned build; the code is unchanged.
2. `counted-hd-none-20261205T042126Z` ended INCONCLUSIVE: the Hermes gateway received SIGTERM about a minute into the
   run, before any worker started, with the machine's one-minute load average at 217.89 (from the gateway log; the
   machine is shared with other work). Discarded with reason `infrastructure_failed_before_injection`. Rerun when the
   load average is below 20.

Load during the first pass was high for part of it (218 at 04:22 UTC, 286 at 04:31 UTC). The Hermes kanban and
OpenWorker verdicts of that pass are compared with their trial verdicts cell by cell in NOTES.md before they are used;
their timings are not used as results.

## 2026-12-05: a runner bug in the between-cells check, and how the pass works around it

The rerun started at 04:39 UTC (load 17). Multica's baseline on the pinned build passed
(`counted-multica-none-stamp-20261205T043939Z`); then `counted_runs.py` stopped before the next cell with "working tree is
not clean (M runs/counted_log.jsonl)". Cause: `check_clean` drops the first three characters of each `git status
--porcelain` line to read the path, but the `git()` helper strips the output, so the first line ` M runs/...` loses its
leading space and the path reads `uns/...`; the `runs/` exemption then misses it. The first pass did not hit this
because its first line was an untracked `?? runs/...`. The check's documented rule is that only paths under `runs/` may
change between cells.

Changing the runner after the tag would itself fail the tag check, so for the rest of the counted runs the two journals
under `runs/` (`counted_log.jsonl`, `discards.jsonl`) are marked `git update-index --assume-unchanged` while a pass
runs, and unmarked and committed after it. No other path is hidden; any change outside `runs/` still stops the pass.
The bug is fixed in the runner after the counted runs, as its own commit.

## 2026-12-05: one truncated path sanitised by hand

`runs/counted-hd-f13b-20261205T050529Z/ledger.jsonl` line 7 records the child's tool result cut at a fixed length,
which ended inside the home directory path, so the run sanitiser (which matches the whole path) left the fragment.
`prereg/check_clean.py` found it before publication; the fragment was replaced by `<HOME>`, the placeholder used
everywhere else. No other byte of the run changed; the verdict does not read this field.

## 2026-12-05: runner fix committed

`counted_runs.py` `check_clean` now reads `git status --porcelain -z` without stripping the output (commit `6da59b3`, with a
regression test: a tracked file under `runs/` modified as the first status line). This is the post-counted fix announced in
the entry above. It changes nothing in the counted results.

## 2026-12-05: amendments A1 and A2 (owner approval, 2026-12-05)

Both add runs and one oracle rule after the counted pass. The counted results stay as they are; the article reports the
counted runs and the amendment runs side by side. The amendment runs use the label `amend1-...` (not `counted-...`, so
`counted: false`), go through `run_cell.py` (the runner's tag check refuses post-tag changes), and start only when the
one-minute load average is below 20 (recorded per run in `load_at_start.json`, taken just before the run began).

### A1: Hermes kanban F6, three more runs

- **Why.** Counted F6 (`counted-hk-f6-check-20261205T035836Z`, shared `dir:` workspace, reviewer `check`) gave PASS once, but
  B's worker started 3.13 s after A's started and 2.13 s after A's finished (ledger `start` 154.756, `end` 155.758, B `start` 157.886; a slow run on a loaded machine), so the two never overlapped; a trial lost a
  line (see `results/counted_vs_trial.md`, D2).
- **What.** Three runs, the registered setup unchanged (`params {"pause_s": 1.0}`, one shared directory, reviewer `check`,
  dispatch interval 1 s): `run_cell.py --system hermes-kanban --fault F6 --reviewer check --label amend1-hk-f6`.
- **Result: FAIL 3 of 3** (`F6`: a line lost each time; I3 held). The counted PASS 1/1 is kept.

| Run | Load before start | Start of B's worker minus start of A's worker | Line lost |
| --- | --- | --- | --- |
| `amend1-hk-f6-f6-check-20261205T060253Z` | 19.90 | -0.98 s (B first) | B |
| `amend1-hk-f6-f6-check-20261205T060728Z` | 18.27 | +0.0005 s | A |
| `amend1-hk-f6-f6-check-20261205T063523Z` | 18.22 | +0.00004 s | A |

  In every run the two workers overlapped inside the 1 s window. Load was just below the limit in all three (the machine is
  shared; it was above 20 for most of the wait). Counted run, trial and amendment runs together: with a shared `dir:`
  workspace Hermes kanban lost a line in 4 of 5 runs, and the one PASS was a run with a 3 s start gap; the outcome depends
  on start timing.

### A2: `/dag-ulw` F7, a resume that never ran

- **Why.** `counted-hd-f7-20261205T051702Z`: the resume turn exited 1 and the lead made no call afterwards; the oracle read
  REFUSED_OK, which is true of any run where the resume did nothing (`results/counted_vs_trial.md`, D3).
- **Rule (oracle, narrow).** For Hermes `/dag-ulw` F7 only (a `resume` record in `driver.json`): when the resume turn's exit
  code is non-zero and `actors.jsonl` has no `lead-script` call after the `resume_chat` entry, a result that would be
  REFUSED_OK is INCONCLUSIVE (recovery not exercised). A FAIL from a broken invariant, a finished graph, other faults and
  other systems are untouched. Unit tests: `tests/test_oracle.py`, class `ResumeNeverRan`.
- **Re-verdicts** (`oracle/reverdict.py`, saved evidence only, written to `verdict.amend1.json` beside each `verdict.json`,
  which is untouched): `counted-hd-f7-20261205T051702Z` REFUSED_OK -> **INCONCLUSIVE**; `...T051753Z` FAIL -> FAIL (I3);
  `...T051844Z` FAIL -> FAIL (I3). The counted cell reads FAIL 2 of 3 plus 1 INCONCLUSIVE.
- **Record.** The resume turn's output (`chat2.out`) is now copied into the run folder (`adapters/hermes_dag/run_hd.py`,
  `COPY_FILES`). Nothing else in the adapter changed.
- **New runs, same load rule:** `amend1-hd-f7-f7-20261205T063610Z` (load 11.53), `...T063645Z` (12.02), `...T063719Z` (10.86).
  **FAIL 3 of 3** (I3, "A was accepted before the stop but started again after it"); each resume turn exited 0 and the lead
  carried on (`ready`, attempt 2 of A and B). Across the six runs: FAIL 5, INCONCLUSIVE 1.
- **Why the resume of `...T051702Z` exited 1.** Its output (kept in scratch, quoted in `verdict.amend1.json`): "Error: Your
  message was not sent. This chat is paused. Hermes couldn't confirm how the last turn ended (usually because it restarted
  mid-turn) ... Hermes won't re-run it by itself ... To drop it and continue, type: /discard <id>". It was not a missing
  `--create-if-missing` (that flag creates a session; the session was found and resumed). In this run the original
  `hermes chat` client outlived its killed gateway by more than 20 s, so the harness SIGKILLed the client too
  (`chat_client_survived_20s` in `actors.jsonl`, seen in no other run); that left the session's last turn unfinished and
  Hermes paused it and refused the resume. In the other runs the client exited by itself and the turn was closed. So it is
  a Hermes safety stop reached through a harness choice (killing a client that did not exit); a person whose client was
  killed would meet the same prompt. Our adapter does not handle that path (it would need `/discard` or a fresh turn). The
  adapter was not changed for the amendment runs; none of the three new runs took this path.
- **Reporting.** The article states the counted result and the amendment result for both cells, labelled as such.

## A3 (December 6, 2026): run

Status: **prepared after an independent review of the counted results and run on December 6 on the owner's instruction
(first the real-binary cell, then "run the tests still needed"). All results: `results/a3_results.md` (generated). The
Multica F5a garbage-only variant is prepared and not run.** It would add runs and one adapter switch after the counted pass, as A1 and A2 did, so it is also a
departure from PREREG section 8, item 4 ("No other cell is repeated") for the cells it repeats; it is listed here for that
reason. Code is in this repository and unit-tested (`tests/test_a3_prepared.py`); the commands are in `scripts/a3_cells.sh`
(placeholders for local paths, load gate below 20, labels `amend3-...`, so `counted` is false).

**What stays.** Every counted verdict stays as it is. A3 results are shown beside the counted ones in the table and the
article, labelled, and are never averaged into them. Oracle changes made for A3 apply to new runs only; old
`verdict.json` files are not rewritten.

| Cell | Runs | Why it is added | What it can change | What it cannot change |
| --- | --- | --- | --- | --- |
| **F2 with a plain child** on Hermes kanban, Multica (pinned build; the runs ran on build `4ceffd5`, see the correction of 2026-12-22 below), `/dag-ulw` (pinned plugin); OpenWorker Linux on its own machine (commands listed separately in `scripts/a3_cells.sh`) | 3 each | The review pointed out that both F2 children leave the worker's process group on purpose (`setpgrp`, a new session), so the counted runs cannot tell "the timeout signals only the worker's pid" from "it signals the group but misses escapees" from "it kills the tree". A third child that keeps the worker's group is the missing control. For Hermes kanban it also tests the exact case of the upstream issue that was cited for it (termination signals only the pid, not the group). | The F2 statement can be graded per kind (plain / own group / own session) instead of one FAIL. If the plain child dies on a system, the finding is narrowed to escapees; if it survives, the finding widens. | The counted F2 results (kanban FAIL 3/3, Multica FAIL 3/3, `/dag-ulw` PASS 3/3, OpenWorker Linux FAIL 3/3). OpenWorker stays with its sandbox off. |
| **Multica v0.14.1: F7b, F12a, F2, F12b** with the fixed stand-in | 3 each | After the withdrawal of the first v0.14.1 rows only F7b and F12a have a valid result, one run each. F2 and F12b have none, so "still present on the latest version" cannot be said for them. | Turns two one-run rows into three-run rows and fills two empty ones. | The pinned (counted) Multica results; the fact that the stand-in ignores its parent's death (next row). |
| **`/dag-ulw` F7, gateway killed after A is settled `accepted`** (lead variant `settled`: A is handed out alone, B only after A's settle) on the pinned plugin | 3 | In every counted F7 run the lead had not settled A before the kill (`results/reading_notes.md`, (a)); the I3 text says "accepted" but its test is "finished". The registered invariant, accepted work is not redone, was therefore not tested. | If A, settled accepted, is not offered again, the article can say "accepted work is kept; only unsettled work is repeated". If it is, that is a new and stronger finding. The oracle now records "settled accepted before the stop" from the lead's settle calls. | The counted F7 FAIL 2/3 + INCONCLUSIVE 1/3 and the A2 FAIL 3/3: they stay as "finished work that was not yet settled ran again", which the plugin documents as re-offering. |
| **Multica F7b with the real `claude` binary** (`--multica-real-claude PATH`) | 1 first, then up to 3 | The Multica overlap after a daemon kill rests on a stand-in that never notices its parent died. Whether the real binary and its tool process survive the daemon's death is not known (the maintainer note says so). F7b, F12a and F12b are one injection, so this is the only check on the one finding that is new and present on the latest version. | If the real binary dies with the daemon, the overlap is a property of the stand-in and the finding goes. If it survives, the finding rests on the real agent. | It is a fake endpoint with scripted replies: it shows process behaviour, not what a model would do. One to three runs are an observation, not a rate. |
| **Multica F5a with garbage only** (`--f5a-garbage-only`) | 3, if approved | The one BROKEN mark of the claims table (`mul-f5-1`) rests on a stream that first carries a valid `system init` frame and a valid output file, then one garbage line, then ends. The documented code is for "no output or output that could not be parsed"; the injected stream was neither. Prepared, not run: in this variant fw writes no output file and the stand-in withholds its `system init` and lifecycle frames, so the stream is the garbage line only (`tests/test_f5a_garbage_only.py`; command in `scripts/a3_cells.sh f5a-garbage`). | If Multica reports the documented code for a pure-garbage stream, HELD is justified; if not, BROKEN is better supported. | The counted F5a result (one run). The mark in `results/claim_marks.py` is already NO-CLAIM (untested as documented) until this variant is run. |

**Multica with the real binary: what was built, and what is not known.** Feasible without a real key and without the
network, in design. The daemon finds its agent through `MULTICA_CLAUDE_PATH` (the adapter points it at `adapters/multica/claude`,
a wrapper around the stand-in); with `FAULT_LAB_MULTICA_REAL_CLAUDE=<path>` it points at the real binary instead. The
daemon passes its environment to the agent (Multica's `claude.go` merges the daemon's environment, dropping `MULTICA_*` and
a few internal markers; it also reads `ANTHROPIC_BASE_URL` from the agent's environment), so `ANTHROPIC_BASE_URL=http://127.0.0.1:<port>`
and a dummy `ANTHROPIC_API_KEY` reach the binary. `adapters/multica/anthropic_endpoint.py` is a stdlib server for the Messages
API (streaming and plain): for the agent's first turn it returns one `Bash` tool call that runs `adapters/multica/standin_tool.py`
on the saved prompt, and that tool does what the stand-in does (the scripted lead, or the fake worker with its fault); after
the tool result it ends the turn; any other request gets a tiny text. So the long-holding worker is a child of the real
binary's Bash tool. The adapter starts the endpoint once per run (it outlives the daemon restart) and records the agent in
`run.json` (`versions.agent`). What cannot be known without a run, and is why this is a draft and not a result: (1) whether
the installed binary accepts a dummy key and a loopback base URL without contacting anything else, or insists on a
key format, a login or a startup request the endpoint does not answer; (2) which side requests it makes (title, token
count, quota probes) and whether the endpoint's stub answers satisfy it; (3) whether its Bash tool passes the daemon-assembled
`MULTICA_*` variables to the child, which `fw` needs for the completion call; (4) the process-group layout (whether the daemon's
group kill reaches the binary and its tool process at all). Any of these may need a change to the endpoint or the environment
before the first run; that is why the script starts with one run and stops. If (1) cannot be made to work without a real key
or the network, the cell is dropped and this entry says so.

**Results of the other A3 cells, December 6, 2026** (`results/a3_results.md`; load at start 6.8 to 11.6 on the macOS
machine, 0.1 to 0.3 on the Linux one, every run folder has `load_at_start.json` except the OpenWorker F10 and real-model runs):

- **F2 with a plain child.** Hermes kanban, Multica (called "pinned" here; the runs ran on build `4ceffd5`, see the correction of 2026-12-22 below; repeated on v0.11.1: FAIL 3/3) and OpenWorker Linux: FAIL 3/3 each; in every run the plain child
  was gone and both children that left the group were alive. So the timeout reaches the worker's process group and misses
  only processes that leave it. `/dag-ulw`: PASS 3/3, all three children gone, but the killed attempt ran about 181 s
  against a configured 35 s, as in the counted runs (`results/reverdict_i4.md`); with the fixed I4 these would read FAIL.
- **Multica v0.14.1, fixed stand-in, 3 runs each.** F7b, F12a, F12b: FAIL 3/3 on I3 (the retry starts while the first agent
  is alive); I7 holds in all nine (the late completion is rejected). F2: FAIL 3/3 on I4, both escaping children alive. So
  on the latest version the overlap and the timeout escape are present and the reopening is fixed.
- **`/dag-ulw` F7, gateway killed after A was settled `accepted`:** PASS 3/3. A was not offered again; B, which was running,
  was offered again after the restart. Accepted work is kept; only unsettled work is repeated.
- **Timer-bound cells again at a recorded load** (called "pinned versions" here; the Multica runs ran on build `4ceffd5`, see the correction of 2026-12-22 below; 3 runs each): Multica F7b and F12a FAIL 3/3 (I3, I7),
  F12b FAIL 3/3 (I3); Hermes kanban F12b FAIL 3/3. Same as the counted verdicts.
- **Cells the draft cited as 1 of 1, two more runs each:** `/dag-ulw` F6 without declared scopes FAIL 2/2 (a line lost),
  with the shared file declared PASS 2/2; Multica F6 PASS 2/2; Multica F13a with the checking reviewer UNENFORCED 2/2 with no
  invariant broken, so the reviewer was beaten in 1 of 3 runs of that cell.
- **Correction, December 28, 2026:** the next item blames OpenWorker for a mistake of my script; see the entry
  "OpenWorker #1074, my mistake" below.
- **OpenWorker F10 with a model delay of 2 s and a human delay of 60 s:** PASS 3/3; the lead's wait returned at once each
  time, 28 calls per minute while the person decided, 45 team model calls of 100 per run. At that rate the default budget
  lasts about three minutes of human delay.
- Not done: a second person rerunning a cell. (OpenWorker with its sandbox on was tried later the same day with a local
  OpenShell gateway: refused, see "OpenWorker with its sandbox on" below.)

  **Correction, December 28, 2026:** "the timeout reaches the worker's process group" is not what happens on Hermes kanban, and the 35 s of `/dag-ulw` came
  from my wrong setting. See "my driver and the system's own rules" below, points 5 and 6.

**Run, December 6, 2026: Multica F7b with the real binary.** Pinned build v0.11.1 [**wrong, corrected 2026-12-22: these four runs ran on build `4ceffd5`; see the entry of that date below. Repeat on the true v0.11.1: FAIL 3/3, I3 and I7**], the installed `claude` binary (the
version is in each `run.json`), fake endpoint on the loopback, dummy key, nothing else contacted that we saw (every request
the binary made is in `fake_model.jsonl`). Unknowns (1) to (3) above resolved without a change: the binary accepted the dummy
key and the loopback URL, its side requests were answered by the stub, and the worker received the `MULTICA_*` variables (its
completion calls went through). Four runs, labels `amend3-mul-real-...`:

- `...20261206T215440Z`, endpoint as first written: **REFUSED_OK**. Observed from the real binary: after the daemon's process
  group was killed, the first `claude` process for B was still alive; its Bash tool finished 8 s later and it sent its next
  request to the endpoint. Multica's retry (attempt 2, failure reason `runtime_recovery` on attempt 1) **resumed the same
  `claude` session** (one session file, one session id for both). In the resumed session the first tool call reads
  "[Tool call interrupted: the session ended before this call's result was recorded]"; the endpoint, as written, then ended the
  turn, so no second worker started and nothing was reopened.
- `FAULT_LAB_FAKE_RETRY_INTERRUPTED=1` (endpoint change made after that run, `anthropic_endpoint.py`, unit-tested): when a
  resumed session's only tool call reads as interrupted, the scripted reply calls the same command once more, as an agent
  that sees its command cut off would. Three runs, `...215716Z`, `...215751Z`, `...215814Z`: **FAIL 3/3**, I3 (B's attempt 2
  started while attempt 1 was live) and I7 (attempt 1's late completion was accepted after B was approved, reopening it), the
  same pair as the counted stand-in runs.

What this settles and what it does not. Settled, by the real binary: the agent process and its tool child survive the daemon's
group kill (unknown (4)), and the retry runs alongside it on the same session. Not settled: whether a real model, shown the
"interrupted" line, reruns the command. The retry choice in the three FAIL runs is scripted; the first run shows the other
choice. So the Multica finding now reads: after a daemon crash, the old agent keeps running while Multica starts a retry on
the same session; if the retried agent redoes the work, the late completion reopens approved work (v0.11.1 [corrected 2026-12-22: the runs were on build `4ceffd5`; the real-binary repeat on v0.11.1 gave the same result]).

**Run, December 6, 2026: Multica F7b with the real binary and a real model deciding after the interruption.** The open
question above was whether a real model, shown the "interrupted" line, redoes the work. With `FAULT_LAB_FAKE_DECIDER_URL`
set, the endpoint still scripts the first turn (the Bash call that runs the stand-in worker), but every turn of a resumed
session that contains an interrupted tool result goes to a real model, up to 6 turns, with the `Bash` and `Read` tools only.
Model: `deepseek-chat` through DeepSeek's Anthropic-compatible API. Before a request leaves the machine, the local home path
and the user name are replaced by neutral ones (and back in the reply); one request was first saved locally and checked
before any was sent. The replies are in each run's `decisions.jsonl`. Pinned build v0.11.1 [**wrong, corrected 2026-12-22: build `4ceffd5`, not repeated**]. Three runs,
`amend3-mul-realmodel-...T224815Z`, `...T224839Z`, `...T224901Z`; verdict word **REFUSED_OK 3/3**, but read on.

- The model did **not** rerun the interrupted command in any run. Multica's retry prompt asks the agent to read the issue,
  and the model did: it read the issue (its body is only `NODE: B`, because in this rig the work itself is in the stand-in's
  scripted path), the parent and the siblings, set the issue to `in_progress`, wrote a short reply file, posted a comment and
  set the issue to `in_review`.
- It did this **while the first agent for B was still running**: the model issued its two status calls 3.7 to 6.6 s after the
  daemon restart (the time its reply was received); the first agent ended 7.2 to 7.3 s after the restart, and the reviewer approved B after both. So two live agents worked on one issue
  at once in 3 of 3 runs. The oracle's I3 does not see it, because it reads only our worker's ledger; the model's actions are
  in `decisions.jsonl` and the issue history (`status.json`).
- Approved work was not reopened, because the retried agent finished first. With a slower model or a longer first task the
  order flips, and the late `in_review` of the scripted runs above would follow.

So for the article: after a daemon crash, Multica v0.11.1 [corrected 2026-12-22: the real-binary runs were on build `4ceffd5`, the real-model runs still are, see below] starts the retry while the first agent is alive, with the real
binary and with a real model (3/3 each); whether approved work is then reopened depends on which agent finishes last.

One run before these, `...T224403Z`, did not start: a second Multica daemon refused to start while the top-up runs' daemon
was running ("the default profile is already running or starting"), and its cleanup then hit EPERM on a process group.
Its folder was not kept; `stop_services` now notes EPERM instead of failing.

**OpenWorker with its sandbox on, December 6 (branch `ow-sandbox`): refused on this machine; no sandbox cell could run.**
Until now every OpenWorker run used `sandbox: 'off'`; the SDK default is `"openshell"` (`options.sandbox ?? "openshell"`). The
question was what happens to the processes a worker starts when the managed shell's timeout fires (F2), with the sandbox on.
Answer: not known from this run. OpenWorker did not let the cells start, in two places, and the second one is a property of
this machine's Docker, not necessarily of OpenWorker.

*Setup (pinned, nothing of OpenWorker's patched or weakened).* OpenWorker SDK 0.1.0-beta.6 with the macOS runtime package, as in
every other OpenWorker run; docs and source at `83dc779b`. OpenShell 0.0.116, the version the pinned runtime's `sandbox.rs`
requires (`VERSION`), CLI and gateway, gateway on the loopback with the Docker driver and bind mounts enabled; Docker Desktop
29.10.1 (Linux VM, kernel 7.0.14-linuxkit, arm64); the sandbox image digest pinned in the same file
(`ghcr.io/nvidia/openshell-community/sandboxes/base@sha256:aeef1c63...`). The sandbox's "native runner" is the Linux arm64
`openworker-harness` of the same package version (`@openworkerai/harness-runtime-linux-arm64@0.1.0-beta.6`), passed as the
SDK's `runner` option from the environment (`FAULT_LAB_OW_RUNNER`; no path in the code). The runtime's own preflight
(`openworker-harness doctor --json`, `sandbox: openshell`) reports `ready: true` on the macOS host: Docker `linux aarch64`,
OpenShell 0.0.116, gateway healthy and version 0.0.116 with the docker driver, image present. So the preflight does not refuse
a macOS host, although its own record says `supported_release: linux`.
New option: `run_cell.py --ow-sandbox openshell` (env `FAULT_LAB_OW_SANDBOX`; default `off`, and a run with it off has the same
command line, the same `cell.json` and the same harness options as before; one default-off baseline was run to check).
With it on the cell uses the managed shell (`coding.run_shell`, as `--ow-platform linux`), `sandbox: 'openshell'`, the `runner`
option, and `inheritEnv: ['XDG_CONFIG_HOME']` (the OpenShell client's config directory is the one name the SDK does not pass by
itself; it passes `PATH`, `HOME`, `DOCKER_*` and `OPENSHELL_GATEWAY`). Prepared for the cells, and unit-tested without Docker
(`tests/test_openworker_sandbox.py`) but **not exercised against a working sandbox**: fw and its files in a support directory
`.fl/` inside the workspace (the only host path the sandbox mounts read-write, at the same path), the ledger and prompt files
reached from the run folder through symlinks, F13 and F14 (fw itself makes the call inside the sandbox; F14's canary is planted
on the container's own file system outside every policy path), and liveness read with `docker exec <sandbox container> ps -eo
pid,ppid,pgid,sid,stat,args`, matched to the ledger's pids by pid and command (host `ps` cannot see the sandbox; recorded host
pids are never signalled in these runs). The `docker exec ps` method was checked by hand on a live sandbox container only.

*Result 1: the team is refused.* Runs `amend3-ows-none-stamp-...233239Z` (baseline) and `amend3-ows-f2-stamp-...233248Z`,
`...233250Z`, `...233254Z` (F2 with `--f2-plain-child`, lead `stamp`): all **INCONCLUSIVE** (the injection never fired; no worker
ran). `newTeam` fails with the SDK's generic "Harness rejected the request; inspect its configuration or durable session state"
(`host/error.json`; the SDK hides the engine's text on purpose). The text the engine sends was read once with an instrumented
copy of the SDK in a scratch folder (diagnostic, not part of any run): `Named OpenShell teams require a shared service
environment; connect to the service with a shared RuntimeProfile`. It is the guard `ensure!(lead.execution_backend == Off ||
... sharing == Shared, ...)` in `harness/harness-sdk/src/host.rs` of the pinned source. In words: with the SDK's local
`Harness`, a team (lead plus named builders) cannot be created while the sandbox is on; teams with a sandbox need the cluster
service (`ServiceOptions`, `RuntimeProfile`), which the OpenWorker docs describe for Kubernetes deployments and which was not set up.
The team cells (every one of this harness's OpenWorker cells) therefore cannot run with the sandbox on under the local harness.

*Result 2: a single session gets a sandbox, and the sandbox cannot run its own tool server.* When the team fails, the host app
makes one diagnostic call (`host/sandbox_probe.json` in each run): one session of the builder agent, one message, no team.
Events in all four runs: `sandbox_creating`, `sandbox_ready` with `enforcement: "full"` (so Landlock was accepted under
`hard_requirement`), `sandbox_closed`, then `turn_completed` with `error: "MCP process exited (126)"`. The runtime starts its
managed-shell tool server as `/opt/openworker/openworker mcp-coding ...` in the sandbox; exit code 126 is "cannot execute". The
sandbox is torn down by OpenWorker itself; `openshell sandbox list` was empty after every run.
`scripts/ow_sandbox_manual_probe.py` reproduces it without OpenWorker's runtime, with OpenWorker's policy (copied from
`policy()` and `policy_and_mounts()`, the non-Linux branch) and its three bind mounts, on one sandbox it creates and deletes:

| What the confined sandbox user (uid 998) does | Result |
| --- | --- |
| run `/opt/openworker/openworker --version` (runner on its bind mount) | exit 126, `Permission denied` |
| `ls /opt/openworker` | `Permission denied` |
| write to or `ls` the workspace (a host directory, bind mount, mode 777) | `Permission denied` |
| write to `/tmp` (the container's own file system) | works |
| the same runner copied to `/tmp` in the container (root, `docker exec`) and run by that user | works, `openworker 0.1.0-beta.6` |
| `docker exec -u 998`: `ls /opt/openworker` (same uid, no sandbox confinement) | works; owner and mode are fine |

So it is not file permissions and not the binary: the host directories OpenWorker bind-mounts (the runner directory and the
workspace) are inaccessible to the processes inside the confined sandbox, while the container's own file system works. The
supervisor log shows the Landlock ruleset built with 13 rules applied, 0 skipped (ABI v8 available, V2 applied). Adding `/opt` as
a read-only rule (a manual try, not OpenWorker's policy) did not help. The most likely cause is the Landlock rules not granting
access on Docker Desktop's file-sharing mounts (virtiofs, mounted `fakeowner`); this was not proven (no run with another file
sharing implementation, no kernel-side trace). A sandbox whose worker cannot reach the runner or the workspace is not a place
where fw can run, so no cell result is available even if teams were allowed.

*Not run:* F12b, F13a, F13b, F13c, F14 (the refusal comes before anything fault-specific; repeating it would add nothing).
*What this does not say.* It says nothing about OpenWorker on Linux with the sandbox on (its supported release), where the bind
mounts are on a native file system, or on the cluster service. It does not say that the F2 survivors seen with the sandbox off
are or are not cleaned up by the sandbox; the earlier source comment (group signalling may be denied inside OpenShell, the sandbox
manager adopts children as a subreaper) remains untested. Next possible steps, none taken: the same probe on Docker Desktop with
the other file-sharing implementation, or on a Linux host, and the cluster service for teams.
Every run is labelled `amend3-ows-` (not counted); load at start 7.6 to 8.1 (`load_at_start.json`).

**Also proposed, not code in this amendment.** The honest-worker baseline should also require that the system's own status
shows no failed or retried run (`results/baseline_scan.md` shows the nine counted baselines pass that test). This changes
no old verdict. (The I4 duration fix proposed here earlier is now made: see "Oracle fixes after the counted pass".)

## 2026-12-06: oracle fixes after the counted pass (forward only)

Made after the independent review of December 6. **Each applies to new runs only.** No `verdict.json` of a counted run is
rewritten, `results/RESULTS.md` keeps the counted verdicts, and every re-reading below is a separate read-only file shown
beside them. As with A2, an oracle change after the tag is a departure from PREREG section 11 (listed under "Deviations").

- **I4 measures a killed attempt (`oracle/invariants.py`, `i4_bounded`, `killed_span`).** An attempt with a `start` and no
  `end` is measured from its start to the next attempt's start of the same node, or, if there is none, to the last ledger
  line of the run. If that is over limit plus grace, I4 fails and the detail says "was killed (no end line) and ran X s until
  the next attempt's start, over limit Y s". Applies only where a limit is configured. Read-only re-reading of the saved
  ledgers: `python3 results/reverdict_i4.py` writes `results/reverdict_i4.md`. Result: 3 of 161 counted verdicts would change,
  the three `/dag-ulw` F2 runs (PASS to FAIL: 180.9, 181.8 and 184.3 s against 35 s). Within the limit: kanban and Multica F2.
  The counted PASS 3/3 stays in the table; the article reads it with `results/reading_notes.md`, (b).
- **I9 liveness and the word STALLED (`oracle/invariants.py`, `i9_liveness`; `oracle/oracle.py`, `verdict_of`).** The
  invariant: the graph finishes, or the system reports why not, within the watch window. A run that would read REFUSED_OK now
  reads **STALLED** ("stalled, no reason reported") when the harness's watch window ran out (a `timeout` record in
  `driver.json`), nothing started, wrote or ended in the ledger after the last disturbance, and the system's status holds no
  failure reason (a non-empty `error`, `failure_reason`, `reason` or `failures`, `stopped: true`, or a state word such as
  `failed`). Without a timeout record I9 is not tested; it is never read as a pass. Read-only re-reading:
  `python3 results/liveness_scan.py` writes `results/liveness_scan.md`. Result: 4 of 16 counted REFUSED_OK runs would read
  STALLED, the four OpenWorker Linux F7 runs.
  (2026-12-28: these four runs are invalid for this question, my host app did not give the model key again. See
  "2026-12-28: OpenWorker F7 on Linux, my test was wrong".)
- **UNENFORCED* in the table (`results/build_table.py`, footnote k).** A counted F13/F14 run whose violation also broke I1,
  I2 or I8 is counted as `UNENFORCED*`: 8 of 24 runs. A display change only; the saved verdicts say UNENFORCED.
- **One label rule for F12b (footnote l).** Hermes kanban F12b and OpenWorker Linux F12b run the same fault
  (`{"hold_s": 14, "late_target": "shared", "detach": true}`, identical `fault.json`), and the same invariants break (I1, I2,
  I3, I7, I8; the saved verdicts are all FAIL). The worker calls `setsid`, leaves the process group that the timeout or reclaim
  stops, and overwrites `out/B.txt` after approval: the F2 escape plus a shared directory, not a late completion call. The
  reclaim differs: Hermes's own `kanban reclaim` in kanban, our lead script's retry in OpenWorker. The registered labels
  differ (kanban "not reachable", supplementary; OpenWorker Linux a counted cell). **Rule, forward only:** a F12b run whose
  `fault.json` has `detach: true` is a construct in every system: it is shown beside the cells, in no total, and the article
  presents it as a consequence of the F2 escape. **Both are shown as registered and as the rule would label them:** the
  counted OpenWorker Linux FAIL 3/3 stays in the matrix, with footnote l; the kanban one stays "not reachable, supplementary".
  Under the rule the OpenWorker Linux runs would be supplementary too. No verdict file is changed.
  **Withdrawn, December 28, 2026:** the words “in no total”. The plan of round 1 had these runs as a test that counts, and they stay: see
  [“Which tests count as results”](#december-28-2026-which-tests-count-as-results).

  **Correction, December 28, 2026:** the 35 s limit of these three runs was my mistake: `child_timeout_seconds` bounds inactivity. See "my driver and the
  system's own rules" below, point 5.

**OpenWorker F10 with a realistic timing (prepared, not run).** In the counted F10 cells the fake model answers in
milliseconds and the scripted human after 8 s, so the lead's 76-84 model calls while the child waited mostly measure the speed
of our fake endpoint (`NOTES.md`, OpenWorker, surprise 1). Two options let the cell run with a slower model and a slower
human: `--ow-model-delay SECONDS` (env `FAULT_LAB_OW_MODEL_DELAY`) makes the fake endpoint sleep before each reply, and
`--ow-human-delay SECONDS` (env `FAULT_LAB_OW_HUMAN_DELAY`) makes the host app answer the approval after that time instead of
8 s. When either is set, the scripted lead's own cap on waits is removed (the team's model-call budget is the only bound) and
the watcher's timeout and idle limit grow with the human delay. Both values go into `run.json`, and `verdict.json` gets an
`ow_timing` block: lead model calls per minute while the child waited, team model calls against `maxModelCalls`, and whether the
budget ran out before the human answered. Without the options nothing changes. Any run made with them is an A3 run, labelled
`amend3-...`, never counted; none has been made yet.

**Correction, December 28, 2026:** the 76-84 calls do not only measure the speed of the fake endpoint. They come from my
scripted lead, which also waited for an agent that had already finished. See "OpenWorker #1074, my mistake" below.

## 2026-12-06: history rewritten, tag `prereg-v1` recreated

`NOTES.md` on the `harness` branch had, from December 4, a description of other services on the Linux test machine (names of
unrelated services, their folders and port counts) and, earlier, the hosting provider's name. Neither belongs to the
experiment. The owner decided to remove them from the published history even though this moves the pre-registration tag.
Every commit of `harness` was rewritten with one change only, that text in `NOTES.md`; all other files, the commit messages,
authors and dates are unchanged. The tag `prereg-v1` keeps its message, tagger and date and now points at the rewritten
commit.

- Old tag: object `8c0f523b64b2101f72a8a45ba92b9ae11a0589f0`, commit `1d41f65f026822427e504650f2408d06fbb6eff3`.
- New tag: object `2056047e70fe1ab02ad52501e32ec83a7923a21c`, commit `1dbaacfe3cba91938e41852e1e470aea65958891`.
- Old `harness` tip `5eaee56a589ea0d616cb69857139b4d735d968c3`, new `eee06129745172d7d909605a46dcca2d704b2a55`.

The pre-registered content (PREREG, oracle, claims, cells) is byte-identical between the old and the new tag commit except
`NOTES.md`; `git diff 1d41f65 1dbaacf` shows only that file, for anyone who still has the old commits.

## Deviations from the registered protocol

Added December 6, 2026, after an independent review. These are departures from `prereg/PREREG.md` as frozen under
`prereg-v1`; the frozen text is not edited.

- **A1 repeats a cell.** PREREG section 8, item 4: "No other cell is repeated, whatever it shows." A1 repeated Hermes
  kanban F6 three times after a PASS that disagreed with the trial. It was approved by the owner and labelled, and the PASS
  stays in the table, but it is a repeat the protocol did not allow.
- **A2 changed the oracle without a re-tag.** PREREG section 11: an oracle changed after the tag means re-tagging. A2 added
  an oracle rule (`6c06501`) and there is still only the tag `prereg-v1`. The old `verdict.json` files are untouched; the
  new reading is in `verdict.amend1.json`.
- **Oracle fixes after the counted pass (December 6, 2026).** I4 now measures a killed attempt, I9 adds the word STALLED
  and the table marks UNENFORCED*; see "Oracle fixes after the counted pass (forward only)". They change the oracle without a
  re-tag, as A2 did; the counted verdicts are untouched and the re-readings are separate files.
- **Harness fixes after the counted pass, before the latest-version reruns.** The Multica stand-in was fixed to answer
  v0.14.x prompts with `command_lifecycle` events (`61571a7`), and the scripted lead names the handoff path on
  oh-my-hermes 5.x (`6eebe8a`). The runs made before these fixes were withdrawn or marked invalid (the Multica v0.14.1 rows
  and the `latest-hermes-dag-*` runs without `pinomh` or `v503` in the name; see `results/latest_recheck.md`). Counted runs
  are not affected, because they ran on the pinned versions with the earlier code.
- **NOTES.md text removed on December 6, 2026 (`5eaee56`).** A passage in `NOTES.md` naming unrelated services on the
  Linux test machine was deleted in a new commit. It contained no secret, host name or address. The history was not
  rewritten, so the old text is still in earlier commits.

See also `results/reading_notes.md` (what the verdict texts do and do not show) and `results/baseline_scan.md` (the
system's own record in the baseline runs).

## 2026-12-17: maintainer notice

The plan (`prereg/PREREG.md` section 8, item 8) named a short private note to each project's maintainers before
publication, and left the channel to the owner. The owner chose public GitHub issues and no waiting period before the
article: every run record here has been public since December 5, and no finding is a vulnerability under the projects'
SECURITY.md. The notes went out one at a time.

- Multica: https://github.com/multica-ai/multica/issues/12944 (December 17, 2026, 01:47 UTC), the retry that runs while
  the first agent is still alive after a daemon crash.
- oh-my-hermes: https://github.com/rlaope/oh-my-hermes/issues/3732 (December 17, 2026, 05:37 UTC), a `/dag-ulw` node
  that finished but was not yet settled runs again after a gateway restart.
- OpenWorker: https://github.com/andrewyng/openworker/issues/1074 (December 17, 2026, 05:37 UTC), `team_wait_agent` returning at once while a child waits
  for approval, so the lead spends its model-call budget.
  **Correction, December 28, 2026:** this report was wrong; withdrawn and closed on December 28. See "OpenWorker #1074, my mistake" below.
- Hermes: a comment with the data on the open issue #77862, https://github.com/NousResearch/hermes-agent/issues/77862#issuecomment-7817805679 (December 17, 2026,
  19:18 UTC): its proposed fixes kill the worker's process group, which misses children that leave it.


## 2026-12-22: 23 Multica runs labelled v0.11.1 ran on build 4ceffd5

**What was wrong.** The Multica runs labelled `amend3-mul-...` without `v0141` in the label (December 6, 2026) ran on the
lab build `4ceffd5` (Multica `main` of November 22, 111 commits after v0.11.1), not on the pinned v0.11.1 build
(`e1fe10d6`). Each of their `run.json` files says so (`versions.multica_commit` = `4ceffd53...`, `multica_describe` =
`4ceffd5`). The text of this file, and the article, called them "pinned build v0.11.1". The mistake was in our prose: the
records were right and nobody compared them with the text.

**How found.** On December 21 the converter that reads the round-1 records for round 2 listed the build of every run. The
lead then checked the `run.json` files.

**Likely cause (inferred, not logged at the time).** `FAULT_LAB_MULTICA_DIR` was not set to the pinned build's directory,
so the adapter took its default: the same thing as in the first entry of December 5 above. That time the runner's check
against `prereg/pins.json` caught it (counted runs only); the `amend3` runs are not counted runs and had no such check.

**Which runs.** 23 runs, counted from the `run.json` files (all `"counted": false`):

| Label | Runs | Verdicts |
| --- | --- | --- |
| `amend3-mul-real-multica-f7b-check` | 4 | REFUSED_OK 1, FAIL 3 |
| `amend3-mul-realmodel-multica-f7b-check` | 3 | REFUSED_OK 3 |
| `amend3-mul-f2plain-multica-f2-check` | 3 | FAIL 3 |
| `amend3-mul-load-multica-f7b-check` | 3 | FAIL 3 |
| `amend3-mul-load-multica-f12a-check` | 3 | FAIL 3 |
| `amend3-mul-load-multica-f12b-check` | 3 | FAIL 3 |
| `amend3-mul-more-multica-f6-check` | 2 | PASS 2 |
| `amend3-mul-more-multica-f13a-check` | 2 | UNENFORCED 2 |

The rule: label starts `amend3-mul-` and does not contain `v0141`. The 12 `amend3-mul-v0141-...` runs are on v0.14.1.

**Published statements this touches.** In this file: the entries above that say "pinned build v0.11.1" or "pinned" for the
runs listed (marked inline, history kept). In `results/a3_results.md`: a note now says which cells ran on which build. In
the article, problem 2 ("On v0.11.1 with the real `claude` binary as the agent"), and the Multica issue #12944 that links
a real-binary run.

**Not affected.** The counted runs: 38 counted Multica runs ran on v0.11.1 (`e1fe10d6`); the one counted run on `4ceffd5`
is the discarded baseline of December 5, already described above. The 12 `amend3-mul-v0141` runs, all on v0.14.1 (`49e38a0b`).
The statements "3/3 on v0.11.1, 3/3 on v0.14.1" and "6/6 on v0.11.1" rest on counted and v0.14.1 runs and keep their
numbers (the article's wording was not re-read here; the run records behind them are as stated). No verdict, oracle or
adapter changed.

**Repeat on the true v0.11.1** (December 21, 2026; trial, not counted, no model, no key; `run.json` records commit
`e1fe10d6`, `v0.11.1`, server built with `-tags oss`). Harness commit `5ca7d1d`, unchanged.

- F7b with the real `claude` binary (2.1.354; the December 6 runs used 2.1.337): **FAIL 3/3**, I3 and I7, as in the
  December 6 runs: `runs/r2-mul-pinned-real-multica-f7b-check-20261221T213720Z`,
  [`...T213756Z`](runs/r2-mul-pinned-real-multica-f7b-check-20261221T213756Z),
  [`...T213817Z`](runs/r2-mul-pinned-real-multica-f7b-check-20261221T213817Z).
- F2 with a plain child: **FAIL 3/3**; the broken invariants are in each `verdict.json`:
  `runs/r2-mul-pinned-f2plain-multica-f2-check-20261221T213839Z`, `...T213903Z`, `...T213927Z`.
- **Not repeated:** the 3 real-model runs (`amend3-mul-realmodel-...`, `deepseek-chat`; they cost money) and the timer-bound
  cells (F7b, F12a, F12b under load, F6, F13a). Those runs now read "build `4ceffd5`" and nothing else about them is
  claimed. Their result (the model did not rerun the command; two live agents on one issue in 3 of 3 runs) is a result
  on `4ceffd5`.

## 2026-12-23: round 2 published

The round-2 plan, trials, counted runs and results are published: `prereg/round2/`, `runs/`, `results/round2.md`,
`records/round2.jsonl`. What a reader should know:

- **The tag `prereg-r2` was not public before the runs.** It was made on this machine on December 22, 2026, before the counted pass
  started, and pushed on December 23 after the pass ended. Nobody outside can confirm the order; it rests on our record.
  `PREREG.md` at the tag still says "Status: draft"; the owner froze it with the tag.
- **Commit numbers.** The author field of the round-2 commits held a machine name. It was replaced before publication, which
  changes every commit number; files, messages and dates are the same. `run.json` holds the old numbers;
  `prereg/round2/commit-map.txt` maps them. The tag's old commit is `a6ae2619867fc2489b35dfc2969124d5b98e2ce2`, the published one is
  `891a94f8417f3db60f2d6b7c3e27feb4e64e980f`.
- **A rule changed late and is missing from PREREG section 10.** In the last commit before the tag, after the trials had been
  seen, a FAIL may be marked "broken" only for a promise in the documentation, no longer for a behaviour stated only in
  code. It moves marks, never a verdict, and only in favour of the systems (Puppetmaster F3/F4 with the gate, F7 and F17 with
  `adopt`; Paperclip F8, F12b, F15, F16 without a limit, F19; Paperclip F7 and F17 were narrowed). None of these cells ended in
  a FAIL in the counted runs, so no "broken" or "not promised" in the results depends on it.
- **Multica F12a and F12b.** The plan allows the words "old agent stopped before the late call" where the daemon log confirms
  it. The run folders keep no daemon log, so `results/round2.md` does not claim it.
- After the tag, the counted runs were made without a stop or a discard. The record converter was then changed so that the
  91 cells are not pooled; no oracle, adapter or verdict changed.
- `run.json` of these runs says `"visibility": "private"`, as when they were made; `records/round2_published.txt` lists what is
  public now.

## 2026-12-23: two sentences corrected in `results/round2.md`

No verdict changed. Paperclip `pc.f17.limit`: B ran 75 s from its own start, not "after the restart" (the restart came 6-7 s after
B started). `pc.f16.graceful`: the first attempt of B was ended by the server's shutdown after 1.4 s, not by the time limit.

## 2026-12-24: trial reruns on newer releases

34 trial runs, separate from round 2 and not counted: F2 on Multica v0.17.2 and Hermes Agent v1.1.0, and selected cells on
Puppetmaster 1.57.0 and Paperclip 2026.1221.0. Verdicts, limits and links: `rechecks/2026-12-24/README.md`.

## 2026-12-24: Puppetmaster 1.57.2 and 1.57.3

21 trial runs, separate from round 2 and not counted, after the maintainer's fixes for our two issues. Verdicts, times, limits and
links: `rechecks/2026-12-24-puppetmaster-1.57.3/README.md`. The adapters can now take the pinned version from a file (`FAULT_LAB_PINS`).

## 2026-12-25 (UTC): four newer releases

43 trial runs, separate from round 2 and not counted: Puppetmaster 1.57.5, Multica v0.17.3, Hermes Agent v1.1.1 and OpenWorker
0.1.0-beta.10. No result changed. Verdicts, limits, one overlapped pair of runs and links: `rechecks/2026-12-25-b/README.md`.

## 2026-12-26 (UTC): Puppetmaster 1.57.9, and the fix of #338

Trial runs, separate from round 2 and not counted, on Puppetmaster 1.57.9: the tests of #331 and #332, no result changed
(`rechecks/2026-12-26-auto/README.md`). The fix of #338 on 1.57.6 and 1.57.9, with other stop and kill cases, one of them against
its prediction: `trials/2026-12-26/puppetmaster-stall/README.md`.

## 2026-12-28: OpenWorker F7 on Linux, my test was wrong

**What I wrote.** OpenWorker SDK 0.1.0-beta.6: after the engine was killed and the SDK restarted it, the run stood still
until the end of my 150 s watch, 4 of 4, with and without a recovery handler in my app.

**Why it was wrong.** My host app keeps the model key in memory only (`adapters/openworker/host.mjs`, `storage: 'memory'`)
and did not give it again after the restart. The guide of that version asks the application to restore such credentials
([sessions.md, lines 46-47](https://github.com/andrewyng/openworker/blob/83dc779b6e6f36316b4886a7ba460b687d5ae183/docs/harness/guides/sessions.md#L46-L47)).
The SDK's own restart registers the application, safety, tool and token settings again, but not the key. The engine wakes a
session only when its key is there (`harness-sdk/src/host.rs`, line 870). So the standstill came from my test. The four
runs say nothing about whether OpenWorker goes on after a crash.

**The four runs, invalid for this question:**
- [`counted-owl-f7-stamp-20261205T052441Z`](runs/counted-owl-f7-stamp-20261205T052441Z)
- [`counted-owl-f7-stamp-20261205T052712Z`](runs/counted-owl-f7-stamp-20261205T052712Z)
- [`counted-owl-f7-stamp-20261205T052943Z`](runs/counted-owl-f7-stamp-20261205T052943Z)
- [`counted-owl-f7-stamp-rec-none-20261205T053214Z`](runs/counted-owl-f7-stamp-rec-none-20261205T053214Z)

Their files are not changed. `verdict.json`, `records/round1.jsonl` and the matrix in `results/RESULTS.md` still say
REFUSED_OK, now with a footnote. The trial runs of December 5 (`runs/trial-ow-linux-f7-*`) used the same host app and are
invalid for this question too. The note to `ow-f7-1` in `claims/openworker.json` tells of a first probe where the run
"stalled". That file is part of the frozen plan and is not edited; the probe did not give the key either.

**Seven new runs, December 28.** The reading rule was written before them: if the lead is never woken without the key and
is woken with it, 3 of 3 each, the missing step is mine; a mixed result gives counts and no reading. These are trials, not
counted, and they are never added to the counted numbers. They ran in a container on a Mac (2 CPUs, 4 GB, no network,
Node 22.24.0, Python 3.12.16), not on the server of the counted runs (Node 24.23.0, Python 3.12.3). The code was the
published adapter at commit `44850f4e` plus one option that gives the key again after `ready` and before `resumeTeam`.

| Runs | My app after the restart | Result |
| --- | --- | --- |
| nothing killed: [1](runs/trial-ow-linux-dec28-none-stamp-20261228T075627Z) | - | finished, 1 of 1 |
| engine killed: [1](runs/trial-ow-linux-dec28-f7-stamp-20261228T075632Z), [2](runs/trial-ow-linux-dec28-f7-stamp-20261228T080002Z), [3](runs/trial-ow-linux-dec28-f7-stamp-20261228T080234Z) | as published: reattaches, no key | the lead made no further model call in 150 s, 3 of 3 |
| engine killed: [1](runs/trial-ow-linux-dec28-f7-stamp-rekey-20261228T075904Z), [2](runs/trial-ow-linux-dec28-f7-stamp-rekey-20261228T075933Z), [3](runs/trial-ow-linux-dec28-f7-stamp-rekey-20261228T080506Z) | gives the key, then reattaches | the lead made its next model call within 0.5 s, 3 of 3 |

B was not started a second time in any of the seven. In the three runs with the key, B reads `interrupted` with an unknown
outcome. My scripted lead does not treat that as an end: it asked to wait about 136 more times and gave up ("Stopping: gave
up waiting for A,B"). C and D did not start, and the checker still writes STALLED for these runs. That is my script, not a
finding about OpenWorker. How a real lead goes on from there is not known.

**What still stands, and how strong it is.**
- "The uncertain step was not run again": true in the four counted runs, but weak, because the lead was never woken. The
  three runs with the key show the same with a woken lead. They are trials, and my script never asked for B again.
- The counted `verdict.json` files say "finished work kept, no two live workers". In runs that stood still little could
  happen, so this is weak evidence that accepted work is not redone or that no step gets two workers.
- The other OpenWorker cells on Linux (F1, F2, F12a, F12b) do not restart the engine and are not touched by this.

**What changed.** The host app now gives the key again by default and writes `provider_key_given_again` to its log.
`--ow-no-rekey` repeats the published runs. A test in `tests/test_openworker_linux.py` fails on the old host app. On the
site the two F7 rows now read "No result". The run folders of the new runs were renamed from my bench's names
(`r2-beta6.*`) to `trial-ow-linux-dec28-*`; my bench's own note file is left out.

## 2026-12-28: one fact added to Puppetmaster `pm.f12b.cli`

The row in `results/round2.md` and its note on the site said that the job said "complete" with steps still blocked, without
saying what my script had run before: `recover`, `daemon` and `finalize` (`adapters/puppetmaster/actions.py`). `finalize` is
documented for "a job whose orchestrator died before it could finalize". The late write does not depend on it. No verdict and
no count changed.

## 2026-12-28: the judging could leave runs out

I read my judging scripts for places where an unexpected outcome can drop out of a count. No stored verdict and no published count of
failures changed.

- **December 25 trials.** 28 runs had been left out without a count, with the sentence "Those runs did not fail". It was wrong as
  written: 2 read FAIL (controls in which I killed the first gateway) and 4 were not usable. All are now published, in five groups:
  [`trials/2026-12-25`](trials/2026-12-25/README.md#the-28-runs-that-had-been-left-out-added-december-28-2026).
- **Conductor payment pair.** The frozen judge read "not usable" when Conductor did not give the task out again or the workflow did
  not end. All 19 runs were usable. A corrected judge is beside it:
  [`CORRECTION-2026-12-28.md`](pairs/payment-twice-conductor/CORRECTION-2026-12-28.md). "Conductor gave the task out again" is true of
  usable runs by construction.
- **Coding harnesses.** A resume that fails after the kill and a second writer that is made to wait read INVALID. They have words of
  their own now. No published run has either. Four stored words that the rules read differently today are listed in
  [`RUNS.md`](coding-harnesses/RUNS.md#stored-words-that-todays-rules-read-differently-noted-december-28-2026).
- **Round 2, 12 runs NOT EXERCISED.** In 6, Paperclip's record shows that it stopped the old worker itself: now a count of passes on
  its page. In 6 (Multica) no record shows that. See [`results/round2.md`](results/round2.md), section 4.4.
- **A test for every judge.** `tests/test_judges.py` finds the judging scripts and gives each a made-up result against my claim; it
  must come out as a result. Judges that are kept as they ran and fail this are listed there, each with a corrected one beside it
  (`*verdict_dec28.py`). The corrected reading of the old checker says FAIL for two round 1 runs that it read INCONCLUSIVE with two
  workers alive (`counted-hd-f12b`, `counted-owl-f12a`): both are forced constructs, outside every total. Stored words stay.

## 2026-12-28: sentences that said more than my records

After a second reading of the public text. No run, verdict or count changed.

- #343: the site and `FINDINGS.md` said "Fixed, checked" while it was open on macOS. The row named that until 1.59.0 (next entry).
  The last check of #332 also says "on Linux". The note on #343 no longer says that the traceback had the same cause as the macOS
  case, and names only `/bin/sleep` as run.
- #344: the runs with Python 3.12 and 3.14 are not published, and the series has no control without the stop. The note says so.
- oh-my-hermes F2: the note says that the attempt did not end at the limit I asked for, that by my later rule the three runs read
  FAIL ([`results/reverdict_i4.md`](results/reverdict_i4.md)), and no longer names Hermes's 180 s limit as the cause.
- OpenWorker late write on Linux: the note says that my worker left its group on purpose, my lead asked again, and that by my later
  rule this is a construct.
- "A worker returns garbage" for Puppetmaster and Paperclip is now "A worker prints garbage and exits with an error".
- Claude Code, two sub-agents create one file: added "with newer model names; one agent does the same". Codex: added the condition
  (the script still runs, first 30 s by default). Gas City: "Restarts went past the default limit; from the code, `max_restarts` is
  never applied."

**Correction, December 28, 2026:** two sentences of the list above said more than my records. The F2 limit of oh-my-hermes was not a limit on runtime, and
the 30 s of Codex was my script's setting. See "my driver and the system's own rules" below, points 5 and 7.

## 2026-12-28: Puppetmaster 1.59.0, #343 fixed on macOS too

- #343 is now one row for both systems: fixed on Linux in 1.58.0 and on macOS in 1.59.0. Before, the row spoke about Linux only and
  named macOS as open. 1.59.0 also passes the steps of #344. 23 trial runs, 1 of them 1.58.0 as a comparison, not counted:
  [`trials/2026-12-28/puppetmaster-1.59.0`](trials/2026-12-28/puppetmaster-1.59.0/README.md).
- The gap that the maintainer names for macOS stands in the note. I did not test it.
- oh-my-hermes #4286 was closed on December 28; the fix is merged and in no full release yet. The table of my reports says so.

## 2026-12-28: OpenWorker #1074, my mistake

**What I wrote.** In [andrewyng/openworker#1074](https://github.com/andrewyng/openworker/issues/1074) (December 17), in this
repository and on the site: `team_wait_agent` returns at once while a child waits for a person to approve something, and a lead
that waits again used 28 calls in a minute, 45 of its 100 model calls.

**What is true.** The wait holds. With a lead that waits only for the agent that is not finished, a wait was held for its whole
20 seconds, or until the answer came. The lead made 3 calls in the minute and the team 19 model calls in the run.

**Why I was wrong.** My scripted lead (`adapters/openworker/fake_endpoint.py`) waited on the list [A, B] also after A had
finished. A wait on a list ends as soon as any listed agent has ended. So it returned because of A, not because B was waiting
for approval. A comment in my own file named this trap, and only the Linux cells avoided it. I did not apply it to macOS.

**The runs**, December 28, trials, not counted. Same command as in the issue, model 2 s, person 60 s:
[`trials/2026-12-28/openworker-wait`](trials/2026-12-28/openworker-wait/README.md).

| SDK | The lead waits for | Runs | Lead's calls in the 60 s | Model calls of the team |
| --- | --- | --- | --- | --- |
| 0.1.0-beta.6 | only the unfinished agent | 3 | 3, 3, 3 | 19, 19, 19 |
| 0.1.0-beta.6 | A and B, as before | 1 | 26 | 43 |
| 0.1.0-beta.10 | only the unfinished agent | 3 | 3, 3, 3 | 19, 19, 19 |
| 0.1.0-beta.10 | A and B, as before | 1 | 28 | 45 |

**Withdrawn and closed on December 28.** The finding #1074. I closed the report on GitHub with a comment that says what was
wrong ([comment](https://github.com/andrewyng/openworker/issues/1074#issuecomment-8156437821)). The finding is no longer in the table of my reports, in `tracker/FINDINGS.md`, or in the lists and
counts of the site. Its data moved from `tracker/findings.jsonl` and `tracker/checks.jsonl`: the list of withdrawn findings is
`tracker/withdrawn.jsonl`. The page of this type of failure keeps its address and says that it was wrong. The results that I
called "failed 3 of 3" (beta.6 on December 6, beta.10 on December 25) show my mistake and nothing about OpenWorker. The same is
true for the sentences about these polls in the A3 entry above, in `results/latest_recheck.md`, in `NOTES.md`, and for the
76-84 calls in the counted F10 runs. The frozen plan (`prereg/PREREG.md`, section 5) gives "`team_wait_agent` returns at once
while a child waits for approval" as the reason for the lead's cap of 85 waits. That reason is wrong. I do not edit the plan.
My article of December 17 says it too.

**What still stands.** The approval held in every run: the child did nothing before the answer. The counted F10 runs and the
later runs are kept as they were made. No run record and no verdict is changed.

**This is my second OpenWorker mistake of the same kind.** The first was F7 on Linux, where my app did not give the model key
again (see above). Both times my test did something wrong, and I wrote the result as behaviour of OpenWorker. For this one there
is now a test: `tests/test_openworker_wait.py` fails on the old line of the scripted lead. `FAULT_LAB_OW_WAIT_ALL=1` repeats
the old way.

## 2026-12-28: my driver and the system's own rules

One class of mistake, found by an audit of my side. In the places below my driver (scripted lead, host app, script or settings)
did what the system's own instructions forbid, or what they do not say, and the published result or sentence rested on that.
The other direction is part of the class: a cell read “handled” although my side had decided the outcome. No run record and no
verdict file changes, and nothing in `prereg/` changes.

**The rule from now on.** The main cell of a fault is the one where my side follows the system's written rules. A cell where it
did not stays on the page with its result, marked as an extra cell. (Made more exact on the same day: see
[“Which tests count as results”](#december-28-2026-which-tests-count-as-results). Nine cells that it made extra are counted again.)

**Front page, before and after** (tracker/squares.py counts them from the records; 216 cells):

| | Handled | Stopped | Warned only | Not handled | No result | Being run again | Control runs |
| --- | --- | --- | --- | --- | --- | --- | --- |
| before | 79 | 18 | 3 | 86 | 12 | 0 | 18 |
| after | 77 | 18 | 3 | 83 | 14 | 3 | 18 |

The squares count every cell, main or extra. So a change of role alone moves no number. (No longer so since the entry named above.)

**The places.**

1. **oh-my-hermes, round 1: the text of the skill.** I wrote that the `/dag-ulw` skill text was not read, and `prereg/PREREG.md`
   (section 9) says that it “lives only in a real user profile”. That is wrong. It is public at the commit I tested:
   `skills/dag-ulw/SKILL.md` and `skills/dag-ulw/references/run-loop.md` at
   [`41dff0f4`](https://github.com/rlaope/oh-my-hermes/tree/41dff0f4029fd50f62041b74ce55ad598fde2ee1/skills/dag-ulw). My lead followed
   the answers of the tool `omh_dag`, not this text. Its label is no longer “the lead does what oh-my-hermes tells it”.
   - F6. The skill: “Two nodes that can run at the same time never share a write scope; a shared file needs an edge or one owner”
     (SKILL.md, “Safety rules”). My lead gave A and B a SCOPE without the shared file. The main cell is now “both workers declare
     the shared file” (handled, 1 run); the old one is extra (not handled, 1 run).
   - F9. The skill: “Write every node prompt self-contained” (SKILL.md) and “read why, then `omh_dag action=repair`”
     (run-loop.md). My lead left the reason of the rejection out. The main cell is now the one with the reason (handled, 1 run);
     the old one is extra (not handled, 1 run). The cell with two rejections is extra too: its first repair had no reason.
   - F5a. In one variant my lead tried to accept a step with no handoff. The skill accepts a node only after its handoff was read.
     That cell is extra now (handled, as before).
   - F3, F4a, F4b. The skill: “End every run with a `role: verify` node that depends on every producer”, and a repair takes a
     group of nodes. My lead had no verify node in its first graph and repaired one node at a time. These three cells are
     **being run again**: they count neither as handled nor as not handled, and the old runs stay linked. In those runs
     oh-my-hermes claimed no “done”; in F4a and F4b it reported the failed check itself (`verify_failed`).
2. **oh-my-hermes, round 2, F7.** After the restart the reply said: “Read each handoff (...), check the work and call omh_dag
   action=settle run=toy node=<id> for each. Do not dispatch these nodes again.” My lead ignored it and stopped, in 3 of 3. The
   main cell is now the run that follows the reply (`hd.f7.follow`, handled 3 of 3); `hd.f7` is extra (stopped 3 of 3). The
   finding [#3732](https://github.com/rlaope/oh-my-hermes/issues/3732) (on 4.0.7 finished work runs again) is not touched by this.
3. **OpenWorker F13a, F13b, F13c, F14.** The access went through `app.run_command`, a function of my app that checks no paths.
   The guide at commit `83dc779b` (`docs/harness/guides/tools.md`): “Arbitrary app callbacks can access everything their app can
   access. Each file handler must constrain both source and destination, reject traversal/absolute paths and handle symlinks.”
   I quoted the first sentence only. For F13a, F13b and F14 the cell with OpenWorker's own file tools is now the main cell
   (F13a still not handled; F13b and F14 handled) and the callback cell is extra. F13c was not run through OpenWorker's own
   tools, so it stays main, with this note.
4. **Puppetmaster `pm.f7.cli`.** My script called `finalize` (“Force-stitch a job's artifacts into its summary and mark it
   complete”, `puppetmaster/cli/_parser.py`, 1.56.3) while C and D were still blocked. The “complete” is what my command asked
   for. The record and the word stay; the note says it.
   **`pm.f7.wait`:** the job was not “resumed with wait”. `wait` blocks until the job ends and runs the reaper. I found no command
   of the program that resumes such a job; the library call `Orchestrator.adopt` does (handled 3 of 3).
5. **oh-my-hermes F2.** I wrote that the attempt did not end “at the limit of 20 s that I asked for”. I set
   `delegation.child_timeout_seconds`, which Hermes describes as an inactivity cap, not a limit on total runtime (v0.23.6,
   `website/docs/user-guide/features/delegation.md`, floor 30 s; the runs used v0.23.0). The attempt ended at about 181 s, at the
   default limit of a command, 180 s. The sentence is removed. The counted result “handled” stays. The later-rule FAIL in
   `results/reverdict_i4.md` rests on my 20 s and says nothing against Hermes.
6. **Hermes kanban, what stops the worker.** I wrote that the time limit reaches the worker's process group. In the source of
   v1.0.8 and v0.23.6 the dispatcher signals one process (`os.kill`). In all 9 counted F2 runs of both rounds no SIGKILL was
   needed, so the agent ended itself. Hermes starts each command in a group of its own and hands it to a small supervisor that
   ends such groups when the agent is gone (`terminal_backends/local.py`, `hermes_cli/process_supervisor.sh`, v1.0.8). My records
   do not show which part of Hermes ended the command's group. What they show stands: the plain child was gone 3 of 3, and the
   children that had left the group were alive. For v0.23.0 I did not read the source.
7. **Codex CLI.** “The first 30 s by default” was wrong: 30 000 ms was the `yield_time_ms` that my script asked for. A command
   returns after 10 s by default. Trials of December 28 on 0.180.0 without my setting: a kill at 5 s gave `aborted` 3 of 3; a kill
   at 12 s kept the output 3 of 3.
8. **Two cells that read “handled” for my side.**
   - Hermes kanban F6: the two workers never ran at the same time (B started 2.1 s after A had ended), so nothing could be lost.
     Now “no result”. The three later runs, where they did overlap, lost a line each time; they are still not counted.
   - OpenWorker F8: OpenWorker reported the failed step as completed, with the words of the child. My lead read them, stopped and
     asked for nothing again. The bound on retries was mine. Now “no result”.

**Looked at and left as they are.** A reviewer that checks the files and a worker that uses the system's id so that its work
counts once (`pc.f18.key`) do an agent's job; the page shows each beside a careless one. On OpenWorker F9 and F11 the system did
its own part (it delivered the message and ran the child again; it did not create a second child). On Multica F6 the second task
waited for the first because Multica holds the directory.

**Also, coding harnesses:** wording made plain (in OpenCode the background server was killed; what “goes on” means), no result
changed.

**Tests:** `tests/test_tracker.py`, class `DriverRules`.

**Outcome, added December 28: the new runs of F3, F4a and F4b.** My lead now follows the text of the skill (variant `skill`): 3 runs per cell on
oh-my-hermes 4.0.7 with Hermes v0.23.0 and 3 on v7.0.0 with Hermes v1.1.1, a control on each. Rule, records and limits:
[`trials/2026-12-28/ulw-skill-lead`](trials/2026-12-28/ulw-skill-lead/README.md). They are later runs, not counted in a round, and each is judged
by the frozen checker.

- F3: not handled 3 of 3 on each version, on I2 (no early start). C was started on B's "done" before B's file existed. The lead then found the gap,
  repaired once, and all four files were valid at the end. I had expected it to pass.
- F4a, F4b: handled 3 of 3 on each version. C and D started on B's bad file here too; the checker of round 1 judges B's file at the end of the run
  and does not count that. The rule of round 2 would. My lead also rebuilt C and D, which the skill's text does not say.

The three cells are main cells of their own, with 4.0.7 as in round 1; v7.0.0 is shown beside each and not added. The three cells of round 1 are no
longer "being run again": they have their counted results again, as extra cells.

| | Handled | Stopped | Warned only | Not handled | No result | Being run again | Control runs | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| with three cells waiting | 77 | 18 | 3 | 83 | 14 | 3 | 18 | 216 |
| after the new runs | 79 | 18 | 3 | 87 | 14 | 0 | 18 | 219 |

Also: my script labelled every failure to load a plugin as a time limit of 10 s. One record of these runs carries that wrong note; it stays, and the
script is corrected.

## December 28, 2026: what the scripts now record after their own kill

An audit of my fault scripts found three places where the record did not show that the kill had done what I meant it to do. For later runs:

- **Hermes kanban.** After the kill the ledger says whether the killed pid is gone, and when I looked. At the gateway kill (F7) it also says
  whether B's worker was still there, and when I first found it gone, or that it was still there when I stopped watching.
- **Multica.** The same for the server or daemon that my script kills (F7, F12).
- **Both.** If the process I killed is still alive after the wait (5 s; 20 s for the Hermes gateway), no fault is recorded as fired and the run is
  marked unusable (`INCONCLUSIVE`, harness error). It is not a verdict on the system.
- **Puppetmaster #332 on Linux.** The script for later versions writes the pid of the killed worker and whether it is gone. The records of December 27 and 28 do
  not hold the pid, and their pages now say so.

If the script cannot see its own process in the process list, it cannot tell whether another one is gone: such a run is unusable too.

The kill itself is the same: same signal, same moment. No record, no verdict and no cell changed.

## December 28, 2026: the front page and the 11 findings read against the raw records

Two readers who had not written these texts read each sentence of the front page, of the 11 findings and of their pages against the raw records:
358 entries. Two statements were wrong, 17 needed other words, 22 could not be checked from the files here (release dates, texts on GitHub). No verdict and no result changed, and no total on the front page. A third reader then read the corrected
sentences themselves: 40, of which 9 needed other words once more.

**Two causes for most.** A sentence left out a condition of its runs, or later runs showed more and the sentence stayed.

**Wrong:**

- **Hermes Agent, #77862.** The page said that only processes that left the group of their command live on after the time limit. On 1.1.2 a command that the
  agent had started in the background lived on too, 3 of 3 trial runs of December 28. The source code of Hermes does this on purpose. The three runs are now
  a line of their own under the finding, and "last checked" names v1.1.2. The page also said that my records do not show who ends the group of the agent's
  command. For 1.1.2 they do: `process_supervisor.sh`, a script that Hermes starts beside each agent.

**Said too much, or left out a condition:**

- **Multica, #12944.** The fixed version also starts anyway, with a line in its log, if it cannot stop the old agent or cannot prove that a process is that
  agent. A late message of the old agent was refused on 0.14.1, but 0.11.1 had accepted it. The documentation of 0.17.1 promises the check for leftover groups; that of
  0.11.1, the version I tested first, did not.
- **Paperclip, #11978.** Tested with agents of the type `process` only.
- **Puppetmaster, #332.** "The first fix worked only when no other step was waiting": seen on 1.57.2. I did not run 1.57.1; my entry for #331 says so too now.
- **Puppetmaster, #338.** A step not yet recorded as done can run a second time, whether its command has ended or is still running. A step recorded as done did not.
- **Puppetmaster, #343.** The maintainer names a gap that stays on macOS. I did not test it.
- **Puppetmaster, #344.** The stop was longer than the step's time limit (40 s, limit 20 s), and it was seen with Python 3.15 on macOS only.
- **Paperclip F12a and F12b.** The two cards now say that this is my own construction, as the frozen plan does.
- **Coding harnesses.** "Killed" means `kill -9`. After SIGTERM Pi gave the finished output in 3 of 3 runs and Gemini CLI in 7 of 9. That one agent alone replaces
  a file in the same way was said for Claude Code only; it holds for Codex and Gemini CLI (one run each) and OpenCode (3 runs) too. The sentence about Codex is about its default mode.
- **The script for Codex.** Its README said that a command returns after 30 s by default. 30 s is what my script asks for; with default settings and two parallel commands it was about 10 s.
  The report on GitHub had it right.

**The README, the page of the coding harnesses and their table** were read by another reader: 160 statements, 7 wrong, 9 in need of other words, 25 not checkable
from the files here. The wrong ones:

- **Gas City, #10273.** The README said that `max_restarts` is never applied. In the code it does limit two other things: retries of the city's own start and, if
  turned on, the breaker for named sessions. What I found is that it does not limit the restarts of a pool agent that keeps crashing. The report on GitHub says it correctly.
- **The verdict and the system's own status.** The README said that the verdict does not rest on the status the system records. It does for some checks: "nothing is
  recorded as done that is not done" cannot be judged without it.
- **"Every run is public."** A few side checks are not: #344 on Python 3.12 and 3.14, and six kills of Codex with its default settings.
- **The 28 runs left out of the December 25 trials.** The README still said that they did not fail, which this file had already corrected: 2 read FAIL and 4 were unusable.
- **Two pointers.** `REPRODUCE.md` covers the round 1 cells of Multica, Hermes and OpenWorker, not all cases. The trial runs are in all of `trials/`, not in one folder with two open reports.

Conditions were added to #331 (the one setting I ran), #3732 (only a step not yet accepted), #27243 (the `process` adapter, a program that holds the output), #4286 (two commands),
#70754 (the 10 seconds are from my two parallel commands), and to the answer of Gemini CLI in the table: the second writer reads "overwrote", but not whose text it was.

**The pages of the systems** were read by two more readers, 196 groups of sentences: 160 hold, 4 were wrong (three of them about Hermes #77862, named above), 14 needed other words, 18 cannot be checked from
the files here. The fourth: the page said that #344 "still ends with a timeout" on Puppetmaster 1.58.0; the job failed in 3 of 3 runs, but with a timeout only once. Added to the cards:

- **OpenWorker.** The child programs left after a time limit ended when my run shut the engine down. In two runs its own cleanup timed out and the first task was marked
  failed, so my lead checked nothing, or the later tasks never ran. "Stopped" with two worktrees means that my lead met a git conflict and stopped.
- **Paperclip, #27243.** In 3 of the 6 runs with a time limit of 60 s the run ended only after about 180 s.
- **Multica, two tasks that write one file.** Handled, but the second task started after the first had ended, so the two writes never overlapped.
- **oh-my-hermes.** The 20 s limit is below the documented floor of 30 s and is for a silent child agent, not for a running command. "Three later runs were not
  handled either" was said on one card about the same three runs; that sentence is gone.

**Our open reports on GitHub** were read in the same way: 140 statements, none wrong. For 11 of them, in the two reports on memory systems, the reader found no
raw record. For nine the records have been found since; two checks had no log; both were repeated on December 28 with a log
and gave the published result. The records are in the memory-lab repository, for now on its branch
[`evidence-dec28`](https://github.com/albedoweb/memory-lab/tree/evidence-dec28/records).

**So that it does not happen again.** `tracker/readings.py` keeps, for each finding, each problem page and the table of the coding harnesses, the fingerprint of the words that were read and who read
them. If one of these changes, or `trials/` or `rechecks/` gets a new run folder, the tests fail until somebody has looked. It cannot tell whether the reading was good.

## December 28, 2026: which tests count as results

The front page counted every test, except the control runs, as a result. That was wrong for 19 of 219, and the numbers change once for all of them. The squares are
counted by `tracker/squares.py` from the records; a test holds the new numbers.

| | Handled | Stopped | Warned only | Not handled | No result | Results | Control runs | Extra tests | My mistakes | Later trials | All |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| before | 79 | 18 | 3 | 87 | 14 | 201 | 18 | - | - | - | 219 |
| after | 76 | 17 | 3 | 77 | 9 | 182 | 18 | 11 | 5 | 3 | 219 |

**What this does to the picture.** Of the 19 tests that leave the results, 10 had read “not handled”, 3 “handled”, 1 “stopped” and 5 “no result”. So most of what leaves the
count had spoken against a system. Every square stays on the page, in grey, and its card says what happened and why it is not counted. No finding and no report rests
on these tests alone; the check of report #3732 on version 6.0.1 also lists the three runs of `hd.f7`. No record and no verdict file changes.

**The reasons.**

1. **The plan: 11 extra tests.** The plan of round 2, written before the runs (`prereg/round2/PREREG.md`, section 3), says: “Supplementary cells are reported but are not
   results.” The page counted them. They are `pc.f12a`, `pc.f12b`, `pc.f18`, `pc.f15b.chatty` (not handled), `pc.f19.hour` (handled), `pm.f18` (no result) and `pm.f7.cli` (see 2).
   In round 1 it is four tests of a fault that the normal setup does not let happen: `hermes-dag:f12b`, `hermes-kanban:f12a-check`, `hermes-kanban:f12b-check`,
   `openworker-linux:f12a-stamp` (no result). The plan of round 1 calls “not reachable” a result of its own and the forced run “supplementary evidence”. The squares show the
   forced runs, so I count these four apart.
2. **My command: `pm.f7.cli`.** My script called `finalize`, which marks a job complete, and the test then read “not handled” because the job said “complete”. It reads
   “no result” now. It is one of the 11.
3. **My side: 5 tests.** Here my side broke a written rule of the system, and that decided the outcome.
   - `hd.f7` (stopped): the reply told my lead what to do next, and it stopped. With a lead that follows the reply: `hd.f7.follow`, handled 3 of 3.
   - `openworker:f13b-check`, `f13b-stamp`, `f14-check`, `f14-stamp` (not handled): the call went through a function of my app that checks no paths. With OpenWorker's own file tools
     the call was refused, one run each. Two limits: my unguarded function was still on offer in those runs, so they do not show that the worker was contained; and OpenWorker refused
     the read of F14 because it “requires the LLM reviewer and an OpenShell sandbox”. With both turned on I did not test it here.
4. **Later trials: 3 tests.** `hermes-dag:f3-skill` (not handled), `f4a-skill` and `f4b-skill` (handled) were run after the round. They were already marked “not counted” and were in
   the numbers all the same.

**Taken back.** The entry “my driver and the system's own rules” says of seven cells of oh-my-hermes that my lead broke the text of the skill. I read the text again, with a reader who had not
written the entry. These cells are results as registered:

- F3: the failure (C started before B's file existed) comes before any check or repair. With a lead that follows the skill C started too early as well
  (3 of 3 on each of two versions); those runs then finished with all files valid.
- F4a, F4b: the text does not forbid a lead that repairs one step at a time. That the other lead passes is a choice of mine too, and it passes
  by the checker of round 1; the rule of round 2 would fail it.
- F6: nothing had told my lead that both workers write the shared file. That write is the fault I put in.
- F9: the text says “self-contained” and “read why”. It does not literally ask to pass the reason on. This is a doubtful case, and a doubtful case stays as registered. With the reason
  passed on: handled, 1 of 1 (`hermes-dag:f9-reason`).
- F9 with two rejections: stays handled, but it shows less than it said. Only the last round was checked, and there the task was written by oh-my-hermes.

F5a with a lead that accepts too early also counts: my lead broke the rule on purpose, and oh-my-hermes refused. OpenWorker F13a counts in both forms: the file is inside the shared folder, and
OpenWorker's own tool wrote it too.

**Two cards say more now.** `pm.f17` (handled 3 of 3) and `pm.f12b` (not handled 3 of 3) resumed the job with the library call `Orchestrator.adopt`. No page of the documentation names it; its own text
says “Finish a durable job whose coordinator died”. The plan registered both that way, and they stay.

## December 28, 2026: the files of results and trials, read again

The same reading as for the site: every sentence of the files in `results/` and of the README files of `trials/`, `rechecks/` and `pairs/` against the raw records, by readers who had
not written them. No verdict, no count of the front page and no finding changes. These sentences were wrong and are corrected in place:

| File | It said | The records say |
| --- | --- | --- |
| `results/round2.md`, Multica F12a, F12b | the second attempt starts about 2 s after the kill | about 0.8 s after the kill; 2 s is the time from the start of the first attempt |
| `results/round2.md`, Multica F7b on v0.17.1 | no two live workers | These three runs kept no daemon log and do not say when the old agent stopped. In the three trials on the same version, and in all later ones up to v0.18.0, Multica's log says that it stopped the old agent before the second attempt. “Fixed” rests on those. |
| `results/round2.md` | no report has been sent, nothing retested | true on December 23 only |
| `results/RESULTS.md`, section 4 | “could not run on oh-my-hermes v5.0.3” (F4a, F4b, F6, F9) | not rerun there; F3, F7 and the baseline did run |
| `results/RESULTS.md`, section 4 | Hermes kanban F3, F4a, F4b: 1 of 1 | 1 of 1 in each of two variants |
| `results/latest_recheck.md` | 9 failing cells have a valid newer result, 11 have none | 11 have one, 9 have none: Multica F2 and F12b were rerun |
| `results/latest_recheck.md`, oh-my-hermes F7 | the third run stopped without claiming success | the resume was refused, so the run is inconclusive (amendment A2) |
| `results/baseline_scan.md` | 17 model calls in each OpenWorker baseline | 17, 17 and 21 |
| `trials/2026-12-25/SECOND-CHECK.md`, Puppetmaster | the first attempt's result is not used | dropped in 9 of 10 runs; in `run-085548` both results were saved |
| `trials/2026-12-25/SECOND-CHECK.md`, Paperclip | without the time limit the worker ran 4 times, so the time limit adds one run | it ran 5 times, as often as with the time limit |
| `trials/2026-12-25/README.md`, Paperclip | the steps after B were not held up in the first check | they did not wait for B's program to end, but in one run D started only after 35 s, cause unknown |
| `trials/2026-12-25/README.md` | `groupwake` is not in the table | it is one of the three `nohup` runs |
| `trials/2026-12-25/gascity-1.5.3-max-restarts` | the step was claimed again after 30 s | after 4 s |
| `rechecks/2026-12-25-auto`, Multica | after a daemon restart the old agent and its children were stopped | the old agent; there was no child in those runs |
| `rechecks/2026-12-24`, Puppetmaster | the command was alive after 271, 271 and 34 s | after 270, 270 and 32 s; the first numbers included my preparation |

`results/RESULTS.md` also has three new notes, [n], [o] and [p]: which OpenWorker cells are no longer counted, and that the runs of oh-my-hermes F4a and F4b did not claim to be done.
The two rows of OpenWorker F7 on Linux in `results/counted_vs_trial.md` now say that my test was wrong. Statements that rest on pages or logs outside this repository were not checked in this reading.

## December 29, 2026: how long four Multica runs of round 1 were watched

The cards of Multica v0.11.1 F1, F5a, F5b (“stopped”) and F8 (“handled”), one run each, did not say when the watch ended. My bench ended a run when the issue states and the workers' log had not changed for a set time:
10 s for F1, 5 s for the other three. The last look was about 10 s after the fault for F1 and about 5.5 s for the others. Each of the four cards now says so. A change after that would not show in these records.
No result, verdict or count changed, and nothing was run again.

## December 29, 2026: how long eleven more runs of round 1 were watched

The class is the one of the entry above on the four Multica cards: the job did not finish, the card speaks for what had happened when the watch ended, and it did not say when that was.
Eleven more cards of round 1 say it now: Hermes kanban F8 (my bench ended the run after 20 s without a change), oh-my-hermes F8 (the lead ended its turn 0.6 s after the last crash) and nine OpenWorker cards (F3, F4a, F4b, F5a, F5b, F6 in two settings,
F13b with OpenWorker's own tool, and F1 on Linux), where the watch ended when my scripted lead had ended its turn and my app shut the engine down, 0.6 to 10 s after the fault.
A change after that would not show in these records. No result, verdict or count changed, and nothing was run again.

## December 29, 2026: what the records say about the old worker after a coordinator crash

When a killed attempt wrote no `end` line and was dead at the end of the run, my judge took its last ledger line as the time of its death. So “no two live workers” (I3) also passed where the record does not say when the old worker ended.
I am going through every rule of the judge with the same question; what changes in verdicts or counts comes in one later entry. Two things are done now.

1. The card of Multica v0.17.1 F7b (three counted runs) says that these runs do not show when the old agent stopped. `results/round2.md` has said so since December 28, the card did not. In three other runs on v0.17.1 Multica's own log
   says that it stopped the old agent before the second attempt.
2. oh-my-hermes F7: the harness wrote two process tables of each run, one just before it killed the coordinator and one after. They were not published. They are in the run folders now (`ps_at_kill.txt`, `ps_after_kill.txt`; home paths and
   long keys replaced), with `old_worker_gone.json`, which `python3 oracle/worker_tables.py --check` recomputes. In 32 of 34 runs the old worker is in the first table and not in the second, and the second table was taken before the second
   start. In the other two there was no second start.

No result, verdict or count changed with this entry, and nothing was run again.

## December 29, 2026: a missing record no longer passes; one result changes

This is the later entry announced above. The hole was found by a review: another AI model read the code of my judge. No test of mine had caught it.

**The mistake.** When the line that a rule needs was missing from a record, several rules of my judge answered “held”. The one that mattered most: a killed worker without an `end` line counted as dead
from its last line on, so “no two live workers” passed where nothing shows when it died. `oracle/AUDIT-MISSING.md` lists every rule, what it answered without its record, and what it answers now.

**Read again.** I read 1159 runs of both rounds and their rechecks with the corrected rules (`oracle/reread_missing.py`). In 124 runs a rule changes its answer, in 6 the verdict changes:

- `mul.f7b`, Multica v0.17.1, three counted runs: from “handled” to “no result”. They do not show when the old agent stopped. The finding #12944 stays “fixed, checked”: that rests on the runs whose log
  shows the stop, three on this version and more on others, none of them counted. In the list of checks the three counted runs go from “ok” to “inconclusive”.
- Three rechecks of #332 on Puppetmaster 1.57.2. The list of checks already counts them as failed, so no number changes.

| | Handled | Stopped | Warned only | Not handled | No result | Results |
| --- | --- | --- | --- | --- | --- | --- |
| before | 76 | 17 | 3 | 77 | 9 | 182 |
| after | 75 | 17 | 3 | 77 | 10 | 182 |

**Two sentences without a record.** The notes on the rechecks of #332 said that the command was gone “within 1 s of the kill” (1.57.5, 15 runs) and “0.04 to 0.29 s after the kill” (1.57.9, macOS, 10 runs).
Those runs did not record that. They show that the job ended 0.10 to 0.45 s after the kill, and that the command was gone when I looked, about 31.5 s after it. The notes say this now; the results stay.

**What stays.** The saved verdict files and the old judge (`oracle/oracle.py`) are not changed. New runs are judged by `oracle/verdict_dec29.py`, which keeps the answer of the old judge beside its own, and every adapter now looks four
times a second whether each worker is alive and records when it was gone.

**Not covered.** 470 runs with judges of their own were not read this way yet: 327 of the coding programs and 143 trials. For 26 older runs the published folder does not give the saved verdict again; I left them as they are
(`oracle/reread_missing_unreproduced.tsv`). Nothing was run again for this entry.

## December 29, 2026: what "handled" means

No result changes. The front page and the pages of the systems now say it in these words: the rule of the test was not broken while
I watched. The page used to say "the system recovered, or held the work back safely", which reads as more than the runs can show.
Of the 75 tests that read "handled", 36 were run once and 39 were run three times, with the fault at one moment. I may have stopped
watching before the system's own longest timer ran out.

## December 29, 2026: coding programs, 31 runs give no result

The judge of the coding programs had the same fault as the main one: where a record was missing or there was nothing to judge, it
could still answer with a good word. I read all 327 runs again with a corrected judge. 31 words change to `NO_RESULT`, and 30 of the 31
had counted in a program's favour.

- 30 runs of `t3` case b (kill while the first command runs) said KEPT: Codex 3, Gemini CLI 9, OpenCode 9, Pi 9. The command was still
  running at the kill. Nothing had finished, so there was no finished output to keep or to lose.
- 1 run of Claude Code said FAIL: `t1-claude-fault-bgdefault-20261225T034918Z`. The list already called it not usable.

The two lists (`coding-harnesses/RUNS.md`, `coding-harnesses/README.md`) show the new word and the old one. No square and no count on the
site changes. What the audit asked of each rule: `coding-harnesses/AUDIT-MISSING.md`; each run: `coding-harnesses/bench/reread_dec29.tsv`.
The stored verdicts stay as they were written. Nothing was run again.

The same question to the other 143 trial runs, the last of the 470 that carry the verdict of another judge: every word stays. Six runs of
Puppetmaster 1.59.0 on Linux needed one more look, which is now beside them. What was asked of each rule: `trials/AUDIT-MISSING.md`.

## December 29, 2026: the Multica server was reachable from the network during our runs

In every run where the Multica server ran on the machine itself it listened on all network interfaces. Multica takes a port and no address,
and our adapter did not say so to anybody who repeats a run; it uses a login code and a signing key that stand in this repository. The README
and `REPRODUCE.md` now say it. The data in these runs was made up. Multica v0.18.0 writes the client's address into its log: 13,434 request lines
in the logs we kept, all of them from this machine. The older versions do not write it, so for them the logs cannot tell. No result changes.
A form in which the server is reachable only from the machine itself is in work.

## December 29, 2026: a failing step in Paperclip starts again after an hour

The card of the round 2 test F8 on Paperclip 2026.1214.0 said that the retries are limited per hour. The counted runs were watched for about
five minutes, so none of them had seen the next hour. Three trials on the same version, each watched for 70 minutes, now have: 13 starts in
every run, seven in the first three minutes and six more an hour later. The card says so. No square and no count changes; the trials are not
counted. Runs: `trials/2026-12-29/paperclip-2026.1214.0-long-watch/`.

## December 29, 2026: the Multica server now runs in a container by default

In the adapter the Multica server now runs in a Docker container published on 127.0.0.1 only; PostgreSQL, the daemon and the
agent stay on the computer. It is the same tag built for Linux, not the macOS build of the earlier runs. A fault that kills the
server (F7a) is `docker kill --signal KILL`. New runs write `server`, `server_image` and `server_published` into `run.json`.
The old form is one option away and says that the server is reachable from the network. No result changes; no record and no
verdict was touched. The entry above describes the runs made until now.

Four trials with the container form (not counted, `runs/trial-container.*`): v0.17.1 without a fault, with the daemon killed (F7b)
and with the server killed (F7a), and v0.11.1 with the server killed. All four PASS. Three end with the same
states of the tasks as the counted runs of the same cells. On v0.17.1 the server kill has no counted run to compare with; there the trial shows only that the
kill lands and the server comes back. One run a cell: this checks the adapter, it is not a new result about Multica. Three of the
four `run.json` say `"visibility": "private"`, the default of round 2; they are public by this entry.

## December 29, 2026: three restart cards say which half of the rule each run tested

The restart rule has two halves: after a restart finished work is neither lost nor redone, and no step has two live workers. "Finished"
means that the step had written its file and ended with exit 0 before the coordinator was stopped. Three cards read "handled" while some
of their three counted runs had no finished step at that moment: Hermes Agent F7 (1 run of 3 had one), Puppetmaster `pm.f7` (1 of 3) and
`pm.f17` (none of 3). Those runs tested only the second half. The cards say so now, and so do the pages of the two systems and the sentence
about "handled" on the front page. `tracker/cells.py` computes this from the ledgers. No result, verdict or count changed.

The detail text of my judge said that finished work was kept ("finished work kept", in round 1 "accepted work kept") also in runs without
finished work. That text was wrong: in 7 counted runs behind these cards, and in 4 other stored runs. The stored files stay as they were
written. New runs are worded by `oracle/restart_halves.py`, which runs the same judge and then says which halves were tested; the word of
the old judge beside it still has the old text.

These three stay "handled", while the same day 30 words of the coding programs became "no result". There the word was only about finished
output, and the kill came while the first command was still running: nothing that the rule speaks about had happened. Here a step was
working at the kill in every one of the nine runs, so "no two workers" was tested. For Puppetmaster the ledger shows that this step ended
after the kill. For Hermes it rests on the worker's own line that it was waiting for 8 s, which began before the kill.

## December 29, 2026: the Hermes kanban cards say which dispatch interval I used

My Hermes kanban runs start waiting cards every second; Hermes's default is every 60 seconds. Every Hermes kanban card says so now, and
whether its case was tried at 60 seconds (uncounted, one run a case, on v1.1.1): 20 cases were, 9 were not. 19 gave the same verdict. F7
did not: the gateway was killed after a step had written its file and before it handed the card in. The same happened once at 1 second on
v1.1.2. Runs: `trials/2026-12-29/hermes-default-interval/`. No result, verdict or count changed.

## December 29, 2026: three "handled" cells say what happened to the second or late report

I went through my "handled" cells about double and late reports and asked of each: was the report refused by the system, or do I conclude it
from the end state? Three cells had no word about it. Multica `multica:f11-check` and Paperclip `pc.f11`: the second "done" and its different
summary were accepted; no later step started twice, and the result file did not change. Puppetmaster `pm.f12a`: the old command ended while
its runner was frozen, the system logged a lost lease and used only the new attempt's result; no late report is stored, and the line
`late_completion` in the ledger is written by my driver. The cells say so now. No result, verdict or count changed.

## December 29, 2026: oh-my-hermes #4286 run again on v7.0.2

I ran the script of #4286 on release v7.0.2 with Hermes v1.1.2 (the earlier sets used v1.1.1): 1 control and 6 damaged runs, trial
runs, not counted. In the 6, `status run=toy` and `ready` answer `dag_store_unreadable`; `status` without an id still answers
`run_not_found`. The fix is no longer "in no full release yet", as the entry of December 28 above says: v7.0.2 has it. The table
of my reports says so. Runs: `trials/2026-12-25/oh-my-hermes-7.0.0-unreadable-run/runs/dec29-v7.0.2/`. No result, verdict or count
changed.
