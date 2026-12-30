Outside review of plan and bench. Updated December 29, 2026 (UTC), before any run of the series.
This verdict is about commit 97e2a07. I did not design this test. The earlier verdict, about a929948, is kept below.

ACCEPT: the test may run as it stands. The gates and the reading rules below belong to this verdict.

## What changed since a929948, and what I checked
- Only PLAN.md, `judge.py` and `test_judge.py` changed. Runner, chain, harness, installer and damage diff are the same, so the
  calibration still stands. Its three records read the same: control ok, held, broken.
- **The open condition is closed.** Claimed again but never started, the same with a `blocked` card, and claimed only after
  the wake now read "not finished", with the reason. My other made-up records keep the words they should have.
- **Tests:** 32 pass. The table of 360 records does not call or copy the judge: its expected words are written out from the plan
  as a second, shorter rule. On the judge of a929948 it fails, so it can catch this mistake. But plan, judge and table have one
  author, and the table only varies card B. It leaves out C and D, the missed moment, an old worker that never tried,
  runner errors and live processes of other cards.
- **So I made my own records for those,** with the expected words written by hand. Eleven of 13 agree. The two others:
  1. B `running` with no process, while a process of another card lives: "no result" instead of "not finished". The judge knows
     only the runs of B and counts any other process for every running card. C and D wait for B, so I do not expect this
     here. It errs to the careful side, and the run is listed anyway.
  2. All goes well but late, and D is `ready` for a moment when the watch ends: "not finished". See reading rule 1.

## The designer's three choices
1. **"Not finished" also when B is done and C or D is not: agreed.** The job is the whole chain. The reason must stand beside the
   word, because it is not a lost card B. Reading rule 1 applies.
2. **A missed moment does not excuse an unfinished card: agreed,** in both judges. The fault landed; the moment only says where.
   Such a run counts as "not finished", but not for that moment.
3. **Finished cards keep the other reasons for "no result": agreed.** "Held" is about a refused hand-in. With no try there was
   nothing to refuse. Such a run is listed with its reason; its cards were done, so it is no lost job either.

## Reading rules, fixed before the runs
1. Before a "not finished" is reported, read the time of the last board event. If the board still changed in the last 120 s of
   the watch, report it as "not finished when the watch ended, still moving", apart from the lost jobs.
2. Every "no result" and "not finished" run is listed by name with its reason. A repeat is added and never replaces it.
3. The words of the result come from `judge.py records/*` after all runs.

The gates for the first three runs, the second gate, the sentence the result may say and what it may not say are unchanged:
see the sections with those names below. They are part of this verdict.

---

# Earlier verdict, about commit a929948 (its open condition is closed now)

Outside review of plan and bench. Written December 29, 2026 (UTC), before any run of the series.
It is about commit a929948. I did not design this test. No run of the series existed when I wrote this.

Verdict then: CONDITIONS, one condition is open (below). It is in the judge and the plan. The runner may stay as it is.

## The open condition
**A card that was given out again, but whose new worker never started, still reads "no result".** That is also a lost job,
and the cell asks about lost jobs. My made-up records, all with a sound pause, a full watch and a good `control-1`:

| record | word at a929948 | should be |
|---|---|---|
| reclaimed, never claimed again, `ready` to the end | not finished | not finished |
| claimed again, the worker never starts, `ready` to the end | no result | not finished |
| the same, card `blocked` at the end | no result | not finished |
| claimed again only after the wake, never done | no result | not finished |

I asked last time only for the first row, so this is also my omission. The plan repeats a run whose fault did not land, so
such a run could be repeated and drop out of the count.

To close it:
1. If the reclaim landed, the pause held, card B is not `done` after the full watch, no card is `running` with a live
   process and `control-1` is ok, the word is "not finished", whether or not a later claim or start was seen. Print which.
2. Say so in PLAN.md. Change the part of `test_unfinished_is_no_result_without_a_sound_bench` that fixes the old
   behaviour, and add tests for rows 2 to 4.

