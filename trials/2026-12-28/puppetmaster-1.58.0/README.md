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
