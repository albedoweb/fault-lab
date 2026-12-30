# CrewAI 1.15.56: the process that started a Flow is killed while a step is working. Result

**The printed text is supported by the records.** Its numbers agree with my own count. Three wordings need care (below).
Third reading, December 29, 2026 (UTC).
## What was tested
CrewAI 1.15.56 on one Mac. A Flow of three scripted steps, `one`, `two`, `three`; no model. The runs of the series are counted runs: the test was accepted by somebody who did not design it, and frozen, before they started. (This line said "All runs are trials" until December 29, 2026; the word was wrong, no number changed.)
I started it with `crewai run`, killed one process with `kill -9` while a step was working, and started the work again 3 s later.
My step code writes its own line when a step begins, acts and ends. My bench held one step open so the old process was still in it.
Three ways back: `persist` (class-level `@persist`, same id, `inputs.id`, deprecated in this version), `checkpoint`
(newest JSON checkpoint, `from_checkpoint` in Python), `cli` (`crewai checkpoint resume`).
## The starter dies: only the `crewai run` process is killed
The process running the steps (two levels below, behind `uv run`) lived on in every run. That is how the operating system
treats a child process; it is not CrewAI's doing. Moments: step two begun; step two acted; between (step three entered, nothing done).

| way, moment | finished step run again | cut step run again | both processes in that step at once | last step done by old and new | by old only |
|---|---|---|---|---|---|
| persist, each of three moments | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 | 0 of 3 |
| checkpoint, each of three moments | 0 of 3 | 3 of 3 | 3 of 3 | 3 of 3 | 0 of 3 |
| cli, "acted" only | 0 of 3 | 0 of 3 | 0 of 3 | 0 of 3 | 3 of 3 |

- "Done by old and new" means the last step's action was written twice.
- The second start was not refused: it ended with code 0 in every run above.
- `persist` "between": steps one and two both ran again. `cli`: the second start ran no step, showed a plain `Flow`, "Flow Execution Completed" and "Result: None", code 0;
  the old process that had lived on did the last step.
## A separate comparison, another failure: only the process running the steps is killed ("acted" only)
- `persist`: finished step run again 3 of 3; cut step run again 3 of 3; last step done by the new process 3 of 3.
- `checkpoint`: finished step run again 0 of 3; cut step run again 3 of 3; last step done by the new process 3 of 3.
- `cli`: not finished 3 of 3. No step ran; the screen said completed; code 0.
## Without a kill, and the changed copies
- A second start after a finished run, one run per way: `persist` ran all three steps again; `checkpoint` and `cli` ran none.
  So with `persist` a finished step runs again with or without a kill.
- Six copies of CrewAI changed by me each read as the plan says, and so does each of their runs without the fault.
  Four broken restores show in the `checkpoint` comparison. A copy that refuses a second start of a live flow gave code 1
  and one worker. A copy of `cli` that names my flow class ran the cut and last step (one run).
## What is the bench's doing
- The hold. Without it a 2 s step would usually be over before a second start 3 s later. The overlap, and also what the
  second start found saved, depend on the old step still working.
- Killing only the one parent process. A closed terminal, Ctrl-C or a kill of the whole group was not tried.
- The 3 s; the id given at the first start; class-level `@persist`; "newest file"; `uv run` with my environment.
## What may not be claimed
No ranking, nothing beyond three runs per way and moment. Not that CrewAI promised to refuse a second start, to run a step
once, or to keep finished Flow methods (the checkpoint guide speaks of tasks). Not that code 0 means the work resumed.
Nothing about crews, agents, a real model, other stores, `restore_from_state_id`, Linux.
## Where the wording goes further than the records
1. "The Python child of the killed process": the process running the steps is a grandchild; `uv run` stands between. The
   printed text also does not say that its living on is the operating system's behaviour.
2. "The same steps ran again after a finished run without a kill", and the no-kill line, rest on one run each; no "k of n" is given.
3. "Known before us from PR #8685" (closed, not merged): as saved here, its text says resume restores a plain `Flow` and returns
   recorded outputs. It gives the cause, not the case of an unfinished run ending "completed" with nothing run.
## Seen in the records, not in the printed text
With `persist`, both processes write under one flow id. The old process saved last, so its state is the newest stored one.
The second start's state listed step one twice: my step code appends to the restored list.
## My check
- Own script over ledger, processes, samples, outputs, stores, all 48 runs; then compared with `judge.py`: 0 differences in
  the compared fields. `judge.py` run again prints the same text as `series.out`. Tests: 40 pass. Some runs of each way and moment read by eye.
- Records: all 48 under `crewai/5`, fence proven, queue mark clean, no failed process look. Code since tag `frozen-2026-12-29`:
  unchanged (only records added). The installed `crewai`, `crewai_cli`, `crewai_core` files match their own package hashes.
- `unusable.py`: "72 runs with 'strong/crewai-starter-killed' in the log, 0 not to be used"
## Not checked
CrewAI itself (not run); PyPI, online pages, PR #8685 (no network); installed changed copies against `damaged/`.
No changed copy exists for `persist`: its reading "finished step kept" is covered by made-up records only.
