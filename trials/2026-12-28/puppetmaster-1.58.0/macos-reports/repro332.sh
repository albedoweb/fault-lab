# The commands of report #332; /tmp/pm-orphan is the run folder D. Env: D PY. Started by run.py only.
# Differences: the worker is killed only if it is the worker of this folder; the final "kill cmd.pid" is left to run.py (pid and start time).
cd "${D:?}" || exit 9
cat > orphan.json <<JSON
{"workers": [{"role": "B", "instruction": "long command", "adapter": "shell",
  "payload": {"command": ["sh", "-c",
    "echo \$\$ > $D/cmd.pid; echo \$PPID > $D/worker.pid; exec sleep 600"]}}]}
JSON
"${PY:?}" -m puppetmaster --state-dir "$D/state" run --config orphan.json "orphan repro" > run.log 2>&1 &
RUN=$!
sleep 3
C=$(cat cmd.pid) W=$(cat worker.pid)
cstart=$(ps -o lstart= -p "$C")
case "$(ps -o command= -p "$W")" in
  *puppetmaster.worker_runtime*"$D/"*) kill -9 "$W"; echo "worker killed: yes" ;;
  *) echo "worker killed: NO"; exit 9 ;;
esac
sleep 35
if [ -n "$cstart" ] && [ "$(ps -o lstart= -p "$C")" = "$cstart" ]; then echo "command at 38 s: alive"; else echo "command at 38 s: gone"; fi
ps -o pid,ppid,etime,command -p "$C"
if kill -0 "$RUN" 2>/dev/null; then echo "run still going at 38 s"; else wait "$RUN"; echo "exit of run: $?"; fi
cat run.log | tail -3
"$PY" -m puppetmaster --state-dir "$D/state" jobs | tee jobs.txt
J=$(grep -o 'job_[A-Za-z0-9]*' jobs.txt | head -1)
"$PY" -m puppetmaster --state-dir "$D/state" status "$J" > status.json
echo "--- recover"; "$PY" -m puppetmaster --state-dir "$D/state" recover "$J" | head -5
sleep 2
if [ -n "$cstart" ] && [ "$(ps -o lstart= -p "$C")" = "$cstart" ]; then echo "command after recover: alive"; else echo "command after recover: gone"; fi
