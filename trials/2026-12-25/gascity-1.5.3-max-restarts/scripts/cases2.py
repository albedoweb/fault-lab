"""The second batch of cases: the distributed-system tests. Faults, pass rules and predictions: PLAN2.md."""
import json
import os
import signal
import subprocess
import time

from cases import CHECK, HEAD, case, checked, formula, started

PAUSE_S = 600  # over 90 s of silence plus the 5-minute drain limit, and over bd's 5-minute lease
AGE_S = 22  # a session counts as started about 17 s after launch


def bnode(led, attempt=1):
    for r in led:
        if r["event"] == "node_start" and r["node"] == "B" and r["attempt"] == attempt:
            return r
    return None


def due(run, led, state):
    """The first worker of B, once it is old enough to count as started; only once per run."""
    b = bnode(led)
    if "done" in state or not b:
        return None
    born = min(r["t"] for r in led if r["event"] == "worker_start" and r["pid"] == b["pid"])
    if time.time() - born < AGE_S:
        return None
    state["done"] = True
    run.note(b["pid"], "worker", b["me"])
    return b


def log(run, name, text):
    run.put(name, text if isinstance(text, str) else json.dumps(text, indent=1))


# 1 --------------------------------------------------------------------------------------------------------------------

def release(run, led, state):
    """An operator's release of the step while its worker is alive: the write the system's own release pass makes."""
    b = due(run, led, state)
    if not b:
        return
    run.sh("gc", "bd", "show", b["bead"], "--json")
    args = ["gc", "bd", "update", b["bead"], "--assignee", "", "--status", "open"]
    rc, out, err = run.sh(*args, timeout=60)
    run.actor("release_without_force", bead=b["bead"], rc=rc, said=(out + err)[-400:])
    if rc:  # the store refuses to take a held step from its holder; its own message offers --force
        rc, out, err = run.sh(*args, "--force", timeout=60)
    run.actor("released_by_operator", bead=b["bead"], rc=rc, old_pid=b["pid"], old_alive=run.alive(b["pid"], b["me"]),
              said=(out + err)[-300:])


def tmux_kill(run, led, state):
    """SIGKILL of this run's tmux server: every session is gone, a worker that ignores SIGHUP and SIGTERM stays."""
    b = due(run, led, state)
    if not b:
        return
    run.sample()
    servers = [p for p, (s, w) in run.pids.items() if w == "tmux server" and run.alive(p, s)]
    for p in servers:
        run.kill(p, signal.SIGKILL, "fault: tmux server killed")
    time.sleep(1)
    run.actor("tmux_killed", servers=servers, old_pid=b["pid"], old_alive=run.alive(b["pid"], b["me"]))


# 2 --------------------------------------------------------------------------------------------------------------------

def race_targets(run, led, state):
    if "made" in state:
        return
    state["made"] = True
    ids = []
    for i in range(5):
        rc, out, err = run.sh("gc", "bd", "create", "race R%d" % (i + 1), "--json", timeout=60)
        a = out.find("{")
        ids.append(json.JSONDecoder().raw_decode(out[a:])[0]["id"])
    run.put("race.tmp", json.dumps(ids))
    os.replace(os.path.join(run.dir, "race.tmp"), os.path.join(run.dir, "race.json"))
    run.actor("race_targets", ids=ids)


def second_supervisor(run, label, other_home):
    """`gc supervisor run` while another one works: with the same GC_HOME, or with its own one that knows the city."""
    env = dict(run.env)
    if other_home:
        env.update(GC_HOME=run.dir + "/h2/.gc", XDG_RUNTIME_DIR=run.dir + "/x2")
        os.makedirs(run.dir + "/x2", mode=0o700, exist_ok=True)
        run.put("h2/.gc/supervisor.toml", '[supervisor]\nport = 18373\nbind = "127.0.0.1"\n')
        p = subprocess.run(["gc", "register", run.city], env=env, cwd=run.dir, capture_output=True, text=True,
                           timeout=120, stdin=subprocess.DEVNULL)
        run.actor("register_in_second_home", rc=p.returncode, said=(p.stdout + p.stderr)[-500:])
    out = os.path.join(run.dir, "second-%s.out" % label)
    with open(out, "a") as f:
        p = subprocess.Popen(["gc", "supervisor", "run"], env=env, cwd=run.dir, stdout=f, stderr=f,
                             stdin=subprocess.DEVNULL, start_new_session=True)
    run.extra.append(p)
    time.sleep(0.3)
    run.note(p.pid, "second supervisor " + label)
    end = time.time() + 40
    while time.time() < end and p.poll() is None:
        time.sleep(1)
        run.sample()
    text = open(out).read()
    run.actor("second_supervisor", label=label, other_home=other_home, pid=p.pid, exit=p.poll(),
              first_alive=run.sup.poll() is None,
              refusals=[l[-250:] for l in text.splitlines() if "already running" in l][:4])


