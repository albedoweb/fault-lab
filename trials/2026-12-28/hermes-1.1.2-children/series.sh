#!/bin/sh
# Control first; the three runs with the hang only if the control is usable. Ends with END.
# Start in the background: ./series.sh > series.log 2>&1
cd "$(dirname "$0")" || exit 2
mkdir -p runs
one() { ONE_RUN_FIRST=1 python3 ../run-lock/one_run.py --slot python3 -I "$PWD/run.py" "$1" "$2" > "runs/$2.out" 2>&1; echo "$2 rc=$?"; grep -E "usable|USABLE|FAILED|child |cleanup:" "runs/$2.out"; }
one control c1
if grep -q " usable$" runs/c1.out; then
  for n in h1 h2 h3; do one hang "$n"; done
else
  echo "control not usable, stopped"
fi
echo END
