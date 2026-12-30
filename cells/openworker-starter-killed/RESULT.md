# OpenWorker 0.3.1: the server is killed during a scheduled automation and started again. Result

**The printed counts match the records; its scope and its "marked seen" line are too thin. Use the sentence below.**
Third reading, December 30, 2026 (UTC).

> On OpenWorker 0.3.1 run from source (one Mac, a scripted model, a one-time automation, its command allowed unasked),
> I killed the server with kill -9 and started it again 0.7 s later. It started the unfinished run anew in 9 of 9; our
> script then did the first step twice, in 6 of them while the first command was still alive. When the call the app sends
> on opening the automation's page had been made during the run, nothing started again, 3 of 3, and the work stayed
> unfinished.

## What was tested
An automation with two steps, A then B. The OpenWorker server keeps the schedule and runs the agent in its own process.
We killed that process alone and started the same command again on the same state folder. 23 runs: 9 kills at three
moments (begun: A started, nothing written; written: A wrote, command not returned; reported: A's result sent to the
model, B not started), 3 kills after the "seen" call, 1 kill after the run had ended, 2 runs without a kill, and 8 runs
on copies changed by us. Each was watched 641 s after the kill (without a kill: after step A started).
## What was seen
| moment (runs) | new run after restart | A started again | A's line written twice | first command alive at second start | work finished |
|---|---|---|---|---|---|
| begun (3) | 3 | 3 | 3 | 3 | 3 |
| written (3) | 3 | 3 | 3 | 3 | 3 |
| reported (3) | 3 | 3 | 3 | 0 (it had ended) | 3 |
| marked seen, then killed as in "written" (3) | 0 | 0 | 0 | no second start | **0** |
| killed after the run ended (1) | 0 | 0 | 0 | no second start | already finished |

- From the kill: the new run row appears after 1.5 to 1.8 s, A's second start after about 2 s.
- **The first command outlived the server.** It runs in a shell with a session of its own
  (`sandbox/runner/executor.py:217`), and the operating system does not end it with its parent. It was still alive 39 s
  (written) and 46 s (begun) after the kill, beside the second one for about 5 s in our samples.
- **The new run was told nothing of the earlier one.** In all 9 the first request after the restart holds only the system text and the
  task, the same as the first request of the killed run but for a folder name that carries the server's process number.
- **The cut run stays "running"** in the store to the end of the watch, in all 9 and in the 3 "seen" runs. Its
  conversation file held no messages.
- In begun and written (6 of 6) the second run was recorded `ok` while the first command was still alive. In begun the
  first command then wrote its line, about 14 s after that record.
## "Marked seen"
- **What we did:** our script sent `POST /v1/automations/{id}/seen` after A had written, 1 s before the kill. The app sends
  that call when the automation's page is opened (`surfaces/gui/src/api.ts:2615`, `ScheduledView.tsx:326`). We did not
  run the app.
- **Why it matters:** the call saves the task (`server/manager.py:7041-7046`), and saving works out `next_run` again
  (`automation/store.py:105`). For a one-time task whose time has passed that is empty (`store.py:42`). At start-up only
  tasks with a `next_run` in the past are due (`store.py:142-149`, `scheduler.py:64-66`). Nothing I found at start-up
  looks for a run left "running". So this holds for a page opened after the due time and before the run ends, not for one
  opened before the due time.
- **End state:** `next_run` empty, run count 0, one run "running", B never started. Watched 641 s: longer than the 30 s
  tick and every limit with a value in the plan's timer table (largest 600 s). A later second restart was not tried; from
  the source it would find nothing due. "Run now" by a person was not tried.
- **Would a person see it?** From the source only, not on screen: the page shows "Active · next —" and one run marked
  "running" (`ScheduledView.tsx:430, 497`), with no word that it stopped. The same call with no kill left the work to
  finish (`looked-nokill-1`).
## The step done twice: whose doing
OpenWorker started a run that begins from the task text, with nothing of the earlier run. **Doing A again is what our
scripted model does with such a request: it never looks first.** A real model might check. It would have had little to
find here: A's file lies outside the automation's workspace, and the workspace held no file in the three runs I opened.

