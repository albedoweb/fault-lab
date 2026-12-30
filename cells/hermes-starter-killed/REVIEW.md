# Second follow-up, December 29, 2026 (UTC): `odd-2` read, condition 5

ACCEPT for the test and its records as trial runs, given **after** the runs: the plan and the bench were read by an outsider only when the first 14 runs existed.

Everything below this part is older and unchanged. No run was made for it. I read the raw record of `odd-2` and the list of processes by pid and start time:
- **The kill landed and was seen.** The last sample before the kill (0.08 s) has the old gateway; the next one, 0.001 s after it, and all
  later ones do not. The new gateway, another pid and start time, is seen at 0.7 s. The sampler race did not hit this run.
- **The moment is right.** B's step began its 47 s hold 23.1 s before the kill. Its file was not written and nothing was handed in.
- **The old processes were gone first.** Last seen after the kill: step 0.1 s, interpreter 1.0 s, submitter 8.1 s. The next claim came at
  12 s, its first process was seen at 12.3 s. No sample holds processes of both runs of B.
- B's step ran again and its hand-in was taken at 18.9 s. All four cards are done. Watched 962 s, longest sampler gap 0.54 s.

**Condition 5 is met, so all six are met.** The odd hold is one held run of the normal copy and one broken run of the damaged copy.
`odd-1` stays "no result" and stays listed. No old worker tried to hand in late in `odd-2` either: rule 3 is still not part of the result.

