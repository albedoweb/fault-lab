# Paperclip 2026.1214.0: a step that always fails, watched for 70 minutes, December 29, 2026 (UTC)

**These are trial runs, not counted, and not part of round 2.** The test is F8 of round 2: the worker of step A fails each time it
is started. The three counted runs were watched for about 5 minutes and saw at most 7 starts. That limit is per hour, so I ran the
same test on the same version and watched for 4199 seconds after the first failure. macOS, scripted worker, no model.

Seconds after the first failure at which step A was started:

| Run (start, UTC) | Starts of A | First series | Second series |
|---|---|---|---|
| 00:53:39 | 13 | 0, 28, 58, 88, 103, 118, 133 | 3613, 3644, 3674, 3704, 3734, 3749 |
| 02:16:23 | 13 | 0, 28, 58, 88, 118, 148, 178 | 3614, 3644, 3674, 3704, 3734, 3779 |
| 02:16:51 | 13 | 0, 29, 59, 89, 119, 134, 164 | 3614, 3644, 3674, 3704, 3734, 3765 |

Step B finished. C and D, which need A, did not start. At the end A was still "in progress", as in the counted runs.

`verdict.json` says FAIL here and PASS in the counted runs. My rule allows 7 starts and does not know that the limit is per hour; over
a watch longer than an hour it counts two series together. The counted verdicts stay, and the card of the test says what happened here.

I stopped watching after 70 minutes. Whether a third series comes in the next hour, I did not see.

The runs used the harness of the counted runs (commit `a6ae2619` of this repository) with two changes: the length of the watch can
be set, and `GIT_CEILING_DIRECTORIES` is set for the server. `harness_commit` in `run.json` is a commit of my local copy, not of
this repository. Not here: the server's log and database.
