# Runs inside the container. Usage: bash trial.sh SECONDS   (writes to /out)
SECS=$1; O=/out
export HOME=/tmp/home GC_HOME=/tmp/home/.gc XDG_CONFIG_HOME=/tmp/home/.config TERM=xterm LANG=C.UTF-8 SHELL=/bin/sh TZ=UTC
export GC_DISABLE_USAGE_METRICS=1 BD_DISABLE_METRICS=1 DOLT_DISABLE_EVENT_FLUSH=true
mkdir -p $GC_HOME /tmp/w; cd /tmp/w
git config --global user.name tester; git config --global user.email tester@example.invalid
dolt config --global --add user.name tester; dolt config --global --add user.email tester@example.invalid
{ uname -srm; gc version; bd version; dolt version; tmux -V; jq --version; git --version; } > $O/versions.txt 2>&1
sh /h/probe.sh > $O/probe.txt 2>&1

# --- steps of the comment ---
gc init --template minimal --default-provider claude --skip-provider-readiness --no-start c > $O/init.log 2>&1 && cd c || { echo "gc init failed"; exit 1; }
echo 'start_command = "sleep infinity"' > agents/mayor/agent.toml   # no model
printf '\n[orders]\nskip = ["mol-dog-stale-db"]\n' >> city.toml
mkdir -p agents/worker formulas
echo 'date +%s >> "$GC_CITY/starts"; cd "$GC_CITY"; gc hook --claim --json; sleep 25; kill -KILL $$' > agent.sh
printf 'max_active_sessions = 1\nstart_command = "bash %s/agent.sh"\n' "$PWD" > agents/worker/agent.toml
printf 'formula = "one-step"\n[requires]\nformula_compiler = ">=2.0.0"\n[[steps]]\nid = "work"\ntitle = "Do the work"\n' > formulas/one-step.toml
gc supervisor run > supervisor.log 2>&1 &
sleep 5; gc start . > $O/start.log 2>&1; gc sling worker one-step --formula > $O/sling.log 2>&1; echo "sling exit $?" >> $O/sling.log
# --- end of the steps ---

cp city.toml agent.sh agents/worker/agent.toml $O/
end=$(($(date +%s) + SECS))
while [ $(date +%s) -lt $end ]; do
  t=$(date +%s); next=$((t + 5))
  gc bd list --all --limit 0 --json 2>>$O/snap.err | jq -c --argjson t $t '{t:$t, beads:[.[] | select(.issue_type=="session" or .title=="Do the work") | {id,title,status,issue_type,close_reason,m:((.metadata//{}) | {session_name,state,state_reason,sleep_reason,wake_attempts,churn_count,quarantined_until,last_woke_at})}]}' >> $O/snapshots.jsonl
  tmux -L c list-panes -a -F "$t|#{session_name}|dead=#{pane_dead}|pid=#{pane_pid}" >> $O/panes.txt 2>&1
  left=$((next - $(date +%s))); [ $left -gt 0 ] && sleep $left
done
cp supervisor.log starts $O/ 2>/dev/null
cp .gc/events.jsonl $O/ 2>/dev/null
gc bd list --all --limit 0 --json > $O/beads_end.json 2>>$O/snap.err
ls .gc > $O/gc_dir.txt
echo "trial done"
