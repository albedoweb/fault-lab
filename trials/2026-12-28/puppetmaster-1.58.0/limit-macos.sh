R=$1; L=$2; sw_vers -productVersion
cat > $R/macsleep/step.py <<'P'
import subprocess, sys, time
p = subprocess.Popen(['/bin/sleep', '47'] if sys.argv[2] == 'sleep' else [sys.executable, '-c', 'import time; time.sleep(47)'], start_new_session=True)
open(sys.argv[1], 'w').write(str(p.pid)); time.sleep(60)
P
for n in 1 2 3; do for v in 1.57.9 1.58.0; do for k in sleep python; do
 W=$R/macsleep/$v-$k-$n; mkdir -p $W/home; cd $W; PY=$L/v$v/bin/python; export HOME=$W/home DO_NOT_TRACK=1 PUPPETMASTER_PYPI_UPDATE_CHECK=0
 echo "{\"workers\":[{\"role\":\"explore\",\"adapter\":\"shell\",\"instruction\":\"step\",\"payload\":{\"command\":[\"$PY\",\"$R/macsleep/step.py\",\"$W/pid\",\"$k\"],\"timeout_seconds\":3}}]}" > c.json
 $PY -m puppetmaster --state-dir $W/state --backend sqlite run "limit" --config c.json --worker-mode inline --disable-memory > out 2>&1; rc=$?
 sleep 2; pid=$(cat pid); what=$(ps -o ppid=,command= -p $pid)
 echo "mac $v detached $k $n | exit $rc | $(tail -1 out | grep -o '(timeout)') | child ${what:-gone}"
done; done; done
