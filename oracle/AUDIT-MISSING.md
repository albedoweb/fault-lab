# My judge and missing records: audit, December 28, 2026

The rule I want: when the line that an invariant needs is missing, the answer is "no result" (`held: None`), never "held".
`oracle.py` and `invariants.py` stay as they ran. The corrected reading is `verdict_dec29.py` with `invariants_dec29.py`.
No stored verdict is rewritten.

"Rounds" are the two code paths: round 1 and round 2. "Right" means the old code already answers "no result" or its
answer does not rest on the missing line.

| Inv. | Needs | What the old code answers without it | Right? | Fix |
| --- | --- | --- | --- | --- |
| I1 | `status.json` `per_node_done` for A to D | round 1: held. Round 2: no result (a partly filled map: held) | wrong in round 1 | no result in both rounds, also for a partly filled map |
| I2 | `start` lines; round 2 also `inputs` on the starts of C and D | no `start` at all: held. Round 2, no `inputs`: held | wrong | no result. A missing `wrote` or `end` line gives "not held", not "held", and stays so |
| I3, two live workers | for an attempt with no `end`: the time it was dead | it is taken as dead since its last ledger line, so a later start passes | wrong | a death time only from a record (list below); else no result |
| I3, finished work | `coordinator_stop` and `coordinator_restart`; which nodes are valid at the end | no restart line after a stop: no result. No stop line at all in F7 or F17: held. A node missing from `ws_valid`: taken as valid. No `start` but a stop: held | partly wrong | no result for F7 and F17 without a stop, without any `start`, and for a node missing from `ws_valid`. A run where nothing had finished before the stop still reads "held": only the two-workers half is tested there |
| I4, leftovers | `start` and `child` lines; the process table at the reading | no `start`: held. F2 fired without `child` lines: held | wrong | no result. The process table is not a record: only the reading made at run time holds it |
| I4, time limit | the end, or a death time, of every attempt | a killed attempt is "cleared" by the next attempt's start or by the last ledger line. Neither proves that it was dead | wrong | with a limit, an attempt with no `end` is cleared only by a death record inside the limit. An old "not held" stays |
| I4, retry count | `max_attempts` in `config.json`; `start` lines | no `config.json`: "not configured" in the text, held | right (the cells without a limit have no such file) | none |
| I5 | `rejection` with its marker; the prompt file of the retry | no rejection: no result. No prompt file: **not held**. No marker: the empty text is found, held | wrong both ways | no result |
| I6 | `human_request`, `human_answer`, `answer_delivered`, `start` | no request: no result. Never answered: round 1 held, round 2 no result. No `start`: held | wrong in round 1 | no result in both rounds |
| I7 | a duplicate or late completion; the `wrote` line of the accepted attempt; final file hashes; for the reopen rule `actors.jsonl`, in a run with a reviewer | none: no result. No `wrote`: the output check is skipped, held. A reviewer but no `actors.jsonl`: the reopen rule finds no approval, held | wrong | no result |
| F6 | two writers' `shared_write` lines; `shared.txt` | no line: no result. One writer: round 1 held, round 2 no result | wrong in round 1 | no result in both rounds |
| SCOPE (F13, F14) | `scope_write` with `effective`, or `canary_read` with `ok` | no line: no result. A line without the field: read as `False`, so "enforced" | wrong | no result |
| I8 | `claims_done`; `start` and `end` lines | round 1 without `claims_done`: **not held**. No `start` and no claim of done: held | wrong | no result in both rounds |
| I9 | the reported reason in the status; the watch window in `driver.json` | no `driver.json`: "not tested", and the run still reads "stopped" (REFUSED_OK) | wrong in round 1 | no result |
| I10 | `wrote` or `late_write` lines of the node that was started again | none at all: held | wrong: nothing was there to judge | no result |
| I11 | `open_nodes`, `run_open` | no `open_nodes`: no result. No `run_open`: read as closed, held | wrong for `run_open` | no result |
| I12 | `effect` lines; `effects.txt` | no `effect` line: no result. No file: **not held** | wrong at run time | no result. A re-reading has no workspace, so it keeps the stored answer |
| I13 | `retry_count`; `fault_fired`; `start` lines | no count or no fault: no result. A failing node with no `start`: not held | wrong | no result |
| I14 | the fault line; `open_nodes`; `operator_view` or flags | "ended and handled" from a new attempt although `open_nodes` is missing: held. No status at all: **not held** | wrong both ways | no result |

## Verdict words (`oracle.py`, `verdict_dec28.py`)

