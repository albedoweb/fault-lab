# Puppetmaster 1.59.0 against #343 and #344, December 28, 2026 (UTC)

**These are trial runs, not counted, and not part of round 1 or round 2.** Scripted steps, no model. A few runs show that something
happened; they are not a rate. 1.59.0 is on PyPI since December 28, 04:45 UTC. It is the answer to the macOS case that
[1.58.0 left open](../puppetmaster-1.58.0/README.md).

| Case | Where | 1.59.0 | Before |
|---|---|---|---|
| [#343](https://github.com/professorpalmer/Puppetmaster/issues/343): a child `/bin/sleep` in its own session, after the 3 s limit of its step | macOS | gone, 3 of 3 | 1.58.0: alive, 1 of 1 beside these runs, 3 of 3 earlier the same day |
| #343, the child is a Python program | macOS | gone, 3 of 3 | 1.58.0: gone, 3 of 3 |
| #343, `sleep` in 3 runs and a Python program in 3 | Linux | gone, 6 of 6 | 1.58.0: gone, 6 of 6 |
| Control: a child in the same session | macOS | gone, 1 of 1 | not run |
| Control: a child in the same session | Linux | gone, 6 of 6 | 1.58.0: gone, 6 of 6 |
| [#344](https://github.com/professorpalmer/Puppetmaster/issues/344): the command ends while the job is stopped for 40 s, step limit 20 s | macOS | recorded complete, 3 of 3 | 1.58.0: recorded complete, 3 of 3 |

macOS: 26.7, arm64, Python 3.15.2. Linux: Debian 12 container without network, Python 3.12.16. The look at the child is 2 s after the
run ended. My script ended only the one child that 1.58.0 left alive.

So both reports are fixed in what I ran: #343 on Linux since 1.58.0 and on macOS since 1.59.0.

**Added December 29, 2026 (UTC).** For the six Linux runs with `sleep`, "gone" means that `ps` did not find the child, and nothing in this
folder showed that `ps` could find one there. I looked in the image of those runs: it finds a running `sleep` in both kinds of session,
6 of 6, and says gone only after I had killed it (`look-check.sh`, `logs/limit-linux-look-check.txt`). No result changes.

## Limits

- The maintainer [names one gap that stays on macOS](https://github.com/professorpalmer/Puppetmaster/issues/343): for a shell step in a
  flow, and when the worker itself is killed, a system program that already lost its parent can still be missed. I did not test that.
- `puppetmaster setup` was not run; these runs use only `pip install` and `puppetmaster run` with a scripted step.
- The stop in #344 is `SIGSTOP`. It is not a laptop sleep.
- Other programs of ours ran on the same Mac at the time.

## What is here

`limit-macos.sh` with `step.py`, `limit.sh`, `pause.sh`: the scripts. `logs/`: their output. `limit-macos/`, `limit/`, `pause/`: one folder
for each run. `verdict.json` was made by a script from the lines of the log that it quotes, for `pause/` also from the saved states.
Paths are replaced by `$LAB`. Left out: databases, work folders, installs.