**First sentence of RESULT.md:** it still counts 9 runs, and the records of those 9 hold what it says (old worker's exit code 1, then a new claim).
Two words would make it exact: "my 9 **planned** runs", since `odd-1` and `odd-2` are kill runs too, and no second worker "**at the same time**",
since a new worker did take the card.

**The sentence I allowed before is out of date** and is not covered by this acceptance: with `odd-2`, "9 of 9 trial runs that gave a result" is a
wrong count, and "one more run" is now two. RESULT.md still quotes it under "What may be said". Use this one instead:

"Hermes kanban 1.1.2, one Mac, scripted worker: in all 9 planned trial runs where I killed the gateway with `kill -9` while one card was in its
step and started it again within a second, I saw no processes of two runs of that card alive together. The old processes were gone within 9 s,
before the next run was claimed (about 12 s at the earliest), and the step then ran again, also when its file was already written. Of two runs
added later with another hold time, one showed the same (`odd-2`) and one gave no result, because of a race in my sampler (`odd-1`)."

What stays outside is unchanged (list in the part below).

---

# Follow-up, December 29, 2026 (UTC): the repairs (025f6b8) and three extra runs

CONDITIONS: five of the six are met; condition 5 is open until `odd-2` is read. The sentence below may be used now, as trial runs.

The first review is kept unchanged under this part. I read the records of the three extra runs myself (samples, process list,
ledger, board) and the logs of `damaged-odd-1`. I did not design the test and changed nothing but this file.

## The three runs
| run | word | what I saw |
|---|---|---|
| `damaged-nokill-1` | held | Damaged copy, no kill. B started once, held 60 s, its hand-in was taken, all four cards done, one run for each step. So "broken" needs the kill; the damage alone does not give it. |
| `odd-1` | **no result** | Normal copy, 47 s hold, kill 23 s into it. The judge finds no old gateway in the last sample before the kill (next section). |
| `damaged-odd-1` | broken (rule 2) | New run claimed at 13 s, its process seen at 13.8 s; the old step lived until 23.6 s and the old interpreter until 25.3 s. The old worker wrote its file at 23.9 s, 3.4 s **after** the new worker had handed in. |

`odd-1` otherwise looks like the other normal runs (old interpreter last seen at 1.0 s, new claim at 12 s, all cards done, no two
runs of B together). It still does not count as held. It is listed by name with its reason, and `odd-2` does not replace it.

## The sampler race
I see the same as the designer. The samples 0.41 s and 0.08 s before the kill contain the old gateway; the one stamped 0.0003 s
before it does not. `sample()` sets its time first and calls `ps` after it, so this list was taken after the kill.
- **This bench:** the race can only remove the old gateway (or B's step) from the last sample before the kill. That gives a false
  "no result". It cannot give "held", because it only adds a reason against it. It cannot give "broken": rules 1 and 2 compare
  processes inside one sample, rule 3 reads the board and the ledger. The printed times can be wrong by one `ps` call and one sampling step.
- **The other records:** in all 14 other kill records (13 old ones and `damaged-odd-1`) the last sample before the kill is 0.065 to 0.091 s old and contains the old
  gateway. None was hit. No word changes.
- **The late-worker bench:** the same stamp is used there. A sample stamped just before the wake may show the old worker already
  running; the judge then says "pause did not hold". With made-up records: a held run becomes "no result", and a run with an
  unfinished card **also** becomes "no result". A wrong "held" or "broken" is not possible this way. The second case matters,
  because it could hide a lost card. It is unlikely: the wake sends its signals only after a `ps` call of its own.
- **No repair is needed before the counted late-worker runs go on.** `run.py` and the judge stay frozen. Reading rule 3, for that series:
  when "pause did not hold" rests only on samples within 1 s before the wake, say so, keep "no result" and list the run by name. If
  a card is not done in such a run, report that card with this reason; a repeat never replaces it.

## My six conditions
1. Promise quoted: **met**.
2. Sender of each hand-in, and "late hand-in tried": **met** in `judge2.py`. The answer is "no" in every run, so rule 3 is not part of the result.
3. Times of the old processes and the gap: **met**.
4. Own words for an unfinished card and for a lone submitter: **met** (the general rule of 025f6b8).
5. A hold that is no multiple of 60 s: **half met**. The damaged copy was caught with it. The normal copy has no result yet.
6. Three changes in the plan, and a damaged run without a kill: **met**.

**I was partly wrong in 2.6 and condition 5.** I expected that another hold time could let a late hand-in happen. It did not, and the
60 s timer was not the reason this time. In `damaged-odd-1` the step ended normally, but the old worker could not save its session
(`stale_epoch`, a new gateway had taken over) and stopped before it asked the model again. The log has no "session turn lease lost",
which the three earlier damaged runs have. So one more protection of Hermes was still in the damaged copy. `odd-2` will most
likely not test rule 3 either; it only completes the normal side. RESULT.md must be corrected in two places: the missing late
hand-in is not only "a property of my bench", and the damaged copy now has a run without a kill.

## What the result may say
"Hermes kanban 1.1.2, one Mac, scripted worker: in 9 of 9 trial runs that gave a result, where I killed the gateway with `kill -9` while
one card was in its step and started it again within a second, I saw no processes of two runs of that card alive together. The old
processes were gone within 9 s, before the next run was claimed (about 12 s at the earliest), and the step then ran again, also when
its file was already written. One more run (`odd-1`) gave no result, because of a race in my sampler."

It may add: "A copy with three protections taken out by me was caught in 4 of 4 kill runs that ran to the end, and read 'held' in one run
without a kill." Named beside it: `damaged-written`, no result, a first copy with two changes, stopped early.

## What stays outside
- Whether a late hand-in is refused after a gateway kill: no old worker tried, in any run.
- Whether the dispatcher holds a card back while an old worker lives: in the normal copy the old worker was always gone first.
- "Never two workers", "work is not done twice" (the step ran again in every kill run), and any rate.
- Whether files are protected: in the damaged copy an old worker wrote its file after the new hand-in, and I did not test this in the normal copy.
- A gateway that stays down longer, other machines, a real model.

---

This review was made afterwards, on December 28, 2026 (UTC December 29), when the 14 runs already existed.
It judges the plan and the bench, as they would have been judged before the runs. No run was made for it.

CONDITIONS: the bench may be used, but not as it stands; six conditions are open (below).

## What I knew before I formed the opinion
I read PLAN.md, run.py, chain.py, judge.py, test_judge.py, make_installs.py, both damage diffs and the Hermes source first.
I wrote parts 1 to 3 before I opened RESULT.md, READING-INDEPENDENT.md, NOTES.md or records/. I was not fully blind: the
commit titles say "no second worker in 9 kill runs", "damaged copy caught 3 of 3", "no late hand-in was tried", and another
plan had told me that a 60 s hold met a 60 s refresh of the turn lease.

## 1. What is good
- The kill is real and seen from outside: the old gateway's pid and start time before the kill, none after, a new one later.
- The moment is proven by the worker's own ledger and the board, not by a delay alone.
- The workers are not in the process group we kill (Hermes starts them as leaders of their own sessions), so our kill does
  not end them itself. The damaged copy is the needed proof of that.
- The watch (960 s) is longer than the claim time (900 s). The longer timers act only on a running card, and the rule asks
  for every card done and no process left.
- Two steps of one card are matched by the card's name, so an orphan step without its interpreter is still counted.

## 2. Reasons to refuse it as it stands
1. **No promise is quoted.** The plan lists timers only. The promise exists, in `kanban.md:1429-1438`: while the interpreter
   bound to the attempt may still run, the card "keeps its run and claim"; when it is dead, the card goes back, "which can
   re-execute effects the lost attempt already had". Rule 2 is wider than that promise: it also counts the submitter.
2. **Rule 3 (late report) can be blind, and "held" does not say whether it was tested.** Hermes books a hand-in under the
   card's current run (`request_review`, `hermes_cli/kanban_db.py`), not under the run of the sender. The judge looks for the
   old run's number, so it misses an old hand-in that lands while the new run is current. My made-up record of this gives
   "held". Rule 2 would normally catch the two live workers, but rule 3 itself does not work here. Also, nothing asks
   whether an old worker tried to hand in at all.
3. **"Held" does not need the old worker to outlive the kill.** My made-up record in which it dies in the same second gives
   "held". The time between the last old process and the first new one must be in the output. Without it nobody can see
   if the dispatcher waited for the old worker or was only slower than its end.
4. **A lost card becomes "no result".** A card that is never done is the very failure this cell asks about ("is the job
   lost"), but the rule throws such a run away as unusable. It must be its own word and be shown in the result.
5. **"Broken" can come from a process that does no work.** An old submitter beside the new run gives "broken" by rule 2
   (my made-up record). The submitter only waits for the gateway. This must be a separate word.
6. **Our times equal timers of the system.** B holds 60 s in every kill moment (15 + 45 in "written"). The dispatcher
   interval is 60 s and the turn lease is refreshed every 60 s (`agent/turn_facade_lease.py`). So the end of the work meets
   both. A late hand-in, or its absence, cannot be read from such runs.
7. **The damaged copy is not the one in the plan, and has no control.** PLAN.md names two changes; `damaged.diff` has three
   (the watch on the submitter was added after the first copy was not caught). The change is open in a separate diff, but
   the plan was not corrected. No run shows the damaged copy without the kill, so "broken" is not separated from the damage.

Smaller: the gateway comes back after about half a second, so nothing is said about a long outage. The chain stops below
88 GB of free disk and then only prints "NOT RUN": a missing run is easy to overlook.

## 3. Conditions
1. Quote the promise above in the plan, and say that a repeat after a crash is documented.
2. Record the sender of each hand-in (an attempt number in the summary) and judge rule 3 by it; add "late hand-in tried:
   yes or no" to each run. Where it is "no", rule 3 is not part of the result.
3. Print for each run how long the old interpreter and step lived after the kill, and the gap to the first new process.
4. Give "card not done at the end" its own word and count it in the result. Give "only the submitter" its own word.
5. Hold B for a time that is no multiple of 60 s, longer than the kill, restart and first dispatcher pass together.
6. Correct the plan to three changes and add one run of the damaged copy without a kill.

Conditions 1 and 3, and the first half of 4, can be met from the existing records without a new run. Conditions 2, 5 and 6 need new runs
only if somebody wants a statement about late hand-ins, or a counted result.

## 4. Added after I opened RESULT.md, READING-INDEPENDENT.md and NOTES.md (no raw record was re-read by me)
- They already say most of this: three changes and not two, no control of the damaged copy, no late hand-in in any run,
  the 60 s equality, the times of each old process, and that the dispatcher was never asked to wait for a living worker.
  Condition 3 is therefore met for the text of the result. The others stay open in the plan and the judge.
- Not said there: rule 3 looks at the wrong run number (2.2); a lost card would be "no result" (2.4); a lone submitter would be
  "broken" (2.5). None of the three changes a word already given: all cards were done, the submitters were gone by 8.9 s, before
  the next claim, and no late hand-in was on the board.
- The 14 runs stay trials. With the conditions open, they are not counted runs.

**The sentence these trials may carry:** "Hermes kanban 1.1.2, one Mac, scripted worker: in 9 of 9 trial runs where I killed the gateway
with `kill -9` while one card was in its step and started it again within a second, I saw no processes of two runs of that card
alive together. The old processes were gone within 9 s, before the next run was claimed (about 12 s at the earliest), and the step
then ran again, also when its file was already written."

**What they may not carry:** that Hermes never has two workers on one card; that the dispatcher holds a card back while an old
worker lives (it was never asked to); that a late hand-in is refused (none was tried); that work is not done twice (it was);
anything about a gateway that stays down longer.

---

# Outside review of the counted repeat, December 29, 2026 (commit 0bac22b)

I did not design the test. I read the plan, the code, the installed v1.1.2 (read only) and the two trials. I started no tested program
and no run. `test_judge.py` (11 tests) and `test_gate.py` (8 tests) pass. I changed only this file.

**Verdict: refused, for the sentence only.** The runs, the judge, the damaged copy and the gate look right. All three blocks are in
`sentence.py` (and its test), so no new trial run is needed to mend them.

## Blocking
1. **The restart clause does not follow from the records** (`sentence.py:20`, `:49`, `:101`). It prints "started the gateway again by
   hand within 12.0 s". A script started it, about 0.6 s after the kill (`restart_t - kill_t`: 0.61 in `written-9`, 0.64-0.66 in three old
   runs). The 12 s is `restarted_t`, when the new dispatcher had announced itself. Beside it stands "the next run was claimed after 11 s
   at the earliest" (whole board seconds), so a reader sees a claim before the restart. I ran `lines()` on rows made from `written-9` to
   see the text. `test_sentence.py:17` uses a made-up 0.8 s. Say who started it and when, and if wanted when the dispatcher was back.
2. **The plan's own limit is not in the sentence** (`sentence.py:19-20`). The plan says every claim holds "for these holds (60 s; written
   15+45 s) and kill points only" (5 s and 30 s into the hold, 3 s after the file). The printed scope has neither (JUDGE-RULES 9, 19).
3. **A break by rule 3 or by two steps of one run gets words it does not show** (`sentence.py:103-104`). Every "broken" normal run goes
   into "I saw processes of two runs of one card alive together". Rule 3 alone (a late hand-in taken) shows no two processes, and rule 1
   (`judge.py`) does not ask whether the two steps belong to different runs. Make the closing words follow the rule that fired (rule 12).

## Promise, word for word
`features/kanban.md:1429-1438` is quoted correctly. A second line is not quoted and bears on this test,
`apps/docs/content/en/user-guide/configuration.mdx:1440-1441`: "Kanban sessions always run this way. By default a worker ends with its
gateway: a restart or crash in the middle of a turn ends the turn." `gateway.detached_workers` (default false, "Linux only", ignored on
macOS) changes this. Both belong in the plan and, as scope, beside the result. `features/kanban.md:1048` also says "a restart interrupts
every in-flight worker".

