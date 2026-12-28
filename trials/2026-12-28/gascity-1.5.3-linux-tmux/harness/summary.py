"""Usage: python3 -I summary.py OUTDIR  ->  prints the summary of one run."""
import collections, json, os, re, sys, time
d = sys.argv[1]
def lines(n):
    p = os.path.join(d, n)
    return open(p, errors="replace").read().splitlines() if os.path.exists(p) else None
hm = lambda t: time.strftime("%H:%M:%S", time.gmtime(t))
for n in ("versions.txt", "probe.txt", "sling.log"):
    print("== " + n); print("\n".join(lines(n) or ["MISSING"]))
st = lines("starts")
if st is None:
    print("\n== starts: NO FILE (not zero starts: the run did not record any)")
else:
    s = [int(x) for x in st if x.strip()]
    gaps = [b - a for a, b in zip(s, s[1:])]
    print("\n== starts: %d" % len(s))
    print("s from first:", [x - s[0] for x in s])
    print("gaps:", gaps)
    print("pauses (gap > 200 s):", [g for g in gaps if g > 200])
log = lines("supervisor.log")
print("\n== supervisor.log: " + ("MISSING" if log is None else "%d lines" % len(log)))
for k, rx in (("cleaned dead runtime session", r"cleaned dead runtime session"),
              ("closing session bead as dead-runtime", r"closing session bead .* as dead-runtime"),
              ("unexpected pane process state", r"unexpected pane process state"),
              ("any 'cleaning dead runtime session' error", r"cleaning dead runtime session"),
              ("quarantine/churn words", r"quarantin|churn")):
    hit = [l for l in (log or []) if re.search(rx, l)]
    print("%-42s %d" % (k, len(hit)))
    if hit: print("   first: " + hit[0][:260])
snaps = []
src = "sessions.jsonl" if lines("sessions.jsonl") is not None else "snapshots.jsonl"
for l in lines(src) or []:
    try: snaps.append(json.loads(l))
    except ValueError: pass
print("\n== snapshots: %d from %s%s" % (len(snaps), src, "" if src == "sessions.jsonl" else " (NO session records: counters unknown, not zero)"))
if snaps: print("sampled %s to %s" % (hm(snaps[0]["t"]), hm(snaps[-1]["t"])))
beads, last, changes = collections.OrderedDict(), {}, []
for sn in snaps:
    for b in sn["beads"]:
        m = b["m"]
        cur = (b["status"], m.get("state"), m.get("sleep_reason"), m.get("wake_attempts"), m.get("churn_count"), m.get("quarantined_until"), b.get("close_reason"))
        key = b["id"]
        if b["issue_type"] == "session" and "worker" in (m.get("session_name") or b["title"] or ""):
            beads.setdefault(key, []).append(m)
            if last.get(key) != cur:
                last[key] = cur
                changes.append("%s %s status=%s state=%s sleep=%s wake=%s churn=%s q_until=%s close=%s" % ((hm(sn["t"]), key) + cur))
print("worker session beads seen: %d" % len(beads))
num = lambda v: int(v) if str(v or "").isdigit() else 0
for f in ("wake_attempts", "churn_count"):
    print("max %s on any worker bead: %d" % (f, max([num(m.get(f)) for ms in beads.values() for m in ms], default=0)))
print("\n== changes of worker session beads (UTC, 5 s sampling)")
print("\n".join(changes))
ev = lines("events.jsonl")
print("\n== events.jsonl: " + ("MISSING" if ev is None else str(len(ev))))
c = collections.Counter()
for l in ev or []:
    try: c[json.loads(l).get("type")] += 1
    except ValueError: pass
for k, v in sorted(c.items(), key=str):
    if re.search(r"session|quarant|crash|strand|agent", str(k)): print("  %s %d" % (k, v))
