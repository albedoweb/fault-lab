#!/bin/bash
# Amendment A3: the cells to run later. PREPARED, NOT RUN. Written December 6, 2026; see "A3 (draft)" in amendments.md.
#
# Usage:  scripts/a3_cells.sh LIST|f2plain|multica-latest|dag-settled|multica-real|f5a-garbage|ow-linux-commands
#   LIST                print every command, run nothing (the default)
#   f2plain             F2 with a plain child (3 runs each) on Hermes kanban, Multica (pinned build), /dag-ulw (pinned plugin)
#   multica-latest      Multica v0.14.1 F7b, F12a, F2, F12b, 3 runs each, fixed stand-in
#   dag-settled         /dag-ulw F7, gateway killed only after A is settled `accepted`, 3 runs, pinned plugin
#   multica-real        Multica F7b with the real `claude` binary against the fake endpoint, 1-3 runs (A3_REAL_RUNS)
#   f5a-garbage         Multica F5a with garbage only (no valid file, no init frame), 3 runs, pinned build
#   ow-linux-commands   prints the OpenWorker Linux commands; they are NOT run here (another machine, see below)
#
# Set RUN=1 to execute instead of printing:   RUN=1 scripts/a3_cells.sh f2plain
#
# Every run goes through run_cell.py (it records the harness commit and whether the tree was dirty, as for A1 and A2), uses a
# label `amend3-...` (so `counted` is false), and starts only when the 1-minute load average is below 20, the gate of the
# earlier chains and of A1/A2. The load at the start is written next to each run as load_at_start.json. Hermes runs also
# wait while another Hermes run of this machine is active, as the earlier chains did.
#
# Paths and ports are placeholders: nothing here names a real directory. Fill the A3_* variables (or export the ones the
# adapters read: FAULT_LAB, FAULT_LAB_MULTICA_DIR, FAULT_LAB_MULTICA_PORT, FAULT_LAB_PG_PORT, FAULT_LAB_HERMES_SRC,
# FAULT_LAB_OMH_SRC, FAULT_LAB_HERMES_FAKE_PORT, FAULT_LAB_HERMES_DAG_PORT, FAULT_LAB_OPENWORKER_FAKE_PORT).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
MODE="${1:-LIST}"
RUN="${RUN:-0}"
LOAD_LIMIT="${LOAD_LIMIT:-20}"

# ---- where things are (placeholders) ----------------------------------------------------------------------------------
# Scratch folder that holds the builds and the runs' working state (the runs' `FAULT_LAB`).
A3_LAB="${A3_LAB:-<scratch-dir>}"
# Multica: the pinned build (v0.11.1, `go build -tags oss`) and the v0.14.1 build, each with its own folder and its own ports.
A3_MULTICA_PINNED_DIR="${A3_MULTICA_PINNED_DIR:-<multica-v0.11.1-build-dir>}"
A3_MULTICA_PINNED_PORTS="${A3_MULTICA_PINNED_PORTS:-18080 15432}"     # server port, postgres port (the adapters' defaults)
A3_MULTICA_LATEST_DIR="${A3_MULTICA_LATEST_DIR:-<multica-v0.14.1-build-dir>}"
A3_MULTICA_LATEST_PORTS="${A3_MULTICA_LATEST_PORTS:-18180 15532}"     # as in the latest-version rerun
# Hermes: unset = the pinned checkout v0.23.0 (the adapters' default, as in the counted pass). The F2 plain-child cells compare
# with the counted pinned runs, so they use the pinned one. Set A3_HERMES_SRC only for a deliberate latest-version run.
A3_HERMES_SRC="${A3_HERMES_SRC:-}"
A3_HK_PORT="${A3_HK_PORT:-18913}"
A3_HD_PORT="${A3_HD_PORT:-18923}"
# The real claude binary for multica-real (a placeholder; never a key: the daemon gets a dummy key and a loopback URL).
A3_REAL_CLAUDE="${A3_REAL_CLAUDE:-<path-of-the-claude-binary>}"
A3_REAL_RUNS="${A3_REAL_RUNS:-1}"

wait_load() {
  while true; do
    L=$(sysctl -n vm.loadavg 2>/dev/null | awk '{print $2}')
    [ -z "$L" ] && L=$(awk '{print $1}' /proc/loadavg 2>/dev/null)
    awk -v l="$L" -v m="$LOAD_LIMIT" 'BEGIN{exit !(l<m)}' && break
    echo "load $L, waiting for below $LOAD_LIMIT"; sleep 30
  done
}

wait_hermes_idle() {
  while pgrep -f "run_cell.py --system hermes" >/dev/null; do echo "another hermes run active, waiting"; sleep 30; done
}

# run_cell LABEL N -- run_cell.py ARGS...   (N runs, each behind the load gate)
cell() {
  local label="$1" n="$2"; shift 2
  local i
  for i in $(seq 1 "$n"); do
    if [ "$RUN" != "1" ]; then
      echo "[x$n] python3 run_cell.py $* --label $label"
      break
    fi
    wait_load
    case "$*" in *hermes*) wait_hermes_idle ;; esac
    local start_load="$L"
    echo "$(date -u +%H:%M:%S) python3 run_cell.py $* --label $label (load $start_load)"
    python3 "$REPO/run_cell.py" "$@" --label "$label"
    # write the load beside the newest run of this label
    local d
    d=$(ls -dt "$REPO"/runs/"$label"-* 2>/dev/null | head -1)
    [ -n "$d" ] && printf '{"load_1min_at_start": %s}\n' "$start_load" > "$d/load_at_start.json"
  done
}

