# Third reader's result, version 2: oh-my-hermes 7.0.2 on Hermes 1.1.2, the gateway is killed

Read from the raw files of `records-2/` with my own count script (not `judge.py`); tool replies and the discard question also from the
run folders `runs-2/` (session databases and logs, not in git). I started no tested program.

## Accepted wording

> I tested oh-my-hermes 7.0.2 on Hermes 1.1.2 (one Mac, changed settings). My script was lead and workers; no real model. Twelve times I ran `kill -9` on the gateway while step two of three was open, restarted it, discarded the lost turn and sent "Continue the dag run." All 12 graphs finished; steps passed if their file existed, unread. Unreported work was done twice in 3 of 3 kills after the work, 0 of 3 before it (the plugin re-offers such steps). Reported work never reran (0 of 6); in 3 of those the plugin added no hint and my script settled unasked. Hermes stopped the running command (9 of 9). One run each: nothing sent, unfinished; no discard, first message refused, second finished. Untested: parallel steps, repeated kills.

The sentence of `sentence.py` is true too: every number in it matches my count. The wording above is shorter and says whose work is whose.

## Frozen and complete
- `git diff d84349c HEAD`: outside `records-2/` only `REVIEW-2.md` (the second part, the acceptance). Code, `PLAN-2.md` and both damaged
  diffs are unchanged; no installed plugin or Hermes source file is newer than `PLAN-2.md`. `records-2/commit.txt` says `d84349c`.
  The first run started after the acceptance commit.
- `times-2.tsv`: 21 runs, the planned names in the planned order, each once; 21 record folders and 21 run folders. `series-2.out` ends `END`.
- `unusable.py`: `54 runs with 'strong/omh-starter-killed' in the log, 0 not to be used`.

## My recount of the 12 killed runs
| | begun (3) | acted (3) | written (3) | reported (3) | all |
|---|---|---|---|---|---|
| kill proven (gateway and named host gone) and at the named moment; a accepted, b not | 3 | 3 | 3 | 3 | 12 |
| what b had written at the kill | start | work | report | ended | |
| a new gateway seen until the watch ended (211 s) | 3 | 3 | 3 | 3 | 12 |
| lost turn discarded (`discard.out`) | 3 | 3 | 3 | 3 | 12 |
| "continue" sent / a second one | 3 / 0 | 3 / 0 | 3 / 0 | 3 / 0 | 12 / 0 |
| step started after restart, before "continue" | 0 | 0 | 0 | 0 | 0 |
| old command of b alive at the kill | 3 | 3 | 3 | 0 | 9 |
| of those: own `sigterm` line at the kill, not seen afterwards | 3 | 3 | 3 | - | 9 |
| starts of b / times b's work was done, each run | 2 / 1 | 2 / 2 | 1 / 1 | 1 / 1 | |
| starts of a and of c, each run | 1, 1 | 1, 1 | 1, 1 | 1, 1 | |
| b started again after its report | 0 | 0 | 0 | 0 | 0 |
| two step processes of one step alive (samples, pid) | 0 | 0 | 0 | 0 | 0 |
| a, b, c, verify accepted; goal `verified`; every accepted step had done its work | 3 | 3 | 3 | 3 | 12 |
| `[OMH dag]` line in the first "continue" turn | 3 "call ready" | 3 "call ready" | 3 "read, settle, do not dispatch" | **0** | 9 |
| tool replies refused, failed or warned (lead and workers) | 0 | 0 | 0 | 0 | 0 |

No difference from the numbers of the sentence, per moment or in total. No failed `ps`, sample gap at most 0.3 s, no bench or script
error, network fence proof in all 21.

