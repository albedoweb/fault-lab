# The commands of report #331; /tmp/pm-retry is the run folder D. Env: D PY. Started by run.py only.
cd "${D:?}" || exit 9
cat > retry.json <<JSON
{"workers": [{"role": "B", "instruction": "always fails", "adapter": "shell", "on_fail": "retry(2)",
  "payload": {"command": ["sh", "-c", "echo start >> $D/starts.txt; exit 1"]}}]}
JSON
"${PY:?}" -m puppetmaster --state-dir "$D/state" run --config retry.json "retry repro"
echo "exit of run: $?"
echo "starts: $(wc -l < starts.txt | tr -d ' ')"
