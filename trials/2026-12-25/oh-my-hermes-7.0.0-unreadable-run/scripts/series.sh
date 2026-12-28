#!/bin/bash
# The rest of the store probes, one run at a time through the one-run lock. Stops by itself; no run after 10 h.
# Stop it: kill the pid in series.pid (check the start time written beside it), or `touch STOP` here.
L=$LAB
END=$(( $(date +%s) + 36000 ))
one() {
  [ -e "$L/STOP" ] && { echo "STOP file: ended"; exit 0; }
  [ "$(date +%s)" -gt "$END" ] && { echo "10 h passed: ended"; exit 0; }
  echo "== $1 $2 $(date -u +%FT%TZ)"
  "$L/go.sh" "$1" "$2"
}
one t7 claim90
one t7 done30-t2000
one t6 control
python3 -I - "$L" <<'PY' || { echo "t6 control not as expected: series ended"; exit 1; }
import glob, json, os, sys
f = sorted(glob.glob(sys.argv[1] + '/runs/t6-control-*/facts.json'), key=os.path.getmtime)[-1]
d = json.load(open(f))
assert d.get('starts') == {'A': 1, 'B': 1, 'C': 1, 'D': 1} and d.get('replies'), d.get('starts')
PY
for i in 1 2 3; do for c in truncated newer removed; do one t6 $c; done; done
echo "SERIES-DONE $(date -u +%FT%TZ)"
