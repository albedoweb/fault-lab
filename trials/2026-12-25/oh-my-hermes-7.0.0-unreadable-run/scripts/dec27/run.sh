#!/bin/bash
# usage: probes/store/run.sh {t6|t7} <case>    One run, from `env -i`, with a throwaway HOME.
# Needs ROUND2 and STORE_LAB. Call it through the machine's one-run lock.
set -e
R=$(cd "$(dirname "$0")" && pwd)
L=${STORE_LAB:?}
exec env -i HOME="$L/userhome" TMPDIR="$L/tmp" LANG=en_US.UTF-8 DO_NOT_TRACK=1 PYTHONDONTWRITEBYTECODE=1 \
  PATH="$L/bin:${ROUND2:?}/lab-a2/hk/hermes/venv/bin:/usr/bin:/bin:/usr/sbin:/sbin" ROUND2="$ROUND2" STORE_LAB="$L" OMH_PLUGIN="${OMH_PLUGIN:-}" \
  LAB_USER="$(id -un)" "$(command -v python3)" "$R/$1.py" "${@:2}"
