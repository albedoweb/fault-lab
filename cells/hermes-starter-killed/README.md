# Hermes Agent 1.1.2 kanban: the gateway is killed while a card is in its step, and started again

[Plan of the counted runs](PLAN-COUNTED.md) · [first plan](PLAN.md) · [outside review](REVIEW.md) · [result of the third reader](RESULT-COUNTED.md) · [records](records-counted/)

`PLAN.md` and `REVIEW.md` also speak of older trials, which are not part of these 14 runs and not in this folder.

## The third reader's sentence

> Hermes Agent 1.1.2 kanban, one Mac, scripted worker without a model, dispatcher at 60 s: in 9 of 9 runs my script killed the gateway (`kill -9`) during one card's step, at three points, and restarted it within 0.7 s. Hermes' old processes for that card were last seen at most 8 s after the kill; its next run was claimed 11 to 72 s after it. I saw no processes of both runs alive together. All cards finished. The step started again each time, which its docs allow.
>
> To stand beside it: the docs say a worker ends with its gateway by default, so the end of the old worker is documented behaviour.
> `gateway.detached_workers` was off (default; the docs call it Linux only). The kill points are 5 s and 30 s into a 60 s hold, and
> 3 s after the file was written (hold 15 s before the file, 45 s after it). No old worker tried to hand in late.

## Its limits, in the third reader's words

> - 3 runs a moment are not a rate. One Mac, macOS. Linux and `detached_workers` are untested.
> - A scripted worker with no model, one profile, one card in its step. A real model may act otherwise.
> - A 60 s step equals the 60 s dispatcher interval; the 30 s kill point equals the 30 s crash grace.
> - Nothing about a late hand-in: none was tried.
> - Nothing about the board holding a card back for a living old worker: in the normal copy the old one was gone before every new claim.
> - Not "never two workers", and not "work is not done twice" (it was).
> - `kill -9` of the gateway's process group only, restart at once. A gateway that stays down, or a service manager's restart, is untested.
> - An overlap shorter than one sampling step (about 0.35 s in the kill runs) can be missed.
> - The older trials in this folder are not part of these numbers.

## Recompute

From this folder, Python 3, standard library only; nothing of the tested system is started.

```sh
python3 -B -c "import sentence as s; print(chr(10).join(s.lines(s.read('records-counted'))))"
```

## Notes

- The command prints the script's own lines. The third reader corrects two of its phrases. "Gone within 8.0 s": the old processes were last seen at most 8.0 s after the kill and gone by 8.3 s. "Every 0.25 to 0.5 s": measured, the gap between looks was at most 0.345 s in the 9 kill runs, 0.378 s in the damaged runs and 1.78 s in `control-2`, late in its watch.
- Hermes itself also started a gateway about 3 s after the kill; my script's was first and took every claim.
- The log of my run queue is not published, so the first line of the output ("Left out ... none") is not checked here.
- The files `run.py` and the other parts of the bench that start the programs are not here: these runs can be recounted, not repeated from this folder.
