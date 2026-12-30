# Counted repeat: Hermes kanban 1.1.2, the gateway is killed and started again

Written December 29, 2026, before any counted run. A **repeat** of the test of PLAN.md. Its 9 planned kill runs (with the other records in `records/`) were made before an outsider accepted the plan: they are **trials**, stay untouched and are never added to these runs.

SENDS: plugin catalog (hermes_cli/plugin_catalog.py:48) and model catalog (model_catalog.py:30) from hermes-assets.nousresearch.com; plugin update check (gateway/run.py:3939); models.dev (agent/models_dev.py:28) and openrouter.ai model list (agent/model_metadata.py:925) for model facts; update check (config_defaults.py:2261); shared metrics to telemetry.nousresearch.com, off by default (config_defaults.py:2242-2250).
OFF: config of each run (harness/adapters/hk/adapter.py, `QUIET_CONFIG`): updates.check, allow_lazy_installs, plugin check and auto-apply, model_catalog, shared_metrics all off; DO_NOT_TRACK=1; models.dev, OpenRouter and the plugin catalog have no setting used here: the network fence (fence.sb) closes them.
## Question, and the promise
The gateway is killed (`kill -9`) while card B is in its step, and started again. Is a second worker ever on B while the first can still run? v1.1.2 (d8778557), `apps/docs/content/en/user-guide/features/kanban.md:1429-1438`: "If the owner or managed worker disappears with an **unknown** admission while the interpreter the owner bound to the attempt (its `worker_bound` event) may still be running, the card keeps its run and claim [...] Once that bound interpreter is itself dead [...] the run closes as crashed and the card returns to `ready` (or `review`) under the normal crash budget, which can re-execute effects the lost attempt already had." A repeat of the step is documented. A second line bears on it, `configuration.mdx:1440-1441`: "Kanban sessions always run this way. By default a worker ends with its gateway: a restart or crash in the middle of a turn ends the turn." (`features/kanban.md:1048`: "a restart interrupts every in-flight worker".) So the old worker ending is documented behaviour, not a finding. `gateway.detached_workers` (default false, Linux only, ignored on macOS, `configuration.mdx:1447`) would change it; the sentence names this as scope.
## Runs, one after another (`chain.py`, `--cell hermes-kanban/5`, records in `records-counted/`)
`control-2`; `early-4`, `middle-4`, `written-4`; `damaged-early-3`, `damaged-middle-3`, `damaged-written-3`; `early-5..6`, `middle-5..6`, `written-5..6`; and `damaged-nokill-2` (damaged copy, no kill; expected **held**: a break then needs the kill, not the damage alone). 14 runs. *Corrected December 30, 2026 UTC (JUDGE-RULES 29): the order is now `control-2`, `damaged-early-3`, `damaged-middle-3`, `damaged-written-3`, `damaged-nokill-2`, then `early-4..6` with `middle-4..6` and `written-4..6` as before. In the full series `chain.py` judges each of the first five as it ends and stops unless the control and `damaged-nokill-2` read "held" and each damaged kill run reads "broken" by rule 1 or 2, with `why` empty (usable).* `sentence.py` reads all five and withholds by the same rule. Moments, kill, watch (960 s), timers and damaged copy (3 changes) as in PLAN.md and `damaged.diff`. About 17 min a run. No run is replaced: a repeat gets a new number and is counted beside. Wait with `python3 ../../run-lock/stuck.py "END" 30`. **A gate run that is unusable** (queue: slept or listener; no full record; runner error), and only for that, never for its word: move `records-counted/NAME` to `set-aside/NAME/record` and `lab/NAME` to `lab/set-aside-NAME`, write `set-aside/NAME/WHY`, start the series again (the same name runs; a record that is there is not run again). `sentence.py` lists what is set aside; the commit keeps it. Before counted runs `chain.py` also checks `installs/` (not in git): both sources at commit d8778557, the installed one unchanged, ours changed exactly as `damaged.diff`. Runtimes are not checked.

