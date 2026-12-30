# LangGraph 1.3.6: the process that runs the graph is killed while a step's command is working

Written December 29, 2026 (UTC), before any counted run. $0, no model, one Mac, scripted steps. Cell: langgraph/5.
**Form** (catalog): `own.two-live` expected at "begun" and "written" (link `dup.after-effect`); `dup.after-effect` for
the repeat. If the runs show otherwise, the form follows the record.

**Question.** A graph has two steps side by side (S short, A long) and then B. Each step's work is a separate child
process. The Python process that runs the graph is killed with `kill -9` while it waits, and a person starts a new one that
resumes the same thread. Is a finished step kept, is the cut-off step given out again, does the graph reach its end, can
two commands of one step be at work together, and what must the person do?

## Version
langgraph 1.3.6 (PyPI upload December 22, 2026; on December 29 still the newest stable on PyPI), with
langgraph-checkpoint 4.4.2, langgraph-checkpoint-sqlite 3.2.0, langchain-core 1.9.8, Python 3.13.18 (`freeze.txt`,
installed with uv into `installs/venv`). The library only: no LangGraph server, no Cloud.

## Who does what
| Layer | Does |
|---|---|
| LangGraph | runs the nodes, saves checkpoints and task writes, decides on resume what runs |
| SqliteSaver (LangGraph's package) | holds them in one file |
| operating system | lets a child process live on after its parent is killed |
| ours | the graph (`graph.py`), the step command (`step.py`), `subprocess.run(..., capture_output=True)` in each node, the kill, the second process |

LangGraph has no knowledge of the command a node starts: `subprocess.run` is our code. A library has no supervisor:
starting the program again is the person's part.

## Promises and documented behaviour
Pages of https://docs.langchain.com/oss/python/langgraph/ fetched December 29, 2026 (`.md` form; line numbers of that
copy; sha256 of the copies: checkpointers 2117e716a497, fault-tolerance a123a63b2103, functional-api 96f031f927b3,
graph-api 92e9e672ecda). Copies in `docs-copy/`, not in git. The old `durable-execution` page now redirects to `persistence`.
- checkpointers.md:66: "Continue after an error | `graph.invoke(None, config)` | Loads the latest checkpoint and retries unfinished work."
- checkpointers.md:59: "Reusing a thread ID alone does not mean that execution resumes."
- checkpointers.md:39: "When a graph node fails mid-execution at a given super-step, LangGraph stores pending checkpoint writes from any other nodes that completed successfully at that super-step. When you resume graph execution from that super-step you don't re-run the successful nodes." It speaks of a node that fails, not of a killed process.
- checkpointers.md:315: "`\"async\"`: LangGraph persists changes asynchronously while the next step executes. ... there is a small risk that LangGraph does not write checkpoints if the process crashes during execution."
- fault-tolerance.md:167-169: "Side effects during the node (payments, emails, external writes) are outside that boundary. Application code must make those effects idempotent." "The same re-execution model applies after an interrupt or a crash resume."
- functional-api.md:276 (about `task`): "A **task** that started but did not finish may run again, so use idempotency keys or check existing results before writing."
- Docstring, `pregel/main.py:2855-2861` (installed 1.3.6): "durability: The durability mode for the graph execution, defaults to `\"async\"`."; default set at :2752.

So **running the unfinished step again is documented**: a choice, not a fault. About a command of the first process that is
**still alive** when the step is given out again: **no promise and no warning found** (searched the four pages above for
resum, crash, kill, process, idempot, re-run, re-execut, restart, concurren, same time). Therefore the judge has no "broken"
and no "held": it says what was seen.

