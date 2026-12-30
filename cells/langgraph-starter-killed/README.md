# LangGraph 1.3.6: the process that runs the graph is killed and started again

[Plan](PLAN.md) · [outside review](REVIEW.md) · [result of the third reader](RESULT.md) · [records](records/)

## The third reader's sentence

> **The printed text is supported by the records.**
>
> | Kill moment | finished step run again | cut step given out again | two commands of one step at work | effect stood twice | graph reached its end |
> |---|---|---|---|---|---|
> | A had begun, nothing written | 0 of 3 | A: 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
> | A had written, not returned | 0 of 3 | A: 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
> | A returned, B entered, no B command yet | 0 of 3 | B: 3 of 3 | 0 of 3 | 0 of 3 | 3 of 3 |
>
> At the third moment no command was alive at the kill, so its 0 of 3 "at work" says nothing about LangGraph. In the six runs with two at work, the first command wrote
> its effect too, and the returned state named only the second.

## Its limits, in the third reader's words

> A rate. That a promise was broken. That a repeat does no harm. Anything about the LangGraph server or Cloud, other savers, other durability modes, `task` or `ToolNode`,
> a setup where commands die with their parent, another version, or a real model. That this is new to LangGraph's makers. Surviving commands and the documented repeat are
> not by themselves a LangGraph finding.

## Recompute

From this folder, Python 3, standard library only; nothing of the tested system is started.

```sh
python3 -B sentence.py records
```

## Notes

- The command prints the table of all runs and the printed text that the third reader checked. It says that it did not read the log of my run queue: that log is not published.
- What the documentation says about running a step again is in the result and at the end of the printed text.
- The files `run.py` and the other parts of the bench that start the programs are not here: these runs can be recounted, not repeated from this folder.