## The damaged copy, traced (rule 30; the plan has no such trace)
`installs/DAMAGED-BY-US-1.1.2/src` differs from the clean source in three files, and its diff equals `damaged.diff`.
- `agent/managed_worker.py:333`: on macOS the channel has no `await_owner`, so the gateway's death ends the read loop; the damaged copy
  returns before `stop()` and `_die_with_owner()` (10 s grace, `:236`). The old interpreter and step go on.
- `gateway/session_kanban.py:228`: the interpreter no longer ends when its submitter dies.
- `hermes_cli/kanban_db_dispatch.py:1145`: claims of the dead gateway skip crash grace, live-worker check and owner hold, so the first
  tick of the new gateway gives the card out again (claim at 11-13 s in the trials).
- The judge reads processes of both runs in one sample (rule 2). Lease loss and `stale_epoch` act when the old turn next saves or
  refreshes. In the three trial catches the old step lived 29-54 s after the kill, 18 s or more past the new claim, so they did not hide it.

The copy has not run with the present bench (`kanban_show` first, quiet config, fence, sampler). I would accept that without a trial:
the copy is unchanged, it was caught at all three moments before (`damaged-early-2`, `-middle-2`, `-written-2`), `damaged-nokill-1` read
held, and the gate stops the series before any normal run. One damaged smoke while the sentence is mended would cost about 17 min.

