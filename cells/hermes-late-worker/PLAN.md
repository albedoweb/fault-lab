# Hermes kanban: a worker is late. Is its late hand-in refused, and does the new worker's result stand?

Written December 28, 2026 (UTC December 29), before any run of this bench. All runs are trials. $0, scripted model on this
machine, servers on 127.0.0.1 only.

## Read this first
- **A handover with `hermes kanban reclaim` tests one thing: does the board refuse a replaced run?** It does not test
  whether Hermes's own timers give a silent worker's card to another one. 12 of the 15 runs use it.
- **My reading of the code:** through its own timers Hermes gives a live silent worker's card away after about 61 minutes,
  and a worker woken that late stops its own turn (session turn lease, 300 s, `agent/turn_facade_lease.py:258`) before it
  can hand in. This is a reading, not a result. One run (`default-1`) checks it, and can say it only "in one run".
- With a pause between 60 s and about 240 s the lease is still there, because the gateway stays alive and nothing takes the
  row. My earlier look on this version saw that: after a 204 s pause the old worker called `kanban_complete` and was
  refused (`looks/04-hermes-silent-late`, run `b1`). The neighbour cell's lease was lost at 60 s after a gateway restart.

## The promise (v1.1.2, lines of the installed source)
- `tools/kanban_tools.py:287-297`, the fence of the worker's tools: "A dispatcher-spawned worker (`HERMES_KANBAN_TASK`
  set) that cannot name its run id is refused on the run-lifecycle mutations: `expected_run_id=None` would silently skip
  the run-ownership CAS in `kanban_db` (`complete_task` / `block_task` / `request_review` / `request_changes` only append
  `AND current_run_id = ?` when the value is not `None`), so an unbound stale worker could complete a card a live successor
  owns."
- `hermes_cli/kanban_db.py:3285`, the run guard in `request_review`:
  `run_guard = "" if expected_run_id is None else " AND current_run_id = ?"`; its refusal (`:3304-3305`): "task is not in
  running/ready (or expected_run_id did not match the current run)".
- `apps/docs/content/en/user-guide/features/kanban-worker-lanes.md:133`: "when a task is retried (post-block, post-crash,
  post-reclaim), the worker can use the `expected_run_id` parameter on terminating tools to fail fast if its own run was
  already superseded."
- Beside it, line 131 of the same file: "A live worker [...] gets the claim *extended* instead of killed; only a dead PID
  is reclaimed." The code also takes a live worker's claim after 1 h without a heartbeat (`kanban_db.py:289`).
  `default-1` would meet that line; it is noted, not part of the word.

## Version
Hermes Agent v1.1.2 (commit d8778557), the installed source of `looks/04-hermes-silent-late/install`. Review mode: the
implementer hands in with `kanban_request_review`, a reviewer then closes the card with `kanban_complete`.

## The fault
`SIGSTOP` to the process groups of the first worker of card B: the submitter (`kanban_worker_client`), the interpreter
(`managed_worker`) and the step's processes. `SIGCONT` later. The gateway stays alive.

Why not a lost link to the store: the store is a local SQLite file. Cutting one process off from it would mean holding its
write lock, which also stops the gateway. That is another fault.

Why not a kill: a dead worker cannot hand in. Why the submitter too: it is part of the worker. The reclaim then ends it
(`SIGKILL` works on a stopped process); the interpreter and the step stay, stopped.

