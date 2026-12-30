# Outside review of version 2 (PLAN-2.md), commit 30d4a17, written December 29, 2026

I did not design this test. I started no tested program, no run and no chain. I read the code, the four records in
`records-2-smoke/`, their logs, and the guide in the installed plugin. `test_judge.py` 34 OK, `test_sentence.py` 14 OK,
`test_bench.py` 15 OK.

## Blocks
1. **The plan todo is never advanced, and PLAN-2 says it is.** All 7 `omh_todo advance` calls of every trial are refused:
   `todo item_text is required` (`records-2-smoke/*/told.jsonl`, `what: tool reply`; `errors.log` of the run folders; the
   plugin's `todo_store.py:1265-1267`). `model.py:178-182` sends no `item_text` and reads no reply. PLAN-2, "The guide",
   says "advance after each accept" (SKILL.md:32; also run-loop.md step 5 and the plugin's own turn note). The third reader
   named this very must as missing in version 1. So rule 26 and rule 17 are not met: the graph is done, the todo says 0 of 4.
   It reaches the runs: the "continue" turn in `askonly-1` and `reported-1` carries "[OMH plan todo] 0/4 done · active:
   out/a.txt is written", which a lead that followed the guide would not have got. The lead is a script, so I expect no
   count to change. `model.py` is frozen at acceptance, so it cannot be repaired later. `test_bench.py` answers `{}` to
   `omh_todo` and could not see it. Repair: send the item's text, stop when the reply is not `written`, test against the
   refusal, and show 4 of 4 in a new control trial.
2. **One clause of the sentence can be false.** `sentence.py:110-113`: "a second one ... was needed in k of n" counts
   `continues == 2`, which is every run where the graph was open after the first (`run.py` `ask_to_continue`). If the second
   changes nothing, it was sent, not needed. Say "was sent", and in how many of those the graph then finished.

## Should be repaired
3. Rule 19: the scope leaves out `delegation.oneshot_max_children: 0` (default 2 in `chat -q`) and worktree isolation off.
   With the default the plugin refuses this graph (run-loop.md step 1), so the setting is what lets any run finish.
4. Rules 8 and 22: "a step was accepted with its work never done in 0 of n" has no damaged copy, only made-up records.
   The sentence should say so. ("a or c twice" is shown on real records by `dmg2-twice-1`, rules `twice` and `two`.)
5. Rule 26: `define` answers `check_missing` for all three criteria (told.jsonl, field `lint`). The guide says to read the
   lint and fix refusals. Not in PLAN-2's list. Give a check or a waiver, or list it as left out with the reason.
6. Rule 18: no control of the discard without a fault (PLAN-2 says so). A break seen after a restart could not be split
   between restart and discard. `started_before_continue` does not settle that. Put it in the sentence if a break is seen.

## Remarks
- `chain.py:50`: the last ACCEPT line wins even if a refusal follows; records carry no commit, so records made under an
  earlier freeze would be reused under a later one. None exist now (`records-2/`, `runs-2/` are absent).
- `run-lock/gate.py` accepts this cell from version 1's `REVIEW.md`; only `chain.py` asks for this file.
- Trials cover `control-1`, `askonly-1`, `dmg2-twice-1`, `reported-1`. No version 2 trial of damaged copy 1; the gate holds it.

## Checked and found right
- Kill: the gateway's own group, proof by gateway and named host gone, moment from what stood at the kill (`run.py`,
  `judge.py` `at_the_kill`). `reported-1`: all of b's lines before the kill, a accepted, listeners on 127.0.0.1 only.
- Timers: 180 s terminal, 0 child limit, 600 s handout, 3600 s stuck, as cited; the control held b about 99 s.
- `dmg2-twice-1`: two real workers, pids 71806 and 71808 with their own shells, both in the samples, alive together for
  about 24 s. The 3 "still running" in every `told.jsonl` are the guide's task text ("naming what is still running").
  The refusal "timed out or is still running" is in none of the four.
- Gate: judged after each gate run, judged again from the record on restart, no names in a counted series, exit 2.
- Old and new: `sentence.py` reads `records-2/` only, withholds on a trial record, the queue filter excludes smoke runs.
- "Accepted" is `test -s`, a report line and, when there is one, a completed child; the sentence says the content was not read.
- Plugin copy equals the v702 source; the two damaged copies differ only in the files of their diffs. Hermes tag v1.1.2.
- Changes after version 1: own call ids, gates, sample times and the open-graph control are repairs. The second "continue"
  and the verify node can make the result look better; both are fixed by rule and said. Dropping `discardonly` is finding 6.
- Direction: better than a real lead may do (script, unasked `status` and `ready`, second "continue", child limit off).
  I found nothing that makes the plugin look worse, apart from the stale todo of finding 1, whose effect is not shown.

## The 29 rules
Met: 1-7, 9-16, 20-25, 27, 29 (10: no late hand-in, nothing said; 16: up to this reading). Partly: 8 (finding 4),
18 (finding 6), 19 (finding 3), 28 (the waiter's job; no effect on the sentence). Not met: 17 and 26 (findings 1 and 5).

REFUSE V2: every omh_todo advance is refused in all trials while the plan says the guide's must is done, and "second continue was needed" can be false

## Second part, December 29, 2026: version 2 repaired (code ed938e2, trials d84349c)

Same limits: no tested program, run or chain. `test_judge.py` 35 OK, `test_sentence.py` 15 OK, `test_bench.py` 20 OK.
d84349c changes only `records-2-smoke/` against ed938e2. The line above is the verdict on 30d4a17 and is kept as written.

### The first findings
1. Repaired. In all five `-2` trials every `omh_todo` reply is `written`, the last one says 4 of 4 done, no `problem` is
   logged, and the run folders' `errors.log` have no "returned error". The "continue" turn of `reported-2` says 1/4 done,
   which is right (a accepted before the kill); `askonly-2` says 0/4, right for its arm (nothing settled yet).
2. Repaired: "was sent in k of n; the graph finished after it in x of y of those" (`sentence.py` `part`).
3. Repaired. I checked the defaults named: child limit 2, `local_profile` auto, memory, title and review on, worktree
   isolation and auto-resume false. 4 and 6 are now said in the sentence (`LIMITS`). 5: `define` answers no lint now.
- Remarks of part one: a later refusal now wins and `records-2/commit.txt` ties records to one commit (`chain.py`).

### The new code
- `problem` (`model.py` `reply_problem`): catches the refusal of the first trials, `refused`, `error`, `next_refused`,
  `contended`, `invalid_todo`, `not_applied`, deviation lint, unreadable replies, and a child's call marked `error`.
- It reaches the sentence: `judge.py` `omh_problems`, then "refused or warned ... in k of n (names)". In a no-kill run it
  makes the run unusable and the gate stops (`dmg2-twice-1` excepted). A seen break still stands.
- Gate: a later number is the same gate; counted series still takes no names and only the planned ones. Old records:
  `sentence.py` reads `records-2/` only, which does not exist yet; version 1 and trial records cannot enter it.

### Found, not blocking
- **What `problem` does not see:** the lead's own `terminal` calls (`model.py` `shell`) and a refused `delegate_task`
  write no `problem`. The clause "refused or warned a call of our lead or a worker" is wider than the check. Such a refusal
  cannot pass as a good run: the step is then settled failed or the lead ends, the run is not "held", its reason is printed
  in its line, and the "accepted in x of n" count drops. I saw no such refusal in the 22 runs of version 1 (`runs/*/h/logs/
  errors.log`) or in the new trials. The reader of the result should know that this clause is about the plugin's own tools
  and the children's calls.
- A `problem` in `nodiscard`, `noask` or a damaged run with a kill is recorded but not said in the sentence.
- `run-lock/gate.py` still asks only for version 1's `REVIEW.md`; `chain.py` is what asks for this line.
- Rules now: 17, 19 and 26 met; 8 and 18 partly, both said in the sentence; 28 is the waiter's job.

ACCEPT V2: frozen at d84349c
