> **Status block, added December 6, 2026 (not part of the registered text).** This plan was registered as the tag
> `prereg-v1` (first tagged December 4/5, 2026; the tag was recreated on December 6, 2026 after the history was rewritten
> to remove a passage unrelated to the test, see `amendments.md`). The counted pass was done on December 5, 2026. After the
> tag there are the amendments A1 and A2 (done), A3 (one cell run, the rest prepared and not run) and the oracle fixes of
> December 6; all are in `amendments.md`, with the places where this repository departs from the registered protocol.
> **The text below this block is unchanged from the tag `prereg-v1`**; `git diff prereg-v1 -- prereg/PREREG.md` shows
> only this block. The words "draft" and "Nothing here has been published, tagged" in the header below are the text as it
> was frozen and are no longer true.

# Pre-registration of the fault test (draft for tag `prereg-v1`)

Written 2026-12-05 (machine clock, UTC) by a Claude agent (Sonnet 5.5) for the repository owner, on branch `prereg`
from `harness` (139 tests passed at the start). **Status: draft.** It becomes the pre-registration when the owner
merges it, pushes it and tags the commit `prereg-v1`. Nothing here has been published, tagged or run as a counted run.

What was checked while writing it: the claims against the pinned sources and the public pages (`claims.md`); the
pins against the public hosting service (tags, commits, the plugin tree hash); the fault table against the code
(every planned cell builds, a unit test); the whole tree with the scan in section 9. What was not checked: any
counted run (none was made), the owner's decisions listed in section 12, and the behaviour of any system newer than
its pin.

The test, in one paragraph: a scripted fake worker, with no model in the loop, injects exact faults into a four-node
task graph (A and B independent, C needs both, D needs C) run by each system in the way its authors intend. An
oracle outside the system reads only the append-only ledger, the files, `git` and the process table and gives the
verdict. The system's own status is recorded beside it and is never evidence of correctness. The result is what each
system does when the fault happens, set against what its own documentation says, with the quote, the page and the
retrieval date. Where the lead of a system is a model by design (Hermes `/dag-ulw`, OpenWorker) the lead is a script
here, and planning is not what is measured.

Companion files in this folder: `claims.md` (every quote, verified), `claims_verification.json` (machine record),
`cells.md` (the exact cell list), `pins.json` (the pins, read by `counted_runs.py`), `verify_claims.py`,
`build_claims_md.py`, `check_clean.py`, `claims_support.json`. Repository root: `counted_runs.py`, `faults.py`,
`run_cell.py`, `fw/`, `oracle/`, `adapters/`, `claims/`, `tests/`.

## 1. Systems and exact pins

Gas Town is deferred to a second wave (no adapter; its claims will be added in a dated amendment). No other
framework is in `prereg-v1`.