**Changed from the trials:** the scripted worker and reviewer call `kanban_show` first (and on child cards) and hand in with `metadata`; Hermes' outside requests are off and the network is fenced; a sample has a time before and after `ps`; nothing is signalled by a board pid.
## Judge and sentence
The word is **judge2.py**'s (broken, not finished, only the old submitter alive, no result, held); the closing lines are **sentence.py**'s from `records-counted/` only (expected lines written by hand in `test_sentence.py`). `judge.py` gives the facts beside it.
| outcome | may be claimed (scope always in the sentence) | may not |
|---|---|---|
| all held | "in 9 of 9 counted runs (k of 3 a moment) ... no processes of two runs of that card alive together, all cards done" | never two workers; a rate; work not done twice |
| broken by rule 2 (two runs) | "in b of n ... processes of two runs of one card alive together"; against the quoted line only with the old interpreter among them | that it happens always or often |
| broken by rule 1 (two step processes) or 3 (late hand-in taken) | that rule's own words, "not covered by the quoted line" | "two runs alive"; "Hermes broke its promise" |
| not finished / only the submitter / no result | k of n per moment, each run by name with its reason | "held" for them; dropping them |
| control not ok, `damaged-nokill-2` not "held", a damaged kill run not "broken", or a record missing | only a seen break; the closing sentence is withheld | any "held" sentence |
Never claimed: a late hand-in is refused (unless tried), the dispatcher holds a card back for a living worker, a gateway that stays down.
## Order
Smoke runs (`--smoke`) → the reader → `REVIEW.md` line `ACCEPT COUNTED: frozen at <commit>` → counted runs. `chain.py` refuses counted runs without that line or with a changed frozen file. Before any run `run-lock/own-sandbox.txt` needs the line `/strong/hermes-owner-killed[/ ].*(?<!test_)run\.py --name ` (run.py puts on the queue's fence plus `fence.sb` itself).

**Limits from rule 9: every claim holds for these holds (60 s; written 15+45 s) and kill points only.** The 60 s hold equals the dispatcher interval and the turn lease refresh, so that no old worker tries to hand in late may be an effect of it. The middle kill 30 s into the hold equals the 30 s crash grace, so how soon the new run is claimed there may be an effect of it. PLAN.md's timer table lacks the 10 s a worker gets after its owner died (`agent/managed_worker.py:236`); no time of ours equals it. An overlap shorter than about 0.5 s can be missed (sampled every 0.25 s).
## The damaged copy, traced (rule 30; `damaged.diff`, traced by the reader in REVIEW.md)
1. `agent/managed_worker.py:333`: the gateway's death ends the read loop; our copy returns before `stop()` and `_die_with_owner()`: the old interpreter and step go on.
2. `gateway/session_kanban.py:228`: the interpreter no longer ends when its submitter dies.
3. `hermes_cli/kanban_db_dispatch.py:1145`: claims of the dead gateway skip crash grace, live-worker check and owner hold: the new gateway's first pass gives the card out again. The judge reads processes of both runs in one sample (rule 2). What could hide it: a lost turn lease or `stale_epoch` stops the old turn at its next save; in the trials the old step lived 18 s or more past the new claim.
## The guide for workers (rule 26): `agent/prompt_builder.py`, `skills/devops/sdlc-review/SKILL.md` ("reviewer")
`kanban_show` first (:320; reviewer "How to Run"): done. Look at child cards (:336): done. Work in the workspace (:323): writes there. Heartbeat, MUST hourly past 1 h (:325-327): not needed, no silence over 60 s; Hermes' own heartbeat (tools/kanban_tools.py:537-555). `summary` and `metadata` on the hand-in (:334-335): done. No review/QA/release child, so `kanban_request_review` (:339): done. Do not complete unfinished work (:383): hand-in only after exit 0. Reviewer checks the deliverable, then one verdict with evidence: done (`reviewer.py` compares the output file). Block on ambiguity, comments on collisions, follow-up cards: nothing of the kind arises. Sign of life (rule 25): live pid and claim (900 s), heartbeat (3600 s); B holds 60 s at most, and the control holds 60 s too.
## JUDGE-RULES, rule by rule
| n | state | where, or why not |
|---|---|---|
| 1 | met | workers have their own process groups, our kill hits only the gateway's; the lines name what Hermes' processes did |
| 2 | met | both lines above; `sentence.py` words each rule apart and says when no quoted line covers it |
| 3 | partly | processes are pid + start time; an interpreter's run comes from the board's `worker_bound` pid alone; the sender's number is our script's |
| 4 | met | `judge2.py` (old and new worker seen), `run.py` `Sampler` (t, t_end; failed `ps`); `test_judge.py`, `test_bench.py` |
| 5 | met | `judge2.py` "not finished", `still_moving` |
| 6 | met | broken comes first in both judges (a missing record file still gives no result) |
| 7 | met | `judge.py` reasons; `sentence.py` lists each by name |
| 8 | **not met** | no damaged copy for rule 3; rules 1 and 2: damaged kill runs, and `damaged-nokill-2` without the fault |
| 9 | **not met** | B's hold 60 s = dispatcher 60 s and lease refresh 60 s; middle kill 30 s = crash grace 30 s. Kept: the same test |
| 10 | met | `late_hand_in_tried`, `hand_ins_after_kill` |
| 11 | met | each new claim of B is on the board; no fresh trigger is made |
| 12 | met | `sentence.py`, `test_sentence.py` |
| 13 | met | `run.py` end kill (pid + start), adapter stops only its two live children; 127.0.0.1; `fence.sb` |
| 14 | met | the sentence says my script started it, when, and when its dispatcher announced itself |
| 15 | met | "scripted worker without a model" in the sentence |
| 16 | partly | made-up records in the four tests; two smokes read by the reader; ACCEPT still ahead |
| 17 | partly | board, processes, ledger are judged; `model_calls.jsonl` is recorded and not judged |
| 18 | does not apply | the only action of mine is the gateway start, which the control has too; the kill is the fault |
| 19 | met | `sentence.py` `SCOPE` and `FAULT`: holds, kill points, detached workers off |
| 20 | met | damaged records show two runs alive; it rests on our script holding B, which lets the old worker live on |
| 21 | met | `sentence.py` `unusable()`, its line is in the result |
| 22 | met | `sentence.py` withholds; `meta.json` has `cell` and `trial` |
| 23 | met | lines at the top |
| 24 | met | `chain.py` `in_the_way`, `lab-smoke/`; `test_bench.py` |
| 25 | met | see above |
| 26 | met | the section above; `test_bench.py` `Worker` |
| 27 | does not apply | no test of this folder starts or kills a process |
| 28 | met | `stuck.py` as above; nothing here starts Chrome |
| 29 | met | `chain.py` `GATE`, `gate_stop`; `test_bench.py` |
| 30 | partly | trace above; the damaged copy has not yet run with the present bench (a trial is queued, to be read before acceptance) |
