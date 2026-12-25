# Second check of the Gemini CLI 0.74.1 results

December 25, 2026. Written by another worker, also an AI agent, that was given the records and asked to disprove the results. "My" is that worker's. Issue numbers are in google-gemini/gemini-cli.

Cells recomputed from requests.jsonl, events.jsonl, ledger.json, session files and work folders of the 58 runs (not from
verdict.json). Source: the installed bundle (`bundle/`: `gemini-MWEZKRBQ.js`,
`chunk-PG6NRKGF.js`, `chunk-DITU2RPV.js`, `interactiveCli-DVPLPHFV.js`; MWEZ is the one `gemini.js` names). My 7 runs:
`gemini-cli/second-check/`.

| Result | Verdict |
|---|---|
| Finished parallel output not given after kill -9 | **STANDS** (6 of 6, both orders); "not found" stands |
| Finished, reply ended; running call; harness re-runs nothing | stands |
| Midstream after SIGKILL | stands; **the text "history holds go" is wrong for SIGINT/SIGTERM** |
| SIGTERM loses a finished output | **STANDS, now counts**: 1 of 6 alone (2 of 9 with the old three) |
| SIGINT / SIGTERM other cells | hold, three wordings need correction |
| Writes by two sub-agents | bytes stand; "nobody told" needs the new-file remark |
| T1, T2 | numbers hold; "as predicted" is not exact for T1 |

## What the raw records give

- kill -9, case a: resumed request holds `DONE-one`, 3 of 3. Case b: the check-first text, command alive after the signal, 3 of 3.
  Case c (3 slow-first, 3 fast-first): the fast command ran to its end before the kill, its output is in no session file, both
  calls get the check-first text. Every command has one effect line. Controls c give both outputs.
- Midstream SIGKILL 3 of 3: `tool_use` was in the stream, no effect, resumed request is context, `go`, `Continue.`
- SIGINT b 3 of 3 and SIGTERM b 3 of 3: "[Operation Cancelled]", child got SIGTERM and was gone. SIGINT c 3 of 3: fast output
  given. SIGTERM c 2 of 3 given, 1 not. **Signals in case c were run slow-first only.**
- **Midstream with SIGINT and SIGTERM (1 run each): the resumed request is context and `Continue.`, without `go`.** Resume
  printed `No previous sessions found for this project.` on stderr and started a new session (runs `...151434Z`, `...151452Z`).
- Writes: both sub-agents read before either wrote (gate order, file states); A wrote first. Whole-file: A's line gone 3 of 3,
  each told "Successfully overwrote file" with its own content. New file: A told "Successfully created and wrote to new
  file", B told "Successfully **overwrote** file". Edit: both kept 3 of 3; same line refused. Controls keep both.
- T1: 3 of 3 all stopped at 5.1 s except `owngroup-reparented` and `session-reparented`. `samegroup-reparented` was stopped.
  T2: after kill -9 the command went to its end 3 of 3 (SIGPIPE only when it printed at the end).
- Isolation: 58 runs, 229 requests, only the dummy key, nothing elsewhere. Confirmed.

## SIGTERM repeated alone (case c, slow call first, nothing else running)

| Run (UTC, Dec 25) | Signal | Signal to exit, s | Finished output in resumed request | Saved in session | `tool_result` lines before exit |
|---|---|---|---|---|---|
| 171034Z | TERM | **0.139** | **no**, both calls check-first | no | 0 |
| 171244Z | TERM | 0.311 | yes | yes | 2 |
| 171411Z | TERM | 0.300 | yes | yes | 2 |
| 171805Z | TERM | 0.314 | yes | yes | 2 |
| 172116Z | TERM | 0.315 | yes | yes | 2 |
| 172201Z | TERM | 0.311 | yes | yes | 2 |
| 172246Z | KILL (positive control) | 0.021 | no, both calls check-first | no | 0 |

Every TERM run exits 143 and the running command received SIGTERM. The lost run has the same signature as the old one
(0.138 s). So the loss does not need another program running beside it. The rate is not measured (2 of 9 on one machine).

## Controls

