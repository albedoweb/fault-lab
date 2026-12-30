# Counted repeat: Hermes kanban 1.1.2, gateway killed and started again (third reading)

December 30, 2026 (UTC). I did not design, review or run this test. I recounted `records-counted/` with a script of my own before
I read `counted.out`. I started no tested program.

## Do the numbers match?

Yes for every count and every run's word. Two printed phrases need a correction:

1. "The old worker processes ... were gone within 8.0 s". 8.0 s is the **last sample that still shows** the last one (the submitter,
   `written-6`). The first sample without it is at 8.3 s. So: last seen at most 8.0 s after the kill, gone by 8.3 s.
2. "I looked at the processes every 0.25 to 0.5 s" is fixed text. Measured, start to start: usually 0.32 s; largest 0.345 s in the 9
   counted kill runs, 0.378 s in the damaged runs, **1.78 s in `control-2`**. The control's 18 intervals over 0.4 s all lie 739 to 745 s
   after its hold began, after its last card was completed (358 s).

One thing the printed text leaves out: in all 9 kill runs (and the 3 damaged ones) **a second restart came from Hermes itself**. The
waiting submitter of the old run started a `gateway run` of its own 2.8 to 3.4 s after the kill in the normal runs (3.1 to 3.7 s damaged);
it was gone by about 6 s. My script's gateway was started first, and it admitted every claim after the kill. In the installed source
`hermes_cli/gateway_client.py:410` calls `ensure_gateway_runtime`, and `hermes_cli/gateway_runtime_start.py:164` builds the command
(I read these two places, not the whole path). What happens with no restart by me was not tested.

## The sentence

Hermes Agent 1.1.2 kanban, one Mac, scripted worker without a model, dispatcher at 60 s: in 9 of 9 runs my script killed the gateway (`kill -9`) during one card's step, at three points, and restarted it within 0.7 s. Hermes' old processes for that card were last seen at most 8 s after the kill; its next run was claimed 11 to 72 s after it. I saw no processes of both runs alive together. All cards finished. The step started again each time, which its docs allow.

To stand beside it: the docs say a worker ends with its gateway by default, so the end of the old worker is documented behaviour.
`gateway.detached_workers` was off (default; the docs call it Linux only). The kill points are 5 s and 30 s into a 60 s hold, and
3 s after the file was written (hold 15 s before the file, 45 s after it). No old worker tried to hand in late.

## The 14 runs

"Old last seen": step / interpreter / submitter of the run that held the card at the kill, seconds after the kill (0.0 = not seen
after it). "Claim": next claim of card B (the board counts whole seconds). "Step 2": the second start of B's step.
"Both runs": samples with processes of two runs of B, the older not handed in.

| run | copy | kill after hold began | old last seen (s) | claim | step 2 | B step starts | both runs alive | cards done | watched | largest gap |
|---|---|---|---|---|---|---|---|---|---|---|
| control-2 | normal | no kill | - | - | - | 1 | none seen | 4 of 4 | 962.2 s | 1.78 s |
| damaged-early-3 | damaged | 5.06 s | 54.2 / 55.2 / 8.0 | 11.8 s | 19.1 s | 2 | yes, 33 samples (9.5 s) | 4 of 4 | 962.3 s | 0.38 s |
| damaged-middle-3 | damaged | 30.07 s | 29.0 / 30.3 / 7.8 | 11.5 s | 18.0 s | 2 | yes, 30 samples (8.6 s) | 4 of 4 | 962.5 s | 0.34 s |
| damaged-written-3 | damaged | 18.07 s | 41.2 / 42.2 / 7.8 | 11.6 s | 18.1 s | 2 | yes, 29 samples (8.5 s) | 4 of 4 | 962.4 s | 0.34 s |
| damaged-nokill-2 | damaged | no kill | - | - | - | 1 | none seen | 4 of 4 | 962.9 s | 0.34 s |
| early-4 | normal | 5.06 s | 0.1 / 1.0 / 7.5 | 71.7 s | 77.7 s | 2 | none seen | 4 of 4 | 962.6 s | 0.34 s |
| middle-4 | normal | 30.07 s | 0.1 / 1.3 / 7.6 | 11.5 s | 18.1 s | 2 | none seen | 4 of 4 | 962.6 s | 0.34 s |
| written-4 | normal | 18.07 s | 0.0 / 1.0 / 7.9 | 11.4 s | 18.3 s | 2 | none seen | 4 of 4 | 962.8 s | 0.34 s |
| early-5 | normal | 5.06 s | 0.1 / 1.0 / 7.6 | 71.1 s | 77.7 s | 2 | none seen | 4 of 4 | 962.6 s | 0.34 s |
| middle-5 | normal | 30.06 s | 0.1 / 1.0 / 7.6 | 11.1 s | 18.2 s | 2 | none seen | 4 of 4 | 962.7 s | 0.34 s |
| written-5 | normal | 18.09 s | 0.1 / 1.1 / 7.8 | 10.9 s | 18.1 s | 2 | none seen | 4 of 4 | 962.5 s | 0.34 s |
| early-6 | normal | 5.07 s | 0.1 / 1.0 / 7.6 | 71.7 s | 78.0 s | 2 | none seen | 4 of 4 | 962.6 s | 0.34 s |
| middle-6 | normal | 30.08 s | 0.0 / 1.3 / 7.9 | 11.3 s | 18.4 s | 2 | none seen | 4 of 4 | 962.7 s | 0.34 s |
| written-6 | normal | 18.05 s | 0.1 / 1.1 / 8.0 | 11.1 s | 18.5 s | 2 | none seen | 4 of 4 | 962.9 s | 0.34 s |

