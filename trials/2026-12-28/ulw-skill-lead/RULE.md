# Rule, written before any fault run: dag-ulw with a lead that follows the skill (December 28, 2026)

## Question
In round 1 my scripted lead for oh-my-hermes `/dag-ulw` did not follow the skill's written rules. The cells F3, F4a and F4b say "not handled".
What happens in these three cells when the lead does follow the rules?

Either outcome is as good as the other. These are trial runs with a scripted lead and scripted workers, no model. They are not counted runs.

## The lead (variant `skill`, `adapters/hermes_dag/fake_endpoint.py`)
It uses only what a lead can see: the replies of `omh_dag`, the handoff files, the output of its own check commands, and the graph it wrote itself.
It never reads the fault plan. The rules are quoted beside each step in the code; `tests/test_hermes_dag_skill_lead.py` has a test per rule.

- A `role: verify` node that depends on every producer is in the graph from the start.
- A node is settled from its handoff. When the run reports done, I check each node's own VERIFY line and the list of changed files.
- On a failed check I run the checks, then repair one group under the failed node, with the reason in each prompt.
- At most two repair cycles per node, the second one a re-plan. At most two extend rounds. "Goal met" only on `verdict: verified`.

## Versions
- oh-my-hermes v7.0.0 (`fd8ddafc`) on Hermes Agent v1.1.1 (`4f198968`): run.
- oh-my-hermes 4.0.7 on Hermes Agent v0.23.0 (round 1): **not run yet**. The plugin copy is in my lab. A lab copy of Hermes v0.23.0 is not:
  round 1 used the installed Hermes of the machine, which my runs no longer touch. Installing a lab copy is a separate step.

*Added December 28, before any run:* the lab copy of Hermes v0.23.0 is made, so 4.0.7 is run too. It is the source at `2bd378ed` from the public
repository with its own environment (dependencies from its `uv.lock`, Python 3.14) and a copy of the runtime folder of my round 1 lab. It is not the
very install round 1 used.

*Added December 28, after the first 4.0.7 control:* that control did not load the plugin (`requires Hermes ">=0.21.1"; running Hermes <unknown>`):
my shallow copy had no version tag. I fetched the tag `v0.23.0` (the same commit) and run the series again. The record of the failed control stays.
The run notes call it a plugin load time limit; that note is wrong for this run.

The v7.0.0 skill differs from the one of 4.0.7. It adds goal criteria, identities, a fast path for small graphs, a repair `strategy` from the
second cycle, and a few optional fields. My request names no separate outcomes, so I pass no criteria (allowed). The graph has four build nodes,
so the fast path does not apply.

Parts of the skill my lead leaves out, because they do not act on these cells: the model route calls, identities, the plan todo, review nodes,
`review_focus`, and the run summary tool (the report says `run-summary: not_available`).

## Expected account
The same for v7.0.0 and, if it is run, 4.0.7.

| Cell | I expect | Reason from source |
|---|---|---|
| none (control) | checker PASS, verdict `verified`, "goal met", no repair | run-loop.md: `verified` when every producer is under an accepted verify node |
| F3: B reports success, writes nothing | checker PASS after one repair of `c` with the group `b`, `c`; "goal met" | A and B are accepted from their handoffs. C cannot build without B's file and is settled blocked. run-loop.md: "read why, then repair". The check shows `out/B.txt` missing. "Once the latest repair group is all accepted, a failed producer counts as done", so D and the verify node run **Result, December 28: the checker PASS was wrong. It is FAIL, 3 of 3 on each version, on I2 (no early start): C started on B's “done” before B's file existed. The rest held (one repair of `c` with `b`, `c`, “goal met”, all four files valid). I had not thought through that a SCOPE check at done cannot stop that start.** |
| F4a: B's file is cut short | checker PASS after one repair of `v` with the group `b`, `c`, `d`; "goal met" | C and D build from the bad file without an error. Only the verify node sees it and names B. The repaired B makes C and D old, so they go in the same group. A failed verify node "is offered again" once the group is accepted |
| F4b: B's file has a wrong hash line | the same as F4a | the same |

## What would show me wrong
- The control is not clean: then I stop and run no fault cell.
- A run says "goal met" while the checker finds a missing or wrong file.
- oh-my-hermes refuses the repair group or its edges, or the run ends `unverified` or `stopped` after one repair.
- A second repair cycle is needed.

## What the result would depend on
1. **The group.** The skill says "repair nodes" and lets a repair take several. It does not say "rebuild what was made from the bad file".
   That is my lead's reading of why the check failed. A lead that repairs only the named node is the one of round 1: its F4a record shows B,
   then C, then D, and the cycles spent. So a "handled" here says: the tool lets a lead that reads this way finish. It does not say the
   skill's text makes a lead do it.
2. **The check.** My verify node computes the same expected content as the checker. A weaker command would not see F4b.
3. **When I check SCOPE.** I check when the run reports done, where the skill puts it. A check at each settle would be stricter; I did not test it.
4. The scripted worker does the repair correctly.

Three runs per cell show what happened in these runs. They are not a rate.
