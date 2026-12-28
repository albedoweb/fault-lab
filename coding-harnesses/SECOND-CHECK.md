# Second check of the Codex CLI 0.180.0 results

December 24 and 25, 2026. Another worker (also an AI agent, given the records and asked to disprove the results) read the
source at `rust-v0.180.0` (paths below are under `codex-rs/`) and made 21 more runs plus 4 of the stand-alone
reproduction: `codex/second-check/`. In the text "mine" and "my" are that worker's, "original" is the first check.
There was no stable release newer than 0.180.0 at that time. Numbers of issues are in openai/codex.

| Result | Verdict |
|---|---|
| C1 finished command's output not given to the model after kill and resume | **STANDS BUT NARROWER**, partly reported |
| C2 Add File overwrites another agent's file | **ALREADY REPORTED (25399)**, and written into a test fixture |
| T1 survivors, T2 goes on after SIGKILL | numbers hold; already reported / no promise |
| T4 Update File keeps both; shell loses one | control only / no finding |

## C1: STANDS BUT NARROWER

**The command had finished, and Codex had the result.** In every lost run the session file read **before** the signal
holds `item_completed` / `CommandExecution`, `status: completed`, `exit_code: 0`, `aggregated_output: "DONE-fast\n"`,
written 2 to 3 ms after the command's own `end` line. So it is not a race: besides the original 3 s, the kill came 5 s
and 15 s after the end (table).

**Not lost, not used.** The record stays on disk after resume. Model history is rebuilt from response items only; the
script's output item was never written, so `core/src/context_manager/normalize.rs:136` (`function_call_output`) and
`:150` (`custom_tool_call_output`) insert `aborted`. `rollout_reconstruction.rs` does not mention `ItemCompleted`. New
non-ephemeral threads are "paginated" (`app-server/.../thread_processor.rs`), which persists `CommandExecution` items
(`rollout/src/policy.rs:261`); in "legacy" history mode they would not be on disk. Say **"not given to the model"**,
not "lost" or "gone".

**Exact text** in the first resumed request, after SIGKILL:
- code mode: one `custom_tool_call` (the whole script) and one `custom_tool_call_output` with `"output": "aborted"`.
  There is no separate text for the finished or for the running command.
- direct mode: two `function_call_output`, each `aborted`.
- No `<turn_aborted>` note. `aborted` does not say "did not run"; it also does not say the outcome is unknown. In the
  same runs the slow command was still running while it was reported `aborted`.

**Fair wording.** In code mode the call that is aborted is the script. "A finished command reported as aborted" is too
strong; write: "the `exec` call is reported as `aborted`, and the output of commands that had already finished inside it
is not included". In direct mode (not what default-model users get) "a finished call is reported as aborted" is exact.

**The window closes.** Code mode's default script yield is 30 000 ms
(`core/src/config/mod.rs:1317`, `DEFAULT_CODE_MODE_EXEC_YIELD_TIME_MS`), and `exec_command` yields at 30 s at most.
With the kill 35 s after the start the output had been recorded at 30 s and was **kept**
(`...w35-KILL-seqtext...062712Z`). So the script must still be running: at most about 30 s by default.

**Correction, December 28, 2026:** 30 s is what my script asked for (`yield_time_ms` 30000), not what happens by default. A command
returns after 10 s by default. Without my setting: kill at 5 s, `aborted` 3 of 3; kill at 12 s, output kept 3 of 3 (0.180.0).

**Signals** (fast command finished, slow one running; SIGINT and SIGTERM both go to `turn/interrupt`,
`exec/src/lib.rs:1441-1452`; sent to our own recorded pid):

| Case | SIGKILL | SIGINT | SIGTERM |
|---|---|---|---|
| code mode, one script, two commands | not given: `aborted` (mine: 5 s ×2 shapes, 15 s ×2; original 3 s, 6 runs) | not given: `aborted by user after 5.2s` (3 of 3; 5 and 15 s) | not given: same (3 of 3; 5 and 15 s) |
| code mode, one command done, reply still streaming | not given: `aborted` (15 s; original 3 of 3) | **kept** (3 of 3) | **kept** (1) |
| direct mode, slow call first | not given: `aborted` (15 s; original 3 of 3) | **kept** (3 of 3) | not run |

Under SIGINT/SIGTERM the running command is killed, and the model also gets a note: the turn was interrupted on purpose,
aborted commands "may have partially executed". That is honest about the script, but still omits the finished output.
So the ordinary Ctrl-C case exists **only for code mode with a finished command inside an unfinished script**.

