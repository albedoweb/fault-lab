PY=/opt/puppetmaster/bin/python3; $PY -c 'import importlib.metadata as m,sys;print("puppetmaster",m.version("puppetmaster-ai"),"python",sys.version.split()[0])'
command -v codex; head -20 $(command -v codex); echo "== setup --verify-first-run"
timeout 120 puppetmaster setup --verify-first-run codex/gpt-5 > /tmp/o 2>&1; echo "exit $?"; echo "traceback: $(grep -c Traceback /tmp/o)  CalledProcessError: $(grep -c CalledProcessError /tmp/o)"; tail -12 /tmp/o
