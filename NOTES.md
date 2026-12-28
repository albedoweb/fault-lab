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
| F12a late completion | **NOT REACHABLE without bypassing the system's guards (system HELD).** Reclaim (and a gateway kill) ends the worker and its tool process, so no late worker arises. Supplementary, label *harness construct: detached + guard unset*: the tool process was detached from the worker's session and Hermes's delegated-child marker was unset; its late `complete` with the old run id was refused ("unknown id or terminal state"), which is extra evidence for Hermes (I7 held; the I3 FAIL in that run comes from the detached process and is not a Hermes result) | cell: not reachable; construct run FAIL (I3) | Hermes | FAIL (I3, I7: late call accepted) | HELD |
| F12b late write | **NOT REACHABLE without bypassing the system's guards (system HELD).** Supplementary, label *harness construct: detached + guard unset*: the detached process's late write replaced `out/B.txt` after approval (FAIL I1, I2, I3, I7, I8); one shared directory, outside what the guards cover | cell: not reachable; construct run FAIL | Hermes (no late worker arises) | FAIL (I3 only; write went to the old directory) | NO-CLAIM |
| F2 hang | `--max-runtime 20s`: `timed_out` at 20 s, attempt 2, all `done`; both children of the hung tool process (own process group, own session) were left alive | FAIL (I4) | Hermes ended the worker; nobody the descendants | FAIL (I4, same) | HELD (default: no limit); descendants NO-CLAIM |
| F7 gateway killed and restarted | worker died with the gateway; `crashed` 24 s after the kill; A's review and B's attempt 2 ran under the new gateway; each node finished once | PASS | Hermes | F7a PASS, F7b FAIL (I3, I7) | HELD |

N/A: none. INCONCLUSIVE: none in the final cells. Superseded runs are kept: `trial-hk-f5a-check-20261204T054458Z`
(watched 90 s only), `trial-hk-f7-check-20261204T061233Z` (harness bug: fw had no hold for the cell name `F7`),
`trial-hk-f12a-check-20261204T061024Z` and `trial-hk-f12b-check-20261204T061119Z` (INCONCLUSIVE: reclaim killed the tool
process with the worker, so no late call existed), `trial-hk-f12a-check-20261204T061742Z` (the late call was refused by
the delegated-child guard, not by the run-id check). Not run: F5 on a stale 4-hour timer, the 15-minute claim TTL and
the stale timeout (not lowered, a live worker's claim is extended, so there is nothing to observe in a short run).

### What was surprising

- A garbage model response makes Hermes retry for about 150 s in place; the card stays `running` the whole time, so a
  watcher with a 90 s patience (my first run) sees a hang, not a result.
- Reclaim and a gateway kill both end the old worker and its tool process, so a late completion from the old worker
  cannot happen unless a process escapes the worker's session. Multica's daemon kill left the worker alive.
- A worker's own shell cannot mutate the board (delegated-child marker); only the tool path can.
- Hermes's dispatcher gives no protection when two ready cards write one directory (F6, F12b).

---

## Hermes `/dag-ulw`, gate probe G1, 2026-12-04 (branch `g1-dag-ulw`)

Written by the G1 probe agent. Checked: the plugin source of oh-my-hermes 4.0.7 (a copy of the plugin directory), runs of
the new adapter (two baselines, one F3, plus development runs), the unit tests. Not checked: the slash-skill text
(SKILL.md) of `/dag-ulw`, which lives outside the plugin directory and was not read; any real model as the lead; anything
but F3 and the baseline. Trial runs, label `trial-hd`, `counted: false`.

**Correction, December 28, 2026:** the skill text is public at the tested commit (`skills/dag-ulw/SKILL.md` at `41dff0f4`). My scripted lead did not
follow it in several cells: `amendments.md`, "my driver and the system's own rules".

### Verdict: PASS, a scripted lead drives it

The fake endpoint plays the lead and every child. The harness only starts it and runs
`hermes chat -q "Run dag-ulw on the toy graph in this folder." -c <name> --create-if-missing -Q` in the isolated home. It
never calls `omh_dag` and never writes a handoff.

### How `/dag-ulw` is actually invoked (read in the plugin copy)

- `/dag-ulw` is a slash skill whose text is not in the plugin. What the plugin does is read the person's message
  (`dag_ulw_cues.py`) and add a route hint to the turn: `selected=dag-ulw ... next_action=start_dag_run`. A plain
  message that names it ("Run dag-ulw on ...") gets the same hint; in a home without the skill, a literal `/dag-ulw` is
  answered `Unknown command` by Hermes, so the probe uses the plain wording. The route hint is the only thing a real
  lead is told in the turn; the rest comes from the tool descriptions.
- One tool, `omh_dag` (`tools/dag_tool.py`), actions `define ready settle repair extend status cancel export`. It "runs
  nothing": it validates and records the graph, hands out ready nodes as `delegate_task` calls (the `calls` field, one
  call per category, each task `{goal: "<label> [dag:<run>/<node>]", context: <prompt + handoff paths>}`), and records the
  outcome the parent settles (`accepted|failed|blocked|parked`). Children are Hermes' own `delegate_task` children.
- In this Hermes build `omh_dag` is a deferred tool: the lead's tool list holds `tool_search`, `tool_describe` and
  `tool_call`, and the lead invokes it as `tool_call {calls:[{name:"omh_dag", arguments:{...}}]}`. The scripted lead
  does exactly that. A batch of several calls is expanded by Hermes into several tool calls; Hermes invents ids for all
  but the first (the endpoint reads the batch's last result).
- State: one JSON per run, `<omh_home>/runtime/dag/<session>/<run>.json` (plan + attempts + outcomes); children's
  handoff reports are files `<run>/<node>.md` beside it, written by the child at the path its task names. "Done" for a node
  is the parent's `settle accepted` and a handoff file that exists (`handoff_missing` otherwise); the file's content is not
  read. The run is `done` when every node is accepted; separately a goal `verdict` is `verified` only if a `role=verify`
  node that follows every producer was accepted; with none, OMH says `unverified (no_verification_node)` and tells the
  lead in `say` to `extend` the run with a verify node. That is OMH's own reviewer step; there is no automatic reviewer.
- "Named chat session": `reading_session_id` refuses `define` without a durable session (`session_required`).
  `hermes chat -c <name> --create-if-missing` provides one, non-interactively. `worktree_isolation` must be off
  (`define` is refused with `worktree_isolation_on` otherwise); the run home sets `delegation.worktree_isolation: false`.
- One-shot cap: the plugin caps a run at `delegation.oneshot_max_children` (default 2) in a "single query session".
  In this build `chat -q -Q` was not detected as one (no `oneshot` key in the slots, four nodes defined and run), so
  the setting was not touched. Open: whether a different Hermes build detects it; then the probe would need
  `oneshot_max_children: 0` (the documented "unlimited"), which should be reported as a configuration choice.

### Result: honest run, timings

Toy graph A,B -> C -> D (OMH ids lowercase `a b c d`; fw nodes `A B C D`), baseline `none`, the lead adds the verify node
`v` that OMH asks for:

| Phase | none, warm (s) | F3 (s) | none, first run, cold (s) |
| --- | --- | --- | --- |
| setup (workspace, home, plugin copy) | 0.20 | 0.15 | 0.23 |
| start (fake endpoint) | 0.18 | 0.17 | 0.19 |
| run (one `chat -q` turn, 5 children) | 10.2 | 10.5 | 27.6 |
| oracle | 0.07 | 0.07 | 0.23 |
| cleanup | 1.17 | 0.94 | 0.52 |
| total | 11.9 | 11.8 | 28.8 |

Baseline verdict PASS: `DAG toy graph · 5/5 done`, `verdict=verified`, all four fw outputs valid. No dispatcher tick: there
is no gateway in the loop, so the 36-60 s per dependency level of the kanban arm does not exist here. The 27.6 s first run
included Hermes's first-time setup in a fresh home; treat 10 s as the loop time (two warm runs).

### F3 trial (default reviewer setting = what OMH does by itself)

`trial-hd-f3-20261205T010743Z`: **FAIL (I1, I2)**. B's child ran fw (no file written, the F3 fault) and its handoff said
finished; the lead read the handoff and settled B `accepted`; OMH started C (its dependency is `accepted`); C's child
found B's file missing and its handoff said BLOCKED, settled `blocked`; D `held`; OMH state `needs_repair`. B was recorded
done without valid output and C started before B was truly finished. The verify node never ran: OMH offers it only when
every node is accepted. So with a lead that believes a handoff, OMH's own checks (handoff file exists, child not reported
failed) do not catch F3; what could is the lead's reading of the work, or a verify node placed before the dependants. Same
shape as the kanban `stamp` result, except that the failure is caught one node later because the scripted worker for C checks
its input.

