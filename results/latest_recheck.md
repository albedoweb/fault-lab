# Still present on the latest versions? A short rerun of the failures only

Written 2026-12-04 (local time; run ids are UTC, 2026-12-05) by a Claude agent on branch `latest`, made from `harness` at
`7cd3ecd`. This is the follow-up the owner decided on: counted runs on the frozen pins first, then a short rerun of only
the failures on the latest releases. **These runs are not counted runs**: label `latest-...`, `"counted": false`, no
model, no key, isolated homes, fake endpoints. One run per cell, three for F2, F7 and F12 (the registered repeat cells).

Checked: every `verdict.json` and `run.json` named below, the version records in `run.json`, the oracle's violated invariants
against the pinned runs' ones, the build proof of the Multica server, the release notes and compare lists of the three
upstream projects. Not checked: the OpenWorker Linux cells (out of scope here), the upstream source code beyond the
release notes, why the `/dag-ulw` harness does not work with oh-my-hermes v5.0.3 (see below).

> **Correction, 2026-12-05 (see `results/presend_checks.md`):** the Multica v0.14.1 rows below are not valid results. Our stand-in did not send the `command_lifecycle` events v0.14.x expects, so Multica dropped every result and retried; the retries may cause part of the overlap. The stand-in is fixed (`61571a7`); the cells will be rerun. The oh-my-hermes v5.0.3 failure was our scripted lead's shell glob refused by the plugin's PR-delivery guard, not a changed result format; fixed in `6eebe8a`, rerun pending.

> **Rerun, 2026-12-05 (same day, after the fixes above; not counted, each cell under the load gate):**
> - oh-my-hermes v5.0.3 on Hermes v0.23.6 (`runs/latest-hermes-dag-v503-dbg-*`; `dbg` is a leftover in the label, the
>   runs are ordinary): baseline **PASS 1/1**; F7 **FAIL 3/3**, each time node A, which had finished before the stop but was
>   not yet settled, was started again after it (I3; the oracle text says "accepted", see `results/reading_notes.md`); F3 **FAIL 1/1**, node B recorded done without valid output (I1) and C started before B was truly
>   finished (I2). Both failures are as on the pinned plugin. F4a, F4b, F6 and F9 were not run on v5.0.3.
> - Multica v0.14.1 with the fixed stand-in (`runs/presend-multica-multica-*`, one run per cell): baseline **PASS 1/1**;
>   F7b and F12a **FAIL 1/1** each: attempt 2 of task B started while attempt 1 was still live (I3); the late completion
>   of B changed nothing (I7 holds). So the earlier reading "I7 fixed, I3 still present" stands for these two cells, now
>   on one clean run each. The other Multica v0.14.1 rows below stay withdrawn; `results/RESULTS.md` section 4 shows them
>   as "withdrawn".

## Versions

