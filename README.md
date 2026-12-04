# fault-lab

What multi-agent coding frameworks do when something goes wrong, compared with what their own documentation says.

A scripted fake worker (no model) injects exact, repeatable faults into a small task graph: a worker that crashes,
hangs, reports "done" without doing the work, returns broken output, writes outside its scope, or completes late
after it was written off; a coordinator that is killed and restarted; a dependency that fails. An oracle outside
each system reads only an append-only ledger, the files, `git` and the process table, and gives the verdict. The
system's own status is recorded beside it, never used for the verdict.

Frameworks: Hermes Agent (kanban), oh-my-hermes `/dag-ulw`, Multica, OpenWorker Harness, Gas Town (later wave).
Each is pinned to a tagged version.

Status, December 2026: in preparation. Before the first counted run this repository gets the fault list, the fake
worker, the adapters, the oracle, the quoted claims with sources and dates, the pinned versions, the run order and the
rule for discarding a run, tagged `prereg-v1`. Later changes go into a dated `amendments.md`. Every run record and
verdict is published here, including the ones that are inconvenient.

MIT licence.