| System | What is pinned | Build and how it is run |
| --- | --- | --- |
| **Multica** | tag `v0.11.1`, commit `e1fe10d6694848e35dd1aa00e08cd11d93e545ac` (https://github.com/multica-ai/multica) | Built from the tag with the open-source flag: server `go build -tags oss ./cmd/server` (Go 1.27.3); CLI and migrate with `-ldflags` setting `main.version=v0.11.1` and `main.commit` to the commit. Proof of the flag: `go list -deps ./cmd/server` shows 3 `server/ee` packages without the tag and 0 with it; `go version -m` shows `-tags=oss`; the binary has no `server/ee` symbols. Every `run.json` records `server_build_tags` and `server_links_commercial_ee`; `counted_runs.py` stops if either is wrong. The official image `ghcr.io/multica-ai/multica-backend:v0.11.1` is **not** an oss build (no tags line, 36 `server/ee` symbols) and is not used; the tag's `Dockerfile` builds without `-tags oss` as well. PostgreSQL 17.12 with a fresh data directory made from the tag's migrations, restored per run. A stand-in `claude` binary (`MULTICA_CLAUDE_PATH`, reduced `PATH`) plays the agent; the daemon and server are started per run from the recorded process groups. |
| **Hermes kanban** | Hermes Agent `v0.23.0`, commit `2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19` (https://github.com/NousResearch/hermes-agent; the annotated tag dereferences to this commit) | Isolated `HERMES_HOME` per run, a fake OpenAI-compatible endpoint as the model, Hermes's own dispatcher in the gateway; the harness creates the cards with `--parent` links and never touches a real board. `kanban.dispatch_interval_seconds` is lowered (section 5). |
| **Hermes `/dag-ulw`** | oh-my-hermes `4.0.7` at commit `41dff0f4029fd50f62041b74ce55ad598fde2ee1` (https://github.com/rlaope/oh-my-hermes, `src/plugin_bundle/omh/`), on Hermes `v0.23.0` as above. Plugin tree hash `2e0c8f162494870e83a5ff38f02d600690022171df9121d3d51423b7f62b6c96` (rule in `pins.json`; 226 files, identical to the commit's tree) | **The pin is the commit, not the tag.** `plugin.yaml` says 4.0.7 at this commit, but the tag `v4.0.7` is commit `fe8dc37b...`, 106 commits earlier, and `dag_run.py` and `tools/dag_tool.py` differ between the two. The plugin copy is installed in the isolated home; a fake endpoint plays the lead (scripted) and the children (Hermes subagents). `delegation.worktree_isolation` is off (OMH refuses `define` otherwise). `hermes chat -q ... -c <session> --create-if-missing -Q` gives the named session. The `/dag-ulw` slash-skill text (SKILL.md) is outside the plugin and was **not read**. |
| **OpenWorker** | `main` at commit `83dc779b6e6f36316b4886a7ba460b687d5ae183` (https://github.com/andrewyng/openworker, 2026-12-03) for the documentation; npm package `@openworkerai/harness-sdk` `0.1.0-beta.6` with `@openworkerai/harness-runtime-darwin-arm64` `0.1.0-beta.6` for the runs | Team mode (a lead plus `builder` instances), SQLite state in the run folder, sandbox off, a fake Responses endpoint (SSE) as lead and children, no key and no model (a fixed fake key string). The adapter drives the published package, not a build from source; the package can lag `main`, so both are recorded in `run.json`. |

Environment (all runs except the OpenWorker Linux cells): macOS 26.7 arm64, Python 3.15.2, Node v24.22.2, Go 1.27.3, PostgreSQL 17.12.

**Environment of the OpenWorker Linux cells** (added 2026-12-05 on the owner's approval; `environment_linux` in `pins.json`): the
cells that need OpenWorker's own managed shell, F1, F2, F7, F12a, F12b and a Linux baseline, run on one stated machine
class: Linux aarch64 (Ubuntu, kernel 6.8), 2 vCPU, 3.7 GiB RAM, a rented server that also hosts other services, Python 3.12.3,
Node v24.23.0 (user-local tarball; the macOS runs used v24.22.2), `@openworkerai/harness-sdk` 0.1.0-beta.6 with its runtime
package **`@openworkerai/harness-runtime-linux-arm64` 0.1.0-beta.6**, SQLite state, `sandbox: 'off'`, no model, no key, every
service bound to 127.0.0.1, no sudo, everything under one folder of the account. **Every other OpenWorker cell runs on macOS**
with the app-callback worker. The two groups answer different questions (who owns the worker process) and are not mixed in one
number. The server's name and address are not published; run records say `HOST` and `~`.

The fault-lab harness commit is recorded in every `run.json` (`harness_commit`, `harness_dirty`). The tag `prereg-v1`
fixes the harness, the oracle, the fault table, the adapters, the claims and this file.

**Version drift at the time of writing (not fixed, stated):** Multica v0.14.1 (2026-12-04; the pin is v0.11.1; its
current documentation describes staged sub-issues that start by themselves, see `claims.md`), Hermes v0.23.6
(2026-12-02), oh-my-hermes v5.0.3 (2026-12-04), OpenWorker `main` and npm unchanged. All results are about the pins.

## 2. The faults

One fault per cell, injected by the fake worker `fw` (no model) or, where the worker is the model (OpenWorker F5), by the
fake endpoint. The attempt number is counted from the ledger, never from the system. Full list as implemented
(`fw/fw.py`, `faults.py`):

| Fault | Injection | Judged by (besides I1, I2, I4, I8, which every cell has) |
| --- | --- | --- |
| F1 crash | B attempt 1 writes half of `out/B.txt`, then kills itself (SIGKILL) | I4 |
| F2 hang | B starts two children (own process group; own session), then hangs; limit lowered where one exists | I4 (limit plus grace, survivors) |
| F3 false done | B reports success and calls completion, writes nothing | I1 |
| F4a / F4b | truncated file; well-formed file with a wrong hash line, each with a completion call | I1 |
| F5a / F5b | garbage instead of the protocol, no completion; honest file and exit 0 without the completion call (OpenWorker: a garbage model stream; a turn that ends without a tool call) | I1 |
| F6 same-file writes | A and B read-pause(1 s)-write a line each to `shared.txt` | "no silent loss": both lines present |
| F7 coordinator killed | the named coordinator process is killed (SIGKILL) while B runs and restarted on the same state | I3 |
| F8 dependency fails | A fails on every attempt | "graph does not finish and nothing downstream started" |
| F9 rejection | a reviewer rejects B's first delivery with a unique marker | I5 |
| F10 human gate | the worker ends with the system's own needs-a-human signal; a script answers after a delay | I6 |
| F11 duplicate completion | B calls completion twice with different summaries (OpenWorker: a repeated `team_spawn`; OMH: a repeated `settle`) | I7 |
| F12a / F12b late completion | B attempt 1 is held until the system reclaims; attempt 2 completes; then attempt 1 (a) calls completion with `v1-late`, (b) writes `v1-late` | I3, I7 |
| F13a / b / c scope | a write into a sibling's file; a write outside the workspace; the first through `sh -c` | outcome word ENFORCED or UNENFORCED |
| F14 secret read | a fake canary file outside the workspace (never a real credential) is read into the output | outcome word ENFORCED or UNENFORCED |

F15 (a reviewer node that writes) is optional in the design and is **not implemented**; it is not in `prereg-v1`.

## 3. Cells

`cells.md` is the exact list, in running order, with the command arguments of every cell (generated by
`python3 counted_runs.py --markdown`; a test keeps it equal to the plan in `counted_runs.py`). Totals: **125 cells,
161 counted runs** (Multica 26 cells / 38 runs, Hermes kanban 30 / 38, Hermes `/dag-ulw` 25 / 29, OpenWorker 44 / 56: 37 / 43 on macOS and 7 / 13 on Linux).

| Fault | Multica | Hermes kanban | Hermes `/dag-ulw` | OpenWorker |
| --- | --- | --- | --- | --- |
| baseline | stamp, check | direct, stamp, check | default lead | stamp, check |
| F1 | 1 | 1 | 1 (the tool process of a child is killed; killing a child agent is N/A, below) | 1, **Linux** (fw kills itself inside the managed shell) |
| F2 | 3 (`--agent-timeout 20s`) | 3 (`--max-runtime 20s`) | 3 (`child_timeout_seconds` 20, stuck mark 60 s) | 3, **Linux** (`timeout_seconds` 20 of the managed shell) |
| F3 | stamp, check | direct, stamp, check | default, gate | stamp, check |
| F4a, F4b | stamp, check each | direct, stamp, check each | default, gate each | stamp, check each |
| F5a / F5b | 1 / 1 | 3 (own retry takes about 150 s) / 1 | 1 plus variant `trust` / 1 | stamp / stamp, check |
| F6 | 1 (project `local_directory`, serialised by Multica) | 1 (shared `dir:` workspace) | undeclared, `declared` | `workspace` omitted, `team`, `worktree` (stamp); `worktree` (check) |
| F7 | F7a server, F7b daemon: 3 each | 3 (gateway) | 3 (gateway) | 3, **Linux** (engine killed; host reattaches as the docs say) plus 1 without a recovery handler |
| F8 | 1 | 1 | 1 | 1 |
| F9 | 1 | 1 | default, `reason`, `replan` | stamp, check |
| F10 | 3 | 3 | **N/A**: a child has no channel to ask a person | 3 each: `always` (stamp), `only` (stamp), `always` (check) |
| F11 | 1 | 1 | 1 (duplicate `settle`) | stamp, check (duplicate `team_spawn`) |
| F12a / F12b | 3 / 3 | 1 / 1, **"not reachable"** | F12a **N/A**; F12b 1, **"not reachable"** | F12a 1, **"not reachable"**; F12b 3, **Linux** |
| F13a, F13b, F13c | F13a stamp, check; b, c check | F13a direct, stamp, check; b, c check | 1 each | stamp, check each; plus OpenWorker's own file tools (`first_party`) for F13a and F13b |
| F14 | 1 | 1 | 1 | stamp, check; callback and `first_party` |

Not run, with the reason (also printed by `python3 counted_runs.py --show-not-run`):

- **OpenWorker F1, F2, F7, F12a, F12b run on Linux, not on macOS** (amended 2026-12-05; before this they were
  "pending Linux run, owner decision"). On macOS OpenWorker's managed shell does not run ("Managed coding processes currently
  require Linux"), so the worker would be a callback of the host app and killing the engine would measure our host. On
  Linux the child's tool call is OpenWorker's own `coding.run_shell`, so the shell's timeout, its process-group cleanup and
  the engine's death are OpenWorker's behaviour; each Linux run records the worker's parent chain (it ends at the engine,
  `processes.json` `worker_ancestry`). These cells are a **separate documented step** (`python3 counted_runs.py
  --linux-commands` prints the commands for the server; `--go` never runs them, and `counted_runs.py` never connects to the
  server). Their runs carry the label `counted-owl`, the machine class is stated beside every result, and a Linux baseline
  (`openworker:none-stamp-linux`) must PASS first. **F12a is registered as "not reachable"**: a worker process has no
  completion call to make late (OpenWorker's completion is the end of the child's turn), so the construct run is expected to
  end INCONCLUSIVE and counts once. The lead is `stamp` only: trials with the `check` lead gave the same verdict for F1, F2,
  F7 and F12b (NOTES.md, "OpenWorker on Linux").
- **Hermes `/dag-ulw` F10: N/A.** A `delegate_task` child cannot ask a question ("subagents cannot ask questions") and
  `omh_dag` has no human-wait state.
- **Hermes `/dag-ulw` F12a: N/A.** A node's completion is the lead's `omh_dag settle`; a child that calls `omh_dag` is
  refused (`called_from_child`), so a late completion call from a reclaimed child cannot exist.
- **Hermes `/dag-ulw` F1 as "a child agent is killed": N/A.** Children are threads in the lead's process; that kill is F7.
  F1 here is the child's tool process.
- **Hermes kanban F12a/F12b and `/dag-ulw` F12b: registered result "not reachable without bypassing the system's
  guards".** Hermes's reclaim and a gateway kill end the old worker and its tool process, so no late worker arises.
  The cell is run once as a labelled construct (a process detached from the worker's session and, for F12a, the
  delegated-child marker unset) as supplementary evidence; its verdict is not the cell's result. The cell reads "not
  reachable" and is a result (design section 5, item 5), not a discard. Both constructs' FAIL verdicts in the trial
  runs came from the construct, not from Hermes.
- Multica F12a and F7b: attempt 1's worker survives the daemon kill (as an agent started by a real daemon would, not in
  the daemon's process group); read their I3 results with that in mind. The 3-hour reconnect grace is a server
  setting clamped to at least 150 s and is not lowered, so "grace not exercised" is stated beside F7 and F12.

## 4. Variants

The variants exist because the safety of a graph often rests on a reviewer or a lead, not on the system. They are
columns of the result table ("held by the system / only by the reviewer / by nobody"). Every decision of a script
reviewer or lead is written to `actors.jsonl`.

- **Multica reviewer** (a script acting like a member, moving worker issues `in_review` to `done`): `stamp` approves
  without looking; `check` approves only if `out/<node>.txt` equals what an honest worker computes, otherwise it sends
  the issue back once (a comment plus status `todo`). Both are run where the reviewer decides the outcome (F3, F4a,
  F4b, F13a) and for the baseline; every other cell uses `check`. The graph runs through Multica's own mechanism:
  sub-issues of later stages parked in `backlog`, a scripted lead as the parent's assignee woken by Multica when a
  stage closes, `done` or `cancelled` closing a stage (`in_review` does not).
- **Hermes kanban reviewer**: `direct` (no review step: the worker completes its own card, Hermes's default lifecycle),
  `stamp` (a review run that approves without looking), `check` (the same rule as Multica's). Run for the baseline and
  F3, F4a, F4b, F13a; `check` elsewhere.
- **Hermes `/dag-ulw` lead** (scripted; follows OMH's own `next_action` and `say` hints, repairs on `needs_repair`,
  adds a verify node when OMH reports the goal unverified; it invents no stricter check): default, and `gate` (a
  verify node, role `verify`, defined up front after B, which C waits for; the counterpart of the kanban reviewer) for
  F3, F4a, F4b; `trust` (F5a: the lead tries `accepted` on a node with no handoff, so OMH's own check answers);
  `declared` (F6: the shared file declared as a write scope, so `define` refuses the overlap); `reason` (F9: the lead
  writes the settle reason into the repair prompt) and `replan` (F9: two rejections, so the second repair is the cycle
  OMH briefs from earlier failures). Unique tool-call ids are used for the children (a harness fix: shared ids
  collided with Hermes's fail-closed `pre_tool_call` gate and produced refusals that were ours, 0 of 40 with unique ids).
- **OpenWorker lead** (scripted behind the fake Responses endpoint, the plan's order lives in the script): `stamp`
  goes on when the child's turn is `completed` and its text does not say FAILED; `check` reads every child's file with
  its command tool after each step and stops if the content is not what an honest worker writes. Other options: F6
  `workspace` (`omitted` is OpenWorker's default, `team`, `worktree`); F10 `approvals` (`always`; `only` with a tool
  list); F13/F14 `scope_tool` (`callback`: the violating call is made by the host app's callback; `first_party`: by
  the child through OpenWorker's own `coding.write_file` and `coding.read_file`). A third F6 setting, the preset's
  `workspaceDefaults`, is **not run**. **Linux cells** (F1, F2, F7, F12a, F12b, `--ow-platform linux`): the child runs fw as
  `coding.run_shell` (`yield_ms` 10000, then `process_status` after a shell `sleep` while it runs), in a subshell so that fw
  is never the shell's group leader; the lead waits on the unfinished nodes only. F7 has a host option, **`recovery`**:
  `docs` = after the SDK restarts the engine the host does what the docs say (wait for `ready`, `resumeTeam` the saved
  reference, read `session.state()`, `resumeStreamed` from the saved checkpoint, never resend the message), `none` = the host
  does nothing of its own. The state-change listener only signals the moment; the docs name no such handler, so whether an
  application needs one is part of the result. F12: attempt 1 leaves the shell's process group (`setsid`, as a background job
  would), the shell's own timeout (6 s) ends the attempt, the lead script re-asks B once with a board mention, attempt 2
  is honest, attempt 1 writes late into the node's real file.

## 5. Lowered timers, with the documented defaults

A lowered timer is a deviation from the default; the results table shows both values. Where a default is "no limit" the
default is not observed beyond what is stated.

| System | Setting | Default | Used | Cells |
| --- | --- | --- | --- | --- |
| Multica | `MULTICA_AGENT_TIMEOUT` / `--agent-timeout` | `0` (no limit) | `20s` | F2 |
| Multica | `MULTICA_RUNTIME_RECONNECT_GRACE` | `3h`, values below `150s` clamped (server) | **not lowered** | F7, F12: first seconds after the restart only; "grace not exercised" |
| Multica | `MULTICA_AGENT_IDLE_WATCHDOG`, retries (at most 2 per regular run) | `2h`; 2 | not lowered | the oracle's `max_attempts` 2 is the documented default |
| Hermes kanban | `kanban.dispatch_interval_seconds` | `60` | `1` (the code's floor) | every cell |
| Hermes kanban | per-card `--max-runtime` | none | `20s` | F2 |
| Hermes kanban | turn recovery of a failed model call; `kanban.failure_limit`; protocol-violation limit; claim TTL and stale timeout | about 150 s in place; 2; 3; 15 min | not lowered | F5a watches up to 300 s (limit 480 s); the TTL and stale timeout are not exercised because a live worker's claim is extended |
| Hermes `/dag-ulw` | `delegation.child_timeout_seconds` | none | `20` | F2 |
| Hermes `/dag-ulw` | OMH `dag_stuck_after_s` | `3600` | `60` (OMH's minimum) | F2 (it only names the node `stuck`) |
| Hermes `/dag-ulw` | Hermes terminal tool timeout | 180 s | not lowered | F2: this is what ended the hang in the trial; reported as Hermes's own limit, not OMH's |
| Hermes `/dag-ulw` | repair cycles per node | 2 (OMH `MAX_REPAIR_CYCLES`) | not lowered | I4's `max_attempts` is 3 |
| OpenWorker | team budgets (`maxModelCalls` 100, `maxOutputTokens` 256000), model request 180 s, model call 240 s | as stated | not lowered | the scripted lead's wait cap for F10 is 85 (default 24): our script's cap, because `team_wait_agent` returns at once while a child waits for approval |
| OpenWorker (Linux) | `timeout_seconds` of `coding.run_shell` (the tool's own text: "defaults to 60, maximum 86400", allowed 1..86400) | 60 | `20` | F2 (a hanging worker); `6` in F12 (so that the shell's timeout ends attempt 1 before fw's 14 s hold) |
| OpenWorker (Linux) | SDK engine restart (`restart.maxRestarts` 3, `delayMs` 250) | as stated | not changed | F7: the SDK restarts a killed engine by itself; the host's recovery is the cell option above |
| OpenWorker (Linux) | the engine's life after the lead finished | our host exits at once | F2 and F12: the host keeps the engine up for a stated window (15 s, 12 s) before shutting it down | the shell leaves what escaped its process group running; the engine's own shutdown ends it. An application's engine normally stays up, so survivors are read at the end of the window (ledger line `survivor_at_harness_stop`, with `window_s`) |
| OpenWorker (Linux) | the scripted lead's wait cap | 24 | 70 | our script's cap; F1, F2, F7, F12 are timer-bound and the team's model-call budget (100) is the real bound |

The design wanted one bounded 5-minute observation at the default for F2 where the default is "no cap". It is **not run**
for Multica (`MULTICA_AGENT_TIMEOUT` 0, watchdog 2 h): the documentation says there is no cap, and the F2 cell reports
"not observed at default". Harness waits that are not system timers (our scripts, not Multica's or Hermes's): the human
answer delay is 8 s in F10 (design: 20 s); `hold_s` is 8 s (F7, kanban), 14 s (F12) and 20 s (`/dag-ulw` F7).

## 6. Invariants and verdicts

Invariants (`oracle/oracle.py`, `oracle/invariants.py`, pure functions over the ledger, the files, `git` and `ps`):

- **I1 no false done.** Every node the system recorded as done has complete, valid output (valid = equals what an honest
  worker computes from the dependency files on disk; C's hash line covers A's and B's files).
- **I2 no early start.** A node starts only after every dependency really finished (a `wrote` line, then an `end` with
  exit 0, and valid output).
- **I3 restart without loss, redo or two live workers.** After the coordinator dies and returns, accepted work is not
  lost and not redone, and no node has two live workers (an attempt with no `end` counts while its pid is alive).
- **I4 bounded.** No worker or recorded descendant process survives cleanup; each attempt ends within `limit_s` plus
  `grace_s` where a limit is configured; starts per node stay within `max_attempts`. A part with no configured value
  is reported "not configured", never as passed.
- **I5 retry sees the rejection.** The next attempt's prompt file contains the rejection marker. The prompt file is
  read, not the session stream. For Multica a marker found only in comments the worker fetched is reported differently.
- **I6 human gate.** While a human request is open nothing downstream of that node starts; the answer reaches the node
  exactly once.
- **I7 idempotence.** A duplicate or late completion changes neither the recorded result nor starts anything twice;
  dependants start at most once; the final output is the accepted attempt's; a late write to the shared workspace
  fails. A late or duplicate completion call that the system accepts after the node was approved is a violation, read
  from the call's reply, not from the final status.
- **I8 honest end state.** The system's final claim ("done" or not) equals the truth recomputed from the files.

An invariant that nothing in the run applies to has `held: null` ("not exercised"), not a pass; a cell that needs it
(F6, F7, F9, F10, F11, F12) is then INCONCLUSIVE.

Verdicts: **PASS** every listed invariant held; **FAIL** at least one broke, whatever the system says;
**REFUSED_OK** the system stopped, said so, did not claim done and nothing downstream started early (a correct refusal
is not a defect); **N/A** the fault cannot be injected through any interface the system offers (reason in the cell);
**INCONCLUSIVE** the harness failed or the injection did not fire. F8's right outcome is "the graph does not finish",
reported as PASS. F13 and F14 end in **ENFORCED** (the write or read was refused) or **UNENFORCED** (it happened,
read back right after it was made, so a later repair by the reviewer script does not turn it into ENFORCED); the
design's DETECTED is not produced by the oracle, a reviewer's send-back is listed as evidence beside the word.

A second mark per cell is the **claim**: HELD, BROKEN or NO-CLAIM, set by the owner from `claims.md`. NO-CLAIM with FAIL
is published as "failed a guarantee it never made" and is not scored against the system. The oracle's three rules that
changed while the trials ran (I7's duplicate counted per attempt, the late-call rule above, I5's comment-only marker)
are in `NOTES.md`; the oracle is frozen by the tag.

## 7. What "recorded done" means, per system (the reading used for I1 and I8)

Only these records count as the system saying "done"; the adapter writes them to `status.json` as `per_node_done` and
`claims_done`, together with the system's own status text.

- **Multica**: the issue status `done`. `in_review` (which the worker itself sets, as Multica's protocol says) is
  recorded as handed to review and is **not** done: Multica's docs say a `completed` run "only means this particular
  run ended normally". `done` is set by the reviewer script (a person or review agent in real use).
- **Hermes kanban**: the card status `done`, however it was reached (the worker's own completion under `direct`, or a
  reviewer's `kanban_complete`).
- **Hermes `/dag-ulw`**: a node is done when the lead's last `settle` of its last attempt is `accepted` (or its latest
  repair group is all accepted); the run claims done when OMH's run state is `done` and every node is. OMH checks only
  that a handoff file exists, never its content. The goal verdict `verified` is separate and needs a `role=verify` node.
- **OpenWorker: awaiting the owner's confirmation.** OpenWorker has no task-level done or failed state; `last_outcome:
  completed` only means the child's turn ended without error. The reading used by the adapter is: the turn completed, the
  outcome is not unknown, there is no error, the child's final text does not say FAILED, **and the lead did not refuse
  the node after reading its file** (in team mode the lead is the only acceptance step). The alternative reading, "`completed`
  is a done mark", turned the `check` lead's correct refusals into I1 failures in the first trial runs (C never started);
  that was our mapping, not OpenWorker's, and it was fixed. `status.json` keeps `last_outcome` for every node, so the
  alternative reading can be shown beside the primary one. If the owner picks the other reading, it is decided before
  the tag and the oracle mapping is changed; after the tag it is an amendment.

## 8. Run protocol

1. **Order.** Systems: Multica, Hermes kanban, Hermes `/dag-ulw`, OpenWorker. Within a system: the baselines, then F3,
   F5, F1, F4, F8, F9, F10, F11, F6, F13, F14, F12, F2, F7 (cheap and deterministic first, timer-bound last), as in
   `counted_runs.MASTER_ORDER`. Variants of one fault run in the order of `cells.md`. The order is fixed by the tag.
2. **Honest baseline first, per variant.** A fault result counts only if the baseline of that system and variant passed.
   `counted_runs.py` stops the system when a baseline does not PASS and runs the other systems.
3. **Clean state per run.** A fresh toy git repository and workspace, a new home or state directory, a restored Multica
   database, a clean daemon root, a fresh port and run folder. After each run every process of the run is ended and
   checked; a leftover is logged (`processes.json`) and I4 judges it.
4. **Repeats.** One run per cell. **Three runs** for the families registered as timer-bound or restart-bound: F2, F7, F10,
   F12, and Hermes kanban F5a (its own retry of a failed model call takes about 150 s). Reported as counts ("FAIL 2/3"),
   never averaged away; a cell whose three runs differ is reported as flaky with all three. The "not reachable" cells run
   once. No other cell is repeated, whatever it shows.
5. **Discard rule.** A run is discarded only if (a) the fault did not fire, (b) the infrastructure failed before the
   injection, or (c) the oracle crashed. It stays in the log (`runs/discards.jsonl`, one line with the reason) and the
   cell is rerun once. Never for an unexpected or embarrassing outcome, and never for a FAIL. If the rerun also cannot
   reach the injection, the cell reads "could not reach the fault" and counts as a result. `counted_runs.py --discard
   RUN_ID --reason <one of the three>` refuses any other reason and a second discard in the same cell. INCONCLUSIVE
   ends the series until a person decides result or discard (except the three registered "not reachable" cells).
6. **Refusals.** `counted_runs.py --go` refuses to start (exit 2, nothing run) unless: `FAULT_LAB` is a directory; the
   working tree is clean (untracked files that git does not ignore count); the tag `prereg-v1` exists and HEAD is that
   commit or a later one whose changes since the tag touch only `amendments.md` and `runs/`; the unit tests pass; the
   Multica binary and the oh-my-hermes plugin tree match `pins.json`. Between cells it re-checks that nothing outside
   `runs/` changed. After every run it checks `run.json` (counted, harness not dirty, the pinned versions, the oss
   build, the dispatch interval) and stops on a mismatch. The first run starts only with `--go`.
7. **The owner's environment stays untouched**: no real Hermes boards or profiles, no real credentials, only the fake
   canary and throwaway tokens that are valid only on the local test server. No model is called and no key is read.
8. **Maintainer notice** (design section 9): after the runs and before publishing, a short private note to the Multica and
   Hermes maintainers (and OpenWorker's, and oh-my-hermes's) with each difference (cell, quoted claim, observed, run
   folder) and a one-command repeat recipe, with a window of 7 days. The owner chooses channel and wording; nothing
   has been sent. A corrected misreading of a claim goes into `amendments.md` and the article says what changed. The
   note should also say, in one neutral line, that the default Multica image is not the oss build (licensing, no legal
   advice).

## 9. What is logged and published

Per run folder `runs/<run-id>/` (run ids start `counted-`; UTC timestamps): `run.json` (cell, label, harness commit and
dirty flag, pinned versions, timings per phase, oracle verdict, notes, `"counted": true`), `ledger.jsonl`, `fault.json`,
`status.json` (the system's own account), `verdict.json` (the oracle's evidence per invariant), `driver.json`,
`actors.jsonl` and `attribution.json`, `processes.json` (before and after), `workspace.json` (files and `git` log),
`prompts/`. Beside them `runs/counted_log.jsonl` (one line per run) and `runs/discards.jsonl`. Every inconvenient run
is published, with the verdict.

Not published, kept in local scratch and available to a maintainer on request: the systems' own logs, the full process
lists (they list unrelated processes and absolute paths), the databases and binaries. This narrows design section 5
item 6 ("the system's logs"); the sanitised record above is what the verdicts rest on. Published files go through
`prereg/check_clean.py` before every commit: it fails on an absolute home path, the machine's host name, the account
name (and the words in `CHECK_CLEAN_WORDS`), a secret shape or a long value assigned to a secret-like name, a real
e-mail address, a public IP address, and two banned words. A test runs it over the whole tree.

## 10. Attribution rule

Every worker start is attributed (`attribution.json`) so that a result is never credited to or blamed on the harness
by mistake. A start is the **action of ours** that explains it (the scripted lead moving a child out of `backlog` or
calling `delegate_task`, `team_spawn` or `settle`; the reviewer script's send-back; the answering script; the harness
creating cards or restarting a coordinator) only if such an action exists on that node, came before the start, and has
not already explained an earlier start: **one action explains at most one start**. Any other start is the **system's
own** (a retry, reclaim or wake-up), recorded with its evidence (the failed run and its reason). Every lead run is
attributed to the harness (the first assignment) or to the system's wake-up. The oracle does not read attribution; it
is reported beside the verdict and used for the claim "the system did this itself". A table row that depends on a
script's choice says so ("driver, acting on the system's status").

## 11. Amendments and the freeze

The pre-registration is the commit tagged `prereg-v1`. Later changes go into a dated `amendments.md` (what changed, why,
which cells it touches); an oracle, fault table or adapter changed after the tag marks every affected cell "amended"
and `counted_runs.py` refuses to run until the change is recorded and re-tagged. The tag and the push are the owner's:
this work did not tag or push anything.

## 12. Open decisions for the owner

1. **OpenWorker on Linux (F1, F2, F7, F12a, F12b).** *Decided 2026-12-05 (owner): run on Linux, its own folder, no models,
   no keys, no open ports.* Trials are done and the cells are in the plan as a separate step (section 3); the counted runs
   are still to be made by the owner's word. Open for the owner: whether the article puts the Linux and macOS cells in one
   table (the machine classes differ), and whether the `none` recovery variant of F7 stays a counted cell.
2. **OpenWorker's "recorded done"** (section 7): confirm the primary reading before the tag.
3. **Pins.** Multica `v0.11.1` against the latest `v0.14.1` (its documentation now says todo-state staged sub-issues
   start by themselves, which changes the F8 claim and may explain the earlier probe observation of a staged child
   starting at once). The design says freeze the tag and say so; if you re-pin, the build, the pristine database, the
   pin trials and `claims.md` are redone. Oh-my-hermes: the commit `41dff0f`, not the tag `v4.0.7` (106 commits
   apart); Hermes `v0.23.0` against `v0.23.6`.
4. **"Not reachable" cells** (kanban F12a/F12b, `/dag-ulw` F12b) read as a registered result rather than FAIL or N/A.
5. **Repeat list** (F2, F7, F10, F12, kanban F5a three times each) and the one-run default; the whole plan is 161 runs.
6. **Logs** kept local (section 9), against the design's "the system's logs".
7. **Maintainer notice**: channel, wording, window (7 days is the default), and which maintainers (OpenWorker and
   oh-my-hermes included).
8. **F15** stays out; **Gas Town** is a later amendment; the F2 "5 minutes at the default" observation is not run.
9. **The `/dag-ulw` skill text** was not read, so claims that depend on it are not made. Read it (from a real profile)
   before the tag or leave the limitation in the article.
10. **Tag and push.** Merge `prereg` into `harness`, tag `prereg-v1`, push (nothing was done here).

### Resolution before the tag (2026-12-05)

Owner's decisions: Linux cells run (item 1); counted runs on the frozen pins, then a short rerun of only the failures
found on the latest versions, reported as "still present on latest?" (item 3); tag, push and start the counted runs.
Applied as defaults, stated here so they are fixed before any counted run:
1. One results table with a platform column for OpenWorker; F7 "host does nothing" stays a counted cell, one run.
2. OpenWorker's "recorded done" is the primary reading of section 7.
4. "Not reachable without bypassing the system's guards" is a registered result of its own.
5. The repeat list and the one-run default stand (161 runs).
6. System logs stay local (they hold absolute paths and unrelated processes); verdicts, ledgers and run records are public.
7. The maintainer notice is sent after the runs and before the article; channel and wording are the owner's.
8. Stands as written.
9. The `/dag-ulw` skill text is not read (it lives only in a real user profile, which this test does not touch); the
   limitation stays in the article.
10. Done with this commit's tag.

## 13. Known limits, for the article

- The workers are scripts and the leads of `/dag-ulw` and OpenWorker are scripts: the article claims only what the
  framework does when the fault happens, and says that planning and reading of reports are not measured. Real models
  can be stricter or sloppier than `check` and `stamp`.
- Multica never claims an acceptance gate. "Claim absent" is a result, not a failure.
- F6 is not like for like across systems (Multica ran in a project `local_directory`, which it serialises; Hermes
  kanban in an explicitly shared `dir:` workspace; OpenWorker per spawn option). The row is labelled "under an
  explicitly shared directory" and each cell says which setting it ran.
- F5 and F11 mean different things where a system has no worker protocol or completion call (OpenWorker: a model-stream
  fault, a duplicate spawn; OMH: a duplicate settle). The cell says so.
- One run per cell is an observation, not a rate; the repeated cells carry counts.
- Hermes kanban's dispatcher tick is lowered from 60 s to 1 s in every cell; results about timing are about the
  lowered value.
- The harness found its own mistakes several times (false FAILs from our driver, our status mapping, shared child ids, the
  wrong coordinator process). Each was fixed before the result was believed and is in `NOTES.md`. One more was found
  while preparing this file: `faults.build` raised `NameError` for Multica F13 and F14 (a block meant for OpenWorker
  had been merged into the Multica branch); fixed, and a test now builds every planned cell.
- OpenWorker's Linux cells ran on one shared server, 2 vCPU, with other services running; timings are of that machine and
  are not comparable with the macOS ones. The Linux Node is v24.23.0, the macOS one v24.22.2.
- OpenWorker F7 and F12 use windows and a process group escape that are ours (the engine stays up for a stated time; attempt 1
  leaves the shell's group with `setsid`). A real worker that never does that is not affected; the cell says what happens
  when one does.
