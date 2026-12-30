**supported with changed wording** (the counts hold; the printed sentence leaves out that the step was run again)

Third reading, from the records of records/V1/, counted by my own script. I started no run and did not design, accept or run the test.

## Frozen files
- There is no `accepted-*` tag. I compared with tag `frozen-2026-12-29` (c0e3a74), the commit REVIEW.md accepts.
- run.py, lab.py, judge.py, agent.py, chain.py, container.py, PLAN.md, sentence.py: no change. Added since: REVIEW.md second reading, records, the set-aside attempt.
- Queue check: `15 runs with 'strong/multica-starter-killed' in the log, 0 not to be used`.
- Attempt 1 of handed-3: true. Its record shows "Docker does not answer" at server start: no server, daemon, worker, card or kill (PostgreSQL had started). That Docker was off since the crash is from WHY.txt, not from the record.
- The repeated handed-3: nothing different in kind from handed-1 and -2 (same events, same worker environment names, old worker gone at 0.7 s, new one at 1.2 s, 690 s).
- The V1 CLI is stamped v0.18.0 at the source tree's commit. The records themselves hold no version or binary hash.

## Counted from the records
| runs | kill landed at | runs of card A | step written / card set done | two workers alive | watched |
|---|---|---|---|---|---|
| control-1, damaged-nokill-1 | no kill | 1, completed | 1 / 1 | no | 690 s from first wait |
| early-1..3 | about 7 s into the wait, nothing written | 2: failed (runtime_recovery), completed | 1 / 1 | no, 3 of 3 | 690 s |
| written-1..3 | 3 s after the write | 2, same | **2** / 1 | no, 3 of 3 | 690 s |
| handed-1..3 | 3 s after "done" was answered | 2, same | **2** / **2** | no, 3 of 3 | 690 s |
| damaged early, written, handed | the same moments | 2, same | 2 / 1, 1, 2 | **yes, about 24 s** each | 690 s |

- All 12 kills landed: daemon and worker seen just before; daemon never seen after; old worker alive after it. Cards A and B "done" in 14 of 14.
- Longest timer PLAN says can act: 600 s + 30 s sweep. Longer ones (1800 to 10800 s) are named there as not covered.
- Old worker after the kill: last seen at 0.70-0.75 s, gone by 0.80-1.02 s. New worker from 1.09 s. Damaged copy: old worker lived 40-60 s.

## Differences from judge.py and the sentence
- Words are the same in 14 of 14.
- "Booked failed at 1.3 s" is when we first read the row. The system's own time is 0.94-0.97 s. In early-2, written-1 and handed-2 the samples cannot put "old worker gone" before that time: **doubtful** there, shown in the other 6.
- The sentence omits the second start: 9 of 9. In handed (3 of 3) the card was already done; our worker set it back to in_progress and did the step again. So "done by the end" says nothing about recovery there.
- Observed, not a promise counted: the detached child was gone too in 9 of 9 (alive at the end in the damaged runs, 3 of 3).

## Controls and damaged copies
- control-1 and damaged-nokill-1: expected "control ok", got it. Damaged early, written, handed: expected broken by a worker rule, got both worker rules in each. Nothing required is missing.
- The late hand-in was refused ("This task token was rejected") in damaged early and written. Not tried in any normal run.
- The damaged copy differs by more than the one line: its CLI was rebuilt without the version stamp (healthy: v0.18.0). damaged-nokill-1 being ok speaks against this mattering.
- No damaged copy exists for "late hand-in taken" or "more retries than the limit". For those two, "no rule broken" has no proof on the real system.

## The sentence I sign
Multica v0.18.0, one Mac, an assigned card, a scripted stand-in for Claude Code that goes on after its pipes close; server and database stayed up. I killed the daemon with kill -9 and started it again about 0.7 s later, in 9 runs: 3 before the worker wrote anything, 3 after it wrote a file, 3 after it had set the card done but before its run ended; each watched 690 s. The old worker was still alive after the kill in 9 of 9 and was gone before the new one was seen in 9 of 9. The system started the card's work a second time in 9 of 9, also in the 3 of 3 where the card was already done. Our worker does not look first, so it did the step again: it wrote the file twice in 6 of 9 and set the card done twice in 3 of 9. The card was done at the end in 9 of 9. No late hand-in was tried. A real model may act otherwise.

## What the test cannot show
- A real coding tool (it may exit with its pipes, resume its session, or see the card is done). A daemon left down longer. A killed server. A whole-tree kill. Linux, Windows.
- A second kill (the two-attempt limit). Autopilot or chat work. The timers longer than the watch. Any rate. That processes are always stopped before the server frees the run.

## Daemon log and the worker's duties
- `daemon_log_lines: []` means **not read**: the daemon's log went under its own home, which was deleted. PLAN.md saying the lines are copied is wrong. That the next daemon stopped the old worker rests on timing and the damaged copy.
- Rule 26 not met: PLAN.md lists no "must" of the guide. By the source (runtime_config_sections.go:1071-1110) our worker skips: read the card; read its comments ("mandatory"); post results as a comment ("mandatory"); set in_review, since "done stays human".
- Could it change the result? Not the stop of the old worker, and by reading retryEligible in task.go the retry does not look at card status or comments (not tested). The redone step could well differ: a worker that reads the card may stop.

## Other rules not met (none changes a count above)
- 3, 4: the record keeps pid without start time; a sample is timed only before `ps`.
- 5: no "still moving" word. 7: handed-3 was repeated under the same name, and the table shows 14 planned, 0 unusable; the judge's "no result" also covers more than a missed fault.
- 8, 22: records do not say "changed by us" or the queue cell (the queue log does); two rules lack a damaged copy (above).
- 9: watch shorter than the longest timers (they are explained as unable to act). 16: not every rule has made-up records.
- 17, 19: the second run of a finished step and the scope are not in the printed sentence.
- 18, doubtful: no run with a graceful daemon restart and no fault. 23: no SENDS/OFF lines (the queue exempts this older folder).
- 24: chain.py does not check working folders before its first start. 25: no plain statement of the worker's sign of life with its source line.
