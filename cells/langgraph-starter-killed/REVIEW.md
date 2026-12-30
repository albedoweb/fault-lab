# Outside review: LangGraph 1.3.6, the process that runs the graph is killed and started again

Written December 29, 2026 (UTC), before any counted run. I did not design this test.

REFUSE 1f8f9ce: five conditions, all in `judge.py`, `sentence.py` and their tests. The bench, the kill, the records and the
damaged copies need no change, and the 13 smoke records can be judged again as they are.

## What I read and ran
- PLAN, graph, step, run, chain, judge, sentence, both diffs, both test files, WHOLE-PATH, near reports.
- The raw ledger, samples, effects and store of all 13 smoke runs, printed without the judge's word. I wrote no verdict of
  mine down before I had seen `smoke-2.out`, so my reading was from the raw lines but not blind.
- The 19 unit tests: pass. `near_named.py`: 0 not named. Both installed copies differ from the healthy one in `_loop.py` only.
- The documentation pages fetched again: the same checksums as in PLAN. PyPI: 1.3.6, December 22, 2026.
- 30 made-up cases of mine, built from copies of the smoke records in a scratch folder. **No real run**, and no damaged copy
  of the library of my own: my damage was to records only.

## 1. The 20 rules, and the raw runs
All 20 are answered. Not true in the code as written: rule 4 at "returned" (condition 3), rule 8 for `repaired`
(condition 5), rule 17 (condition 4), rule 19 (condition 2). Rule 5: see the remark on "still moving". The others I found true.

Times in seconds from the start of the run; A1 and A2 are the first and second command of A.
| Run | Raw lines say | Judge |
|---|---|---|
| begun-1 | kill 7.24; A1 (70266) writes 13.24, ends 27.25; A2 (71336) works from 9.46; both in `ps`; S once; all three results | same |
| written-1 | A1 writes 14.03; kill 18.03; A2 works from 20.07, A1 ends 28.03; two effects of A; all three results | same |
| returned-1 | A returned and B entered 27.34; kill 30.35; no B command before; after it only B runs, once | same |
| late-written-1 | A1 ends 27.01, restart 30.24; A2 works from 31.45; two effects, never two at once | same |
| group-written-1 | A1 last seen 17.31, kill 17.34, no end line; A2 from 19.44; two effects | same |
| repaired-written-1 | A2 starts 19.24, waits, "skipped" at 27.19 when A1 ends; one effect | same |
| forget-written-1 | S runs again (87533) although its write was in the store at the kill | same: finished step run again |
| skip-written-1 | the second call returns at 19.18 with S only; A not given out, B never runs | same: not given out, no end |
The other five (four controls, repaired-begun-1) agree too. In all 13 runs: fence on, no failed `ps`, longest gap 0.49 s.

## 2. The kill, and whose doing it is
Proven in all nine runs with a kill. The signal goes to the process we started (`run.py:207`), its exit is -9
(`judge.py:95`), its pid is the one that wrote the "call" line, and it is in no sample afterwards. The moment is read from
lines before the kill (`judge.py:98-119`). That the command lives on is seen by pid and start time (`judge.py:120-131`).
LangGraph's part: S is kept, the cut node is entered again, the graph ends. Ours or the system's: that the command survives,
that a second one can stand beside it, the 1 s before the restart, the 26 s of the command. Condition 2 is about the last two.

## 3. Is the sentence fair to LangGraph?
Half. It says that survival is the operating system's behaviour and `subprocess.run` ours (`sentence.py:100-101`), and it does
not hide the overlap (`sentence.py:73-75`). It leaves out that the documentation describes the repeated effect itself and
gives it to the application. https://docs.langchain.com/oss/python/langgraph/fault-tolerance (section "Retry boundaries
and idempotency", lines 163-169 of the copy; the pages carry no version, this is the text of December 29):
> attempt 1: node starts -> call payment API -> payment succeeds -> process crashes
> attempt 2: node starts -> call payment API -> payment succeeds again

> Side effects during the node (payments, emails, external writes) are outside that boundary. Application code must make those effects idempotent.

> The same re-execution model applies after an interrupt or a crash resume.

