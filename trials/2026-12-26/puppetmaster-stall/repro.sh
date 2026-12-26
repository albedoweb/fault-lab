#!/bin/bash
# A finished step runs again after the job was stopped for a few seconds.
# usage: PM=/path/to/puppetmaster repro.sh [seconds stopped, default 25; 0 = control]
# needs: pip install puppetmaster-ai (or the package you use), macOS or Linux, python3. No model, no key.
S=${1:-25}; PM=${PM:-puppetmaster}
D=$(mktemp -d "${RUNROOT:?}/XXXXXX"); mkdir "$D/ws" "$D/home"; git -C "$D/ws" init -q
cat > "$D/step.sh" <<X
echo "start \$\$" >> "$D/steps"; sleep 5; echo "end, exit 0" >> "$D/steps"
X
cat > "$D/cfg.json" <<X
{"goal":"toy","workers":[{"role":"B","instruction":"run the step","adapter":"shell",
 "payload":{"command":["/bin/sh","$D/step.sh"],"cwd":"$D/ws"}}]}
X
cd "$D/ws"
export HOME="$D/home" PUPPETMASTER_STATE_DIR="$D/state"
set -m   # the job gets its own process group, as in an interactive shell
"$PM" run toy --config "$D/cfg.json" > "$D/out" 2>&1 &
J=$!
trap 'kill -CONT -$J 2>/dev/null; kill -TERM -$J 2>/dev/null' INT TERM
for i in $(seq 300); do [ -s "$D/steps" ] && break; sleep 0.1; done
if [ "$S" -gt 0 ]; then
  kill -STOP -- -$J; sleep "$S"
  echo "--- before the job is continued:"; cat "$D/steps"
  kill -CONT -- -$J
fi
fg %1 >/dev/null 2>&1 || wait $J
echo "exit of run: $?"
echo "--- at the end:"; cat "$D/steps"
echo "--- files: $D"
# 2026-12-25, puppetmaster 1.57.5, macOS: 0 s -> step ran once; 25 s -> finished with exit 0 before the job was continued, then ran again; run exits 0.
