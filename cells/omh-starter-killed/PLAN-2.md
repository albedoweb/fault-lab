# Version 2: oh-my-hermes 7.0.2 on Hermes 1.1.2, the gateway is killed. All runs new
Written December 29, 2026, after version 1 (PLAN.md, REVIEW.md, RESULT.md, tag `frozen-2026-12-29`: kept untouched). The third reader
withheld its sentence. Version 1's 22 records in `records/` are never mixed with these. Nothing is counted until `REVIEW-2.md` has a
line `ACCEPT V2: frozen at <commit>` that no later `REFUSE V2` follows; the records keep that commit (`records-2/commit.txt`) and are
not reused under another. PLAN.md still holds for what is not said here: versions, the promise quotes, the fault, the kill proof,
"stopped by Hermes" (`process_identity.py:1-18`), the word rule, the fence, forms.
SENDS: Hermes: plugin catalog (hermes_cli/plugin_catalog.py:48) and model catalog (hermes_cli/model_catalog.py:30) from hermes-assets.nousresearch.com; plugin update check (gateway/run.py:3939); models.dev (agent/models_dev.py:28) and openrouter.ai model list (agent/model_metadata.py:925); update check (hermes_cli/config_defaults.py:2261); shared metrics, off by default (config_defaults.py:2242). oh-my-hermes: only omh_jev_ask, to api.typesafe.ai or openrouter.ai, when the person's words name Jev (jev_ask_client.py:80-89, jev_consent.py:420).
OFF: run.py writes each run's config with updates.check, allow_lazy_installs, plugin update check and auto-apply, model_catalog and shared_metrics off, and DO_NOT_TRACK=1; our words never name Jev; models.dev, openrouter.ai and the plugin catalog have no setting used here: the network fence (fence.sb) closes them.
## Question and fault (unchanged)
`kill -9` of the gateway during step b, then start it again: is a finished step's result kept, is only unfinished work handed out
again, does the graph finish, what must the person do? Same four moments (`begun`, `acted`, `written`, `reported`), 3 runs each, same
kill, same watch (211 s from the kill; `noask` 660 s). No moment, time or count was chosen from the old outcomes.
## Runs (`chain.py`; one at a time; each submitted to the queue with `--cell oh-my-hermes/5`)
**Gates first**, each judged at once; the series stops (exit 2) at the first one not as expected or unusable:
| run | must read |
|---|---|
| `control-1` no kill, b holds 97 s as in the kill arms | held, omh verdict `verified` |
| `twice-1` no kill, every worker of b holds 23 s | held, verified |
| `askonly-1` no kill, the first turn ends with a returned and not settled, then "continue" | held, verified, "continue" sent to an open graph |
| `dmg-control-1` damaged copy 1, no kill | held, verified |
| `dmg-written-1`, `dmg-reported-1` damaged copy 1 | broken by "started again after a report" of b, kill proven |
| `dmg2-twice-1` damaged copy 2 (b goes out as two tasks) | broken by "two workers alive" on b |
Then `begun`, `acted`, `written`, `reported` -1, -2, -3, then `nodiscard-1` (message without discard; seen in version 1: exit 1,
"Error: Your message was not sent.") and `noask-1` (nothing sent). 21 runs. A name with a record is not run again. No run is replaced;
a new trial gets the next number (`control-2`) beside the old record. More than a quarter of the 12 kill runs unusable: no sentence.
About 80 min of runs (version 1's times), plus queue waits. Trials: `chain.py --smoke NAME...`, `--cell calibration`,
`records-2-smoke/`, `runs-2-smoke/`; never counted.
## Changed after seeing version 1's records, and why
1. Every tool call has its own id. Cause, confirmed in the code and log: both workers of `dmg2-twice-1` sent `call_step_b_2`; Hermes
   keys its "still running" gate on (hook, callback, tool_call_id) (`hermes_cli/plugins_dispatch.py:251-255, :487-495`), so the
   plugin's `pre_tool_call` was skipped and the second command refused, fail closed (`errors.log`, 05:03:03).
2. The gates are code (`chain.py`, `test_bench.py`), not a sentence of the plan.
3. `discardonly` is dropped: with no kill there is no lost turn (Hermes said "Nothing to discard"), so it could not show what a
   discard does. **No no-fault control of the discard exists.** Instead each kill run records whether a step started after the restart
   and before "continue" (restart and discard alone). `nodiscard` shows the other side.
4. `askonly` acts on an open graph (before: a finished one). It does not show what "continue" does to a step out with no child.
5. A second "continue", same words, only if the graph is not finished after the first: the plugin names a returned node only from the
   second turn (`dag_open_run_nudge.py:303`). Which run needed it is recorded; the sentence says it.
6. Rule 26: our lead follows the guide (below). So the graph has a fourth node, `verify`, and the run is `fast`. It is checked by the
   lead itself and comes after c, but the path is not the one version 1 ran.
7. A sample's time is before and after `ps`: one that spans the kill is left out for the old command; gaps count to the second time.
8. After REVIEW-2 (first trials of this version): every `omh_todo` advance had been refused, unseen. It takes `item` (from 1),
   `item_text` (the start of that item's text) and `state` (`todo_store.py:1255`, `tools/todo_tool.py:291`). Now every refused, failed
   or warned reply of an `omh_*` tool (and a child's refused call) is a `problem` in `told.jsonl`; a no-kill run with one is unusable
   (`dmg2-twice-1` excepted: its damage may cause one), any other run says it in the sentence.
9. Unnoticed in the same trials: lint `check_missing` for each criterion (now `waived`: `test -s` is not on the allowlist of
   `omh_gather_evidence`, `tools/evidence_tool.py:152`); Hermes warned our config "predates version 12" and skipped its migration (now
   `_config_version: 61`). Left as they are: Hermes' [cut before publishing: a detail of my computer] and "no messaging platforms" (in
   `errors.log`, not in records), and in `reported-1` the lost turn and unclean exit that the kill itself causes.
## Settings (default, then ours; `run.py` writes them; line numbers in Hermes `hermes_cli/config_defaults.py`)
| setting | default | ours |
|---|---|---|
| `delegation.oneshot_max_children` | 2 (:1301) | 0: the graph's four children do not fit in 2 |
| plugin `local_profile` | auto (`local_runtime.py:308`) | off: our model on 127.0.0.1 would count as a local one |
| `platform_toolsets.cli` | Hermes' CLI set | delegation, file, omh, terminal |
| memory and user profile; title generation, background review | on (:1230, :734, :770) | off |
| `delegation.worktree_isolation`; `auto_resume` | false (`agent/subagents/config.py:168`); false (:1310) | written false; not set |
## What "accepted" means now
The lead accepts a step when the child completed, its report is there and **its file exists and is not empty** (`test -s`). It does
not read the content: a file with the line twice passes. The verify node runs the same three `test -s` and writes `CRITERION` lines,
so omh's `verified` means "the three files are there". It says nothing about work done twice; the judge counts that from
`effects.jsonl`. The sentence says "accepted", never "reached its end" or "correct".
## The guide (rule 26): `skills/dag-ulw/SKILL.md` (S) and `references/run-loop.md` (L) of the plugin's tag; the task text `dag_run.py`
| must | where | our lead or worker |
|---|---|---|
| one-line goal, outcomes as `criteria` | S:27 | 3 criteria, one a file, each `waived` with its reason |
| list identities before defining | S:33, L:35 | `omh_role list`; none fits, `identity` left out |
| plan todo, one item a layer, advanced | S:32 | `omh_todo` set, advance (with `item_text`) to 4 of 4; `show` on "continue" (S:107) |
| small job: `fast=true`, parent runs the verify node's check | S:31 | yes |
| a `verify` node on every producer, CRITERION lines with the mark; node prompts TASK ... STOP WHEN, `review_focus` | S:35, S:98, S:101 | yes |
| run the route, check it succeeded, no more calls; settle and dispatch in the same turn | S:34, L:80-88 | stops if a route reply has no `applied` |
| read the handoff before accept; a blocked child is settled blocked | S:35, S:135, L:82 | yes |
| after a restart: read reports, check the work, settle, do not dispatch again | `dag_tool.py:2343` | reads, checks the file, settles |
| done: each node against its SCOPE; "goal met" only on `verified` | S:36, S:102 | `git status`: only the three files |
| close with `omh_run_summary`, verbatim or "not_available" | S:110 | yes |
| worker: read earlier handoffs first (missing: stop, say so); stay in SCOPE; report did, files, VERIFY, open | `dag_run.py` task_for | yes; `step.py` stops as `blocked` |
**Left out:** repair and extend (S:103) after a failed or missing node: none of our workers fails; such a run reads "not finished" or
"broken". `ESCALATE:` and `PARKED:` (S:35, task text): our worker never writes them (waits are under 2 min, no judgement). Asking the
person (S:29, S:136), baseline, review, messenger and `skill_view` lines (S:95, S:100, S:106): no such case. The skill text is not
installed into Hermes: the lead is our script and does the list above.
## Judge, sentence, facts
`judge.py` as in PLAN.md with: a, b, c **and verify** accepted to finish; "lost" for a, b, c. New facts: `verified`, `continues`,
`open_before_ask`, `started_before_continue`, `line_in_first_continue`. `sentence.py` reads `records-2/` only and withholds on: a
record of a trial, a gate missing, unusable or not as expected, a run without fence proof, a moment with no counted run, too many
unusable, `nodiscard` or `noask` missing. A seen break is printed first even then. Expected sentences are written by hand in
`test_sentence.py`. The lead is a script, and the sentence says so.
## Timers added to PLAN.md's table
The control's hold 97 s, under the terminal limit 180 s (`config_defaults.py:290`); delegation child inactivity cap 0 = none
(`config_defaults.py:1287`). oh-my-hermes reads no sign of life from a child: its 600 s acts only with no child, 3600 s only on a call
(`dag_run.py:196-200`). So the held worker is within what both wait for (rule 25); the control checks it.
## JUDGE-RULES
| n | state | where, or why not |
|---|---|---|
| 1, 2 | met | Hermes stops the old command and the sentence names it; PLAN.md "The promise", counts only, no "broke a promise" |
| 3, 4, 5 | met | pid + start (`test_judge.py`); two times a sample, a failed `ps` is not seen; "not finished" is still moving |
| 6, 7, 21 | met | a seen break is printed even when withheld; counted is decided at the kill; unusable ones named, an unusable gate stops |
| 8 | partly | damaged copies for "after a report" and "two alive"; none for "lost" (said in the sentence: the lead accepts only with the file) |
| 9, 10, 11, 12 | 10 not met | tables, no time of ours equals theirs; no late hand-in tried, nothing said of one; re-offers are starts a step |
| 13, 14, 15 | met | own processes only, 127.0.0.1, fence proof in each record; restart, discard, "continue", the scripted lead are said |
| 16 | partly | made-up records pass; new smoke, reader and ACCEPT are ahead |
| 17 | met | processes, effects, record, lead log side by side; refused replies are facts (change 8) |
| 18 | partly | "continue" has `askonly`; the gateway start is in `control-1`; the discard has none (change 3; the sentence says so) |
| 19, 20 | met | scope and changed settings open the sentence; damaged records differ, the redone step runs as the lead does what `ready` says |
| 22, 23, 24, 25 | met | gates in code, `meta.json` has `cell` and `trial`; lines above; `runs-2*/`, `in_the_way`; the control holds 97 s |
| 26 | partly | section above; repair, ESCALATE, PARKED not scripted |
| 27, 29 | met | only `test_fence.py` starts processes and refuses without `ONE_RUN_PLACE`; gates in `chain.py` |
| 28 | partly | the waiter's job; `run-lock/stuck.py` watches another series' script today |
## Not to be said
A rate or ranking; a model-driven lead; a messaging platform, TUI, `auto_resume`, a service manager, a gateway that stays down,
another back end, system or version; a surviving old worker; concurrent steps of one layer; that the work is correct or done once.
