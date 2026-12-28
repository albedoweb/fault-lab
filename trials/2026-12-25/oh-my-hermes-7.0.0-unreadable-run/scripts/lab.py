"""Shared parts of the store probes (test 6: damaged run record, test 7: locked kanban database).
Needs ROUND2 (the folder that holds the earlier labs, used by reference) and STORE_LAB (this lab). Nothing is written
outside STORE_LAB: every Hermes process runs under sandbox-exec (writes under the user's folder only inside the lab,
no reads of agent config or secrets, network to localhost only, no launchctl)."""
import json
import os
import resource
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, 'trials'))
sys.path.insert(0, os.path.join(REPO, 'fw'))
from procs import ProcSet  # noqa: E402

R2 = os.environ['ROUND2']
LAB = os.environ['STORE_LAB']
HERMES_SRC = os.path.join(R2, 'lab-a2', 'src', 'hermes-agent')
VENV = os.path.join(R2, 'lab-a2', 'hk', 'hermes', 'venv')
INSTALLS = os.path.join(LAB, 'installs')  # an APFS clone of that lab's runtime: Hermes writes a lock file into it
OMH_ROOT = os.path.join(R2, 'lab-auto', 'installs', 'oh-my-hermes', 'v7.0.0-on-hermes-v1.1.1')
BIN = os.path.join(LAB, 'bin')
PROFILE = os.path.join(LAB, 'sandbox.sb')
HERMES = os.path.join(BIN, 'hermes')  # the only way this lab starts Hermes


def setup():
    """Sandbox profile and the hermes wrapper; limits for this process and all its children."""
    os.makedirs(BIN, exist_ok=True)
    user = os.path.expanduser('~' + os.environ['LAB_USER'])
    deny_read = ''.join(' (subpath "%s/%s")' % (user, p) for p in
                        ('.hermes', '.claude', '.codex', '.secrets', 'Library/Keychains'))
    with open(PROFILE, 'w') as f:
        f.write('(version 1)\n(allow default)\n'
                '(deny file-write* (subpath "%s"))\n(allow file-write* (subpath "%s"))\n'
                '(deny file-read*%s)\n'
                '(deny network-outbound (remote ip "*:*"))\n(allow network-outbound (remote ip "localhost:*"))\n'
                '(deny process-exec (literal "/bin/launchctl") (literal "/usr/bin/osascript"))\n'
                '(allow process-exec (literal "/bin/ps") (with no-sandbox))\n' % (user, LAB, deny_read))
    # `hermes chat` asks launchctl about an installed gateway service before it starts one of its own. The sandbox
    # denies the real program, and Hermes then gives up ("service_manager_unavailable"), so this stand-in, first in
    # PATH, answers "no such service" to `print` and refuses everything else; `bootstrap` refused is Hermes's own path
    # to a plain child process.
    shim = os.path.join(BIN, 'launchctl')
    with open(shim, 'w') as f:
        f.write('#!/bin/sh\necho "$@" >> "%s/launchctl-calls.log"\ncase "$1" in print) exit 113 ;; list) exit 0 ;; '
                '*) exit 1 ;; esac\n' % LAB)
    os.chmod(shim, 0o755)
    with open(HERMES, 'w') as f:
        f.write('#!/bin/sh\nexec /usr/bin/sandbox-exec -f "%s" "%s/bin/hermes" "$@"\n' % (PROFILE, VENV))
    os.chmod(HERMES, 0o755)
    resource.setrlimit(resource.RLIMIT_FSIZE, (200 << 20, 200 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (600, 600))
    resource.setrlimit(resource.RLIMIT_NPROC, (3000, 3000))


def time_limit(seconds):
    def over(num, frame):
        raise SystemExit('run time limit (%d s) reached' % seconds)
    signal.signal(signal.SIGALRM, over)
    signal.signal(signal.SIGTERM, over)
    signal.alarm(seconds)


def hermes_jobs():
    """Labels of Hermes launchd jobs, read only (the harness itself is not sandboxed)."""
    out = subprocess.run(['/bin/launchctl', 'list'], capture_output=True, text=True, timeout=30).stdout
    return sorted(x.split()[-1] for x in out.splitlines() if 'hermes' in x.lower())


def new_run(name):
    d = os.path.join(LAB, 'runs', '%s-%s' % (name, time.strftime('%H%M%S', time.gmtime())))
    os.makedirs(os.path.join(d, 'ws'))
    return d


def save(run_dir, name, value):
    with open(os.path.join(run_dir, name), 'w') as f:
        f.write(value if isinstance(value, str) else json.dumps(value, indent=1, default=str))


def rows(path):
    try:
        with open(path) as f:
            return [json.loads(x) for x in f if x.endswith('\n') and x.strip()]
    except FileNotFoundError:
        return []


def finish_procs(ps, run_dir, notes):
    """Stop what this run started (recorded pid + start time) and report what still holds a file of the run folder."""
    ps.discover()
    left = ps.end_all(grace=10)
    if left:
        notes.append('recorded processes still alive: %s' % left)
    r = subprocess.run(['/usr/sbin/lsof', '-t', '+D', run_dir], capture_output=True, text=True, timeout=60)
    held = [x for x in r.stdout.split() if int(x) != os.getpid()]
    if held:
        notes.append('processes that still hold a file of the run folder (not signalled): %s' % held)
