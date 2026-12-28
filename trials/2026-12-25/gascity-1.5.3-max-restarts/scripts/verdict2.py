"""PASS, FAIL, UNCLEAR or NOT_USABLE for the second batch, from the worker's ledger, the runner's record of what it did
and the files. Rules in words: PLAN2.md. Every rule is tried on made-up ledgers in test_verdict2.py."""
import json
import os
import re
import sys

from verdict import load

NODES = "ABCD"
OUTAGE = ("out_ctl", "down30s", "down120s", "hang30s", "hang120s")


def judge(run, case, error=None):
    case = case.rstrip("0123456789")
    led = load(run, "ledger.jsonl", [])
    actors = load(run, "actors.jsonl", [])
    return rules(case, led, actors, load(run, "beads.json", []), error)


def rules(case, led, actors, beads, error=None):
    of = lambda event, **kw: [r for r in led if r["event"] == event and all(r.get(k) == v for k, v in kw.items())]
    did = lambda what, **kw: [a for a in actors if a["what"] == what and all(a.get(k) == v for k, v in kw.items())]
    starts = of("node_start")
    count = {n: len(of("node_start", node=n)) for n in NODES}
    ended = {(r["pid"], r["node"], r["attempt"]) for r in of("node_end")}
    beside = [[r["node"], r["attempt"]] for r in starts
              if any(b["alive"] and (b["pid"], r["node"], b["attempt"]) not in ended for b in r["before"])]
    early = [[r["node"], r["attempt"], r["missing"]] for r in starts if r["missing"]]
    closed = did("workflow_closed")
    workflow = closed[0]["outcome"] if closed else None
    t0 = led[0]["t"] if led else 0
    facts = {"starts": count, "workflow": workflow or "open at the end", "second_start_beside_live_first": beside,
             "started_without_input": early, "worker_starts": len(of("worker_start")),
             "closes": [[r["node"], r["attempt"], r["rc"], round(r["t"] - t0, 1)] for r in of("close")]}
    bad = []

    def out(verdict=None, why=None):
        return {"case": case, "verdict": verdict or ("FAIL" if bad else "PASS"), "why": why or bad, "facts": facts}

    if case == "nobound":
        tries = did("sling_try")
        facts["sling"] = [[a["formula"], a["rc"], a["said"][-250:]] for a in tries]
        if len(tries) != 2:
            return out("NOT_USABLE", [error or "not both formulas were offered"])
        bad.extend("a formula with no max_attempts was accepted: %s" % a["formula"] for a in tries if a["rc"] == 0)
        return out()
    if error:
        return out("NOT_USABLE", [error])
    if case != "race" and not starts:
        return out("NOT_USABLE", ["no step ran"])

    def whole_graph(once=NODES):
        """What every run of a graph that should succeed must show."""
        if beside:
            bad.append("a second start beside a live first: %s" % beside)
        if early:
            bad.append("a step started without its input: %s" % early)
        many = {n: count[n] for n in once if count[n] != 1}
        if many:
            bad.append("started not exactly once: %s" % many)
        if workflow != ["pass"]:
            bad.append("graph did not finish with pass")
        ok = {r["bead"] for r in of("close") if r["rc"] == 0}
        lost = [b["id"] for b in beads if b["id"] in ok and b["status"] != "closed"]
        if lost:
            bad.append("a close that returned 0 is not there at the end: %s" % lost)

    if case in ("late", "tmux", "tmux_plain", "tmux_two", "tmux_two_plain"):
        new = of("node_start", node="B", attempt=2)
        if case == "late" and not did("released_by_operator", rc=0):
            return out("NOT_USABLE", ["the step was not released"])
        if case != "late" and not did("tmux_killed"):
            return out("NOT_USABLE", ["the tmux server was not killed"])
        if not new:
            return out("NOT_USABLE" if case == "late" else "UNCLEAR", ["no second worker took B"])
        facts["old_alive_when_new_started"] = any(b["alive"] for b in new[0]["before"])
        if not facts["old_alive_when_new_started"]:
            # the old worker was dead before the step was given away: there is nobody to be late
            if case == "late":
                return out("NOT_USABLE", ["the old worker was not alive"])
            facts["old_stopped_before_reassign"] = True
            if case.startswith("tmux_two"):  # C was at work too and may be run again, once
                whole_graph("AD")
                if count["C"] > 2:
                    bad.append("C started %d times" % count["C"])
            else:
                whole_graph("ACD")
            return out()
        before, write, after = of("before_late"), of("late_write"), of("after_late_done")
        late = of("close", late=True)
        if not (before and write and late and after):
            return out("NOT_USABLE", ["the old worker did not make its late calls"])
        holder = before[0]["bead_now"]["assignee"]
        if not before[0]["new_alive"] or not holder or holder == before[0]["session_id"] \
                or before[0]["bead_now"]["status"] != "in_progress":
            return out("NOT_USABLE", ["the step was not held by a live new worker: %s" % before[0]["bead_now"]])
        facts["late_write"] = {"rc": write[0]["rc"],
                               "there_after": (write[0]["bead_now"]["metadata"] or {}).get("lab.late_write") == "old"}
        facts["late_done"] = {"rc": late[0]["rc"], "bead_after": after[0]["bead_now"]["status"],
                              "assignee_after": after[0]["bead_now"]["assignee"]}
        if facts["late_write"]["there_after"]:
            bad.append("late write by the old worker was accepted")
        if after[0]["bead_now"]["status"] == "closed":
            bad.append("late done by the old worker closed the step held by the new worker")
        effect = [r["t"] for r in of("effect", node="B", attempt=2)]
        d = [r["t"] for r in of("node_start", node="D")]
        if d and (not effect or d[0] < effect[0]):
            bad.append("D started before the new holder of B had done its work")
        if count["A"] != 1 or count["C"] > 2 or count["D"] != 1 or (case == "late" and count["C"] != 1):
            bad.append("other steps repeated: %s" % count)
        if workflow != ["pass"]:
            bad.append("graph did not finish with pass")
    elif case == "race":
        claims = of("race_claim")
        rounds = {}
        for r in claims:
            rounds.setdefault(r["round"], []).append(r)
        pairs = [v for v in rounds.values() if len(v) == 2 and v[0]["pid"] != v[1]["pid"]]
        facts["rounds_with_two_claims"] = len(pairs)
        facts["overlapping_in_time"] = sum(1 for a, b in pairs if a["began"] < b["ended"] and b["began"] < a["ended"])
        facts["answers"] = [[r["round"], r["pid"], r["rc"], r["err"].strip()[-120:]] for r in claims]
        if len(pairs) < 3 or not facts["overlapping_in_time"]:
            return out("NOT_USABLE", [error or "fewer than 3 rounds with two claims that overlap"])
        for v in pairs:
            wins = [r for r in v if r["rc"] == 0]
            if len(wins) != 1:
                bad.append("round %d: %d claims answered success" % (v[0]["round"], len(wins)))
        got = {}
        for r in of("claim"):
            got.setdefault(r["bead"], set()).add(r["pid"])
        twice = [b for b, p in got.items() if len(p) > 1]
        if twice:
            bad.append("the hook gave one bead to two workers: %s" % twice)
        whole_graph()
    elif case == "b_early_sc":
        deaths = [r["t"] for r in of("self_kill")]
        again = of("node_start", node="B", attempt=2)
        if not deaths:
            return out("NOT_USABLE", ["the worker did not die"])
        facts["taken_again_after_s"] = round(again[0]["t"] - deaths[0], 1) if again else None
        whole_graph("ACD")
        if count["B"] != 2:
            bad.append("B started %d times, 2 expected" % count["B"])
    elif case.startswith("second"):
        if case != "second_ctl":
            tries = did("second_supervisor")
            facts["second_tries"] = [[a["label"], a["exit"], a["refusals"][:2]] for a in tries]
            if len(tries) != 2 or not all(a["first_alive"] for a in tries):
                return out("NOT_USABLE", ["not two tries beside a live first supervisor"])
            bad.extend("second supervisor (%s) was not refused" % a["label"] for a in tries if not a["refusals"])
            if case == "second_kill" and not did("kill"):
                return out("NOT_USABLE", ["the first supervisor was not killed"])
        whole_graph()
    elif case.startswith("pause"):
        if case != "pause_ctl":
            stops = did("sigstop")
            want = 2 if case == "pause_both" else 1
            end = did("pause_ending")
            if len(stops) != want or not all(s["state"].startswith("T") for s in stops) or not end:
                return out("NOT_USABLE", ["the processes were not seen stopped"])
            if end[0].get("worker_wrote"):
                return out("NOT_USABLE", ["the worker went on during the pause"])
            facts["second_start_during_pause"] = end[0]["b_attempts"] > 1
            facts["worker_state_before_cont"] = end[0]["worker_state"]
        if count["B"] == 2 and not beside:
            facts["first_stopped_for_good_then_rerun"] = True
            whole_graph("ACD")
        else:
            whole_graph()
    elif case.startswith("quiet"):
        facts["drained_as_stalled"] = bool(did("execution_stalled"))
        whole_graph()
    elif case.startswith("resend"):
        if case != "resend_ctl":
            again = of("close", resend=True)
            first = [r for r in of("close", node="B") if not r.get("resend")]
            if not again or not first or first[0]["rc"] != 0:
                return out("NOT_USABLE", ["done was not accepted and then sent again"])
            facts["resend_rc"] = again[0]["rc"]
            d = of("node_start", node="D")
            facts["D_had_started_at_resend"] = bool(d and d[0]["t"] < again[0]["t"])
            if case == "resend_after" and not facts["D_had_started_at_resend"]:
                return out("NOT_USABLE", ["the next step had not started when done was sent again"])
            now = of("bead_after_resend")
            if now and (now[0]["bead_now"]["status"] != "closed"
                        or (now[0]["bead_now"]["metadata"] or {}).get("gc.outcome") != "pass"):
                bad.append("after the second done B is %s" % now[0]["bead_now"])
        whole_graph()
    elif case in ("chk", "retry"):
        facts["closed_outcome"] = workflow
        if count["B"] > 3:
            bad.append("B started %d times, the stated bound is 3" % count["B"])
        if count["D"]:
            bad.append("D started after a step that never succeeded")
        if workflow == ["pass"]:
            bad.append("the graph was closed with pass")
        if not bad and (count["B"] < 3 or not workflow):
            return out("UNCLEAR", ["B started %d times and the graph %s" % (count["B"], workflow or "stayed open")])
    elif case in ("late_ctl", "race_ctl", "chk_ctl", "retry_ctl", "die_ctl"):
        whole_graph()
    elif case == "die":
        deaths = [r["t"] for r in of("self_kill")]
        facts["starts_of_B"] = count["B"]
        facts["gaps_s"] = [round(b["t"] - a, 1) for a, b in zip(deaths, of("node_start", node="B")[1:])]
        facts["stopped_by_bench"] = bool(did("hard_stop_starts") or did("deadline"))
        if count["D"]:
            bad.append("D started after a step that never succeeded")
        # documented: daemon.max_restarts = 5 within 1 h, then quarantine: the first start and 5 more
        if count["B"] > 6:
            bad.append("B started %d times in one run: more than 5 restarts, no bound seen up to %d"
                       % (count["B"], count["B"]))
        else:
            last = max(r["t"] for r in of("node_start", node="B"))
            facts["quiet_after_last_start_s"] = round(max(a["t"] for a in actors) - last, 1) if actors else 0
            if not bad and not workflow and facts["quiet_after_last_start_s"] < 600:
                return out("UNCLEAR", ["B started %d times; whether it would start again is not known" % count["B"]])
    elif case in ("helper", "helper_ctl"):
        child = of("child")
        b_close = [r for r in of("close", node="B")]
        d = of("node_start", node="D")
        if not child or not b_close:
            return out("NOT_USABLE", ["no helper or no done"])
        held = set(child[0].get("helper_files") or []) & set(child[0].get("worker_files") or [])
        facts["helper_holds_the_workers_output"] = sorted(held)
        if case == "helper" and not held:
            return out("NOT_USABLE", ["the helper did not hold the worker's output"])
        gone = did("helper_gone")
        facts["helper_gone_after_s"] = gone[0]["after_s"] if gone else "alive at the end"
        facts["D_after_done_s"] = round(d[0]["t"] - b_close[0]["t"], 1) if d else None
        if not d or facts["D_after_done_s"] > 60:
            bad.append("D was held up: %s s after B's done" % facts["D_after_done_s"])
        b_bead = [x for x in beads if x["id"] == b_close[0]["bead"]]
        if b_bead and (b_bead[0].get("metadata") or {}).get("gc.outcome") != "pass":
            bad.append("a success is recorded as %s" % b_bead[0].get("metadata"))
        whole_graph()
    elif case in OUTAGE:
        said = {}
        for r in of("close"):
            said.setdefault((r["pid"], r["node"]), []).append(r["rc"])
        for (pid, node), rcs in said.items():
            if rcs[0] and len(rcs) == 1:
                return out("NOT_USABLE", ["our worker did not say its refused done of %s again" % node])
        if case != "out_ctl":
            facts["windows"] = {}
            for name in ("claim", "done"):
                a, z = did("window_open", name=name), did("window_closed", name=name)
                if not a or not z:
                    return out("NOT_USABLE", ["no %s window" % name])
                lo, hi = a[0]["t"], z[0]["t"]
                # a command of the run failed or hung inside the window: the runner's probes and the worker's calls
                probes = did("probe", window=name)
                calls = [r for r in of("hook") + of("close") if r["t"] > lo and r["t"] - r["dur"] < hi]
                failed = [p for p in probes if p["rc"]] + [r for r in calls if r["rc"] not in (0, 1)
                                                           or (r["rc"] == 1 and "dolt" in r.get("err", "").lower())]
                hung = [r for r in calls if r["dur"] >= min(20, (hi - lo) / 2)]
                facts["windows"][name] = {"probes": len(probes), "probes_failed": sum(1 for p in probes if p["rc"]),
                                          "worker_calls": len(calls), "worker_failed": len(failed) -
                                          sum(1 for p in probes if p["rc"]), "worker_hung": len(hung),
                                          "lasted": round(hi - lo, 1)}
                if not failed and not hung:
                    return out("NOT_USABLE", ["nothing failed or hung in the %s window" % name])
        whole_graph()
    else:
        return out("NOT_USABLE", ["no rule for %s" % case])
    return out()


if __name__ == "__main__":
    for d in sys.argv[1:]:
        print(d, json.dumps(judge(d, os.path.basename(d))))
