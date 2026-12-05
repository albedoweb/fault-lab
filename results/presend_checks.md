# Two checks before the maintainer notes go out

Written 2026-12-05 by a Claude agent on branch `presend` (from `harness` at `f45b79b`). No model, no key, isolated homes,
fake endpoints; nothing posted anywhere. **Runs are not counted runs.**

Checked: the plugin source of oh-my-hermes v5.0.3 (`27aa09f`) in `hermes-latest/omh-src`, the pinned plugin copy (4.0.7),
Multica `claude.go` at v0.11.1 (`multica-pin`) and v0.14.1 (`multica-latest`), the saved v5.0.3 baseline run
(`state.db`, OMH's `pr_delivery/blocked-*.jsonl`), the saved v0.14.1 Multica runs, a direct call of the v5.0.3 guard
on candidate commands, unit tests (all pass), `prereg/check_clean.py`.
**Not checked: any new run.** The machine's 1-minute load stayed at 100 to 240 for the whole session (gate: below 20
before each run, as the rules say), so no run could start. The chain of cells is queued as scripts and nothing below
claims a result from it. See "Runs" at the end.

## Check 1: oh-my-hermes v5.0.3 and the scripted lead

**Cause (verified).** The lead's `terminal` read of the handoffs was *refused by the plugin*, not parsed wrongly.
The handoff files exist and hold the right text (`a.md`, `b.md`). OMH v5.0.3's `pre_tool_call` hook runs
`grant_change_directive` (`pr_delivery_gate.py`, called from `hooks/tool_hooks.py`, "PR delivery" grant guard, not in
4.0.7). It refuses a shell command that may touch the PR-delivery grant store, and it treats a bare glob next to OMH's
store words as naming the store. The lead's command was
`echo "== a"; cat <store>/runtime/dag/*/toy/a.md 2>&1; true`. The tool result was the error text
"[OMH PR delivery] Only the person turns the PR delivery grant on or off ... A blocked call did not run."
(337 bytes; OMH's own `runtime/pr_delivery/blocked-*.jsonl` lists the command). The scripted lead saw no handoff text
and settled `blocked`, as designed for a missing handoff, then repaired and hit `repair_limit_reached`.
Direct call of the v5.0.3 guard on the same command with the glob: BLOCK; with the one resolved path
(`.../runtime/dag/<session>/toy/a.md`): ok; `ls` of the dag folder: ok. Documented? The 5.x docstring says only that a
command that "would turn the grant on or off" is refused; a plain read of a handoff by glob is a false positive of the
guard, and it would also hit a real lead that reads a handoff with a glob (a model usually uses the exact path it
was given in the task text, so it is unlikely there).
`terminal` result transforms were ruled out (the 5.0.3 transform on a `terminal` result returns it unchanged).
So my earlier guess in `latest_recheck.md` ("v5.0.3 changed what a terminal result looks like") was wrong.

**Change.** Behind a version switch: the adapter sets `FAKE_HANDOFF_EXPLICIT=1` when the plugin copy's `plugin.yaml`
major version is 5 or higher (`omh_major`), and the lead then reads the one existing handoff path instead of the glob.
Plugin 4.x (the pin) keeps the glob, so pinned behaviour and command text are unchanged. Also: the endpoint now saves
what the lead's read returned to `prompts/lead-read-*.txt`, so this cannot go unseen again. Tests:
`tests/test_hermes_dag_v5_read.py` (3), full suite 262 tests OK.

**New verdicts: none (no run).** Baseline PASS on v5.0.3, F7 x3 and F3 are **not** established.

**Commit 8bdb592 and F7 (source reading only, not tested).** `dag_tool._children` marks a dag child `waiting_resume`
only when the child was ended by a restart (`lost`) or stopped on a failure status *and* Hermes' resumable-subagents
table holds a promise for it (`delegation.auto_resume`). Then the node stays running, is not offered again and `settle`
is refused with `child_resume_pending`. In our F7 cell node A's child had already stopped normally before the gateway
was killed, so it is not in that set; B's child is, but only if Hermes wrote a promise, which depends on
`auto_resume` in the isolated home's config (our config does not set it). So the commit is unlikely to prevent the A
double run, but this is a reading, not a result.

**Maintainer note (oh-my-hermes): hold, change.** Do not send as drafted: its "v5.0.3 could not run, I believe the
terminal result changed" paragraph is wrong, and there is still no F7 verdict on v5.0.3. Two options once runs exist:
(a) send the F7 question with the v5.0.3 result; (b) if F7 repeats there, it stays a question, not a bug. Separately the
guard false positive (a glob in a read command refused as a "grant change") is a real, small, new finding worth its own
short issue, with the exact command and the 337-byte error; it is reproducible without any run (call
`grant_change_directive` on the command).

## Check 2: Multica v0.14.1 `agent_error.unknown`

**Cause (verified in source): our stand-in.** v0.14.1 tags every prompt it writes with a `uuid` and, when the detected
Claude Code version is >= 2.1.206 (`claudeCommandLifecycleMinVersion`), expects `command_lifecycle` events
(queued, started) for that uuid before the result. The stand-in answers `--version` with 2.1.327, so the daemon expects
them; the stand-in sends none. In `claudeTurn` the `result` event is then dropped as "result of a command this turn did
not send" (`claude.go`, case "result": `!ownCommandStarted && (otherCommandStarted || ownLifecycleReported)`), so
`sawResult` stays false and `stream_json_result.go` produces "claude stream ended without terminal result" ->
`agent_error.unknown`. The pinned v0.11.1 sends no uuid and has no such logic. The saved v0.14.1 runs agree: the error is
on **every** task, attempt 1 included (baseline `none` too), not only on attempt 2; the Multica retry (`max_attempts 2`,
`retry_of_task_id`) is what then started B an extra time.

**Change.** Stand-in (`adapters/multica/standin.py`), version switch by protocol: if the user frame carries a `uuid` it
emits `command_lifecycle` queued, started (before the work) and completed (before the result); no uuid, no change.
Test `tests/test_multica_standin.py` (uuid: events before the result; no uuid: stream unchanged).

**Consequence for the old verdicts.** The latest F7b/F12a/F12b/F2/F3/F4 rows in `latest_recheck.md` ran with every task
failing at the daemon's level and being retried. Their I3 ("attempt 2 started while attempt 1 was still live") may in
part come from these retries, so **they cannot be quoted as "still present" until rerun**. The pinned counted runs are
not affected (v0.11.1 never had this path).

**New verdicts: none (no run).** Whether the I3 finding holds with a stand-in that finishes cleanly is open.

**Maintainer note (Multica): hold.** The draft rests on the latest-version rows. Send nothing about v0.14.1 until F7b
and F12a are rerun with the fixed stand-in. The pinned v0.11.1 results are unaffected, but the note compares with latest.
The `agent_error.unknown` itself is not a Multica fault.

## Runs

Queued as scripts in the scratch folder (`presend-scripts/run_chain1.sh`, `run_chain2.sh`): v5.0.3 baseline, F7 x3, F3
(label `latest-hermes-dag-v503`), then Multica v0.14.1 baseline, F7b, F12a (label `presend-multica`), each cell waiting
for load < 20. They were stopped at the end of this session because the load never dropped. Rerun with
`FAULT_LAB_HERMES_DAG_PORT=18933` and the env files in `presend-scripts/`.
