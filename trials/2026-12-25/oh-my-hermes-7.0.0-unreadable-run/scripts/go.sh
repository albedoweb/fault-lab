#!/bin/bash
# go.sh {t6|t7} case : one run under the one-run lock, output kept
R2=$ROUND2
W=$REPO
python3 $R2/run-lock/one_run.py --low /usr/bin/env ROUND2=$R2 STORE_LAB=$R2/lab-store $W/probes/store/run.sh "$1" "$2" 2>&1 | tee $R2/lab-store/logs/$1-$2-$(date -u +%H%M%S).log | tail -20