## JUDGE-RULES
Met: 1, 4, 5, 6, 7, 10, 11, 12 (script and test exist; its words are block 1-3), 13, 15, 20, 21, 22, 23, 24, 25, 26, 28, 29.
Does not apply: 18, 27.
Not met: 2 (partly: second promise not quoted), 3 (partly: the interpreter's run comes from the board's pid), 8 (no copy for rule 3),
9 (equal times, admitted; limit missing in the sentence; the timer table lacks the 10 s owner grace), 14 (block 1),
16 (partly: acceptance and damaged smoke open), 17 (12 s restart beside an 11 s claim), 19 (block 2), 30 (no trace in the plan; above).

## Remarks
- The sampler looks every 0.25 s (largest gap in the trials 0.46 s): a shorter overlap can be missed. "I saw" is the right verb.
- The old interpreter was gone at about 1 s and the submitter at 8 s; the new claim came at 11 s. The dispatcher was never asked to
  wait for a living worker. Keep that out of the result.
- `damaged.diff` is frozen, `installs/` is not (not in git). Compare the diff again before the series.
- The gate accepts a damaged run as caught without looking at `why` (a missed moment would pass); read it beside "one a moment".
- `sentence.py` run alone does not read `damaged-nokill-2`: take the result from `chain.py`'s output, with its WITHHELD line.
- If a run of the gate is unusable (the Mac slept), the series cannot go on under these names; a change and a new acceptance are needed.
- "No old worker tried to hand in late" rests on the ledger and the board; a refused call by a worker that died at once would not show.
- The queue's gate already takes this folder as accepted because of an older line here that begins with ACCEPT; only `chain.py`'s freeze
  check holds the counted runs back.

