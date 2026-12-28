#!/bin/sh
# usage: chain.sh [--dry] ; per report: 1 run on a version with the fault (must be BAD), 3 runs on 1.58.0. One queue place per run.
M=$(cd "$(dirname "$0")" && pwd); Q=$(dirname "$(dirname "$M")")/run-lock/one_run.py; cd "$M" || exit 1
for job in "331 1.56.3 bad" "331 1.58.0 1" "331 1.58.0 2" "331 1.58.0 3" \
           "332 1.56.3 bad" "332 1.58.0 1" "332 1.58.0 2" "332 1.58.0 3" \
           "338 1.57.5 bad" "338 1.58.0 1" "338 1.58.0 2" "338 1.58.0 3"; do
  if [ "$1" = --dry ]; then python3 "$M/run.py" $job --dry || exit 1
  else python3 "$Q" --slot python3 "$M/run.py" $job; echo "rc=$? $job"; fi
done
echo END
