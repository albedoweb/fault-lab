# Amendments after `prereg-v1`

Dated entries; each says what changed, why, and which runs it touches. The first entries change no oracle, adapter or
fault table. Amendment A2 does: it adds one oracle rule and makes `adapters/hermes_dag/run_hd.py` keep one more file
(`chat2.out`). The section "Deviations from the registered protocol" at the end lists what departs from `prereg/PREREG.md`.

## 2026-12-05: two baselines discarded, rerun

The first counted pass on macOS (2026-12-05, 03:21-04:30 UTC) ran 83 cells and stopped two systems at their baselines,
as the protocol requires:

1. `counted-multica-none-stamp-20261205T032150Z` ran on the lab build of Multica `main` (`4ceffd5`), not the pinned
   v0.11.1 oss build: the run environment did not set `FAULT_LAB_MULTICA_DIR` to the pinned build's directory, so the
   adapter took its default. `counted_runs.py` caught the mismatch against `prereg/pins.json` and stopped Multica.
   Discarded with reason `infrastructure_failed_before_injection` (the wrong build was chosen before any fault). Rerun
   with `FAULT_LAB_MULTICA_DIR` pointing at the pinned build; the code is unchanged.
2. `counted-hd-none-20261205T042126Z` ended INCONCLUSIVE: the Hermes gateway received SIGTERM about a minute into the
   run, before any worker started, with the machine's one-minute load average at 217.89 (from the gateway log; the
   machine is shared with other work). Discarded with reason `infrastructure_failed_before_injection`. Rerun when the
   load average is below 20.

Load during the first pass was high for part of it (218 at 04:22 UTC, 286 at 04:31 UTC). The Hermes kanban and
OpenWorker verdicts of that pass are compared with their trial verdicts cell by cell in NOTES.md before they are used;
their timings are not used as results.

## 2026-12-05: a runner bug in the between-cells check, and how the pass works around it