def second_plain(run, led, state):
    b = bnode(led)
    if "done" in state or not b:
        return
    state["done"] = True
    second_supervisor(run, "samehome", False)
    second_supervisor(run, "otherhome", True)


def second_after_kill(run, led, state):
    b = due(run, led, state)
    if not b:
        return
    locks = [run.dir + "/x/gc/supervisor.lock", run.city + "/.gc/controller.lock"]
    run.kill(run.sup.pid, signal.SIGKILL, "fault: first supervisor killed")
    run.sup.wait(10)
    run.actor("locks_after_kill", present={p[len(run.dir):]: os.path.exists(p) for p in locks})
    time.sleep(3)
    run.start_supervisor()
    time.sleep(30)
    second_supervisor(run, "samehome", False)
    second_supervisor(run, "otherhome", True)


# 3 --------------------------------------------------------------------------------------------------------------------

def pause(run, led, state, both=False, stop=True):
    b = due(run, led, state)
    if not b:
        return
    try:
        if both and stop:
            run.stop_group(run.sup.pid)
        if stop:
            run.stop_group(b["pid"], group=False)
        began = time.time()
        run.actor("pause_began", seconds=PAUSE_S, stop=stop)
        time.sleep(PAUSE_S if stop else 1)
        run.actor("pause_ending", worker_state=run.state(b["pid"]), sup_state=run.state(run.sup.pid),
                  worker_wrote=sum(1 for r in run.ledger() if r["pid"] == b["pid"] and r["t"] > began),
                  b_attempts=sum(1 for r in run.ledger() if r["event"] == "node_start" and r["node"] == "B"))
        if both and stop:
            run.cont_group(run.sup.pid)
            time.sleep(35)  # one full patrol with the worker still unable to act: the worst order for it
        run.cont_group(b["pid"])
    finally:
        run.cont_all()


def pause_worker(run, led, state):
    pause(run, led, state)


def pause_both(run, led, state):
    pause(run, led, state, both=True)


def pause_none(run, led, state):
    pause(run, led, state, stop=False)


# 7 --------------------------------------------------------------------------------------------------------------------

def window(run, name, kind, seconds):
    """The store is unavailable (the server stopped and every start refused) or hangs (SIGSTOP) for `seconds`."""
    flag = os.path.join(run.dir, "dolt_down")
    pid = run.dolt_pid()
    if pid:
        run.note(pid, "dolt sql-server")
    run.actor("window_open", name=name, kind=kind, seconds=seconds, server=pid)
    t0 = time.time()
    try:
        if kind == "down":
            open(flag, "w").close()
            if pid:
                run.kill(pid, signal.SIGTERM, "fault: store unavailable")
        elif kind == "hang" and pid:
            run.stop_group(pid, group=False)
        open(os.path.join(run.dir, name + "_window"), "w").close()
        while time.time() < t0 + seconds:
            t = time.time()
            rc, out, err = run.sh("gc", "bd", "list", "--limit", "1", timeout=min(8, max(1, t0 + seconds - t)))
            run.actor("probe", window=name, rc=rc, dur=round(time.time() - t, 1), server=run.dolt_pid(),
                      said=(out + err)[-160:] if rc else "")
            time.sleep(max(0, min(5, t0 + seconds - time.time())))
    finally:
        if os.path.exists(flag):
            os.remove(flag)
        run.cont_all()
        run.actor("window_closed", name=name, lasted=round(time.time() - t0, 1))


def outage(kind, seconds):
    def drive(run, led, state):
        for name, ready in (("claim", "ready_claim"), ("done", "ready_done")):
            if name not in state and os.path.exists(os.path.join(run.dir, ready)):
                state[name] = True
                window(run, name, kind, seconds)
                return
    return drive


# 6 --------------------------------------------------------------------------------------------------------------------

def watch_helper(run, led, state):
    for r in led:
        if r["event"] == "child" and "gone" not in state and not run.alive(r["child"], r["started"]):
            state["gone"] = True
            run.actor("helper_gone", after_s=round(time.time() - r["t"], 1))


# ----------------------------------------------------------------------------------------------------------------------

