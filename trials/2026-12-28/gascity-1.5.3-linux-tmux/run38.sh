#!/bin/bash
# Same trial (20 min), one change: tmux 3.8a first in PATH. Through the queue: one_run.py --slot ./run38.sh
cd "$(dirname "$0")" || exit 1
B=$PWD; N=faultlab-gc-trial38-$$
[ -e run38 ] && { echo "run38/ exists already; not overwriting"; echo END; exit 1; }
mkdir -p run38/trial; date -u
( for i in $(seq 90); do sleep 1; docker exec "$N" test -s /tmp/w/c/starts 2>/dev/null && break; done
  docker exec -d "$N" bash /h/sessions.sh ) &
docker run --rm --name "$N" --network none --memory 4g --cpus 2 \
  -e PATH=/opt/tmux38/bin:/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin \
  -v "$B/harness:/h:ro" -v "$B/run38/trial:/out" faultlab-gascity:1.5.3 bash /h/trial.sh 1200
echo "trial38 container exit $?"
python3 -I harness/summary.py run38/trial > run38/summary.txt
date -u; echo END
