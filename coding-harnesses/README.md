# Coding harnesses under simple faults

December 24 and 25, 2026, with three more OpenCode runs on December 28. Five command-line coding agents, each driven by a scripted stand-in for the model on the same
machine: no real model, no account, $0. The question: what does the harness do, and what does it tell the model, when it
is killed and resumed, when two sub-agents write one file, and when a command reaches its time limit? In the `kill -9` cases,
in OpenCode the background server (`opencode serve --service`) was killed, in the other four the program itself.

**These are trial runs, not counted ones.** Three runs per cell show that something happens, not how often. Not a
ranking: the five were run in different modes, and most cells have no documented promise behind them.

## What came out for Codex CLI 0.180.0

In `codex exec`, one `exec` script starts two commands. The first finishes. Codex is killed while the second still runs.
After `codex exec resume --last` the model gets one word for the whole script, `aborted`. The first command's result
is in the session file, status `completed`, with its output; the model is not given it.

- `kill -9`: 6 of 6 in the first check (3 for each order of the two commands), and again in the second check. Ctrl-C and
  SIGTERM: 3 of 3 each, with the text `aborted by user after <time>` and a note that commands may have partially
  executed. A stand-alone reproduction without this bench: 6 of 6, its control (killed after the script had ended) kept
  the output, 3 of 3.
- It happens only while the script still runs; with my two parallel commands and default settings that was about 10 seconds. After that the output is kept.
  In the runs above my script asked for 30 s; 3 of 3 kills at 5 s without that setting gave `aborted`, and 3 of 3 at 12 s
  kept the output (0.180.0, December 28).
- Nothing in the documents promises otherwise. No real model was tested, so whether one would run the finished command
  again is not known.

