# Result: LangGraph 1.3.6, the process that runs the graph is killed and started again
**The printed text is supported by the records.** I read the 21 counted runs from their raw files before I looked at any verdict. My facts agree with all 21 verdicts
and with every number in the text (`python3 -B sentence.py`). Three remarks on wording and evidence are at the end. Written December 29, 2026 (UTC) by a reader who
neither designed nor reviewed the test.
## What was tested
LangGraph 1.3.6 as a library, without a server. SqliteSaver, default durability ("async"). One Mac. A graph of my own: a short step S and a long step A side by side,
then B. Each step is a scripted child process (`subprocess.run`); no model. Counted runs (accepted by somebody who did not design the test, and frozen, before they started), three per moment. (This said "Trial runs" until December 29, 2026; no number changed.) The process that runs the graph gets `kill -9`; a new process
calls `invoke(None, config)`, same `thread_id`.
## What was seen (k of n runs)
| Kill moment | finished step run again | cut step given out again | two commands of one step at work | effect stood twice | graph reached its end |
|---|---|---|---|---|---|
| A had begun, nothing written | 0 of 3 | A: 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| A had written, not returned | 0 of 3 | A: 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| A returned, B entered, no B command yet | 0 of 3 | B: 3 of 3 | 0 of 3 | 0 of 3 | 3 of 3 |

At the third moment no command was alive at the kill, so its 0 of 3 "at work" says nothing about LangGraph. In the six runs with two at work, the first command wrote
its effect too, and the returned state named only the second.
## Side runs, one each, not added to the table
| Run | two at work | effect stood twice | end reached |
|---|---|---|---|
| "written", restarted only after the left command had ended | 0 of 1 | 1 of 1 | 1 of 1 |
| "written", whole process group killed, commands too | 0 of 1 | 1 of 1 | 1 of 1 |
| "begun", with a step of mine that takes a lock and checks before it writes | 0 of 1 | 0 of 1 | 1 of 1 |
| "written", the same checking step | 0 of 1 | 0 of 1 | 1 of 1 |

The five runs without a kill: each step ran once, and the second call returned the same three results. Changed copies of LangGraph, damaged on purpose, read as the plan
says: `forget` ran the finished step again; `skip` did not give A out and ended with S only; `double` held the result of S twice. In the installed packages the file
hashes match; each copy differs from the healthy one only by its diff.
## What is the bench's doing
The separate child process and `subprocess.run`; A's 26 s; the new process started 1.0 s after the death (its command began about 2 s after it); B's 11 s wait; killing
only the one process. That a child outlives its killed parent is the operating system's behaviour. The overlap needs all of this: with the group killed, or a late
restart, there was none.
## What the documentation says
Running the unfinished step again is documented (`invoke(None, config)` "retries unfinished work"). The fault-tolerance page shows a payment made twice after a crash
and says: "Application code must make those effects idempotent." A documented choice. My plain step does not do that. I found no sentence, in the four pages the plan
names, about a first command that is still alive.
## What may not be claimed
A rate. That a promise was broken. That a repeat does no harm. Anything about the LangGraph server or Cloud, other savers, other durability modes, `task` or `ToolNode`,
a setup where commands die with their parent, another version, or a real model. That this is new to LangGraph's makers. Surviving commands and the documented repeat are
not by themselves a LangGraph finding.
## How the acceptance went
An outside reviewer refused three times before accepting (`REVIEW.md`): (1) the text did not say the repeat is documented nor name the times; the judge missed pairs
started both after the restart, read missing signs as "no", and side runs could not withhold the sentence; (2) the clause at the third moment did not name step B, so it
read as if a returned step ran again; (3) one fixed sentence there would have excused two new commands at once. Each was repaired before the counted runs. Acceptance
does its work. `READING-NOTE.md`: none of the outcomes it names (finished step run again, a step started twice by one resume, a result twice, two B commands) occurred
in a run other than the damaged copies.
## My own check
A script of mine over ledger, process looks, effect files, stored writes and times of all 21; ledgers read by eye for every kind. No differences in verdicts or numbers.
No failed process look; longest gap 0.6 s. Code is unchanged since `frozen-2026-12-29` (added: records and two notes). The six first records were added once and not
changed. The 15 refused starts each stop at `os.makedirs` with "File exists", before any process of LangGraph; the 15 and the 6 together are the 21, none run twice.
Queue: "53 runs with 'strong/langgraph-starter-killed' in the log, 0 not to be used". The 53 include 15 smokes, the 15 refused starts, 21 counted runs and 2 trial runs
of the reviewer.
## Remarks (nothing repaired)
1. "At work" means working. In both checking-step runs the second command was alive beside the first, waiting on the lock.
2. The logs of the refused starts (`logs-not-started/`) are kept out of git (they hold home paths): a reader of the repository
   sees `NOT-STARTED.md` and `series-1.txt`, not that proof.
3. The text's sentence on what the overlap depends on names two times; it also depends on killing only one process. The side run
   shows it. The text mixes "I" and "we".
## Not checked
No run of my own, no LangGraph started, no network. The documentation is the local copy of December 29 (checksums as in the plan). The near reports, the queue's code,
and whether the Mac was otherwise idle. Reviewer and I are models of the same maker.
