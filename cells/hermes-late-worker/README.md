# Hermes Agent 1.1.2 kanban: a card is taken back from a paused worker, which wakes and hands in late

[Plan](PLAN.md) · [outside review](REVIEW.md) · [result of the third reader](RESULT.md) · [records](records/)

## The third reader's sentence

> **The proposed sentence holds only in the narrower form below.**
>
> On Hermes 1.1.2, in review mode, with a scripted worker on one Mac: when the card was taken back with `hermes kanban reclaim`
> while the first worker was paused, and that worker was woken about 129 s after the pause began, after the board had cleared
> its old process number, and handed in with `kanban_request_review`, the board refused that hand-in and kept the new worker's,
> in 9 of 9 counted runs (3 of 3 at each of three moments), watched 1000 s after the wake.
> **In all 9 the old worker still wrote its file after the wake.**

## Its limits, in the third reader's words

> That Hermes' own timers protect. That work is not done twice: B's step ran twice. That files are protected. That two workers
> are never awake together: they were. Anything about `kanban_complete` without review, a real model, another pause length, a
> lost link to the board, another machine or version. A rate or a ranking. That the run number alone refused at "done".

## Recompute

From this folder, Python 3, standard library only; nothing of the tested system is started.

```sh
python3 -B judge.py records/*
```

## Notes

- The command prints the judge's words for each run (`late`, `broken`, `old_wrote_file_after_wake`). The third reader counted the sentence from them and from the records.
- One `done-3` run was cut by a crash of the computer during its watch. It was not judged, is not here, and was run again under the same name.
- The files `run.py` and the other parts of the bench that start the programs are not here: these runs can be recounted, not repeated from this folder.
