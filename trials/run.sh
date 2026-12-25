#!/bin/bash
# usage: trials/run.sh {pc|pm|hk} <run_trial.py args...>   One run, from `env -i`, with a throwaway HOME and loopback only.
set -e
R=$(cd "$(dirname "$0")/.." && pwd)
L=${TRIAL_LABS:?set TRIAL_LABS to the lab folder }
kind=$1; shift
lab=$L/$kind
mkdir -p "$lab/userhome"
SYS=$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin
V=(PATH="$SYS" FAULT_LAB="$lab")
case $kind in
  pc) sys=paperclip ;;
  pm) sys=puppetmaster ;;
  hk) sys=hermes-kanban
      V=(PATH="$lab/hermes/venv/bin:$SYS" FAULT_LAB="$lab" FAULT_LAB_HERMES_SRC="$L/src/hermes-agent"
         FAULT_LAB_HERMES_FAKE_PORT=18981 FAULT_LAB_HERMES_NO_UPDATE_CHECK=1) ;;
  *) echo "bad kind $kind"; exit 2 ;;
esac
for i in $(seq 1 40); do  # at most 20 minutes
  awk -v l="$(sysctl -n vm.loadavg | awk '{print $2}')" 'BEGIN{exit !(l>=20)}' || break
  [ "$i" = 40 ] && { echo 'load stays high: not run'; exit 3; }
  echo waiting load; sleep 30
done
exec env -i HOME="$lab/userhome" TMPDIR="${TMPDIR:-/tmp}" LANG=en_US.UTF-8 DO_NOT_TRACK=1 PYTHONDONTWRITEBYTECODE=1 \
  FAULT_LAB_PC_PORT=18510 FAULT_LAB_PC_PG_PORT=18529 "${V[@]}" python3 "$R/run_trial.py" --system $sys "$@"