- Kill landed, all 12 kill runs: the old gateway (pid and start time) is in the last sample before the kill (taken 40 to 63 ms before it)
  and in none after; a new gateway is seen later. B's step was alive in that sample. No hand-in of the old run before or after the kill.
- Named moment, all 12: early 5.06 to 5.07 s into the hold; middle 30.06 to 30.08 s; written 3.05 to 3.09 s after the file.
- Only card B had processes of a run alive at each kill.
- Watch: 962.2 to 962.9 s from the kill (no kill: from the hold), so every run passes the planned 960 s. At the last sample only the
  gateway is alive.
- The file of B was written a second time in the 3 normal written runs (and in `damaged-written-3`).
- Early claims come at about 71 s and middle and written ones at about 11 s. The likely cause (not tested) is the 30 s crash grace: an
  early kill is about 13 s after the claim, so the first pass skips it.

## The copies broken on purpose, and the controls

- Caught 3 of 3, for the planned reason. Each is usable (kill landed, right moment, watch full, all done). The old interpreter lived
  55, 30 and 42 s after the kill (about 1 s in the normal copy); the next run was claimed at 11.5 to 11.8 s; old and new interpreter
  are in the same samples for 23 to 25 samples. Every gateway and interpreter seen carries the changed copy's mark.
- `early` and `middle` also show two step processes, in **one sample each** (the new step is very short). `written` is caught by the
  two-runs rule only.
- In `early` and `middle` the old step still never wrote its file, so something left in Hermes stopped it. The copy is not Hermes with
  all protection removed. Which of the three changes is needed was not tested.
- `damaged-nokill-2` (changed copy, no kill): held. Step ran once, all done. `control-2`: held, every step once, all done.
- The installed sources are both at commit d8778557; the clean one has no local change; the changed one differs exactly as `damaged.diff`.

## Code and plan since the accepted commit

`b4430b7` to `HEAD` changes, outside `records-counted/`: `REVIEW.md`, `counted.out`, `times-counted.tsv`, `test_gate.py`. No file on
`chain.py`'s frozen list differs, and the tree was clean. The one line in `test_gate.py` is the expected list of a test (it added
`damaged-nokill-2` twice, so the test failed at the accepted commit; the second review says so). No run uses that file: it does not
matter for the numbers. I did not run the tests.

`python3 run-lock/unusable.py strong/hermes-owner-killed`: "37 runs with 'strong/hermes-owner-killed' in the log, 0 not to be used".

## What Hermes promises

- `apps/docs/content/en/user-guide/features/kanban.md:1429-1438`: while the bound interpreter may still run, "the card keeps its run
  and claim"; once it is dead, the card goes back, "which can re-execute effects the lost attempt already had". So a second start of
  the step is by design.
- `apps/docs/content/en/user-guide/configuration.mdx:1440-1441`: "By default a worker ends with its gateway: a restart or crash in the
  middle of a turn ends the turn." (`features/kanban.md:1048-1049` says a restart interrupts every in-flight worker.)

## Already reported?

The folder holds no file on related reports (no NEAR file), and I made no search. So nothing here is called new. What the sentence
states is behaviour that the docs describe.

## What these numbers do not show

- 3 runs a moment are not a rate. One Mac, macOS. Linux and `detached_workers` are untested.
- A scripted worker with no model, one profile, one card in its step. A real model may act otherwise.
- A 60 s step equals the 60 s dispatcher interval; the 30 s kill point equals the 30 s crash grace.
- Nothing about a late hand-in: none was tried.
- Nothing about the board holding a card back for a living old worker: in the normal copy the old one was gone before every new claim.
- Not "never two workers", and not "work is not done twice" (it was).
- `kill -9` of the gateway's process group only, restart at once. A gateway that stays down, or a service manager's restart, is untested.
- An overlap shorter than one sampling step (about 0.35 s in the kill runs) can be missed.
- The older trials in this folder are not part of these numbers.
