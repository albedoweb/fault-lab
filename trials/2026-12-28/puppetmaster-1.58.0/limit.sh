PY=/opt/puppetmaster/bin/python3; $PY -c 'import importlib.metadata as m,sys;print("puppetmaster",m.version("puppetmaster-ai"),"python",sys.version.split()[0])'
cat > /tmp/step.py <<'P'
import subprocess, sys, time
f, kind, prog = sys.argv[1:]
code = "import time\nfor i in range(200):\n open(%r,'a').write('x\\n'); time.sleep(0.2)" % f
p = subprocess.Popen([sys.executable, '-c', code] if prog == 'python' else ['/bin/sleep', '60'], start_new_session=kind == 'own')
open(f + '.pid', 'w').write(str(p.pid)); time.sleep(60)
P
for n in 1 2 3; do for kind in own same; do for prog in python sleep; do
 W=/tmp/w-$kind-$prog-$n; mkdir $W; cd $W; touch ticks
 echo "{\"workers\":[{\"role\":\"explore\",\"adapter\":\"shell\",\"instruction\":\"step\",\"payload\":{\"command\":[\"$PY\",\"/tmp/step.py\",\"$W/ticks\",\"$kind\",\"$prog\"],\"timeout_seconds\":3}}]}" > c.json
 timeout 60 $PY -m puppetmaster --state-dir $W/state --backend sqlite run "limit" --config c.json --worker-mode inline --disable-memory > out 2>&1; rc=$?
 a=$(wc -l < ticks); sleep 2; b=$(wc -l < ticks); pid=$(cat ticks.pid); st=$(ps -o stat= -p $pid)
 echo "343 $kind $prog $n | run exit $rc | lines after the job $a, 2 s later $b | child ${st:-gone} | $(tail -1 out | grep -o '(timeout)')"
 kill -9 $pid 2>/dev/null
done; done; done