https://docs.langchain.com/oss/python/langgraph/checkpointers (line 66): "Loads the latest checkpoint and retries unfinished work."
https://docs.langchain.com/oss/python/langgraph/graph-api (line 291): "Design node logic so re-execution is safe. Prefer
idempotency keys, upserts, or read-before-write checks."
I searched about 25 pages of the LangGraph Python documentation: nothing about a command of the first run that is still alive.

## 4 and 5. The conditions
**1. Say that the repeated effect is documented and is the application's part.** The sentence prints "an effect stood twice
in 3 of 3" and calls only the re-run of the step documented (`sentence.py:101`). A reader takes the double effect for a
finding against LangGraph. Repair: add to the closing text that the documentation describes this repeat after a crash and
says "Application code must make those effects idempotent", and that our plain step does not do so.

**2. Put the times that make the result true into the sentence.** Two at once needs a restart while the first command
still works: 1 s after the death (`run.py:29`, `run.py:214`), a command of 26 s (`graph.py:23`). Neither is said, and the late
arm shows that the result turns on it. Also "while it waited for a step" (`sentence.py:96`) is not true at "returned": there
the node was in our own 11 s sleep (`graph.py:41-42`). Repair: name both times, and use words true for all three moments.

**3. "Two at work" must look at every pair of commands of one step.** `judge.py:150-167` compares only a command from before
the kill with one from after. At "returned" there is none from before, so the word is "no" whatever happens.
Made-up: the resume starts B twice at once, both in `ps`, two effects, in all three runs. Printed: "two commands of it were at
work together in 0 of 3; an effect stood twice in 3 of 3", and nothing "unexplained". Repair: compare all pairs of commands
of the same step, new with new too; add this record to the tests.

**4. Signs that are missing or disagree must not read as "no".**
- `effects.txt` missing in all three "written" runs: printed "an effect stood twice in 0 of 3", while the ledger holds two
  `wrote` lines of A. `run.py:251-252` skips an unreadable file in silence, `judge.py:31-32` makes it an empty list.
- Node A entered again, our command fails to start: printed "given out again in 0 of 3", though LangGraph did give it out.
  `judge.py:144-146` reads only the command's own start line.
- The returned state holds A's result twice: nothing in the sentence changes (`judge.py:178`).

Repair: effects against the `wrote` lines, "not read" when they differ or the file is missing, and said in the sentence;
"given out again" and "finished step run again" also from `node_entered` in the resume; a result that stands more than once
is named. One made-up record for each.

**5. The side arms must be able to withhold the sentence.** `why_not` (`sentence.py:43-46`) asks nothing of late-written,
group-written, repaired-begun and repaired-written beyond a folder. With all four "missed moment" the sentence is printed.
With both repaired arms showing two at work and a double effect it is printed too, although that can only mean that our lock
or our watching is wrong. PLAN rule 8 names `repaired` as the good reading for these two words, so without it they are not
proven. Repair: require `word=seen` and `two_at_work=no` of all four, and `effect_twice=no` of the two repaired. What
LangGraph does in them (given out, end) stays a counted result.

A missing or failed plain control does withhold: I removed each of the four controls and both damaged runs, and separately
took away their `record.json`; the sentence was withheld all 12 times.

The rest of the claims are within what the runs can show: version, library, saver, mode, one Mac, k of n per moment, no rate.

## Remarks, not conditions
- A second process that hangs with nothing happening reads "still moving": the watch is 100 s and the rule asks for 120 s of
  silence (`judge.py:171-172`). The printed words ("still running when I stopped watching") stay true. "After 100 s" would help.
- "We found no sentence" could say where: the four pages of PLAN.
- The record does not check which copy of the library ran; the ledger's `code` field has it, and it was right in all 13.

## The strongest objection, also after the repairs
The main point is mostly not about LangGraph. A command that outlives its killed parent is the system's behaviour, the re-run
is documented, and an earlier look of ours saw the overlap in 3 of 3. What is new is smaller: the finished step is kept after a kill, not only
after a node error, and the overlap is shown beside runs in which its cause was taken away.

## Not checked
No real run of mine. Two of the four commits carry the name of the same model as mine (Claude Opus 5.6), so I am a fresh reader but
not from another family. The form's id in the catalog. The near reports beyond their list and reasons. The queue's own code.

