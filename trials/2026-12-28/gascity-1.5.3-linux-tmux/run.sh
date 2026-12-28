#!/bin/bash
# Shakedown (3 min), then one trial (20 min). Run through the queue: one_run.py --slot ./run.sh
cd "$(dirname "$0")" || exit 1
B=$PWD
[ -e run ] && { echo "run/ exists already; not overwriting"; echo END; exit 1; }
one() {  # label seconds
  mkdir -p "run/$1"
  docker run --rm --name "faultlab-gc-$1-$$" --network none --memory 4g --cpus 2 \
    -v "$B/harness:/h:ro" -v "$B/run/$1:/out" faultlab-gascity:1.5.3 bash /h/trial.sh "$2"
  echo "$1 container exit $?"
  python3 -I harness/summary.py "run/$1" > "run/$1/summary.txt"
}
date -u; one shakedown 180
if [ -s run/shakedown/starts ]; then
  one trial 1200; cp run/trial/summary.txt summary.txt
else
  echo "shakedown recorded no start: trial NOT run"; cp run/shakedown/summary.txt summary.txt
fi
date -u; echo END