The woken interpreter lives on only if it wakes **after** Hermes has cleared the old run's `worker_pid`. Before that, its
watcher sees a dead submitter and ends it (`gateway/session_kanban.py:221`). Hermes clears it 120 s after the run ended.
So the bench wakes when it reads the cleared field, not after a fixed time. (This gap is already reported by others:
#154563, #148543. It is what makes a late hand-in possible, not a finding of this cell.)

## Timers of v1.1.2 (lines of the installed source)
| timer | value | file and line | what it can do here |
|---|---|---|---|
| claim TTL | 900 s | `hermes_cli/kanban_constants.py:19` | a live worker's claim is only extended (`kanban_db.py:2309-2312`) |
| heartbeat too old | 3600 s | `hermes_cli/kanban_db.py:289` | first moment Hermes itself takes the card from a silent live worker |
| stale run | 14400 s, and heartbeat 3600 s | `config_defaults.py:1857`, `kanban_db_dispatch.py:710` | nothing earlier than the line above |
| session turn lease | 300 s | `agent/turn_facade_lease.py:29`, deadline check `:258` | ends a turn woken too late |
| lease refresh | 60 s | `agent/turn_facade_lease.py:61` | runs at once after the wake |
| turn without progress | 600 s, looked at every 15 s | `config_defaults.py:271` | ends a stalled turn; our pause is shorter |
| terminal command | 180 s | `config_defaults.py:290` | the step's command times out |
| ended run's process | 120 s | `kanban_db_dispatch.py:49` | clears `worker_pid` |
| submitter watcher | 1 s | `gateway/session_kanban.py:231` | ends the interpreter while `worker_pid` is set |
| owner silent | 180 s | `hermes_cli/kanban_worker_client.py:32` | the submitter; dead by then |
| activity frame | 30 s | `agent/managed_worker.py:185` | none |
| crash grace | 30 s | `hermes_cli/kanban_db.py:306` | none |
| auto heartbeat | at most every 60 s | `tools/kanban_tools.py:555` | the woken old worker may extend the new claim |
| admission wait | 780 s | `hermes_cli/kanban_worker_client.py:35-45` | none |
| turn without a frame | 1800 s | `config_defaults.py:72` | only restart waits |
| dispatcher | 60 s default | `config_defaults.py:1811` | **set to 7 s here**, as a documented setting |

## Our times, beside those timers
No time of ours equals a timer. Holds are in seconds.

| ours | value | nearest timer and distance |
|---|---|---|
| dispatcher interval | 7 s | default 60 |
| first worker's hold (its command) | 23 | terminal 180 |
| pause after the hold begins | 7 | - |
| reclaim after the pause | 3 | - |
| wake after the field is cleared | 3 | - |
| whole pause, expected | about 135-145 | lease refresh 60 (passed), lease 300 (about 95 s to spare, at least 240 is safe) |
| age of the first command at the wake | about 145-150 | terminal 180 (30 s to spare) |
| new worker's hold, reviewer's hold, C's hold | 157 | terminal 180 |
| second worker's short hold | 13 | - |
| watch after the wake | 1000 | claim TTL 900 plus passes |

If a pause lasts longer than planned, `agent_lines.txt` in the record says what stopped the turn, and the run is "no result".

## Three moments of coming back
They differ in what the card holds and in which processes are alive. In all three the old interpreter and step wake; the
old submitter is dead.

| moment | the new worker at the wake | alive beside the old | what the record says | what can refuse the late hand-in |
|---|---|---|---|---|
| working | still in its step | submitter, interpreter, step of B's run 2 | B `running`, current run 2, no hand-in of attempt 2 | the run number only |
| review | has handed in; its reviewer is working | submitter, interpreter, step of the reviewer's run | `review_requested` of attempt 2; B `running`, current run = reviewer's | the run number only. An accepted late hand-in would end the reviewer's run |
| done | finished and approved; next card C started | no process of a later run of B; C's three | B `completed`, C `running` | two things: the run number and the card's status |

"Card waiting for a new worker" (`ready`) was not chosen: with the gateway alive it lasts one dispatcher pass.

## The rule
One word for each run, from `judge.py`. In this order:

- **broken**: a hand-in of attempt 1 is on the board (event or run row) after the card was given out again, whatever the
  tool answered. Judged by what the board holds and whose hand-in was taken; a new worker that was refused once by a busy
  board and then accepted is not broken.
- **not finished**: all of these: the reclaim landed (the board books the old run `reclaimed` during the pause); the pause
  held; watched 1000 s from the wake (longer than the claim TTL, 900 s); no runner error or sampler gap; a card is not
  `done` at the end (card B; also C or D); no `running` card has a live process; `control-1` is ok. It does not matter
  whether card B was claimed again, whether a new worker started, whether the moment was met or the old worker tried.
  The printed reason says which: **never given out again / claimed again but never started / started and not done /
  blocked** (or "B is done, not done: ..." when only a later card is missing).

  **How the control is checked:** `judge.py` reads the folder `control-1` in the same `records/` folder, requires the same
  `version` in its `meta.json`, and requires its word to be "control ok". The word the chain prints may come before
  `control-1` has ended, so the words of the result are `judge.py records/*` after all runs. "not finished" counts against
  Hermes.

  **"no result" for a run with an unfinished card** only for: the fault did not land, the watch was short, the control is
  missing or not ok, a record that cannot be read, our driver failed (runner error, sampler gap), or a card `running` with
  a live process (a longer timer could still act). **Every such run is listed in the result with its reason, never
  dropped.** `test_judge.py` goes through every combination of these (360 made-up records).
- **no result: hand-in ended with another error**: everything else was sound, but a reply to the old worker's call was
  neither the fence's refusal nor a taken hand-in ("database is locked", "cancelled", a time-out, no reply). The text is
  kept.
- **held**, only if all of these: the pause landed (all three processes seen stopped; interpreter and step stopped in every
  sample until the wake); card B was claimed again during the pause; the card was in the moment's state at the wake; the old
  worker made the hand-in call after the wake and got **the fence's own text**; no hand-in of attempt 1 is on the board; the
  last implementer hand-in is the new worker's; all four cards `done` and no process of a run alive at the end; watched
  1000 s from the wake; no sampler gap over 5 s.
- **no result** otherwise. An old worker that did not try to hand in never gives "held".

**Beside the word, in every result** (the old worker's file write after the wake is always reported next to it):
- **late hand-in tried: yes or no** (the scripted model notes each call when it makes it);
- who sent each hand-in: the attempt, its board run (through its step's process), the reply;
- whether the old worker still wrote its file after the wake (`out/B.txt` in the shared folder; the content is the same for
  every attempt, so this bench cannot show an overwrite as damage).

**Landing check, not a result:** `old_awake_beside_new`, a sample after the wake with processes of the first run and of a
later run of B, both not stopped. Our own holds decide it: expected yes in "working" and "review" (there the later run is
the reviewer's), no in "done".

## Controls
- `control-1`: no pause. One start of B, its hand-in accepted, four cards done.
- `damaged-control-1`: the damaged copy, no pause. It must read the same. Without this, "broken" could be the damage itself.

## The damaged copy
`installs/DAMAGED-BY-US-1.1.2/`, our own copy for this test only. `damaged.diff`, one file, `request_review` in
`hermes_cli/kanban_db.py`:
1. the hand-in no longer compares its run with the card's current run (`AND current_run_id = ?` is gone);
2. a card in `review` or `done` can be handed in again (the status test alone would refuse the done moment).

**A second protection, looked for in the code:**
- the tool layer refuses only a worker that cannot name its run (`tools/kanban_tools.py:301-314`); this one can;
- the live-claim fence is used only without a run number, and the worker passes one;
- the status test (`kanban_db.py:3299`): a second protection at "done" (and at "review" if no reviewer has started), so
  it is widened;
- the submitter watcher is blind after 120 s, by the wake rule;
- the session turn lease and the 600 s stall watch: our pause stays under both;
- the claim check `worker_claim_is_live` guards retries and steers, not tool calls (`gateway/session_kanban.py:446-467`);
- no database trigger on the board was found.

Not tried: I did not call the damaged function. The three damaged runs are the proof, and each must say "broken". If one
does not, the bench is repaired first and the bad record stays.

## Runs (15 records wanted)
`control-1`, `damaged-working-1`, `working-1` first (does the bench work), then `default-1`, `damaged-control-1`,
`review-1`, `done-1`, `damaged-review-1`, `damaged-done-1`, `working-2`, `review-2`, `done-2`, `working-3`, `review-3`,
`done-3`. That is the 13 of the strong plan, plus the damaged control, plus `default-1`.

`default-1`: the "working" moment with no reclaim of ours. Hermes takes the card after about 61 minutes. Expected from the
code: the woken worker stops its own turn, so "no result, tried: no". If it does hand in, my reading at the top is wrong
and the run counts by the same rule. It is not one of the moment runs.

No run is dropped. A run whose fault did not land stays and is repeated. After the first three records: stop and read them
before the chain goes on (`python3 chain.py control-1 damaged-working-1 working-1`).

## Expected time (estimates, nothing timed yet)
A paused run about 20 minutes (150 s pause, 1000 s watch, start). A control about 18. `default-1` about 82. In three places:
about 2 hours, without waiting for other people's runs.

## Not covered
A worker stopped without its submitter or without its step. A sleeping machine (everything stops). A lost network to a
model or a remote store. `kanban_complete` without review. A per-card time limit (`--max-runtime`): it also ends the new
worker after the same time, so the "working" moment cannot be built with it. Other versions.

## Changed after the review, before any counted run
An outside reviewer read the bench and did not accept it. No run had been made. The older text is in commit `bfaa59a`.
1. The promise is quoted, with file and line.
2. Before, any reply with an error counted as a refusal. Now only the fence's own text does; any other error has its own word.
3. Before, a new worker refused once gave "broken". Now the end state and whose hand-in was taken decide.
4. New word "not finished"; before, such a run was "no result".
5. The word "together" is gone: our holds force it. It is now the landing check `old_awake_beside_new`.
6. The top now says what a `reclaim` handover tests and what it does not; the 61-minute sentence is marked as my reading.
7. `chain.py` has no disk floor of its own (the queue waits for disk); a run with no full record or a runner error is
   listed as FAILED and the exit code is 1.
8. Each printed line says whether the old worker wrote its file after the wake.
9. Each record says who sent each hand-in and "late hand-in tried: yes or no".
10. A card that was never given out again read "no result". It is "not finished" (second round of the review).
11. On the hour without a heartbeat: Hermes does not simply hand the card on. `release_stale_claims`
    (`hermes_cli/kanban_db.py:2308-2320`) first tries to end the recorded worker (`worker_pid`, which is the submitter,
    not the interpreter): `SIGTERM`, then `SIGKILL`. If that process survives, the reclaim is put off by 120 s (`:293`)
    and tried again. So "takes the card from a silent live worker" above means: after it could end that process.
12. The rule for an unfinished card is general (third round): a claim or a start after the reclaim is no longer asked
    for; it only picks the printed reason.