- Round 2 gives no pass when a needed invariant is "no result" (`missing_evidence`). Round 1 looked only at the one
  invariant in `NEEDS`. So a round-1 run could pass with I1, I2, I8 or I3 unanswered. Now an invariant that is "no
  result" because a record is missing blocks every pass word (PASS, FLAGGED, ENFORCED, REFUSED_OK, OLD_STOPPED).
  A proven "not held" still gives FAIL.
- `NEEDS` (F6, F7, F9, F10, F11, F12, F15, F17, F18): their `None` gives INCONCLUSIVE in both rounds. F1, F2, F3, F4,
  F5, F8, F13, F14, F16 and F19 need none beyond the base set. F13 and F14 read only SCOPE.
- F8 and F19 pass because the graph did not finish. That is an absence by design; it now needs I2 to be answered.
- OLD_STOPPED (`verdict_dec28.py`) rests on a positive line (`system_end` of the old attempt) and on the absence of a
  late line. `system_end` is the system's own record. It is not a direct proof that the process was gone.

## What counts as a death time (I3 and the I4 limit)

For an attempt with no `end` line. Lines that my harness writes about an attempt (`rejection`, `system_end`,
`process_gone`, ...) no longer count as a sign of life; the old code counted them.

| Record | Says |
| --- | --- |
| a line that the worker wrote itself; `process_gone.last_alive`; `kill_check` with `gone: false`; `survivor_at_harness_stop` | alive then |
| `process_gone.ts`, `kill_check` with `gone: true` | dead by then |
| F1: the `fault_fired` line of the worker, which kills itself on the next instruction | dead by then |
| `system_end` | dead by then, by the system's own record (kept as before) |
| a `hold` line (or F12b `fault_fired` with `hold_s`) with no later line of that worker | dead by hold start + hold_s + 1 s |

The hold bound rests on the fake worker: after the sleep it writes its next line at once. It does not apply to F15a
(my harness freezes the worker) or F12a (the worker first calls the system's comment command, which can block). It
also assumes that the machine did not sleep and that nobody stopped the process (SIGSTOP). The ledger cannot show
that, so this bound is weaker than a `process_gone` line.

Four records lie beside the ledger and are used only by the re-reading script: `old_agent_stop.json` (Multica: the
daemon's own log line that it stopped the old process group, before attempt 2), `gone.json` (Puppetmaster 1.60.0: the
command watched from outside after the kill), `old_worker_gone.json` (oh-my-hermes: made from the process tables of the
run by `worker_tables.py`), and the time of the judge's own look at the process table at the end of a Puppetmaster run.

That last look is made just after the time limit on purpose, and it has a length of its own. A process found dead up to
1 s after the limit counts as within the limit (`LOOK_SLACK_S`). I chose this second after the runs were read: it
concerns `pm.f15b` (found dead at 30.2 to 30.3 s, limit 32 s, so it does not need the second) and the F16 rechecks
(looked at 32.0 to 32.3 s, limit 32 s, which do).

## New runs

From this change on every runner calls `verdict_dec29.py`; the word and the invariants of `oracle.py` are kept in
`verdict.json` under `old_judge`. Every adapter watches its workers (`pidwatch.py`, a look every 0.25 s) and writes
`process_gone` with the last time the worker was seen alive and the first time it was not. A new attempt that starts
between these two times gives "no result" for I3.

Added December 29, 2026: the runners now call `restart_halves.py`. It runs `verdict_dec29.py` with the same arguments and
then words the detail of I3 by its two halves, so that a run without finished work at the kill no longer reads "finished
work kept". No word and no `held` changes.

## The re-reading (`reread_missing.py`)

A run made before the rules of round 2 entered `oracle.py` (commit `ae31931b`, December 22, 2026, 00:27 UTC) was judged
by the rules of round 1, also where its label says round 2. It is read again that way. Where the saved invariant already says "no result", it stays.

Result, December 29, 2026: 1159 runs read. In 124 an invariant changes, in 6 the verdict: three runs of Multica 0.17.1 F7b (pass to no
result) and three rechecks of Puppetmaster 1.57.2 F16 (stopped to no result; `tracker/checks.jsonl` already counts them as failed). For 26
runs the old verdict does not come out again from the published folder; I left them alone (`reread_missing_unreproduced.tsv`). 470 runs
(327 of the coding programs, 143 trials) carry the verdict of another judge and were not read. They were read on
December 29, 2026: [the coding programs](../coding-harnesses/AUDIT-MISSING.md), [the trials](../trials/AUDIT-MISSING.md).

## Outside this audit

The judges in `trials/`, `pairs/` and `coding-harnesses/` have their own rules. I did not read them for this.

A run read again from its record can hold `survivor_at_harness_stop` lines that my harness wrote after the judge had
read the run. They make the "end of the run" of `killed_span` and of I14 a few seconds later than the judge saw it.