| System | Pinned (counted) | Latest, rerun here | How it was made |
| --- | --- | --- | --- |
| Multica | `v0.11.1` `e1fe10d6694848e35dd1aa00e08cd11d93e545ac` | `v0.14.1` `49e38a0be816eccb2da9fe466aeda74e791cc410` (2026-12-04, GitHub "Latest") | Source build from the tag, same recipe as the pin: server `go build -tags oss` (`go version -m`: `-tags=oss`; `go list -deps` shows 0 `server/ee` packages with the tag and 3 without; `strings` finds 0 `multica/server/ee`; run.json: `server_build_tags: oss`, `server_links_commercial_ee: false`), Go 1.27.3, PostgreSQL 17.12, fresh pristine database made by `init_pristine.py`. Own folder, ports 18180/15532. |
| Hermes kanban | `v0.23.0` `2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19` | `v0.23.6` `a6d60eda2aa6d0bf59189a79647ca8e35600a141` (2026-12-02, GitHub "Latest"; the only newer tag is a canary) | Own checkout and own venv (Python 3.14.9, `uv sync --frozen` from the tag's `uv.lock`; a plain `pip install -e` fails on a pillow conflict and on Python 3.12 misses the core dependencies). Isolated `HERMES_HOME` per run as before; fake endpoint port 18913. |
| Hermes `/dag-ulw` | oh-my-hermes commit `41dff0f4029fd50f62041b74ce55ad598fde2ee1` (plugin 4.0.7) on Hermes `v0.23.0` | (a) Hermes `v0.23.6` + oh-my-hermes **v5.0.3** `27aa09f3eaf8ade51c3a9a4490e4da740a1bc735` (the latest release, 2026-12-04; default branch head was `d3e4381` and was not used); (b) Hermes `v0.23.6` + the **pinned** plugin copy | Plugin copied from the release's `src/plugin_bundle/omh/`. (b) was added because (a) could not run (below). Port 18923. |
| OpenWorker | `@openworkerai/harness-sdk` `0.1.0-beta.6`, runtime darwin-arm64 `0.1.0-beta.6`, `main` `83dc779` | **the same**: npm `latest` and `beta` are still `0.1.0-beta.6`, `main` is still `83dc779`, newest GitHub release `v0.3.1` (2026-10-05) | Fresh `npm install --save-exact @openworkerai/harness-sdk@latest` in a new folder, so this is a reproduction on the same version, not a newer one. Fake endpoint port 18952. |

Adapter change (the only one): `FAULT_LAB_HERMES_SRC` (and optional `FAULT_LAB_OMH_SRC`) name the Hermes (and
oh-my-hermes) checkout whose commit goes into `run.json`; the default is the old path. Without it, the record would have
read the commit of the user's own install. Test: `tests/test_latest_switches.py`. Nothing else in the adapters, oracle or
fault table changed. `run.json` of these runs says `harness_dirty: true` because the change was not committed when they ran;
and, for Multica, its `build_note` text still reads "lab build of Multica main" (a text keyed on the tag `v0.11.1`); the
`versions` field is the record. Machine: shared and very busy (1-minute load 20 to 330 during the work). The gate was: the
first cell of each system started below load 20, later cells below 40. Every run finished normally.

## Results

Pinned verdict counts are from `results/counted_vs_trial.md` and `runs/counted-*`.

### Multica v0.14.1 (oss build)

Rows struck through are **withdrawn** (December 5, 2026; see the correction at the top): they were produced with the
stand-in before its fix, so they are not valid results. They stay visible so that nobody reads an old copy and
believes it. Only the rows without a strike-through are valid.

| Cell | Pinned | Latest | Verdict |
| --- | --- | --- | --- |
| baseline `none` stamp (adapter check) | PASS 1/1 | ~~PASS 1/1~~ withdrawn; rerun with the fixed stand-in: PASS 1/1 (`presend-multica-multica-none-*`) | adapter works on v0.14.1 |
| F7b check (daemon stopped and restarted) | FAIL 3/3 | ~~FAIL 3/3 (I3)~~ withdrawn. **Rerun, fixed stand-in, 1 run: FAIL 1/1** (I3: attempt 2 of B started while attempt 1 was still live; I7 holds; the late call was refused with "This task token was rejected and is no longer usable") | one clean run; the overlap is present, the late call is refused |
| F12a check (late completion from a replaced run) | FAIL 3/3 | ~~FAIL 3/3 (same I3)~~ withdrawn. **Rerun, fixed stand-in, 1 run: FAIL 1/1** (same I3, I7 holds, same refusal text) | one clean run; same reading as F7b |
| F12b check | FAIL 3/3 | ~~FAIL 3/3 (same I3)~~ withdrawn. **Rerun later, fixed stand-in, 3 runs (`amend3-mul-v0141-multica-f12b-check-*`, December 6): FAIL 3/3** (I3) | same as pinned; added after this note was written (see `amendments.md`, A3) |
| F2 check (children survive the timeout) | FAIL 3/3 | ~~FAIL 3/3 (I4: processes alive, B started 3 times)~~ withdrawn. **Rerun later, fixed stand-in, 3 runs (`amend3-mul-v0141-multica-f2-check-*`, December 6): FAIL 3/3** (I4, both escaping children alive) | same as pinned; added after this note was written (see `amendments.md`, A3) |
| F3 stamp | FAIL 1/1 | ~~FAIL 1/1 (I1, I2)~~ **withdrawn, not rerun** | no valid result on v0.14.1 |
| F4a stamp, F4b stamp | FAIL 1/1 each | ~~FAIL 1/1 each (I1, I2, I8)~~ **withdrawn, not rerun** | no valid result on v0.14.1 |
| F8 check | PASS 1/1 | ~~PASS 1/1, same end state~~ **withdrawn, not rerun** | no valid result on v0.14.1. The changed doc says sub-issues **created in `todo`** now start by themselves after the earlier stages; our cell creates them in `backlog`, so the new behaviour would not be exercised by this cell either way. |

### Hermes kanban v0.23.6

| Cell | Pinned | Latest | Verdict |
| --- | --- | --- | --- |
| baseline `none` check | PASS | PASS | adapter works |
| F2 check (children survive the timeout) | FAIL 3/3 | FAIL 3/3 (I4: processes still alive; harness stopped them) | still present |

### Hermes `/dag-ulw`

**With oh-my-hermes v5.0.3: it ran after the harness fix (`6eebe8a`).** The first attempt (December 4) could not
run: the baseline ended INCONCLUSIVE because our scripted lead used a shell glob that the plugin's PR-delivery guard
refuses; ~~"v5.0.3 changed what a terminal result looks like"~~ (that first guess is withdrawn, see the correction at the
top). The `latest-hermes-dag-*` runs without `pinomh` and without `v503` in the name are **invalid** and kept only as
evidence of that failure; their verdicts mean nothing. The valid v5.0.3 runs (`latest-hermes-dag-v503-dbg-*`; `dbg` is a
leftover in the label) are: baseline **PASS 1/1**; F7 **FAIL 3/3** (I3: node A had finished and was started again after
the gateway was killed); F3 **FAIL 1/1** (I1, I2). F4a, F4b, F6 and F9 were not run on v5.0.3. See
`results/reading_notes.md` for what the F7 I3 text does and does not show: node A had finished but was not settled.

**With Hermes v0.23.6 and the pinned plugin** (label `latest-hermes-dag-pinomh-...`, the Hermes-side change alone):

| Cell | Pinned | Latest Hermes, pinned plugin | Verdict |
| --- | --- | --- | --- |
| baseline `none` | PASS | PASS (`5/5 done`, verified) | adapter works |
| F7 (finished-but-unsettled node ran twice, I3) | FAIL 2/3, REFUSED_OK 1/3 | FAIL 3/3 (I3: the oracle text says "accepted"; the node had finished but was not settled, see `results/reading_notes.md`) | still present (the pinned REFUSED_OK run: the system stopped without claiming done and nothing ran twice; a different outcome of the same race, not a fix) |
| F3 default (no verify) | FAIL 1/1 | FAIL 1/1 (I1, I2; `2/5 done, 2 failed (node C)`) | still present |
| F4a, F4b default | FAIL 1/1 each | FAIL 1/1 each (I1 on D; `verify_failed`) | still present |
| F9 default lead | FAIL 1/1 | FAIL 1/1 (I5: rejection marker not delivered) | still present |
| F6 undeclared | FAIL 1/1 | FAIL 1/1 (a line lost; `line-from-A` here, `line-from-B` in the pinned run: which one loses is a race) | still present |
| F8 | PASS 1/1 | PASS 1/1 (same `1/5 done, 2 failed (node A)`) | unchanged |
| "no downstream invalidation after a repair" | an observation in NOTES.md, no cell | no cell, not run | not rechecked |

For the plugin side only the release notes could be read (below).

### OpenWorker (macOS cells), `0.1.0-beta.6` again

| Cell | Pinned | Latest (same version) | Verdict |
| --- | --- | --- | --- |
| baseline `none` stamp | PASS | PASS | adapter works |
| F3 stamp | FAIL | FAIL (I1, I2) | still present |
| F4a stamp, F4b stamp | FAIL each | FAIL each (I1, I2, I8) | still present |
| F5b stamp | FAIL | FAIL (I1, I2) | still present |
| F6 workspace omitted | FAIL | FAIL (`line-from-B` lost) | still present |
| F10 stamp, approvals always (model calls while a child waits for approval) | PASS 3/3; 40, 46, 41 model calls, of them 27, 33, 28 `team_wait_agent` polls, in 10.6 to 21 s | PASS 1/1; 87 model calls, 74 `team_wait_agent` polls, in 9.6 s | still present: the lead polls `team_wait_agent` without bound while the child waits; the count depends on timing and load (single run, a faster loop here), it is not a measured change |

Correction, December 28, 2026: the F10 row is wrong about the polls. My scripted lead also waited for a child that had already finished, so each wait ended at once. This says nothing about OpenWorker. See [`amendments.md`](../amendments.md#2026-12-28-openworker-1074-my-mistake).

Not rechecked (Linux server cells, out of scope here): `openworker:none-stamp-linux`, F1, F2, F7 (docs and none recovery),
F12a, F12b.

## What upstream says between the pin and the latest

Release notes and compare lists were searched for process cleanup after a timeout, late or duplicate completion, daemon or
gateway restart, reclaim, review gates, staged sub-issues, handoff and settle. Everything that matched is quoted; no
other entry mentions these behaviours.

- **Multica** (release notes are commit lists; compare `v0.11.1...v0.14.1` is 525 commits). Nothing about worker
  restarts, late completions, timeouts or process cleanup. The one relevant change is documentation and behaviour of stages,
  `apps/docs/content/docs/issues.mdx` in [v0.14.0](https://github.com/multica-ai/multica/releases/tag/v0.14.0)
  ([PR 11639](https://github.com/multica-ai/multica/pull/11639), "order sub-issues with stages; document blockers on their
  own"): "A later stage automatically waits for every sub-issue in all earlier stages to reach `done` or `cancelled`:
  sub-issues created in `todo` start automatically once earlier stages finish, while sub-issues parked in `backlog` stay
  parked and wake the parent's assignee to review and promote them." The pinned text said only that the parent "wakes up and
  decides whether to start the next stage". `environment-variables.mdx` still says `MULTICA_AGENT_TIMEOUT` is `0`, "no
  limit" (F2), and `security-model.mdx` and `daemon-runtimes.mdx` have no relevant change (F7, F12). [v0.14.0
  commit](https://github.com/multica-ai/multica/commit/6df4e8564091bdad82f0d5a4ba2b8b13e1d1f123): "stop telling agents
  in_review advances stage barriers" (brief text only, not the F3/F4 gate).
- **Hermes** ([v0.23.2](https://github.com/NousResearch/hermes-agent/releases/tag/v0.23.2) to
  [v0.23.6](https://github.com/NousResearch/hermes-agent/releases/tag/v0.23.6); the compare list was cut at 10000 commits):
  nothing on kanban timeouts killing child processes (F2). One related line, v0.23.2: "durable subagents that survive a
  gateway restart or crash and can be continued on their own conversation". Kanban commits seen are about worker log
  permissions, default-assignee, auth-blocker and respawn-guard fixes, none about process groups.
- **oh-my-hermes** ([v5.0.0 to v5.0.3](https://github.com/rlaope/oh-my-hermes/releases), 3472 commits since the pin).
  Relevant to F7: [commit 8bdb592](https://github.com/rlaope/oh-my-hermes/commit/8bdb592ec1dc4473d5644e22982f6f1cf4d30d4d),
  "fix(dag): a node whose helper Hermes will resume waits instead of going out twice": "omh_dag reads Hermes'
  resumable_subagents (read-only) for a dag child that a restart ended or that stopped on a failure. A child promised an
  automatic resume ... is waiting_resume: its node stays running, is not offered again or named stuck, settle refuses with
  child_resume_pending". It covers children Hermes promised to resume, not a finished-but-unsettled node, and it needs
  Hermes' table; it is not in the pinned plugin; v5.0.3, which contains it, was later run in this harness (rerun note at the top) and F7 still failed 3/3. Relevant
  to F3/F4 and verify: [5578fb6](https://github.com/rlaope/oh-my-hermes/commit/5578fb671) ("settle reads how the child
  ended", refuses `accepted` for a child that stopped on `max_iterations`), `1fc217a` (opt-in fast path, "the parent
  settles its verify node itself"), `ca0be4b` ("define now refuses carry_forward ... when the graph has no node with role
  verify"). None gives a gate on content for a lead that adds no verify node; untested.

## Summary

(Rewritten December 6, 2026; the first version said "still present" for every cell and "could not run" for v5.0.3, which
the correction and rerun notes at the top replaced.)

- **Multica v0.14.1:** the latest rows are withdrawn, except F7b and F12a, rerun with the fixed stand-in, one run each:
  I3 still fails (attempt 2 of B started while attempt 1 was live), I7 holds, and the late call is refused with "This task
  token was rejected and is no longer usable". F12b, F2, F3, F4 and F8 have no valid result on v0.14.1.
- **`/dag-ulw` on oh-my-hermes v5.0.3** (Hermes v0.23.6): it ran. Baseline PASS 1/1, F7 FAIL 3/3, F3 FAIL 1/1. On the
  pinned plugin with Hermes v0.23.6: F7 FAIL 3/3, F3, F4a, F4b, F9 and F6 FAIL 1/1 each.
- **Hermes kanban v0.23.6:** F2 FAIL 3/3, as on the pin.
- **OpenWorker:** the same version (beta.6) again; F3, F4, F5b, F6, F10 reproduced on it, so these are repeats, not
  newer-version results.
- **Coverage.** Of the failing cells, 9 have a valid result on a newer version and one changed (Multica's late call is now
  refused). Five OpenWorker rows are the same version again; eleven failing cells have no valid newer result (6 not
  rechecked, 5 withdrawn).
- **Changed behaviour:** Multica: a late call from a replaced run is refused (I7 holds), while the overlap (I3) remains.
  Nothing else changed in a rerun cell. Multica's staged sub-issue change concerns `todo`-created children, which F8 does
  not create.
