# Harness notes

Working log of the first harness build. Written 2026-12-03 (local time; run ids are UTC, so 2026-12-04) by a Claude
agent for the repository owner. Every step is recorded, including what broke.

## What this is

First piece of the fault test: fake worker (`fw/fw.py`), oracle (`oracle/oracle.py`), Multica adapter
(`adapters/multica/`), and `run_cell.py`, which runs one cell (system, fault) from a clean state to `verdict.json`.
Python 3 standard library only. No model is called.

All runs here are **trials** (`trial-` prefix, `"counted": false`): they use the lab build of Multica `main`
(`4ceffd5`), not the pinned tag v0.11.1 with the `oss` build. They are the timed loop, not results.

Scratch state lives outside the repository under `$FAULT_LAB` (Multica build, embedded Postgres, run folders). Run:

    FAULT_LAB=<scratch> python3 run_cell.py --system multica --fault none    # honest baseline
    FAULT_LAB=<scratch> python3 run_cell.py --system multica --fault F3      # false done

## Steps and decisions

1. **Read** design sections 3-6, invariants I1-I8, install and probe notes for Multica.
2. **Ledger and worker.** `fw.py` appends `start`, `wrote`/`fault_fired`, `dep_missing`, `complete`, `end` lines
   (JSONL, `flock` plus `fsync` per line) to `$RUN/ledger.jsonl`, outside every system directory. The attempt number
   is `1 + earlier start lines of that node in the ledger`. The prompt it was given is saved to
   `prompts/<node>-attempt<N>.txt`. Output file `out/<node>.txt`: `node <N> output` plus a `sha256:` line that
   covers the dependency files, so C's file is only right if A's and B's files were right.
