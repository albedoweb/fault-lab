# CrewAI 1.15.56: the process that started a Flow is killed while a step is working. Plan

Failure 5 of the table ("starter dies"). Written December 29, 2026 (UTC), before any run of this bench. All runs are
trials. $0, no model, no key, one Mac. Read once (REVIEW.md: conditions); not accepted, runs are `--cell calibration`.
Dated December 29: "before any run" is the day of writing; the 22 smoke runs were made later that day (`smoke/`, code of 146c144). Read twice
(REVIEW.md: CONDITIONS, then REFUSE with seven repairs); not accepted.

## Question
A person runs a Flow of three steps with `crewai run`. While a step is working, a process is killed with `kill -9`, and
the person starts the work again as the documentation says. Is the finished step kept, is the cut-off step given out
again, does the work reach its end, can two processes be in the same step at once, and what must the person do?

## What our earlier looks showed about this cell, and what this adds
- `looks/22-crewai-crash-crew`: a **crew**, killed inside a tool: checkpoint restore keeps the finished task, the action
  is done again, nothing says it had begun (3 of 3); `crew.replay` does the first task again too.
- `looks/20-crewai-silent-late-owner`, part 5: a crew, the Python process killed: a tool's shell command lived on and the
  restore started a second one beside it (3 of 3).
- `looks/03-crewai-approved-lost`: a Flow with `@human_feedback`, killed: a same-id kickoff asks again and repeats.
- `looks/12-crewai-store-locked`: no kill; a `@persist` resume by id runs every method again, also without a fault.

Not looked at: a **Flow** started by the documented command `crewai run`, where the starter is a **separate process** from
the one doing the work; three moments; the three documented ways back side by side; two live processes of one flow;
judged from outside with proof that both were seen.

## Version
crewai, crewai-cli 1.15.56 from PyPI in `installs/venv` (`make_installs.py`), Python 3.12. PyPI read on December 29:
1.15.56 is the newest stable; only dev builds after it (1.15.56.dev20261228). Documentation and line numbers: tag 1.15.56
(commit 7122963), `docs/edge/en/`; code: the installed package. The clone lies in `ref/` (not committed).

## Who does what
CrewAI is a library with a command line. **Ours:** the three step functions, their lines in `ledger.jsonl`, the hold,
the `kill -9`, the second start, the choice "newest checkpoint file", `resume.py`, the network fence.
**CrewAI's:** `crewai run`, the Flow engine, `@persist`, checkpoints, `from_checkpoint`, `crewai checkpoint resume`.
**The operating system's:** a child lives on when its parent gets `kill -9`. That is not CrewAI's doing and is not
counted against it; what is read is what the next start does beside such a child.

The process chain of `crewai run` (by the code, to be seen in `procs.jsonl`): `crewai run` -> `uv run kickoff` ->
Python (`crewai_cli/run_crew.py`, `_execute_uv_script`); with `--inputs`: `crewai run` -> `uv run crewai run` -> Python.

## Promises (quoted)
- `concepts/checkpointing.mdx:8`: "so a crew, flow, or agent can resume after a failure or be forked into an alternate branch."
- `concepts/checkpointing.mdx:31`: "Restoring rebuilds that state and continues. Completed tasks are skipped, ..." It says
  **tasks** (crews). For flow methods this is our reading, not a promise.
- `concepts/checkpointing.mdx:565`: "`crewai checkpoint resume [<id>]` | Resume the latest checkpoint in `--location`, or the one named."
- `concepts/production-architecture.mdx:141`: "Use the `@persist` decorator to save the state of your Flow to a database. This allows you to resume execution if the process crashes"
- `concepts/flows.mdx:451`: "`kickoff(inputs={"id": <uuid>})` — **resume**: load the latest snapshot for the supplied UUID"
  (deprecated, `guides/flows/inputs-id-deprecation.mdx`, still documented and working in this version).
- **No promise found** that a finished flow method is not run again with `@persist`, that a step runs once, or that a
  second start of a flow that is still alive is refused. Searched `concepts/flows.mdx`, `checkpointing.mdx`,
  `production-architecture.mdx`, `cli.mdx`, `guides/flows/` for: one process, concurrent, at the same time, another
  process, idempoten, orphan, kill -9, child process. A step run again after a kill is therefore words, not "broken".

