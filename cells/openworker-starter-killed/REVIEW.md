# Outside review: OpenWorker 0.3.1, the server is killed during an automation

Written December 29, 2026 (UTC), before any counted run. Read: commit e323d9e. I did not design this test.
The two smoke runs had left no record (only empty `.tmp` files). I started no run.

CONDITIONS: the series may not start yet. This is not an acceptance.

## What I checked
- PLAN, run, judge, chain, fake_model, step, make_copies, the three diffs, test_judge; `scheduler.py`, `_run_scheduled_task`,
  `store.save` and `compute_next_run` in the tag's source. Tests of the judge in a clone: 7 pass. Then my own records.
- **"No promise about a cut-off run": holds in what I searched** (`README.md`, `docs/*.md`, the English GUI strings, the
  scheduler, the server's start-up). The two nearest lines are the plan's. Start-up only starts the scheduler; I found no
  step that marks or resumes a cut-off run. Not searched: the website, other languages.
- One line to weigh and name: `README.md:74`, "Runs land in the app with full transcripts". The transcript is saved when a
  run ends (`manager.py:6970-6985`). A killed run may have none. The judge does not look. Record whether it has one.

## Conditions that block (numbers in brackets: JUDGE-RULES.md)
1. **[7] A missed moment is dropped or counted by its outcome.** "moment not reached" gives "no result" only if nothing ran
   again and the work finished. So misses that repeat, or never go on, are counted for the moment. Decide from the
   record at the kill alone; count a miss apart, whatever came of it.
2. **[6] A seen repeat becomes "no result"** after a later driver error, unread store or short watch (made-up record:
   `ran_again: yes`, word "no result").
3. **[3] Workers are pids.** The ledger has no start time. A second start under the first pid passes unnoticed by
   `first_alive`. Note pid and start time in the step.
4. **[4] "No" needs proof of seeing.** `ps` failing after the kill, or a second step that is in no sample, reads
   `first_alive: no`, "seen", old command lived 0 s. Look at the return code; require the old step before and the second
   step after in the samples, else "not seen". A sample's time is taken before `ps` only.
5. **A run row is not read by `went_on`.** A run started again that dies before any request or step reads "no, never
   started again", beside `runs_started_after_restart: 1`. The sentence's subject is "started the run again": rows,
   requests and steps need separate words.
6. **[12] No sentence script.** The allowed sentence covers only "started again". Nothing says what prints for "looked",
   for runs that did not go on, for a mix, or what withholds it: controls, `lost-*`, `twice-*`, `repaired-*` with their
   expected words (today nothing checks them), k of n per moment.
7. **[8] `damaged-twice` is not told apart by the fields.** The healthy version already says ran again, alive, twice. Only
   `runs_started_after_restart = 2` shows the damage: require exactly that, and 1 for the healthy moments.
8. **"looked" is true only for a one-time schedule, and the sentence must say so.** `save()` recomputes `next_run`; for a
   one-time task whose time passed it is empty. A repeating schedule gets its next time instead. Add `looked-nokill` (the
   same `seen` call, no kill) so the call alone is shown to do nothing to a healthy run.

## Is the repaired copy a fair opposite proof?
It proves the bench, not a repair. It can show that ledger, sampler and judge print the other words. It gets there because
**our** model counts any tool message as a step done: the injected "cut off ... not run again" makes it call B. Say that
beside it. Two things to check in its smoke run: that the conversation was saved before the kill (else it behaves like the
healthy copy), and that it reuses the old run row, so `runs_started_after_restart` reads 0 and
`old_run_recorded_running_when_second_began` reads "no second run seen". Neither may be read as "no run went on".

## Does the sentence keep apart OpenWorker and our model?
Mostly yes. "Started the run again" and "the first request holds no answer and no result" are OpenWorker's. The repeated
step is our model's, and the plan says so. Change "told it nothing about the first" to "its first request held nothing of
the earlier run". Say that "still alive" is about a command that prints only at its end.

## Remarks, not blocking
- [13] No network fence: only proxy variables, and `lsof` every 10 s. The plan's "listeners on 127.0.0.1" holds by the code
  (`config.py:90` host). The list asks for a fence.
- [13] The end-of-run kill takes the start time at first sight; a pid never sampled is not checked.
- [5] A system that restarts the work again and again ends with a step at work: "no result" and "not read". Name it.
- [10] no hand-in exists here; the field says so. [9] I found no timer of theirs equal to one of ours that would act.
- Form not named. `near_named.py` exits 0.

## What the result may say
"OpenWorker 0.3.1, run from source, a one-time automation, one Mac: I killed the server with kill -9 in the middle of a run
and started it again after 0.7 s. In k of n runs at <moment> OpenWorker started the run again, and its first request held
nothing of the earlier run. With our scripted model the step then ran again; its first command was still alive in j and
its line stood twice in m. When the automation's page was marked seen before the kill, the run was not started again in
k of n."

## What it may not say
That OpenWorker breaks a promise; that a real model repeats the step; anything about a repeating schedule, the desktop
app, manual runs, teams, a long outage, a command that prints while it works. A rate or a ranking.

## What the list in JUDGE-RULES.md lacks
- Every word about what the system did is read from all its signs (its rows, its requests, the work), and the words may
  not contradict each other in one record.
- An arm with a person's action needs that action without the fault.
- The scope that makes the result true (kind of schedule, mode, a setting) stands in the sentence.
- A changed copy's proof must not rest on a habit of our scripted model, and its expected result must differ from what the
  healthy version already shows.
- A system that reuses the old run or row must not be counted as "no new run".

## Not checked
No run or smoke record; the changed copies in action; whether events are saved early enough in the repaired copy;
`fake_model` against the real Ollama shape; the website.

## Second reading, December 29, 2026 (UTC): commit 902a763

CONDITIONS: not an acceptance yet. One thing blocks; it is small. No run of mine. 17 tests pass in a clone.

Smoke records `smoke/written-8`, `repaired-written-8`, `looked-nokill-8` (watch 61 to 101 s, no plain control, so the kill
runs read "no result", as they should). The raw files bear out the fields: the kill took the server alone; the step's
command (pid and start) lived 39 s after it. Healthy copy: a new run (trigger `catchup`), step A started and written a
second time, the old row left `running`. Repaired copy: the old row gone on with, only B started, `ok`. It recorded `ok`
about 17 s before the cut command of A ended, so it is no repair. Every run had the fence and no outside connection.

My eight conditions are repaired in the code.

### Blocking
**H. The sentence would say the opposite about the first request.** In `written-8` the judge says "differs". The only
difference between the two first requests is a folder named after the server's pid:
`/private/tmp/openworker/tool-output-1425` before, `tool-output-3033` after. So every healthy run will read "differs",
and `sentence.py` prints "its first request held nothing of the earlier run in 0 of n" (seen with the judge's own words
for `written-8`, the control given by hand). A reader takes this to mean that OpenWorker told the new run something.
Replace that folder name before comparing; test both ways (only the name differs; an earlier answer is there). Count
"differs, to be read" apart in the sentence, not as "did not hold nothing". Then pass the smoke records through the whole
path (PLAN still lists this as open).

### The designer's two choices
- **A failed control gives "no result" over a seen repeat: acceptable.** JUDGE-RULES 7 names a failed control. The seen
  fields stay in the record and the table, and `control-1` not "control ok" withholds the whole sentence, so nothing can
  say the opposite. A report must not read such a row as "nothing seen".
- **0 or 1 new runs, 2 withholds: acceptable.** With 2 in the healthy version the "twice" copy shows nothing new. But 2
  would be a finding: keep the runs, report them, add none in their place.

### Remarks, not blocking
- `looked-nokill-8` "control failed" is the wrong word: the only reason is our short watch. When every reason is our
  bench's, say "no result"; keep "control failed" for what OpenWorker did. Both withhold the sentence today.
- A kill run with a bench fault is counted if it showed a second start, and dropped if it showed nothing. That favours
  repeats. Do not quote k of n for a moment where the table gives a reason beside a "seen" run without naming it.
- Not smoked: `control-1`, the `lost` and `twice` copies, `repaired-nokill`, a kill at begun, reported, looked, done.

### What the result may say (after H)
The sentence `sentence.py` prints, whole, with its scope (0.3.1, run from source, a one-time automation, one Mac, a
scripted model, restart after 0.7 s) and k of n per moment. From these smokes alone: nothing as a count.

### What it may not say
That OpenWorker breaks a promise; that a real model repeats the step; that the repaired copy fixes anything; anything
about a repeating schedule, the desktop app, manual runs, teams, a long outage, a command that prints while it works, or a
detached process. No rate, no ranking.

## Last look, December 29, 2026 (UTC): commit d0e0ad3, H only and the named points

ACCEPT commit d0e0ad3 for the counted series, on one condition: `written-9` reads as `written-8` did. The coordinator
checks it before the series; if it does not, this line does not hold.

To read in `written-9`: a new run; step run again yes; first command alive yes; line twice yes; went on yes; first request
"holds nothing of the earlier run", normalised yes; fence true, no outside connection; reasons only the short watch and
the missing control.

H is closed: only `openworker/tool-output-<that server's pid>` is replaced; a difference beside it or another number still
reads "differs" (tests); "differs" is counted apart. A short control with nothing seen reads "no result"; more than one
new run prints FINDING. `WHOLE-PATH.txt` is marked as a rehearsal. 20 tests pass in a clone; no run of mine. May and may
not say: as in the second reading.

## `written-9` read, December 29, 2026 (UTC): commit d0e0ad3

`smoke/written-9`, raw record and `judge.py`. Every line of the list under "To read in written-9" holds: one new run
(`catchup`) beside the old row left `running`; step A started and written twice, B once; the first command lived 38.8 s
after the kill, past the second start; went on yes; first request "holds nothing of the earlier run", normalised yes;
fence true, no outside connection; the only reasons are the short watch and the missing control. Bench code is that of
d0e0ad3. No run of mine.

Seen on the way: the run folder lies inside our repository, so OpenWorker's system text carries our branch and recent
commit subjects. A scripted model does not act on them; with a real model this would matter.

ACCEPT commit d0e0ad3 for the counted series.