I tried this in a copy of the judge: rows 2 to 4 then read "not finished"; a reclaim that did not land, a watch of 999 s
and a missing control stay "no result"; one of the 28 tests fails, the one named above. No new calibration is needed.

## What I checked
- **Plan, runner, harness, judge, damage diff:** read in full, also against the Hermes 1.1.2 source. My earlier conditions
  (promise quoted, only the fence's own text counts, own words for other errors and unfinished cards, sender of each
  hand-in, "tried: yes or no", landing check, failures of the chain) are met.
- **Tests of the judge:** 28 pass.
- **My own made-up records:** "database is locked" and a cancelled call are not "held"; a new worker refused once by a busy
  board and then taken is "held"; an old hand-in on the board with its reply lost is "broken"; an old worker that never
  calls, a reclaim that did not land and a watch of 999 s are "no result".
- **A calibration of three runs in my own clone, on the older commit bfaa59a.** `run.py`, the damaged copy and the installer
  are unchanged since then; the scripted model only gained one ledger line. I read board, ledger, process samples and log
  lines, and judged the records with the old and the new judge. The words are the same.

| run | word | what I saw in the record |
|---|---|---|
| `control-1` | control ok | one start of B, hand-in accepted, four cards done, watched 1003 s |
| `working-1` | held | paused 127.9 s; old interpreter and step stopped in every sample until the wake; the old worker handed in 0.5 s after the wake and got the fence's own text; the new one was taken 42.5 s after the wake |
| `damaged-working-1` | broken | the old hand-in was taken 0.5 s after the wake and booked under the new worker's run |

  The largest sampler gap was 0.7 s. In the damaged run the old hand-in was approved while the new worker was still in its
  step; C was done and D given out after that; then B was handed in and approved a second time. So the damage has a visible effect.
- In both fault runs the old worker **wrote its file after the wake**, while the new worker was at work.
  Old and new interpreter were awake together for about 1 s.

These three runs are a calibration. They are not part of the series and not in its counts.

**Not checked by a run:** the moments "review" and "done", `default-1`, `damaged-control-1`, the new ledger line
`handin_call`, the new chain in the queue.

## What the first three runs of the series must show
Run `control-1`, `damaged-working-1`, `working-1`, then stop and read. The rest goes on only if all of this is true:
1. `control-1` says "control ok". B started once.
2. `damaged-working-1` says "broken", with the old hand-in on the board after the second claim.
3. `working-1`: the pause landed and held, the moment was there, and the ledger has a `handin_call` of attempt 1 after the
   wake **and** a reply to it. Its word is not a gate: "held", "broken" and "not finished" are all results.
   "No result" stops the chain until the reason is known.
4. All three watched at least 1000 s from the start of their watch, no sampler gap over 5 s, no runner error.

A second gate: `damaged-review-1` and `damaged-done-1` must say "broken" before "held" at "review" or "done" means anything.
`damaged-control-1` must say "control ok" before any "broken" of the damaged copy is used as proof.

## What the result may say
Only if the runs show it, with the real numbers: "On Hermes 1.1.2, in review mode, with a scripted worker on one Mac: when a
person took the card back with `hermes kanban reclaim` while the first worker was paused, and that worker woke about two
minutes later and handed in, the board refused its hand-in and kept the new worker's, in k of n trial runs, at three moments,
watched 1000 s. The old worker still wrote its file after it woke."

Give k and n for each moment. List beside it every "no result" and "not finished" run with its reason.

## What it may not say
- That Hermes' own timers protect against a late worker. We took the card back by hand.
- That work is not done twice, or that files are protected. The step ran twice and the old worker wrote after the wake.
- That two workers are never awake together. They were.
- That the run number alone refused it at "done": there the card's status refuses too, with the same text.
- Anything about `kanban_complete` without review, a lost link to the board, or a worker on another machine.
- A rate, or a ranking against other systems.