- T3 controls show the fake and the harness deliver both outputs without a kill: they could fail.
- T4 "one after another" controls mostly test the scripted writer (it builds B's content from what it read). They can fail
  only if a read were stale. The positive control (same line refused) is the one with teeth for `replace`.
- T2 and T1 controls show that the sandbox and the script do not stop the command by themselves.

## The source

- Headless records after the whole batch: `nonInteractiveCli.ts:559` `scheduler.schedule`, `:621` `recordCompletedToolCalls`
  (read at tag v0.74.1; bundle `gemini-MWEZKRBQ.js`, `completedToolCalls = await scheduler.schedule(`). At the end of the
  model reply only `status: Scheduled` entries are written (`chunk-PG6NRKGF.js:354669-354685`). The scheduler runs a batch
  with `await Promise.all(...)` (`chunk:371046`).
- Parallel is the default (`chunk:358144` `isParallelizable`): false only for `update_topic`, edit tools and
  `wait_for_previous: true`.
- From source, **not run**: the batch is the whole reply, so a finished call should be just as unsaved when the calls run
  one by one (`wait_for_previous`, an edit followed by a long shell command). The finding is likely wider than "parallel".
- Interactive: the same. `useToolScheduler` calls `onComplete` after `await scheduler.schedule` (`interactiveCli-DVPLPHFV.js:27680`),
  which records at `:28668`. Not run.
- Experimental agent session (`experimental.adk.agentSessionNoninteractiveEnabled`, default false, or
  `GEMINI_CLI_EXP_AGENT=true`): also records after `schedule` returns (`chunk:413043`, `:413079`). Not run.
- ACP mode (IDE protocol) is the exception: it runs calls one by one and records each (`gemini-MWEZKRBQ.js:17559`, `:17775`). Not run.
- I found no setting that saves earlier. Checkpointing snapshots before file-changing tools; it is not a tool result log.
- Docs, `cli/session-management.md:8-18`: "recorded automatically as you interact", "your work is preserved even if you
  interrupt a session", saved: "All tool executions (inputs and outputs)". No sentence about when, about a kill or a crash.
  "Interrupt" is met for Ctrl-C in our runs. "For a kill -9 ... that was not so" reads a promise about kill -9 into it.
- PR 30204 (merged Nov 9, 2026, before 0.74.1): scheduled calls saved at once, "updated in place when cancelled/completed",
  an interrupted response synthesized on resume. So the check-first text is intended; nothing there promises per-call saving.
- SIGTERM race: `setupSignalHandlers` (`chunk-DITU2RPV.js:129`, registered at start-up, `gemini-MWEZKRBQ.js:19560`) runs
  `gracefulShutdown` → `runExitCleanup` → `process.exit(143)`; the headless `triggerAbort` only aborts and waits for the
  scheduler, then records. Whichever finishes first decides. Reading, not proven by instrumentation.

## Existing issues (read only; queries of my own, issues and PRs)

`SIGKILL session resume tool output missing`; `resume "Operation interrupted or cancelled"`; `"may have executed partially or
completed"`; `chatRecordingService tool result persisted only after batch`; `long running command blocks saving results of
other tools`; `terminal closed lost tool outputs resume session`; `setupSignalHandlers nonInteractive SIGTERM`; `headless
mode SIGTERM session not saved cancelled tools`; `duplicate execution after resume command already ran`; `write ahead log
session tool call crash recovery`; `OOM crash resume session lost tool results`; `resume interrupted tool calls placeholder`;
`chat recording tool results lost`; `persist tool results incrementally`; `parallel tool cancel discards successful results`;
`history rollback interrupted parallel tools`; `SIGTERM exit before chat saved`; `session file missing functionResponse after
restart`; `write_file concurrent agents overwrite`; `optimistic concurrency write_file`; `batch of function calls results
recorded together`; `completed tool output discarded when another tool still running`; `resume shows finished command as
interrupted`; `recordToolCalls on each tool completion`; `session autosave kill -9 tool output`; `tool call status updates not
written to session file until turn ends`; `setsid process not killed on cancel`; `daemonized child survives shell tool
cancel`; `orphan processes keep running after gemini is killed`; `Successfully overwrote file another subagent changes lost`.

- Finished output not saved: **no report found**. Nearest: 30427, 30016, 30007 (no record of any call, fixed by 30204),
  PR 30212 (open; a per-call time limit would shorten the window, does not save earlier).
- Midstream cancel drops the prompt: **already reported, 30016** (open; rollback is deliberate, 783f6cb). That a first-turn
  cancel leaves no session to resume I did not see named there (read: first 1500 characters).
- 25840, 29078: labels hold ("in substance"); no version check for `write_file` seen in the bundle.
- T2 and re-parented children: not found; nothing promised.