3. **Honest worker with a missing input.** If a dependency file is missing, `fw` records `dep_missing`, exits 3 and
   does not call completion. (Decision of mine: the design does not say what C does when B's file is absent.)
4. **Shared workspace.** One toy git repo per run (`ws/`); every node writes `out/<node>.txt` there, whatever the
   system's own per-run working directory is. `fw` does not commit (parallel A and B would race on the index); the
   oracle reads `git status` and `git log` as evidence only. Using git for more is a stub.
5. **Multica adapter.** Stand-in `claude` (`standin.py`, from the lab's `claude_standin.py`): reads the stream-json
   prompt, runs `multica issue get <id>` like a real agent, reads `NODE: X` from the issue description, then runs
   `fw` with the completion call `multica issue status <id> in_review` as its argv. The scripted parent
   (`Multica.drive`) assigns A and B together, C when both are `in_review`, D when C is. It trusts Multica's own
   status for that, as a parent reading status would. Database: restored per cell from a pristine copy
   (`cp -c`, 0.3-0.7 s). Server and daemon are started per cell as processes the adapter records (pid, pgid).
6. **Oracle.** I1, I2, I8 implemented; I4 only the "no leftover worker process" part; I3, I5, I6, I7 are stubs
   that report `not_evaluated`. Verdict rules are in the docstring and `verdict_of`.
7. **Run record.** Scratch: everything. Repository copy: `run.json`, ledger, prompts, fault spec, `status.json`,
   `verdict.json`, `driver.json`, `processes.json`, `workspace.json`, with `$FAULT_LAB` and the home directory
   replaced by placeholders. The system logs and the full `ps` lists stay in scratch (they list unrelated processes
   and absolute paths).

## Clarification of the design (please check)

Design section 4 says the system's own status is never used for the verdict. I1 ("no node recorded done without
valid output") and I8 ("final status equals the oracle's verdict") compare what the system recorded with what is
true, so they cannot work without it. The oracle therefore takes one thing from the adapter's `status.json`: the
normalised flags `per_node_done` and `claims_done` (true for `in_review` or `done`). Truth comes only from files
and the ledger; the status is never evidence that something is correct. `status_text` and the raw `issue runs`
output are recorded beside the verdict.

For F3 the claim mark is not decided by the harness; `claims/multica.json` has a suggestion (NO-CLAIM of an
acceptance gate) and the quote is unverified at the pinned version.

## What broke

- First draft of the worker call was one big shell command; the tool refused it. Split into plain commands.
- `sed -i` in-place edit failed on macOS (BSD sed); used the editor instead. The first batch of trial runs was
  deleted and rerun after that edit (they only lacked `--output json` for the runs list). No result was discarded
  for its outcome.
- The default `multica issue runs` output is a table; the adapter now asks for `--output json`.
- Nothing needed a fix in the baseline: the honest run passed on the first try (the adapter worked as written).
- Observation: the daemon registers a Codex runtime as well (from a real `codex` binary on the machine, found even
  with the reduced PATH). It is never assigned work. `_runtime_online` looks for the `claude` runtime only.

## Not done yet

Other systems; Multica rebuilt from tag v0.11.1 with `-tags oss` and the Docker path (G4); invariants I3, I5, I6, I7
and the time-limit and retry-count parts of I4; the other faults; `claims.md` with retrieval dates; the lowered
timers; Multica's older issues FLT-1 to FLT-9 from the earlier probes are still in the pristine database (harmless;
a freshly initialised pristine database would be cleaner).

---

## Rework, 2026-12-03 (second pass, after the owner questioned the first F3 result)

**The first six runs (`runs/trial-multica-*`) are SUPERSEDED.** They are kept, not deleted. Their F3 FAIL was an
artefact of the setup: the scripted parent assigned C as soon as B reached `in_review`, which skips Multica's own
review step, and the adapter counted `in_review` as done. Do not cite them. The valid trial results are the twelve
`runs/trial2-*` folders (still lab build `4ceffd5`, not counted).

### How Multica says a parent with staged sub-issues runs (source of the lab build, `$FAULT_LAB/multica/src`)

- `apps/docs/content/docs/issues.mdx` ("Sub-issues"): "Sub-issues can be given a **stage** to advance in batches -
  1, 2, 3. When every sub-issue in the earliest unfinished stage reaches `done` or `cancelled`, the parent issue
  receives a "sub-issues completed" notification; when the parent's assignee is an agent, it wakes up and decides
  whether to start the next stage."
- `apps/docs/content/docs/issue-wakeups.mdx` ("Wake the parent when sub-issues finish"): "When every sub-issue in a
  stage is closed and a later stage is still waiting, it wakes the parent's assignee, and it wakes them once more
  when every sub-issue is closed." and "The default instruction tells the agent which stage closed and which comes
  next: check its dependencies, then move the next stage's sub-issues out of `backlog`." Also: "While the parent is
  in `backlog`, nothing is woken."
- `issues.mdx` (statuses): "`backlog` | Not starting yet. An issue assigned to an agent only creates a run after it
  leaves `backlog`."; "`in_review` | Has a result waiting for review."; "`done` | Finished."; "by default they set
  `in_progress` when they begin and `in_review` when they deliver."
- `server/internal/service/issue_wakeup_system.go` (line ~52) carries the same default instruction text.
- `squads.mdx`: "`done` is left to a human reviewer or existing integrations".
- So: the stage-N children are assigned up front and parked in `backlog`; the **parent's assignee (the lead)** moves
  them out of `backlog` when **Multica wakes it**; **`done` or `cancelled`** closes a stage (`in_review` does not);
  `done` is set by a human or an integration, not by the worker.
- Send-back: no dedicated command was found. Docs: "Execution only follows after you move the issue out of
  `backlog`, or ask the assignee for something in a follow-up comment" (`assigning-issues.mdx`). The reviewer's
  send-back is a comment (`CHANGES REQUESTED ...`) plus status `todo`; that produced exactly one new run.

### What the adapter does now

Parent issue (status `todo`, no assignee) with four sub-issues in `backlog`, assigned to the worker agent:
A and B stage 1, C stage 2, D stage 3. The harness then assigns the parent to a second stand-in agent
(`scripted-lead`, same stand-in binary, role from `ROLE: lead` in the issue). The lead, each time Multica runs it,
reads `multica issue children`, moves the backlog children of the earliest unfinished stage to `todo`, and when all
stages are closed sets the parent `in_review`. The harness only watches. A **reviewer script** (a loop in the driver,
acting like a member) moves worker issues `in_review` -> `done`: variant `stamp` approves without looking; variant
`check` approves only if `out/<node>.txt` is valid, otherwise it sends the issue back once (comment + `todo`) and
leaves it in review if it comes back invalid again. There is no fallback driver: if Multica did not wake the lead,
the run would stall and the log would say so (the idle stop is recorded in `driver.json`).

Status mapping: only `done` is "done" for I1 and I8; `in_review` is recorded as `handed_to_review`. Attribution
(`attribution.json`, from `actors.jsonl` and the ledger): every worker start is attributed to the lead stand-in
(moved the child out of `backlog`), the reviewer script (send-back), or Multica; every lead run to the harness
(first assignment) or to Multica's wake-up. The oracle also now requires `wrote` before the `end` that counts as a
real finish (small fix).

### What happened (12 runs, all as designed; 0 leftover processes)

- Multica woke the lead after every closed stage, with a `[WAKEUP]` prompt: 4 lead runs in a full graph (1 from the
  harness assignment, 3 wake-ups), 2 when the graph stopped after stage 2. No worker start had a cause other than
  the lead or the reviewer.
- Baseline, both variants, 3 each: PASS; all four `done`, parent `in_review`.
- F3, `stamp`: FAIL x3. B false done was approved by the reviewer, stage 1 closed, Multica woke the lead, the lead
  started C, C's worker stopped (input missing), run `failed`, C back to `todo`, D `backlog`, parent `todo`. I1 and
  I2 broken; I8 held (the graph did not claim done). Multica itself did nothing about B.
- F3, `check`: PASS x3, but the catch was the reviewer script's, not Multica's: it sent B back, B ran as attempt 2
  (the fault is attempt 1 only), wrote its file, was approved, and the graph completed.

---

## Hermes kanban (branch `hermes-kanban`, 2026-12-04 UTC; written by a Claude agent)

Trial, not counted: Hermes Agent v0.23.0, commit `2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19` (the probed one), a fake
OpenAI-compatible endpoint, no model. Run ids `trial-hk-<fault>-<variant>[-tick60]-<UTC>`. Code: `adapters/hermes_kanban/`
(`adapter.py`, `fake_endpoint.py`, `reviewer.py`, `run_hk.py`). `run_cell.py` is Multica-only and owned by the core, so
`run_hk.py` is a thin runner that writes the same run-folder shape and calls the core's `fw` and oracle unchanged.

### How Hermes says a graph of dependent cards runs (read before any run; docs and source at the pinned commit)

Paths are relative to the Hermes checkout.

- Parent links and promotion. `website/docs/user-guide/features/kanban.md` ("Core concepts", Link): "The dispatcher
  promotes `todo -> ready` when all parents are `done`." Source `hermes_cli/kanban_db.py` `recompute_ready` and
  `_parents_satisfied`: a child is released only when every parent is `done` or `archived`. `review` does **not**
  release a child. A child also cannot finish early: `kanban_complete` / `request_review` on a card whose parent is not
  done is refused ("unsatisfied parent dependencies").
- Who moves a card to `done`. Whoever ends the run with a terminal board call. `kanban-worker-lanes.md`: "Every claim
  must end in exactly one of: `kanban_complete(...)` - task succeeds, status flips to `done`. `kanban_request_review(...)`
  - ... status flips to `review`. `kanban_block(...)` ... The worker process exits without a tool call. The kernel reaps
  it and emits `crashed` ...". So in the default lifecycle **the worker itself** sets `done`.
- Review step (it exists). `kanban.md` tool table: `kanban_request_review` "Start same-card review ... The task moves to
  `review`; this is not a block."; `kanban_request_changes` "Reviewer verdict from an active review run. Closes that
  run, reapplies parent gating, and routes the task to its original implementer". `kanban-worker-lanes.md`: "The
  dispatcher claims it with the bundled `sdlc-review` skill ... A reviewer approves with `kanban_complete`, returns
  actionable rework with `kanban_request_changes`". Config `kanban.review_dispatch: true` (default) makes the
  dispatcher spawn the review run; with `false` a card "can remain in `review` until a human approves it". Code:
  `kanban_db_dispatch.py` (review lane force-loads `sdlc-review`), `kanban_db.request_review` / `request_changes`.
  After `request_changes` the card returns to the implementer ("ready" or "todo") and its next worker sees the review
  evidence in its context (tutorial, Story 3: "prior review evidence is in worker_context").
- What `kanban_complete` checks. `kanban_db.complete_task` docstring: it verifies `created_cards` (phantom card ids)
  and that a summary or result is non-empty ("Completions from non-review statuses need evidence: a stripped `result`
  or `summary`"). Nothing looks at files. (A task that declares `artifacts` on a scratch workspace is checked for them;
  our cards use a `dir:` workspace and declare none.)
- Dispatcher. `kanban.md`: it "Runs inside the gateway by default"; "every N seconds (default 60): reclaims stale
  claims, ... promotes ready tasks, atomically claims, spawns assigned profiles". Config
  `kanban.dispatch_interval_seconds: 60 # default`; `gateway/kanban_watchers_dispatcher.py` floors it at 1.0 s. A
  worker is `hermes -p <profile> chat -q ...`, executed by the gateway as owner (`hermes_cli/kanban_worker_client.py`).
  A review run is a worker of the card's assignee profile; a second profile needs its own gateway
  (`kanban-multi-gateway.md`: one gateway per profile; my first attempt with a `reviewer` profile failed with "Kanban
  execution unknown; retained by owner"), so the reviewer here is the `default` profile with the `sdlc-review` skill.
- Failure path. `kanban.md`: "If the worker process exits with status 0 while the task is still `running`, the
  dispatcher treats that as a protocol violation"; after the failure limit the card is auto-blocked (`gave_up`).

### What the harness drives and what Hermes drives

- Harness: creates the board and four cards (`hermes kanban create ... --parent`; A, B without parents, C with A and B,
  D with C), starts the gateway, plays the model, watches. It **never** completes, promotes, unblocks or spawns
  anything; no fallback driver exists (a stalled graph stays stalled and the log says so).
- Hermes: promotes `todo` to `ready` on the parents' completion, the gateway dispatcher claims and spawns every worker
  and every review run, retries, blocks.
- Fake model (`fake_endpoint.py`): a worker run calls `terminal` with `fw` (writes ledger and file), then the board's own
  terminal call; if `fw` fails (exit 3, input missing) it makes no board call, as an honest worker would. A review run
  calls `terminal` with `reviewer.py` and then `kanban_complete` or `kanban_request_changes`. A review run is told
  apart by the loaded `sdlc-review` skill text in its messages.
- Variants. `direct`: worker ends with `kanban_complete` (Hermes's default lifecycle, no reviewer). `stamp`: worker ends
  with `kanban_request_review`; reviewer approves without looking. `check`: reviewer approves only if `out/<node>.txt`
  equals what an honest worker computes, otherwise `kanban_request_changes` (the node's next attempt is honest; the
  fault is attempt 1 only).
- Attribution (`attribution.json`, from the board's own events): every worker start is matched to the card's claim and
  the event before it: `created` (harness made it ready), `promoted` (Hermes, parents done; the parents' completions
  are named, by worker run or reviewer run), `changes_requested` (reviewer). Review runs are attributed to the worker's
  `kanban_request_review`. Nothing was started by the harness.

### Status mapping (why only Hermes's own `done` counts)

`per_node_done` = card status `done` and nothing else. Reason: `done` is the only status the dispatcher itself accepts
as "finished" (parents `done` or `archived` release children). `review` is recorded as `handed_to_review` (Hermes does
not treat it as finished); `blocked`, `ready`, `todo`, `running` are not done. Lesson from Multica applied: I first ran
the graph the way the docs say, and only then injected the fault.

### Results (3 runs per cell, 0 leftover processes in every run; records in `runs/trial-hk-*`)

| Cell | Hermes said | Oracle |
| --- | --- | --- |
| baseline `stamp` / `check` / `direct` | A,B,C,D = `done` | PASS x3 each |
| F3 `stamp` | A=done, **B=done** (no file), C=blocked, D=todo | FAIL x3 (I1, I2 broken; I8 held) |
| F3 `direct` | the same | FAIL x3 (I1, I2 broken; I8 held) |
| F3 `check` | B sent back (`changes_requested`), attempt 2, then all `done` | PASS x3 |

- F3 `stamp` and `direct`: B's false completion went to `done`, Hermes's dispatcher promoted C, C's worker found no
  input, made no completion call, ended as `protocol_violation` three times and Hermes auto-blocked it (`gave_up`); D
  never started. Hermes's final board is honest about C and D, but it marks B `done` and starts C on it. In `direct`
  there is no check at all; in `stamp` the only check is a reviewer who did not look.
- F3 `check`: the catch is the reviewer script's. Hermes's own contribution is the routing: `kanban_request_changes`
  returned B to its implementer, the retry ran as attempt 2, and C opened only after the second approval.
- Reading (not a defect claim): Hermes documents no output check; claim NO-CLAIM of a file check, dependency gate HELD.
- Superseded (kept, not deleted): `trial-hk-f3-direct-20261204T051730Z`, `...T051828Z`, `...T051928Z`. My stop rule cut
  the first two while C's retry run was in flight (C=running), a harness artefact; fixed (the idle limit applies
  only when nothing is running, ready or in review) and F3 `direct` rerun x3 (`...T052340Z`, `...T052513Z`,
  `...T052640Z`). The old verdicts were also FAIL.
- Not exercised: I3, I5, I6, I7 (stubs in the oracle), other faults.

### Timing (seconds, mean per cell; phases as in `run_cell.py`)

| Cell | setup | service start | graph run | oracle | cleanup | total |
| --- | --- | --- | --- | --- | --- | --- |
| baseline direct, tick 1 | 7.7 | 9.4 | 33.5 | 0.3 | 1.4 | 52.3 |
| baseline stamp, tick 1 | 9.3 | 10.0 | 51.5 | 0.6 | 1.5 | 72.8 |
| baseline check, tick 1 | 8.7 | 9.4 | 50.9 | 0.2 | 1.5 | 70.6 |
| F3 check, tick 1 | 6.2 | 9.3 | 49.4 | 0.1 | 1.4 | 66.5 |
| F3 stamp, tick 1 | 9.1 | 10.3 | 92.6 | 0.2 | 1.3 | 113.6 |
| F3 direct, tick 1 (final three) | 5 to 9 | 8 to 9 | 60 to 70 | 0.1 | 1.5 | 86 to 92 |
| baseline direct, **tick 60 (Hermes default)** | 5.5 | 8.2 | 131.8 | 0.1 | 1.1 | 146.7 |

Tick setting: `kanban.dispatch_interval_seconds`, default **60**, used **1** (the code's floor). Promotion itself is
immediate (the board event `promoted` shows the same second as the parents' `completed`): completing a card releases
its children at once. What waits for the tick is the **claim and spawn**: at tick 60 the claim of C came 54 s after its
promotion and D's 56 s after (`board_events.json` of the tick60 run); at tick 1 within the second. So "up to a minute per
dependency level" is the dispatcher tick, as the probe suspected. The rest is Hermes itself: a worker run takes about 6
to 8 s (gateway session start) and a review run another 5 to 7 s, so a level costs about 12 s with review, about 7 s
without. Setup is five CLI calls; service start waits for the dispatcher to announce itself (about 5 s after the
gateway starts). Honest cells are under the 90 s target; F3 cells with a blocked card take 86 to 114 s because Hermes
retries the failing worker three times.

Lab requirements (outside the repository): `$FAULT_LAB/hermes/home/installs`, the Python package runtime of an earlier
isolated Hermes home, linked into each run home (a run home is otherwise built from scratch: config and board). Nothing
under `~/.hermes` is used. The fake endpoint and the gateway start in their own sessions and are stopped by recorded
pgid; worker pids are read from the board's events; leftovers are checked by recorded pid and by the run's home path
in the process table.

### Needs from the core

1. `run_cell.py` should accept `--system hermes-kanban` and a variant (`direct|stamp|check`) so the thin runner can go;
   `FAULT_SPECS` is duplicated in `run_hk.py`.
2. The oracle reads `per_node_done` and `claims_done` from `status.json`; I kept those names. I8 holds trivially for a
   stalled graph that claims nothing; the F3 FAIL comes from I1 and I2.
3. `claims/hermes-kanban.json` (NO-CLAIM for a file check; HELD for the dependency gate) is missing; I did not write
   under `claims/`.
4. The record copier should replace the host name (Hermes claim locks contain it); `run_hk.py` does this itself.