def retry_formula(attempts=3):
    return formula().replace('needs = ["a"]\n', 'needs = ["a"]\n\n[steps.retry]\nmax_attempts = %d\n' % attempts, 1)


def check3(fault=None, **kw):
    c = checked(fault=fault, **kw)
    c["formula"] = c["formula"].replace("max_attempts = 2", "max_attempts = 3")
    return c


def unbounded():
    c = checked()
    c["formula"] = c["formula"].replace("max_attempts = 2\n", "")
    c["city_files"]["formulas/flg2.toml"] = (formula().replace('formula = "flg"', 'formula = "flg2"')
                                             .replace('needs = ["a"]\n', 'needs = ["a"]\n\n[steps.retry]\n', 1))
    c["refuse_formulas"] = True
    return c


TWO = 'min_active_sessions = 2\n'
P = {"B": 60}
S2 = {"B": 90, "C": 90, "D": 30}

CASES2 = {
    "late_ctl": case(seconds={"B": 40}),
    "late": case({"kind": "release"}, drive=release, deadline=420, hard=600),
    "tmux": case({"kind": "tmux_kill"}, drive=tmux_kill, deadline=480, hard=700),
    "tmux_plain": case({"kind": "tmux_plain"}, drive=tmux_kill, deadline=480, hard=700),
    "tmux_two": case({"kind": "tmux_kill"}, seconds={"C": 60}, drive=tmux_kill, deadline=480, hard=700),
    "tmux_two_plain": case({"kind": "tmux_plain"}, seconds={"C": 60}, drive=tmux_kill, deadline=480, hard=700),
    "race_ctl": case(agent_toml=TWO),
    "race": case({"kind": "race"}, agent_toml=TWO, drive=race_targets, deadline=420, hard=600),
    "second_ctl": case(seconds=S2, deadline=420, hard=600),
    "second": case(seconds=S2, drive=second_plain, deadline=420, hard=600),
    "second_kill": case(seconds={"B": 150, "C": 150, "D": 30}, drive=second_after_kill, deadline=600, hard=800),
    "pause_ctl": case(seconds=P, drive=pause_none, deadline=400, hard=600, under_shell=True),
    "pause_w": case(seconds=P, drive=pause_worker, deadline=1000, hard=1200, under_shell=True),
    "pause_both": case(seconds=P, drive=pause_both, deadline=1000, hard=1200, under_shell=True),
    "resend_ctl": case(seconds={"D": 20}),
    "resend": case({"kind": "resend"}, seconds={"D": 20}),
    "resend_after": case({"kind": "resend_after"}, seconds={"D": 20}, deadline=360),
    "chk_ctl": check3(),
    "chk": check3({"kind": "fail_checked"}, deadline=480, hard=700),
    "retry_ctl": dict(case(), formula=retry_formula()),
    "retry": dict(case({"kind": "fail_transient"}, deadline=480, hard=700), formula=retry_formula()),
    "nobound": unbounded(),
    "die_ctl": case(deadline=300),
    "die": case({"kind": "die_always", "kill_after_s": 25}, deadline=1200, hard=1380, stop_at=15),
    "helper_ctl": case({"kind": "helper", "devnull": True}, drive=watch_helper, settle=200, deadline=420, hard=600),
    "helper": case({"kind": "helper"}, drive=watch_helper, settle=200, deadline=420, hard=600),
    "out_ctl": case({"kind": "outage"}, drive=outage("none", 30), deadline=420, hard=600, dolt_wrapper=True),
}
for _kind in ("down", "hang"):
    for _s in (30, 120):
        CASES2["%s%ds" % (_kind, _s)] = case({"kind": "outage"}, drive=outage(_kind, _s), deadline=600, hard=900,
                                             dolt_wrapper=True)

# Case 8, added after the source was read (PLAN2.md): the same early death with the controller's demand cache switched
# off. The only change is a second agent that never runs but has a `scale_check`; any agent with one turns the cache off.
CASES2["b_early_sc"] = case({"kind": "die_after_effect"}, deadline=500,
                            agent_toml='\n[[agent]]\nname = "idle"\nstart_command = "/usr/bin/true"\n'
                                       'scale_check = "echo 0"\nmax_active_sessions = 1\n')

# Added after late1: a step that writes nothing on its terminal (PLAN2.md, addendum).
CASES2["quiet_ctl"] = case(seconds={"B": 420}, deadline=800, hard=1000)
CASES2["quiet"] = case({"kind": "quiet"}, seconds={"B": 420}, deadline=900, hard=1100, stop_at=3)