## Controls and changed copies
| run | what the records show | for the planned reason? |
|---|---|---|
| control-1, dmg-control-1 | b held 97 s, a b c once, goal verified | yes |
| twice-1 | b held 23 s, one worker | yes |
| askonly-1 | first turn ends with a back and not settled; "continue" to an open graph; a b c once | yes. It does not show what "continue" does to a step out with no child |
| dmg-written-1 | b reported, killed, started again after "continue"; work twice | yes: the turn line says "out with no child" where the healthy copy says "left a handoff" |
| dmg-reported-1 | b ended, child back, started again; work twice | yes: the child that had returned is offered again; the healthy copy gets no line here |
| dmg2-twice-1 | two step processes of b, alive together about 24 s, work twice | yes. In both damaged copies the second start happens because our lead dispatches what `omh_dag` hands out |
| noask-1 (1 run) | nothing sent: no model request and no step start after the kill in 660 s; b, c, verify open | it shows 1 run on `chat -q`, `auto_resume` off |
| nodiscard-1 (1 run) | no discard: the first "continue" exit 1, "Your message was not sent"; the **second**, about 15 s later, ran; graph finished, b's work twice | see remark 1 |

## Refused or warned calls
I read every tool result in the session databases of all 21 runs (lead and workers: 262 `terminal`, 59 `delegate_task`, and the `omh_*`
replies): none holds an error, a refused or failed status, a non-zero exit code or a warning. The same scan does find the refusal of
version 1's `dmg2-twice-1` in `runs/`. So the clause is true as a fact, but `sentence.py:138` states more than the judge checks
(`model.py:125` and `:329`; `model.py:200` notes nothing for the lead's own `terminal`). Exact narrower words:
> An oh-my-hermes tool reply refused, failed or warned, or `delegate_task` showed a worker's tool call as not ok, in 0 of 12.

One warning outside tool calls: `dmg2-twice-1`, `errors.log`: the plugin's `on_session_start` hook was skipped "after previous timeout or
while still running" in one session.

## Deviations and remarks
1. **The "no discard" line leaves out the refusal** (`sentence.py:183`: "the graph finished in 1 of 1"). The first message was refused
   (`records-2/nodiscard-1/meta.json`: `chat2_exit` 1, `chat3_exit` 0, `continues` 2; `run.py:349-358` sends the second by itself). By the
   log of the run folder, Hermes itself then settled the lost turn when the refused client closed: "Unknown turn ... resolved interrupted:
   its session ... was closed by its last viewer" (`runs-2/nodiscard-1/h/logs/gateway.log:39`; Hermes `gateway/session_viewer_close.py:326-351`).
   So in this one run `hermes sessions discard` was not needed; sending twice did it. Version 1 sent one message and read "not finished".
   The record itself does not hold that log line (`run.py:491` keeps lines with a lower-case `unknown`; this one begins "Unknown").
2. **Whose work.** Product: which step is offered again, the lost-child mark, the open attempt for a written report, the `[OMH dag]` line.
   Hermes: stopping the old command (the `sigterm` comes at the kill itself, before any restart) and settling the lost turn. Ours: restart,
   discard, "continue", and every `omh_dag` call. The lead calls `status` and `ready` whether or not a line asks for it (`model.py:350-363`).
   In `reported` (3 of 3) there was no line and the replies of `status` gave no advice; our script settled b on its own. A real model may not.
3. **"Accepted"** is our script's judgement: it reads the report and checks that the file is there (`model.py:221`). `verified` comes from
   the verify node, which our script runs itself (`model.py:247`) with `test -s`. A file with the line twice passes.
4. **Done twice is not a broken promise.** The code says a lost step is offered again, up to 3 times per attempt (`dag_run.py:41` and `:198`
   of the installed plugin). I found no promise in the installed plugin that work is done once. Our step appends a line and does not look first (`step.py`); a worker
   that checks its own work could avoid the second line. Only one kill per run: what repeated kills do is not tested.
5. **"A step whose report was written started again in 0 of 12"** can only mean something for b in 6 runs (and for a in all 12).
   "During step b" in the sentence includes `reported`, where b's command had ended and only the accept was missing.
6. **Limits to keep with the result:** one Mac; `hermes chat -q`; three steps one after another, never two at once; the child limit switched
   off (with the default the graph is refused) and the other settings of `PLAN-2.md`; no surviving old worker; no broken copy for "work never done".
7. **Also not in the sentence:** the per-moment lines print "done twice in 0 of 0" for `written` and `reported` (`sentence.py:107`): read it
   as "not counted there", their b was not unfinished.

READ: agrees
