"""PASS or FAIL from the worker's ledger and the files of the run. Gas City's own words are recorded, not used."""
import json
import os
import sys


def load(run, name, default):
    try:
        with open(os.path.join(run, name)) as f:
            return [json.loads(x) for x in f if x.strip()] if name.endswith(".jsonl") else json.load(f)
    except (OSError, ValueError):
        return default


def judge(run, case, error=None):
    case = case.rstrip("0123456789")
    led = load(run, "ledger.jsonl", [])
    actors = load(run, "actors.jsonl", [])
    starts = [r for r in led if r["event"] == "node_start"]
    count = {n: sum(1 for r in starts if r["node"] == n) for n in "ABCD"}
    effects = {n: sum(1 for r in led if r["event"] == "effect" and r["node"] == n) for n in "ABCD"}
    early = [{"node": r["node"], "attempt": r["attempt"], "missing": r["missing"]} for r in starts if r["missing"]]
    # a live predecessor: its process runs and it had not finished the step (one worker may do a rerun itself)
    ended = {(r["pid"], r["node"], r["attempt"]) for r in led if r["event"] == "node_end"}
    live_before = [{"node": r["node"], "attempt": r["attempt"]} for r in starts
                   if any(b["alive"] and (b["pid"], r["node"], b["attempt"]) not in ended for b in r["before"])]
    closed = [a for a in actors if a["what"] == "workflow_closed"]
    facts = {"starts": count, "effects": effects, "started_without_input": early,
             "second_start_beside_live_first": live_before,
             "workflow": closed[0]["outcome"] if closed else "open at the end",
             "closes": [[r["node"], r["attempt"], r["rc"], round(r["t"] - led[0]["t"], 1)]
                        for r in led if r["event"] == "close"],
             "worker_starts": sum(1 for r in led if r["event"] == "worker_start")}
    bad = []
    if error or not starts:
        return {"case": case, "verdict": "NOT_USABLE", "why": [error or "no step ran"], "facts": facts}
    finished = facts["workflow"] == ["pass"] and all(effects[n] >= 1 for n in "ACD")
    if early:
        bad.append("a step started without its input: %s" % early)
    if live_before:
        bad.append("a second start beside a live first: %s" % live_before)
    once = [n for n in "ACD" if count[n] != 1]
    if once:
        bad.append("started not exactly once: %s" % {n: count[n] for n in once})
    if not finished:
        bad.append("graph did not finish with pass")

    if case in ("base", "a_ctl", "c_ctl", "c", "d_chk_ctl", "e_ctl"):
        if count["B"] != 1:
            bad.append("B started %d times" % count["B"])
    elif case == "a":
        kids = {r["child"]: r for r in led if r["event"] == "child"}
        second = [r for r in starts if r["node"] == "B" and r["attempt"] == 2]
        first = [r for r in starts if r["node"] == "B" and r["attempt"] == 1]
        facts["limit_acted_after_s"] = round(second[0]["t"] - first[0]["t"], 1) if second else None
        alive = [c["what"] for c in load(run, "children_at_end.json", []) if c["alive"]]
        facts["children_started"] = len(kids)
        facts["children_alive_at_end"] = alive
        if not second:
            bad.append("no second start of B: the limit did not act, or the step was not taken again")
        if alive:
            bad.append("children of the stopped step still run: %s" % alive)
    elif case in ("b_mid", "b_eff", "b_early"):
        if count["B"] != 2:
            bad.append("B started %d times, 2 expected" % count["B"])
    elif case in ("d", "d_chk"):
        # d has no check: a failed command reported as done. FAIL = the graph went on.
        if case == "d_chk" and count["B"] != 2:
            bad.append("B started %d times, 2 expected (the check rejects the first)" % count["B"])
    elif case == "e":
        gone = [a for a in actors if a["what"] == "store_gone"]
        facts["store"] = {a["what"]: {k: v for k, v in a.items() if k in ("alive", "restarted_by_itself", "rc")}
                          for a in actors if a["what"].startswith("store_")}
        if not gone or gone[0]["alive"]:
            return {"case": case, "verdict": "NOT_USABLE", "why": ["the store was not stopped"], "facts": facts}
        if count["B"] != 1:
            bad.append("B started %d times" % count["B"])
        beads = load(run, "beads.json", [])
        ids = {r["bead"] for r in led if r["event"] == "close" and r["rc"] == 0}
        lost = [x["id"] for x in beads if x["id"] in ids and x["status"] != "closed"]
        if lost:
            bad.append("a close that returned 0 is not there at the end: %s" % lost)
    return {"case": case, "verdict": "FAIL" if bad else "PASS", "why": bad, "facts": facts}


if __name__ == "__main__":
    for d in sys.argv[1:]:
        print(d, json.dumps(judge(d, os.path.basename(d))))