# Second round, December 29, 2026 (UTC): the repairs in 9b26b56 and e3fbb0c

REFUSE e3fbb0c: the five conditions are closed. One new repair, wording only, in `sentence.py:15-16` and `95-97` and its test.
No new run is needed for it, and the smoke records stay as they are.

## The repair asked
**At "returned" the sentence does not say which step it means.** The code takes B (`judge.py:119`), the two other moments take A.
The sentence speaks only of A there: "When step A had returned and the command of the next step had not begun: ... the cut-off
step was given out again in 3 of 3". "The cut-off step" is explained nowhere. A reader takes it for A, and so reads that a
returned step was given out again: the opposite of what was seen. This is the expected outcome, not a rare one.
1. Name the step in each clause: A at "begun", "written" and the side runs; at "returned" the next step, B, which LangGraph had
   entered and whose command had not begun. Say there too that no command of B was alive at the kill, so 0 of 3 "at work together" could
   not come from a left command and does not speak for LangGraph.
2. "Two commands of **it**" is wrong too: the judge counts a pair of any step (`judge.py:182`). My record: at "returned" the finished
   step A is run again by two commands at once and B once. Printed: "two commands of it were at work together in 3 of 3". There were
   never two of B. "Two commands of one step" is enough.
3. A test that reads the "returned" clause for the name of the step.

## The five conditions, each tried with my own records
| | Closed | Where | My record and the answer |
|---|---|---|---|
| 1 documented | yes | `sentence.py:132-135` | the quoted sentence is the page's own; "our plain step does not do what is asked there" |
| 2 times | yes | `sentence.py:64-72`, `127-130`; `judge.py:157-160` | one restart at 3.9 s: "1.0 to 3.9 s"; no end line of A anywhere: withheld |
| 3 all pairs | yes | `judge.py:180-198` | B started twice at once after the restart: 3 of 3 (was 0 of 3) |
| 4 missing signs | yes | `judge.py:72-87`, `166-174`; `sentence.py:100-105` | no effect file, one line short, one line too many: "not read", said. A or S entered again without a command: counted, "unexplained". A result twice: named |
| 5 side arms | yes | `sentence.py:47-54` | all four with a wrong exit, and both repaired ones with two at work: withheld, each named |

## Old judge against new judge
All 13 smoke records with both: every old word is the same. New are only `restart_s` (1.0; late-written 13.2) and `command_s` (26) in
the nine runs with a kill. The 26 unit tests pass; `whole_path.py` gives WHOLE-PATH.txt again, byte for byte.

## My own damaged copy of the library
"double": in `pregel/_loop.py`, `_reapply_writes_to_succeeded_nodes`, the saved writes of a finished step are given back twice (one
line repeated). In my scratch folder; not in this one.
- **The bench cannot take it.** `run.py:65` and `148` know only `forget` and `skip`. A copy of the bench elsewhere is not on the
  queue's list, so the queue adds its sandbox and `run.py` answers "REFUSED: the fence cannot be put on ... no run". I left both as they are.
- **So there is no run of the bench with my copy.** I ran a graph of the same form without commands, and with an error in A instead of
  a kill, through the queue (calibration). Damaged copy: A, S, S, B in the state. Released library: A, S, B.
- That outcome put into copies of begun-1, written-1 and returned-1: the old judge saw nothing (`end=yes`, no remark). The new one says
  `result_twice` and why, and the sentence says it. This tests the rule, not the watching.

## New holes: none that hides a bad outcome in silence. Remarks, not conditions
- With effects not read the sentence still prints "an effect stood twice in 0 of 3" and corrects it in the next words. "Of the runs
  where it was read" as the count would be cleaner.
- A command with a `wrote` line and no `work` line reads "not two at work" (`judge.py:187-188`), also when `ps` saw both. The old judge
  did the same; `step.py` always writes `work` first.
- An effect file missing in a damaged run does not withhold the sentence. Right: those runs prove other words.

Not checked in this round: a killed run of the bench by me, and the watching with a damage of mine.

# Third round, December 29, 2026 (UTC): a7d7524 and 5556368

REFUSE 5556368: one sentence in `sentence.py:122-125` is printed whatever was seen, and it excuses the bad outcome. All else is in order.

