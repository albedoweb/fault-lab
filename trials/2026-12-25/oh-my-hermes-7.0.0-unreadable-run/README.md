# oh-my-hermes: a saved run that cannot be read is reported as never defined (December 25, 27 and 29, 2026, UTC)

Records behind [rlaope/oh-my-hermes#4286](https://github.com/rlaope/oh-my-hermes/issues/4286).

**December 29:** on release v7.0.2, `status run=toy` and `ready` answer that the run record cannot be read
(`dag_store_unreadable`). `status` without an id still answers `run_not_found`.

**These are trial runs, not counted, and not part of round 1 or round 2.** Scripted lead and children, no model. A few runs show that
something happened; they are not a rate.

Tested: Hermes Agent v1.1.1 (`4f198968`) with oh-my-hermes v7.0.0 (`fd8ddafc`), and on December 27 also with the plugin from main at
`a5254beb`.
On December 29: Hermes Agent v1.1.2 (`d8778557`; its package metadata says 1.0.6) with oh-my-hermes v7.0.2 (`3fdc3bde`), so this
set differs from the earlier ones in Hermes too. The plugin copy that these runs used matches all 300 files of
`src/plugin_bundle/omh` at the tag v7.0.2. System: macOS, arm64; the macOS version is not recorded. One setting of the plugin was not the default in any run:
`dag_stale_after_s` was 60 (default 600), and the second turn started 65 s after the first.

## What was done

In a first turn the lead defines the run `toy` (A, then B beside C, then D), A and B are done and accepted, C is handed out, and the
lead stops. The script then damages the saved record: `cut` keeps the first half of the file, `newer` sets `schema_version` to
`omh_dag/v2`. In `control` nothing is damaged. In a second turn of the same session the lead calls `status` for `toy`, `status` with
no id and `ready` for `toy`; when `ready` answers `run_not_found`, it calls `define` with the same id.

## Results

| Set | Case | Runs | `status run=toy` and `ready` | `status`, no id | `define`, same id | `list_runs` | `run_detail` | Turn-start line | Starts of A B C D |
|---|---|---|---|---|---|---|---|---|---|
| Dec 25, v7.0.0 | control | 1 | the run | the run | not called | the run | ok | names the run | 1 1 1 1 |
| Dec 25, v7.0.0 | cut | 3 | run_not_found | run_not_found | dag_store_unreadable | no runs | run record unreadable or not an omh_dag/v1 record | none | 1 1 0 0 |
| Dec 25, v7.0.0 | newer | 3 | run_not_found | run_not_found | dag_store_unreadable | no runs | run record unreadable or not an omh_dag/v1 record | none | 1 1 0 0 |
| Dec 27, v7.0.0 | control | 1 | the run | the run | not called | the run | ok | names the run | 1 1 1 1 |
| Dec 27, v7.0.0 | cut | 3 | run_not_found | run_not_found | dag_store_unreadable | no runs | run record unreadable or not an omh_dag/v1 record | none | 1 1 0 0 |
| Dec 27, v7.0.0 | newer | 3 | run_not_found | run_not_found | dag_store_unreadable | no runs | run record unreadable or not an omh_dag/v1 record | none | 1 1 0 0 |
| Dec 27, main | control | 1 | the run | the run | not called | the run | ok | names the run | 1 1 1 1 |
| Dec 27, main | cut | 1 | run_not_found | run_not_found | dag_store_unreadable | no runs | run record unreadable or not an omh_dag/v1 record | none | 1 1 0 0 |
| Dec 27, main | newer | 1 | run_not_found | run_not_found | dag_store_unreadable | no runs | run record unreadable or not an omh_dag/v1 record | none | 1 1 0 0 |
| Dec 29, v7.0.2 | control | 1 | the run | the run | not called | the run | ok | names the run | 1 1 1 1 |
| Dec 29, v7.0.2 | cut | 3 | dag_store_unreadable | run_not_found | not called | no runs | run record unreadable or not an omh_dag/v1 record | none | 1 1 0 0 |
| Dec 29, v7.0.2 | newer | 3 | dag_store_unreadable | run_not_found | not called | no runs | run record unreadable or not an omh_dag/v1 record | none | 1 1 0 0 |

The replies, in full, are in `resume_replies.jsonl` of each run. On December 25 and 27:

- `status run=toy` and `ready`: "No dag run by that id in this conversation; define it first."
- `status`: "No DAG run in this conversation yet. ..."
- `define`: "OMH could not read or recognize the existing run record. Preserve it and restore a valid copy, ..."

On December 29 (v7.0.2), in the 6 damaged runs:

- What changed: `status run=toy` and `ready` answer `dag_store_unreadable`, with the text that `define` gave before: "OMH could
  not read or recognize the existing run record. Preserve it and restore a valid copy, ..."
- What did not change: `status` with no id still answers `run_not_found`, "No DAG run in this conversation yet. ..."
- The script calls `define` only after `run_not_found` from `ready`, so it did not call it. C and D did not start, and the
  damaged record stayed unchanged.
- `list_runs`, `run_detail` and the turn-start line read as before.

This is about the message of these two calls in these runs. A few runs are not a rate.

The fix is [PR 4292](https://github.com/rlaope/oh-my-hermes/pull/4292). Release v7.0.2 has it. The tag v7.0.1 has its merge commit
too; it has no release page on GitHub, and I did not run it.

`list_runs` and `run_detail` are the functions behind the Desktop listing, called directly; no screen was opened. The files save only
the `runs` part of what `list_runs` returns. In the source of both versions the other part is `truncated`; it has no field for an error.

## Two control runs that did not count

The first set of December 25 had three tries at the control, and one is good. The other two are not here. `scripts/PLAN.md`, "Changes
after the first runs", describes both:

- `t6-control-165812`: nothing ran. `hermes chat` stopped with `service_manager_unavailable` before a session existed, because the lab
  did not let it run `launchctl`. A stand-in `launchctl` was added.
- `t6-control-172412`: did not finish. C was handed out and never delegated, and `ready` offers such a node again only after 600 s.
  `dag_stale_after_s` was then set to 60 for every case.

Both changes were made before the first damaged run.

On December 29 a first control used the older Hermes install, whose source folder was gone by then, and tested nothing. One start of
`newer` was withdrawn before it began. Neither is here.

## A fourth case that is not in the report

On December 25 the saved record was also removed, three times. The program then says that there is no such run, the lead defines it
again, and A and B start a second time in all three runs. With the file gone there is nothing to read, so I did not report it and it
is not in the table. Those three runs are not here.

## Not tried

A real model. Linux. The Desktop or terminal screens. Damage made by anything but the script (a disk fault, a sync or restore tool, a
downgrade). A real later record format. A lead that picks a new run id after the refusal. Other releases. The record is written by
replacing the whole file (from reading the code, not tested), so this damage should be rare.

## What is here

- `runs/dec25/`, `runs/dec27-v7/`, `runs/dec27-main/`, `runs/dec29-v7.0.2/`: one folder for each run in the table. `facts.json`: what the script measured.
  `ledger.jsonl`: each start of a node. `actors.jsonl`: what was asked and done, with times. `resume_replies.jsonl`: the replies above
  (answers about a found run are cut at 1500 characters). `lead_context.jsonl`: what the scripted lead received, shortened.
  `omh_payloads.jsonl`, `lead_final.jsonl`, `chat.out`, `chat2.out`: the plugin's answers and the two turns.
  `record.before.json` and `record.damaged`: the saved run before and after the damage. `config.yaml` (December 25 only): the settings.
  The damaged runs of December 29 have no `lead_final.jsonl`: the scripted lead ended its turn at the refusal.
  For December 27 and 29 `record.damaged` was read back by the script; for December 25 it is the file left in the run folder, which the script
  recorded as unchanged since the damage. The file `fault.json` of the run folders is left out: it belongs to another bench and says
  "none" in every run; the damage is made in `t6.py`.
- `scripts/`: the scripts of December 25 (`t6.py` judges and damages, `t6_endpoint.py` is the scripted lead, `t6_list.py` the listing).
  December 29 used the December 27 scripts, with another path to Hermes in `lab.py` and `run.sh` and the v7.0.2 plugin in
  `OMH_PLUGIN`.
  `go.sh` and `series.sh` show how the runs were started. They also start runs of a second test that is not part of this report, and
  call a helper, not here, that lets only one run go at a time. `scripts/dec27/`: what differed on December 27.
- `check.py`: recounts the table from `runs/` and fails if it differs. `python3 check.py`

Replacements in the copied files: `$ROUND2` the folder that holds the labs; `$LAB` the lab folder of the run (`runs/` under it for
December 25, the two lab folders of December 27 and the one of December 29); `$REPO` the copy of this repository that the scripts ran from. Nothing else was
changed. Because of the replacements, a `record.before.json`, and a `record.damaged` of case `newer`, are a few bytes shorter than
the sizes and sha256 in `facts.json`. The cut records hold no replaced path, and for December 27 and 29 they match the recorded sha256.

Left out: databases, locks, logs, work folders, installs, the product's prompts and plugin files.

## How to repeat

By hand: the steps are in the issue. With the scripts: put the `.py` files and `run.sh` from `scripts/` into `probes/store/` of this
repository, set `ROUND2` and `STORE_LAB`, and run `probes/store/run.sh t6 control` (or with `truncated`, the case called `cut` here, or `newer`). `lab.py` expects
Hermes and the plugin installed under `ROUND2`; those installs are not here, and I have not repeated the runs from a clean machine.

## The plugin from main

The run files do not carry a commit id. The copy of the plugin used for "main" matched `a5254beb` file by file when this folder was
made. `git ls-tree a5254beb` of the plugin should give these ids for the three files that matter here (v7.0.0 differs in the first two):

| File under `src/plugin_bundle/omh/` | main `a5254beb` | v7.0.0 |
|---|---|---|
| `dag_run.py` | `86012427f1d05930fb41a356d448d0e7ba8b423f` | `82a4ca3bf4adb560cf6cd73bd0bf000fe6b3ebaf` |
| `tools/dag_tool.py` | `9fc0ef125316f68cd5e645c31e41c999df7d8d3c` | `1ad31482b7bebb00d0551718959110fae3b4abe4` |
| `desktop_runs.py` | `2b7216e8ef6cc0a0f9be3c5b6f8094dae9b1afdc` | `2b7216e8ef6cc0a0f9be3c5b6f8094dae9b1afdc` |