REFUSE COUNTED: the closing sentence misstates the restart (script, about 0.6 s, not "by hand within 12 s"), leaves out the plan's hold and kill-point limits, and says "two runs alive" for any kind of break

---

# Second and last review of the counted repeat, December 29, 2026 (commit b4430b7)

I read the changes since aebcd18, the raw records of the damaged trial, and ran the unit tests. No tested program, no run.
`run.py`, `judge.py`, `judge2.py`, `harness`, `fence.sb`, `damaged.diff` and `make_installs.py` are unchanged since 0bac22b.

**Verdict: accepted.** Nothing I found makes a counted run or the main claim wrong. One limit clause needs a check by whoever writes
the result (first point below).

## The three blocks
1. Restart: mended. The sentence says my script started the gateway 0.6 s after the kill and that its dispatcher announced itself about
   11 s later; a test takes these numbers from `written-9`.
2. Limits: mended. The hold times and kill points stand in every closing sentence.
3. Words by rule: mended. Each of rules 1, 2 and 3 gets its own words; made-up records test each. The sentence now also withholds for
   the damaged copy without a kill, for a damaged run that is not usable, and for a copy broken by rule 3 only.

## The damaged trial, `records-smoke/damaged-written-9`
- The moment is right: the file was written 3.1 s before the kill, run 2 never handed in, the old gateway is in the last sample before
  the kill and a new one is seen at 0.7 s. Every process shows the changed copy. Watched 963 s, `why` is empty.
- Caught for the planned reason: the old interpreter lived 42 s after the kill (about 1 s in `written-9`), the first pass of the new
  gateway booked run 2 crashed and claimed run 3 at 11 s, and both runs are in the same samples from 12 s to about 41 s.
- The old step has no `end` line: something in the old worker's own Hermes stopped it at about 41 s, shortly before its hold ended. It
  did not hide the overlap. The trial says nothing about a late hand-in.

## New parts of `chain.py`
Damaged run must be usable: right. `installs_ok()` returns '' on the present copies. Setting aside an unusable gate run keeps the run,
lists it with WHY, and the last run of a name decides in `unusable()`. That it is set aside only for being unusable, never for its word,
is a rule of the plan and not of the code.

## For whoever writes the result
- **Check the largest sampler gap in `records-counted/` before using the sentence.** "every 0.25 to 0.5 s ... shorter than about 0.5 s"
  is fixed text. The smokes of this version have 0.37-0.46 s, old trials run three at once reached 1.01 s (`records/written-3`), and the
  judge allows 5 s. If a counted run has more than 0.5 s, write the measured number beside the sentence, with a dated correction.
- `test_gate.py` now fails in one test: its expected list adds `damaged-nokill-2` a second time, since `sentence.PLANNED` holds it. With
  that line mended in memory all 8 tests pass, the full series with its 14 runs included. The test file is not frozen; mend it there.
  The other tests pass.
- The plan's rule table is behind: rule 30 (the trial has run) and rule 29 (the gate's test is `test_gate.py`, not `test_bench.py`).
- Rules still not fully met, as before and said in the plan or the first review: 3, 8, 9, 16, 17.
- Never claim that the dispatcher waits for a living old worker: in the normal copy the old one was gone before the new claim.

ACCEPT COUNTED: frozen at b4430b7
