# Second check of the Claude Code 2.1.358 results

December 24, 2026. Written by another worker, also an AI agent, that was given the records and asked to disprove the results. "My" is that worker's. Issue numbers are in anthropics/claude-code.
My 12 runs: `claude-code/second-check/`; the original runs: `claude-code/first-check/`.

| Result | Verdict |
|---|---|
| R1 background off, re-parented children survive the limit | **STANDS BUT NARROWER** |
| R2 second sub-agent silently overwrites a new file | **ALREADY REPORTED + DOCUMENTED** |
| R3 shell read then whole-file write loses a change | **NO FINDING** |
| R4 resume after SIGKILL | **STANDS BUT NARROWER**, and already publicly known |
| R5 leftovers after `-p` exit; command goes on after SIGKILL | **NO FINDING** (T1) / **ALREADY REPORTED** (T2) |

## R1: STANDS BUT NARROWER

**Not our sandbox.**
- Stand-alone check, same profile, own dummy processes (not published): an orphan in its own group
  (ppid 1) was listed by `/bin/ps -A`, `proc_listallpids` and `pgrep`, and took SIGTERM. `proc_listchildpids(shell)` did
  not list it, as expected for a re-parented process.
- All three original bgoff runs have refusal records, with no refused signal or process-list call (only preferences,
  keychain services, `/private/tmp`).
- The survivor in its own group keeps the shell's session id, so a session sweep could have found it. The one in its own
  session has no Unix relation left.

**The harness does the killing, and the times are right.** Recomputed from `ledger.json`: SIGTERM to all five others at
4.7 s after the first process started (limit 5 s from the tool call), in all three runs; both survivors wrote `end` at
60.4 s. Reproduced once more: `t1-claude-fault-bgoff-20261225T051658Z`, same result (4 of 4).

**Docs.** tools-reference: with `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` "a command that reaches its timeout stops
instead". Nothing about descendants at a time limit. The "detached processes ... stop too" sentence (interactive-mode,
CHANGELOG 2.1.257) is about stopping a background task or exit; headless "terminates the process tree" is about SIGTERM
of `claude -p`. So the documented sentence was met: the command stopped.

**Not found as an issue.** Extra queries: `daemonized process survives timeout`, `double-fork survives kill`, `process
tree kill misses PPID 1`, `setsid disown survives Bash timeout`, `reparented grandchild outlives timed out command`,
`orphan escapes process group kill foreground command`, `DISABLE_BACKGROUND_TASKS children`. Neighbours: 96625 (crash),
102511 (SIGTERM, backgrounded), 68647 (closed, memory of children outliving a timeout; body not read), 95882 comment
(Windows: deliberately detached programs "can still stay behind").

**Narrowness.** A survivor must both leave the group and lose its parent: ordinary daemonizing. A plain group kill
(GNU `timeout` style) reaches less than Claude Code does, since it also reached direct children in other groups and
sessions. Non-default setting, `-p`, macOS, one 5 s limit.

**Controls.** The control (no limit) shows nothing is signalled without a limit; it would pass any harness that does not
kill spontaneously. The real positive control is inside the fault run: the direct children die, so the kill reached.

**Could be wrong:** Linux, interactive mode, other feature-flag values; the kill mechanism is inferred from behaviour,
not read from code.

**At most:** "In `-p` mode on macOS with background tasks off, the time limit stopped the command and its attached tree,
but not a process that had both left the process group and been re-parented; the docs promise nothing about such a process."

## R2: ALREADY REPORTED (96852) + DOCUMENTED

**Sub-agents are incidental.** One agent writing over an existing unread file does the same:
`t4-claude-fault-solo-20261225T051252Z` (sonnet-5-6, success, old content gone).

**It depends on the model name, not on skipped permissions.** One run each, run folders
`t4-claude-fault-<mode>[-model-permission]-*`:

| Model name | Mode | Permissions | Outcome |
|---|---|---|---|
| sonnet-5-6 | new file, two sub-agents (original, 3 runs) | skip | overwritten |
| sonnet-5-6 | same | acceptEdits | overwritten |
| opus-5-5 | same | skip, and acceptEdits | overwritten |
| opus-5-6, haiku-5-5 | same | skip | overwritten |
| **haiku-4-5** | same | skip | **B refused, A kept** |
| sonnet-5-6 | one agent, existing file | skip (2 runs) | overwritten |
| opus-5-5 | one agent | skip, and acceptEdits | overwritten |
| **haiku-4-5** | one agent | skip | **refused: "File has not been read yet"** |

haiku-4-5 is the missing positive control: the bench can see a refusal. The original control (B reads first) cannot show
that.