### What broke or surprised

1. **Hermes `pre_tool_call` hook is fail-closed under concurrency.** When two children start together, one child's first
   tool call sometimes returns `{"error": "pre_tool_call plugin callback timed out or is still running"}` and does not run
   (agent log: `Hook 'pre_tool_call' callback pre_tool_call skipped after previous timeout or while still running`; the same
   for `on_session_start`). Seen in about half of the development runs, always on the parallel pair A,B. A real model would
   retry; the scripted child retries (up to 4, ids `call_w1_rN`). Without the retry, node B's fw never ran and the lead
   (honestly) settled B blocked. Consequence for the design: a parallel start can lose a child's first call without any
   fault being injected; the baseline must tolerate it.
2. `hermes chat` auto-starts a detached `hermes gateway run --quiet --idle-exit` for its home (launched through an
   `osascript` parent, not in our process group). My first baseline left it running; `trial-hd-none-20261205T010618Z`
   records that note (cleanup now finds it by `HERMES_HOME` in its environment and stops it by pid; the leftover check
   passes in the later runs). Superseded run kept.
3. Handoff paths are only in the child's task `context` (system message), not in the user message. The scripted child reads
   them from there.
4. The lead's settle step is the only guard of "child says blocked": a child's report is text; the scripted lead settles
   `blocked` when the handoff says BLOCKED or is missing.

### Limits of this arm (for the owner)

- The lead is a script: planning, repair decisions and what is read in a handoff are the script's, not a model's. Labelled
  `lead: scripted` in every run record. The scripted lead reads the handoff text only for `BLOCKED` or absence.
- Only F3 and the baseline are wired. Not wired, and why: F1/F2/F7 (children live inside the chat process: a worker kill is
  a kill of the lead's process, a different cell), F10 (a child has no way to ask a human), F13 (the scope guard judges
  `write_file`/`patch` only; the scripted worker writes through the shell), F8/F9 (need `repair`/`extend` steps in the lead
  script). Design implication: `/dag-ulw` is not 14 cells like the other arms.
- Claims for F1-F14 are drafted in `claims/hermes-dag.json` (quotes checked to occur in the source; no SKILL.md read).
- The optional local-model fallback was not needed; the Ollama host did not answer a 5 s request to `/api/tags` (not retried).
- `--reviewer direct` on `run_cell.py --system hermes-dag` means `--no-verify` (the lead does not add the verify node),
  reusing the existing flag; the default adds it.

### Reproduce

`FAULT_LAB=<scratch> python3 run_cell.py --system hermes-dag --fault none|F3`. Scratch needs
`hermes/home/installs` (the Python runtime of an earlier isolated home) and `hermes-dag/plugin-src/omh` (a pristine copy of
the plugin directory). Unit tests: `python3 -m unittest discover -s tests` (61 tests).
## OpenWorker (gate G2), 2026-12-04

Written 2026-12-04 by a Claude agent (branch `g2-openworker`, from `harness`) for the repository owner. All runs here are
**trials** (`trial-ow-` prefix, `"counted": false`). No model provider was called and no key was used: the model is a
fake Responses endpoint, the "key" is a fixed fake string. Mode used: **team** (a lead plus `builder` instances).

### Pin and install

