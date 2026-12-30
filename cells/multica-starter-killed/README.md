# Multica v0.18.0: the daemon is killed and started again

[Plan](PLAN.md) · [outside review](REVIEW.md) · [result of the third reader](RESULT.md) · [records](records/)

## The third reader's sentence

> **supported with changed wording** (the counts hold; the printed sentence leaves out that the step was run again)
>
> Multica v0.18.0, one Mac, an assigned card, a scripted stand-in for Claude Code that goes on after its pipes close; server and database stayed up. I killed the daemon with kill -9 and started it again about 0.7 s later, in 9 runs: 3 before the worker wrote anything, 3 after it wrote a file, 3 after it had set the card done but before its run ended; each watched 690 s. The old worker was still alive after the kill in 9 of 9 and was gone before the new one was seen in 9 of 9. The system started the card's work a second time in 9 of 9, also in the 3 of 3 where the card was already done. Our worker does not look first, so it did the step again: it wrote the file twice in 6 of 9 and set the card done twice in 3 of 9. The card was done at the end in 9 of 9. No late hand-in was tried. A real model may act otherwise.

## Its limits, in the third reader's words

> - A real coding tool (it may exit with its pipes, resume its session, or see the card is done). A daemon left down longer. A killed server. A whole-tree kill. Linux, Windows.
> - A second kill (the two-attempt limit). Autopilot or chat work. The timers longer than the watch. Any rate. That processes are always stopped before the server frees the run.

## Recompute

From this folder, Python 3, standard library only; nothing of the tested system is started.

```sh
python3 -B sentence.py records/V1
```

## Notes

- The command prints the verdicts and the script's own sentence, which is shorter than the one signed above. It says "trial runs"; the runs were accepted and frozen before they started, so they are counted runs.
- One start of `handed-3` found Docker not running and started nothing. It was set aside and run again; only the repeat is here.
- In the `record.json` files I replaced the name of another program on my computer, which the server listed beside the stand-in; `CUTS.txt` names each line. The judge does not read that list.
- The files `run.py` and the other parts of the bench that start the programs are not here: these runs can be recounted, not repeated from this folder.
