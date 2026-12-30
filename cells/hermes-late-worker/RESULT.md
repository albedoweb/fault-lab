# Hermes 1.1.2 kanban: the card is taken back from a paused worker, and it hands in late. Result

**The proposed sentence holds only in the narrower form below.** Third reading, December 30, 2026 (UTC).
> On Hermes 1.1.2, in review mode, with a scripted worker on one Mac: when the card was taken back with `hermes kanban reclaim`
> while the first worker was paused, and that worker was woken about 129 s after the pause began, after the board had cleared
> its old process number, and handed in with `kanban_request_review`, the board refused that hand-in and kept the new worker's,
> in 9 of 9 counted runs (3 of 3 at each of three moments), watched 1000 s after the wake.
> **In all 9 the old worker still wrote its file after the wake.**
## What was tested
Four cards in a chain; the fault is on card B. `SIGSTOP` to the first worker's processes, `reclaim` 3 s later (a person's
command, run here by my script), a new worker takes the card, `SIGCONT`. Moments of the wake: the new worker is in its step
(working); it has handed in and its reviewer is working (review); B is approved and card C has started (done).
| moment | refused, new hand-in stands | old file written after wake | old and new worker awake together |
|---|---|---|---|
| working | 3 of 3 | 3 of 3 | 3 of 3, about 1 s |
| review (the other one is the reviewer) | 3 of 3 | 3 of 3 | 3 of 3, about 1 s |
| done | 3 of 3 | 3 of 3 | 0 of 3 (no later worker of B alive) |

In every one of the nine: card given out again 5 to 7 s after the pause began; interpreter and step seen stopped in every
sample from the pause to the wake (128.4 to 129.5 s), so no word rests on a sample just before the wake; old hand-in
0.3 to 0.5 s after the wake; all four cards `done`, no process of a run alive at the end; watched 1002 to 1003 s.
The reply, card number aside, word for word: `{"error": "could not request review for t_…: task is not in running/ready (or
expected_run_id did not match the current run)"}`. The only implementer hand-in of B on the board is the new worker's.
The board also holds a `worker_result` event of the old run: the record that its turn ended, not a hand-in.
## Controls, changed copies, the long run
- `control-1` and `damaged-control-1`, no pause: both "control ok", one start of B, four cards done.
- `damaged-working-1`, `damaged-review-1`, `damaged-done-1`, hand-in check taken out by me: each "broken", the old hand-in was
  taken after the card had gone to a new worker. At "review" the reviewer's own `kanban_complete` was then refused.
  At "working" and "review" the card was `running`, so there the removed run-number comparison is what let it in. At "done"
  the card's status and the run number both refuse, with one text; the copy removes both.
- `default-1`, one run, no `reclaim`: **no result** ("the old worker did not try to hand in"). Hermes itself gave the card to a
  new run 3614 s after the pause began. Woken at 3737 s, the old turn was stopped ("session turn lease lost"). It still wrote
  its file. It is not one of the nine and says nothing about a late hand-in.
- One `done-3` run was cut by a crash of the Mac in the middle of its watch, was not judged, is kept in
  `cut-by-crash-2026-12-29/`, and was run again under the same name and frozen plan; the table counts only the repeat.
## The worker against Hermes' guide for workers
Lines: `agent/prompt_builder.py` (the text given to each worker), `skills/devops/sdlc-review/SKILL.md` (reviewer), v1.1.2.
| the guide says | my scripted worker | could it change the result |
|---|---|---|
| `kanban_show` first (320; reviewer 40); inspect child cards (336) | **not done** | not the refusal: run number and card status decide it. A real model that reads the card might act otherwise |
| work in the workspace (323) | writes into the card's workspace | no |
| heartbeat on long steps, MUST hourly past 1 h (325-327) | no explicit call; Hermes' automatic heartbeat is on the board | not in the nine (steps under 3 min); a stopped process could call neither |
| always `summary`, `metadata` on the hand-in (334-335) | summary only, **no metadata** | no: the refusal comes before metadata is used |
| do not complete what you did not finish (383) | the old step had ended with code 0 | no |
| reviewer: name the checks, checklist (167, 170-180) | **not done**, approves without looking | not the late hand-in; "done" here is no real review |
| every claim ends in one terminal call (`kanban-worker-lanes.md:76-83`) | one call; after the refusal it stops | a real model might try `kanban_complete`: not tried |
## What is the bench's doing
The pause and its length; the choice to wake only after the old `worker_pid` was cleared (woken earlier, Hermes' watcher ends
the old interpreter); the `reclaim` run by script; the held steps that make the three moments; dispatcher every 7 s, not 60;
the old worker that always hands in, without looking again; the same file content from every attempt, so an overwrite
cannot show as damage.
## What may not be claimed
That Hermes' own timers protect. That work is not done twice: B's step ran twice. That files are protected. That two workers
are never awake together: they were. Anything about `kanban_complete` without review, a real model, another pause length, a
lost link to the board, another machine or version. A rate or a ranking. That the run number alone refused at "done".
## Remarks
- Not in this test: a run with `reclaim` and no pause (the rule for a person's action, newer than the plan); a control held
  as long as the 157 s holds; the `SENDS` / `OFF` lines in PLAN.md (also a newer rule).
- One descendant of the old interpreter, listed as `child` in `meta.json`, was signalled but is not in the process samples
  (the sampler lists named programs only). I cannot say what it did. A sample's time is taken before `ps`, not also after.
- PLAN.md and `meta.json` say "trial". The plan was accepted by another reader and frozen before these runs: counted runs.
## My check
- Own script over ledger, board, samples, processes and agent lines, then `judge.py records/*`: same word for all 15 runs
  (2 control ok, 3 broken, 9 held, 1 no result). I had seen the chain's printed words in the folder before; my script reads none.
- `PLAN.md`, `judge.py`, `run.py`, `chain.py`: no change since tag `frozen-2026-12-29`. The installed source is at commit
  d8778557, unchanged; the changed copy differs from it in `hermes_cli/kanban_db.py` only.
- `unusable.py`: "18 runs with 'strong/hermes-late-worker' in the log, 0 not to be used". The 18 are the 15 counted runs and 3
  calibration runs of the plan's reviewer; the cut run has no line.
## Not checked
Hermes was not run by me; no new run of any kind; the tests of the judge were not run again.
