#!/usr/bin/env python3
"""One run of one case on Gas City.  Usage: FL_GC_LAB=<lab dir> run.py CASE

The lab directory holds bin/ (gc, bd, dolt, tmux, flock) and gets one folder per run under r/.
Nothing outside that folder is used: own HOME, GC_HOME, supervisor port, tmux socket and server directory, and a PATH
with the lab's tools and the base system only.
"""
import json
import os
import signal
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cases import CASES  # noqa: E402
from cases2 import CASES2  # noqa: E402
import verdict2  # noqa: E402
CASES.update(CASES2)
import verdict  # noqa: E402

LAB = os.path.abspath(os.environ["FL_GC_LAB"])
PORT = 18372
HARD_S = 540


def proc_start(pid):
    return subprocess.run(["/bin/ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()


class Run:
    def __init__(self, case):
        self.case, self.cfg = case, CASES[case]
        n = 1
        while os.path.exists(os.path.join(LAB, "r", "%s%d" % (case, n))):
            n += 1
        self.id = "%s%d" % (case, n)
        self.dir = os.path.join(LAB, "r", self.id)
        self.city = os.path.join(self.dir, "c")
        self.sock = "flgc-" + self.id
        self.pids = {}  # pid -> (start time, what): everything this run started that we saw
        self.sup = None
        self.extra = []  # other supervisors this run started
        self.stopped = []  # (pid, start time): process group leaders under SIGSTOP
        self.t0 = time.time()
        for d in ("h/.gc", "h/.dolt", "t", "x", "tmp", "shim", "c"):
            os.makedirs(os.path.join(self.dir, d), exist_ok=True)
        os.chmod(os.path.join(self.dir, "x"), 0o700)
        os.chmod(os.path.join(self.dir, "t"), 0o700)
        h = os.path.join(self.dir, "h")
        self.env = {
            "HOME": h, "GC_HOME": h + "/.gc", "XDG_RUNTIME_DIR": self.dir + "/x", "TMUX_TMPDIR": self.dir + "/t",
            "TMPDIR": self.dir + "/tmp", "PATH": "%s/bin:%s/shim:/usr/bin:/bin:/usr/sbin:/sbin" % (LAB, self.dir),
            "GIT_CONFIG_GLOBAL": h + "/.gitconfig", "GIT_CONFIG_NOSYSTEM": "1", "SHELL": "/bin/sh",
            "LANG": "en_US.UTF-8", "USER": "lab", "LOGNAME": "lab", "DO_NOT_TRACK": "1",
            "GC_DISABLE_USAGE_METRICS": "1", "GC_SUPERVISOR_DASHBOARD": "0",
        }

    def put(self, name, text, mode=None):
        p = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
        if mode:
            os.chmod(p, mode)
        return p

    def actor(self, what, **kw):
        rec = {"t": round(time.time(), 2), "what": what, **kw}
        with open(os.path.join(self.dir, "actors.jsonl"), "a") as f:
            f.write(json.dumps(rec) + "\n")
        print("%6.1f %s %s" % (time.time() - self.t0, what, json.dumps(kw)[:300]), flush=True)

    def sh(self, *args, timeout=120, cwd=None, log=True):
        try:
            p = subprocess.run(list(args), env=self.env, cwd=cwd or self.city, capture_output=True, text=True,
                               timeout=timeout, stdin=subprocess.DEVNULL)
            rc, out, err = p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired:
            rc, out, err = 124, "", "timeout %ss" % timeout
        if log:
            with open(os.path.join(self.dir, "commands.log"), "a") as f:
                f.write("\n$ %s  -> %s (%.1f)\n%s%s" % (" ".join(args), rc, time.time() - self.t0, out, err))
        return rc, out, err

    def ledger(self):
        try:
            with open(os.path.join(self.dir, "ledger.jsonl")) as f:
                return [json.loads(x) for x in f if x.endswith("\n")]
        except FileNotFoundError:
            return []

    def note(self, pid, what, started=None):
        started = started or proc_start(pid)
        if pid and started:
            self.pids.setdefault(int(pid), (started, what))

    def alive(self, pid, started):
        now = proc_start(pid)
        if not now or now != started:
            return False
        st = subprocess.run(["/bin/ps", "-o", "state=", "-p", str(pid)], capture_output=True, text=True).stdout
        return not st.strip().startswith("Z")

    def kill(self, pid, sig, why):
        """Only a pid recorded by this run, and only while its start time is the recorded one."""
        started, what = self.pids[pid]
        if self.alive(pid, started):
            self.actor("kill", pid=pid, of=what, signal=int(sig), why=why)
            os.kill(pid, sig)
            return True
        return False

    def dolt_pid(self):
        """The `dolt sql-server` of this city (bd starts it through its own proxy; named by its config path)."""
        q = subprocess.run(["/usr/bin/pgrep", "-f", "dolt sql-server --config %s/" % self.city],
                           capture_output=True, text=True).stdout.split()
        return int(q[0]) if q else 0

    def sample(self):
        """Record the pids of this run: its own tmux server, what runs under its folder, and what the ledger names."""
        rc, out, _ = self.sh("tmux", "-L", self.sock, "list-panes", "-a", "-F", "#{pid}|#{pane_pid}|#{session_name}",
                             log=False, cwd=self.dir, timeout=10)
        panes = []
        for line in out.splitlines() if rc == 0 else []:
            f = line.split("|", 2)
            if len(f) == 3 and f[0].isdigit() and f[1].isdigit():
                self.note(int(f[0]), "tmux server")
                self.note(int(f[1]), "pane " + f[2])
                panes.append(f[2])
        pid = self.dolt_pid()
        if pid:
            self.note(pid, "dolt sql-server")
        for p in subprocess.run(["/usr/bin/pgrep", "-f", "db-proxy-child --root %s/" % self.city],
                                capture_output=True, text=True).stdout.split():
            self.note(int(p), "bd db-proxy")
        for r in self.ledger():
            if r["event"] == "worker_start":
                self.note(r["pid"], "worker", r["started"])
            if r["event"] == "child":
                self.note(r["child"], "child " + r["tag"], r["started"])
        return panes

    # --- set-up ---------------------------------------------------------------------------------------------------

    def setup(self):
        c = self.cfg
        self.put("fault.json", json.dumps(c["fault"]))
        self.put("h/.gitconfig", "[user]\n\tname = lab\n\temail = lab@example.invalid\n[init]\n\tdefaultBranch = main\n")
        self.put("h/.dolt/config_global.json",
                 json.dumps({"user.name": "lab", "user.email": "lab@example.invalid", "metrics.disabled": "true"}))
        self.put("h/.gc/supervisor.toml", '[supervisor]\nport = %d\nbind = "127.0.0.1"\n' % PORT)
        if c.get("dolt_wrapper"):
            self.put("shim/dolt", "#!/bin/sh\nif [ -e '%s/dolt_down' ]; then case \"$*\" in *sql-server*) echo 'lab: dolt unavailable' >&2; "
                     "echo \"$*\" >> '%s/dolt_refused'; exit 1;; esac; fi\nexec '%s/bin/dolt' \"$@\"\n" % (self.dir, self.dir, LAB), 0o755)
            self.env["PATH"] = "%s/shim:%s/bin:/usr/bin:/bin:/usr/sbin:/sbin" % (self.dir, LAB)
        self.put("shim/launchctl", "#!/bin/sh\necho \"$@\" >> '%s/launchctl.calls'\nexit 1\n" % self.dir, 0o755)
        start = "/usr/bin/python3 %s %s" % (os.path.join(HERE, "worker.py"), self.dir)
        if c.get("under_shell"):  # the worker is a child of the terminal's program, not that program itself
            start = "/bin/sh %s" % self.put("shim/pane.sh", "#!/bin/sh\n%s\nexit $?\n" % start, 0o755)
        toml = ('[workspace]\nname = "fl%s"\n\n[session]\nsocket = "%s"\n\n[[agent]]\nname = "worker"\n'
                'start_command = %s\nprocess_names = ["Python", "python3"]\nmax_active_sessions = 2\n%s'
                % (self.id, self.sock, json.dumps(start), c.get("agent_toml", "")))
        toml_path = self.put("city.toml", toml)
        rc, out, err = self.sh("gc", "init", "--file", toml_path, "--skip-provider-readiness", "--no-start", self.city,
                               cwd=self.dir, timeout=240)
        self.actor("init", rc=rc)
        if rc:
            raise RuntimeError("gc init failed: " + (out + err)[-1500:])
        self.put("c/formulas/flg.toml", c["formula"])
        for name, text in c.get("city_files", {}).items():
            self.put("c/" + name, text, 0o755)
        # register installs a launchd service for a real HOME; with ours it records the city and then refuses
        rc, out, err = self.sh("gc", "register", self.city, timeout=120)
        self.actor("register", rc=rc, err=err[-200:])

    def start_supervisor(self):
        log = open(os.path.join(self.dir, "supervisor.out"), "a")
        self.sup = subprocess.Popen(["gc", "supervisor", "run"], env=self.env, cwd=self.dir, stdout=log,
                                    stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
        time.sleep(0.3)
        self.note(self.sup.pid, "supervisor")
        self.actor("supervisor_started", pid=self.sup.pid)

    def stop_group(self, pid, group=True):
        """SIGSTOP of a recorded process, or of the group it leads; cont_all() is always run, also from cleanup()."""
        started, what = self.pids[pid]
        if not self.alive(pid, started) or (group and os.getpgid(pid) != pid):
            self.actor("not_stopped", pid=pid, of=what)
            return False
        members = [int(x) for x in subprocess.run(["/usr/bin/pgrep", "-g", str(pid)], capture_output=True,
                                                  text=True).stdout.split()] if group else [pid]
        self.stopped.append((pid, started, group))
        (os.killpg if group else os.kill)(pid, signal.SIGSTOP)
        time.sleep(0.5)
        self.actor("sigstop", pid=pid, of=what, members=members, state=self.state(pid))
        return True

    def state(self, pid):
        return subprocess.run(["/bin/ps", "-o", "state=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()

    def cont_group(self, pid):
        for p, started, group in list(self.stopped):
            if p == pid:
                if proc_start(p) == started:
                    before = self.state(p)
                    (os.killpg if group else os.kill)(p, signal.SIGCONT)
                    self.actor("sigcont", pid=p, state_before=before)
                else:
                    self.actor("gone_while_stopped", pid=p)
                self.stopped.remove((p, started, group))

    def cont_all(self):
        for p, _, _ in list(self.stopped):
            self.cont_group(p)

    def sling(self):
        if self.cfg.get("refuse_formulas"):
            for name in ("flg", "flg2"):
                rc, out, err = self.sh("gc", "sling", "worker", name, "--formula", timeout=90)
                self.actor("sling_try", formula=name, rc=rc, said=(out + err)[-600:])
            return
        end = time.time() + 180
        while time.time() < end:
            rc, out, err = self.sh("gc", "sling", "worker", "flg", "--formula", timeout=90)
            if rc == 0:
                self.actor("sling", rc=rc, out=out[-200:])
                return
            time.sleep(5)
        raise RuntimeError("gc sling never succeeded: " + (out + err)[-1500:])

    def beads(self):
        rc, out, _ = self.sh("gc", "bd", "list", "--all", "--limit", "0", "--include-infra", "--json", log=False,
                             timeout=60)
        i = out.find("[")
        if rc or i < 0:
            return None
        try:
            return json.JSONDecoder().raw_decode(out[i:])[0]
        except ValueError:
            return None

    # --- the run --------------------------------------------------------------------------------------------------

    def drive(self):
        c, done_at, last_beads = self.cfg, {}, 0
        root_closed_at = None
        deadline = time.time() + c.get("deadline", 300)
        hard = c.get("hard", HARD_S)
        settle = c.get("settle", 20)
        while time.time() < min(deadline, self.t0 + hard):
            time.sleep(1)
            self.sample()
            led = self.ledger()
            if any(r["event"] == "refused" for r in led):
                self.actor("too_many_starts")
                break
            if c.get("stop_at") and sum(1 for r in led if r["event"] == "node_start" and r["node"] == "B") >= c["stop_at"]:
                self.actor("hard_stop_starts", n=c["stop_at"])
                break
            if c.get("drive"):
                c["drive"](self, led, done_at)
            if time.time() - last_beads > 10:
                last_beads = time.time()
                b = self.beads()
                if b is not None:
                    self.put("beads.json", json.dumps(b, indent=1))
                    roots = [x for x in b if (x.get("metadata") or {}).get("gc.formula_contract")
                             and not (x.get("metadata") or {}).get("gc.root_bead_id")]
                    if roots and all(x.get("status") == "closed" for x in roots) and not root_closed_at:
                        root_closed_at = time.time()
                        self.actor("workflow_closed", outcome=[x["metadata"].get("gc.outcome") for x in roots])
            if root_closed_at and time.time() - root_closed_at > settle:
                break
        else:
            self.actor("deadline")

    def stop(self):
        self.sample()
        b = self.beads()
        if b is not None:
            self.put("beads.json", json.dumps(b, indent=1))
        kids = [(p, s) for p, (s, w) in self.pids.items() if w.startswith("child")]
        self.put("children_at_end.json", json.dumps([{"pid": p, "alive": self.alive(p, s),
                                                      "what": self.pids[p][1]} for p, s in kids]))
        rc, out, err = self.sh("gc", "stop", self.city, timeout=120)
        self.actor("gc_stop", rc=rc)
        time.sleep(2)
        self.sample()
        rc, out, err = self.sh("gc", "supervisor", "stop", "--wait", cwd=self.dir, timeout=90)
        self.actor("gc_supervisor_stop", rc=rc)
        time.sleep(3)
        left = {p: w for p, (s, w) in self.pids.items() if self.alive(p, s)}
        self.actor("left_after_documented_stop", left=left)
        self.put("left_after_stop.json", json.dumps(left))

    def cleanup(self):
        try:
            self.cont_all()
            for x in self.extra:
                if x.poll() is None:
                    x.terminate()
                    try:
                        x.wait(20)
                    except subprocess.TimeoutExpired:
                        x.kill()
                        x.wait(5)
            try:
                self.sample()
            except Exception as e:  # a failed look must never stop the killing below
                self.actor("sample_failed", error=repr(e))
            if self.sup and self.sup.poll() is None:
                self.sup.terminate()
                try:
                    self.sup.wait(20)
                except subprocess.TimeoutExpired:
                    self.sup.kill()
            self.sh("tmux", "-L", self.sock, "kill-server", cwd=self.dir, timeout=20)
            for sig in (signal.SIGTERM, signal.SIGKILL):
                for p in list(self.pids):
                    if self.sup and p == self.sup.pid:
                        continue
                    self.kill(p, sig, "cleanup")
                time.sleep(3)
            # what is still running under this run's own folder (processes we never saw a pid of)
            q = subprocess.run(["/usr/bin/pgrep", "-f", self.dir + "/"], capture_output=True, text=True).stdout.split()
            for p in [int(x) for x in q if int(x) != os.getpid()]:
                cmd = subprocess.run(["/bin/ps", "-o", "command=", "-p", str(p)], capture_output=True, text=True).stdout
                self.actor("unrecorded_process", pid=p, command=cmd.strip()[:300])
                self.note(p, "unrecorded")
                if p in self.pids:
                    self.kill(p, signal.SIGKILL, "cleanup unrecorded")
            if self.sup:
                self.sup.poll()
        finally:
            self.put("pids.json", json.dumps({str(p): {"started": s, "what": w} for p, (s, w) in self.pids.items()}))


def main():
    r = Run(sys.argv[1])

    def stop_signal(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop_signal)
    signal.signal(signal.SIGALRM, stop_signal)
    signal.alarm(r.cfg.get("hard", HARD_S) + 200)
    print("run", r.id, r.dir, flush=True)
    error = None
    try:
        r.setup()
        r.start_supervisor()
        r.sling()
        if not r.cfg.get("refuse_formulas"):
            r.drive()
        r.stop()
    except (Exception, KeyboardInterrupt) as e:
        error = "%s: %s" % (type(e).__name__, e)
        r.actor("error", error=error[-1500:], trace=traceback.format_exc()[-1500:])
    finally:
        r.cleanup()
    r.put("launchctl.seen", str(os.path.exists(os.path.join(r.dir, "launchctl.calls"))))
    v = (verdict2 if r.case in CASES2 else verdict).judge(r.dir, r.case, error)
    r.put("verdict.json", json.dumps(v, indent=1))
    print(json.dumps(v))


if __name__ == "__main__":
    main()