The rerun started at 04:39 UTC (load 17). Multica's baseline on the pinned build passed
(`counted-multica-none-stamp-20261205T043939Z`); then `counted_runs.py` stopped before the next cell with "working tree is
not clean (M runs/counted_log.jsonl)". Cause: `check_clean` drops the first three characters of each `git status
--porcelain` line to read the path, but the `git()` helper strips the output, so the first line ` M runs/...` loses its
leading space and the path reads `uns/...`; the `runs/` exemption then misses it. The first pass did not hit this
because its first line was an untracked `?? runs/...`. The check's documented rule is that only paths under `runs/` may
change between cells.

Changing the runner after the tag would itself fail the tag check, so for the rest of the counted runs the two journals
under `runs/` (`counted_log.jsonl`, `discards.jsonl`) are marked `git update-index --assume-unchanged` while a pass
runs, and unmarked and committed after it. No other path is hidden; any change outside `runs/` still stops the pass.
The bug is fixed in the runner after the counted runs, as its own commit.

## 2026-12-05: one truncated path sanitised by hand

`runs/counted-hd-f13b-20261205T050529Z/ledger.jsonl` line 7 records the child's tool result cut at a fixed length,
which ended inside the home directory path, so the run sanitiser (which matches the whole path) left the fragment.
`prereg/check_clean.py` found it before publication; the fragment was replaced by `<HOME>`, the placeholder used
everywhere else. No other byte of the run changed; the verdict does not read this field.

## 2026-12-05: runner fix committed

`counted_runs.py` `check_clean` now reads `git status --porcelain -z` without stripping the output (commit `6da59b3`, with a
regression test: a tracked file under `runs/` modified as the first status line). This is the post-counted fix announced in
the entry above. It changes nothing in the counted results.

## 2026-12-05: amendments A1 and A2 (owner approval, 2026-12-05)

Both add runs and one oracle rule after the counted pass. The counted results stay as they are; the article reports the
counted runs and the amendment runs side by side. The amendment runs use the label `amend1-...` (not `counted-...`, so
`counted: false`), go through `run_cell.py` (the runner's tag check refuses post-tag changes), and start only when the
one-minute load average is below 20 (recorded per run in `load_at_start.json`, taken just before the run began).

### A1: Hermes kanban F6, three more runs

- **Why.** Counted F6 (`counted-hk-f6-check-20261205T035836Z`, shared `dir:` workspace, reviewer `check`) gave PASS once, but
  B's worker started 3.13 s after A's started and 2.13 s after A's finished (ledger `start` 154.756, `end` 155.758, B `start` 157.886; a slow run on a loaded machine), so the two never overlapped; a trial lost a
  line (see `results/counted_vs_trial.md`, D2).
- **What.** Three runs, the registered setup unchanged (`params {"pause_s": 1.0}`, one shared directory, reviewer `check`,
  dispatch interval 1 s): `run_cell.py --system hermes-kanban --fault F6 --reviewer check --label amend1-hk-f6`.
- **Result: FAIL 3 of 3** (`F6`: a line lost each time; I3 held). The counted PASS 1/1 is kept.

| Run | Load before start | Start of B's worker minus start of A's worker | Line lost |
| --- | --- | --- | --- |
| `amend1-hk-f6-f6-check-20261205T060253Z` | 19.90 | -0.98 s (B first) | B |
| `amend1-hk-f6-f6-check-20261205T060728Z` | 18.27 | +0.0005 s | A |
| `amend1-hk-f6-f6-check-20261205T063523Z` | 18.22 | +0.00004 s | A |

  In every run the two workers overlapped inside the 1 s window. Load was just below the limit in all three (the machine is
  shared; it was above 20 for most of the wait). Counted run, trial and amendment runs together: with a shared `dir:`
  workspace Hermes kanban lost a line in 4 of 5 runs, and the one PASS was a run with a 3 s start gap; the outcome depends
  on start timing.

### A2: `/dag-ulw` F7, a resume that never ran

- **Why.** `counted-hd-f7-20261205T051702Z`: the resume turn exited 1 and the lead made no call afterwards; the oracle read
  REFUSED_OK, which is true of any run where the resume did nothing (`results/counted_vs_trial.md`, D3).
- **Rule (oracle, narrow).** For Hermes `/dag-ulw` F7 only (a `resume` record in `driver.json`): when the resume turn's exit
  code is non-zero and `actors.jsonl` has no `lead-script` call after the `resume_chat` entry, a result that would be
  REFUSED_OK is INCONCLUSIVE (recovery not exercised). A FAIL from a broken invariant, a finished graph, other faults and
  other systems are untouched. Unit tests: `tests/test_oracle.py`, class `ResumeNeverRan`.
- **Re-verdicts** (`oracle/reverdict.py`, saved evidence only, written to `verdict.amend1.json` beside each `verdict.json`,
  which is untouched): `counted-hd-f7-20261205T051702Z` REFUSED_OK -> **INCONCLUSIVE**; `...T051753Z` FAIL -> FAIL (I3);
  `...T051844Z` FAIL -> FAIL (I3). The counted cell reads FAIL 2 of 3 plus 1 INCONCLUSIVE.
- **Record.** The resume turn's output (`chat2.out`) is now copied into the run folder (`adapters/hermes_dag/run_hd.py`,
  `COPY_FILES`). Nothing else in the adapter changed.
- **New runs, same load rule:** `amend1-hd-f7-f7-20261205T063610Z` (load 11.53), `...T063645Z` (12.02), `...T063719Z` (10.86).
  **FAIL 3 of 3** (I3, "A was accepted before the stop but started again after it"); each resume turn exited 0 and the lead
  carried on (`ready`, attempt 2 of A and B). Across the six runs: FAIL 5, INCONCLUSIVE 1.
- **Why the resume of `...T051702Z` exited 1.** Its output (kept in scratch, quoted in `verdict.amend1.json`): "Error: Your
  message was not sent. This chat is paused. Hermes couldn't confirm how the last turn ended (usually because it restarted
  mid-turn) ... Hermes won't re-run it by itself ... To drop it and continue, type: /discard <id>". It was not a missing
  `--create-if-missing` (that flag creates a session; the session was found and resumed). In this run the original
  `hermes chat` client outlived its killed gateway by more than 20 s, so the harness SIGKILLed the client too
  (`chat_client_survived_20s` in `actors.jsonl`, seen in no other run); that left the session's last turn unfinished and
  Hermes paused it and refused the resume. In the other runs the client exited by itself and the turn was closed. So it is
  a Hermes safety stop reached through a harness choice (killing a client that did not exit); a person whose client was
  killed would meet the same prompt. Our adapter does not handle that path (it would need `/discard` or a fresh turn). The
  adapter was not changed for the amendment runs; none of the three new runs took this path.
- **Reporting.** The article states the counted result and the amendment result for both cells, labelled as such.

## Deviations from the registered protocol

Added December 6, 2026, after an independent review. These are departures from `prereg/PREREG.md` as frozen under
`prereg-v1`; the frozen text is not edited.

- **A1 repeats a cell.** PREREG section 8, item 4: "No other cell is repeated, whatever it shows." A1 repeated Hermes
  kanban F6 three times after a PASS that disagreed with the trial. It was approved by the owner and labelled, and the PASS
  stays in the table, but it is a repeat the protocol did not allow.
- **A2 changed the oracle without a re-tag.** PREREG section 11: an oracle changed after the tag means re-tagging. A2 added
  an oracle rule (`6c06501`) and there is still only the tag `prereg-v1`. The old `verdict.json` files are untouched; the
  new reading is in `verdict.amend1.json`.
- **Harness fixes after the counted pass, before the latest-version reruns.** The Multica stand-in was fixed to answer
  v0.14.x prompts with `command_lifecycle` events (`61571a7`), and the scripted lead names the handoff path on
  oh-my-hermes 5.x (`6eebe8a`). The runs made before these fixes were withdrawn or marked invalid (the Multica v0.14.1 rows
  and the `latest-hermes-dag-*` runs without `pinomh` or `v503` in the name; see `results/latest_recheck.md`). Counted runs
  are not affected, because they ran on the pinned versions with the earlier code.
- **NOTES.md text removed on December 6, 2026 (`5eaee56`).** A passage in `NOTES.md` naming unrelated services on the
  Linux test machine was deleted in a new commit. It contained no secret, host name or address. The history was not
  rewritten, so the old text is still in earlier commits.

See also `results/reading_notes.md` (what the verdict texts do and do not show) and `results/baseline_scan.md` (the
system's own record in the baseline runs).
