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
