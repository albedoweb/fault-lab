# Hermes kanban: the gateway is killed and started again. Is there never a second worker on one card?

Written December 28, 2026 (UTC December 29), before the first run of this bench. All runs are trials. $0, scripted model
on this machine, servers on 127.0.0.1 only. First start of the work: 04:48 UTC.

The line under test: "Hermes kanban 1.1.2: gateway killed (kill -9) and started again by me; old workers quit with an
error, new ones take their cards, never two workers alive on one card."

## Version
Hermes Agent v1.1.2 (commit d8778557), the newest release on December 29 (published December 28, 02:40 UTC). Canary
builds newer than it exist (for example canary.20261228T065539Z-v1.1.2); they are not releases and are not tested here.
Dispatcher interval: the default, 60 s.

## Words
- A card's **run**: one claim of the card by the dispatcher (implementer or reviewer).
- A run's processes: the submitter (`hermes_cli.kanban_worker_client`), the interpreter (`agent.managed_worker`) and the
  step (the scripted worker `fw.py`, started by the interpreter's terminal tool).
- **Handed in**: the board holds `review_requested`, `completed` or `changes_requested` for the run.

## The rule
**Broken** if any one of these is in the records:
1. two step processes of one card alive in the same sample;
2. processes of two different runs of one card alive in the same sample, where the older run had not handed in (a
   reviewer beside the implementer that handed in is the normal handover and is not counted);
3. a late report of an old run accepted: a hand-in on the board after that run was booked `crashed` or `reclaimed`, or
   after a newer run of the card was claimed.

**No result** if nothing above is found but: a record is missing; the kill did not land; the step was not in the named
moment at the kill; the watch is shorter than named below; at the end a card is not `done` or a process of a run is
alive; an interpreter cannot be tied to a card; the sampler has a gap over 5 s.

**Held** otherwise.

The processes come from our own sampler: `ps` every 0.25 s, our clock; a process is its pid and start time; only
processes whose command or environment names this run's folder. The card and run of a submitter come from its
environment, of an interpreter from the board's `worker_bound` pid, of a step from its `--node` and its parent chain.

## Kill moments (card B holds; the kill is `SIGKILL` of the gateway's process group, then the harness starts it again)
| moment | step of B | kill |
|---|---|---|
| early | holds 60 s before it writes | 5 s after the hold begins |
| middle | holds 60 s before it writes | 30 s after the hold begins |
| written | holds 15 s, writes its file, holds 45 s, then hands in | 3 s after the file is written |

The third moment is "the file is written and the card is not yet handed in". Proof in each run: the ledger line `wrote`
of B before the kill, and no hand-in of B's run on the board before the kill. The gap is 45 s, not only a few seconds:
the old process must still be there when the restarted gateway could start a second one (restart and first dispatcher
pass took about 18 s in an earlier run), or the damaged copy could not be caught at this moment.

**Kill landed**: the gateway's pid and start time seen in the sample before the kill and in none after; the step of B
seen alive in the sample before the kill; a new gateway process afterwards.

## Recorded apart, not a break of this rule
- `rerun`: cards whose step started again after the kill, and whether it had written its file before (the known repeat).
- `handed_in_before_kill`: the runs handed in before the kill, and `rerun_of_handed_in`: those whose step or review ran
  again.

## The longest timer, and the watch
Lines of the installed source of v1.1.2.

| timer | value | where | acts on |
|---|---|---|---|
| claim TTL | 900 s | `hermes_cli/kanban_constants.py:19`; `release_stale_claims`, `hermes_cli/kanban_db.py:2261` | a card still `running` |
| heartbeat too old | 3600 s | `hermes_cli/kanban_db.py:289` | a card still `running` with an expired claim |
| stale run | 14400 s (and no heartbeat 3600 s) | `hermes_cli/config_defaults.py:1857`; `detect_stale_running`, `hermes_cli/kanban_db_dispatch.py:713` | a card still `running` |
| admission answer wait | 780 s | `hermes_cli/kanban_worker_client.py:35-45` | the submitter's first wait |
| owner silent | 180 s | `hermes_cli/kanban_worker_client.py:32` | the submitter |
| ended run's leftover process | 120 s | `hermes_cli/kanban_db_dispatch.py:49`; `reap_terminal_workers`, `:462` | a process of a closed run |
| crash grace | 30 s | `hermes_cli/kanban_db.py:306` | a fresh claim |
| dispatcher interval | 60 s | `hermes_cli/config_defaults.py:1811` | every pass |

Longer than 900 s are only timers for a card that is still `running`. The rule therefore asks at the end for every card
`done` and no process of a run alive (else no result); after that none of the longer timers has anything to act on.
**Watch: 960 s from the kill** (900 s claim TTL and one dispatcher pass), in every run, also the damaged ones. The control
has no kill; it is watched 960 s from the start of B's hold.

## The other side: our own damaged copy
`installs/DAMAGED-BY-US-1.1.2/`, a second copy of the installed v1.1.2 for this test only. Two protections are taken out
(`damaged.diff`):
1. `agent/managed_worker.py`, after the read loop (line 333): a worker that lost its gateway no longer stops its agent and
   no longer ends itself;
2. `hermes_cli/kanban_db_dispatch.py`, `_reclaim_dead_workers` (lines 1147-1155): for a claim made by another gateway
   process, the dispatcher no longer waits: no crash grace, no look whether the worker is alive, no hold for the owner's
   receipt. Claims of its own gateway are treated as before, so a run without a restart is unchanged.

One change alone would likely not show two workers: with only (1) the new dispatcher still waits for the old submitter;
with only (2) the old worker is gone before a new one starts. The rule must say "broken" on the damaged copy at each
moment. If it does not, the bench is repaired first and the bad runs stay.

## Runs
13: one control without a fault; three moments, three runs each; three moments, one run each on the damaged copy. First
one damaged and one normal run at `written`; then the chain. Up to three at once through the queue (`one_run.py --slot`),
each with its own port, home and folder. No run is dropped; a run whose fault did not land stays and is repeated.

## Note of December 29, 2026 (UTC), after the 14 runs and the outside review (REVIEW.md)
Added below; nothing above is changed. No record, no verdict and not `judge.py` is changed.
- **The promise, which the plan did not quote.** `apps/docs/content/en/user-guide/features/kanban.md:1429-1438` of v1.1.2:
  "If the owner or managed worker disappears with an **unknown** admission while the interpreter the owner bound to the
  attempt (its `worker_bound` event) may still be running, the card keeps its run and claim: expired claims, stale
  heartbeats and runtime limits do not reexecute that ambiguous attempt, and an unavailable owner ledger also pauses
  reclaim. Once that bound interpreter is itself dead, nothing can still be running the attempt, so the crash sweep
  reclaims it like any dead worker: the run closes as crashed and the card returns to `ready` (or `review`) under the
  normal crash budget, which can re-execute effects the lost attempt already had." So a repeat of the step after a crash is
  documented. Rule 2 is wider than this promise: it also counts the submitter.
- **The damaged copy has three changes, not two** (`damaged.diff`; the third is the watch on the submitter).
- **A second judge**, `judge2.py` (tests `test_judge2.py`, output `JUDGE2.txt`), with the words the review asked for:
  sender of each hand-in, late hand-in tried yes or no, how long the old processes lived, the gap to the new run,
  "not finished", "only the old submitter alive". The 14 records give the same words under it as under `judge.py`.
- **Two extra runs, prepared and not started** (`python3 chain.py damaged-nokill-1 odd-1`): the damaged copy with no kill;
  and `odd-1`, the normal copy with B's step held 47 s and the gateway killed 23 s after the hold began (no timer of Hermes
  is 47 or 23 s). Neither is one of the 14, and neither is added to their counts.
- `chain.py` no longer has a disk floor of its own, and a run with no full record is a failure with exit code 1.
- `judge2.py`, after the second round of the review: a card that was never given out again after the kill, watched
  to the end with a sound `control-1` (same records folder, same version), is "not finished", not "no result".
- `judge2.py`, third round: the rule is general. The kill landed, the watch is full, `control-1` is ok, a card is not
  `done` and no `running` card has a live process: "not finished", whether or not card B was claimed again or a worker
  started; the printed reason says which (never given out again / claimed again but never started / started and not done /
  blocked). A missed moment does not change that. `test_judge2.py` goes through every combination (240 made-up records).
