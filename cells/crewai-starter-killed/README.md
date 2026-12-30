# CrewAI 1.15.56: the process that started a Flow is killed while a step is working

[Plan](PLAN.md) · [outside review](REVIEW.md) · [result of the third reader](RESULT.md) · [records](records/)

## The third reader's sentence

> **The printed text is supported by the records.** Its numbers agree with my own count. Three wordings need care (below).
>
> | way, moment | finished step run again | cut step run again | both processes in that step at once | last step done by old and new | by old only |
> |---|---|---|---|---|---|
> | persist, each of three moments | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 | 0 of 3 |
> | checkpoint, each of three moments | 0 of 3 | 3 of 3 | 3 of 3 | 3 of 3 | 0 of 3 |
> | cli, "acted" only | 0 of 3 | 0 of 3 | 0 of 3 | 0 of 3 | 3 of 3 |
>
> - "Done by old and new" means the last step's action was written twice.
> - The second start was not refused: it ended with code 0 in every run above.
> - `persist` "between": steps one and two both ran again. `cli`: the second start ran no step, showed a plain `Flow`, "Flow Execution Completed" and "Result: None", code 0;
>   the old process that had lived on did the last step.

## Its limits, in the third reader's words

> No ranking, nothing beyond three runs per way and moment. Not that CrewAI promised to refuse a second start, to run a step
> once, or to keep finished Flow methods (the checkpoint guide speaks of tasks). Not that code 0 means the work resumed.
> Nothing about crews, agents, a real model, other stores, `restore_from_state_id`, Linux.
>
> Where the wording goes further than the records:
>
> 1. "The Python child of the killed process": the process running the steps is a grandchild; `uv run` stands between. The
>    printed text also does not say that its living on is the operating system's behaviour.
> 2. "The same steps ran again after a finished run without a kill", and the no-kill line, rest on one run each; no "k of n" is given.
> 3. "Known before us from PR #8685" (closed, not merged): as saved here, its text says resume restores a plain `Flow` and returns
>    recorded outputs. It gives the cause, not the case of an unfinished run ending "completed" with nothing run.

## Recompute

From this folder, Python 3, standard library only; nothing of the tested system is started.

```sh
python3 -B judge.py records/*
```

## Notes

- The command prints one verdict a run and then the printed text that the third reader checked.
- The table is for the case where the starter dies. The comparison where only the process running the steps is killed is in the result.
- The files `run.py` and the other parts of the bench that start the programs are not here: these runs can be recounted, not repeated from this folder.