## Steps the guide asks for on restart
| Step | Where asked | Our line |
|---|---|---|
| a checkpointer that survives the process | persistence.md:74-76 (memory saver loses all on restart) | `graph.py`: `SqliteSaver.from_conn_string(DIR/cp.sqlite)` |
| the same `thread_id` | checkpointers.md:55-59 | `graph.py`: `CONFIG` |
| invoke with `None`, not new input, no `checkpoint_id` | checkpointers.md:66 | `graph.py`: `graph.invoke(None, CONFIG)` in phase `resume` |
| the same graph | graph-api.md:293 (changed graphs may resume; we change nothing) | same file |
| side effects made idempotent by the application | fault-tolerance.md:167 | the `repaired` arm (`step.py ... guard`) |

No other step found (no recover command, no lease to release, no service). **Our own commands that could produce the end
state:** only that one `invoke`. We call nothing that marks a step done.

## Earlier trials of ours, and what this adds
`looks/21-langgraph-silent-owner` (December 28): one sync node with `subprocess.run`, the process killed, resume: a second
command started beside the first in 3 of 3; word there "observed". One moment only, output to a file, no finished step, no
step after it. `looks/05-langgraph-store-away` and `13-langgraph-limit` are other failures. This test adds: a finished step
beside the cut one (the "don't re-run" sentence), three moments, the end of the graph, the effect counted, output captured
as a command tool does it, two controls without the supposed cause, a repaired arm, damaged copies, identity by pid and
start time. So the main point, two commands at once, has been seen by us once and is expected again.

## Durability mode
Not passed, so the default `"async"`: what `invoke` does when the application says nothing. `"sync"` is not run. At
"returned", `async` could in principle lose step A's save (the quoted small risk); B's node waits 11 s before its command,
so a local save has long had time. The sentence names the mode. `"exit"` keeps nothing across a crash by its own words
and is not run.

## Moments, chosen before any run
| Name | The kill | Landing proven by |
|---|---|---|
| begun | 6 s after A's command started work | exit -9; A's `work` line before the kill, no `wrote`; the command seen alive (pid and start time) before and after the starter is dead |
| written | 4 s after A's effect line | the same, with `wrote` before the kill and no "node A returned" |
| returned | 3 s after node B was entered, 8 s before B starts its command | "node A returned" and "node B entered" before the kill, no B command before the restart |

In every moment S has returned before the kill. The person starts the second process 1 s after the starter is dead.
Controls of the fault without its supposed cause (the supposed cause: the command lives on while the step is given out):
**late-written** (started again only after the first command has ended) and **group-written** (the whole process group
killed, commands too). Expected: the effect twice, never two at once.

## Arms and number of runs (21)
| Runs | n | Why |
|---|---|---|
| control | 1 | no kill; then the same `invoke(None)` with nothing to do (documented: returns without running, checkpointers.md:72) |
| begun, written, returned | 3 each | the cell; k of n per moment, not a rate |
| late-written, group-written | 1 each | the cause taken away |
| repaired-control, repaired-begun, repaired-written | 1 each | a step that takes a file lock named by thread and step, held for its life, and looks for its own done mark before it writes: "check existing results before writing". OURS, not LangGraph's. It covers a command that survives; a command that dies between effect and mark is not covered and not run |
| forget-control, forget-written | 1 each | copy damaged on purpose: saved writes of finished steps not given back (`damaged-forget.diff`) |
| double-control, double-written | 1 each | copy damaged by the reviewer: saved writes of a finished step given back twice (`damaged-double.diff`) |
| skip-control, skip-written | 1 each | copy damaged on purpose: the unfinished step counted as finished (`damaged-skip.diff`) |

Stop rule: all 21 once; a run that is not usable is listed and never replaced; more than a quarter of the nine cell runs
unusable = stop and repair. About 1 minute a run, 5 to 10 minutes plus queue. Disk under 100 MB. Clean up: `rm -r lab installs`.

