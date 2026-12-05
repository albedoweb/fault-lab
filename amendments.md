# Amendments after `prereg-v1`

Dated entries; each says what changed, why, and which runs it touches. Nothing here changes an oracle, an adapter or
the fault table.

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
