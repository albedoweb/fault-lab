#!/bin/sh
# Codex CLI: what the model is told after a kill and `resume`, when one command of an `exec` script had finished.
#   CODEX_BIN=/path/to/native/codex sh repro.sh            kill while the second command still runs
#   CODEX_BIN=/path/to/native/codex sh repro.sh finished   control: kill after the script has ended
# CODEX_BIN must be the native binary (not the npm wrapper: kill -9 would hit only the wrapper). Tested: 0.180.0.
# Takes under a minute. Uses a new scratch folder under the current directory (left there), its own HOME and
# CODEX_HOME, a dummy key and a model stand-in on 127.0.0.1. It signals only processes it started.
# The scratch config turns off approvals and Codex's own sandbox: the scripted commands are the two in fake.py.
set -u
MODE=${1:-running}
PORT=${PORT:-8765}
PROXY=http://127.0.0.1:${PROXY_PORT:-9}   # dead proxy: nothing can leave the machine through it
PYTHON=${PYTHON:-python3}
[ -x "${CODEX_BIN:-}" ] || { echo "set CODEX_BIN to the codex binary"; exit 2; }
[ "$(head -c 2 "$CODEX_BIN")" = '#!' ] && { echo "CODEX_BIN is a script; give the native binary"; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
S=$(mktemp -d "$PWD/scratch.XXXXXX")
mkdir "$S/home" "$S/codex" "$S/work" "$S/tmp"
cat > "$S/codex/config.toml" <<CFG
model_provider = "fake"
approval_policy = "never"
sandbox_mode = "danger-full-access"
check_for_update_on_startup = false
cli_auth_credentials_store = "file"
[analytics]
enabled = false
[otel]
metrics_exporter = "none"
[features]
plugins = false
remote_plugin = false
apps = false
shell_snapshot = false
[model_providers.fake]
name = "fake"
base_url = "http://127.0.0.1:$PORT/v1"
wire_api = "responses"
env_key = "FAKE_KEY"
request_max_retries = 0
stream_max_retries = 0
CFG
codex() {   # exec, so that $! is the process id of codex itself
    exec env -i HOME="$S/home" CODEX_HOME="$S/codex" TMPDIR="$S/tmp" PATH=/usr/bin:/bin \
        FAKE_KEY=dummy-not-a-key HTTP_PROXY=$PROXY HTTPS_PROXY=$PROXY NO_PROXY=127.0.0.1,localhost \
        "$CODEX_BIN" exec --skip-git-repo-check -C "$S/work" "$@" </dev/null
}
now() { date -u +%TZ; }
FAKE= CODEX= BPID= BSTART=
cleanup() {   # our own processes only; the sleep only if its pid still has the same start time
    [ -n "$CODEX" ] && kill "$CODEX" 2>/dev/null
    [ -n "$BSTART" ] && [ "$(ps -o lstart= -p "$BPID")" = "$BSTART" ] && kill "$BPID" && echo "stopped the left sleep"
    [ -n "$FAKE" ] && kill "$FAKE" 2>/dev/null
}
trap cleanup EXIT
trap 'exit 130' INT TERM

"$PYTHON" "$HERE/fake.py" "$PORT" "$S/requests.jsonl" "$MODE" > "$S/fake.log" 2>&1 &
FAKE=$!
sleep 1
kill -0 $FAKE 2>/dev/null || { cat "$S/fake.log"; exit 1; }
env -i HOME="$S/home" CODEX_HOME="$S/codex" PATH=/usr/bin:/bin "$CODEX_BIN" --version 2>/dev/null

echo "$(now) start: codex exec (one exec script: 'echo DONE-A' and a $([ "$MODE" = running ] && echo 25 || echo 1) s sleep)"
( codex go > "$S/first.log" 2>&1 ) &
CODEX=$!
i=0; while [ ! -s "$S/work/a.log" ] && [ $i -lt 60 ]; do sleep 0.5; i=$((i+1)); done
[ -s "$S/work/a.log" ] || { echo "the command never ran:"; cat "$S/first.log"; exit 1; }
echo "$(now) side effect of the first command is there: a.log = $(cat "$S/work/a.log")"
i=0; while [ ! -s "$S/work/b.pid" ] && [ $i -lt 20 ]; do sleep 0.2; i=$((i+1)); done
BPID=$(cat "$S/work/b.pid" 2>/dev/null); [ -n "$BPID" ] && BSTART=$(ps -o lstart= -p "$BPID")
sleep 5
kill -9 $CODEX && echo "$(now) kill -9 codex (pid $CODEX)"
{ wait $CODEX; } 2>/dev/null
CODEX=
ROLLOUT=$(ls "$S"/codex/sessions/*/*/*/rollout-*.jsonl)
echo "--- session file lines that hold the output, after the kill:"
"$PYTHON" -c 'import json,sys
for line in open(sys.argv[1]):
    r = json.loads(line); p = r.get("payload", {}); item = p.get("item", {})
    out = item.get("aggregated_output") or (json.dumps(p.get("output")) if "call_output" in str(p.get("type")) else "")
    if "DONE-A" in out:
        print(r.get("timestamp"), p.get("type"), item.get("type", ""), "status=%s exit_code=%s output=%s" % (
            item.get("status"), item.get("exit_code"), json.dumps(out[-200:])))' "$ROLLOUT"
echo "--- resume:"
( codex resume --last "Continue." > "$S/resume.log" 2>&1 ) &
wait $!
echo "$(now) script output that the model was sent after resume:"
"$PYTHON" -c 'import json,sys
for r in map(json.loads, open(sys.argv[1])):
    if r["resumed"]: print(json.dumps(r["outputs"]))' "$S/requests.jsonl"
echo "a.log lines now: $(wc -l < "$S/work/a.log" | tr -d ' ')"
echo "scratch folder: ./$(basename "$S")"