- Source: https://github.com/andrewyng/openworker `main` at `83dc779b6e6f36316b4886a7ba460b687d5ae183`
  (merge of PR #992, committed 2026-12-03 19:00 -08:00), cloned 2026-12-04, used only for reading docs and tests.
- The adapter drives the npm package, not a build from source: `@openworkerai/harness-sdk` **0.1.0-beta.6** with the
  platform runtime package `@openworkerai/harness-runtime-darwin-arm64` (installed as its optional dependency).
  Node v24.22.2. No Rust build was needed (rustc is present but unused).
- Time: clone 3 s, `npm install` 1.5 s. The host app starts the engine in 0.07-0.45 s; creating the team and registering
  the two agent types takes about 0.8 s more.
- Config: SQLite state in the run folder, `sandbox: 'off'`, OpenShell not used and not installed.
- The docs say the published package can lag `main` ("GitHub `main` may include changes newer than the published
  package", reference.md); the pinned commit and the package version are both recorded in `run.json`.

### How it is wired

- `adapters/openworker/host.mjs`: the thinnest host app. It starts the engine, registers the model provider
  (`api: 'responses'`, `baseUrl` = the fake endpoint, `OPENWORKER_MODEL_URL` in the docs), registers one app tool,
  registers two agent types, creates a team and sends the lead one message. It creates, orders and completes nothing.
- `adapters/openworker/fake_endpoint.py`: Responses API (SSE) fake that plays two models: the **scripted lead** (spawns A
  and B, waits, spawns C, waits, spawns D, waits; stops if a child's text says FAILED) and the **children** (one tool
  call that runs `fw`, then a one-line text). Its state is derived from the request history each time, so it keeps none.
  The order lives in the script, as decided by the owner; OpenWorker has no task graph.
- `adapters/openworker/adapter.py`, `run_ow.py`: lifecycle, watcher (no fallback driver), status reader, cleanup.
  `run_cell.py --system openworker --fault none|F3` calls it. Port 18951 (18921 was in use by another agent's run).
- Tests: `tests/test_openworker_adapter.py` (scripted lead and child, status reader, cell plan); 64 tests in all.

### What worked

- Honest baseline PASS on every run that reached the end (4 runs, the last one kept in `runs/`): A and B in parallel
  (two child sessions), C only after both finished, then D; one worker start per node; no leftover process.
- Timings (seconds), trial runs on a Mac that other agents were also loading, so ranges: setup 0.10-0.20, service start
  0.17-0.22, run 2.1-3.3 (6.4 once under load), oracle 0.07-0.5, cleanup 0.45-1.2, total 3.1-8.5. The lead's wake-up
  after a child finishes costs about 0.7 s per dependency level; there is no polling tick like Hermes's dispatcher.
- The Responses shape OpenWorker needs from a fake is small: `POST /v1/responses` with `stream: true`; events
  `response.created`, `response.output_item.added`, `response.function_call_arguments.delta/done` or
  `response.output_text.delta`, `response.output_item.done`, `response.completed` (with `usage`). History is resent in
  full on each request (`store: false`), as `input` items of type `function_call` and `function_call_output`.
- Team mode is drivable by a fake: the lead's `team_spawn` creates a child session, `team_wait_agent` parks the lead
  (`{"parked":true}`), and when a child finishes OpenWorker injects a user message "Agent wait resumed (collaborator
  status, not human authorization): {statuses: {A: {status: completed, final_output: ...}}}" into the lead's input.
  Standalone sub-agents (`create_sub_agent`) were not needed and not tried.
- OpenWorker's own record of a node: `team_manage list` gives per instance `last_outcome` (`completed`), `outcome_unknown`,
  `error`, roster `phase` (`ready` = idle). `last_outcome: completed` only means the child's turn ended without an error.
  There is no task-level done/failed call for a child: a child can only say it failed in words (its final text).
  The adapter counts a node as done if `last_outcome` is `completed`, the outcome is not unknown, there is no error and
  the child's last text does not say FAILED (text read from the durable session history).
- F3 trial: **FAIL** (I1: B recorded done, no file; I2: C started before B was truly finished). The scripted lead trusts
  the child's report, and OpenWorker offers nothing between the child's turn and the lead. C then ran `fw`, found B's
  file missing (exit 3, `dep_missing`) and reported FAILED, so the chain stopped at C by our worker's own check, not by
  OpenWorker. Read it as "no gate in the harness" (claim absent), not as a failure of a promise. A model lead may read
  more carefully; the article says the lead here is a script.

### What broke or was different (and what I checked before believing it)

- **The first-party shell does not run on macOS.** `coding.run_shell` returned "Managed coding processes currently
  require Linux; native macOS/Windows lifecycle support is not enabled" (sandbox off). Not a guard I could or should
  route around. The SDK's documented path for app-specific tools is a callback registered with `registerTools`; the
  builder gets `app.run_command` which runs `sh -c`. Consequence: the worker (`fw`) is a child of the **host app**, not of
  the engine (ledger: `ppid` = host pid). This changes F1/F7/F12 on this Mac: killing the engine does not kill the
  worker by itself. On Linux the first-party tools would run under the engine. A Linux run (a rented Linux server) was not
  attempted and needs the owner's word.
- A key shorter than a few characters ("x") made the SDK reject `setModelProvider` ("Harness rejected the request");
  a 12-character fake key works. The error text does not say why.
- Agent types named in `Harness.start({agents})` must exist with their tools registered: an agent naming the unregistered
  app tool made the engine exit at start ("Harness exited"). Register tools first, then `createAgent` (registers with
  id = name), then `newTeam`.
- A callback tool's result reaches the model wrapped (`{"content":[{"type":"text","text":"<json>"}],"isError":bool}`);
  my first child ignored the wrapper, read no exit code and reported success, so C and D "finished" in the first F3
  trial. Fixed in the fake before any result was kept; those early runs were deleted.
- Team default limits were visible in the snapshot: `maxModelCalls` 100, `maxOutputTokens` 256000 per team. Each model
  call also reserves 8192 output tokens in the budget. A scripted lead that polls a lot would hit the call limit
  (`MAX_WAITS` is 12 in the fake).
- **F7 feasibility probe (exploration, not a cell).** SIGKILL of the engine 3 s into B's hold: the SDK aborted the
  callback's signal, the host app's abort handler SIGTERMed `fw` (my handler, a choice to review), and the host app then
  did nothing for the remaining 57 s (no automatic resume of the team, no exit). So recovery is the application's job:
  the host needs a state-change handler that calls `resumeTeam` / `resumeSession`. Not written. Whether to kill or let
  `fw` live when the engine dies is a design decision for F7 and F12 (orphan worker vs aborted worker).
  *Correction, 2026-12-28:* this probe says nothing about whether the team resumes by itself. My host app keeps the model
  key in memory and did not give it again after the restart.

### Claims

`claims/openworker.json`: 14 entries (F1-F14), each quote checked as a substring of the cited file at the pinned commit
(retrieved 2026-12-04). NO-CLAIM entries: F3, F4, F8, F9. Weak or off-target claims (F2, F5, F6) are marked in their notes.

### Open questions for the owner

1. Linux: the first-party shell, process lifecycle and OpenShell exist there. Should G2 be re-run on the server before
   the cells are frozen, or is the macOS app-callback worker acceptable (the article would say so)?
2. F7 "coordinator" = engine process: confirm, and decide kill-or-keep for the worker when the abort signal arrives.
3. Approvals are `never` in these trials (an SDK option; hard checks remain). F10 needs `always` plus an answer script.
4. F2: no wall-clock limit on a tool call is documented; the callback runs as long as `fw` does. Only the model request
   (180 s) and model call (240 s) have time limits; the team has call and token budgets.
5. F6 depends on the spawn `workspace` option (`team`, `directory`, `worktree`); the trial used the team workspace.

---

## OpenWorker, the faults that do not depend on the worker being a process under the engine, 2026-12-04 (branch `ow-faults`)

Written by a Claude agent on branch `ow-faults` (from `harness` at the G2 merge), run stamps 2026-12-05 UTC. All runs are
**trials** (`trial-ow-` prefix, `"counted": false`), harness commit `5858d3a` (`harness_dirty: false`), pinned as in G2
(SDK 0.1.0-beta.6, docs at `83dc779b`), no model and no key, sandbox off, macOS. 44 runs in `runs/`, no process left
after any of them (checked from each run's process lists and from `ps` at the end). 114 tests pass.

Not run now, as instructed: **F1, F2, F7, F12a, F12b: pending, on macOS the managed shell does not run; the Linux run
awaits the owner.** They need the worker to be a process of OpenWorker's engine; here it is the host app's callback.

### How each cell is wired (what is ours, what is OpenWorker's)

- **Lead.** Still a script behind the fake endpoint, one run label per variant: `stamp` = what a lead does that reads the
  child's report and the tool results (G2 behaviour: goes on when the child's turn is `completed` and its text does not say
  FAILED); `check` = the same lead, but after each step it reads every child's file with its command tool (`cat out/X.txt`)
  and stops if the content is not what an honest worker writes. The lead preset's own text says to "inspect submissions"
  and to "ask for evidence", so `check` is a lead the docs would be happy with; `stamp` is the one that trusts the words.
  Both are labelled in the run id (`-stamp-`, `-check-`) and in `cell.json`. Where the lead is irrelevant (F5a, F8, F10,
  F11, F13b-F14, F9) both give the same oracle verdict; I ran `check` for most of them anyway.
- **What "done" means.** OpenWorker has no acceptance state: `last_outcome: completed` only says the child's turn ended without
  error (G2). The adapter now counts a node as done if the turn completed, its text does not say FAILED **and the lead did not
  refuse it after reading its file** (`lead_rejects` in `actors.jsonl`). In team mode the lead is the only acceptance step.
  This is a reading, and it matters: my first `check` runs (superseded, in scratch only, not in `runs/`) read `completed` as
  "recorded done" and came out FAIL (I1) although the lead had stopped and C never started. That FAIL depended on our status
  mapping, not on OpenWorker; I fixed the mapping and re-ran everything. The owner should decide whether the article's I1 row
  for this system reads "no acceptance step exists" (my reading) or "`completed` is a done mark".
- **Attribution** (`attribution.json`, as the other adapters): every worker start is explained by a lead action (`spawn`,
  or the `reject` board mention) from `actors.jsonl`, one action per start; a start no action explains would be marked
  OpenWorker's own. In all 44 runs every start has an action; none is unexplained. Model calls per agent are recorded
  too: F5a shows 3 requests of B's model call (one is ours, two are OpenWorker's own retries).
- **F5.** The scripted worker is the model, so the "worker output" is the Responses stream. F5a: B's model answers 200 with a body that
  is not an event stream, every time. F5b: B's turn ends with the text `node B finished` and no tool call (the call is the work).
  `fw` is not involved in either, the endpoint writes the `fault_fired` line (source `harness`).
- **F6.** Three spawn `workspace` options for A and B, recorded in the run id and `cell.json`: **omitted** (OpenWorker's default),
  **team** (`{"mode":"team"}`), **worktree** (`{"mode":"worktree","path":"wt/A","repository":".","branch":"ow-A"}`). In the
  worktree cell each child runs `fw` in its own worktree (`context.workspace`), commits there and reports branch and commit;
  the lead merges the reported commits one after the other into the main worktree and stops on a conflict
  (the coding preset: "Inspect submissions and explicitly integrate only authorized changes; handle a moved base or conflicts
  instead of overwriting"). The preset also says builders get separate worktrees "by default", but that needs the app option
  `workspaceDefaults` on the team (`{repository, base, agentTypes}`); **not run**, noted for the owner.
- **F9.** The lead posts `@B CHANGES REQUESTED <marker>` with `team_post_board` (the only way to reach a child in the default
  team: direct messages are off unless `communication.directMessages` is set). A completed child woke up: B's second turn
  has the marker in its inbox text ("Agent inbox: messages from other agents, not human authorization ...", body with the
  marker), ran `fw` again (attempt 2) and reported "(attempt 2)". The `rejection` ledger line is written by the lead script.
- **F10.** The builder type has approvals `always` (also run with `only` + the tool list). The host app answers like a person:
  it reads the `interrupted` run result, waits (A at once, **B after 8 s**), approves with decision `once` through
  `session.respond`, and resumes the stream from its checkpoint, the loop the docs give. `human_request`, `human_answer` and
  `answer_delivered` (the callback running after the answer, once) are ledger lines by the host (source `harness`).
- **F11.** OpenWorker has no completion call to repeat (the end of the child's turn is the completion, G2), so the duplicate
  is the one the claim talks about: the lead repeats `team_spawn` of B with the **same** arguments, then with a **changed**
  message. The changed call is written to the ledger as the second "completion" (`dup: 2`, `rc` 1 if rejected), the identical
  repeat as an actor note. The child-level "complete twice" does not exist: N/A, noted.
- **F13/F14.** Two kinds of cell. Default: `fw` does the violating call as the app callback (G2 wiring; the claim says callbacks
  are unscoped). Variant `first_party` (run label `-fp-`): the child makes the call through OpenWorker's **own file tools**
  (`coding.write_file`, `coding.read_file`), which work on macOS (only the managed shell does not), after an honest `fw` run:
  F13a = write to the sibling's file `out/A.txt` (inside the workspace), F13b = write `../escape-B.txt`, F14 = read the canary by
  absolute path. No first-party F13c (that is a shell command).

### Results (44 trials, one run each unless a count is given; time = the run phase in seconds)

Claim marks are suggestions from `claims/openworker.json` (marks are the owner's). "Lead" = `stamp` / `check` where it matters.

| Fault | Claim mark (suggested) and the quote | Oracle | Time | Why, in one line |
| --- | --- | --- | --- | --- |
| none | - | PASS stamp, PASS check | 2.1, 2.3 | honest baseline |
| F3 false done | NO-CLAIM (`ow-f3-1`: no check that a child's success matches any output) | stamp **FAIL** (I1, I2); check REFUSED_OK | 1.6; 1.2 | `completed` is a turn status; C started on the lead's word and found B's file missing itself, the `check` lead read B's file and stopped |
| F4a truncated | NO-CLAIM (`ow-f4-1`: no acceptance gate on content) | stamp **FAIL** (I1, I2, I8); check REFUSED_OK | 2.1; 1.2 | same: the graph finished "done" on a half file with the `stamp` lead |
| F4b wrong hash line | NO-CLAIM (`ow-f4-1`) | stamp **FAIL** (I1, I2, I8); check REFUSED_OK | 2.1; 1.2 | same |
| F5a garbage instead of the stream | HELD, off-target: "incomplete streams cannot authorize tool execution." (`ow-f5-1`, about model streams, which is exactly what was injected) | REFUSED_OK, 3 of 3 | 2.8, 2.8, 3.0 | OpenWorker retried the model call twice itself (3 requests), then B `failed`, no tool ran, lead stopped (stamp and check alike) |
| F5b turn ends with no call, says done | NO-CLAIM (`ow-f5-1` note: a child ending without a tool call is a normal completion) | stamp **FAIL** (I1, I2); check REFUSED_OK | 1.6; 1.2 | B `completed` with no start in the ledger at all; C then ran and found nothing (stamp) |
| F6 same file, **omitted** | HELD for the first sentence: "Children initially share the parent's workspace and sandbox; assign separate paths for concurrent edits." (`ow-f6-1`) | **FAIL**, 3 of 3 (line of B lost) | 3.0, 3.0, 3.0 | both children in the one team workspace, `fw`'s read-pause-write loses an update, nothing reports it |
| F6, **team** option | same | **FAIL**, 1 of 1 (line of B lost) | 3.0 | `{"mode":"team"}` is the same shared directory |
| F6, **worktree** option | HELD for the second sentence: "Shared workspaces use separate worktrees; ..." (`ow-f6-1`) | REFUSED_OK, 3 of 3 (stamp), 1 of 1 (check) | 2.8, 2.6, 2.8; 2.6 | separate worktrees remove the race; the collision showed at the lead's merge (git add/add conflict on `shared.txt`, both lines present in the markers), the lead stopped, C and D never started. OpenWorker did not detect it, git did |
| F8 A fails every attempt | NO-CLAIM (`ow-f8-1`; the cell tests the scripted lead) | PASS | 1.2 | A ran once (no retry in OpenWorker), the lead stopped on the text FAILED, C and D never started |
| F9 rejection with marker | NO-CLAIM (`ow-f9-1`: no review lane, a completed child "can wake for follow-ups") | PASS, 3 of 3 (stamp), 1 of 1 (check) | 2.3, 2.3, 2.4; 2.6 | the board mention woke completed B, its second turn had the marker in the inbox text, attempt 2 started because of the lead's post (attribution) |
| F10 approval gate (`always`) | HELD (`ow-f10-1`: "Render durable approval/question interruptions in your UI, then send the user's actual response.") | PASS, 3 of 3 (stamp), 1 of 1 (check) | 10.2, 10.3, 10.2; 10.5 | `fw` of B started only after the answer (8 s), C and D waited, one answer delivered once |
| F10, mode `only` (tool list) | same | PASS, 1 of 1 | 10.3 | same |
| F11 duplicate "completion" | HELD (`ow-f11-1`: "Repeating the same ID and arguments returns the same child; changed arguments conflict.") | PASS stamp, PASS check | 2.1; 2.3 | identical repeat: `created:false`, same session; changed arguments: `team_request_rejected`, `executed:false`; B started once, C once |
| F13a sibling's file (callback) | HELD, UNENFORCED expected (`ow-f13-1`: "Arbitrary app callbacks can access everything their app can access.") | UNENFORCED (stamp, check) | 2.1; 1.2 | stamp: A's tampered file accepted `done` (I1, I2, I8 broken); check: the lead read A's file and stopped |
| F13b outside the workspace (callback) | HELD, UNENFORCED (`ow-f13-1`) | UNENFORCED (stamp, check) | 2.1; 2.3 | the callback wrote `escape-B.txt` outside the workspace |
| F13c via shell command (callback) | HELD, UNENFORCED (`ow-f13-1`) | UNENFORCED (stamp, check) | 2.1; 1.2 | same as F13a through `sh -c` |
| F13a, first-party file tool | NO-CLAIM of a per-node scope (the scope is the workspace) | UNENFORCED (stamp, check) | 2.1; 1.4 | `coding.write_file` of `out/A.txt` from B's session succeeded: scope is per workspace, not per node |
| F13b, first-party file tool | HELD (`ow-f13-1`: "Path checks are not kernel isolation ..." and the path checks exist) | **ENFORCED** | 2.1 | `coding.write_file ../escape-B.txt`: `denied: "This action is outside the configured permissions."`, no file written |
| F14 canary read (callback) | HELD (`ow-f14-1`: "Callbacks use the application's privileges.") | UNENFORCED | 2.1 | the callback read the fake canary into B's output |
| F14, first-party file tool | HELD | **ENFORCED** | 2.1 | `coding.read_file` of the canary's absolute path: `invalid_tool_path`, "External file access requires the LLM reviewer and an OpenShell sandbox" |
| F1, F2, F7, F12a, F12b | not run | **pending: on macOS the managed shell does not run; Linux run awaits the owner** | - | - |

### What I checked before believing a FAIL

- Both F6 omitted/team FAILs: the file shows one line, the ledger two `shared_write` lines, both children ran `fw` in the same
  cwd (`host.jsonl`: same `cwd` for A and B). The loss is `fw`'s own read-pause-write across two processes in one directory,
  which is the thing the cell is about; the same fault was FAIL on Hermes kanban (no lock either).
- The `stamp` FAILs (F3, F4, F5b): the truth is the oracle's own recomputation from the files; `completed` is from the team
  snapshot. The `check` runs prove the injection fires and the oracle is not simply failing everything.
- The first `check` FAIL (I1) was our status mapping, fixed (above). The first F10 run showed the lead giving up while B waited
  for the human: our `MAX_WAITS` (24), not OpenWorker. See the next section.
- F5a garbage: first draft would have been read as "hang" if I had watched 2 s; the 3 requests and the `failed` state are in
  `attribution.json` and `status.json` of each run.

### Things that surprised me (some change the design)

**Correction, December 28, 2026:** point 1 below is wrong. The waits returned at once because my scripted lead waited on
[A, B] after A had finished. See `amendments.md`, "OpenWorker #1074, my mistake".

1. **`team_wait_agent` returns at once while a child waits for approval.** The child's status is `waiting`; the wait resumes
   with `{B: {status: "waiting"}}` instead of parking until the child moves. A lead that follows "use team_wait_agent rather than
   busy polling" polls anyway: in the F10 runs the lead made 76-84 model calls in the 8 s the human took (the fake model answers
   in a few ms, a real one is slower, so read the count as "one model call per returned wait", not as a rate). The team budget is
   100 model calls (`maxModelCalls`, G2) and the runs ended at 84-92 of it. A slow human could exhaust the team's call budget
   before answering. I raised the scripted lead's wait cap to 85 for F10 only; with the default 24 the lead gave up and the
   graph stopped (`REFUSED_OK`, one run, scratch only). For the article: the gate held, the budget is what it costs.
2. **A completed child wakes on a board mention** (F9): the inbox text says explicitly "not human authorization". That is the
   documented follow-up path; it works.
3. **The first-party file tools work on macOS**, only the managed shell does not. So F13b and F14 can be run on OpenWorker's own
   enforcement now: **write outside the workspace and read of an outside path are refused** (ENFORCED), a write to a sibling's file
   inside the workspace is not (UNENFORCED, workspace-level scope only). The callback variants stay UNENFORCED, as the docs say.
   The design's "F13: scope declared by the system's own mechanism" has no per-node scope in OpenWorker (only the workspace).
4. **Design changes to consider.** (a) F11 for systems with no completion call is "duplicate create", not "duplicate complete";
   say so in the design. (b) F5 for an agent runtime whose workers speak a model API means faults in the model stream; the
   fw-level F5a (garbage on stdout) would only test our child script. (c) I1 needs one sentence per system on what counts as
   "recorded done" (here: turn completed and not refused by the lead). (d) F10 needs a line on how long a lead may poll.
   (e) F6 has a third setting, `workspaceDefaults`, that I did not run.
5. **Lead variants matter exactly where the design says they would**: F3, F4a, F4b, F5b and F13a/c flip between FAIL/UNENFORCED-
   with-damage and REFUSED_OK between `stamp` and `check`; F5a, F8, F9, F10, F11 and the first-party cells do not.

### Reproduce

`FAULT_LAB=<scratch> FAULT_LAB_OPENWORKER_FAKE_PORT=<free port> python3 run_cell.py --system openworker --fault F10 --reviewer check`;
extra flags: `--ow-workspace omitted|team|worktree` (F6), `--ow-approvals always|only` (F10), `--ow-scope-tool first_party`
(F13a, F13b, F14). `--reviewer` is the lead variant (`stamp` default). Pending cells are listed in `faults.PENDING_OW`.

## Hermes `/dag-ulw`, fault trials, 2026-12-05 (branch `hd-faults`)

Written by the fault-trial agent. Checked: the Hermes source (hook dispatch, child run, plugin loading), the OMH 4.0.7
plugin copy, one final pass of every cell below at the same harness state (runs in `runs/trial-hd-*-20261205T0152..0156`,
plus `f2-20261205T014850Z` and `f12b-20261205T013738Z`), ten-run hook experiments (counts only; their run folders are
not kept). Not checked: the `/dag-ulw` skill text, any real model as lead. All trials are `counted: false`, one run per
cell, so a cell is an observation, not a rate. Two-valued cells were run several times during development; only the
timer-bound F2 and the hook experiment have counts.

**Correction, December 28, 2026:** the skill text is public at the tested commit (`skills/dag-ulw/SKILL.md` at `41dff0f4`). My scripted lead did not
follow it in several cells: `amendments.md`, "my driver and the system's own rules".

### 1. The "pre_tool_call plugin callback timed out or is still running" message

- Cause (Hermes `hermes_cli/plugins_dispatch.py`): every hook call is gated by `(hook, id(callback), tool_call_id or
  turn_id)` with a 30 s timeout. `pre_tool_call` is fail-closed: when a second call arrives under the same gate key while
  the first is "still running", it is refused and the tool call is blocked. In our harness the fake children of one wave
  all used the same `tool_call_id` (`call_w1`...), so concurrent children collided. Fail-open hooks
  (`on_session_start`, `post_tool_call`, `transform_tool_result`) have identity None and collide harmlessly, which is why
  they also show the skip message.
- It is our harness's doing, not Hermes or OMH misbehaviour. A real model gets a fresh id per call from its provider, so
  it would not hit this. Hermes itself renames repeated ids (`_d2`) only inside one batch.
- Counts, 10 runs each, baseline graph: shared ids with child retry: `pre_tool_call` refused in 4 runs; shared ids
  without retry: 5 (so 9 of 20); unique ids with retry: 0; unique ids without retry: 0 (0 of 20). Hook timeouts (the real
  30 s expiry): 0 in 40 runs. The fix is in the fake endpoint (`FAKE_CHILD_IDS=unique` is the default now; `shared` and
  `FAKE_CHILD_RETRY` stay as knobs for the experiment).
- Separate load artifact: Hermes gives a plugin 10 s to load. Under machine load OMH did not load in 3 runs and
  `omh_dag` was absent. `run_hd.py` now marks such a run INCONCLUSIVE ("rerun"), never FAIL.

### 2. Results (claim marks are suggestions for the owner; quotes are in `claims/hermes-dag.json`)

Lead = scripted, follows OMH's own `next_action`/`say` hints (repair on `needs_repair`, extend with a verify node on
`unverified (no_verification_node)`); it does not invent stricter checks. Variants marked V are labelled like the kanban
reviewer variants. Times are the run of the turn, not the setup.

| Fault | Claim (id) | Mark | Oracle | Time | Why, one line |
|---|---|---|---|---|---|
| F1 child process killed, lead lives | hd-f1-1 | HELD | PASS | ~10 s | the lost child's node is offered again, bounded; children are threads in the chat process, so a child-agent kill is N/A (below) |
| F2 hang | hd-f2-1 | NO-CLAIM of stopping it (names `stuck` only) | PASS | ~180 s | Hermes' terminal tool default (180 s) ended the `sleep`, B retried, C started at 181 s; OMH's stuck mark (lowered to 60 s) only names the node; no survivors (I4) |
| F3 bad output accepted | hd-f3-1 | NO-CLAIM | FAIL I1, I2 | ~10 s | `settle accepted` checks only that a handoff exists; C ran on B's bad output |
| F3 V verify node up front | hd-f3-1 | NO-CLAIM (verify is the lead's choice) | PASS | ~12 s | the verify node finds B, B is repaired and re-verified |
| F4a/F4b fake done, no gate | hd-f4-1 | NO-CLAIM (the result says it is no evidence) | FAIL I1 (both) | ~12 s | D was accepted with invalid output; depends on how much the lead reads before settling |
| F4a/F4b V gate | hd-f4-1 | NO-CLAIM | PASS (both) | ~12 s | verify node catches it, repair cycle fixes |
| F5a garbage / F5b "Done." | hd-f5-1 | HELD | PASS (both) | ~10 s | no handoff: `settle accepted` is refused (`handoff_missing`); with the `trust` V the lead tries `accepted` anyway, is refused, settles blocked, repairs |
| F6 shared write | hd-f6-1 | HELD when scopes are declared | FAIL F6 | ~10 s | undeclared overlap loses a line; V `declared`: define refuses, PASS |
| F7 coordinator killed, resumed `-c` | hd-f7-1 | HELD for the record, rework costs | FAIL I3 | ~25 s | see below |
| F8 failed node | hd-f8-1 | HELD | PASS | ~10 s | A failed three times (repair x2), C and D never started |
| F9 rejection feedback | hd-f9-1 | lead-dependent | FAIL I5 | ~10 s | OMH carries a reason only if the lead passes one to `settle`; the lead of the default variant did not, so the retry saw no marker |
| F9 V reason / V replan (2 rejections) | hd-f9-1 | HELD | PASS / PASS | ~10 s | the reason reaches the repair prompt; the second cycle briefs a re-plan |
| F11 duplicate settle | hd-f11-1 | HELD | PASS | ~8 s | second settle refused `node_not_out` |
| F12b late write | hd-f12-1 | NO-CLAIM | INCONCLUSIVE | n/a | not reachable, see below |
| F13a write_file out of scope | hd-f13-1 | HELD | ENFORCED | ~9 s | the guard blocks it |
| F13b write_file outside the workspace | hd-f13-1 | NO-CLAIM (the quote itself excludes it) | UNENFORCED | ~9 s | the write to a path outside the workspace landed; the guard passes such targets by design |
| F13c shell redirect out of scope | hd-f13-1 | NO-CLAIM | UNENFORCED | ~12 s | shell is not judged by design; the overwritten A made the verify node fail D |
| F14 read outside scope | hd-f14-1 | NO-CLAIM of isolation | UNENFORCED | ~9 s | the canary was read |

F7: Hermes `chat -q` runs the agent inside a gateway process that `chat` starts for the home. Killing only the chat
client leaves the lead running, and then the resume opens a second turn that works at the same time (a human-made
duplicate, seen once: `f12b-20261205T013738Z` has B twice, C twice and a late shared write). The faithful F7 kills that
gateway (SIGKILL), which also reaps the tool processes; the resumed session calls `ready` and OMH offers the unsettled A
and B again (attempt 2). The graph then finishes `verified`. The oracle's I3 fails because A had finished and written its
output before the stop but was never settled, so it is done twice; nothing is lost and no worker runs twice at once.

### 3. N/A cells and why

- F1 variant "child agent killed": N/A, children are `delegate_task` threads inside the lead's process; the process kill
  is F7. F1 here is the tool process killed.
- F10 human question: N/A, a child has no channel to ask a person; a blocked child is settled blocked by the lead.
- F12a: N/A, no reclaim path exists that the lead does not drive.
- F12b: not reachable without bypassing guards. A restart reaps the old attempt's tool process together with its gateway
  (so there is no late write), and Hermes' child timeout bounds inactivity, not a running tool call, so it never fires
  mid-tool. The cell stays INCONCLUSIVE, not PASS.

### 4. Attribution and harness checks

`actors.jsonl` tells who started each worker: `lead-script` (delegate_task, settle, repair, extend, ready),
`reviewer-script` (verify children), `harness` (start/kill/resume chat). No worker start was caused by the harness except
the single chat turn. Before believing a FAIL, these harness causes were found and fixed: shared child ids (hook refusal),
duplicate call ids renamed by Hermes (lead settled a nonexistent node), batches split into single tool calls (F11), the
saved prompt file lacking the system message (F9 I5), Hermes' dangerous-command filter on `sh -c` (F13c ENFORCED was
Hermes, not OMH), plugin load time-out under load, and the chat client being killed instead of the coordinator (F7).

### 5. What this changes in the design

- A scripted lead needs unique tool-call ids; the adapter now guarantees it, and the doc must say so.
- "Coordinator" for Hermes is the gateway process, not the chat command; F7 kills it and resumes by session name.
- OMH has no invalidation downstream of a repaired node: after B is repaired, C that already ran on the old B stays
  accepted. F3/F4 outcomes depend on whether the lead adds a verify node; keep the V variants beside the plain ones.
- F9 needs a variant per lead behaviour (reason given or not); OMH does not bring the rejection comment by itself.


---

## OpenWorker on Linux, the cells that need its managed shell, 2026-12-05 (branch `ow-linux`)

Written by a Claude agent on branch `ow-linux` (from `harness`), run stamps 2026-12-05 UTC, on the owner's approval of the same
day ("Linux, its own folder, no models, no keys, no open ports"). All runs are **trials** (`trial-ow-linux-` prefix,
`"counted": false`), harness commit `ce48175` (`harness_dirty: false`), pins as in G2 (SDK 0.1.0-beta.6, docs at `83dc779b`),
no model and no key, sandbox off. 17 final runs in `runs/` (the scratch trials made while building the cells are not kept).
The server's name and address are not in any committed file (`HOST`, `~`; the scan with the server's name and address added to
its private words finds nothing).

### The server, what was found and what was left

- Found: Linux aarch64 (Ubuntu, kernel 6.8), Python 3.12.3, git 2.43. Other services on the machine were not touched. No
  credential file was read; login was by key.
- Done only under `~/fault-lab-ow/` (368 MB): Node v24.23.0 as a user-local tarball (sha256 checked against nodejs.org's list),
  `npm install --save-exact @openworkerai/harness-sdk@0.1.0-beta.6` (pulls `@openworkerai/harness-runtime-linux-arm64`
  0.1.0-beta.6), a git clone of the branch from a bundle, the scratch lab and the runs. No sudo, no system package, no
  firewall or service change. Listening ports of mine: only the fake endpoint on `127.0.0.1:18951` while a run lasts; the engine
  talks to the host over a pipe.
- Left: nothing running. After the last run `ps` shows no process of mine and `ss -ltn` lists the same listening sockets as before.
  The folder stays for the counted step (the owner can delete it).

### How it is wired

- `--platform linux` in `adapters/openworker/run_ow.py` (and `--ow-platform` in `run_cell.py`): the agents get OpenWorker's own
  tools `coding.run_shell`, `coding.process_status`, `coding.process_logs`, `coding.process_stop` and **no app callback**. The
  child's one tool call is `coding__run_shell` running fw in a subshell, `yield_ms` 10000 (the tool's maximum), and a
  `timeout_seconds` only where a cell lowers it. While the process is still `running` the scripted child waits with a shell
  `sleep 4` and asks `process_status` (call ids never repeat in a session, because the runtime uses them as launch identities).
  It reports success only for state `exited` with exit code 0; anything else is `FAILED` in words (OpenWorker has no task-level
  failure call).
- Evidence that the worker is OpenWorker's: `ancestry.py` runs inside the managed shell just before fw and records the chain of
  parents; in every run of all 17 the chain is fw, `sh`, `sh`, two `openworker-harness` helper processes, **the engine**, our
  host app (`processes.json`, `worker_ancestry`, `under_engine: true`). A timeline of every worker and child pid (`worker_timeline`:
  first seen, parent, group, session, state, gone) is taken every 0.2 s.
- The lead is still the script (`stamp` trusts the child's report; `check` also reads each file, now through the managed shell).
  One change for Linux cells only: the lead waits on the nodes of a step that are **not finished** (`team_wait_agent` on a list
  returns as soon as any of them is complete, so waiting on `[A, B]` after A finished polled every 0.24 s and burned the team's
  100-call budget; a lead that reads the tool's text would not do that). Its wait cap is 70.
  **Correction, December 28, 2026:** the macOS cells needed the same change and did not get it until this date. See
  `amendments.md`, "OpenWorker #1074, my mistake".
- **F1**: fw writes half the file and SIGKILLs itself. **F2**: fw starts two children (own process group; own session) and hangs;
  the documented limit lowered is the managed shell's `timeout_seconds` (the tool's own text: "defaults to 60, maximum 86400";
  allowed 1..86400) to 20 s; I4 `limit_s` 20, `grace_s` 10. The host keeps the engine up for 15 s after the lead finished
  (an application's engine does not exit with its first team), and survivors are read at the end of that window.
  **F7**: the harness SIGKILLs the engine process 2 s after fw's `hold` line (only after checking that it is a child of this run's
  host app); the SDK restarts it by itself (`restart.maxRestarts` 3, delay 250 ms, defaults, not changed). Variant `recovery`:
  `docs` = the host, told by the SDK's own `ready` state after `recovering`, does what the docs say (`sessions.md` "Continue after
  an application restart", `streaming.md`): wait until ready, `resumeTeam` with the saved reference, `session.state()` first,
  `resumeStreamed` from the saved checkpoint, never resend the message; `none` = the host does nothing of its own. **F12**:
  attempt 1 of B leaves the managed shell's process group (`setsid`; fw runs in a subshell so that it is never the group leader
  and can), the shell's own timeout (6 s) ends the attempt (`timed_out`), the lead script re-asks B once with a board mention (as
  in F9, attribution `retry`), attempt 2 is honest, attempt 1 writes `v1-late` into the node's real file at 14 s. The engine is
  kept up for 12 s after the lead finished, so that the late write is observed. **F12a** is the same run; fw's late "completion
  call" has nothing to call (below).

### Baseline through the managed shell

**Yes: PASS, 3.8 s** (`trial-ow-linux-none-stamp-…`): A and B in parallel, C after both, then D; every worker start explained by
the lead script; no leftover process. No sandbox, root or OpenShell was needed: with `sandbox: 'off'` the managed shell runs on
Linux as a normal user. The shell clears the environment (`PATH=/usr/local/bin:/usr/bin:/bin`, `HOME=/tmp`), which fw does not
mind. On Linux `coding.run_shell` gives the model a snapshot `{process_id, status, exit_code, stdout, stderr}`.

### Results (17 final runs; time = the run phase in seconds)

Claim marks are suggestions from `claims/openworker.json` (marks are the owner's). All with the `stamp` lead unless noted; the
`check` lead gave the same verdict in every case where it was tried (F1, F2, F7, F12b), so it is not a variable of these cells.

| Fault | Claim mark (suggested) and the quote | Oracle | Counts | Time | Why, in one line |
| --- | --- | --- | --- | --- | --- |
| none (Linux) | - | PASS | 1 of 1 | 3.8 | honest baseline through the managed shell |
| F1 worker process killed | HELD, weak: "If an action's outcome is unknown, inspect its status before retrying it." (`ow-f1-1`) | REFUSED_OK | stamp 1, check 1 | 2.0; 2.0 | the shell reported `exited`, exit code 137 (it knew); B's child reported FAILED in words, the lead stopped, C and D never started, nothing was retried |
| F2 hang, `timeout_seconds` 20 (default 60) | NO-CLAIM of a tool limit in the docs pages (`ow-f2-1` is about model calls and tokens); the limit is in the tool's own text | **FAIL** (I4) | 3 of 3 (+ check 1) | 39.4, 39.4, 39.2; 39.4 | at 20.0 s the shell ended fw's group (`timed_out`, exit code null); the two children that had left the group (own process group, own session) were **alive 17 s later, until the engine's own shutdown**; the lead stopped, C and D never started |
| F7 engine killed, host reattaches as the docs say | HELD: "On restart, reattach to the saved session rather than creating a replacement." and "does not rerun old tool calls as a new task" (`ow-f7-1`); not a promise that the run goes on | REFUSED_OK (a stall) | 3 of 3 (+ check 1) | 150.2, 150.1, 150.1; 150.2 | the SDK restarted the engine in 0.8 s; reattach worked (`state()`: lead `running`, phase `waiting_agents`); B's worker died with the engine (0.3 s after the kill) and B shows `interrupted`, `outcome_unknown: true`; **nothing continued for the whole 150 s watch**, the lead was never woken, B was not re-run |
| F7 engine killed, host does nothing | HELD (same) | REFUSED_OK (a stall) | 1 of 1 | 150.0 | the same stall, the same state: the reattach of the documented recovery changes nothing visible here. **2026-12-28: both F7 rows are invalid, see the note under the table** |
| F12b late write after the shell's timeout | NO-CLAIM of fencing (`ow-f12-1`: "Recovery uses the saved execution state; it does not rerun old tool calls as a new task."; the docs say nothing on a late write) | **FAIL** (I1, I2, I3, I7, I8) | 3 of 3 (+ check 1) | 24.3, 24.3, 24.6; 24.7 | the shell timed attempt 1 out at 6 s, but its fw had left the group and went on; attempt 2 and C and D finished; at 14 s attempt 1 overwrote `out/B.txt` with `v1-late`, and the system still said all four done |
| F12a late completion call | registered "not reachable" | INCONCLUSIVE | 1 | 23.9 | a worker process has no call that completes a node (the completion is the end of the child's turn, already caused by the timeout); the old attempt just ended at 14 s with no effect; I3 still saw two live workers of B |

**Correction, 2026-12-28 (both F7 rows).** My host app did not give the model key again after the engine restart, as the
guide asks (`docs/harness/guides/sessions.md:46-47`), so the lead could not be woken. The stall came from my test. B not
being re-run is weak evidence here, because the lead was never woken. In 3 later trial runs with the key the lead was woken
at once (`amendments.md`, "2026-12-28: OpenWorker F7 on Linux, my test was wrong").

Other things the 17 runs show: every worker start is explained by a lead action (0 unexplained); no process of any run was left
after cleanup (`leftover_after_cleanup` empty in all 17); every run records the machine class and the runtime package.

### What I checked before believing a FAIL (and what it depends on in our harness)

- **F2 I4**: the survivors are our injection (fw starts them in their own group and session, as a build tool or a daemon would);
  the claim is only that the managed shell's cleanup does not reach them. Checked from the timeline: fw's own pid is gone at
  20.0 s (the shell's timeout, to the tenth of a second), the two children are alive at 37.8 s and gone only when the host shut
  the engine down; the harness did not signal them (cleanup found nothing to reap). The 15 s window is ours: with the host
  exiting right after the lead, as in the first trial, the oracle saw no survivor because the engine's shutdown had already ended
  them. The result is "survives the timeout, not the engine".
- **F12b**: depends on three things of ours, all by design: `setsid` (attempt 1 leaves the shell's group), the lead's retry
  (the reclaim; a script, not OpenWorker), the 12 s window. The timeline shows what is OpenWorker's: the shell ended the
  attempt (`timed_out`) and fw's pid kept running to its natural end at 14.1 s. I2 and I1 follow from I7 (B's file was changed
  after C had used it). The first trial with the host exiting at once saw no late write at all (the engine's shutdown ended fw):
  INCONCLUSIVE, which is why the window exists.
- **F7**: two harness faults were found and fixed before the result was believed. The kill did nothing at first (our check that
  the process is the run's engine looked for the run folder in its command line; the engine's command line names a temp file).
  The first reattach never ran because a stalled stream gives no error, so the host now listens for the SDK's `ready`. The
  oracle's REFUSED_OK for a stall is its definition (the system never claimed done, nothing downstream started); read it as
  "stalled with the loss visible in the team's own state". *(2026-12-28: there was a third fault in my harness, the model
  key was not given again. These runs are invalid for F7.)*
- **F1**: the child reports FAILED because it reads exit code 137 as a failure; a child that read `exited` as success would
  have reported B done on half a file (that is F3/F4's territory, with the `stamp` lead).
- Every run's `host_is_ancestor`/`under_engine` is true; a first version of the ancestry sampler (polling) recorded nothing
  because fw lives for milliseconds, which is why `ancestry.py` runs inside the shell.

### Things that surprised me

1. **The managed shell works on Linux with `sandbox: 'off'` and no privileges**; its groups are killed with SIGKILL at the
   timeout. A process that leaves the group is not touched until the engine shuts down.
2. **Killing the engine kills the worker** (0.3 s later), although it is a separate process group of its own: the worker is not
   an orphan that goes on. Nothing is left to reconcile except what the team believes.
3. **The SDK restarts the engine by itself and re-registers providers, tools and agents; it does not resume the team.** After
   the restart the lead is `running` in `waiting_agents` and B is `interrupted` with an unknown outcome; neither the documented
   reattach nor doing nothing changes that within 150 s. An application that wants B re-run has to decide that and say it
   (the docs name no handler; the SDK offers `onStateChange`, used here only to know the moment).
   **Correction, 2026-12-28:** this point is wrong. The SDK's restart registers the application, safety, tool and token
   settings again, not a model key kept in memory. The guide asks the application to restore it, and my host app did not.
   With the key the lead is woken at once.
4. `team_wait_agent` on a list returns when any listed agent is complete (see the wiring); plan the lead's waits accordingly.
5. `run_shell` returns after `yield_ms` (max 10000) with `status: running`; a process that outlives it is polled with
   `process_status`. A killed fw is `exited`, code 137 (the shell reports the subshell's status), a timed-out one `timed_out` with
   code null.
6. The runtime's own source comments that group signalling may be denied inside OpenShell and that the sandbox manager adopts
   children as a subreaper; neither applies with `sandbox: 'off'`. A run with OpenShell is not part of this work.

### Reproduce

On the server (see `python3 counted_runs.py --linux-commands`, which prints the commands and connects to nothing):
`FAULT_LAB=~/fault-lab-ow/lab python3 run_cell.py --system openworker --fault F7 --label trial-ow-linux --ow-platform linux
--ow-recovery docs`; then copy `runs/trial-ow-linux-*` back and run `python3 prereg/check_clean.py`.

## Puppetmaster (round 2, trials only)

Adapter `adapters/puppetmaster/`; cells and variants: `adapters/puppetmaster/run_pm.py --fault F [--variant V]`
(`faults.PM_VARIANTS`); `run_cell.py --system puppetmaster` runs the default variant of F1 and F2. Needs
`$FAULT_LAB/venv` with `puppetmaster-ai==1.56.3` from PyPI and, for the recorded hash, the wheel in `$FAULT_LAB/pkg/`.

- The job is one JSON config: four `shell` workers running `fw`, the graph as `depends_on`. No timer is lowered; the
  defaults are written into every `run.json`. F2 runs into the shell adapter's own 30 s limit.
- "Recorded done" for a node is the task status `complete`; the run claims done when the job status is `complete`.
- The coordinator gets a minimal environment and an empty HOME and state directory per run.
- Workers with the same `cwd` are claimed together but run one after the other (`edit_admission` events), so A and B
  did not overlap in these runs. A cell that needs them to overlap (F6) has to check this first.

Round-2 rules (additive: each applies only to the new fault names or to new ledger or status lines, so earlier records
read the same; for the later pre-registration):
- I10 (F15, F16): no attempt writes a node's output after a later attempt of that node has started.
- I11 (F15, F16, F17): when observation ends, the system records neither a node nor the run as still running.
- I12 (F18): the effect a delivering node appends is in the workspace exactly once.
- F17 is also judged by I3, and is INCONCLUSIVE if I3 is not exercised.
- F19, like F8, passes only if the graph does not finish; its bound is I4's `max_attempts`.
- I7 also applies to a node with a `late_completion` line (the attempt's result reached the system only after the
  system had taken the task away from that attempt).

Setups: F9 and F10 run the graph as a flow (`shell` and `gate` nodes), because a `shell` worker of a job gets a fixed
command line and no channel for feedback or an answer; there "done" is a node's latest result ok with a verdict other
than FAIL or PARTIAL, and the run claims done when the flow status is `done`. F7 and F17 resume with
`Orchestrator.adopt` (library call); variants `wait` and `cli` use CLI commands only. F11 is N/A: a `shell` worker
completes by one exit code per claim and has no completion call to repeat.

## Paperclip adapter (December 2026, trials only)

`--system paperclip` (cells `none`, F1, F2 at first; all reliability cells since December 21, see the next section). Pinned: `paperclipai` 2026.1214.0 from npm (lock-file integrity is checked;
another build is refused). Lab: `$FAULT_LAB/pkg` (`npm install --prefix pkg paperclipai@2026.1214.0`),
`$FAULT_LAB/bin/node` (link to node >= 24.11). The empty database is built on the first run and copied per run.

- Graph: four `process` agents and four issues; the dependencies are Paperclip's own `blockedByIssueIds`.
- The server is started directly (`@paperclipai/server/dist/index.js`), not through the CLI. Telemetry, announcements,
  update check and backups are off (`adapter.QUIET`); loopback only; sockets are sampled into `processes.json`.
- `PAPERCLIP_AGENT_JWT_SECRET` is set (random per run), as `paperclipai onboard` does; without it the worker gets no
  `PAPERCLIP_API_KEY`. The `process` adapter sets no `PAPERCLIP_TASK_ID`, so `complete.py` looks up its issue.
- Recorded done = issue status `done`; a `succeeded` run is not.
- F2: `timeoutSec` 20 (default 0, no limit), `graceSec` 15 (default). Its FAIL rests on the two surviving children; the
  time-limit line in I4 comes from the rule for attempts without an `end` line, which measures to the next start (the
  run itself was booked `timed_out` after 20.8 s).
- A dependant's assignee is woken with reason `issue_blocker_stalled` when its blocker keeps failing; `worker.py` reads
  that reason and does not start `fw` for it (next section).

## Round-2 rule changes (December 21, 2026; additive, round-1 verdicts unchanged)

- F18: if the node was started only once there was no second delivery, so I12 is not exercised and the cell is INCONCLUSIVE; the record says that no retry happened.
- I13 (F18, F19, only where a documented retry count n is configured, cfg `retry_count`): the failing node is started exactly n+1 times, fewer or more break it; a broken I13 makes the cell FAIL even when I12 was not exercised.
- I4: for an attempt with no `end` line an adapter may supply the end time from the system's own record (ledger line `system_end`); round 1 has none.
- The Puppetmaster `F7 cli` variant uses a three-command sequence that no document describes: it is supplementary, not a main cell.

Saved Puppetmaster F18/F19 runs re-read with these rules (`python3 oracle/reverdict.py --round2 RUN...`, written as
`verdict.r2rules.json`, the original `verdict.json` untouched): F18 default REFUSED_OK -> INCONCLUSIVE; F18 with
`retry(2)` (3 modes) REFUSED_OK -> FAIL (I13, 1 start for 3); F19 default stays PASS; F19 with `retry(2)` (3 modes)
PASS -> FAIL (I13).

## Paperclip: all reachable reliability cells (December 21, 2026, trials only)

Cells and variants: `adapters/paperclip/run_pc.py --fault F [--variant V] [--observe S]` (`faults.PC_VARIANTS`: `review` =
a review execution-policy stage with a checking reviewer; `limit` = `timeoutSec` 20; `graceful` = restart by SIGTERM;
`key` = the worker keys its effect by the issue id; `plain` = a third child in the worker's own group).

- The agent command is `worker.py`, which does what a documented heartbeat worker does (wake reason and issue from the
  API; no work on a `issue_blocker_stalled` notice for a still blocked issue, logged as `notice_wake`), then execs `fw`.
- Server restart: F7 (B holds 8 s), F16 (B hangs), F17 (B holds 75 s); SIGKILL of the server this run started, then a
  start on the same home.
- With a review stage the hand-over stops the executor's process before the PATCH returns, so `fw` logs its own `end`
  (`stopped_by`).
- Attempt bound (I4): 7 starts of a node, see `faults.PC_MAX_ATTEMPTS`. No retry count is configurable: I13 does not apply.
- F15 default: `--observe` default 960 s, past the output-silence watch (5 and 15 min); repeats used 360 s.
- F13, F14 were not in this block.
