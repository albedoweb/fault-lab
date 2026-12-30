# OpenWorker 0.3.1: the server is killed during a scheduled automation and started again

Written December 29, 2026 (UTC), before any counted run. All runs so far are trials ("calibration"). $0, scripted model
and scripted step, one Mac, listeners on 127.0.0.1 only. Cell: openworker/5 (the starter dies). Changed after the outside
review of e323d9e (REVIEW.md, conditions), before any counted run.
**Forms** (catalog, levels 1 and 2), named before the runs: begun and written `own.two-live` (link `dup.after-effect`);
reported `dup.after-effect`; looked `stall.dead-holder` (the work is unfinished, nothing alive, never given out again).
If the runs show otherwise, the form follows the record. Breaks: nothing promised that we found.

**Question.** An automation has two steps, A then B. The OpenWorker server (it keeps the schedule, starts each run and runs
the agent in its own process) is killed with `kill -9` and started again. Is the work lost, is a finished step done again,
is it given to a second worker while the first is alive, and does it go on to its end?

## Version
OpenWorker v0.3.1, commit b9b35036, October 5, 2026: the newest **release** on December 29 (GitHub releases). Tags v0.3.2,
v0.3.3 and v0.3.4 (October 5 and 6) exist without a release and are not tested. The Harness SDK on `main` (npm beta) is
another product in the same repository and is not tested here. Installed from the tag into `installs/venv`; dependencies
as PyPI resolved them on December 29 (`freeze.txt`). This is not the signed desktop app: the same server code, run as the
README's "Run from source" says.

## The promise, and the line in the source
There is **no promise about a run that was cut off**. So the judge says what was seen; it never says kept or broken.
The two lines that come nearest, both about missed or overlapping runs:
- `surfaces/gui/src/locales/en.json:565`, shown on the automations page (`ScheduledView.tsx:140`): "Runs only while
  openworker-server is up — a missed schedule catches up once when it next starts."
- `coworker/automation/scheduler.py:3-5`, a source comment: "**run-once-catch-up** for runs missed while down (due tasks
  fire once on startup, then resume), and **skip-on-overlap** (don't stack a run if the previous is still going)."

**Do they speak of a restart?** Catch-up does: "missed while down", "on startup". It speaks of runs that were *missed*, and
a run that had started was not missed; "once" says how many times a missed one is fired. Skip-on-overlap does not speak of
a restart at all. It sits in the module of one scheduler loop, and its guard is a set in that process's memory
(`scheduler.py:38`, `:97`). **I do not judge either as broken.** After the kill the previous run, the conversation with
the model, is not going any more; only a command it started may be. What speaks the other way, and is recorded beside the
result: the system's own store may still call the earlier run "running" at the moment the second one starts
(`old_run_recorded_running_when_second_began`). A reader may weigh that; it is a comment in the code, not told to users.

The task's `next_run` is moved on only after a run ends (`scheduler.py:124-127`), so from the code: after a kill the task
is still due and the catch-up pass starts it again. Searched for more: `README.md`, `docs/*.md`, the GUI strings, the
website's front page (it has no documentation pages); words restart, crash, recover, resume, interrupted, catch up, overlap.

## Not to repeat our #1074 (and F7) mistake
#1074 was our scripted lead waiting in a wrong way; F7 was our app not giving a key again. Here:
- **No lead and no script that decides.** The scripted model keeps no memory: the next call follows only from the
  conversation it is given (no result: step A; one result: step B; two: a closing sentence). What a new run is told is
  recorded (`results_in_first_request_after_restart`).
- **Nothing to give again.** Provider (the documented local model route, Ollama, pointed at our server, no key), config
  and automation are on disk in `COWORKER_STATE_DIR`. The restart is the same command with the same state folder.
- **Steps the guide asks for after a restart: none found** (files and words above). What a person does: start the server
  again (`README.md:103`), or open the desktop app. No recover command, store or call is named for automations.
- **Our commands that could shape the end state:** POST provider and automation before the fault; in the "looked" arm one
  POST `seen`; starting the server. We never call `run` or `finalize` (those are for manual runs).
- **Deployment choices, said in the sentence:** `allowed_commands` in `config.toml` (documented key,
  `docs/config.example.toml:20`) so the step's command runs with nobody asked (without it the run would wait in the Inbox;
  not tested); no sandbox (the default); a one-time schedule; run from source.

