# Reproducing a cell

Written December 16, 2026, for maintainers who want to repeat one result. It is assembled from the adapters' code and
`NOTES.md` (the full working journal). Nobody outside the author's machine has run these steps yet; if one fails,
please open an issue here.

Every run needs Python 3, a scratch directory outside the repository, and nothing else from the internet: each system
talks to a local fake model endpoint with a dummy key. Run records are written to `$FAULT_LAB/runs/<run id>/`.

```sh
export FAULT_LAB=<scratch dir>
python3 -m unittest discover -s tests      # the harness's own tests
```

One run folder holds `ledger.jsonl` (every worker start and end, with pid and pgid, written by the worker itself),
`actors.jsonl` (what the harness did: kills, restarts), `status.json` (what the system says), `verdict.json` (the
checker), `fault.json` and `run.json` (versions, settings, machine load).

## Multica

Tested: v0.11.1 (`e1fe10d6`) and v0.14.1 (`49e38a0b`), server built with the open-source tag, macOS arm64.

1. Build into a directory of its own (`$FAULT_LAB/multica`, or any directory named by `FAULT_LAB_MULTICA_DIR`):
   ```sh
   git clone --depth 1 --branch v0.11.1 https://github.com/multica-ai/multica <build>/src
   cd <build>/src/server
   CGO_ENABLED=0 GOOS=linux go build -tags oss -o ../../linux/server ./cmd/server
   go build -o ../../bin/ ./cmd/multica ./cmd/migrate
   ```
   Layout expected: `bin/{migrate,multica}`, `linux/server`, `src/`.

   The server runs in a Docker container (`python:3.12.16-slim`, 4 GB and 2 CPUs at most, nothing of your disk mounted) that
   is published on 127.0.0.1 only, because Multica takes a port and no address and our adapter uses a login code and a
   signing key that stand in this repository. You need a running Docker whose containers reach your computer's 127.0.0.1
   through `host.docker.internal`, as Docker Desktop does: the database stays on your computer. Plain Docker on Linux does not,
   and the run stops with a message. After each start of the server the adapter reads `lsof` and `docker ps` and stops the
   run if anything listens beyond your computer.
2. PostgreSQL 17 binaries: any install; point `FAULT_LAB_PG_BIN` at its `bin` directory.
3. A pristine database, made once per build (local throwaway user and workspace, the `scripted-a` agent):
   ```sh
   FAULT_LAB_MULTICA_DIR=<build> FAULT_LAB_PG_BIN=<pg bin> python3 adapters/multica/init_pristine.py
   ```
4. Run a cell. The daemon runs the scripted stand-in as its agent; ports 18080 (server) and 15432 (Postgres) by default.
   ```sh
   FAULT_LAB_MULTICA_DIR=<build> FAULT_LAB_PG_BIN=<pg bin> \
     python3 run_cell.py --system multica --fault F7b --reviewer check
   ```

Without such a Docker: `--multica-server-on-host` for `run_cell.py` (`FAULT_LAB_MULTICA_SERVER=host` for `init_pristine.py`)
starts the server on your computer, built with `CGO_ENABLED=0 go build -tags oss -o ../../bin/ ./cmd/server`. **It is then
reachable from your network.** Use it only on a network you trust.

Cells used in the findings:

| Cell | Command flags | What it does |
| --- | --- | --- |
| Retry beside the first agent | `--fault F7b` | SIGKILL of the daemon's process group while B's agent works, then a restart |
| Late call from the replaced attempt | `--fault F12a` | the same kill; the old agent calls the API 14 s later |
| Timeout and escaping children | `--fault F2` (add `--f2-plain-child` for a third child that stays in the group) | the agent starts children outside its process group and hangs; `--agent-timeout 20s` |
| With the real `claude` binary | `--fault F7b --multica-real-claude <path>`, and `FAULT_LAB_FAKE_RETRY_INTERRUPTED=1` to have the resumed session run the interrupted command again | the agent is the real binary against a local fake Anthropic endpoint |

## Hermes Agent kanban and oh-my-hermes `/dag-ulw`

Tested: Hermes v0.23.0 (`2bd378ed`) and v0.23.6 (`a6d60eda`); oh-my-hermes plugin 4.0.7 (`41dff0f4`) and v5.0.3.

1. A Hermes checkout: `FAULT_LAB_HERMES_SRC=<hermes-agent checkout>` (without it the adapters use
   `~/.hermes/hermes-agent`).
2. The Python runtime of a Hermes install at `$FAULT_LAB/hermes/home/installs`: install Hermes once into a throwaway
   home and copy its `installs` directory there. Every run gets a fresh isolated `HERMES_HOME` with a config that points
   at the fake endpoint; your own Hermes home is not used.
3. For `/dag-ulw`: a pristine copy of the plugin directory at `$FAULT_LAB/hermes-dag/plugin-src/omh` (from the
   oh-my-hermes checkout; `FAULT_LAB_OMH_SRC` names the checkout it came from, for the record).
4. Run a cell:
   ```sh
   python3 run_cell.py --system hermes-kanban --fault F2 --reviewer check [--f2-plain-child]
   python3 run_cell.py --system hermes-dag --fault F7 [--hd-variant settled]
   ```
   `--hd-variant settled` kills the gateway only after the lead has accepted node A.

## OpenWorker Harness

Tested: `@openworkerai/harness-sdk` 0.1.0-beta.6 from npm (`main` was `83dc779`), macOS arm64, sandbox off.

1. Install the SDK under `$FAULT_LAB/openworker/app`:
   ```sh
   mkdir -p $FAULT_LAB/openworker/app && cd $FAULT_LAB/openworker/app
   npm install @openworkerai/harness-sdk@0.1.0-beta.6
   ```
2. Run a cell (Node 24 was used). The lead is a script behind a fake Responses endpoint on port 18951.
   ```sh
   python3 run_cell.py --system openworker --fault F10 --reviewer stamp --ow-approvals always \
     --ow-model-delay 2 --ow-human-delay 60
   ```
   `--ow-model-delay` slows each fake model reply; `--ow-human-delay` is when the host answers the approval
   (default 8 s). The team's counters are in `host/team.json`, the waits in `host/events.jsonl`.
   Since December 28, 2026 the scripted lead waits only for the agents that are not finished. To repeat earlier macOS
   runs as they were, set `FAULT_LAB_OW_WAIT_ALL=1` (`amendments.md`, "OpenWorker #1074, my mistake").

The Linux cells (`--ow-platform linux`, the managed shell) and the sandbox-on cells need more setup; see `NOTES.md`.

F7 (Linux): after the engine restart the host app gives the memory-only model key again (correction of 2026-12-28 in
`amendments.md`). The published F7 runs did not. To repeat them as they were, add `--ow-no-rekey`; they are invalid as
evidence that the run stands still.
