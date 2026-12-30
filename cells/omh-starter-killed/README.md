# oh-my-hermes 7.0.2 on Hermes 1.1.2: the gateway is killed

[Plan](PLAN-2.md) · [outside review](REVIEW-2.md) · [result of the third reader](RESULT-2.md) · [records](records-2/)

This is the second series. A first one was withheld, because a copy that I had broken on purpose was not caught. The test was repaired and repeated in full; the first series is not here.

## The third reader's sentence

> I tested oh-my-hermes 7.0.2 on Hermes 1.1.2 (one Mac, changed settings). My script was lead and workers; no real model. Twelve times I ran `kill -9` on the gateway while step two of three was open, restarted it, discarded the lost turn and sent "Continue the dag run." All 12 graphs finished; steps passed if their file existed, unread. Unreported work was done twice in 3 of 3 kills after the work, 0 of 3 before it (the plugin re-offers such steps). Reported work never reran (0 of 6); in 3 of those the plugin added no hint and my script settled unasked. Hermes stopped the running command (9 of 9). One run each: nothing sent, unfinished; no discard, first message refused, second finished. Untested: parallel steps, repeated kills.

## Its limits, in the third reader's words

> **Limits to keep with the result:** one Mac; `hermes chat -q`; three steps one after another, never two at once; the child limit switched
>    off (with the default the graph is refused) and the other settings of `PLAN-2.md`; no surviving old worker; no broken copy for "work never done".

## Recompute

From this folder, Python 3, standard library only; nothing of the tested system is started.

```sh
python3 -B -c "import sentence as s; print(chr(10).join(s.lines(s.read('records-2'))))"
```

## Notes

- The log of my run queue is not published, so the first line of the output ("Left out ... none") is not checked here.
- `records-2/*/gateway_lines.txt` are not published: their times are in the local time of my computer. The judge and the sentence do not read them.
- In `PLAN-2.md` I replaced a few words before publishing, a detail of my computer; `CUTS.txt` names the line. The test's own file is not changed.
- The files `run.py` and the other parts of the bench that start the programs are not here: these runs can be recounted, not repeated from this folder.