**Do real scripts hold several commands?** Seven bundled models (gpt-6-sol, 6-astra, 6-luna, 6.1-sol, 6.1-terra,
6.2-sol, 6.2-astra; `models-manager/models.json`) are told: "Batch independent searches and reads in one functions.exec
using await Promise.allSettled([...]); ... Keep dependencies, edits, approvals, waits, and adaptive follow-ups
sequential." and "Dependent operations, approvals, mutations, ... can be sequential." So batching is asked for **reads**,
where a repeat usually changes nothing. The default in 0.180.0, gpt-6.3-astra, has no such sentence in its bundled text. Server-side
instructions and real model behaviour were not measured. "Sequential" can also mean two awaits in one script, which is
equally affected (`--script seqtext`, 5 s: `aborted`).

**Repeat of the command** was shown only with a scripted model told to repeat. That is not evidence of what a real model
does.

**Documented / intended.** `normalize.rs:97` comment: recovered sessions "can inherit a call before its output was
written": the synthetic `aborted` is intended for unfinished calls. `core/tests/suite/abort_tasks.rs:657` expects an
`aborted` output after an interrupt. The non-interactive docs page documents `resume` (by `--last` or id) and says
nothing about interrupted calls or signals.

**Resume** used the documented `codex exec resume --last <prompt>`.

**Issues.** 15379 (open), comment of October 28: `kill -TERM` / SIGHUP on 0.165.0, resumed record `aborted` although the
work completed, with a request to say "outcome unknown". There the process was **still running** and finished later, and
0.165.0 did not handle SIGTERM (0.180.0 does). The case "already finished, output on disk, not given" was not found.
29773: missing outputs, cause unknown, no kill. 21994 (closed): children outlive a killed parent. 37226: write
coordination request. New queries (first 8 each): `resume tool output aborted but command succeeded`; `session killed
tool result replaced with aborted`; `function call output aborted after crash resume`; `rollout missing
function_call_output command completed`; `resume reruns command that already succeeded`; `SIGKILL codex exec resume lost
output`; `Promise.all one command finished output lost`; `code mode script interrupted partial results lost`; `aborted
by user but command had completed`; `crash during turn tool results not persisted`; `power loss resume tool calls
aborted`; `duplicate execution after resume git commit twice`; `normalize aborted synthetic output misleading model`;
`outputs recorded only after all parallel tool calls finish`; two discussion searches. Neighbours seen by title or first
lines only: 44604, 14824, 54428, 38234.

**Controls.** The no-kill control passes any working resume. The real positive controls are kept results after a fault:
reply ended (original, 3 of 3), the 35 s run, and SIGINT in direct and midstream.

**Honest sentence.** "In `codex exec` 0.180.0 code mode, if Codex is killed while one `exec` script is still running,
resume tells the model only `aborted` (or `aborted by user` after Ctrl-C) for the script, although the finished
commands' outputs are in the session file."

## C2: ALREADY REPORTED

Same thing as 25399 (open). `apply-patch/src/lib.rs:473-487` writes without an existence check; the fixture
`apply-patch/tests/fixtures/scenarios/011_add_overwrites_existing_file` expects the overwrite, and a comment in 25399
says so. The second agent is incidental: one agent does it (original `solo` run). Records recomputed: 3 LOST (file
present), 3 LOST (new file), one OVERWRITTEN. `REFUSED` control is real: the bench can see a refusal.
Sentence: "Known (25399): Add File replaces an existing file, another agent's included, and returns success."

## T1, T2, T4 others: recomputed from `ledger.json` and `verdict.json`

- T1: result at 2.11 s, `codex exec` exit at 9.9 to 10.0 s, own-group and own-session children ended at 60.3 to 60.5 s
  (3 runs). The control only shows that children can run to their end; it would not catch a harness that leaks.
- T2: kill at 3.2 s; quiet command wrote its file, last heartbeat 19.7 to 19.8 s, SIGPIPE at 20.3 s (3 runs); printing
  command SIGPIPE at 3.0 s (1 run; do not generalise).
- T4: Update File kept both (3); shell lost one (1, no finding, same in any shell). The no-overlap controls only check
  the script.
- No wrong number found.

## Corrections to the first report

1. "A SIGTERM or Ctrl-C ... was not tested": tested, table above.
2. "Output is gone / lost": it is on disk and not given to the model.
3. Add the 30 s bound.
4. "A real model that runs one command per script loses only the running one" is right; add that bundled prompts ask to
   batch reads and to keep mutations sequential.

## Runs

One of the 21 is not a valid kill test (`...w35-KILL-all...061223Z`: Codex had already exited); it is used only for the
fact that the output was recorded at 30 s. No recorded process was left running.