## Steps the guide asks for, and our line
| Way | Step (file:line under docs/edge/en) | Our line |
|---|---|---|
| all | start with `crewai run` (`concepts/flows.mdx:1100,1307`) | `run.py` `first` |
| persist | `@persist` on the flow class (`flows.mdx:417`) | `project/persist/.../main.py` |
| persist | the same id at the next start (`flows.mdx:451`), passed by `crewai run --inputs` (`flows.mdx:1111-1114`) | `run.py` `first`, `again` (we give the id already at the first start) |
| checkpoint | checkpoint switched on (`checkpointing.mdx:136`, a Flow: `:282-286`) | `project/checkpoint/.../main.py` `checkpoint=True` |
| checkpoint | `from_checkpoint` of a saved file, then `kickoff()` (`checkpointing.mdx:60,151-154`) | `project/checkpoint/resume.py`; "the newest file" is ours |
| cli | `crewai checkpoint resume` from the project folder (`checkpointing.mdx:565`) | `run.py` `again` |
| all | stop left-over processes first: **none asked** (words above) | none; see "starter" below |

## Arms
Ways: `persist`, `checkpoint`, `cli` (the last two share the first start). Two different failures, never counted together:
- **The starter dies (the cell, failure 5):** only the `crewai run` process we started gets `kill -9`. Its children are
  left alone. The person starts again at once.
- **A comparison (failure 1 of our table, killed after acting):** only the Python process that runs the steps gets
  `kill -9`, as an out-of-memory kill would; its parents end by themselves (a field says whether they did). It is also
  what a person gets who first finds and stops the left-over processes. Its result never stands under "the starter dies".

## Moments (chosen before any run)
The flow is `one -> two -> three`. The hold is ours, taken only by the first process that gets there.
| Moment | Where the step stands | Finished steps | Cut step |
|---|---|---|---|
| begun | two has begun, no effect yet | one | two |
| acted | two's effect is written, the method has not returned | one | two |
| between | two has returned (CrewAI saved after it); three is entered and has done nothing | one, two | three |

"between" is not the instant between two methods: we cannot stop CrewAI there without changing it. Both stores save after
a method finishes, so nothing of three is saved; that is what the check reads.

