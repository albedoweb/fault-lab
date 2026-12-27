#!/bin/sh
# Each run takes the run lock by itself. Usage: sh series.sh OUTROOT  (trials); SET=counted sh series.sh OUTROOT (only after the freeze).
# OUTROOT must be empty or absent. The counted series refuses without ../FROZEN.json (freeze.py) and applies the stop rule after every run
# (table.py --stop). RUNNER replaces the locked run.py, and FROZEN the frozen file, in the unit test only.
cd "$(dirname "$0")" || exit 1
r() { if [ -n "$RUNNER" ]; then "$RUNNER" "$@"; else python3 ../../../run-lock/one_run.py python3 run.py "$@"; fi; }
[ -n "$1" ] || { echo "usage: sh series.sh OUTROOT" >&2; exit 1; }
if [ -e "$1" ] && [ -n "$(ls -A "$1")" ]; then echo "REFUSED: $1 is not empty, it holds:" >&2; ls -A "$1" >&2; exit 1; fi
frozen=$(cd .. && pwd)/FROZEN.json
if [ -n "$RUNNER" ] && [ -n "$FROZEN" ]; then frozen=$FROZEN; fi
if [ "$SET" = counted ]; then python3 table.py --ready --frozen "$frozen" || exit 1; fi
o=$(mkdir -p "$1" && cd "$1" && pwd) || exit 1
if [ "$SET" = counted ]; then
  for slot in $(python3 -c 'import table; print(*table.PLAN)'); do
    r "${slot%-*}" "$o/$slot"
    [ -d "$o/$slot" ] || mkdir "$o/$slot"  # a run that did not even start counts as run without a record
    python3 table.py "$o" --stop --frozen "$frozen" || { python3 table.py "$o" --frozen "$frozen"; exit 1; }
  done
  python3 table.py "$o" --frozen "$frozen"
else
  r doc-kill "$o/T-doc-kill"; r stable-kill "$o/T-stable-kill"; r ref-kill "$o/T-ref-kill"; r doc-nokill "$o/T-doc-nokill"
  r stable-nokill "$o/T-stable-nokill"; r doc-kill "$o/D-bank-forgets-keys" bank-forgets-keys
  r stable-kill "$o/D-bank-forgets-order-keys" bank-forgets-order-keys; r doc-kill "$o/D-no-hold" no-hold
  r doc-kill "$o/D-no-retry" no-retry; r doc-kill "$o/D-pays-twice-inside" pays-twice-inside; r doc-kill "$o/D-child-exits" child-exits
  r doc-kill "$o/D-bank-forgets-after-30s" bank-forgets-after-30s; r doc-kill "$o/D-other-timeouts" other-timeouts
  python3 table.py --trial "$o"
fi