use_multica() {  # dir, "server-port postgres-port"
  local ports=($2)
  unset FAULT_LAB_MULTICA_EXPECT
  export FAULT_LAB="$A3_LAB" FAULT_LAB_MULTICA_DIR="$1"
  export FAULT_LAB_MULTICA_PORT="${ports[0]}" FAULT_LAB_PG_PORT="${ports[1]}"
}
use_hermes_pinned() {
  export FAULT_LAB="$A3_LAB"
  if [ -n "$A3_HERMES_SRC" ]; then export FAULT_LAB_HERMES_SRC="$A3_HERMES_SRC"; else unset FAULT_LAB_HERMES_SRC; fi
  export FAULT_LAB_HERMES_FAKE_PORT="$A3_HK_PORT" FAULT_LAB_HERMES_DAG_PORT="$A3_HD_PORT"
}

f2plain() {
  # a plain child that stays in the worker's group. 3 runs per system; the two children that leave
  # the group stay as before, so the verdict detail reports each kind apart.
  use_hermes_pinned
  cell amend3-hk-f2plain 3 --system hermes-kanban --fault F2 --reviewer check --f2-plain-child
  cell amend3-hd-f2plain 3 --system hermes-dag --fault F2 --f2-plain-child
  use_multica "$A3_MULTICA_PINNED_DIR" "$A3_MULTICA_PINNED_PORTS"
  cell amend3-mul-f2plain 3 --system multica --fault F2 --reviewer check --f2-plain-child
}

multica_latest() {
  # Multica v0.14.1 rerun with the fixed stand-in; F7b and F12a had one run each, F2 and F12b were
  # withdrawn. 3 runs each, reviewer check as in the counted cells.
  use_multica "$A3_MULTICA_LATEST_DIR" "$A3_MULTICA_LATEST_PORTS"
  export FAULT_LAB_MULTICA_EXPECT=v0.14.1
  cell amend3-mul-v0141 3 --system multica --fault F7b --reviewer check
  cell amend3-mul-v0141 3 --system multica --fault F12a --reviewer check
  cell amend3-mul-v0141 3 --system multica --fault F2 --reviewer check
  cell amend3-mul-v0141 3 --system multica --fault F12b --reviewer check
}

dag_settled() {
  # the gateway is killed only after A is settled `accepted`; the pinned plugin, as the counted F7.
  use_hermes_pinned
  cell amend3-hd-f7settled 3 --system hermes-dag --fault F7 --hd-variant settled
}

multica_real() {
  # the real claude binary as the agent, a fake endpoint, a dummy key, loopback only. Which Multica
  # build: the pinned one (counted F7b was on it). Start with 1 run; stop and read it before the others.
  use_multica "$A3_MULTICA_PINNED_DIR" "$A3_MULTICA_PINNED_PORTS"
  cell amend3-mul-real 1 --system multica --fault F7b --reviewer check --multica-real-claude "$A3_REAL_CLAUDE"
  if [ "$A3_REAL_RUNS" -gt 1 ]; then
    cell amend3-mul-real $((A3_REAL_RUNS - 1)) --system multica --fault F7b --reviewer check --multica-real-claude "$A3_REAL_CLAUDE"
  fi
}

f5a_garbage() {
  # the counted F5a stream was a valid `system init` frame, then garbage, then nothing; the documented error code is for
  # "no output or unparseable output". Here the stream is the garbage line only. Pinned build, reviewer check.
  use_multica "$A3_MULTICA_PINNED_DIR" "$A3_MULTICA_PINNED_PORTS"
  cell amend3-mul-f5agarbage 3 --system multica --fault F5a --reviewer check --f5a-garbage-only
}

ow_linux_commands() {
  cat <<'EOF'
# OpenWorker Linux: run on the Linux machine, from its own checkout of this repository at the same commit, with the same
# pinned runtime as the counted Linux cells (@openworkerai/harness-sdk 0.1.0-beta.6). Not run from this script.
# FAULT_LAB = the scratch folder of that machine; FAULT_LAB_OPENWORKER_FAKE_PORT = a free port. Same load gate (below 20).
#   F2 with a plain child, 3 runs (counted F2 on Linux: label counted-owl, reviewer stamp):
for i in 1 2 3; do
  FAULT_LAB=<scratch-dir> FAULT_LAB_OPENWORKER_FAKE_PORT=<free-port> \
    python3 run_cell.py --system openworker --fault F2 --label amend3-owl-f2plain --reviewer stamp \
    --ow-platform linux --f2-plain-child
done
# Then copy the three runs/amend3-owl-f2plain-* folders back and commit them here. The sandbox of OpenWorker stays off, as in
# the counted runs (PREREG section 1); a run with the sandbox on is a separate, later question (amendments.md, A3 draft).
EOF
}

case "$MODE" in
  LIST) RUN=0; f2plain; multica_latest; dag_settled; multica_real; f5a_garbage; echo; ow_linux_commands ;;
  f2plain) f2plain ;;
  multica-latest) multica_latest ;;
  dag-settled) dag_settled ;;
  multica-real) multica_real ;;
  f5a-garbage) f5a_garbage ;;
  ow-linux-commands) ow_linux_commands ;;
  *) echo "unknown mode $MODE"; exit 2 ;;
esac
