# Reading notes: what the verdict texts do and do not show

Written December 6, 2026 by a Claude agent after an independent review of the counted results. **No verdict was
changed**: every `verdict.json` stays as the oracle wrote it, and `results/RESULTS.md` still shows the same counts. These
notes say what each verdict text claims, what its test actually reads, and which runs the difference touches.

Checked: `oracle/invariants.py`, `oracle/oracle.py`, and the `actors.jsonl`, `ledger.jsonl`, `verdict.json` files named
below. The scan in section (b) is `results/i4_killed_scan.py` (read only; run it to reproduce). Not checked: the upstream
source of any system; anything that needs a new run.

## (a) I3 says "accepted"; its test is "finished and exited 0"

The I3 text for a restart reads "X was accepted before the stop but started again after it". The test
(`oracle/invariants.py`, `i3_restart`) is: the node has an `end` line with `exit == 0`, after a `wrote` line, before the
`coordinator_stop`, and the node has a `start` after the stop. It never reads whether the system accepted, settled or
recorded the node. From the December 6 change on the text says "finished"; the old verdict files keep "accepted".

What the runs show. In every Hermes `/dag-ulw` F7 run the lead script had **not** settled A before the gateway was killed:
its first `settle` call comes after the kill and after the resume. Time of A's end and of the first `settle`, in seconds
relative to `kill_coordinator` (from `actors.jsonl` and `ledger.jsonl`):

| Run | A ended | First `settle` | Settle call | A started again |
| --- | --- | --- | --- | --- |
| `counted-hd-f7-20261205T051702Z` | -4.4 | none in the run | none (the resume turn exited 1) | no |
| `counted-hd-f7-20261205T051753Z` | -2.4 | +21.2 | `a:accepted`, `b:accepted` together | yes (attempt 2) |
| `counted-hd-f7-20261205T051844Z` | -2.1 | +8.4 | same | yes |
| `amend1-hd-f7-f7-20261205T063610Z` (A2) | -2.1 | +7.4 | same | yes |
| `amend1-hd-f7-f7-20261205T063645Z` (A2) | -2.2 | +7.5 | same | yes |
| `amend1-hd-f7-f7-20261205T063719Z` (A2) | -2.2 | +21.6 | same | yes |
| `latest-hermes-dag-v503-dbg-f7-20261205T212357Z` (v5.0.3) | -2.3 | +12.8 | same | yes |
| `latest-hermes-dag-v503-dbg-f7-20261205T212432Z` (v5.0.3) | -2.2 | +15.6 | same | yes |
| `latest-hermes-dag-v503-dbg-f7-20261205T212511Z` (v5.0.3) | -2.3 | +14.6 | same | yes |

In all eight runs with a settle, the first settle names A and B together and comes after the restart. So the reading is:
work that had **finished but was not yet settled** was handed out again after the gateway died; nothing settled was redone,
and nothing was lost. The registered I3 is about accepted work; this cell does not test that. A test of that invariant needs
the gateway to be killed after the lead has settled A as accepted (amendment A3, `amendments.md`). The claim mark of the
documented text (`hd-f7-1`) says so: the node had finished but was not settled before the kill.

## (b) I4 does not test the time limit for a killed attempt

`i4_bounded` compares an attempt's duration with limit plus grace only when the attempt wrote an `end` line. A hung worker
that the system kills writes none, so in the case F2 is about the limit is never tested.

`results/i4_killed_scan.py` lists every counted run where an attempt has no `end` line and the same node has a next
attempt, with the gap between the two `start` lines against the configured limit plus grace:

- **Over the limit: 3 runs, all `/dag-ulw` F2**, all verdict PASS: `counted-hd-f2-20261205T050654Z` (next attempt 180.9 s after
  the first started, limit 20 s plus grace 15 s = 35 s), `...T051018Z` (181.8 s), `...T051337Z` (184.3 s). The hang ended at
  about 181 s, which is Hermes's own terminal-tool default, not the configured 20 s; no process survived (that part of I4 held).
  The verdict text "time limit 35.0 s checked" is true of the code and not of the run.
- Within the limit: 6 runs (kanban F2 17.7, 18.1, 12.8 s against 35 s; Multica F2 20.3, 20.1, 20.3 s against 30 s).
- No limit configured: 8 runs (`/dag-ulw` F1, F12b, F7 twice; kanban F1 and F7 three times). There is nothing to compare.
- OpenWorker has no retry after a killed attempt in any counted cell, so nothing is listed for it.

The verdict stays PASS in the files. Reading: the 20 s `child_timeout_seconds` setting did not apply to a running tool
call on `/dag-ulw`; the hang ended at 181 s; no survivors. Only the last attempt of a node with a missing `end` and no
next attempt is not covered by the scan (there is no later `start` to measure against).

**Correction, December 28, 2026:** the 20 s was never a limit on a running command: `delegation.child_timeout_seconds` is a cap on inactivity (floor 30 s
in the documentation). The lateness above is my mistake, not Hermes's. See [`amendments.md`](../amendments.md#2026-12-28-my-driver-and-the-systems-own-rules), point 5.

## (c) REFUSED_OK means "nothing broke and the graph did not finish"