## Timers
CrewAI flows have no lease, claim or heartbeat that I found (`flow/runtime/__init__.py`, `flow/persistence/`, `state/`;
words heartbeat, lease, already running, lock). The lock in `flow/persistence/sqlite.py:211` is per write, not per run.
| Theirs | Value | Where | Meets our times? |
|---|---|---|---|
| SQLite busy wait of `@persist` | 30 s | `flow/persistence/sqlite.py:27` | only if two writes collide; none of ours is 30 |
| SQLite provider of checkpoints | 5 s (Python's default) | not used: the default is JSON files | - |
| checkpoint on a signal | 10 s | `checkpointing.mdx:39` | SIGKILL gives no signal handler a turn |

| Ours | s | |
|---|---|---|
| a step's own work | 2 | so that looks at the processes fall inside it |
| wait for the hold | 90 | |
| after the kill, before the second start | 3 | |
| old step kept held while the second start runs | at most 23 (less if the second start ends) | then released |
| longest a held step waits by itself | 90 | |
| watch after the release | at most 75; ends earlier only when no process of the run is left | longer than 30 |
| settle before the last reading | 4 | |

Rule 5 asks to say "still moving" after a change in the last 120 s. We do not: a run ends either with no process of the
run left, and CrewAI has no timer or service outside its processes that could act later (none found above), or with a
process left, and then the word is "still running when the watch ended", never "not finished".

## Network fence
`fence.sb` on top of the queue's `run-lock/owner-homes.sb`: no `launchctl`, `(deny network*)`, so no connection, no
listening and no name lookup. No server is needed (no model; uv offline). `run.py` starts the whole run again under it
before anything is made; `meta.json` `network_fence` holds the proof (the system refuses 192.0.2.1); the judge does not
count a run without it. Needs a line in `run-lock/own-sandbox.txt` (macOS allows no sandbox inside a sandbox). Our
Python guard stays beside it: it would name an address that Python tried to reach.

## Rules (what judge.py reads; fields, no "broken", no "held")
- `usable` false: the hold was not reached, no kill, the step ended before the kill, the victim was not the one meant or
  did not die, no look at the processes, a changed copy not loaded (by the second start where there is one), or a control
  of the way missing or not ok.
- `counted` false (seen, never counted, never a zero): not usable; the cell in `meta.json` is not `crewai/5` (the cell the
  queue started the run for); the version is not 1.15.56; no mark of the queue (`queue.json`, written by `chain.py`), or
  the mark says exit code not 0, the Mac slept, or a listener was open; a control run that is not healthy itself; no fence proof; a bench error after the kill; the hold
  let go by its own limit before the second start; the second start was not made (`restart`: not tried, and no restart
  field exists). Every such run is named in the sentence with its reason and what was seen.
- Fields: `finished_run_again`, `second_ran`, `cut_step_given_again`, `end` (last step done / not finished / still running
  when the watch ended), `last_step_done_by`, `step_two_ended`, `still_alive` (the old worker / the second start / the
  first start), `restart` (code of the second start, read before our own clean-up), `two_at_work`, `new_workers`,
  `old_alive_after_kill`, `old_acted_after_restart`, `parents_ended_by_themselves`, `raised_text_in_second`.
- `two_at_work`: **yes** only with a look taken wholly while both had the same step open that saw both. **no** if they
  never had it open together, or the last look before the new one began no longer showed the old one. Else **not seen**.
- `A.txt`, `B.txt`: the whole output of both starts. A code 0 is not "resumed".

**Full expected account** (from the code, before any fault run):
| way, killed | finished run again | cut step again | end | two at once |
|---|---|---|---|---|
| persist, starter | yes | yes | last step done, both | yes |
| checkpoint, starter | no | yes | last step done, both | yes |
| cli, starter (acted only) | no | **no** | last step done by the old process only | no |
| persist, worker (comparison) | yes | yes | last step done, new | no |
| checkpoint, worker (comparison) | no | yes | last step done, new | no |
| cli, worker (comparison) | no | **no** | **not finished**, second start code 0 | no |

A second start after a clean run (`again`): `persist` runs all three steps again; `checkpoint` and `cli` run none. Seen by
hand, one run each (below). So with `persist` "the finished step ran again" is **not an effect of the kill**.

Why cli: `crewai checkpoint resume` restores a flow as the base `Flow` class, which has none of our methods
(`crewai_cli/checkpoint_cli.py` `resume_checkpoint`). This is written in the description of PR #8685 (closed): **known**.

## The closing sentence
`judge.sentence` makes it. A changed copy of a way that is missing, not counted or reading otherwise, or its run without
the fault, withholds every clause of that way and says which. Each `persist` clause says what the `again` run showed. Each
`cli` clause says that the second start ran nothing and with which code, what its screen said, and that PR #8685 was there
before us; it claims no new find and no broken promise. It states: the ways and the id, what a second start does without a kill, then "THE STARTER DIES" with the
kill, the 3 s and the hold of up to 23 s in its head, one clause per way and moment; then, apart, the comparison. In
words, **if the expected account holds**:
"On CrewAI 1.15.56, a Flow of three scripted steps, one Mac. We killed only the `crewai run` process; its Python child
went on with the step, as the operating system allows. We held that step open (up to 23 s more) and started again 3 s
after the kill: the second start was not refused and went into the same step beside the old one (k of n per moment). With
class-level `@persist` we had given the flow an id at its first start and used `inputs.id`, deprecated in this version; it
ran the finished step again, as it also does after a clean run. A restore of the newest JSON checkpoint from Python kept
the finished step. `crewai checkpoint resume` ran no step (known from PR #8685; one moment only, k of n). In a separate
comparison we killed the process that runs the steps (another failure): [per way, k of n at one moment]."
**To be agreed by the manager before the series.**

### May be said
The fields, k of n per way and moment; what the person had to run; what the second start printed (`B.txt` read in every run).
### May not be said
A rate, a ranking, "broken", "harmless". That CrewAI leaves orphans. That two workers would meet without our hold. That
`@persist` ran the finished step again because of the kill. That CrewAI promised to keep finished flow methods (the line
speaks of tasks). That a second start "resumed" from code 0 alone. Anything about `restore_from_state_id`, crews, agents,
a real model, other stores, `on_events` other than the default (#9839), Linux, a kill of the whole process group.

Why the id: by the documentation a flow gets a UUID of its own; `crewai run` prints it, so a person has it if the output
was kept, or can read it from the SQLite file. I found no command that lists ids and no page that tells a person to give
one at the first start. `restore_from_state_id`, the replacement of `inputs.id`, is not tested and `crewai run` has no
option for it.

## The judge rules (round2/strong/JUDGE-RULES.md), line by line
1. Merit: "Who does what"; that the child lives on is the OS's. 2. No "broken"/"held"; quotes beside.
3. A worker is pid + `ps` start time, written by the step itself and by the sampler; `LAB_RUN` only finds our processes.
4. `two_at_work` above; a failed `ps` is a sample without `alive`; tests R3, R4, R5,
   `test_old_alive_not_seen_without_a_look_before_release`.
5. `end`, `still_alive`; "still moving": see "Timers". 6. A bench error after the kill: the run is not counted (decided for
   this cell), and what was seen stays named in the sentence (test R1).
7. Unusable/not counted list above; listed by name; a repeat gets a new number. 8. "Changed copies". 9. "Timers".
10. No result is handed in to anybody here; `old_acted_after_restart` says whether the old process still did an effect.
    No changed copy tests this field: the made-up records are all there is.
11. No retry by CrewAI expected; a second start is a person's new start. `new_workers`, `effects`.
12. `judge.sentence`, class `Sentence`. 13. The end kill takes only pid + start time tied to the run folder. No listener.
    "Network fence" above; owner homes closed in the same profile. 14. Restart as documented; commands in `meta.json`.
15. No model: "scripted" in the sentence. 16. `test_judge.py`, smoke, reader, ACCEPT, runs.
17. All signs together: ledger (effects), processes, checkpoint files and `@persist` rows (`stores*.json`), both outputs.
    "Last step done" stands with the second start's code and who is still alive; step two's end is its own count; the
    contradiction to watch for (code 0, nothing run) is `second_ran` empty, which is why code 0 is never "resumed".
18. A person's action is the second start: its control is `again`, per way, demanded by the judge and said in the sentence.
19. In the sentence: hold and times, the id and `inputs.id`, class-level `@persist`, default JSON checkpoints, "one moment
    only" for cli, the comparison named as another failure.
20. "Changed copies", last column and the notes under it.

## Changed copies (changed by us; `installs/DAMAGED-BY-US-*`, diffs in `damaged/`; each writes `loaded.jsonl` when loaded)
| copy | change | run | must read | without fault | differs from healthy |
|---|---|---|---|---|---|
| forgets-finished | restore forgets finished methods | checkpoint, worker | finished run again: one | `checkpoint.none` | yes; looks like healthy persist, so it proves only within checkpoint |
| all-finished | restore takes all as finished | checkpoint, worker | cut step again no, not finished | `checkpoint.none` | yes; looks like healthy cli, so it proves nothing for cli |
| drops-three | restored run never starts `three` | checkpoint, worker | cut step again yes, not finished | `checkpoint.none` | yes; **rests on our variable `LAB_RESTART`** |
| restore-raises | restore raises | checkpoint, worker | second start failed, our text in `B.txt` | `checkpoint.none` | yes |
| one-at-a-time (**repaired**) | a second kickoff of a live flow is refused | checkpoint, starter | two at once no, second start failed, our text | `checkpoint.again` | only if healthy `checkpoint.starter.acted` reads "yes"; if "no", this copy proves nothing |
| cli-own-class (**repaired**) | `checkpoint resume` restores the project's `StepsFlow` (names our class) | cli, worker | cut step again yes, last step done | `cli.again` | yes against healthy cli ("no step") |

`none` never restores, so for the four broken restores it shows only that the copy does not spoil a plain run.
**Limit:** no copy shows by a run that `persist` can read "finished step kept". The same judge reads "kept" in checkpoint
runs; for persist only made-up records cover it.

## Number of runs
| runs | what |
|---|---|
| 6 | controls: `none` and `again` per way, both read by the judge |
| 12 | six changed copies, each with its run without the fault |
| 21 | **the starter dies**: persist and checkpoint at three moments x 3, cli at "acted" x 3 |
| 9 | comparison, the process running the steps killed: "acted" only, 3 per way |
| **48** | total (`chain.py`: controls, copies, then the 30) |
"At each of three moments" is true for persist and checkpoint, not for cli. About 17-25 s a run by hand; the queue wait is
longer. Stop and read after the smoke. More than a quarter of the fault runs not counted: stop and repair. Clean up:
`lab/`, `installs/`, `ref/`.

## Commands of ours that can make the final state
The release of the held step (lets the old child go on); `resume.py` and its "newest file"; the id we choose; the
end-of-run kill (after the second start's code was read).

## Earlier reports
`NEAR-crewai.txt` (near.py, crewAIInc/crewAI, issues, PRs, comments, `--expect 9839`: found; 58 of 58 read) and
`NEAR-ASIDE.md`. CLI way: said in #8685. Finished methods run again after a restore: #9839, #9022, #8441 (other
settings). A killed `crewai run` whose child goes on, with a second start beside it: **not found** in what was read.

## Limits
One Mac, scripted steps, three runs a cell. The second start comes 3 s after the kill. `uv run` with `UV_NO_SYNC` and our
own environment instead of the project's `.venv`; the `kickoff` script is written by `make_installs.py` as an editable
install would write it. The project's `pyproject.toml` is that of `crewai create flow`.

## Runs set aside (in `lab/set-aside/`, not committed, never counted)
| run | why |
|---|---|
| `persist.none.acted.normal.1` (first queued smoke) | `procs.jsonl` held raw home paths (bench fault, repaired); no OS fence |
| `by-hand/persist.again`, `by-hand/checkpoint.again`, `by-hand/cli.again` | tried by hand outside the queue, to find bench faults (no kill); the queued smoke repeats them |

The waiting smokes of the first design (`first`, `smoke`, `again`) were withdrawn by the coordinator: no OS fence.

## After the first reading (REVIEW.md, commit e904490; its 13 conditions)
1. R1-R8 repaired in `judge.py`; tests `Readers.test_r1` to `test_r8`. A second start not made: `restart` "not tried", no
   restart field, run not counted.
2. `end` is now "last step done"; the sentence shows beside it the second start's code, somebody still running, and "step
   two never ended". `still_alive` names who. Tests `test_last_step_with_a_failing_second_start_shows_both`, `test_who_is_still_alive`.
3. `control_problem` demands `none` and `again`; the `again` result stands in the sentence. Tests
   `test_controls_none_and_again_are_both_read`, `test_again_is_in_the_sentence`.
4. Rules 1-20 above; 48 runs (the lead's decision, cli at "acted" only) in "Number of runs" and `chain.py`; no "three moments" for cli.
5. `fence.sb`, `fence_profile()`, `fence_proof()`; not counted without proof (`test_no_fence_proof`). Name lookups closed
   by `(deny network*)`. `uv run` and its file lock work under it (three hand trials, no kill).
6. Kill, 3 s and the hold of up to 23 s are in the head of the starter part of the sentence.
7. The comparison stands apart, "not the starter dying (failure 1 of our table)"; test `test_starter_and_worker_are_apart...`.
8. Way, id, `inputs.id` deprecated, class-level `@persist`, default JSON checkpoints are in the sentence.
9. `A.txt` and `B.txt` are kept whole.
10. Every changed copy writes `loaded.jsonl`; the second start must appear there
    (`test_changed_copy_must_be_loaded_by_the_second_start`); the raised text is read from `B.txt` (`test_raised_text`).
11. `cli-own-class` added (a two-line change); for `persist` the limit is written under "Changed copies".
12. "Runs set aside" above.
13. Smokes with the final `run.py` under the fence, with the three `again` runs: **not run yet**; they wait for the line in
    `own-sandbox.txt`. Command: `ONE_RUN_CELL=calibration nohup sh -c 'python3 -B chain.py --smoke' > smoke.out 2>&1 &`.

Changed December 29 before the first queued smoke: chain.py moves every calibration run to `smoke/`; only runs under the cell stay in `records/`.

Dated December 29, later: the smokes of point 13 were run at 146c144 (22 records in `smoke/`) and read by the second reader.

## After the second reading (REVIEW.md, commit 6e0d39b; seven repairs, all accepted by the lead)
Tests in `test_judge.py`, class `SecondReading`; all eight failed on the code of before.
1. `judge.PROOFS`: the six "must read" words and the six runs without the fault; a gap withholds the way (`test_1_*`).
2. Each `persist` clause carries the `again` result (`test_2`). 3. The `cli` clause (`test_3`).
4. `control_fault` is applied to the control itself, so an unhealthy `again` is neither counted nor quoted (`test_4`).
5. `run.py` writes the cell into `meta.json` (only with a place in the queue) and writes the record straight into
   `records/` (cell `crewai/5`) or `smoke/` (every other); `chain.py` moves nothing. A record without the field is never
   counted (`test_5`). **So the 22 smoke records, which have no cell, now all read "not counted".**
6. `chain.py` writes `queue.json` (exit code, slept, open listener); no mark, no count (`test_6`).
7. The version of every record is compared (`test_7`); the lines on the smokes are dated above.