## What the judge says (`judge.py`; no word of a promise)
A process is **pid and start time**: each step notes its own; the sampler asks `ps` for pid, state and start time, with
our own process in the list, so a failed `ps` is a failed sample and never "dead". A sample's time is taken before and
after `ps`; one that spans the kill belongs to neither side.
Each thing on its own:
- **after_restart**: "a new run" (a new run row), "the old run gone on with" (no new row, but a request of the work or a
  step after the restart), "nothing". Read from rows, requests and steps together.
- **ran_again** yes/no: a step was started a second time.
- **first_alive_when_second_began** "yes" (both in one sample), "no" (the first was seen before and not when the second
  was), "not seen", "no second start".
- **effect_twice** yes/no: a step's file line written more than once.
- **went_on**: "yes" (A and B written, a run recorded `ok`); "no, never started again" (after_restart nothing); "no,
  stopped later"; "no, still moving at the end" (a step alive, or a change in the last 120 s); "not read".
- **word** of a kill run, decided in this order:
  1. **no result**: record unreadable; the kill did not land (server not seen alive just before it, or seen after it
     was gone); no sound `control-1`.
  2. **missed moment**: the record at the kill does not show the named moment. Decided from what was there at the kill,
     never from what came of it. The other words are printed; the run is counted nowhere and listed apart.
  3. **seen**: the rest, with a clean bench.
  With a fault of our bench (driver error, store unread or empty, sampler gap over 5 s, watch short, no network fence, a
  connection out, signs that contradict each other) a run stays "seen" if it showed a second start or anything started
  after the restart, and what it did not show reads "not seen"/"not read"; else it is **no result**.
- **control ok / failed** (no kill): one run, `ok`, each step started and written once, watched as long, bench clean.
- Beside them: runs started after the restart; what the first request after the restart held
  (`first_request_after_restart.json`); `old_run_recorded_running_when_second_began`;
  **transcript_of_the_cut_run**: how many messages the killed run's conversation file holds right after the kill
  (`README.md:74` says "Runs land in the app with full transcripts"; the code saves at the end of a run, so none is
  expected; recorded, not judged).
- There is no "refused" and no late hand-in: a step hands nothing to OpenWorker but its output to the server that
  started it.

## The sentence (`sentence.py`)
It prints the table of all planned runs and then either the sentence or "SENTENCE WITHHELD" with every reason. Withheld
when: a planned run has no record; `control-1`, `looked-nokill-1` or a changed copy's no-kill control is not "control
ok"; `lost-written-1` does not show "nothing / never started again"; `twice-written-1` does not show exactly 2 runs
started after the restart; a repaired run does not show "old run gone on with, ran again no, twice no, went on yes"; a
healthy run at begun, written or reported started more than 1 run (then "twice" would show nothing new); more than a
quarter of the healthy kill runs are not "seen". The sentence gives k of n for each moment, with n the "seen" runs;
missed and no-result runs are counted apart in it. It names the scope: run from source, **a one-time automation**, one
Mac, a scripted model, restart after 0.7 s. Expected sentences are written by hand in `test_judge.py`.

`test_judge.py`: 2160 combinations of kill runs, 128 of bench faults, the review's made-up records, the controls and the
sentence with each reason to withhold it. All pass.

## Moments (card: what is known from outside before the kill)
| name | the kill | proven by | can two be alive? |
|---|---|---|---|
| begun | 7 s after step A started, nothing written | ledger, process sample, run `running` | yes |
| written | 4 s after A wrote its file line, command not returned | same | yes |
| reported | A's result is in a model request that our model holds 71 s; B not started; 4 s later | model log, ledger | no, A has ended |
| done (extra) | 17 s after the run is recorded `ok` | store | no |
| looked (second arm) | as "written", after one POST `seen`: what the app sends when a person opens the automation's page (`ScheduledView.tsx:326`) | the reply, then as "written" | yes, if a second run starts |

3 runs each of begun, written, reported, looked; 1 done; 1 control; 1 `looked-nokill` (the same `seen` call on a
healthy run, no kill); 4 of our damaged copies; 4 of our repaired copy. 23 runs. No run is dropped or replaced; a run
whose kill did not land is listed and a repeat is added (as `MOMENT-4`; smoke runs go to `smoke/` and are never read by
`sentence.py`). More than a quarter not countable: stop and repair.

**Why "looked" is there.** `POST seen` saves the task, and saving recomputes `next_run` (`store.py:105`); for a one-time
task whose time has passed that is empty (`store.py:42`). From the code I expect the cut-off run never to be started again
when somebody looked at it, and to be started again when nobody did.

