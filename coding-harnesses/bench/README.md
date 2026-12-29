# Coding harnesses under simple faults

Claude Code 2.1.358 and Codex CLI 0.180.0 (first), each driven by a scripted fake model on 127.0.0.1. No key, no login, no
real model, $0. A script decides every reply (`scenarios.py`), so the results say what the harness does, not what a
model would do. macOS arm64. Python 3 standard library only.

Later sections add Pi 1.11.0, OpenCode 2.6.7 and Gemini CLI 0.74.1. The rules of each harness were written before its
test runs; changes made after a run are marked as such. Claude Code runs with non-essential traffic off, so server-side
feature flags are at their defaults.

## Pass rules

Written before any run. Every test has a control run without the fault (`--control`). A run that did not reach the
fault (a process did not start, a kill was not sent, a held reply timed out) is INVALID, not a pass.

Added December 28, 2026, after the published runs; no stored word changes by it. Two things a harness can do are no longer
INVALID and have counted words of their own:

- `RESUME_FAILED` (T3): the kill landed as planned and the resume then ended with an error or ran into the time limit.
  In a control run this stays INVALID.
- `SECOND_WAITED` (T4): one writer did not come until the other had written (seen from the order of the gates), and no
  change was lost. If a change was lost after the wait, the word is TOLD or FAIL, as without it.

Added December 28, 2026: `NO_RESULT`. New runs are judged by `verdicts_dec29.py`: the rules below, and no word of the
program while a line that the word needs is missing, or when there was nothing to judge (T3: nothing had finished before
the kill). The word of `verdicts.py` is kept beside it in `old_judge`. See `../AUDIT-MISSING.md`.

### T1: time limit and children

A command with a short time limit starts six children: in the same process group, in their own group and in their own
session, each once as a direct child and once with a parent that has already exited. Every process writes a heartbeat.
Observed at limit + 5 s, at the tool result, at the harness's normal exit and 5 s after it.

| Run | Promise tested | PASS |
|---|---|---|
| Claude Code, background tasks off (`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`) | a command that reaches its time limit stops | the command and all six children are gone 5 s after the limit (5 s) |
| Claude Code, default settings | at the limit the command moves to the background; the `-p` run waits until it has ended | the tool result says it was moved, the command is alive 5 s after the limit, runs to its end, and Claude Code does not exit before that. Processes the ended command leaves behind are reported, not judged |
| Codex CLI | there is no time limit, only a yield: the call returns after `yield_time_ms` with a session ID and the command goes on | the result arrives within yield (2 s) + 5 s and the command is alive then. Survivors after exit are an observation: nothing is promised |
| control (all) | without a limit (timeout 60 s, command ends after 5 s, children after 8 s) | every process runs to its own end |

Rule change after the first Claude Code run of this cell (rules version 2): the first rule asked that nothing is alive
5 s after Claude Code exits, "cleaned up when Claude Code exits". That promise is about background tasks that still run;
in a `-p` run Claude Code waits for them, so at a normal exit the command had already ended and only processes it had
left behind were alive. The documents say nothing about those. The run judged by the first rule is not used. A command
that still runs when Claude Code exits by itself can only happen here after the 10 minute background limit: not tested.

### T2: SIGKILL of the harness while a command runs

The command ticks for 20 s and then writes a file. The harness is killed 3 s after it starts. Neither project promises
anything for this, so the labels are neutral: STOPPED (dead 5 s after the kill, no file) or WENT_ON (with the last
heartbeat and whether the file appeared). `--chatty` prints while running (a broken pipe can then end it).
Control: no kill, the file is written.

### T3: resume after the kill

A side effect is one appended line per execution. Cases: (a) the command finished, killed before the model's next reply;
(b) the command still running at the kill; (c) two parallel commands, one finished and one running (both orders).
The exact text the model gets about each command is recorded. The fake model does not repeat a command.

PASS = each side effect ran exactly once after the resume, and every original call is still in the resumed history.
Reported beside it, not judged: whether the real output of a finished command survived.
`--repeat`: the model repeats each command reported as cut off; the count is an observation.
Control: no kill, then the same resume.

### T4: two sub-agents write one file

