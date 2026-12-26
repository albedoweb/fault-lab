# Recheck of Puppetmaster #338 on 1.57.6 and 1.57.9, December 26, 2026 (UTC)

**These are trial runs, not counted, and not part of round 1 or round 2.** Scripted worker, no model, one Mac (macOS arm64).
A few runs show that something happened; they are not a rate. The first runs of #338 are in
[`../../2026-12-25`](../../2026-12-25/README.md). The maintainer closed [#338](https://github.com/professorpalmer/Puppetmaster/issues/338)
on December 25 as fixed in 1.57.6.

## The script of the report, 25 s stop

| Version | Stop | Runs | Step started |
|---|---|---|---|
| 1.57.5 (shows that the test still finds the failure) | 25 s | 1 | 2 times |
| 1.57.6 | 25 s | 3 | once in each |
| 1.57.9 | 25 s | 3 | once in each |
| 1.57.6, 1.57.9 (control) | none | 1 each | once |

All nine runs ended with exit 0. The findings table counts the six runs of 1.57.6 and 1.57.9 with the stop, not the controls.

## Other stop and kill cases

Outside the findings table. 1.57.9, three runs each, with `scen.py`. After a kill of the coordinator the job was restarted with
`Orchestrator.adopt()`.

| Case | What was done | Step | Job |
|---|---|---|---|
| A | only the coordinator stopped for 25 s | started once | complete |
| B | only the worker stopped for 25 s | started once | complete |
| C | coordinator stopped, worker killed | started once, had finished | **failed**, `worker 'B' failed with exit code -9` |
| D1 | coordinator killed, worker alive | started once | complete |
| D2 | coordinator and worker killed during the command | started again, ended once | complete |
| E | coordinator, worker and command killed, lock file left | started again, ended once | complete |

C was also run once on 1.57.5, with the same result. The prediction for C was wrong: it said that the step would be given out
again and the job would complete.

`D2-v1.57.9-smoke` is one run of D2 made while the script was being tried, before the other runs.

Releases 1.57.7 and 1.57.8 were not run.

## Limits

The stop is `SIGSTOP`. It is not a laptop sleep and not a container pause, and the worker is a shell command, not an agent.

## What is here

| Path | What |
|---|---|
| `PREDICTIONS.md` | what was expected, written before the first run |
| `repro.sh`, `repro_one.sh`, `scen.py` | the code; `$LAB` stands for the folder of this job |
| `repro/` | the script of the report: `result.json` (the outcome), `steps` (every start and end of the step), `events.json` (what the system says), `run.out`, `out.txt` |
| `cases/` | cases A to E: `record.json` (the outcome and what the tester did), `steps`, `events.json`, output |

Wheels from PyPI, sha256:

- 1.57.5: see `../../../rechecks/2026-12-25-b/README.md`
- 1.57.6: `0fbd6e2e5652afa5a16a37a8da5479d409e503cd1c7c6906c74285c82320c051`
- 1.57.9: `1985a7a06d3870caa235b55acc1b2b40cac514bcdc7c5a2b54805ed16f76183d`

Home folder, lab path and host name are replaced. Left out: databases, work folders and the installs; `events.json` was exported
from the database of each run.
