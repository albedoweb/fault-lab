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
