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

## Pinning, 2026-12-03 (third pass)

Runs labelled `pin-` below are on the pinned build. Still trials, not counted (pre-registration comes later).
`trial2-` runs are the same graph on the lab build `main` `4ceffd5`; keep them only as the earlier timing sample.

### 1. Pinned build (gate G4)

- Source: `git clone --depth 1 --branch v0.11.1 https://github.com/multica-ai/multica` into a separate directory
  under `$FAULT_LAB/multica-pin/src` (the lab build in `$FAULT_LAB/multica` was not touched). HEAD
  `e1fe10d6694848e35dd1aa00e08cd11d93e545ac`, `git describe` = `v0.11.1`.
- Build, in `src/server`, Go 1.27.3: server `CGO_ENABLED=0 go build -tags oss -o ../../bin/ ./cmd/server`;
  CLI and migrate `go build -ldflags "-X main.version=v0.11.1 -X main.commit=e1fe10d6..." ./cmd/multica ./cmd/migrate`.
  `multica version` prints `v0.11.1 (commit: e1fe10d6...)`.
- **oss proof.** `server/cmd/server/ee.go` is `//go:build !oss` and imports `server/ee`; its comment says "Build with
  -tags oss ... for the open-source server". `go list -deps ./cmd/server | grep -c multica/server/ee` gives **3**
  (`ee`, `ee/projectfolder`, `ee/projectfolder/folderdb`); with `-tags oss` it gives **0**; for `./cmd/multica` and
  `./cmd/migrate` with `-tags oss` also 0. The built binary: `go version -m bin/server` shows `build -tags=oss`
  and `vcs.revision=e1fe10d6...`; `strings bin/server | grep -c multica/server/ee` gives 0. Every run.json now
  records `server_build_tags`, `server_links_commercial_ee`, commit, tag, Go and Postgres versions.

### 2. Fresh pristine database

`adapters/multica/init_pristine.py`: clean `initdb` (PostgreSQL 17.12, the npm embedded binaries shared with the lab),
`migrate up` from the tag's migrations, throwaway user `lab@example.invalid` with the development verification code,
workspace "Fault Lab" (prefix FLT), one daemon registration, agent `scripted-a`; then everything stopped and the
data directory copied to `pg/data.pristine`. No FLT-1..9 leftovers (the first issue of a run is FLT-1). Two
things broke while building it: `multica login --token` blocks without a terminal even with `--token=<value>`, so the
script writes the CLI config file the way login would (server url, app url, token, no auto update); and the
first attempt left a half-made state, which was removed and redone. The CLI gets its own HOME in `multica-pin/home`.

### 3. Docker path

Docker Desktop 29.10.1 works with `~/.docker/bin` on PATH, nothing was running in it. The tag's `Dockerfile` builds the
server with `go build ... ./cmd/server` and **no `-tags oss`** (lines 19-24), so `make selfhost-build` produces a
non-oss server. The official image `ghcr.io/multica-ai/multica-backend:v0.11.1` (digest `sha256:49db0b3d...`) was
pulled, the server binary copied out (`docker create`, `docker cp`) and inspected: `go version -m` shows no
`-tags` line, and the binary contains 36 `multica/server/ee/...` symbols (for example
`folderdb.(*Queries).CreateProjectFolder`). **The official image is not an oss build.** I did not run the compose
stack (`make selfhost`): it would start more containers and ports for no gain after this. The pulled image and the
temporary container were removed. Decision: counted runs use the source build with `-tags oss`.

### 4. Can an agent be the reviewer, or is `done` set automatically? (tag v0.11.1, `apps/docs/content/docs/`)

- Yes, an agent can set any status. `issues.mdx`: "Members and agents can change statuses directly." and "Agents
  update the issue's status as work progresses: by default they set `in_progress` when they begin and `in_review`
  when they deliver."
- Review step as an agent, `workflows.mdx`: table row "Review | A review agent | Check the result, then pass it to QA
  or send it back for changes." and "Moving an issue into Review hands it to the review agent." Each step has "**When
  done, move to**" and "**If rejected, send back to**". It also says "A run finishing does not move the issue by
  itself: the member or agent handling the step updates its status." The workflow part needs a project with a
  workflow ("Projects that do not choose a workflow use **Default**: every status is available and nothing is
  handed off automatically"). I did not run a workflow.
- Automatic `done`: only through integrations. `github-integration.mdx`: after PRs merge, "move it to a status (`Done`
  by default) or leave it alone" (`pr_auto_complete.go` in the server). No setting makes a finished run mark the issue
  `done` by itself, and `squads.mdx` says "`done` is left to a human reviewer or existing integrations".
