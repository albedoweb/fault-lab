# Puppetmaster 1.58.0 against #343 and #344, December 28, 2026 (UTC)

**These are trial runs, not counted, and not part of round 1 or round 2.** Scripted steps, no model. A few runs show that something
happened; they are not a rate. Both reports were made on December 27 at 23:47 UTC and closed as fixed in 1.58.0, on PyPI since
December 28, 00:57 UTC. 1.57.9 and 1.58.0 are from PyPI.

| Case | Where | 1.57.9 | 1.58.0 |
|---|---|---|---|
| [#343](https://github.com/professorpalmer/Puppetmaster/issues/343): a child in its own session, after the 3 s limit of its step | Linux | alive, 6 of 6 | gone, 6 of 6 |
| #343, the same step on macOS, the child is `/bin/sleep` | macOS | alive, 3 of 3 | **alive, 3 of 3** |
| #343, the same step on macOS, the child is a Python program | macOS | gone, 3 of 3 | gone, 3 of 3 |
| Control: a child in the same session | Linux | gone, 6 of 6 | gone, 6 of 6 |
| #343: `setup --verify-first-run codex/gpt-5` | Linux | ends in a traceback, 1 run | no traceback; "fail — Expected exactly one task", 1 run |
| [#344](https://github.com/professorpalmer/Puppetmaster/issues/344): the command ends while the job is stopped for 40 s, step limit 20 s | macOS | recorded failed (timeout), 3 of 3 | recorded complete, 3 of 3 |
| Control: a step that really runs past its limit | macOS | not run here | timeout, 3 of 3 |
| #332: the worker is killed | Linux | see [December 27](../../2026-12-27/puppetmaster-1.57.9-linux/README.md) | command gone, 3 of 3 |

Linux: Debian 12 container without network, Python 3.12.16. macOS: 26.7, arm64, Python 3.15.2. In the two Linux rows about a child it
was a Python program in 3 runs and `sleep` in 3.

## Correction, December 28, 2026

My report #343 said that on macOS the child is gone, 3 of 3. That was true only for the child I had tried, a Python program. With
`/bin/sleep` as the child, it is still running after the limit on macOS, with 1.57.9 and with 1.58.0, 3 of 3 each. So **1.58.0 fixes
this on Linux; on macOS it is open for such a child.** I
[corrected the report](https://github.com/professorpalmer/Puppetmaster/issues/343#issuecomment-8135566043) the same day.

The reason seems to be this. Puppetmaster finds a child that left the session by a mark in its environment, which it reads with `ps eww`.
macOS does not show the environment of its own programs there. In a separate look with `ps`, without Puppetmaster, the mark was also
missing for `/bin/sh`, `/bin/bash`, `/bin/zsh` and `/usr/bin/perl`; node and a Python installed with uv showed it. I ran Puppetmaster only with `sleep` and Python.

## Limits

- The container has the Codex command but no sign-in and no network. So the first-run check could not pass there; I saw only that the crash is gone.
- The stop in #344 is `SIGSTOP`. It is not a laptop sleep.
- Not tried: Alpine, a container without `ps`, a cancel in place of the limit, other adapters than `shell`.

## What is here

`limit.sh`, `verify.sh`, `kill.sh`, `pause.sh`, `past-limit.sh` with `past-limit-step.py`, `limit-macos.sh`: the scripts. `logs/`: their output. `limit/`, `pause/`, `kill/`: one folder for each
run in the findings table; `limit-macos/`: the runs of the correction; `verdict.json` was made by a script from the line of the log that it quotes, for `pause/` also from the saved states.
Paths are replaced by `$LAB`. Left out: databases, work folders, installs.

**Added December 28, 2026.** The #332 records here (`kill/`, and the log they quote) do not hold the pid of the killed worker, and the script did
not look afterwards whether that pid was gone. `kill.sh` stays here as it ran; the script for later versions writes both. No record and no result
changed.

## Reports #331, #332 and #338 again, on macOS

**Trial runs, not counted.** On December 28 (UTC) I ran the scripts of three earlier reports again with 1.58.0: 3 runs each, and 1 control
each on a version that has the fault. macOS 26.7, Python 3.15.2. Other runs were going on beside every one of these 12. A few runs show
that something happened; they are not a rate. When this was written the newest version was 1.59.0; these runs are on 1.58.0.

| Report | What is asked | Old version, 1 run | 1.58.0, 3 runs |
|---|---|---|---|
| [#331](https://github.com/professorpalmer/Puppetmaster/issues/331) | Is a failing step with `retry(2)` started again? | 1.56.3: started once; the run ended with exit 2 | started 3 times, 3 of 3; exit 2 |
| [#332](https://github.com/professorpalmer/Puppetmaster/issues/332) | After its worker is killed, is the command gone 38 s later? | 1.56.3: alive, also after `recover`; the step saved as running (read before `recover`) | gone, 3 of 3, also after `recover`; the step saved as failed |
| [#338](https://github.com/professorpalmer/Puppetmaster/issues/338) | The job is stopped for 25 s while a 5 s step runs. Does the step start a second time? | 1.57.5: started twice; exit 0 | started once, 3 of 3; exit 0 |

In [`macos-reports/`](macos-reports/): `repro331.sh`, `repro332.sh`, `repro338.sh` and `chain.sh` as they ran (what `repro332.sh` does
differently from the report is written at its top). The runner `run.py` has one change made after the runs: its judging part is now in
`verdict.py`, with the same rules. `python3 verdict.py` reads the 12 folders again and compares with what was recorded. It reads a result it
did not expect as `INVALID`: for example 2 starts in #331, or in #338 an exit other than 0, even when the step started twice. No run
here got that. Also there: `results.tsv` with one line for each run, and `runs/` with one folder
for each. `record.json` holds the versions, the times and what the runner read; `verdict.json` was made afterwards by a script from that and
the line in `results.tsv` (`GOOD` is written `PASS`, `BAD` is `FAIL`). The rest are the files the result rests on: `out.txt` and
`starts.txt` (#331), also `status.json` (#332), `steps` (#338). Paths are replaced by `$LAB`. In the #338 folders the files are one level
higher than in the run, and `out` is named `run-out.txt`. Left out: databases and the rest of the saved state, home and temporary folders,
work folders, installs, the log of the queue, and the command lines of the other runs (`record.json` keeps their number).
