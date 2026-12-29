# s344.sh PM LABEL : the steps of report 344
PM=$1; D=$(mktemp -d "$3/344-$2-XXXX"); mkdir $D/ws $D/home; git -C $D/ws init -q; cd $D/ws
export HOME=$D/home PUPPETMASTER_STATE_DIR=$D/state DO_NOT_TRACK=1 PUPPETMASTER_PYPI_UPDATE_CHECK=0
cat > $D/cfg.json <<X
{"workers":[{"role":"A","instruction":"a","adapter":"shell",
 "payload":{"command":["sh","-c","sleep 6; echo done > $D/A-result"],"timeout_seconds":20}}]}
X
$PM run toy --config $D/cfg.json > $D/run.log 2>&1 & RUN=$!; sleep 3
W=$(ps -A -o pid=,command= | grep -F $D/state | grep puppetmaster.worker_runtime | grep -v grep | awk '{print $1}')
kill -STOP $RUN $W; echo "344 $2 | $(date -u +%Y-%m-%dT%H:%M:%SZ) stopped run $RUN and worker $W | command: $(TZ=UTC ps -A -o pid=,lstart=,command= | grep -F $D/A-result | grep -v grep | head -1)"; sleep 40; before=$(cat $D/A-result 2>/dev/null); kill -CONT $RUN $W
wait $RUN; rc=$?; echo "344 $2 | worker found: ${W:-NO} | file before continue: ${before:-none} | exit $rc | $(tail -1 $D/run.log)"
echo "344 $2 | $(date -u +%Y-%m-%dT%H:%M:%SZ) after: run pid $RUN $(kill -0 $RUN 2>/dev/null && echo alive || echo ended), worker pid $W $(kill -0 $W 2>/dev/null && echo alive || echo ended), not ended by us (only STOP and CONT)"
