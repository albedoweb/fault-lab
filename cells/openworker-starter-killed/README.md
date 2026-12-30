# OpenWorker 0.3.1: the server is killed during a scheduled automation and started again

[Plan](PLAN.md) · [outside review](REVIEW.md) · [result of the third reader](RESULT.md) · [records](records/)

## The third reader's sentence

> **The printed counts match the records; its scope and its "marked seen" line are too thin. Use the sentence below.**
>
> On OpenWorker 0.3.1 run from source (one Mac, a scripted model, a one-time automation, its command allowed unasked),
> I killed the server with kill -9 and started it again 0.7 s later. It started the unfinished run anew in 9 of 9; our
> script then did the first step twice, in 6 of them while the first command was still alive. When the call the app sends
> on opening the automation's page had been made during the run, nothing started again, 3 of 3, and the work stayed
> unfinished.

## Its limits, in the third reader's words

> That OpenWorker breaks a promise. That a real model repeats a step. That opening the page in the desktop app loses work:
> the app was not run. Anything about a repeating schedule, a manual run, a chat, a team, a sandbox, a command that asks
> for approval, a long outage, or another version. No rate, no ranking, no "harmless".

## Recompute

From this folder, Python 3, standard library only; nothing of the tested system is started.

```sh
python3 -B sentence.py records
```

## Notes

- The command prints the table of all runs and the script's own sentence. The third reader found its scope and its "marked seen" line too thin and wrote the sentence above instead.
- "Marked seen" in the result: our script made this call, the one the app sends on opening the automation's page. The app was not run.
- This case was known before us: [#1003](https://github.com/andrewyng/openworker/pull/1003) (rudycelekli, December 7) and
  [#1099](https://github.com/andrewyng/openworker/pull/1099) (pj991207, December 26), both open on December 30, name its cause: the call clears the due time.
  By reading it is the same cause; we did not test their changes. See `NEAR-SEEN.md`.
- `repaired.diff` is my own change to OpenWorker, used in four of the runs. It is not a repair, as the result says.
- The system text in the records is OpenWorker's. It names the macOS version of my computer and the files and commits of this test's own repository.
- The files `run.py` and the other parts of the bench that start the programs are not here: these runs can be recounted, not repeated from this folder.
