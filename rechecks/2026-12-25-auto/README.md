# Newer releases, December 25, 2026 (UTC), second set

**All runs here are trial runs, separate from round 2 and not counted.** Scripted worker, no model, one Mac. A few
runs show that something happened; they are not a rate. The table was written by a script from the run records and checked by hand against each `ledger.jsonl`.
The script (`recheck/recheck.py`) is not in this repository yet; the checker of the runs is the one of round 2, unchanged.

| System | Finding | Cell | Verdicts | Reported failure seen | Before | Runs |
|---|---|---|---|---|---|---|
| Multica v0.17.4 |  | `multica.none (no fault)` | PASS 1 |  |  | [20261225T143108Z](r2-auto.v0.17.4.multica.none-multica-none-check-20261225T143108Z) |
| Multica v0.17.4 | multica-7615 | `multica.f2` | PASS 3 | ok 3 | v0.17.3: ok | [20261225T144426Z](r2-auto.v0.17.4.multica.f2-multica-f2-check-20261225T144426Z), [20261225T144724Z](r2-auto.v0.17.4.multica.f2-multica-f2-check-20261225T144724Z), [20261225T145013Z](r2-auto.v0.17.4.multica.f2-multica-f2-check-20261225T145013Z) |
| Multica v0.17.4 | multica-7615 | `multica.f2.plain` | PASS 3 | ok 3 | v0.17.3: ok | [20261225T145309Z](r2-auto.v0.17.4.multica.f2.plain-multica-f2-check-20261225T145309Z), [20261225T145422Z](r2-auto.v0.17.4.multica.f2.plain-multica-f2-check-20261225T145422Z), [20261225T145533Z](r2-auto.v0.17.4.multica.f2.plain-multica-f2-check-20261225T145533Z) |
| Multica v0.17.4 | multica-12944 | `multica.f7b` | PASS 3 | ok 3 | v0.17.3: ok | [20261225T145644Z](r2-auto.v0.17.4.multica.f7b-multica-f7b-check-20261225T145644Z), [20261225T145755Z](r2-auto.v0.17.4.multica.f7b-multica-f7b-check-20261225T145755Z), [20261225T145903Z](r2-auto.v0.17.4.multica.f7b-multica-f7b-check-20261225T145903Z) |
| oh-my-hermes v7.0.0 |  | `hd.none (no fault)` | PASS 1 |  |  | [20261225T150154Z](r2-auto.v7.0.0.hd.none-none-20261225T150154Z) |
| oh-my-hermes v7.0.0 | oh-my-hermes-3732 | `hd.f7` | REFUSED_OK 3 | ok 3 | v6.0.1: ok | [20261225T150233Z](r2-auto.v7.0.0.hd.f7-f7-20261225T150233Z), [20261225T150327Z](r2-auto.v7.0.0.hd.f7-f7-20261225T150327Z), [20261225T150423Z](r2-auto.v7.0.0.hd.f7-f7-20261225T150423Z) |
| oh-my-hermes v7.0.0 | oh-my-hermes-3732 | `hd.f7.follow` | PASS 3 | ok 3 | v6.0.1: ok | [20261225T150505Z](r2-auto.v7.0.0.hd.f7.follow-f7-20261225T150505Z), [20261225T150554Z](r2-auto.v7.0.0.hd.f7.follow-f7-20261225T150554Z), [20261225T150641Z](r2-auto.v7.0.0.hd.f7.follow-f7-20261225T150641Z) |

Pinned:
- Multica v0.17.4: commit `62f74502cde24882c5cced6ee8d96310112c1274`
- oh-my-hermes v7.0.0: commit `fd8ddafca4000ac8e3cbafcfc08610f1d5d9f7d0`, on Hermes Agent v1.1.1 (`4f19896848cf`)

Each run folder holds `environment.json` (versions, hashes, settings).

## What it says

- **No result changed.** The problems reported as #7615 and #12944 (Multica) and #3732 (oh-my-hermes) stay fixed in our tests.
- Multica: after a timeout the old agent and its children, and after a kill and restart of the daemon the old agent, were stopped before step B started again.
- oh-my-hermes: after the coordinator is killed, only the unfinished step B starts again; finished step A does not. In `hd.f7` our older script
  then stops at 1 of 4 steps and the run says so, without claiming success (`REFUSED_OK`). In `hd.f7.follow` the script follows the reply and the run completes.
