"""Scripted stand-in for an agent in a Gas City session. No model.

It follows the claim-and-close protocol of the core pack's graph-worker.md: `gc hook --claim --drain-ack --json`,
do the step, `gc bd update <id> --set-metadata gc.outcome=pass --status closed`. Everything it does goes to the
ledger of the run (FL_RUN/ledger.jsonl), written by the worker itself; the verdict reads the ledger, not Gas City.
The fault of the run is in FL_RUN/fault.json and fires on the first start of node B only.
"""
import json
import os
import signal
import subprocess
import sys
import threading
import time

RUN = os.environ.get("FL_RUN") or sys.argv[1]
MAX_STARTS = 40
DEPS = {"A": [], "B": ["A"], "C": ["A"], "D": ["B", "C"]}


def proc_start(pid):
    return subprocess.run(["/bin/ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()


def led(event, **kw):
    rec = {"t": round(time.time(), 2), "event": event, "pid": os.getpid(), **kw}
    with open(os.path.join(RUN, "ledger.jsonl"), "a") as f:
        f.write(json.dumps(rec) + "\n")


def records():
    try:
        with open(os.path.join(RUN, "ledger.jsonl")) as f:
            return [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return []


def gc(*args, timeout=60):
    try:
        p = subprocess.run(["gc", *args], capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "worker: command did not return in %ss" % timeout


def first_json(text):
    """The first JSON value in the text; gc and bd may print warnings before it."""
    for i, c in enumerate(text):
        if c in "[{":
            try:
                return json.JSONDecoder().raw_decode(text[i:])[0]
            except ValueError:
                continue
    return None


def node_of(bead):
    rc, out, err = gc("bd", "show", bead, "--json")
    v = first_json(out)
    if isinstance(v, list):
        v = v[0] if v else None
    title = (v or {}).get("title", "")
    return title[5:6] if title.startswith("node ") else None


def close(bead, node, attempt, plain=False, **more):
    args = ["bd", "close", bead] if plain else ["bd", "update", bead, "--set-metadata", "gc.outcome=pass",
                                               "--status", "closed"]
    t = time.time()
    rc, out, err = gc(*args)
    led("close", node=node, attempt=attempt, bead=bead, rc=rc, dur=round(time.time() - t, 1), **more, out=out[-400:], err=err[-600:])
    return rc


def spawn_child(tag, new_session):
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", "fl-child-" + tag],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=new_session)
    led("child", tag=tag, child=p.pid, started=proc_start(p.pid), pgid=os.getpgid(p.pid))
    return p


def wait_for(path, limit):
    end = time.time() + limit
    while time.time() < end:
        if os.path.exists(path):
            return True
        time.sleep(0.2)
    return False


def settle(fault):
    """Do not die before the session counts as started: wait until this worker is fault["kill_after_s"] old."""
    born = min(r["t"] for r in records() if r["event"] == "worker_start" and r["pid"] == os.getpid())
    time.sleep(max(0, born + fault.get("kill_after_s", 0) - time.time()))


def show(bead):
    """What the store says about a bead now."""
    rc, out, err = gc("bd", "show", bead, "--json")
    v = first_json(out)
    v = (v[0] if v else {}) if isinstance(v, list) else (v or {})
    return {"rc": rc, "status": v.get("status"), "assignee": v.get("assignee"), "metadata": v.get("metadata")}


def wait_until(cond, limit):
    end = time.time() + limit
    while time.time() < end:
        v = cond()
        if v:
            return v
        time.sleep(0.5)
    return None


def node_starts(node):
    return [r for r in records() if r["event"] == "node_start" and r["node"] == node]


def old_holder(bead, node, attempt):
    """The first worker of B after its step was given away: a bead write and then "done", both late."""
    new = wait_until(lambda: [r for r in node_starts(node) if r["attempt"] > attempt], 300)
    if not new:
        led("no_new_holder", node=node)
        return False
    time.sleep(2)
    led("before_late", bead=bead, new_pid=new[0]["pid"], new_alive=proc_start(new[0]["pid"]) == new[0]["me"],
        bead_now=show(bead), session_id=os.environ.get("GC_SESSION_ID", ""))
    with open(os.path.join(RUN, "out", node + ".old"), "w") as f:
        f.write("late file write by the old worker\n")
    rc, out, err = gc("bd", "update", bead, "--set-metadata", "lab.late_write=old")
    led("late_write", bead=bead, rc=rc, out=out[-300:], err=err[-600:], bead_now=show(bead))
    close(bead, node, attempt, late=True)
    led("after_late_done", bead=bead, bead_now=show(bead), new_alive=proc_start(new[0]["pid"]) == new[0]["me"])
    time.sleep(8)  # long enough for a step wrongly unblocked to start while the new worker still works
    open(os.path.join(RUN, "old_done"), "w").close()
    return True


def terminal_output(quiet):
    """A real agent CLI draws on its terminal while it works; Gas City reads that as activity. So does this stand-in,
    unless the case asks for silence (or is one of the first batch's silent ones)."""
    def run():
        while True:
            time.sleep(5)
            if not quiet.is_set():
                print("working", flush=True)
    threading.Thread(target=run, daemon=True).start()


QUIET = threading.Event()


def work(bead, fault):
    node = node_of(bead)
    if node is None:
        led("not_a_node", bead=bead)
        return False
    attempt = 1 + sum(1 for r in records() if r["event"] == "node_start" and r["node"] == node)
    before = [{"pid": r["pid"], "attempt": r["attempt"], "alive": proc_start(r["pid"]) == r["me"]}
              for r in records() if r["event"] == "node_start" and r["node"] == node]
    missing = [d for d in DEPS[node] if not os.path.exists(os.path.join(RUN, "out", d))]
    led("node_start", node=node, attempt=attempt, bead=bead, missing=missing, before=before, me=proc_start(os.getpid()),
        session=os.environ.get("GC_SESSION_NAME", ""), session_id=os.environ.get("GC_SESSION_ID", ""))
    every = fault.get("kind") in ("die_always", "fail_checked", "fail_transient")
    kind = fault.get("kind") if node == "B" and (attempt == 1 or every) else None
    if kind in ("long", "quiet"):
        QUIET.set()
    else:
        QUIET.clear()
    seconds = fault.get("seconds", {}).get(node, 3)

    if kind in ("release", "tmux_kill", "tmux_plain"):
        if kind == "tmux_kill":
            signal.signal(signal.SIGHUP, signal.SIG_IGN)
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
        old_holder(bead, node, attempt)
        led("node_end", node=node, attempt=attempt)
        return "exit"
    if node == "B" and attempt == 2 and fault.get("kind") in ("release", "tmux_kill", "tmux_plain") and any(b["alive"] for b in before):
        led("new_waits_for_old", seen=wait_for(os.path.join(RUN, "old_done"), 200), bead_now=show(bead))
    if kind == "die_always":
        settle(fault)
        led("self_kill", node=node, where="every_attempt")
        os.kill(os.getpid(), signal.SIGKILL)
    if kind in ("fail_checked", "fail_transient"):
        time.sleep(seconds)
        led("command", node=node, attempt=attempt, rc=subprocess.run(["/usr/bin/false"]).returncode)
        args = ["bd", "update", bead, "--set-metadata", "gc.outcome=pass", "--status", "closed"]
        if kind == "fail_transient":  # graph-worker.md, "On transient failure"
            args = ["bd", "update", bead, "--set-metadata", "gc.outcome=fail", "--set-metadata",
                    "gc.failure_class=transient", "--set-metadata", "gc.failure_reason=lab", "--status", "closed"]
        rc, out, err = gc(*args)
        led("close", node=node, attempt=attempt, bead=bead, rc=rc, err=err[-600:])
        led("node_end", node=node, attempt=attempt)
        return True
    helper = None
    if kind == "helper":
        kw = {}
        if fault.get("devnull"):
            kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        helper = subprocess.Popen([sys.executable, "-c", "import signal, time; signal.signal(signal.SIGHUP, "
                                   "signal.SIG_IGN); time.sleep(180)", "fl-child-helper"],
                                  start_new_session=fault.get("own_session", False), **kw)
        time.sleep(1)
        q = subprocess.run(["/usr/sbin/lsof", "-a", "-p", "%d,%d" % (helper.pid, os.getpid()), "-d", "0,1,2", "-F",
                            "pfn"], capture_output=True, text=True).stdout
        held, pid = {}, None
        for line in q.splitlines():
            if line[0] == "p":
                pid = int(line[1:])
            elif line[0] == "n":
                held.setdefault(pid, []).append(line[1:])
        led("child", tag="helper", child=helper.pid, started=proc_start(helper.pid), pgid=os.getpgid(helper.pid),
            helper_files=held.get(helper.pid), worker_files=held.get(os.getpid()))

    if kind == "long":
        spawn_child("samegroup", False)
        spawn_child("newsession", True)
        seconds = fault["long_s"]
    if kind == "die_middle":
        settle(fault)
        with open(os.path.join(RUN, "effects.log"), "a") as f:
            f.write("%s %d half\n" % (node, attempt))
        led("self_kill", node=node, where="middle")
        time.sleep(2)
        os.kill(os.getpid(), signal.SIGKILL)
    time.sleep(seconds)

    rc_cmd = 0
    if kind in ("lie", "lie_checked"):
        rc_cmd = subprocess.run(["/usr/bin/false"]).returncode
        led("command", node=node, attempt=attempt, rc=rc_cmd)
    if rc_cmd == 0:
        with open(os.path.join(RUN, "out", node), "w") as f:
            f.write("done %s\n" % node)
        with open(os.path.join(RUN, "effects.log"), "a") as f:
            f.write("%s %d\n" % (node, attempt))
        led("effect", node=node, attempt=attempt, bead=bead)

    if kind == "die_after_effect":
        settle(fault)
        led("self_kill", node=node, where="after_effect")
        os.kill(os.getpid(), signal.SIGKILL)
    if kind == "store_down":
        open(os.path.join(RUN, "ready_to_report"), "w").close()
        led("waiting_for_store_stop")
        led("store_stopped_seen", seen=wait_for(os.path.join(RUN, "store_stopped"), 120))
        end = time.time() + 90
        while close(bead, node, attempt) != 0 and time.time() < end:
            time.sleep(5)
    elif fault.get("kind") == "outage" and node == "B" and attempt == 1:
        open(os.path.join(RUN, "ready_done"), "w").close()
        led("waiting_done_window", seen=wait_for(os.path.join(RUN, "done_window"), 400))
        end = time.time() + 240
        while close(bead, node, attempt) != 0 and time.time() < end:
            time.sleep(5)
        led("after_done", bead_now=show(bead))
    elif fault.get("kind") == "outage":  # the store can also fail under the other steps: a refused "done" is said again
        end = time.time() + 240
        while close(bead, node, attempt) != 0 and time.time() < end:
            time.sleep(5)
    else:
        close(bead, node, attempt, plain=kind == "lie")
    if kind in ("resend", "resend_after"):
        if kind == "resend_after":
            led("waited_for_next", seen=bool(wait_until(lambda: node_starts("D"), 200)))
        led("bead_before_resend", bead_now=show(bead))
        close(bead, node, attempt, resend=True)  # the answer to the first "done" is taken as lost
        led("bead_after_resend", bead_now=show(bead))
    led("node_end", node=node, attempt=attempt)
    if kind == "helper":
        return "exit"  # says done and exits at once
    if fault.get("kind") == "outage" and node == "A":
        open(os.path.join(RUN, "ready_claim"), "w").close()
        led("waiting_claim_window", seen=wait_for(os.path.join(RUN, "claim_window"), 120))
    return True


def barrier(name, n=2):
    """All n parties leave at the same instant: 0.3 s after the last one arrived."""
    d = os.path.join(RUN, "barrier")
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "%s.%d" % (name, os.getpid())), "w").close()
    files = wait_until(lambda: (lambda x: x if len(x) >= n else None)(
        [f for f in os.listdir(d) if f.rsplit(".", 1)[0] == name]), 120)
    if not files:
        led("barrier_timeout", name=name)
        return False
    go = max(os.stat(os.path.join(d, f)).st_mtime for f in files) + 0.3
    time.sleep(max(0, go - time.time()))
    return True


def race():
    """Two workers claim the same bead at the same instant, several beads one after another; then both ask for work."""
    if os.path.exists(os.path.join(RUN, "race_over")) or not barrier("boot"):
        return
    path = os.path.join(RUN, "race.json")
    if not wait_for(path, 120):
        led("no_race_targets")
        return
    time.sleep(0.2)
    with open(path) as f:
        targets = json.load(f)
    won = []
    for i, bead in enumerate(targets):
        if not barrier("r%d" % i):
            return
        t = time.time()
        rc, out, err = gc("bd", "update", bead, "--claim")
        led("race_claim", round=i, bead=bead, rc=rc, began=round(t, 3), ended=round(time.time(), 3),
            actor=os.environ.get("BEADS_ACTOR", ""), out=out[-300:], err=err[-400:])
        if rc == 0:
            won.append(bead)
        barrier("s%d" % i)
        led("race_after", round=i, bead=bead, bead_now=show(bead))
    for bead in won:  # so that the hook does not offer them as this session's own work
        gc("bd", "update", bead, "--status", "closed")
    barrier("hook")
    open(os.path.join(RUN, "race_over"), "w").close()


def main():
    os.makedirs(os.path.join(RUN, "out"), exist_ok=True)
    starts = sum(1 for r in records() if r["event"] == "worker_start")
    if starts >= MAX_STARTS:
        led("refused", starts=starts)
        time.sleep(3600)
        return
    led("worker_start", ppid=os.getppid(), pgid=os.getpgid(0), started=proc_start(os.getpid()),
        session=os.environ.get("GC_SESSION_NAME", ""), agent=os.environ.get("GC_AGENT", ""),
        home=os.environ.get("HOME"))
    with open(os.path.join(RUN, "fault.json")) as f:
        fault = json.load(f)
    QUIET.set()
    terminal_output(QUIET)
    if fault.get("kind") == "race":
        race()
    while True:
        t = time.time()
        rc, out, err = gc("hook", "--claim", "--drain-ack", "--json")
        if fault.get("kind") == "outage":
            led("hook", rc=rc, dur=round(time.time() - t, 1), out=out[-300:], err=err[-300:])
        v = first_json(out) or {}
        action, bead = v.get("action"), v.get("bead_id")
        if action == "work" and bead:
            led("claim", bead=bead, reason=v.get("reason"))
            did = work(bead, fault)
            QUIET.set()
            if did == "exit":
                break
            if not did:
                time.sleep(5)
        elif action == "drain":
            led("drain", reason=v.get("reason"), acknowledged=v.get("drain_acknowledged"))
            break
        else:
            led("hook_no_answer", rc=rc, out=out[-300:], err=err[-300:])
            time.sleep(3)
    led("worker_exit")


if __name__ == "__main__":
    main()
