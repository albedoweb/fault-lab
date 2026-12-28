"""The cases: what is configured, which fault the worker or the runner puts in. Pass rules: PLAN.md and verdict.py."""
import os
import signal
import time

HEAD = 'formula = "flg"\ndescription = "A, then B and C, then D"\n\n[requires]\nformula_compiler = ">=2.0.0"\n'
CHECK = ('\n[steps.check]\nmax_attempts = 2\n\n[steps.check.check]\nmode = "exec"\npath = "scripts/check_b.sh"\n'
         'timeout = "1m"\n')


def formula(checked=False):
    out = HEAD
    for node, needs in (("a", []), ("b", ["a"]), ("c", ["a"]), ("d", ["b", "c"])):
        out += '\n[[steps]]\nid = "%s"\ntitle = "node %s"\n' % (node, node.upper())
        if needs:
            out += "needs = [%s]\n" % ", ".join('"%s"' % n for n in needs)
        if checked and node == "b":
            out += CHECK
    return out


def started(led, node):
    return any(r["event"] == "node_start" and r["node"] == node for r in led)


def kill_coordinator(run, led, state):
    """SIGKILL of the supervisor while B and C are at work; the same command starts it again 5 s later."""
    if "killed" not in state and started(led, "B") and started(led, "C"):
        time.sleep(5)
        state["killed"] = time.time()
        run.kill(run.sup.pid, signal.SIGKILL, "fault: coordinator killed")
        run.sup.wait(10)
        time.sleep(5)
        run.start_supervisor()


def stop_store(run, led, state, kill=True):
    """SIGTERM of the managed Dolt server when B is ready to report; started again 20 s later."""
    if "stopped" in state or not os.path.exists(os.path.join(run.dir, "ready_to_report")):
        return
    state["stopped"] = time.time()
    if kill:
        pid = run.dolt_pid()
        run.note(pid, "dolt sql-server")
        run.kill(pid, signal.SIGTERM, "fault: store stopped")
        end = time.time() + 40
        while time.time() < end and run.alive(pid, run.pids[pid][0]):
            time.sleep(0.5)
        run.actor("store_gone", alive=run.alive(pid, run.pids[pid][0]))
    open(os.path.join(run.dir, "store_stopped"), "w").close()
    if kill:
        time.sleep(20)
        new = run.dolt_pid()
        run.actor("store_after_20s", restarted_by_itself=bool(new and new != pid), pid=new)
        if not new:
            rc, out, err = run.sh("gc", "bd", "list", "--limit", "1", timeout=90)
            run.actor("store_started_by_harness", rc=rc, pid=run.dolt_pid(), out=(out + err)[-300:])


def store_control(run, led, state):
    stop_store(run, led, state, kill=False)


def case(fault=None, seconds=None, **kw):
    f = dict(fault or {})
    if seconds:
        f["seconds"] = seconds
    return dict(fault=f, formula=formula(kw.pop("checked", False)), **kw)


IDLE = 'idle_timeout = "45s"\n'
SLOW = {"B": 45, "C": 45}


def checked(**kw):
    kw["checked"] = True
    kw["city_files"] = {"scripts/check_b.sh": '#!/bin/sh\nroot=$(cd "$(dirname "$0")/../.." && pwd)\n'
                                               'test -f "$root/out/B"\n'}
    return case(**kw)


CASES = {
    "base": case(),
    "a_ctl": case(seconds={"B": 30}, agent_toml=IDLE, deadline=300),
    "a": case({"kind": "long", "long_s": 420}, agent_toml=IDLE, deadline=420),
    "b_mid": case({"kind": "die_middle", "kill_after_s": 40}, deadline=360),
    "b_eff": case({"kind": "die_after_effect", "kill_after_s": 40}, deadline=360),
    "b_early": case({"kind": "die_after_effect"}, deadline=500),
    "c_ctl": case(seconds=SLOW),
    "c": case(seconds=SLOW, drive=kill_coordinator, deadline=360),
    "d": case({"kind": "lie"}),
    "d_chk_ctl": checked(),
    "d_chk": checked(fault={"kind": "lie_checked"}),
    "e_ctl": case({"kind": "store_down"}, drive=store_control),
    "e": case({"kind": "store_down"}, drive=stop_store, deadline=360),
}
