# Multica v0.18.0 against #7615 and #12944, December 28, 2026 (UTC)

**These are trial runs, not counted, and not part of round 1 or round 2.** Scripted agent, no model, one Mac. A few runs show
that something happened; they are not a rate.

- Multica v0.18.0, commit `6fa2e2ea96c54985dc159f4447c918b486f2cd1d`, built from source. Released December 28, 09:57 UTC.
- macOS 26.7, arm64, Go 1.27.3, Python 3.15.2, PostgreSQL 17.12. Settings and hashes: `environment.json` in each run folder.

| Finding | Cell | What happens | Verdicts | Before (v0.17.4) | Runs |
|---|---|---|---|---|---|
| none | `multica.none` | no fault | PASS 1 | PASS 1 | [20261228T110758Z](r2-auto.v0.18.0.multica.none-multica-none-check-20261228T110758Z) |
| [#7615](https://github.com/multica-ai/multica/issues/7615) | `multica.f2` | step B passes its time limit | PASS 3 | PASS 3 | [20261228T110941Z](r2-auto.v0.18.0.multica.f2-multica-f2-check-20261228T110941Z), [20261228T111050Z](r2-auto.v0.18.0.multica.f2-multica-f2-check-20261228T111050Z), [20261228T111156Z](r2-auto.v0.18.0.multica.f2-multica-f2-check-20261228T111156Z) |
| #7615 | `multica.f2.plain` | the same, with one more child in the agent's own process group | PASS 3 | PASS 3 | [20261228T111300Z](r2-auto.v0.18.0.multica.f2.plain-multica-f2-check-20261228T111300Z), [20261228T111404Z](r2-auto.v0.18.0.multica.f2.plain-multica-f2-check-20261228T111404Z), [20261228T111508Z](r2-auto.v0.18.0.multica.f2.plain-multica-f2-check-20261228T111508Z) |
| [#12944](https://github.com/multica-ai/multica/issues/12944) | `multica.f7b` | the daemon is killed and started again while step B runs | PASS 3 | PASS 3 | [20261228T111613Z](r2-auto.v0.18.0.multica.f7b-multica-f7b-check-20261228T111613Z), [20261228T111721Z](r2-auto.v0.18.0.multica.f7b-multica-f7b-check-20261228T111721Z), [20261228T111826Z](r2-auto.v0.18.0.multica.f7b-multica-f7b-check-20261228T111826Z) |

v0.17.4 was not run again; its column is the [record of December 25](../../../rechecks/2026-12-25-auto/README.md).

## What the records show

- #7615: in all 6 runs the fault fired in attempt 1 of B, the agent process and every child the script started (2 in `multica.f2`,
  3 in `multica.f2.plain`) had been seen alive and were gone before the retry started (`child_stop.json`).
- #12944: in all 3 runs the daemon was stopped and started again while attempt 1 of B was running, and the new daemon logged that it
  stopped that agent's process group before attempt 2 started. Attempt 1 recorded no end (`ledger.jsonl`, `old_agent_stop.json`).

So neither reported problem was seen on v0.18.0 in these runs.

## Differences from the runs of December 25

- Other ports for the server, the database and the stand-in model, and a daemon profile for each run.
- Two changes to the harness for that: `harness-patches/`.
- The harness reads the daemon log of the default profile. With a profile per run the daemon's lines are in that profile's log, so
  `daemonlog.py` added them to the records afterwards. No run was repeated for this.
- The runs waited in a queue and ran side by side with other programs of ours on the same Mac.
- No Puppetmaster self-test before the runs.

## Limits

- This record states only what was run. No statement here rests on reading the source of v0.18.0.
- Linux, a real agent with a model, and other faults were not run.
- The times ending in `-08:00` and the daemon log times are those of the machine's clock, as in earlier records.

## What is here

One folder for each run, `results.jsonl`, `harness-patches/`, and the scripts `drive.py`, `rest.sh` and `daemonlog.py`. The scripts
use `recheck/`, which is not in this repository yet; the checker of the runs is the one of round 2. Paths are replaced by
`$FAULT_LAB`, `$RECHECK_LAB` and `$REPO`. Left out: databases, installs, work folders and service logs.
