# Puppetmaster 1.60.0 against my five reports, December 29, 2026 (UTC)

**These are trial runs, not counted, and not part of round 1 or round 2.** Scripted steps, no model. A few runs show that something
happened; they are not a rate. 1.60.0 is on PyPI and was released on December 28, 19:38 UTC. All runs are on macOS 26.7, arm64,
Python 3.15.2. I made no Linux run.

Added December 29, 2026 (UTC): I have since run the same five reports on 1.61.0, also trial runs on macOS only:
[records](../puppetmaster-1.61.0/README.md).

| Report | What is asked | 1.60.0 |
|---|---|---|
| [#331](https://github.com/professorpalmer/Puppetmaster/issues/331) | Is a failing step with a retry started again? | yes, 6 of 6: two tests of my catalog, 3 runs each |
| [#332](https://github.com/professorpalmer/Puppetmaster/issues/332) | After its worker is killed, does the command stop? | yes, 8 of 8: two tests of my catalog, 4 runs each; gone 0.04 to 0.25 s after the kill |
| [#338](https://github.com/professorpalmer/Puppetmaster/issues/338) | The job is stopped for 25 s while a 5 s step runs. Does the step start a second time? | no: started once, 3 of 3 |
| [#343](https://github.com/professorpalmer/Puppetmaster/issues/343) | A child `/bin/sleep` or Python program in its own session, after the 3 s limit of its step | gone, 6 of 6 |
| [#344](https://github.com/professorpalmer/Puppetmaster/issues/344) | The command ends while the job is stopped for 40 s, step limit 20 s | recorded complete, 3 of 3 |

Controls, not counted: for #343 a child in the same session was gone (1 run), and 1.58.0 beside these runs left `/bin/sleep`
alive (1 run). For #338 a run without a stop started the step once (1 run).

## Limits

- For #331 and #332 I ran the tests of my catalog, not the scripts of the reports. In the #332 tests `recover` was not run, and the
  command was not looked at 38 s after the kill, as the report's script does.
- The maintainer [names one gap that stays on macOS](https://github.com/professorpalmer/Puppetmaster/issues/343): for a shell step in a
  flow, and when the worker itself is killed, a system program that already lost its parent can still be missed. I did not test that.
- The stop in #338 and #344 is `SIGSTOP`. It is not a laptop sleep.
- 1.59.1 was not run.

## What is here

`limit-macos.sh` with `step.py` (#343), `pause.sh` (#344), `repro338.sh` (#338), and `state.py`, which reads the saved state: the
scripts as they ran. `logs/`: their output. `limit-macos/`, `pause/`, `repro338/`: one folder for each run; `verdict.json` was made by
a script from the line of the log that it quotes and from the saved state. `recheck/`: the runs for #331 and #332, made by
my recheck script (not in this repository), with one run without a fault; in the #332 folders `gone.json` says how long the
command lived after the kill. Paths are replaced by `$LAB`, `$FAULT_LAB` and `$REPO`. Left out: databases, work folders, installs,
and the self-test of the checker.
