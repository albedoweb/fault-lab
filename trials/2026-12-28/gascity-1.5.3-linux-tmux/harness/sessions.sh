# Second sampler, started with docker exec into the running trial: session records need --include-infra.
export HOME=/tmp/home GC_HOME=/tmp/home/.gc XDG_CONFIG_HOME=/tmp/home/.config BD_DISABLE_METRICS=1 GC_DISABLE_USAGE_METRICS=1 TZ=UTC
cd /tmp/w/c || exit 1
while :; do
  t=$(date +%s); next=$((t + 5))
  timeout 20 gc bd list --all --limit 0 --include-infra --json 2>/dev/null | jq -c --argjson t $t '{t:$t, beads:[.[] | select(.issue_type=="session") | {id,title,status,issue_type,close_reason,m:((.metadata//{}) | {session_name,state,state_reason,sleep_reason,wake_attempts,churn_count,quarantined_until,last_woke_at})}]}' >> /out/sessions.jsonl
  left=$((next - $(date +%s))); [ $left -gt 0 ] && sleep $left
done
