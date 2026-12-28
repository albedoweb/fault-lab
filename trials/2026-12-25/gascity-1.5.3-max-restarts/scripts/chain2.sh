#!/bin/bash
# One case per lock call, one after another:  chain2.sh CASE...
L=$(cd "$(dirname "$0")/.." && pwd)
P="$L/../../../fault-lab-public/.claude/worktrees/gas-city/probes/gas_city"
for c in "$@"; do
  [ -e "$L/logs/stop2" ] && { echo "== stop file, ending before $c"; break; }
  echo "== $c queued $(date +%T)"
  FL_GC_LAB="$L" python3 "$L/../run-lock/one_run.py" --low /usr/bin/python3 "$P/run.py" "$c" 2>&1
  echo "== $c done $(date +%T)"
done
