# The settings of recheck-1580/macsleep.sh: step limit 3 s, adapter shell, inline workers, sqlite, look 2 s after the run ended.
N=$(cd "$(dirname "$0")/.." && pwd)
export PYTHONDONTWRITEBYTECODE=1 TZ=UTC
SYS="macOS $(sw_vers -productVersion) $(uname -m)"
one() { # version session program n
 local v=$1 s=$2 k=$3 n=$4 PY W pid born rc t0 t1 st alive end
 PY=$N/v1.60.0/bin/python; [ $v = 1.58.0 ] && PY=$N/v1.58.0/bin/python
 W=$N/mac/$v-$s-$k-$n; mkdir $W || return; mkdir $W/home; cd $W
 export HOME=$W/home DO_NOT_TRACK=1 PUPPETMASTER_PYPI_UPDATE_CHECK=0
 echo "{\"workers\":[{\"role\":\"explore\",\"adapter\":\"shell\",\"instruction\":\"step\",\"payload\":{\"command\":[\"$PY\",\"$N/scripts/step.py\",\"$W/pid\",\"$k\",\"$s\"],\"timeout_seconds\":3}}]}" > c.json
 t0=$(date +%Y-%m-%dT%H:%M:%SZ)
 $PY -m puppetmaster --state-dir $W/state --backend sqlite run "limit" --config c.json --worker-mode inline --disable-memory > out 2>&1; rc=$?
 t1=$(date +%Y-%m-%dT%H:%M:%SZ); sleep 2
 read pid born < pid
 st=$(ps -o ppid=,pgid=,lstart=,command= -p $pid)
 if [ -n "$st" ]; then
  alive="ALIVE (ppid pgid start command: $(echo $st))"
  case "$st" in *47*) kill -9 $pid; sleep 1; end="kill -9 by our script, then $(ps -p $pid >/dev/null && echo STILL-THERE || echo gone)";; *) end="pid now another command, not touched";; esac
 else alive="gone"; end="not by us"; fi
 echo "$SYS | $($PY -c 'import sys,importlib.metadata as m;print("Python",sys.version.split()[0],"| puppetmaster",m.version("puppetmaster-ai"))') | $s-session $k run $n | run $t0 .. $t1 exit $rc $(tail -1 out | grep -o '(timeout)') | child pid $pid started $born | after the limit: $alive | ended: $end | $($PY $N/scripts/state.py $W/state)"
}
for n in 1 2 3; do one 1.60.0 own sleep $n; one 1.60.0 own python $n; done
one 1.60.0 same sleep 1
one 1.58.0 own sleep 1