## What is missing
At "returned" the clause always ends: 'so a command left by the first process could not be at work beside a new one here: "at work
together" at this moment does not speak for LangGraph.' With 0 of 3 that is right, and it is what I asked for in round two. With the
opposite outcome it is wrong. My record: the resumed process starts B twice at once in all three runs. Printed: "two commands of one step
were at work together in 3 of 3 ... does not speak for LangGraph". There no left command can be the cause, so both were started
after the restart: this is the one place where two at work together is about LangGraph. The same with A run again twice.
**Smallest repair:** keep those words only when the count is 0. When it is not, say: "No command was left from the first process
here, so both were started after the restart." One test with `twin=True` at "returned" that reads the clause. No new smoke run.

## The four points
1. **Sentence.** Every clause names its step (B at "returned", else A) and says "two commands of one step". Effects are counted only
   where read: one unread of three gives "0 of 2" and the run's name; none read gives "was not read in any run". My earlier cases
   were run again, opposite outcomes too; only the one above prints something wrong.
2. **Tests.** 31 of 31 pass; WHOLE-PATH.txt comes out the same. The round-two test wants the words above at "returned" with the healthy
   record only, so it could not see this.
3. **`double`.** `installs/double` is the same as my copy, file by file; `damaged-double.diff` is my one line. Raw logs: both runs
   name `installs/double` as the code that ran. Control: S, A, B once each, the same three results from both calls. Written: S returned
   and its write was in the store, kill 17.28, exit -9, restart 18.29; S was not entered again; first command of A alive until 27.0,
   the second from 19.4, both in `ps`; result: A 33936, S 32049, S 32049, B 37530. The watching sees my damage in a real run. This
   closes what was open in round two.
4. **Rules 21 and 22.** Records for `calibration`, `recheck`, `langgraph/1` or with no cell: "no result"; `langgraph/5`: counted. A made-up
   log line with SLEPT or OPEN sets a cell run aside by name; three of nine withhold the sentence; so does one marked control, side run or
   damaged copy. A smoke line does not touch a counted run. `double` missing or reading healthy: withheld.

Remark, not a condition: `sentence.py records` with the folder typed out skips the queue log without saying so (line 170). Run it bare.

# Last look, December 29, 2026 (UTC): 00b493b

ACCEPT 00b493b: the sentence no longer excuses two new commands at "returned", and nothing has to change before the counted runs.

- **The repair.** B started twice after the restart in one run and in three: the clause gives the count and says that both were started
  after the restart; the old words are gone. They stay only at 0. 32 of 32 tests pass, WHOLE-PATH.txt comes out the same, and only
  `sentence.py` and `test_judge.py` changed. A folder typed out now prints the NOTE.
- **Mixed cases at "returned", my records.** "yes", "not seen" and "no" in one run each: "1 of 3", "in that run both were started after the
  restart", "In 1 ... was not seen". Only "not seen" in two: "0 of 3", the old words, then "In 2 ... was not seen". Not hidden, though
  "0 of 3" is weak there. Also tried: twice at once and no end, an error, still running, finished A run again, B never given out, all
  three moments with a finished step run again and no end. Every bad outcome is in the counts.
- **What withholds.** I read every line of it. It names the run and the word it wanted; none turns a bad outcome of the cell into silence.

**The strongest objection: two fixed sentences lean toward an excuse in rare outcomes.** In round three I wrote that only one sentence
printed something wrong. That was too short; these two stood there as well.
1. Closing paragraph: "a documented choice, not a broken promise". It speaks of the second run of the **unfinished** step after a crash
   and of the effect that comes with it. That is true whatever is seen. It does not cover a finished step run again, one resume that starts a step
   twice, or a result held twice, and it does not say so.
2. Opening: "two commands at work together depend on these two times". True for A, whose command it has just named. Not true for two of B
   at "returned", where the clause itself gives the other cause.

Why I still accept: the line I refused said something false about the outcome it stood beside. These two name what they speak of, and
the clause beside the count now states the cause. If one of those outcomes is seen, the documentation does not explain it, and the
counts and the raw logs are what holds.

Not checked: no killed run of the bench by me in any round; I read the raw logs of all 15 smoke runs.
