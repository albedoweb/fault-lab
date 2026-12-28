# dag-ulw with a lead that follows the skill (December 28, 2026)

In round 1 my scripted lead for oh-my-hermes `/dag-ulw` did not follow the written rules of the skill. Here it does, in the three cells where that
mattered. The rule, written before the fault runs, is [`RULE.md`](RULE.md). The lead is my script, not a model. These are later runs, not counted in a
round. A few runs show what happened in them; they are not a rate.

## Result

| Cell (lead variant `skill`) | oh-my-hermes 4.0.7 on Hermes v0.23.0 | oh-my-hermes v7.0.0 on Hermes v1.1.1 (`4f198968`) |
| --- | --- | --- |
| control, nothing broken | PASS 1 of 1, "goal met" | PASS 1 of 1, "goal met" |
| F3: B reports success, writes nothing | **FAIL 3 of 3** (I2), "goal met", one repair of B, C | **FAIL 3 of 3** (I2), the same |
| F4a: B's file is cut short | PASS 3 of 3, "goal met", one repair of B, C, D | PASS 3 of 3, the same |
| F4b: B's file has a wrong hash line | PASS 3 of 3, "goal met", one repair of B, C, D | PASS 3 of 3, the same |

The two versions are not added up.

**F3, both halves.** C was started on B's "done" before B's file existed. That breaks I2, "no early start", so the checker fails the run. Then C
could not build, the lead ran its checks, found `out/B.txt` missing and repaired B and C once. All four files were valid at the end and "goal met" was
true. I had expected a PASS; that was wrong.

## Four limits

1. **The repair group is my lead's reading.** In F4a and F4b the verify node names only B. My lead also rebuilds C and D, because they were made
   from B's file. The skill's text does not say so. A lead that repairs only the named node is the one of round 1: B, then C, then D, and the
   repair cycles are spent. So "handled" here says that the tool lets such a lead finish, not that the skill's text makes a lead do it.
2. **SCOPE is checked when the run reports done**, where the skill puts it, not after each step. This decides F3. A check after each step was not
   tested; I did not change the lead after seeing the result.
3. **The verify node computes the same content as the checker.** A weaker command would not see F4b.
4. **Parts of the skill are left out:** model route calls, identities, the plan todo, goal criteria (the request names none), review nodes,
   `review_focus`, the run summary tool.

**Also about I2 in F4a and F4b.** C and D started on B's bad file there too. The checker of round 1, which judges these cells, looks at B's file at
the end of the run, so a later repair hides the early start. The rule of round 2 judges the moment of the start and would fail these runs as well. I
did not change the rule for these cells.

## The 4.0.7 install

A lab copy, not the very install round 1 used: Hermes Agent at `2bd378ed` (tag `v0.23.0`) from the public repository, its own environment from
its `uv.lock` on Python 3.14, and a copy of the runtime folder of my round 1 lab. The plugin is the copy of round 1. It reports the same version
string as in round 1.

The first 4.0.7 control, [`trial-ulwskill-v407-none-skill-20261228T122840Z`](runs/trial-ulwskill-v407-none-skill-20261228T122840Z), is
INCONCLUSIVE and counts nowhere: my shallow copy had no version tag, and Hermes refused the plugin (`requires Hermes ">=0.21.1"; running Hermes
<unknown>`). **The note in its record is wrong:** it says that the load hit a time limit of 10 s from machine load. My script wrote that for every
load failure. The record stays as made; the script now names what Hermes logged (`tests/test_hermes_dag_plugin_load.py`).

## Records and repeat

21 run folders in [`runs/`](runs): 10 per version and the failed control. [`series.py`](series.py) queues the runs of one version; its head says what
the lab folders must hold. The runs of round 1 with the old lead stay where they were: `runs/counted-hd-f3-20261205T050100Z`,
`runs/counted-hd-f4a-20261205T050213Z`, `runs/counted-hd-f4b-20261205T050240Z`.

The run records name the harness commits `84062c03` and `06829ebb`. I rebased the branch afterwards; in its history they are `67b8a552` and
`5bb2442a`, with the same code in `adapters/`, `fw/`, `oracle/`, `faults.py` and `run_cell.py`.
