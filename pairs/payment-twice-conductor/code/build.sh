#!/bin/sh
# python3 <round2>/run-lock/one_run.py sh build.sh
cd "$(dirname "$0")" && docker build -t faultlab-conductor-worker .