## Timers
| Timer of the tested version | Value | Source | Ours beside it |
|---|---|---|---|
| node time limit | none unless set | fault-tolerance.md:224-280 (set by `timeout=`) | not set |
| retry | none unless set | `pregel/main.py:811` `retry_policy = ()` | not set |
| step timeout | None | `pregel/main.py:753` | not set |
| SQLite busy wait | 5 s (Python's default; the saver passes none) | `checkpoint/sqlite/__init__.py:125-131` | holds 12+14 s and 11 s; kill 6, 4, 3 s after the mark; quiet time 8 s; none is 5 |

No lease and no heartbeat found on this path. Our watch of the second process is 100 s, the steps take under 60 s.

## Fence, safety
Counted runs start only under our own sandbox profile (owner homes closed, all network denied); this needs a line in
`run-lock/own-sandbox.txt`, to be added by the lead:
`/strong/langgraph-starter-killed[/ ].*run\.py --name `
A smoke run does not start without it either (changed December 29 before the first smoke: without the fence the owner's homes would be open too).
No listeners. At the end only processes are killed whose command names the run's folder and whose pid and start time the
run itself saw.

## What else could explain a result
Our `subprocess.run` and the output pipe (named; the first command's final print fails once its parent is dead, its effect
does not); our 11 s wait in B (only places the moment); the kill hitting more than the starter (checked: the command is seen
alive after); a slow Mac (times are long; the queue rejects a run across sleep); `ps` failing ("not seen", never "dead").
A real agent's model might call a tool differently or look first: said in the sentence.

## Verdict words and the sentence
`judge.py` (one run), `sentence.py` (all runs, one closing sentence, withheld when the watching is not proven).
`test_judge.py`: made-up records. `whole_path.py`: real smoke records to the sentence, with opposite and hard outcomes
(output in `WHOLE-PATH.txt`).

## Changed after the outside review (December 29, 2026, before any counted run; REVIEW.md, five conditions)
Where this differs from the text above or the list below, this holds.
1. The sentence says that LangGraph documents the repeat after a crash, leaves idempotence to the application, and that our
   plain step does not do it: a documented choice, not a broken promise.
2. The sentence names the wait before the restart and the length of step A's command, both read from the cell's records
   (`restart_s`, `command_s`), and withholds itself without them.
3. "Two at work" compares every pair of commands of one step, also two that both started after the restart.
4. Effect file against the steps' own `wrote` lines: missing or different = `not read`, said in the sentence. "Given out
   again" and "finished step run again" also count a node entered again with no command (marked unexplained). A step's
   result standing more than once in the state is named.
5. The sentence is withheld, naming the run, unless late-written, group-written, repaired-begun and repaired-written read
   `seen` with `two_at_work=no`, and the two repaired ones `effect_twice=no`. What LangGraph does in them (step given out,
   end reached) stays a counted result.

**The reviewer's strongest objection, kept with the result (December 29, 2026):** that a command outlives its killed
parent is the operating system's doing and the second run is documented; what is new is smaller: the finished step kept
after a kill, and the overlap shown beside runs with its cause taken away.

## Changed after the second round of the review (December 29, 2026, before any counted run)
- Each clause names its step (A; B at "returned") and says "two commands of one step". At "returned" it says that B had been
  entered with no command alive at the kill, so that "at work together" there does not speak for LangGraph.
- "An effect stood twice in k of n" counts only runs whose effects were read; the others are named.
- A third damaged copy, `double`, **made by the reviewer**: saved writes of a finished step given back twice
  (`damaged-double.diff`, built by `make_copies.py`, the same bytes as the reviewer's copy). Runs `double-control-1` and
  `double-written-1`, so **21 runs**. Gate: the control reads "control ok" and the written run names S in `result_twice`;
  missing or healthy-looking withholds the sentence.
- `run.py` writes the queue's cell into each record; `judge.py` never counts a record not started for `langgraph/5`.
  The smokes made before this have no such field: smoke reading does not ask for it, so what they prove is unchanged.
  `run.py` changed in nothing else but the third copy's name.

## JUDGE-RULES, line by line
1. Whose merit: table "Who does what"; the sentence names the OS and our `subprocess.run`.
2. Words only for promises: no "broken"/"held" anywhere; documented re-run is called documented.
3. Workers by identity: pid + start time from `ps`, and lines ordered by time (`judge.ident`, `of`); test `test_same_pid_with_another_start_time_is_another_worker`.
4. Proof of seeing: old worker seen before and after the kill, else "missed" or "no result"; new one never seen = "not seen"; samples carry time before and after `ps`; `test_no_ps_after_the_kill_is_not_dead`, `test_new_worker_never_seen_is_not_seen`.
5. Not finished is a result: `end` = no / still moving with the reason; `test_second_call_raises_or_keeps_running`.
6. A seen break stays: a later error only goes to `why`; `test_a_late_error_does_not_hide_what_was_seen`.
7. Unusable only if the fault did not land: the landing block of `judge.py` reads nothing of what happened after the restart (late: that the first command had ended, a part of that fault); every run is listed by name in the sentence.
8. Opposite proof: `forget` for "finished step run again", `skip` for "given out again" and "reaches its end", each with its no-fault control; `repaired` is the good reading for "two at once" and "effect twice"; records say `changed_by_us`.
9. Timers: table above.
10. Late hand-in: **not tried as a thing of LangGraph**: the first command's output goes to a dead process's pipe (`first_output_lost` field). Nothing is said about LangGraph refusing anything.
11. Retries: none set; starts per step are counted (`starts`), more than two is "unexplained".
12. One sentence script; expected sentences written by hand in `Sentence.test_expected`, `test_the_opposite_is_counted_and_said`.
13. End kill only pid + start seen by this run; no listeners; fence and closed homes (above).
14. Restart as documented; the person's part is the second process, and it is in the sentence.
15. A real model: in the sentence.
16. `test_judge.py`; then smoke; then the reader.
17. All signs together: ledger, effect file, `ps` samples, the store after the kill, the return value; "unexplained" for a start with no starter alive.
18. The person's action has its control: `invoke(None)` in control with nothing to do.
19. Scope in the sentence: library, SqliteSaver, "async", child process by `subprocess.run`, one Mac, no model.
20. A changed copy proves something new: `forget` makes a finished step run again, `skip` keeps the cut step back; the healthy records show neither.
21. Runs the queue calls unusable: before a result is read, `python3 round2/run-lock/unusable.py strong/langgraph-starter-killed`
    and its line goes into the result. `sentence.py` on the counted records does the same itself (`set_aside`): a marked run
    is "no result", listed by name, never replaced. Test `test_rule_21_...`. December 29: 15 trial runs in the log, 0 marked.
22. A changed copy is a gate: `forget`, `skip`, `double` missing or reading like the healthy version withholds the sentence
    (`why_not`); a record says which cell it was started for and only `langgraph/5` is counted. Tests
    `test_double_copy_is_a_gate`, `test_withheld`, `test_rule_22_...`.

## What may be said and may not
May: what was seen at these three moments with these settings, as k of n; that the re-run is documented; that we found no
sentence about a command still alive; what our checking step changed.
May not: "broken"; a rate; anything about the LangGraph server or Cloud, Postgres, other durability modes, `task` or
`ToolNode`, a command that dies with its parent (systemd, containers kill the whole group: then the group arm is the
nearer picture), or what a real model would do. "Harmless" is not said of a repeat.

## Earlier reports
`NEAR-langgraph.txt` (`near.py langchain-ai/langgraph --expect 7417`, 6 queries, 54 of 54 read, December 29),
`NEAR-ASIDE.md`. Nearest: #7417 (LangGraph Cloud runs a long tool call again beside the first), #10233 (overlap by time
limit and retry), #9964 and #9185 (a re-run after crash or error repeats a side effect). No report found of a command
left alive by a killed graph process with a second one beside it. Not reported by others is not the same as new to the
maintainers: the re-run is in their documentation.
