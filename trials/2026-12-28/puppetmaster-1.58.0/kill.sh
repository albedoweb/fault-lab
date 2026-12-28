# #332 on Linux: a worker process is killed (kill -9) while its shell command works. Is the command ended?
PY=/opt/puppetmaster/bin/python3
cat > /tmp/step.py <<'P'
import os, sys, time
open(sys.argv[1], 'w').write(f"{os.getpid()} {os.getppid()}")
time.sleep(90)
P
for n in 1 2 3; do W=/tmp/k$n; mkdir $W; cd $W
 echo "{\"workers\":[{\"role\":\"explore\",\"adapter\":\"shell\",\"instruction\":\"step\",\"payload\":{\"command\":[\"$PY\",\"/tmp/step.py\",\"$W/pids\"],\"timeout_seconds\":60}}]}" > c.json
 $PY -m puppetmaster --state-dir $W/state --backend sqlite run "kill" --config c.json --worker-mode subprocess --disable-memory > out 2>&1 & run=$!
 $PY - $W $run <<'P'
import os, signal, sys, time
w, run = sys.argv[1], int(sys.argv[2])
f = w + '/pids'
while not (os.path.exists(f) and len(open(f).read().split()) == 2): time.sleep(0.02)
cmd, worker = map(int, open(f).read().split())
def state(p):
    try: return open(f'/proc/{p}/stat').read().rsplit(')', 1)[1].split()[0]
    except FileNotFoundError: return 'gone'
line = open(f'/proc/{worker}/cmdline').read().replace('\0', ' ')
assert worker != run and state(run) not in ('gone', 'Z'), (worker, run)
print('killed worker:', line[:110]); time.sleep(1)
t = time.monotonic(); os.kill(worker, signal.SIGKILL)
while state(cmd) not in ('gone', 'Z') and time.monotonic() - t < 45: time.sleep(0.02)
print(f"  command {state(cmd)} after {time.monotonic()-t:.2f} s")
P
 kill -9 $run $(cut -d' ' -f1 pids) 2>/dev/null; wait $run 2>/dev/null; pkill -9 -f puppetmaster
done