**Who restarts, and must a person ask.** We start the server again 0.7 s after the kill, as a person would. Nobody asks
for the work: the catch-up pass at start is the system's. In the desktop app the person reopens the app; I found no code
there that starts a server again that died alone, and did not test the app.

**Does the old worker die with the server?** No, from the code: the command runs in a shell with a session of its own
(`sandbox/runner/executor.py:217`). Our step prints only at its end; a command that prints while it works could be ended
by the broken pipe, so these runs say nothing about such commands.

**Ours / the system's.** Ours: the step (holds, file line, ledger), the model's answers, the kill, the restart, the
sampler. The system's: the schedule, the run, the shell, starting a run again or not, what the new run is told, the
records in `automation.db`.

## Our changed copies (never OpenWorker's code; every record says `changed_by_us`)
APFS copies of `coworker/`, made by `make_copies.py`; diffs `damaged-lost.diff`, `damaged-twice.diff`, `repaired.diff`.
- **damaged-lost:** the task counts as run before it runs. `lost-written-1`: nothing after the restart, never started
  again, where the healthy version starts a run. `lost-nokill-1`: control ok.
- **damaged-twice:** the catch-up pass starts each due task two times. `twice-written-1`: **2** runs started after the
  restart, where the healthy version must show 1 (only this field tells them apart). `twice-nokill-1`: control ok.
- **repaired** (the other outcome): the run's conversation is saved at every event; a run found `running` is gone on
  with; a call without an answer gets "cut off by a restart of the server; not run again". `repaired-begun-1`,
  `-written-1`, `-reported-1`: the old run gone on with, ran again no, effect twice no, went on yes; no new run row, so
  "runs started" reads 0 and `old_run_recorded_running...` "no new run row": neither means that no run went on. The
  transcript after the kill must hold messages. `repaired-nokill-1`: control ok.
  **Its good words rest on a habit of our scripted model** (any tool message counts as a step done, so it calls B). So
  it proves that the bench can see the other outcome, not that the change repairs anything: it does not wait for the old
  command, and B may begin while A's first command is alive. The diff has not been run.

## Timers, theirs and ours (seconds)
| theirs | value | where | can it act here |
|---|---|---|---|
| catch-up pass | at start | `scheduler.py:64-66` | yes |
| scheduler tick | 30 | `scheduler.py:29` | yes |
| `run_shell` time limit / most | 120 / 600 | `sandbox/runner/executor.py:44-45` | not reached: longest command 54 |
| shell's grace after a time limit | 3 | `executor.py:304` | only after that limit |
| model request limit, retries | 600, 2 (openai library) | `providers/openai_provider.py:253` passes none | longest hold 71, and that server is dead |
| team lead watchdog | 600 | `server/manager.py:3185` | no team here |
| team batch | 2 | `server/manager.py:3186` | no team here |
| Inbox wait | no limit | `server/manager.py:6104` | no approval asked |

| ours | value |
|---|---|
| step holds (A first: before / after) | begun 47 / 6; written, looked, control 11 / 43; reported, done 11 / 6 |
| step holds (B; A again) | 13 / 6; 5 / 0 |
| kill after the moment | begun 7; written, looked, reported 4; done 17 |
| model holds A's result | 71 |
| automation due after | 7 |
| restart after the kill | 0.7 |
| sampler; largest gap allowed | 0.25; 5 |
| watch after the kill (control: after A starts) | 641 |

No time of ours equals a timer of theirs. The watch is longer than every limit in the table that has one.

## Prediction (from the code, before the first run)
| moment | after_restart | ran again | first alive at second | twice | went on |
|---|---|---|---|---|---|
| begun, written | a new run | yes | yes | yes | yes |
| reported | a new run | yes | no | yes | yes |
| done | nothing | no | no second start | no | yes |
| looked | nothing | no | no second start | no | no, never started again |
| repaired | old run gone on with | no | no second start | no | yes |

## Whose doing, and what else could explain a result
**OpenWorker:** starting the run again (or not), and what the first request of that run holds. **The operating system
with OpenWorker's choice** of a shell in its own session: the first command living on. **Our scripted model:** doing step
A again; **a real model might look at the folder first and skip it.** "Still alive" is about a command that prints only at
its end. Our restart is fast (0.7 s): after a long outage the old command would have ended. All times are from one clock.
A command that restarts again and again would read "no, still moving", with the number of runs beside it.