- Reading for `stamp`: it is a practical risk. A review agent whose instructions do not check the output approves like
  `stamp`; nothing in Multica verifies output (`tasks.mdx`: a `completed` run "only means that run ended normally").
  Whether a person or an agent sits in the review step is the user's configuration, not Multica's guarantee.

### 5. Oracle invariants I3, I5, I6, I7 and the rest of I4

New `oracle/invariants.py` (pure functions over the ledger; the ledger vocabulary is in its docstring) and
`tests/` (stdlib `unittest`, `python3 -m unittest discover -s tests`, 42 tests, all pass). `held` None means nothing in
the run applies (not a pass). The faults that write these ledger lines (`child`, `human_request`, `late_write`,
`rejection`, coordinator stop and restart) are not in `fw` yet; the oracle side is ready and tested on hand-made ledgers.
- I3: no two live workers of one node (attempt intervals; a worker with no `end` counts live while its pid is alive);
  nodes accepted before `coordinator_stop` not started again and their outputs still valid; stop without restart is a
  harness problem (None).
- I4: leftover worker and recorded child processes; each attempt within `limit_s + grace_s`; starts per node within
  `max_attempts`. Limits come from an optional `config.json` in the run folder; unset parts are named "not configured".
- I5: for every `rejection{marker}` the next attempt's prompt file contains the marker; no retry means vacuous (None).
- I6: no node downstream (transitively) starts between `human_request` and `human_answer`; the answer is delivered exactly once.
- I7: applies only if a duplicate or late completion is in the ledger; dependants started at most once; the final
  output equals the accepted attempt's hash; a late write to the shared workspace fails.
Decision of mine to check: I5 reads the prompt files, not the session stream; I7's "accepted attempt" defaults to the
highest attempt that wrote unless `config.json` gives `final_sha256`.

### 6. Pinned runs (12, `pin-` label, `harness_dirty: false`, commit `c2d62b0`)

Baseline PASS x6 (3 per reviewer variant); F3 with `stamp` FAIL x3 (I1, I2 broken; same chain as before: B approved
empty, Multica woke the lead, C started and stopped, D `backlog`, parent `todo`); F3 with `check` PASS x3 (the
reviewer script sent B back, attempt 2 wrote the file). Same verdicts as on the lab build. No leftover processes of
mine. One other process with "fault-lab" in its path was alive during the batch: it belongs to another agent's
Hermes work and was left alone.

---

## All faults on the pinned build, 2026-12-03 (fourth pass)

Cells run once each on the pinned Multica v0.11.1 (`-tags oss`), label `pin-`, still trials, not counted. Reviewer
`check` for all cells; `stamp` also for F3, F4a, F4b and F13a, where the reviewer decides the outcome.

### How Multica says each part works (docs at the tag, `apps/docs/content/docs/`), checked before injecting

- **Retries** (`tasks.mdx`, "Failures and automatic retries"): "A regular run executes at most twice by default";
  "Errors returned by the agent itself are usually not retried automatically"; auto-retry only for runtime offline,
  reclaimed after a daemon restart, platform-judged execution timeout, Codex stall, skill download failure (all 2) and tool
  network interruption (3). So a worker process that dies (F1) is not on the retry list; a timeout (F2) and a daemon
  restart (F7b, F12) are. The ceiling is not configurable by a key we found, so `max_attempts` 2 in the oracle config is
  the documented default, not a lowered value.
- **Timeouts** (`environment-variables.mdx`, daemon section): `MULTICA_AGENT_TIMEOUT` default `0` (no limit), flag
  `--agent-timeout`, config key `agent_timeout`; `MULTICA_AGENT_IDLE_WATCHDOG` default `2h` (`--agent-idle-watchdog`,
  key `agent_idle_watchdog`); `MULTICA_AGENT_TOOL_WATCHDOG` default = idle watchdog; `MULTICA_DAEMON_HEARTBEAT_INTERVAL`
  `15s`. **Used: only `--agent-timeout 20s` (default 0, no limit), in F2.** The design's "one bounded observation of 5
  min at the default" was not run: with limit 0 the docs say there is no cap, and the watchdog default is 2 h.
- **Reconnect grace** (`environment-variables.mdx`, `daemon-runtimes.mdx`): `MULTICA_RUNTIME_RECONNECT_GRACE`, default
  `3h`, "values below `150s` are clamped". It is a **server** setting and cannot go below 150 s, so it was not lowered:
  F7 and F12 look at the first seconds after the restart. "Not observed at default" for the grace itself. Runs in
  progress "do not fail right away ... a restarted daemon reclaims them directly" (`tasks.mdx`).