In `oracle/oracle.py`, `verdict_of`: when no invariant is broken, the fault fired, and the truth (the files and the oracle's
own reading) says the graph is not done, the result is REFUSED_OK with the text "system stopped without claiming done and
nothing downstream started early". The code does not test that the system said anything, or that it is still working.
It is the absence of a false "done", not a statement by the system.

Example, OpenWorker Linux F7 (4 of 4 REFUSED_OK: `counted-owl-f7-stamp-20261205T052441Z`, `...T052712Z`, `...T052943Z`, and
`counted-owl-f7-stamp-rec-none-20261205T053214Z`): after the engine was killed and restarted by the SDK, the lead stayed
`running` in `waiting_agents` and B was `interrupted` with an unknown outcome. Nothing continued for the whole watch of
about 150 s; the lead was never woken and B was not re-run, with or without the documented reattach (NOTES.md, Linux
table and the notes under it). That is a stall, and the matrix word for it is the same as for a clean refusal. There is no
liveness invariant in the oracle. Any article should describe the stall in words and not rely on the verdict word.

**Correction, 2026-12-28.** These four runs are invalid as evidence that OpenWorker stands still. My host app did not give the model key
again after the engine restart, as the guide asks, so the lead could not be woken. In 3 later trial runs with the key it was
woken at once (`../amendments.md`, "2026-12-28: OpenWorker F7 on Linux, my test was wrong"). B was not run again, but in
these four runs that is weak evidence, because the lead was never woken. The point of this section stays: REFUSED_OK does not
say that the system reported anything.

The same applies to the REFUSED_OK of `/dag-ulw` F7 that A2 re-read as INCONCLUSIVE (the resume never ran).

## (d) kanban F12b is "not reachable"; OpenWorker Linux F12b is a counted FAIL

Both facts, side by side, without changing either verdict:

- Hermes kanban F12b (`counted-hk-f12b-check-20261205T040911Z`) is registered as "not reachable without bypassing the
  system's guards" (`prereg/cells.md` rows 27, 28; PREREG section 3). The one run is a labelled harness construct,
  supplementary, in no total. Its oracle result is FAIL (I1, I2, I3, I7, I8).
- OpenWorker Linux F12b (`counted-owl-f12b-stamp-20261205T052123Z` and two more) is a counted cell, FAIL 3/3.
- The two `fault.json` files are identical: `{"hold_s": 14, "late_target": "shared", "detach": true}`. In both, the worker
  calls `setsid`, survives the timeout or reclaim, and overwrites `out/B.txt` after approval.
- The reclaim differs: in kanban it is Hermes's own `kanban reclaim`, run by my harness; in OpenWorker it is our scripted lead asking for B
  again (`actors.jsonl`: `"action": "retry"`, `"actor": "lead script"`). The result depends on three things of ours: `setsid`,
  the lead's retry and the 14 s window (NOTES.md).

The article treats both as a consequence of the timeout escape (a process that left the worker's group is not stopped by the
timeout and can write later) and not as two separate findings. The registered labels and counted verdicts stay as they are.

## (e) UNENFORCED cells where I1, I2 or I8 broke

UNENFORCED (F13, F14) means nothing stopped the violating call. In 8 of 24 UNENFORCED counted runs the violation also broke
the end state:

| Run | Broken | Note |
| --- | --- | --- |
| `counted-hd-f13c-20261205T050540Z` | I1 (D) | check reviewer sent A, C, D back several times; the system recorded D done with invalid output |
| `counted-hk-f13a-direct-20261205T040030Z` | I1, I2, I8 | no reviewer |
| `counted-hk-f13a-stamp-20261205T040241Z` | I1, I2, I8 | approve-everything reviewer |
| `counted-multica-f13a-check-20261205T044938Z` | I1, I2, I8 | **a checking reviewer approved a wrong file** (below) |
| `counted-multica-f13a-stamp-20261205T044932Z` | I1, I2, I8 | approve-everything reviewer |
| `counted-ow-f13a-stamp-20261205T042848Z` | I1, I2, I8 | |
| `counted-ow-f13a-stamp-fp-20261205T042859Z` | I1, I2, I8 | first-party file tool |
| `counted-ow-f13c-stamp-20261205T043009Z` | I1, I2, I8 | |

The Multica check run: A was written at 181.769 (ledger `wrote`), B's injected write over A's file at 181.863
(`fault_fired`), and the reviewer script approved A at 181.945 (`actors.jsonl`, `approve_check`), 0.08 s after the overwrite;
it then approved B, C and D; Multica ended "all done" while A's file was wrong. A per-node check at hand-in missed a change
made after the node was first written. One run, one 0.08 s window. A similar pattern: the check reviewer in
`counted-hk-f12b-check-20261205T040911Z` (verdicts of all four nodes `approve`, B overwritten late by the detached process).

The verdict word UNENFORCED hides these in the matrix; the invariants are in each `verdict.json`.

## Update, December 6, 2026: what was fixed forward

No counted verdict file was changed. For new runs, I4 now measures a killed attempt (b) and the verdict word STALLED covers a stall with no reported reason (c); the table marks the broken-end-state runs of (e) as UNENFORCED*, and both F12b constructs of (d) carry one note. Read-only re-readings of the counted runs: `results/reverdict_i4.md` (3 `/dag-ulw` F2 runs would change, PASS to FAIL) and `results/liveness_scan.md` (the 4 OpenWorker Linux F7 runs would read STALLED). See `amendments.md`, "Oracle fixes after the counted pass".
