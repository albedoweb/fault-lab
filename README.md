# fault-lab

Independent fault tests of agent systems: I break them on purpose. Every run behind the results on the site is public and can be repeated, except a few side checks (#344 on Python 3.12 and 3.14, kills of Codex with its default settings). The tests in [`cells/`](cells/README.md) are not among these: their records are public and can be recounted, but not yet repeated from here.

**All results: [faults.albedoweb.com](https://faults.albedoweb.com)**

The memory of agents under the same kind of faults is in its own repository: [memory-lab](https://github.com/albedoweb/memory-lab).

## What happened to my reports

<!-- reports: written by tracker/build.py, do not edit by hand -->
**13 reports by me: 7 fixed by the maintainers and checked again, 1 closed as fixed and checked again in trial runs only, 5 open.** 5 of the 7 fixes are in one project, Puppetmaster.

| System | What broke | Report | The maintainer's fix | My last check |
|---|---|---|---|---|
| Puppetmaster | With Python 3.15 on macOS, the job is stopped for longer than a step's time limit and continued. A command that had finished during the stop is recorded as failed (timeout). | [#344](https://github.com/professorpalmer/Puppetmaster/issues/344) | [v1.58.0](https://github.com/professorpalmer/Puppetmaster/releases/tag/v1.58.0) | [v1.61.0: passed 3 of 3](tracker/FINDINGS.md#puppetmaster-344) |
| Puppetmaster | A step hits its time limit, and a child process in its own session runs on. | [#343](https://github.com/professorpalmer/Puppetmaster/issues/343) | [v1.59.0](https://github.com/professorpalmer/Puppetmaster/releases/tag/v1.59.0) | [v1.61.0: passed 6 of 6 on macOS](tracker/FINDINGS.md#puppetmaster-343) |
| Puppetmaster | The job is stopped for some seconds and continued. A step not yet recorded as done can run a second time, even after its command succeeded. | [#338](https://github.com/professorpalmer/Puppetmaster/issues/338) | [v1.57.6](https://github.com/professorpalmer/Puppetmaster/releases/tag/v1.57.6) | [v1.61.0: passed 3 of 3](tracker/FINDINGS.md#puppetmaster-338) |
| Puppetmaster | A worker is killed, and the command it had started runs on past its 30 s limit. | [#332](https://github.com/professorpalmer/Puppetmaster/issues/332) | [v1.57.3](https://github.com/professorpalmer/Puppetmaster/releases/tag/v1.57.3) | [v1.61.0: passed 6 of 6](tracker/FINDINGS.md#puppetmaster-332) |
| Puppetmaster | A step set to be retried after a failure (`on_fail: retry(2)`, a `run` job) is never retried. | [#331](https://github.com/professorpalmer/Puppetmaster/issues/331) | [v1.57.1](https://github.com/professorpalmer/Puppetmaster/releases/tag/v1.57.1) | [v1.61.0: passed 6 of 6](tracker/FINDINGS.md#puppetmaster-331) |
| oh-my-hermes | After the gateway crashes and restarts, a finished step that the lead had not yet accepted runs a second time. | [#3732](https://github.com/rlaope/oh-my-hermes/issues/3732) | [v5.0.8](https://github.com/rlaope/oh-my-hermes/releases/tag/v5.0.8) | [v7.0.0: passed 6 of 6](tracker/FINDINGS.md#oh-my-hermes-3732) |
| Multica | After the daemon crashes and restarts, a second agent starts on a task while the first is still working on it. | [#12944](https://github.com/multica-ai/multica/issues/12944) | [v0.17.0](https://github.com/multica-ai/multica/releases/tag/v0.17.0) | [v0.18.0: passed 3 of 3](tracker/FINDINGS.md#multica-12944) |
| Paperclip | With the `process` adapter, a command ends without an error but leaves a background program that holds its output. The run stays `running` until that program ends, or ends as `timed_out`. | [#27243](https://github.com/paperclipai/paperclip/issues/27243) | none yet | [v2026.1221.0: failed 12 of 12](tracker/FINDINGS.md#paperclip-27243) |
| oh-my-hermes | `status` and `ready` report a saved run that cannot be read as one that was never defined. | [#4286](https://github.com/rlaope/oh-my-hermes/issues/4286) | [merged](https://github.com/rlaope/oh-my-hermes/pull/4292), in [v7.0.2](https://github.com/rlaope/oh-my-hermes/releases/tag/v7.0.2) | [v7.0.2: `status` by id and `ready` name the unreadable record in 6 of 6 damaged trial runs; `status` without an id unchanged](trials/2026-12-25/oh-my-hermes-7.0.0-unreadable-run) |
| Basic Memory | After the server is stopped soon after a write, the note stays out of the search by meaning, and a restart does not reliably repair it. | [#2464](https://github.com/basicmachines-co/basic-memory/issues/2464) | none yet | [records](https://github.com/albedoweb/memory-lab/tree/main/docs/reports/basic-memory) |
| Graphiti | A new fact is not stored when the old one is marked as both duplicate and contradicted. | [#2397](https://github.com/getzep/graphiti/issues/2397) | none yet | [records](https://github.com/albedoweb/memory-lab/tree/main/docs/reports/graphiti) |
| Gas City | Restarts went past the default limit; from the code, `max_restarts` does not limit restarts of a crashing pool agent. [Seen by another user](https://github.com/gastownhall/gascity/issues/10273#issuecomment-8143707362) too, on Linux, macOS and Windows. | [#10273](https://github.com/gastownhall/gascity/issues/10273) | none yet | [records](trials/2026-12-25/gascity-1.5.3-max-restarts) |
| Codex CLI | After a kill and `codex exec resume` while its script is still running (about the first 10 s in my test with two parallel commands), the model does not get the recorded result of a command that had finished. | [#70754](https://github.com/openai/codex/issues/70754) | none yet | [records](coding-harnesses/codex) |

"Passed" means that the failure did not come back in those few runs; it is not a rate. The open reports outside the full table were open on Dec 28, 2026. The site counts 11 findings: the 8 here whose last check links to the full table, and 3 that others had reported before me ([full table](tracker/FINDINGS.md)). The other 5 reports here are not on it.
<!-- end of reports -->

One fix was not enough at first: I ran [#332](https://github.com/professorpalmer/Puppetmaster/issues/332#issuecomment-8042416900) again,
it still failed, and the maintainer answered "You were right, and I could reproduce it on 1.57.2". The next release fixed it.

## Repeat one case

```sh
git clone --depth 1 https://github.com/albedoweb/fault-lab && cd fault-lab && python3 repeat_case.py
```

It runs [#331](https://github.com/professorpalmer/Puppetmaster/issues/331), a retry that never happens, on the version with the fault
and on one with the fix. No model, no key; it takes a few minutes at most. Round 1 cells of Multica, Hermes and OpenWorker: [`REPRODUCE.md`](REPRODUCE.md).
Ten other findings, one command each (Puppetmaster, Paperclip, Multica, Hermes Agent, oh-my-hermes): [`repeat/`](repeat/README.md).

A Multica run needs Docker: the server runs in a container that is published on 127.0.0.1 only
([`REPRODUCE.md`](REPRODUCE.md), "Multica"). `--multica-server-on-host` runs it on your computer instead, where it is reachable from
your network.

## My own mistakes

- In several tests my driver did what the system's own instructions forbid or do not say, and in two cells my side decided a result that read “handled”: [correction of December 28](amendments.md#2026-12-28-my-driver-and-the-systems-own-rules).
- **My report [#1074](https://github.com/andrewyng/openworker/issues/1074) to OpenWorker was wrong.** The wait did not return because of the approval: my scripted lead also waited for an agent that had already finished. Withdrawn and closed on December 28: [correction of December 28](amendments.md#2026-12-28-openworker-1074-my-mistake).
- 23 Multica runs carried the wrong version, in the text here and in the article: [correction of December 22](amendments.md#2026-12-22-23-multica-runs-labelled-v0111-ran-on-build-4ceffd5).
- OpenWorker did not stand still after a crash in the way I wrote: my test app did not give the model key again. [Correction of December 28](amendments.md#2026-12-28-openworker-f7-on-linux-my-test-was-wrong).
- 28 runs had been left out of the December 25 trials as runs that did not fail; 2 of them read FAIL and 4 were unusable. [Correction of December 28](amendments.md#2026-12-28-the-judging-could-leave-runs-out).
- Two sentences in the results of round 2 were wrong: [correction of December 23](amendments.md#2026-12-23-two-sentences-corrected-in-resultsround2md).
- My report #343 said that on macOS the child process is gone. That was true only for the Python child I had tried: [correction under the report](https://github.com/professorpalmer/Puppetmaster/issues/343#issuecomment-8135566043).

Found another one? Please [open an issue](https://github.com/albedoweb/fault-lab/issues). Everything that changed after a plan was frozen is in [`amendments.md`](amendments.md).

**Send me your system to test!** Open an issue in [fault-lab](https://github.com/albedoweb/fault-lab/issues) with a link to it, and tell me what must never happen in it.

## How it works, and the history of the rounds

What multi-agent coding frameworks do when something goes wrong, compared with what their own documentation says.

A scripted fake worker (no model) injects exact, repeatable faults into a small task graph: a worker that crashes,
hangs, reports "done" without doing the work, returns broken output, writes outside its scope, or completes late
after it was written off; a coordinator that is killed and restarted; a dependency that fails. An oracle outside
each system reads an append-only ledger, the files, `git` and the process table, compares them with what the system's
own status records, and gives the verdict.

**Write-up:** https://blog.albedoweb.com/fault-testing-four-multi-agent-systems (December 17, 2026): three problems found, the reports
to the maintainers and their replies. One of the three, the OpenWorker one (#1074), was my mistake and is
[withdrawn](amendments.md#2026-12-28-openworker-1074-my-mistake). The reports are listed in `amendments.md`, section "2026-12-17: maintainer notice".

Frameworks tested in round 1: Hermes Agent (kanban), oh-my-hermes `/dag-ulw`, Multica, OpenWorker Harness, each pinned to a
version current in early December 2026 (`run.json` of every run records it). Gas Town was planned for a later wave
and was not tested.

**Round 2, December 23, 2026:** Puppetmaster 1.56.3 and Paperclip 2026.1214.0, plus the round-1 problems again on newer Multica, Hermes
Agent, oh-my-hermes and OpenWorker releases. 241 counted runs in 91 cells: `results/round2.md`. Plan: `prereg/round2/`; what to
know about it: `amendments.md`, section "2026-12-23: round 2 published".

Round 1, status of December 16, 2026. The runs are finished. The plan was frozen at the tag `prereg-v1` (December 4/5, 2026; the
tag was recreated on December 6 after the history was rewritten, see `amendments.md`). The counted pass ran on December
5; its results are in `results/RESULTS.md` (generated by `results/build_table.py`, not edited by hand). Later runs
(amendments A1 to A3: reruns on newer versions, a plain-child control, the real `claude` binary, a real model deciding)
are in `amendments.md` and `results/a3_results.md`; they do not rewrite the counted verdicts. The rerun on the versions
current on December 5-6 is in `results/latest_recheck.md`; newer releases were not tested. The oracle fixes of
December 6 apply to new runs only; read-only re-readings of the counted runs are in `results/reverdict_i4.md` and
`results/liveness_scan.md`. Every run record and verdict is published here, including the inconvenient ones.

What was found, what is fixed and on which version that was checked: [`tracker/FINDINGS.md`](tracker/FINDINGS.md).

Trial runs after round 2, not counted: `trials/` (checks of reports and of fixes) and
`coding-harnesses/` (Claude Code, Codex CLI, Pi, OpenCode and Gemini CLI after a kill and resume).

To repeat a cell: `REPRODUCE.md`. The full working journal: `NOTES.md`.

MIT licence.
