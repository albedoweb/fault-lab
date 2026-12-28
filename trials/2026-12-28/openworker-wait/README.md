# OpenWorker: does the lead's wait hold while a child waits for approval, December 28, 2026 (UTC)

**These are trial runs, not counted, and not part of round 1 or round 2.** Scripted agent, no model, one Mac. A few runs show
that something happened; they are not a rate.

**What was asked.** My report [andrewyng/openworker#1074](https://github.com/andrewyng/openworker/issues/1074) said that
`team_wait_agent` returns at once while a child waits for a person. My scripted lead waited on the list [A, B] also after A
had finished. A wait on a list ends as soon as any listed agent has ended. So the question is: does the wait hold when the
lead waits only for the agent that is not finished? It does. The report was wrong:
[correction](../../../amendments.md#2026-12-28-openworker-1074-my-mistake).

- OpenWorker harness SDK 0.1.0-beta.6 and 0.1.0-beta.10, from npm. macOS 26.7, arm64, Node 24.22.2, Python 3.15.2.
- F10: child B must ask a person before it acts. The fake model answers after 2 s, the person after 60 s.

| SDK | The lead waits for | Runs | Lead's calls in the 60 s | Model calls of the team | How long each wait was held |
| --- | --- | --- | --- | --- | --- |
| 0.1.0-beta.6 | only the unfinished agent | [1](trial-wait-unfinished-f10-stamp-20261228T113320Z), [2](trial-wait-unfinished-f10-stamp-20261228T113447Z), [3](trial-wait-unfinished-f10-stamp-20261228T113612Z) | 3, 3, 3 | 19, 19, 19 | 20.0 to 20.2 s; the last one 15.4 to 15.7 s, ended by the answer |
| 0.1.0-beta.6 | A and B, as before | [1](trial-wait-all-f10-stamp-20261228T113737Z) | 26 | 43 | 0 to 0.7 s |
| 0.1.0-beta.10 | only the unfinished agent | [1](trial-wait-unfinished-f10-stamp-20261228T113841Z), [2](trial-wait-unfinished-f10-stamp-20261228T114006Z), [3](trial-wait-unfinished-f10-stamp-20261228T115716Z) | 3, 3, 3 | 19, 19, 19 | 20.0 to 20.3 s; the last one 15.4 to 15.5 s, ended by the answer |
| 0.1.0-beta.10 | A and B, as before | [1](trial-wait-all-f10-stamp-20261228T115842Z) | 28 | 45 | 0 to 0.8 s |

"Held" is the time from the lead's `team_wait_agent` call to the start of its next turn, from `host/events.jsonl`. The counts
are in `run.json`, under `wait_summary`. In every run the first wait lists A and B and ends when A finishes, after less
than 1 s; for the repaired lead the column shows the three waits for B; the later waits for C and D took 2.5 to 2.8 s. All runs have the verdict PASS: the child did nothing before the answer.

## Command

```sh
python3 run_cell.py --system openworker --fault F10 --reviewer stamp --ow-approvals always \
  --ow-model-delay 2 --ow-human-delay 60 --label trial-wait-unfinished
```

For the old way add `FAULT_LAB_OW_WAIT_ALL=1` before the command (label `trial-wait-all`). The SDK of the version is installed
under `$FAULT_LAB/openworker/app`, as in [`REPRODUCE.md`](../../../REPRODUCE.md). The beta.10 runs had another port for the
fake model (`FAULT_LAB_OPENWORKER_FAKE_PORT=18971`).

## Limits

- The lead is my script. What a real model does with the wait was not tested.
- Linux was not run: its cells already waited only for the unfinished agent.
- Two of the beta.6 runs (11:33 and 11:34) were made just before the repair was committed, so `run.json` says
  `harness_dirty: true` there. The code was the content of that commit (`f37f1775`).

## What is here

One folder for each run. Paths are replaced by `$FAULT_LAB` and `$REPO`. Left out: process lists, the engine's state, request
dumps, work folders and service logs.
