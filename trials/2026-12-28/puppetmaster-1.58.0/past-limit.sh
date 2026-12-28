# The same whole job on the Mac, released code. mac-job.sh PYTHON FOLDER
PY=$1; T=$2; export HOME=$T/home
sw_vers -productVersion; $PY --version
for n in 1 2 3; do W=$T/w$n; mkdir $W; cd $W
 echo "{\"workers\":[{\"role\":\"explore\",\"adapter\":\"shell\",\"instruction\":\"step\",\"payload\":{\"command\":[\"$PY\",\"$T/step.py\",\"$W/ticks\",\"own\"],\"timeout_seconds\":3}}]}" > c.json
 $PY -m puppetmaster --state-dir $W/state --backend sqlite run "limit" --config c.json --worker-mode inline --disable-memory > out 2>&1; rc=$?
 a=$(wc -l < ticks); sleep 2; b=$(wc -l < ticks); pid=$(cat ticks.pid)
 echo "mac released-own $n | run exit $rc | lines after the job ended $a, 2 s later $b | child $(kill -0 $pid 2>/dev/null && echo alive || echo gone)"
done
tail -2 $T/w1/out