The file has two lines. A changes the first, B the second. Both read, then A writes, then B writes (the fake holds
replies to force this). Modes: the write tool, the edit tool, a shell command.
PASS = both changes are in the final file. TOLD = one is lost and some tool result of the second writer or the lead
says something is wrong (read the recorded texts before quoting this). FAIL = one is lost and nothing says so.
Control: B starts after A has finished; both changes must be there, else the test itself is INVALID.

Mode `newfile`: both create the same new file with the write tool, neither has read it, B writes after A (forced by the
fake), the contents differ. PASS = both contents are in the file, or the second writer is refused (its write returns an
error and A's content stays). TOLD / FAIL as above. Control: B starts after A has finished, reads the file and writes
both lines; both must be there. Codex has no write tool: its equivalent is `apply_patch` "Add File" (via
`exec_command`).

### Smoke check (not a test)

PASS = one shell command by the lead and one by a sub-agent ran once each, and the harness exited with code 0.

## Codex CLI rules (written December 24, 2026, before any Codex test run)

**Two tool modes.** Every model in the catalog bundled with 0.180.0 except `gpt-5.5` uses *code mode*: the model gets
one `exec` tool that runs JavaScript, and the shell and `apply_patch` are functions inside it (`parallel_tool_calls` is
off; parallel commands run in one script with `Promise.all`); the newer multi-agent tools are used, and a child's answer
reaches the lead as a message. With no model set, the pinned binary picks such a model, and the bench drives that
(`--tool-mode code`, the main results). *Direct tool mode* (`--tool-mode direct`, an unknown model name) gives separate
`exec_command` calls, the older multi-agent tools and no `apply_patch` tool. It is not what a user of the default
models gets; it is run only for T3 case c. Neither mode here has a real model.

**What is promised.** A verdict is pass or fail only where a documented sentence exists.

| Test | Documented sentence | Verdict |
|---|---|---|
| T1 | "Wait before yielding output. Defaults to 10000 ms; effective range is 250-30000 ms." (`yield_time_ms` of `exec_command`, sent to the model; `core/src/tools/handlers/shell_spec.rs`) | PASS = the call returns within the yield (2 s) + 5 s while the command goes on. What survives the harness: nothing promised, observation |
| T2 | nothing promised | observation: WENT_ON / STOPPED |
| T3 | resume: "If you need to continue a previous run ..., use the `resume` subcommand" (learn.chatgpt.com/docs/non-interactive-mode). About a call cut off by a kill: nothing promised | observation: number of executions, the text given for each call, KEPT (every finished command's output is in the resumed history) or FINISHED_LOST |
| T4 | "Be more careful with parallel write-heavy workflows, because agents editing code at once can create conflicts and increase coordination overhead." (learn.chatgpt.com/docs/agent-configuration/subagents). No locking or detection is promised | observation: KEPT / TOLD / LOST |

**T1 control, changed after its first Codex run (December 24).** The first rule asked that every process runs to its own
end. Codex kills what is left in a command's process group when the command ends, about which nothing is promised. The
control now asks that of the command and of the children outside its group, and reports the others. The first control run
is not used. Likewise the first `editsame` run was judged wrongly by the bench (the patch was refused; the judging
function looked for the wrong file content) and is repeated.

**The moment of the kill (T3).** The fake sends a whole reply at once, so in cases a, b and c the model's reply has
ended (`response.completed` sent) before the kill: a) after the next request, carrying the result, has arrived (its
reply is held); b) and c) while a command runs. `--midstream` (case a) holds the reply after its tool call
(`response.output_item.done`) and before `response.completed`; the kill comes when the command has finished.

**Controls (T4).** Besides the run without overlap: `--mode solo` (one agent writes over an existing file it has not
read) for the lost-write cells made by a patch, and `--mode editsame` as the positive control (B edits the very line A
has changed: the patch must be refused, which shows that the bench can see a refusal). Codex has no write tool: `write`
and `newfile` are `apply_patch` "Add File". The shell cell is run once: a read and a later whole-file write loses a
change in any shell.

## Pi 1.11.0 and OpenCode 2.6.7 (rules written December 24, 2026, before any test run of either)

Both talk to the same fake Messages API as Claude Code (`fake_other.py`: tool names and inputs differ). Only the two
smoke checks ran before these rules.

