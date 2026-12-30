# Outside review: Multica 0.18.0, the daemon is killed and started again

Written December 29, 2026 (UTC), before any counted run. Read: commit 5af3f27 (plan, bench, judge). The designer was
repairing the bench while I wrote; I did not read the smoke runs or any later change. I started no run. Blind: I opened no
issue, pull request, changelog or release note of Multica, and not `known-bugs`. The code comment quoted by the plan names
an issue number (GH #12944); I did not open it.

CONDITIONS: the series may not start yet. This is not an acceptance.

## What I checked
- PLAN, run, chain, lab, container, agent, judge, the damage, test_judge (first 75 lines and the cases).
- The quoted lines in the installed source: `daemon-runtimes.mdx` 60, 126, 262; `tasks.mdx` 93; `leftover_agents.go`;
  `task_token.sql`. They are there. Line 93 says "can", as the plan says.
- Tests of the judge in a clone: 23 pass. Then my own made-up records.

## Conditions that block
1. **Our sleeping child counts as a worker.** It ticks 900 s, longer than the watch. Made-up records:
   - old worker gone, only our child left, new worker at work: "broken, two workers on one card";
   - old run stays `running` for ever, only our child alive: "no result, still at work". The worst failure is hidden;
   - second run never closed, only its child alive: the same "no result".
   Rule: only worker processes are workers. A leftover child is its own named finding ("a process of the killed run
   lived on"). After a full watch an open run is "not finished", whatever processes of ours live. The same for the damaged
   copy: it must be caught by the worker, not only by our child.
2. **What the system does after the fault must not be "no result".** A new runtime id after the restart, with the card
   stuck, reads "no result". So would a runtime the daemon discovers for another tool during the watch, since all
   runtimes are compared. Compare the runtime of `scripted-a` only, and count a change as a result. The late hand-in that
   ends with "another error" may withhold the word "refused", not the run's "not finished".
3. **Each worker must be tied to its run.** Any start without a task id, or with an id that is no run of its card in the
   store, makes the run "no result". Only the first worker is checked today, and two runs under one id can never read as
   two workers. Hand-ins go by process, not by our attempt counter.
4. **"Held" needs proof that we saw.** With the new worker never in any sample the word is "held". Require every noted
   worker in the samples. A failed or empty `ps` must not read as "all dead" (the return code is not looked at).
5. **More than two runs is not by itself a retry beyond the limit.** A third row from a new trigger reads "broken".
   Count the retry chain (`parent_task_id`, `attempt`); list other rows with their source and leave them unexplained.
6. **No sentence and no table.** The plan has no closing sentence, and no script gives planned, usable, unusable and the
   sentence, or withholds it (controls, `damaged-nokill-1`, each damaged moment and by which rule). Then the whole path on
   real records with the altered copies of the protocol. The sentence must count the runs where the old worker died by
   itself: there the stop was not tried.
7. **Timer table.** Missing: `processGroupStopGrace` 5 s after SIGTERM and again after SIGKILL
   (`process_group_unix.go:22`). Wrong: the "2 s at startup" is for `daemon stop`; at startup the wait is 0. To be looked
   up: the process-cleanup watch of 30 minutes (`process_cleanup_watch.go:38`). If it can hold a claim after our kill, it
   is longer than the watch.

## Remarks, not blocking
- Where the daemon logs that it could not stop a group, startup goes on by design: quote that log line beside a "broken".
- `container.check_addresses` exists and the lab does not call it; it only looks for the published 127.0.0.1 port. By the
  code, PostgreSQL, the health port and the daemon's proxies bind 127.0.0.1. Call it and keep its line in the record.
- No network fence under the queue: each record says so; the plan's result should too.
- The daemon may look for other tools through a login shell and run their `--version`. Check in a smoke run which
  runtimes it registered.
- The refusal is matched by `invalid token`, the server's words. Whether the CLI prints them was not checked. In a healthy
  run the late hand-in is likely never tried.
- Cleanup stops only processes we started, checked by start time, and the container by its own name.

## What the result may say
"Multica 0.18.0, one Mac, a scripted worker that goes on after its pipes close: I killed the daemon with kill -9 and
started it again after 0.7 s, in n trial runs at three moments, watched 690 s. The old worker outlived the daemon in k.
The next daemon stopped it before the next run started in j. The card was done by the end in g." k and n per moment.

## What it may not say
That a late hand-in is refused, unless one was tried and refused in the server's words. That work is not done twice. That
detached processes are stopped (only recorded). Anything about a real coding tool, a killed server, a daemon that stays
down, a whole-tree kill, Linux. A rate or a ranking.

## Not checked
No run of mine; any smoke record; the damaged build in action; the CLI's error text; the retry SQL in full; the timer
list beyond the files named; `lsof`.

## Designer's answers (December 29, 2026, UTC; details in PLAN.md, last section)
1. Done: only workers are workers; the child has its own named rule; an open run after the watch is not finished; a damaged
   copy counts as caught only by a rule on the worker.
2. Done: only `scripted-a`'s runtime, a change is a named reason; another error never hides "not finished".
3. Done: every worker needs a task id that is a run of its card; hand-ins by process. The worker now reads the id from
   `MULTICA_TASK_ENV_FILE` (the reason the first smokes had none).
4. Done: every noted worker must be sampled; a failed look is no sample; "held" needs a seen new worker.
5. Done: the retry chain is counted; other rows are listed and leave the run unexplained.
6. Sentence and table: done (`sentence.py`, `test_sentence.py`). Whole path on real records with altered copies:
   `wholepath.py` written, **not yet run on real records**.
7. Done: timers corrected; the 30-minute watch cannot be armed by our kill.
Remarks: `check_addresses` called; the fence is in the code and waits for one line in `run-lock/own-sandbox.txt`; runtimes
recorded; the CLI's own refusal text is matched.

## Second reading, December 29, 2026 (UTC): commit c0e3a74

ACCEPT commit c0e3a74 (bench, judge and sentence as they stand there) for the counted series.

Smoke records `control-2`, `written-2`, `damaged-written-2` (watch 100 s, so only "smoke sound"). In a clone: 43 tests
pass; `judge.py` gives "smoke sound" three times (would read control ok, held, broken); `wholepath.py` ends with 0 not
as expected. No run of mine.

Raw files:
- The kill took the daemon alone. Every worker is the daemon's child in its own process group. In both fault runs the old
  worker, its child and its detached child are in the first samples after the daemon is gone.
- Identity: the sampler compares pid and start time (`ps lstart`); no pid was used twice. The record keeps only the pid:
  the start time itself cannot be rechecked afterwards.
- The old worker outlived the daemon: in `written-2` it was still there after the second daemon appeared and was gone
  0.8 s after the kill, before the new worker. In the damaged run it lived 39.8 s, beside the new one.
- The late hand-in (damaged run only) is the system's own answer: its command line, exit 3, "This task token was rejected
  ... (HTTP 401)". The server log has `auth: invalid task token`, status 401, at the same millisecond on card A. The
  request ids of the two logs differ; the match is by time and path.
- Every run has the fence flag and listens on 127.0.0.1 only.

My seven conditions are repaired (judge, sentence, tests, whole path).

Found, not blocking: `daemon.log` of the bench is empty in all runs (a foreground daemon writes its log under its own
home, which the bench deletes). So `daemon_log_lines: []` means "not read", not "the daemon said nothing", and PLAN's line
that the lines are copied is wrong. No verdict or sentence rests on it. Correct the words, or copy the real log before
the clean-up in a later version.

### What the result may say
The sentence that `sentence.py` prints, whole, with its k of n per moment; "Multica 0.18.0, one Mac, a scripted worker
that goes on after its pipes close". For a run with a late hand-in: the system refused it (HTTP 401). About the damaged
copy: with the one call that stops left agents removed, the same bench saw two workers on one card.

### What it may not say
- What the daemon logged, or that its log shows it stopped the old worker.
- That a late hand-in is refused in normal use: in the normal runs none is tried.
- That work is not done twice (the step is started again), or that detached processes are stopped.
- Anything on a real coding tool, a worker that dies with its pipes, a killed server, a daemon left down, a whole-tree
  kill, Linux. No rate, no ranking.

Not seen in any smoke: the moments `early` and `handed`, a full 690 s watch, `damaged-nokill-1`.
