#!/bin/sh
# oh-my-hermes record probe: v7.0.0 control, 3 cut in half, 3 unknown schema; then main HEAD one of each. Each under the run lock.
F=$ROUND2/recheck-four; R2=$ROUND2; O=$F/code/omh
one() { # lab case plugin
  echo "== $1 $2 $(date -u +%H:%M:%S)"
  python3 $R2/run-lock/one_run.py /usr/bin/env ROUND2=$R2 STORE_LAB=$O/$1 OMH_PLUGIN="$3" /bin/bash $O/repo/probes/store/run.sh t6 $2
}
one lab control ""
for i in 1 2 3; do one lab truncated ""; one lab newer ""; done
M=$O/src/main/src/plugin_bundle/omh
one lab-main control $M; one lab-main truncated $M; one lab-main newer $M
echo SERIES_DONE
