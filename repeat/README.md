# Repeat one of my findings with one command

For a reader who doubts a finding. Four are about Puppetmaster, two about [Paperclip](#paperclip), two about [Multica](#multica),
one about [Hermes Agent and one about oh-my-hermes](#hermes-agent-and-oh-my-hermes). Run the commands from the root of this
repository.

An answer like `no result` or `could not test` proves nothing in either direction: the moment of the finding was not reached.
The line says what was missing. Run it again with `--keep` and read the logs in the folder it names.

## Puppetmaster

Each script installs an exact Puppetmaster version from PyPI, runs the steps of the
report, and prints for each version `RESULT <version>:` with `goes wrong`, `does not go wrong`, or `no result: <what was
missing>`. The last lines repeat the answer of each version.

```sh
python3 repeat/pm_332.py     # the version that goes wrong, then the first version with the fix
python3 repeat/pm_332.py --version 1.58.0     # one version of your choice
python3 repeat/pm_332.py --keep               # keep the temporary folder with the logs
```

You need macOS or Linux, Python 3.10 or newer with `venv` and `pip`, `git` for #338, about 200 MB of free disk and a
network for the install. No model, no key, no account.

| Script | Report | What it shows | Goes wrong | With the fix | Took here, both versions |
|---|---|---|---|---|---|
| `pm_332.py` | [#332](https://github.com/professorpalmer/Puppetmaster/issues/332) | A worker is killed; its command runs on past the 30 s limit | 1.56.3 | 1.57.3 | 90 s |
| `pm_338.py` | [#338](https://github.com/professorpalmer/Puppetmaster/issues/338) | The job is stopped for 25 s and continued; a finished step runs again | 1.57.5 | 1.57.6 | 65 s |
| `pm_343.py` | [#343](https://github.com/professorpalmer/Puppetmaster/issues/343) | A step hits its limit; a child in its own session runs on | macOS 1.58.0, Linux 1.57.9 | macOS 1.59.0, Linux 1.58.0 | 20 s |
| `pm_344.py` | [#344](https://github.com/professorpalmer/Puppetmaster/issues/344) | A command that ended during a 40 s stop is recorded as failed | 1.57.9 | 1.58.0 | 96 s |

"Here" is one Mac (arm64) with Python 3.15, one run of each version, with other runs going on beside. The times
include the install.

- #332: 1.57.1 was a first fix that covered part of the case. I did not run it, so the script takes 1.57.3.
- #343: the answer depends on the system. On macOS I saw it with `/bin/sleep` as the child; a Python child was gone.
  The scripts choose the two versions by the system. The maintainer names a gap that stays on macOS; I did not test it.
- #344: needs macOS and Python 3.15. Elsewhere the script says `no result` and installs nothing.

### What it changes on your computer

Nothing outside one new temporary folder. The folder holds the virtual environment, a HOME of its own, and the logs.
It is removed at the end. Your own Puppetmaster, settings and projects are not used. The scripts end only processes
they started, also after Ctrl-C, and say if one is left. `kill -9` of the script itself skips that cleanup.

### What the answer does not show

- One run is not a rate. `goes wrong` says it happened in this run, not how often it happens to you.
- `does not go wrong` covers these steps only, on this system and Python.
- The steps are scripted shell commands, not a real agent. The stop is `kill -STOP`, not a sleeping laptop.
- #344 has no control run without the stop.

## Paperclip

Each script installs one exact Paperclip version from npm, starts its server on 127.0.0.1 with a new database, runs
scripted `process` agents, and ends with a line `RESULT:` with `goes wrong`, `does not go wrong` or
`could not test: <what was missing>`, and then `END`.

```sh
python3 repeat/pc_27243.py                          # the newest version I set here, 2026.1221.0
python3 repeat/pc_11978.py --version 2026.1214.0    # one version of your choice
python3 repeat/pc_11978.py --keep                   # keep the temporary folder with the logs
python3 repeat/pc_11978.py --npm-cache DIR          # keep the downloads for the next call
```

You need macOS or Linux, Python 3.10 or newer, Node 24.11 or newer with npm (I used 24.22.2), about 5 GB of free disk and a
network for the install. No model, no key, no account.

| Script | Report | What it shows | The finding | Took here |
|---|---|---|---|---|
| `pc_27243.py` | [#27243](https://github.com/paperclipai/paperclip/issues/27243) | A command exits 0 and leaves a program that holds its output; the run stays `running`, with a time limit it ends `timed_out` | 2026.1221.0 | 143 s |
| `pc_11978.py` | [#11978](https://github.com/paperclipai/paperclip/issues/11978) (not mine; I added a reproduction) | The server is killed and restarted; the agent's command runs on past its time limit | 2026.1214.0, still on 2026.1221.0 | 153 s; 146 s |

"Here" is one Mac (arm64), one run, with other runs going on beside. The times include the install. I know no release
with a fix for either.

- #27243: the report sleeps 300 s with a limit of 60 s; the script sleeps 60 s with a limit of 20 s. Its command also
  notes the process ids, so that the script can prove the command ended and can stop the program.
- #11978: the report's short steps run `sleep 600` and install with `npx`; the script runs a small Python command that
  sleeps 600 s, and starts the server itself, not through the CLI.

### What it changes on your computer

One new temporary folder with the install, a HOME of its own, the database and the logs, removed at the end. Paperclip's
own Postgres puts a socket and a lock file in `/tmp` and removes them when it stops. Your `~/.paperclip` and your own
Paperclip are not used. The scripts end only processes they started. `kill -9` of the script itself skips that cleanup.

### What the answer does not show

- One run is not a rate.
- `does not go wrong` covers these steps only, on this system and Node version.
- The `process` adapter only. I did not test the other adapters.
- #27243: a version that waits more than 8 s before it closes a finished run would read as `goes wrong` in the half
  without a limit.

## Multica

Each script clones Multica at a release tag, builds the server and the CLI with Go, fetches PostgreSQL 17 binaries from
npm, starts the server in a container and the daemon and a new database on your computer, gives one issue to a scripted
agent, and ends with `RESULT:` and then `END`.

The server runs in a Docker container because Multica's server takes no listen address and would otherwise listen on all
your network interfaces; its port is published on 127.0.0.1 only.

```sh
python3 repeat/mu_12944.py                        # the version of the finding, v0.11.1
python3 repeat/mu_12944.py --version v0.18.0      # one release of your choice
python3 repeat/mu_7615.py --keep                  # keep the temporary folder with the logs
python3 repeat/mu_12944.py --start-only           # build, start, check the addresses, stop
python3 repeat/mu_7615.py --go-cache DIR --npm-cache DIR    # keep the downloads and the build cache
```

You need macOS with Docker Desktop (I did not make it work with plain Docker on Linux: there the container cannot reach
PostgreSQL on 127.0.0.1, and the script says `could not test`), Python 3.10 or newer, git, Go (1.26.9 or newer, or one
that can fetch it; I used 1.27.3), Node with npm, the image `python:3.12.16-slim` (Docker fetches it), about 6 GB of
free disk and a network for the install. No model, no account.

| Script | Report | What it shows | v0.11.1 | v0.18.0 |
|---|---|---|---|---|
| `mu_7615.py` | [#7615](https://github.com/multica-ai/multica/issues/7615) (not mine) | An agent is stopped at its time limit; processes it started outside its group run on next to the retry | 86 s, goes wrong | 90 s, does not |
| `mu_12944.py` | [#12944](https://github.com/multica-ai/multica/issues/12944) | The daemon is killed and started again; a second agent starts while the first still works | 65 s, goes wrong | 71 s, does not |

The times are of one Mac (arm64), one run, with other runs going on beside, and include the build.

- My records say #7615 was fixed in v0.17.2 and #12944 in v0.17.0.
- #7615: the report is about cancelling a task and shows a shell stub. The script repeats my form of it: a time limit
  (`--agent-timeout 20s`, off by default) and the retry that follows.
- #12944: the fix acts when the daemon starts again. Until then the old agent works on, and the script does not judge that.

### What it changes on your computer

One new temporary folder with the source, the build, the database, a HOME of its own and the logs, and one container and
one network named `faultlab-repeat-mu-...` (at most 4 GB and 2 CPUs, nothing of your disk mounted). All are removed at
the end, also after a failure or Ctrl-C; the Docker image `python:3.12.16-slim` stays. Your `~/.multica`, your own
Multica and your agents are not used. Once the server is up, the script reads `lsof` and `docker ps`, prints where the
run listens, and stops if anything is open to other computers. The scripts end only processes they started. `kill -9` of
the script itself skips that cleanup.

### What the answer does not show

- One run is not a rate.
- `does not go wrong` covers these steps only, on this system.
- The agent is a script, not a real `claude`.
- The server is built with `-tags oss`, for Linux, and runs in a container. In my records it ran on macOS without one.

## Hermes Agent and oh-my-hermes

Each script clones one Hermes Agent release tag, installs it with `uv sync --frozen` from the tag's lock file into a
temporary folder, plays the model with a script on 127.0.0.1, ends with `RESULT:` and then `END`. One version per call.

```sh
python3 repeat/hm_77862.py                       # Hermes v1.1.2, the newest I ran this for
python3 repeat/hm_77862.py --tick 1              # the dispatcher interval of my recorded runs
python3 repeat/omh_3732.py                       # the plugin version that goes wrong, v5.0.3
python3 repeat/omh_3732.py --version v5.0.8      # the release with the fix
python3 repeat/omh_3732.py --keep                # keep the temporary folder with the logs
python3 repeat/omh_3732.py --uv-cache DIR        # keep the downloads for the next call
```

You need macOS or Linux (I ran them on macOS only), Python 3.10 or newer, git, [uv](https://docs.astral.sh/uv/), about 3
GB of free disk and a network. uv fetches Python 3.14 for Hermes into the temporary folder if it has to. No model, no
key, no account.

| Script | Report | What it shows | Goes wrong | With the fix | Took here |
|---|---|---|---|---|---|
| `hm_77862.py` | [#77862](https://github.com/NousResearch/hermes-agent/issues/77862) (not mine; I added a comment with my data) | A kanban card hits its time limit; children in their own group or session run on beside the retry | v1.1.2 | I know no release with a fix | 2 to 3 min |
| `omh_3732.py` | [#3732](https://github.com/rlaope/oh-my-hermes/issues/3732) | The gateway is killed before the lead accepts a finished step; the step runs again | v5.0.3 with Hermes v0.23.6 | v5.0.8 with Hermes v1.0.8 | 2 to 3 min |

"Here" is one Mac (arm64), one run, with other runs going on beside. The times include the install.

- #77862: the dispatcher interval is the default of Hermes, 60 s; my recorded runs used 1 s (`--tick 1`). The script
  prints the interval it used. There is no version that goes right, so the control is a plain child of the same command:
  it has to be gone, or the script says `could not test`.
- #77862: my records also show a `terminal(background=true)` command that lived on. Hermes does that on purpose, and
  the script does not start one.
- #3732: each plugin release is run with the Hermes release of my records (`--hermes TAG` for another one), so the two
  runs differ in both. My reported runs were on plugin 4.0.7 and v5.0.3.
- #3732: the words and the two answers are explained [below](#3732-in-plain-words).

### #3732 in plain words

- `dag-ulw`: a way of working that the oh-my-hermes plugin adds to Hermes (typed as `/dag-ulw` in a chat). The work is
  written down as a graph: a set of tasks, and which of them must wait for which.
- Step: one task of that graph. Here A and B can run side by side, and C and D wait.
- Lead: the agent in the chat. It does not do the steps itself. It asks the plugin what to hand out, gives each step to
  a worker (a child agent), reads the worker's report and decides about it.
- Settle, accept: the lead records its decision about a step in the plugin's run record. That is "to settle" it. A step
  settled as `accepted` counts as done.
- `ready`: the call with which the lead asks the plugin "what can be worked on now?". The reply lists the tasks to hand
  out, and may tell the lead in words what else to do.

No model takes part. The lead and the workers are scripts: the lead is `adapters/hermes_dag/fake_endpoint.py` (it
answers in place of the model), and a worker runs `fw/fw.py`, which writes each start and end of a step into a log.

The run: A finishes and writes its report while B still works, and the lead has not yet settled A. The script kills the
gateway, the Hermes process that runs the workers here. Then it opens the same chat again, and the lead calls `ready`.

| Version | What the lead does after the restart | Starts | Answer |
|---|---|---|---|
| v5.0.3 | `ready` hands out A and B; the lead passes both on, so the finished A runs again | A 2, B 2 | `goes wrong` |
| v5.0.8 | `ready` hands out B and asks to review A's report; the lead reads it and accepts A | A 1, B 2 | `does not go wrong` |

- `goes wrong` needs: A started once and had ended before the kill, and its second start came after the reply to `ready`
  handed it out again.
- `does not go wrong` needs: the second chat ended with exit code 0, A was not handed out after the restart, A is
  accepted in the run record at the end, and B started again.
- Anything else is `could not test`, also if the script finds no gateway process to kill.
- The fix: v5.0.8 is the version I checked. 5.0.4 to 5.0.7: not checked.
- With v5.0.8 the reply only asks. The stand-in lead does what it asks. I did not test whether a real model does it too.

### What it changes on your computer

One new temporary folder with the clone, the install, a HOME and a HERMES_HOME of its own and the logs, removed at the
end. Your `~/.hermes` and your own `hermes` command are not used: every process gets a new environment, and nothing is
started if HERMES_HOME is not inside that folder. `gateway install` and `setup` are not called. On macOS Hermes would
start its background gateway as a launchd job; the scripts put a `launchctl` that refuses first on the PATH, so the
gateway is a plain child process. On a Mac the temporary folder is under `/private/var`, which Hermes protects as a
system place: `omh_3732.py` then sets Hermes's own `approvals.single_query_mode: approve` for this run, else the
scripted worker could not write its report. The gateway may put a control socket under `/tmp/hermes-gw-<hash>`; the
script removes the folder that belongs to its own run. The scripts end only processes they started. `kill -9` of the
script itself skips that cleanup.

### What the answer does not show

- One run is not a rate.
- `does not go wrong` covers these steps only, on this system.
- The lead and the workers are scripts, not a model. The network is not blocked while Hermes runs.
- The gateway is not run as a launchd or systemd service.
