# Second check of the Pi 1.11.0 and OpenCode 2.6.7 results

December 25, 2026. Written by another worker, also an AI agent, that was given the records and asked to disprove the results. "My" is that worker's. Issue numbers are in earendil-works/pi (Pi) and anomalyco/opencode (OpenCode).
My 22 runs: `pi/second-check/` and `opencode/second-check/`.

| Result | Verdict |
|---|---|
| Pi: finished parallel output not given after kill | **ALREADY REPORTED (7053)**, exactly; numbers hold |
| Pi: command goes on after SIGKILL; interrupted single call | observation, nothing promised; 10240 for the history text |
| OpenCode: whole-file write between sub-agents loses a change | **ALREADY REPORTED (74328)**; now 3 of 3 |
| OpenCode: new file between sub-agents | holds 3 of 3; one agent overwrites too, so sub-agents are incidental |
| OpenCode: restarted service asks the model by itself | stands as behaviour; in source, not found in docs; 56032 |
| Four-harness table | holds after rewording; the README has the reworded table |

## Pi

- **Did Pi receive the result?** Yes: the JSON output carries `tool_execution_end` for the fast call with `DONE-fast`,
  seconds before the kill. **On disk?** No: the session file has 0 `toolResult` lines and no file under the run's
  `cfg`, `home`, `tmp`, `work` holds `DONE-fast`. Unlike Codex, there is nothing to recover.
- **Window:** `packages/agent/src/agent-loop.ts:646-652` awaits `Promise.all`, then writes the results. It is as long as
  the slowest call; bash has no default timeout. A kill 60 s after the fast call ended: same
  (`t3-pi-fault-c-slowfirst-w60-KILL-all-p0-20261225T081043Z`).
- **Signals:** SIGINT case c 3 of 3 and case b 3 of 3: "No result provided", slow command still running. SIGTERM (3 of 3,
  earlier runs): finished output kept, running call "Command aborted". `-p` has no SIGINT handler; the TUI's Escape was
  not run.
- **Issues:** 7053 (open, reopened, "inprogress") states the same cause and the same text, including "aborts or kills
  the process". Not a near match: exact. 10240 (closed, not planned): single call after an external kill, exact. 10797
  (open) is about the bash **timeout** and a detached process group: covers the T1 survivors, **not** the command that
  goes on after SIGKILL of Pi.

## OpenCode

| Run kind | n | Result |
|---|---|---|
| two sub-agents, whole-file write, both read first | 3 (1 old + 2) | A's change lost, both told "Wrote file successfully" |
| control: B after A | 3 (1 + 2) | both lines kept |
| two sub-agents, one new file | 3 (1 + 2) | A lost; B told "Wrote file successfully: new.txt" |
| control: B reads, then writes | 3 (new) | both lines kept |
| positive control: B edits the line A changed | 3 (1 + 2) | refused: "Could not find oldString ..." |
| one agent writes over an unread file | 3 (1 + 2) | overwritten |
| server SIGTERM, running / finished plus running | 3 each | "Tool execution interrupted"; finished output kept; command killed |

- "Lost, nobody told" is exact for the bytes and the answers. The new-file case needs a remark: B is told "Wrote", not
  "Created", which is a weak hint that the file existed. The order is forced by held replies.
- 74328 (open, fix PR named in the reading) covers it: `write` checks neither a read nor a change, "another session".
  The tools page: `write` "creates or completely replaces a text file"; nothing promises protection.
- **Restart:** `core/src/session/execution/restart.ts` holds the message and says "Recovery is at-least-once ... not
  repeated external side effects after a crash". I found no sentence about it on the tools page or in the first part of
  the server page (the rest was not read). **Run twice:** every command in every Pi and OpenCode run, old and new, has
  one effect line. The fake model never asked again, so this says nothing about a real model.

## The four-harness table: what I would not sign, and changed

- Claude's and Codex's texts were paraphrased or without their unit: now quoted; Codex `aborted` is for the script, only
  while it is unfinished, and the output is on disk.
- Pi "not given" without saying that Pi had the result but not on disk: added.
- "Does the harness run a command again: no (3 of 3)" for Claude: only for a kill after the reply had ended.
- OpenCode SIGINT goes to the client while the server lives: not the same fault as in the other columns; said so.
- Pi "two calls in one reply, lost": two scripted whole-file writes overwrite by construction. Marked no finding.
- Codex and OpenCode write losses have open issues (25399, 74328): now in the cells.
- Header said `-p` mode for all; no TUI was tested anywhere: said so.

A maintainer could still object: one machine, a scripted model, the forced order in the two-writer rows, and OpenCode in
service mode only (the private server of a plain `run` was not run).
