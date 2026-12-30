# Outside review of the design: CrewAI 1.15.56, the starter is killed

Reviewed: commit f11d2d7, December 29, 2026 (UTC), by a reader who did not design it. No run of the series was made.

**Verdict: CONDITIONS.** 13 of them, below. The queue must not take the counted runs yet.

## What I checked
- `test_judge.py`: 26 tests pass. The five quoted promises are word for word at the lines given (tag 1.15.56, 7122963).
- The reason given for the `cli` way is right: `resume_checkpoint` calls `Flow.from_checkpoint` on the base class.
- One record exists, set aside: `persist.none.acted.normal.1`. It shows three processes in the chain and one effect a step.
- My own made-up records against `judge.py` (wrong words found):

| Made-up record | Judge says | Should say |
|---|---|---|
| R1. Our bench fails after the kill, no second start is made | usable; counted in n with "cut step given out again 0" | listed by name, and not a zero for the restart fields |
| R2. The new worker is inside `three`, then the old one enters `three`; both in one look | two at once: no | yes |
| R3. The old one ends `two` 0.05 s after the new one began it; the only look comes later, the old one is already elsewhere | yes | yes only with a look while both have the step open; else not seen |
| R4. The new worker begins the step and is in no look at all | yes | not seen (rule 4: both must be seen) |
| R5. One look without the old worker, the next look has it, then the new one begins, no look after that | no | not seen (only the LAST look before the begin counts) |
| R6. The hold lets go by its own time limit before the second start | usable, nothing said | listed: the old step was not held |
| R7. The worker is killed, but `crewai run` still lives 15 s later | nothing said | a field; the plan says the parents end by themselves |
| R8. A third process does the cut step beside the new one | nothing said | number of different new workers, in a field |

## Conditions
1. **Repair the judge for R1-R8**, each with a test. R1 matters most: it turns a bench failure into a false zero.
   With no second start, the restart fields are "not tried" and are left out of k and n.
2. **"end: reached" is too weak.** It needs only an effect of `three`. A run with restart code 1, or with a process still
   alive, also reads "reached". Show it together with the restart code and "still running", and say when `two` has no end.
   "Still running" must say who is alive: the second start or the old worker. Today the old worker alone gives "restart still running".
3. **The `again` control is not read (rule 18).** `control_problem` looks only at `none`. Demand a usable `again` run per way too.
   Its result must stand in the sentence: the plan itself expects `@persist` to run every step again after a clean run.
   If so, "ran the finished step again" is not an effect of the kill.
4. **Answer rules 17-20 in PLAN.md**, line by line, and write the 58 runs (`cli` only at "acted") into PLAN.md and `chain.py`.
   "At each of three moments" is then false for `cli`.
5. **OS fence (rule 13).** See answer 4. Put the proof of the fence in every record and let the judge withhold a run without it.
6. **The hold goes into the main sentence (rule 19)**, not into a line after it. See answer 2.
7. **The arm "worker" gets its own name in the sentence.** See answer 3.
8. **The id and the way go into the sentence.** See answer 5. Also: class-level `@persist`, and default JSON checkpoints after each method.
9. **`B.txt` is not kept whole.** `run.py` keeps the last 6000 characters. Keep it whole, or change the plan. Without this,
   "nothing in the output named the other process" may not be said.
10. **A changed copy must be loaded by the second start too.** One line of the first start is enough today. The four `worker`
    copies are judged by what the second start does. For `restore-raises` no step runs in B: use the text in `B.txt`.