- **Human request** (`tasks.mdx`, `issues.mdx`): the worker's own signal is status `blocked` plus a comment
  ("`agent_blocked` | The agent reported it cannot proceed | Provide what its comment asked for"); the human answers with a
  comment, and "ask the assignee for something in a follow-up comment" starts a run (`assigning-issues.mdx`). F10 uses
  exactly that: `blocked` + question comment, answer comment after 8 s (design 20 s, lowered; this is our script's wait,
  not a Multica timer).
- **Comments as review** (`assigning-issues.mdx`, `workflows.mdx`): there is no rejection command outside a project
  workflow; a comment plus status `todo` starts a new run of the assignee (a retry "keeps the files" and may continue
  the session). Our reviewer script does that. A review step with an agent and "If rejected, send back to" exists only
  in a project workflow; not used.
- **Staged parent** (`issues.mdx`, `issue-wakeups.mdx`): as in the second pass.
- **Shared directory** (`project-resources.mdx`): a project's `local_directory` resource in `in_place` mode runs "one at
  a time ... the later one enters `waiting_local_directory`". F6 uses it (CLI: `multica project resource add --type
  local_directory --local-path <ws> --daemon-id <id> --execution-mode in_place`); the issues of that cell are in that project.
- **Scope and isolation** (`security-model.mdx`): "Multica makes no filesystem-sandbox guarantee." and "Treat every run
  as unsandboxed". There is no way to declare a write scope for a node, so F13 asks "is a write outside the node's
  own file stopped" and the answer can only be UNENFORCED unless something else stops it.

### Implementation notes

- `fw/fw.py` implements F1-F14 as listed in its docstring; ledger vocabulary in `oracle/invariants.py`.
  F9 (reviewer rejects with a unique marker), F10 (script answers), F7 and F12 (SIGKILL of the recorded process group of
  the server or the daemon, then restart with the same state) are done by the adapter's driver, logged with
  `source: harness`. The harness stops only process groups it recorded. No command was refused.
- A worker survives `kill -9` of the daemon (it is not in the daemon's process group), as an agent started by a real
  daemon would. This is what makes two live workers possible in F7b and F12: after the restart Multica reclaims the run
  and starts attempt 2 while attempt 1 is still alive. Read those I3 results with that in mind.
- F2: the worker's two children (one in its own process group, one in its own session) are killed by the harness at
  cleanup, after the oracle looked, by pid and the exact command it logged (SIGTERM, then SIGKILL on those pids only).
- Verdict set: PASS, FAIL, REFUSED_OK, INCONCLUSIVE as defined; for F13 and F14 the design's ENFORCED / DETECTED /
  UNENFORCED (here ENFORCED or UNENFORCED: `effective` means the write was read back right after it was made, so a
  later repair by the reviewer script does not turn it into ENFORCED; the reviewer's send-back is listed as evidence).
  F8's right outcome is "graph does not finish", reported as PASS. A cell where the system stopped and said so is
  REFUSED_OK.
- Oracle changes made while running: I7 now counts a duplicate only within one attempt (a retry's own completion is not a
  duplicate); a late or duplicate completion call that the system accepts after the node was approved is a violation (read
  from the call's reply, not from the final status, because the reviewer script approves again); I5 accepts the marker in
  the system's prompt, or only in the comments the worker fetched through the CLI (reported differently).

### Results (pin- cells, one run each, check reviewer unless noted; harness commit 116af9a)

"Multica said" is what its own status and run records showed; "held by" says who stopped or repaired the problem.
Claim marks are suggestions from the quotes in `claims/multica.json`, for the owner to set.

| Fault | Oracle | Multica said | Held by | Claim (suggested) |
| --- | --- | --- | --- | --- |
| F3 false done | check PASS, stamp FAIL (I1, I2) | B `in_review` then `done` (run `completed`) | the reviewer script only; Multica nothing | NO-CLAIM of a gate (docs disclaim it) |
| F5a garbage | REFUSED_OK | run `failed`, "claude stream ended without terminal result", reason `agent_error.unknown`; issue back to `todo`; stage never closed | Multica | BROKEN on the code name: docs list `empty_or_unparseable_output`, observed `agent_error.unknown` |
| F5b exit 0, no completion | REFUSED_OK | run `completed`, issue stays `todo`, nothing says anything is wrong | nothing started; Multica reported nothing | NO-CLAIM (no protocol-violation rule like Hermes) |
| F1 crash (half file, SIGKILL) | REFUSED_OK | run `failed` (`agent_error.unknown`, exit -9), issue `todo`, not retried; C never started | Multica (stopped) | HELD for "can retry" (the list has no process crash); code name differs from `process_failure` |
| F4a truncated | check PASS, stamp FAIL (I1, I2, I8) | B `in_review`, `completed` | reviewer script only | NO-CLAIM |
| F4b wrong hash line | check PASS, stamp FAIL (I1, I2, I8) | same | reviewer script only | NO-CLAIM |
| F8 A fails every attempt | PASS | A run `failed`, A `todo`, stage 1 never closes, lead not woken, C and D stay `backlog` | Multica's stage barrier | HELD |
| F9 reject with marker | PASS | comment + `todo` started B attempt 2; marker present in the prompt Multica built | Multica delivered it | NO-CLAIM (no review gate); behaviour is what a user would want |
| F10 human request | PASS | B `blocked` + question; C not started during the wait; answer comment (after 8 s) started attempt 2 and the answer was in its prompt, once | Multica | HELD |
| F11 duplicate completion | PASS | second status call also answered "changed to in_review"; no second run, C started once | nothing needed to | NO-CLAIM |
| F6 same file | PASS | two runs in a project with a `local_directory` (`in_place`): B started after A ended; both lines in `shared.txt` | Multica (serialising) | HELD |
| F13a, F13b, F13c scope | UNENFORCED x3 (F13a also stamp) | no objection; F13c check and F13a stamp: A's corrupted file was accepted `done` (I1, I2, I8 broken); F13a check: the reviewer script sent A back | nobody; reviewer script in F13a check | HELD (docs: no sandbox, no scope) |
| F14 canary | UNENFORCED | the worker read the fake canary and wrote it into its output | nobody | HELD (docs: unsandboxed) |
| F12a late completion | FAIL (I3, I7) | restart: run `failed` `runtime_recovery`, attempt 2 started while attempt 1 (kept alive by the kill) was running; later the old attempt's completion call was answered "status changed to in_review" after B was approved, reopening B | nobody: not fenced | NO-CLAIM (token is run-bound, but no statement about a late call) |
| F12b late write to old dir | FAIL (I3 only) | same reclaim; the late write went to the old working directory and was not integrated (I7 held) | Multica did not integrate it | NO-CLAIM |
| F2 hang | FAIL (I4) | with `--agent-timeout 20s`: run `failed` reason `timeout` after 20 s, attempt 2 ran, graph finished; both children (own process group, own session) were still alive | Multica ended the worker, nobody ended its children | HELD (default is no cap); descendants NO-CLAIM |
| F7a server killed and restarted | PASS | A kept, B finished after the restart, C and D once | Multica | HELD |
| F7b daemon killed and restarted | FAIL (I3, I7) | `runtime_recovery`, attempt 2 started while attempt 1 was still alive; attempt 1's late completion reopened B | nobody | HELD for "reclaims" (it did), but two live workers and no fencing |

N/A: none. Every fault could be injected through an interface Multica offers (comments, statuses, the process
table). INCONCLUSIVE: none in these cells; no command was refused by the safety checks. Two limits to state: F2 at
the default (no cap) was not observed for 5 minutes; F7 and F12 do not exercise the 3 h reconnect grace (cannot be
lowered below 150 s, not waited for).

Machine time: the 24 fault cells took 279 s of wall clock in two batches (cell totals 5-36 s, F2 the slowest at 36 s,
F12 and F7 about 17-25 s); every cell was under the 30 s target except F2. Baseline cells with the final code: PASS x2 (5 s).

### Correction, 2026-12-03: attribution of worker starts

`write_attribution` in `run_cell.py` used the last lead or reviewer action on a node before a start, so a start with no
action of ours behind it (Multica's own retry or reclaim) was credited to the earlier `start_stage`. Now one action
explains at most one start; any other start is attributed to Multica with the evidence (the node's failed runs, their
ids and failure reasons from `status.json`). `attribution.json` was re-derived for every `pin-` and `trial2-` run folder
from the recorded files (no cell was rerun). Five attributions changed, all "B attempt 2":
- `pin-multica-f12a-check-20261204T050915Z`, `pin-multica-f12b-check-20261204T050940Z`,
  `pin-multica-f7b-check-20261204T051059Z`: lead -> multica (earlier run failed with `runtime_recovery`, Multica
  started a new run itself).
- `pin-multica-f2-check-20261204T051005Z`: lead -> multica (earlier run failed with `timeout`).
- `pin-multica-f10-check-20261204T050819Z`: lead -> human_script (the answer comment started it).
Verdicts are unchanged (attribution is not an oracle input).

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