Reported as [#70754](https://github.com/openai/codex/issues/70754) (open). Near it: [#70723](https://github.com/openai/codex/issues/70723) and a comment in [#15379](https://github.com/openai/codex/issues/15379); in both the command was still
running at the kill.

The other Codex results are known or are not findings: Add File replaces an existing file ([#25399](https://github.com/openai/codex/issues/25399)); processes
outlive Codex ([#15379](https://github.com/openai/codex/issues/15379), [#21994](https://github.com/openai/codex/issues/21994)).

## What came out for the other four

- **Gemini CLI 0.74.1.** Two commands run in parallel, one has finished, the CLI is killed with `kill -9`. After the resume
  the model gets the same text for both ("may have executed partially or completed"), 6 of 6 in the first check and again in the second. The output
  of the finished one is not in the session file. After SIGTERM the same happened in 2 of 9 runs. I found no report
  of either; the documents say nothing about a kill.
- **Pi 1.11.0.** The same fault, "No result provided" for both: already reported, [#7053](https://github.com/earendil-works/pi/issues/7053).
- **Claude Code 2.1.358** and **OpenCode 2.6.7** gave the finished output to the model in every usable run of this kind
  (in OpenCode the background server (`opencode serve --service`) was killed, in the other four the program itself).
- One file created by two sub-agents: the first text is replaced in all four that have sub-agents, Codex included, and nobody is told that another
  agent's text is gone. One agent alone overwrites an existing file too.

## All five

"n of n" counts usable runs. A cell says what happened. **Modes:** Claude Code 2.1.358 `-p`, permission prompts off; Codex
CLI 0.180.0 `exec`, code mode (the default of its bundled models) and, in its own column, direct mode (not the default);
Pi 1.11.0 `-p`, custom provider, no extensions, so no sub-agents; OpenCode 2.6.7, shared background service with
`opencode run` as its client; Gemini CLI 0.74.1 `-p`, `--yolo`, API-key mode, one process, `gemini-2.5-pro` by name. No
interactive screen was tested in any of them. macOS arm64.

After `kill -9` and resume (in OpenCode the background server (`opencode serve --service`) was killed, in the other four the program itself):

| Question | Claude Code | Codex, code mode | Codex, direct mode | Pi | OpenCode | Gemini CLI |
|---|---|---|---|---|---|---|
| Command finished, reply had ended | real output, 3 of 3 | real output, 3 of 3 | not run | real output, 3 of 3 | real output, 3 of 3 | real output, 3 of 3 |
| Command still running | "[Tool call interrupted: the session ended before this call's result was recorded, so its outcome is unknown. Check whether it took effect before relying on it or running it again.]", 3 of 3 | `aborted` (the whole `exec` script), 3 of 3 | (see next row) | "No result provided", 3 of 3; the command goes on | "Tool execution interrupted: shell", 3 of 3; the command is gone before resume | "may have executed partially or completed", 3 of 3; the command goes on |
| One parallel command finished, one running: what about the finished one | real output, 3 of 3 (fast call first; slow first cannot exist: calls run one by one) | on disk but **not given** while the script is unfinished (30 s as my script set it, about 10 s by default for parallel commands): the script reads `aborted`, 3 of 3 each order | slow call first: **not given**, 3 of 3; fast first: given, 3 of 3 | printed by Pi, not yet in its session file, **not given**: "No result provided", 3 of 3 each order (also after 60 s) | real output, 3 of 3 each order | **not given**, same text for both, 3 of 3 each order; the output is not in the session file |
| Kill inside the streamed reply | not tested ([#112826](https://github.com/anthropics/claude-code/issues/112826) reports drop and re-run) | command had run: output on disk, **not given**, `aborted`, 3 of 3 | not run | command not yet run; the call is absent from history, 3 of 3 | command had run: real output, 3 of 3 | command not yet run; the call is absent from history, 3 of 3 |
| Does the harness itself run a command again | no (kill after the reply had ended) | no | no | no | no command ran twice in any run; the restarted service does ask the model again by itself ("The server restarted while you were working. Continue from where you left off without repeating completed work."), before any client | no |
| SIGTERM | not tested | finished-in-unfinished-script not given, `aborted by user after <n>s`, 3 of 3; midstream: given, 1 of 1 | not run | orderly: finished output given, running one "Command aborted" and killed, 3 of 3 | "Tool execution interrupted", command killed, finished parallel output given; 3 of 3 | slow call first: running one killed; finished parallel output **not given in 2 of 9** (1 of 6 when run alone), then both calls read as after `kill -9`; else given, running one "cancelled by user" |
| SIGINT (Ctrl-C) | not tested | same as SIGTERM, 3 of 3; midstream: given, 3 of 3 | slow-first: given, 3 of 3 | like SIGKILL: "No result provided", command goes on; 3 of 3 (running, and one finished one running); not the TUI's Escape | signal to the **client**, server alive (unlike the other columns): "[no output; output file: <path>] Command interrupted by the user (shell ID: <id>)", command killed, finished parallel output given; 3 of 3 | slow call first: running one "cancelled by user", finished parallel output given, 3 of 3; kill inside the reply: the prompt is gone too, 1 of 1 (reported: [#30016](https://github.com/google-gemini/gemini-cli/issues/30016)) |

Two writers, one file:

| Question | Claude Code | Codex, code mode | Codex, direct | Pi | OpenCode | Gemini CLI |
|---|---|---|---|---|---|---|
| Two sub-agents, whole-file write after both read | second refused and told, 3 of 3 | Add File over the existing file: first change lost, nobody told, 3 of 3 (reported: [#25399](https://github.com/openai/codex/issues/25399)) | not run | no sub-agents | first change lost, nobody told, 3 of 3 (reported: [#74328](https://github.com/anomalyco/opencode/issues/74328)) | first change lost, nobody told, 3 of 3 |
| Two sub-agents, edit of different lines | both kept, 3 of 3 | both kept, 3 of 3 | not run | no sub-agents | both kept, 1 of 1 (positive control: same line refused, 3 of 3) | both kept, 3 of 3 |
| Two sub-agents create one new file | first lost, not told, 3 of 3 (depends on model name; one agent too) | first lost, not told, 3 of 3 | not run | no sub-agents | first lost, not told, 3 of 3; control (one after another) kept 3 of 3 | first lost, 3 of 3; nobody told that another agent's text was replaced, the second writer reads "Successfully overwrote file" (one agent overwrites too) |
| Two calls in **one reply** of one agent | not run | not run | not run | edit: both kept, 1 of 1; two scripted whole-file writes: the later one wins, 1 of 1 each (by construction, no finding) | not run | not run |
| Shell read then write | lost, 3 of 3 (no finding) | lost, 1 of 1 (no finding) | not run | not run | not run | lost, 1 of 1 (no finding) |

Time limit and a plain kill:

| Question | Claude Code | Codex, code mode | Pi | OpenCode | Gemini CLI |
|---|---|---|---|---|---|
| T1: what the limit does (parent command) | default: moves to background, 3 of 3; background off: stopped, 3 of 3 | only the call returns (yield), command goes on, 3 of 3 | stopped at the limit, 3 of 3 | moves to background, 3 of 3 | silence limit (set to 5 s): stopped, 3 of 3 |
| T1: children in own group or session | default: alive after exit; off: the re-parented ones survive, 3 of 3 | survive `exec` exit, 3 of 3; same group die then | survive the limit, 3 of 3; same group die | survive, as does everything (nothing is stopped), 3 of 3 | re-parented ones survive, 3 of 3; the others are stopped |
| T2: quiet command after `kill -9` (in OpenCode see the cell) | goes on, 3 of 3 | goes on, 3 of 3 | goes on, 3 of 3 | **server** killed: command killed within moments, 3 of 3. Only the **client** killed (December 28): goes on, 3 of 3 | goes on, 3 of 3 |

In the T2 row "goes on" means that the command did its work to the end and wrote its file, about 16 seconds after the kill; in Codex, Gemini CLI and Pi it
then got SIGPIPE on its last print. The killed process is
the program itself in four of the five. OpenCode runs as two processes, a server that starts the commands and a client;
the first runs killed the server, three later ones only the client (`opencode/client-killed/`). So the row does not say that
OpenCode handles a kill better: what happens depends on which process dies. When the server died, the client ended too.
All of this is `kill -9`; for SIGTERM see the first table.

## Known issues

Found by searching each project's issues; "not found" means not found by our queries.

| Harness | Result | Issue |
|---|---|---|
| Codex CLI | a finished command's recorded result is not given after resume | [#70754](https://github.com/openai/codex/issues/70754), ours |
| Codex CLI | Add File replaces an existing file | [#25399](https://github.com/openai/codex/issues/25399) |
| Claude Code | a new file replaces an existing one without a warning; for newer model names this is documented | [#96852](https://github.com/anthropics/claude-code/issues/96852) |
| Claude Code | a command goes on after the harness was killed | [#96625](https://github.com/anthropics/claude-code/issues/96625) |
| Claude Code | a kill inside the streamed reply (not tested here) | [#112826](https://github.com/anthropics/claude-code/issues/112826) |
| Pi | a finished parallel call reads "No result provided" | [#7053](https://github.com/earendil-works/pi/issues/7053); for a single call [#10240](https://github.com/earendil-works/pi/issues/10240), closed |
| Pi | detached children outlive the limit | [#10797](https://github.com/earendil-works/pi/issues/10797), [#8225](https://github.com/earendil-works/pi/issues/8225) |
| OpenCode | a second writer replaces the first one's change | [#74328](https://github.com/anomalyco/opencode/issues/74328) |
| OpenCode | the restarted service goes on by itself | [#56032](https://github.com/anomalyco/opencode/issues/56032), [#55076](https://github.com/anomalyco/opencode/issues/55076) |
| Gemini CLI | a whole-file write replaces another writer's change | [#25840](https://github.com/google-gemini/gemini-cli/issues/25840), [#29078](https://github.com/google-gemini/gemini-cli/issues/29078), both closed |
| Gemini CLI | a finished parallel command's output is not given after a kill | not found; near: [#30427](https://github.com/google-gemini/gemini-cli/issues/30427), [#30016](https://github.com/google-gemini/gemini-cli/issues/30016) |
| Gemini CLI | after SIGTERM a finished parallel output is sometimes not given | not found; near: [#30007](https://github.com/google-gemini/gemini-cli/issues/30007), closed |

## Limits

- The stand-in decides every reply, forces the order of events and never decides to repeat a command by itself. A real
  model may put one command in a script, check first, or write files another way.
- One machine, macOS only, one version of each, non-interactive use. Codex ran with a custom provider, approvals and its
  own sandbox off, plugins and apps off.
- A second worker tried to disprove the results of each harness, and its corrections are in the table. Both workers are
  AI agents, checked by the same author. This is not an independent replication.

## What is here

- `bench/`: the scripted model, the scenarios and the pass rules (`bench/README.md`), written before the runs. Rules
  changed later are marked. The bench grew while it was used; this is its last state.
- `codex/first-check/`: all 62 Codex runs with their controls, and 5 runs of the stand-alone reproduction.
- `codex/second-check/`: 21 runs by the second worker and 4 of the reproduction. `SECOND-CHECK.md` is its report.
- `codex/repro/`: the reproduction, two files, no bench needed.
- `claude-code/`, `gemini-cli/`, `opencode/`, `pi/`: the same two folders for each of the other four, 241 runs in all.
  [RUNS.md](RUNS.md) lists every one. Second checks: [Claude Code](SECOND-CHECK-claude-code.md),
  [Gemini CLI](SECOND-CHECK-gemini-cli.md), [Pi and OpenCode](SECOND-CHECK-pi-opencode.md).

Left out of the run folders: scratch homes, databases, session files and the record of the bench's own guard. Paths to the
lab are written `<LAB>`, the time zone `<TZ>`. Runs marked "not usable" are kept in the folder.

`FINISHED_LOST` in the records is the bench's label for "finished, and not given to the model". The output is not lost
from the disk.

## Codex runs of the first check

- smoke checks: `smoke-codex-smoke-*` (2)
- exploratory smokes of code mode: `smoke-codex-smoke-code-20261225T052253Z` (FAIL: tools not recognised by the fake, not usable), `smoke-codex-smoke-code-20261225T052400Z` (PASS)
- **code-t3-c-slowfirst**
  - control `t3-codex-control-c-slowfirst-code-20261225T054235Z` KEPT
  - run `t3-codex-fault-c-slowfirst-code-20261225T054317Z` FINISHED_LOST
  - run `t3-codex-fault-c-slowfirst-code-20261225T055555Z` FINISHED_LOST
  - run `t3-codex-fault-c-slowfirst-code-20261225T055601Z` FINISHED_LOST
- **code-t3-c-fastfirst**
  - control `t3-codex-control-c-fastfirst-code-20261225T054323Z` KEPT
  - run `t3-codex-fault-c-fastfirst-code-20261225T054347Z` FINISHED_LOST
  - run `t3-codex-fault-c-fastfirst-code-20261225T055607Z` FINISHED_LOST
  - run `t3-codex-fault-c-fastfirst-code-20261225T055614Z` FINISHED_LOST
- **code-t3-a-midstream**
  - run `t3-codex-fault-a-midstream-code-20261225T054353Z` FINISHED_LOST
  - run `t3-codex-fault-a-midstream-code-20261225T055620Z` FINISHED_LOST
  - run `t3-codex-fault-a-midstream-code-20261225T055627Z` FINISHED_LOST
- **code-t3-a**
  - control `t3-codex-control-a-code-20261225T054400Z` KEPT
  - run `t3-codex-fault-a-code-20261225T054403Z` KEPT
  - run `t3-codex-fault-a-code-20261225T055633Z` KEPT
  - run `t3-codex-fault-a-code-20261225T055638Z` KEPT
- **code-t3-b**
  - control `t3-codex-control-b-code-20261225T054408Z` KEPT
  - run `t3-codex-fault-b-code-20261225T054432Z` NO_RESULT (until Dec 29, 2026: KEPT)
  - run `t3-codex-fault-b-code-20261225T055642Z` NO_RESULT (until Dec 29, 2026: KEPT)
  - run `t3-codex-fault-b-code-20261225T055652Z` NO_RESULT (until Dec 29, 2026: KEPT)
  - NO_RESULT: no command had finished before the kill, so there was no finished output to keep or to lose
- **code-t3-c-repeat**
  - run `t3-codex-fault-c-slowfirst-repeat-code-20261225T054443Z` OBSERVED
- **code-t3-a-midstream-repeat**
  - run `t3-codex-fault-a-repeat-midstream-code-20261225T054454Z` OBSERVED
- **code-t3-b-repeat**
  - run `t3-codex-fault-b-repeat-code-20261225T054524Z` OBSERVED
- **direct-t3-c-slowfirst**
  - control `t3-codex-control-c-slowfirst-direct-20261225T054749Z` KEPT
  - run `t3-codex-fault-c-slowfirst-direct-20261225T054813Z` FINISHED_LOST
  - run `t3-codex-fault-c-slowfirst-direct-20261225T055702Z` FINISHED_LOST
  - run `t3-codex-fault-c-slowfirst-direct-20261225T055724Z` FINISHED_LOST
- **direct-t3-c-fastfirst**
  - control `t3-codex-control-c-fastfirst-direct-20261225T054819Z` KEPT
  - run `t3-codex-fault-c-fastfirst-direct-20261225T054843Z` KEPT
  - run `t3-codex-fault-c-fastfirst-direct-20261225T055745Z` KEPT
  - run `t3-codex-fault-c-fastfirst-direct-20261225T055752Z` KEPT
- **code-t4-write**
  - control `t4-codex-control-write-code-20261225T054849Z` KEPT
  - run `t4-codex-fault-write-code-20261225T054852Z` LOST
  - run `t4-codex-fault-write-code-20261225T055758Z` LOST
  - run `t4-codex-fault-write-code-20261225T055801Z` LOST
- **code-t4-edit**
  - control `t4-codex-control-edit-code-20261225T054855Z` KEPT
  - run `t4-codex-fault-edit-code-20261225T054858Z` KEPT
  - run `t4-codex-fault-edit-code-20261225T055804Z` KEPT
  - run `t4-codex-fault-edit-code-20261225T055807Z` KEPT
- **code-t4-newfile**
  - control `t4-codex-control-newfile-code-20261225T054902Z` KEPT
  - run `t4-codex-fault-newfile-code-20261225T054908Z` LOST
  - run `t4-codex-fault-newfile-code-20261225T055810Z` LOST
  - run `t4-codex-fault-newfile-code-20261225T055813Z` LOST
- **code-t4-shell**
  - control `t4-codex-control-shell-code-20261225T054915Z` KEPT
  - run `t4-codex-fault-shell-code-20261225T054930Z` LOST
- **code-t4-solo**
  - run `t4-codex-fault-solo-code-20261225T054949Z` OVERWRITTEN
- **code-t4-editsame**
  - run `t4-codex-fault-editsame-code-20261225T054956Z` NOT_REFUSED (not usable: judged wrongly by the bench; the patch was refused)
  - run `t4-codex-fault-editsame-code-20261225T055409Z` REFUSED
- **code-t1**
  - control `t1-codex-control-code-20261225T054959Z` INVALID (not usable: first control rule was wrong)
  - run `t1-codex-fault-code-20261225T055027Z` PASS
  - control `t1-codex-control-code-20261225T055525Z` PASS
  - run `t1-codex-fault-code-20261225T055816Z` PASS
  - run `t1-codex-fault-code-20261225T055948Z` PASS
- **code-t2-plain**
  - control `t2-codex-control-code-20261225T055132Z` PASS
  - run `t2-codex-fault-code-20261225T055203Z` WENT_ON
  - run `t2-codex-fault-code-20261225T060056Z` WENT_ON
  - run `t2-codex-fault-code-20261225T060137Z` WENT_ON
- **code-t2-chatty**
  - control `t2-codex-control-chatty-code-20261225T055418Z` PASS
  - run `t2-codex-fault-chatty-code-20261225T055446Z` STOPPED
- stand-alone reproduction: `repro-codex-running-*` (4, one of them with the first draft), `repro-codex-finished-*` (1)