The system text says "ALWAYS begin a task that involves tools with todo_write" and asks for one sentence before each batch
of tool calls. **Our worker did neither.** I read no line in that system text or in the `run_shell` description that tells
a worker to check whether work was already done. A todo list is kept in memory and in the conversation, which was not
saved for the cut run, so from the source leaving it out could not have changed what the new run got. The other tool
descriptions were not recorded and not read. PLAN.md has no list of the guide's "must" lines (judge rule 26).
## Controls and changed copies (never OpenWorker's behaviour)
- `control-1`, `looked-nokill-1` and the no-kill run of each changed copy: all "control ok", A and B once, one run `ok`.
- `lost-written-1`, our copy counts the task as run before it runs: nothing started again. Caught for the planned reason.
  Its end state looks like the "marked seen" case (both empty `next_run`); it differs from the healthy kill runs.
- `twice-written-1`, our copy starts a caught-up task two times: 2 new runs, A's file 3 lines, B's 2. Caught by the count of
  runs, as planned.
- `repaired-begun-1`, `-written-1`, `-reported-1`, **our own change to OpenWorker** (`repaired.diff`: saves the conversation
  at every event, goes on with the run left "running"): no new run, A once, work finished. It passed for the reason named,
  and that reason includes our scripted model taking any tool message as "step done". **It is not a repair:** in begun and
  written B ran while A's first command was alive, and in `repaired-begun-1` the run read `ok` before A had written anything.
## The documentation saved in the folder (tag v0.3.1: README, docs/, the app's English strings)
I found no promise about a run cut off by a restart, and no step a person must take after one. Two lines come near:
"Runs only while openworker-server is up — a missed schedule catches up once when it next starts" (`en.json:565`) speaks
of missed runs; "Runs land in the app with full transcripts" (`README.md:74`) does not speak of a cut run. **Nothing here
may be called broken.** The website and release notes: not checked.
## What is the bench's doing
The kill, the restart, the held steps, the model, the "seen" call, the config line for the command, no sandbox. Our step
prints only at its end; one that prints while it works might die of the closed pipe. The run folders lie inside our git
repository, so the system text carried our git status and commit subjects in all runs.
## What may not be claimed
That OpenWorker breaks a promise. That a real model repeats a step. That opening the page in the desktop app loses work:
the app was not run. Anything about a repeating schedule, a manual run, a chat, a team, a sandbox, a command that asks
for approval, a long outage, or another version. No rate, no ranking, no "harmless".
## Remarks
- The printed text names neither the allowed command nor "no sandbox", though the plan says the sentence does. Its
  "marked seen" line does not say that the work stayed unfinished or that our script made the call. "The work went on to
  its end" leaves out the old row still "running".
- Open pull request [#1117](https://github.com/andrewyng/openworker/pull/1117) (as saved in `NEAR-openworker.txt`, not
  checked again) names the run left "running".
- The series ran in two parts (`series.out`: 12 runs, `after-crash.out`: the other 11); I found no trace of a run cut in
  the middle. An earlier start of all 23 was refused by the queue (`set-aside.tmp/`, not in git, no records).
- Newer rules not met: no `SENDS` / `OFF` lines (the queue exempts this folder), no rows for rules 21-30 in the plan.
## My check
- My own script over `record.json`, ledger, samples, store and model log of all 23 runs, written and run before I ran
  `sentence.py` or read `judge.py`: kill and restart times, new runs, starts and writes, overlap, end state, requests. It
  agrees with the judge's words in every run. I had read the plan, with its predictions, before.
- `python3 -B sentence.py` prints the sentence (not withheld). Watch 641.0 to 641.3 s; **0 failed process looks**; largest
  gap between looks 0.47 s; no outside connection.
- Since tag `frozen-2026-12-29` only records, `series.out`, `times.tsv` and `after-crash.out` were added. The installed
  `coworker` equals the tag's source but for two media folders; each changed copy differs in the one file of its diff.
- `unusable.py`: "23 runs with 'strong/openworker-starter-killed' in the log, 0 not to be used".
## Not checked
No run by me; the judge's tests; the app and its screens; the website; a second restart; "Run now".

## Added by the lead, December 30, after the third reading
The "marked seen" case is known: open pull requests #1003 (December 7, first) and #1099 (December 26) name its cause. See `NEAR-SEEN.md`.