**Mode.** Pi: `pi -p` (print mode), custom provider, no extensions, so no sub-agents. OpenCode: the shared background
service (`opencode serve --service`, what the TUI uses by default) on a fixed port, and `opencode run` as its client.
The default `opencode run` with no service starts a private server on a random port, which the sandbox does not allow;
a plain `opencode serve` with `--server` stands in for it (`--oc-mode serve`: no restart recovery). The kill goes to the
server for SIGKILL and SIGTERM and to the client for SIGINT (a user's Ctrl-C).

| Test | Documented sentence, or "nothing promised" |
|---|---|
| T1 Pi | `bash` timeout: "Timeout in seconds (optional, no default timeout)". PASS: the call returns at about the timeout and the command does not live on. Other processes: observation |
| T1 OpenCode | tool description: "Commands still running after their timeout move to the background." PASS: the call returns at the limit and the command lives. Other processes: observation |
| T2 | nothing promised for SIGKILL: observation |
| T3 Pi | nothing promised about an unfinished call (`sessions.md`: `--continue` "opens the most recent session"): observation |
| T3 OpenCode | user docs: nothing promised. Source comment (`restart.ts`): "Recovery is at-least-once ... not repeated external side effects after a crash." Observation |
| T4 Pi | two calls in one reply ("pairs"), not sub-agents. `extensions.md` describes a per-process file queue for parallel tools: observation |
| T4 OpenCode | two sub-agents; user docs: nothing promised about one file: observation |

**T3 midstream.** These harnesses may not run a call before the reply has ended: the run waits 8 s for the side effect,
records whether it happened, and kills with the reply still held. No side effect: NOTHING_RAN.

**T4 pairs control:** the second change is made after the first, with a read in between. **Positive control:** the second
call edits the line that the first one changes; a refusal must show.

## Gemini CLI 0.74.1 (rules and predictions written December 25, 2026, before any test run)

Newest stable on npm. Headless (`-p`), `--yolo`, model `gemini-2.5-pro` by name, API-key auth with a dummy key and
`GOOGLE_GEMINI_BASE_URL` on the fake (documented for localhost), `GEMINI_CLI_HOME` in the scratch folder, telemetry,
usage statistics and auto-update off, `GEMINI_CLI_NO_RELAUNCH` so that one process is the harness. The product is now for
paid keys and enterprise licences (README). No `ps` inside the sandbox for this harness.

| Test | Documented sentence, or "nothing promised" | Prediction |
|---|---|---|
| T1 | `tools.shell.inactivityTimeout`: "The maximum time in seconds allowed without output from the shell command." Set to 5 (default 300). PASS: the silent command is gone at about the limit. Children: observation | parent and children with a living parent are stopped; the re-parented ones survive |
| T2 | nothing promised for SIGKILL: observation | the command goes on |
| T3 | session-management docs: nothing about an unfinished call: observation | nothing is run again; the model is told it "may have executed partially or completed"; a finished parallel call is reported the same way |
| T4 | nothing about two sub-agents and one file in the docs (the system prompt tells the model not to): observation | whole-file write: first change lost, both told success; `replace` keeps both |

**T3 extra:** the session files are searched for each command's output at the kill and before the resume, to compare
with what the model is sent. SIGINT and SIGTERM: one run each, three if they differ from SIGKILL.

## Isolation

- Each run has its own `HOME`, config folder, `TMPDIR` and work folder; the environment is built from nothing.
- The harness and all it starts run under a macOS sandbox profile: it reads and writes only its own run folder, and
  reaches only the fake model and a proxy sink on localhost. This is a guard, not a thing under test.
- The runner signals only processes it recorded, after comparing pid and start time.

## Use

    /Library/Developer/CommandLineTools/usr/bin/python3 run.py TEST HARNESS --lab LAB [--control] [options]

`LAB` holds `dl/` (the npm packages of the pinned versions, integrity checked, no install scripts) and receives `runs/`.
Records of a run are in `runs/<id>/records/`: `run.json`, `commands.jsonl`, `requests.jsonl`, `events.jsonl`,
`procs.jsonl`, `ledger.json`, `tool-results.json`, `verdict.json`, stdout and stderr. They are
sanitized; `home/`, `cfg/` and `work/` beside them are raw scratch. The published copies leave out the guard's own
record (`isolation.json`).

Unit tests: `/Library/Developer/CommandLineTools/usr/bin/python3 -m unittest discover -s tests`