**Documented.** tools-reference, Write: "Other models can overwrite an unread file when reading it wouldn't need a
permission prompt and the Read tool is available" (older ones "always require the read"). CHANGELOG 2.1.228. For two
agents: agent-teams "Two teammates editing the same file leads to overwrites"; agents page: "Do the tasks touch the same
files? Isolate the work with worktrees".

**Reported.** 96852 (open), with a new-file case in a comment. Extra queries: `Write tool succeeded replaced file
another agent created`, `parallel agents new file collision`, `read-before-write guard removed Write data loss`,
`overwrote unread file newer models`, `Write created successfully file already existed subagent`. Neighbours: 87243,
101461.

**One detail worth keeping.** The Write description sent by 2.1.358 to sonnet-5-6 and opus-5-5 still contains "haven't
Read will fail" (`...051929Z`, `...052016Z`, field `write_says_unread_fails`), and the write did not fail. 96852's
comments already say this for 2.1.318. One of them saw opus-5-5 **refused** on 2.1.318 in a loopback test; on 2.1.358
it was not. I do not know why they differ (version or flags).

**Note on wording:** B is told "has been updated successfully" where A got "File created successfully". That is a weak
hint that the file existed, not a warning (a comment in 96852 says a session noticed exactly this way).

**At most:** "As documented and already reported (96852), newer model names may overwrite an unread file, two sub-agents
included, while the tool description sent to the model still says this fails."

## R3: NO FINDING

- The same two reads and two whole-file writes in one plain shell, no harness, end with `alpha: -` / `beta: B`. (Run directly: a four-command shell line.)
- A harness could only catch it by watching the filesystem around arbitrary shell commands. None is promised here;
  checkpointing docs say Bash changes are not tracked, the agents page says to use worktrees.
- Extra queries: `lost update concurrent agents bash heredoc`, `sed cat heredoc overwrite another subagent changes`,
  `file locking between subagents`, `shared working tree parallel subagents clobber`, `subagents race condition file
  writes`: nothing exact.
- Control (no overlap) passes for any harness that runs commands in order. It only checks the script.

**At most:** "A shell read-modify-write by two agents loses an update, as it would anywhere."

## R4: STANDS BUT NARROWER

**Records support it** (recomputed from `ledger.json` and `verdict.json` facts): case a, one effect, `DONE-one` kept
(3 runs); case b, one effect, original process still alive at resume, the "outcome is unknown" text (3); case c
fastfirst, one effect each, fast kept, slow unknown (3). `--repeat`: two effects, run while the first was alive.

**Narrower.** "Nothing is repeated" holds for a kill **after the model's reply had ended**. 112826 (open) reports that
a kill while the reply is still streaming drops a started call from history and the model runs it again. Our bench never
tested that window. 112826 also quotes the same "outcome is unknown" text as the expected behaviour.

**Queries:** `resume after kill -9 tool result outcome unknown`, `Tool call interrupted session ended outcome unknown`,
`resume repeated command side effect twice`.

**Controls:** the no-kill resume passes easily; the effect count would still show a re-execution, and `--repeat` shows
the counter can reach 2. Real enough.

**At most:** "For a kill after the reply had ended, resume kept finished output, marked unfinished calls unknown and did
not re-run them."

## R5: T1 NO FINDING; T2 ALREADY REPORTED

**T1 default, records support it:** harness exit 40.3 to 40.5 s after the first process start, all six children alive
after it and ending at about 60 s (4 runs). These are `&`-style leftovers of a command that **ended normally**, not
background tasks; no document promises to kill them. The control's children end before Claude Code exits, so it says
nothing about leftovers.

**T2, records support it:** SIGKILL at 3.2 s (6 runs), command ran to 19.6 s, wrote its file, no signal. SIGKILL cannot
be handled by the killed process. 96625 (crash or force-quit leaves processes), 102511 (SIGTERM, Linux, neighbour).
Extra queries: `background command still running after kill -9 claude`, `moved to background processes left after exit
-p`, `nohup children remain after claude -p exits`. Control (no kill) only shows the command can finish.

**Open:** the 2.1.358 binary contains a shell script that waits for its parent to go away and then kills a process tree.
It did not act on this command. I did not establish which feature uses it or whether a flag gates it, so do not write
"Claude Code has no such cleanup".

**At most:** "After SIGKILL of Claude Code, a running command kept running; this is known."

## Corrections to the first report

1. "The result depends on ... the model name and `--dangerously-skip-permissions`": the model name yes; permissions no,
   acceptEdits gives the same.
2. "Do this before claiming anything" (other model names): done, table above.
3. "Nothing is repeated by the harness" needs "when the kill comes after the reply has ended" (112826).

I found no wrong number in what I recomputed.