11. **Proof for the other two ways, or a limit in words.** All five copies use the way `checkpoint`. For `cli` the healthy result is
    expected to be "no step", so rule 8 asks for a repaired copy (one that restores the project's own flow class) that reads good.
    For `persist`, show that "finished step kept" can be read, or say that it was not shown.
12. **List the set-aside run** by name, with the reason, in PLAN.md. The reason is not written anywhere I looked.
13. **Smokes after the repairs, with the final `run.py`,** and the readings in answer 1. The smokes waiting now run without the OS fence:
    good for finding faults of the bench, not enough for the final yes. Add the three `again` runs to them.
    Rule 5's "still moving" (a change in the last 120 s) is also missing: the watch is 75 s. Give the reason or add it.

## Answers to the six points
**1. What the smokes must read.** In every record: `usable` true, no `error`, no home path or machine name in any file.

| Record | Must read |
|---|---|
| `persist/checkpoint/cli.none.acted.normal.1` | effects 1/1/1; A.rc 0; `last_step_done_by` old; all begin lines from one process; `procs.jsonl` shows `crewai run`, `uv run`, Python |
| same, `stores.json` | checkpoint files whose completed lists grow: one; one, two; one, two, three. For persist: rows one, two, three under one id |
| `*.again.acted.normal.1` | A.rc 0 before B starts; what B ran, written down as the no-fault result |
| `checkpoint.worker.acted.normal.1` | `target.id` = `held.who`; `stores_at_restart.json` newest file has completed [one]; `B.txt` "resume from" that same file; `finished_run_again` []; `cut_step_given_again` yes; `two_at_work` no; restart code 0; last step by new |
| `checkpoint.starter.acted.normal.1` | A.rc -9; `target.id` is not `held.who`; `old_alive_after_kill` yes; B's own begin of `two` before `release_t`; a look with both ids between that begin and the release; `two_at_work` yes; last step by both |
| `persist.starter.acted.normal.1` | the same, and `finished_run_again` [one] |
| `cli.worker.acted.normal.1` | `B.txt` "Resuming from" the newest file; no ledger line by B; `cut_step_given_again` no; `end` not finished; restart code 0 |
| five changed copies | the word in the plan's table; B's process ran the changed copy; the raised text in `B.txt` |
| five changed copies, `none` | effects 1/1/1, code 0 |

Another reading is not a failed smoke. It is a result to be understood before the series. The healthy fault runs must not be tuned to the table.

**2. Is "two at work" honest?** Half. The line about our hold is there, but behind the clauses, and without times. The overlap is made by us:
the second start comes 3 s after the kill and the old step is held for up to 23 s more. What is CrewAI's: nothing stopped the second start.
Say it in that order.

**3. The arm "worker".** It is another failure: the process that does the step dies. The starter is not killed there.
Its results may not be counted under "the starter dies". Keep the arm as a comparison, named "the process running the steps was killed".
The table of failures is outside the folders I read, so the designer must look up its number.

**4. The fence.** Not enough. The one record lists 8 blocked addresses of the network that serves the Python package index, so CrewAI does try the network
with telemetry off. The guard replaces only Python's `socket.connect`: not `connect_ex`, not `sendto`, not `uv`. `UV_OFFLINE` is a setting, not a fence.
Use the way of `../omh-starter-killed`: `fence.sb` on top of the queue's profile, a line in `own-sandbox.txt`, `fence_proof()`.
Keep the Python guard, it names the addresses. Check `uv run` and the file lock under it. `fence.sb` may still let name lookups out
through the system's resolver (my reading, not tried): say so or close it.

**5. The id.** Not by itself. By the documentation the flow gets a UUID of its own. `crewai run` prints it, so a person has it if the output was kept,
or can read it from the SQLite file. I found no command that lists ids and no page that tells a person to give an id at the first start.
Also, `inputs.id` is deprecated in this version. The replacement, `restore_from_state_id`, is not tested here and `crewai run` has no option for it.
Both facts belong in the sentence.

**6. The changed copies (rule 20), against the healthy `checkpoint` result the plan expects:**
- `forgets-finished`: differs (one is run again). It looks like healthy `persist`, so it proves something only within `checkpoint`.
- `all-finished`: differs. It looks like healthy `cli`, so it does not prove that reading for `cli`.
- `drops-three`: differs, but it rests on our own variable `LAB_RESTART`. Say so beside it.
- `restore-raises`: differs by code and text.
- `one-at-a-time`: differs only if healthy `checkpoint.starter.acted` really reads "yes". If that reads "no", this copy proves nothing.
- No copy tests `old_acted_after_restart`. The made-up records do; say that this is all.

## May be said (after the runs, only what the records show)
"On CrewAI 1.15.56, a Flow of three scripted steps, on one Mac. We killed only the `crewai run` process. Its Python child went on with the step,
as the operating system allows. We kept that step open and started again 3 seconds later. The second start was not refused and went into the same step
(k of n). With `@persist` we had given the flow an id at its first start and used the deprecated `inputs.id`; this way runs finished steps
again also after a clean run. In a separate comparison we killed the process that runs the steps: [per way, k of n]."
For `cli`: known from PR #8685, seen again k of n at one moment.

## May not be said
- That CrewAI leaves orphans, or that two workers would meet without our hold.
- That `@persist` ran the finished step again because of the kill, if the `again` control shows the same.
- That CrewAI promised to keep finished flow methods: the line about skipping speaks of tasks.
- Anything about `restore_from_state_id`, crews, agents, a real model, other stores or systems.
- That a restart was "accepted" or "resumed" from code 0 alone. A rate, a ranking, "broken", "harmless".

## Not checked by me
No run was started. The checkpoint and `cli` ways, `uv` under an OS fence, and the changed copies have not been seen running.

# Second reading, December 29, 2026 (UTC)

REFUSE 7965476: seven small repairs in the judge's text, `chain.py` and `PLAN.md`. The bench itself read right in every raw log I opened.

Read: the repairs (cf2bc78), the coordinator's change (146c144), 22 smoke records. `run.py`, `judge.py` and `chain.py` are the same at
146c144 and 7965476, so the smokes ran with this code. 31 tests pass; the judge counts 22 of 22 smokes. I started no run.

## Smallest repairs before the counted runs
1. **A changed copy can be missing or can fail, and the text says nothing (rule 8).** `judge.py:155` reads controls only for `normal`;
   `sentence` drops all copies (`:233`). Tried on copied records: all copies removed; three copies that read exactly like healthy;
   the no-fault run of a copy cut short. The text did not change by a word. Put the six "must read" words of PLAN.md and the six
   no-fault runs into the judge. If one is missing or reads otherwise, withhold the clauses of that way, or name the missing proof there.
2. **`persist`: the control stands far from the kill result.** It is in the text (`judge.py:239-248`), but the persist clause
   says "finished step run again k" alone. Add to each persist clause, from the `again` verdict: "the same steps ran again after a
   finished run without a kill". If `again` reads otherwise, print what it read.
3. **`cli`: the clause hides the main fact.** Add "the second start ran no step in k, of these with code 0: k". Today code 0 is
   counted only where the last step was done (`judge.py:223`). PLAN.md asks for exactly this contradiction.
4. **The "Without any kill" line takes an unhealthy control (`judge.py:241`).** With first-start code 1 in `persist.again` it still said
   "after a finished run: ran one, two, three again". The fault runs were then rightly not counted. Use the checks of `control_problem` here too.
5. **146c144: a trial can still be counted.** The record is born in `records/` and is moved afterwards (`chain.py:45-46`). If the chain
   stops in between, or `run.py` is started by hand, it stays there; the counted series says "has a record already" and judges it.
   No record tells: `run.py:198` writes `trial: True` for every run. Write the cell into `meta.json` (`ONE_RUN_CELL` is in the
   environment) and count only the cell of the series in `records/`. The normal path of the change is right.
6. **A run the queue calls "not to be used" is counted.** If the Mac slept, `one_run.py` only prints it and keeps the exit code; after an
   open listener it exits 97, `chain.py` prints FAILED, but the record stays and the judge counts it. Let `chain.py` write the exit
   code and the SLEPT line beside the record, and the judge refuse both. (By reading; no smoke log has such a line.)
7. **Two smaller ones.** The text prints "CrewAI 1.15.56" without looking: with version 9.9, or none, in all records it said the same.
   Compare it. PLAN.md:4 and :256-257 still say the smokes were not run: add a dated line.

Each of 1-6 needs a test with a made-up record. 1-4, 6 and 7 need no new smoke: judge the 22 records again. 5 changes `run.py`: one short smoke.

## The 13 conditions
| # | State | Where |
|---|---|---|
| 1 | closed | R1 `judge.py:188-191`; R2-R5 `:78-97`; R6 `:159-160`; R7 `:154`; R8 `:199`; tests `test_judge.py:107-157`. R1, R4-R8 tried again on changed smoke records: right |
| 2 | closed | `judge.py:172-186`, `:216-228` |
| 3 | closed for the count (`:47-66`); the text needs repairs 2 and 4 | `:239-248` |
| 4 | closed | rules 1-20 `PLAN.md:168-188`; 48 runs `:204-214`; `chain.py:12-25` |
| 5 | closed | `fence.sb`; `run.py:30-53`, `:155-164`; `judge.py:43-44`, `:117`; a record without the proof is not counted (tried) |
| 6 | closed | `judge.py:250-252` |
| 7 | closed | `judge.py:253-254`; `PLAN.md:62-68` |
| 8 | closed | `judge.py:235-238` |
| 9 | closed | `run.py:304-305` |
| 10 | closed | `judge.py:132-135`, `:203-205` |
| 11 | closed: a copy for `cli`, a limit in words for `persist` | `PLAN.md:201-202`; the result of the copies is not used, see repair 1 |
| 12 | closed | `PLAN.md:230-236` |
| 13 | smokes done and read; the plan's text is old, see repair 7 | `smoke/`; "still moving" `PLAN.md:100-102` |

## Raw logs read
- `persist.starter`: starter -9, `uv` and Python lived on; second start 3.1 s after the kill; it ran one, two, three; both seen in `two`
  before the release; then the old one did `three` too. Verdict right.
- `checkpoint.starter`: resumed from the file with [one]; ran two and three beside the old one; two branches from one parent file. Right.
  CrewAI's screen shows "one ... Completed" again, though the ledger has no such run: the screen is no proof of a step.
- `checkpoint.starter` one-at-a-time: second start code 1 with our text, no step; the old one finished. Right.
- `cli.worker` normal: "Resuming from" the newest file, "Name: Flow", no step, "Flow Execution Completed", "Result: None", code 0. Right.
- `cli.worker` cli-own-class: the same command, "Name: StepsFlow", ran two and three, code 0. Right.
- `checkpoint.worker` drops-three: ran two only, "Flow Execution Completed", code 0, `three` never done. Right.
- Also `cli.again` and `persist.again`: no step; and all three steps again. Both code 0, no kill.

## `cli`: is it CrewAI or our way of starting it?
CrewAI. We run the documented command (`checkpointing.mdx:565`) in the project folder, with the default place and the newest file. It has no
option for a class. `resume_checkpoint` calls `Flow.from_checkpoint` on the base class; naming our class, two lines, is enough to make it go on.
The page says a flow "can resume after a failure" (`:8`) and that a restore "rebuilds that state and continues". That a checkpoint holds
state "but not its class" is said for **conversational** flows (`:421-434`). I found no such limit for a plain flow on this page.

May be claimed: "`crewai checkpoint resume`, run in the project folder, restored a plain `Flow` without our class. It ran no step, printed
'Flow Execution Completed' and 'Result: None', and ended with code 0. Step two had no end and step three was never done (k of n, one moment).
With our two-line change that names the class, the same command ran both. Known from PR #8685."
May not be claimed: a new find; a broken promise; anything about crews, conversational flows or the checkpoint screen (TUI).

## Can a missing or failed control let the text through?
`none` or `again` of a way missing, of another version, or with a bad first start: no, its fault runs are not counted and are named.
A changed copy or its no-fault run: yes (repair 1).

## Not checked by me
The moments "begun" and "between" and `cli.starter` have no smoke. The other smokes I read by verdict only, not raw. The fence I read
from its proof in the records; I did not try to break it. R2 and R3 only through the designer's tests.

# Third reading, only the seven repairs, December 29, 2026 (UTC)

ACCEPT df3ffa0: all seven repairs are closed, nothing has to change before the counted runs.

40 tests pass. For my own tries I copied the 23 smoke records, gave the copies the cell `crewai/5` and a clean queue mark, and
changed one thing at a time. For `chain.py` I ran its real `main` with a stand-in for the queue. I started no run of CrewAI.

| # | State | Where | What I tried, and what it says now |
|---|---|---|---|
| 1 | closed | `judge.py:253-291`, `:324-328`, `:349` | All copies removed: `checkpoint` and `cli` clauses withheld, each missing proof named. Each of the six copies made to read like healthy: the way is withheld, "does not read as it must". A no-fault run cut short (two ways) or with code 1: withheld, "is not healthy". `persist` has no copy; that limit is in PLAN.md |
| 2 | closed | `judge.py:363-367` | The clause ends "The same steps ran again after a finished run without a kill". With an `again` that ran nothing it no longer says so |
| 3 | closed | `judge.py:368-379` | "the second start ran no step in 1, of these with code 0: 1", then what the screen said, PR #8685, one moment |
| 4 | closed | `judge.py:72-82`, `:153-156` | `persist.again` with first-start code 1: "persist: not read", and its fault run is not counted |
| 5 | closed | `run.py:32-40`, `:178-179`, `:212`; `judge.py:55-56` | See below |
| 6 | closed | `chain.py:29-35`, `:56-58`; `judge.py:59-68` | See below |
| 7 | closed | `judge.py:57-58`; `PLAN.md:5-6`, `:268` | Version 9.9: not counted, named |

**5. Can a trial still count?** I found no way by accident. `run.py` by hand has no place in the queue, so no cell, and writes to `smoke/`. With both
queue variables set by hand it writes to `records/`, but has no queue mark: not counted. Default cell, wrong cell, no cell: not counted.

**6. The queue's mark.** `chain.py` reads it from the exit code and from the queue's own words in the log of the run. Exit 97, "THE MAC SLEPT",
no mark, half a mark: not counted, and named with the reason. If writing the mark fails, or the chain is stopped, the run has no mark.

**Can a good run be thrown away?** Yes, in one case: the run ended well and the chain died before the mark. It is then named as not counted, and a
new chain does not repeat it ("has a record already"). That loses a run and makes no false result. Set such a record aside by name
in PLAN.md and run it again; do not write the mark by hand.

**The new smoke, `checkpoint.starter.between`, raw log.** Right. Times from the kill: the old one is held at the begin of `three` from -0.19 s; starter -9,
`uv` and Python live on; second start at 3.09 s, from the file with [one, two]; it begins `three` at 3.91 and ends it at 5.92 with code 0; six
looks in that time show both; release at 6.18; the old one does `three` too, at 8.21. Two files with all three steps come from one parent. All ended by themselves.

**To start the series:** `chain.py --cell crewai/5`. Without `--cell` the runs are calibration, also when `ONE_RUN_CELL` is set. One chain at a time.

Not checked: the real queue with the cell `crewai/5` (it refuses that cell until this line exists), a real sleep or open listener,
and the moment "begun", which still has no smoke. The first counted run should be read raw.