## What a result may not say
That OpenWorker breaks a promise; that any real model would repeat the step; anything about a repeating schedule (its
`seen` call gives it a next time, not an empty one), the desktop app, manual runs, chats, teams, sub-agents, a long
outage, a command that prints while it works, or a sandbox. No rate and no ranking. Nothing about a changed copy is said
about OpenWorker.

## Earlier reports (search of December 29: 7 queries, 17 of 17 items read)
- [#1117](https://github.com/andrewyng/openworker/pull/1117), open pull request of December 26: after an abrupt stop a
  scheduled run can stay `running` in history; it marks such runs interrupted and says it "does not reschedule tasks or
  decide whether to replay interrupted work". **Near**: it names the stale record, not the second start.
- [#580](https://github.com/andrewyng/openworker/pull/580), closed pull request: cancelled runs stuck `running`. Near, not
  this.
- [#443](https://github.com/andrewyng/openworker/issues/443), open: resume after a crash may repeat an approved tool call.
  Another path (an approval answered from the Inbox), same theme.
- [#209](https://github.com/andrewyng/openworker/pull/209): a flaky test about the next minute. Other.
I did not see a report that says the cut-off automation is started again beside its living command.

## What a result may not say
That OpenWorker breaks a promise; that any real model would repeat the step; anything about the desktop app, manual "Run
now" runs, chats, teams or sub-agents, a repeating schedule, a sandbox, or a rate. Nothing about a changed copy is said
about OpenWorker.

## JUDGE-RULES.md, line by line
| rule | where / test |
|---|---|
| 1 whose merit | "Whose doing" above; the sentence says "OpenWorker" only for starting a run and its request |
| 2 words only for promises | no promise; `judge.py` has no held/broken; `test_others` |
| 3 workers by identity | pid + start time (`step.py`, `Watcher.ids`); `test_review_3` |
| 4 proof of seeing | failed `ps` = failed sample; time before and after; "not seen"; `test_review_4` |
| 5 not finished is a result | `went_on` with "still moving"; never behind "no result" unless the bench failed; `test_still_moving_is_named`, `test_review_5` |
| 6 a seen break stays | "seen" kept with a bench fault; `test_review_2`, `test_bench_faults`. A failed control is still "no result" (rule 7) |
| 7 unusable only if not landed | "missed moment" from the record at the kill, apart; `test_review_1`, `test_a_miss_is_counted_apart` |
| 8 opposite proof | three changed copies, each with its no-kill control; `test_withheld` |
| 9 timers | table above |
| 10 late hand-in | none exists here; a field says so |
| 11 retries | the automation has no retry count; the second start is the schedule's catch-up pass (trigger `catchup`), not called a retry |
| 12 one sentence script | `sentence.py`; class `Sentence` |
| 13 kill, listeners, fence | only processes noted with their start time; 127.0.0.1; run under `sandbox-exec` with no outgoing network but loopback, or refused; needs a line in `run-lock/own-sandbox.txt` |
| 14 restart as documented | the README command again; no other step found; in the sentence |
| 15 a real model | said in "Whose doing"; the sentence says "scripted model" |
| 16 made-up records, then smoke | `test_judge.py`; smoke runs still to be read |
| 17 all signs together | `after_restart` from rows, requests and steps; contradiction = bench fault; `test_reused_row_is_not_nothing` |
| 18 an action has its own control | `looked-nokill-1` |
| 19 scope in the sentence | one-time, from source, restart 0.7 s |
| 20 a copy proves something new | twice: exactly 2 runs; lost: nothing started; repaired: rests on our model, said beside it |

## Still to do before acceptance
Done after the second reading (REVIEW.md, H): the server's pid in the folder name `openworker/tool-output-<pid>` is the
only thing replaced before the two first requests are compared (`first_request_normalised` says whether it was);
"differs" is counted apart in the sentence; a control with only bench reasons reads "no result"; more than 1 new run is
printed as a FINDING in the table. The smoke records are in `trials/` (never counted; one text replaced, `trials/NOTE.txt`); `whole_path.py` puts them
through table and sentence (`WHOLE-PATH.txt`). Seen in them: a command of ours is not the whole step, the repaired copy
recorded `ok` before the cut command had ended.
Open: the reviewer's ACCEPT. Not smoked: `control-1`, the lost and twice copies, `repaired-nokill`, a kill at begun,
reported, looked or done.
