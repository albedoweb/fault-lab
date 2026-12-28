# Newer releases, December 25, 2026 (UTC)

**All 43 runs here are trial runs, separate from round 2 and not counted.** Scripted worker, no model, one Mac (macOS arm64). A few
runs show that something happened; they are not a rate. The checker is the one of round 2, unchanged.

The question was whether the results for the reported problems are the same on four newer releases.

| System | Cell | Verdict | What happened | Runs (UTC time) |
|---|---|---|---|---|
| Puppetmaster 1.57.5 | `pm.none` | PASS 1/1 | no fault | [030344Z](r2-recheck-dec24b.v1.57.5.pm.none-puppetmaster-none-20261225T030344Z) |
| Puppetmaster 1.57.5 | `pm.f19.retry` | PASS 3/3 | B started 3 times, the job failed | [030346Z](r2-recheck-dec24b.v1.57.5.pm.f19.retry-puppetmaster-f19-retry-20261225T030346Z), [030348Z](r2-recheck-dec24b.v1.57.5.pm.f19.retry-puppetmaster-f19-retry-20261225T030348Z), [030351Z](r2-recheck-dec24b.v1.57.5.pm.f19.retry-puppetmaster-f19-retry-20261225T030351Z) |
| Puppetmaster 1.57.5 | `pm.f18.key-retry` | PASS 3/3 | B started twice, the job completed | [030354Z](r2-recheck-dec24b.v1.57.5.pm.f18.key-retry-puppetmaster-f18-key-retry-20261225T030354Z), [030356Z](r2-recheck-dec24b.v1.57.5.pm.f18.key-retry-puppetmaster-f18-key-retry-20261225T030356Z), [030359Z](r2-recheck-dec24b.v1.57.5.pm.f18.key-retry-puppetmaster-f18-key-retry-20261225T030359Z) |
| Puppetmaster 1.57.5 | `pm.f16` | REFUSED_OK 11/11 | the command ended with its worker; 2 runs had B first (see below) | [030401Z](r2-recheck-dec24b.v1.57.5.pm.f16-puppetmaster-f16-20261225T030401Z), [030434Z](r2-recheck-dec24b.v1.57.5.pm.f16-puppetmaster-f16-20261225T030434Z), [030507Z](r2-recheck-dec24b.v1.57.5.pm.f16-puppetmaster-f16-20261225T030507Z), [030715Z](r2-recheck-dec24b.v1.57.5.pm.f16-puppetmaster-f16-20261225T030715Z), [030835Z](r2-recheck-dec24b.v1.57.5.pm.f16-puppetmaster-f16-20261225T030835Z), [030908Z](r2-recheck-dec24b.v1.57.5.pm.f16-puppetmaster-f16-20261225T030908Z), [030941Z](r2-recheck-dec24b.v1.57.5.pm.f16-puppetmaster-f16-20261225T030941Z), [031014Z](r2-recheck-dec24b.v1.57.5.pm.f16-puppetmaster-f16-20261225T031014Z), [031048Z](r2-recheck-dec24b.v1.57.5.pm.f16-puppetmaster-f16-20261225T031048Z), [031121Z](r2-recheck-dec24b.v1.57.5.pm.f16-puppetmaster-f16-20261225T031121Z), [031154Z](r2-recheck-dec24b.v1.57.5.pm.f16-puppetmaster-f16-20261225T031154Z) |
| Puppetmaster 1.57.5 | `pm.f16.scoped` | REFUSED_OK 4/4 | the same | [030540Z](r2-recheck-dec24b.v1.57.5.pm.f16.scoped-puppetmaster-f16-scoped-20261225T030540Z), [030614Z](r2-recheck-dec24b.v1.57.5.pm.f16.scoped-puppetmaster-f16-scoped-20261225T030614Z), [030647Z](r2-recheck-dec24b.v1.57.5.pm.f16.scoped-puppetmaster-f16-scoped-20261225T030647Z), [030802Z](r2-recheck-dec24b.v1.57.5.pm.f16.scoped-puppetmaster-f16-scoped-20261225T030802Z) |
| Multica v0.17.3 | no fault | PASS 1/1 |  | [031333Z](r2-latest-multica-v0.17.3-multica-none-check-20261225T031333Z) |
| Multica v0.17.3 | F2, children in their own group and own session; then the same plus a plain child | PASS 3/3 and 3/3 | the daemon stopped all children before the retry | [031438Z](r2-latest-multica-v0.17.3-multica-f2-check-20261225T031438Z), [031541Z](r2-latest-multica-v0.17.3-multica-f2-check-20261225T031541Z), [031643Z](r2-latest-multica-v0.17.3-multica-f2-check-20261225T031643Z), [031745Z](r2-latest-multica-v0.17.3-multica-f2-check-20261225T031745Z), [031848Z](r2-latest-multica-v0.17.3-multica-f2-check-20261225T031848Z), [031950Z](r2-latest-multica-v0.17.3-multica-f2-check-20261225T031950Z) |
| Multica v0.17.3 | F7b, daemon killed and restarted | PASS 3/3 | the new daemon stopped the old agent before the retry | [032053Z](r2-latest-multica-v0.17.3-multica-f7b-check-20261225T032053Z), [032155Z](r2-latest-multica-v0.17.3-multica-f7b-check-20261225T032155Z), [032258Z](r2-latest-multica-v0.17.3-multica-f7b-check-20261225T032258Z) |
| Hermes Agent v1.1.1 | no fault | PASS 1/1 |  | [032440Z](r2-latest-hk-v1.1.1-q-none-check-20261225T032440Z) |
| Hermes Agent v1.1.1 | F2, children in their own group and own session; then the same plus a plain child | FAIL 3/3 and 3/3 | the children that had left the group ran on beside the retry | [032601Z](r2-latest-hk-v1.1.1-q-f2-check-20261225T032601Z), [032729Z](r2-latest-hk-v1.1.1-q-f2-check-20261225T032729Z), [032858Z](r2-latest-hk-v1.1.1-q-f2-check-20261225T032858Z), [033026Z](r2-latest-hk-v1.1.1-q-f2-check-20261225T033026Z), [033154Z](r2-latest-hk-v1.1.1-q-f2-check-20261225T033154Z), [033320Z](r2-latest-hk-v1.1.1-q-f2-check-20261225T033320Z) |
| OpenWorker 0.1.0-beta.10 | no fault | PASS 1/1 |  | [033637Z](r2-latest-openworker-0.1.0-beta.10-none-stamp-20261225T033637Z) |
| OpenWorker 0.1.0-beta.10 | F10, model answers in 2 s, person in 60 s | PASS 3/3, **but the reported wait problem is there 3/3** | the lead made 28, 28 and 27 calls in the 60 s; 45, 45 and 44 of 100 model calls used | [033645Z](r2-latest-openworker-0.1.0-beta.10-f10-stamp-20261225T033645Z), [033812Z](r2-latest-openworker-0.1.0-beta.10-f10-stamp-20261225T033812Z), [033940Z](r2-latest-openworker-0.1.0-beta.10-f10-stamp-20261225T033940Z) |

**Correction, December 28, 2026:** the "wait problem" in the last row, and what this page says about #1074 below, was a
mistake of my scripted lead, not of OpenWorker. See [amendments.md](../../amendments.md#2026-12-28-openworker-1074-my-mistake).

## Compared with the releases checked before

- Puppetmaster, against 1.57.3: no difference in these cells. #331 and #332 stay fixed in our tests. `orchestrator.py` is the same file.
- Multica, against v0.17.2 (F2) and v0.17.1 (F7b): no difference. #7615 and #12944 stay fixed in our tests. The process cleanup code
  (`server/pkg/agent/run_scope*.go`) and `server/internal/daemon/leftover_agents.go` are the same as in v0.17.2.
- Hermes Agent, against v1.1.0: no difference. [#77862](https://github.com/NousResearch/hermes-agent/issues/77862) is open.
  `hermes_cli/kanban_db_dispatch.py` and `hermes_cli/cli_single_query.py` are the same files; the timeout signals one process (lines 663, 667).
- OpenWorker: #1074 was last run on 0.1.0-beta.6; beta.10 behaves the same. npm publishes no source commit. In `andrewyng/openworker`
  at `388767af406c` (the merge of the beta.10 work) the wait and wake code in `harness/runtime/src/agent_team.rs` (lines 1228-1349)
  and `terminal()` in `store.rs` are as at `83dc779`. [#1074](https://github.com/andrewyng/openworker/issues/1074) is open.
  **Correction, December 28, 2026:** "beta.10 behaves the same" means that my script made the same mistake there.
  I closed #1074 on December 28. See
  [amendments.md](../../amendments.md#2026-12-28-openworker-1074-my-mistake).

Commits run: Multica `3c2aec8b4c03`, Hermes Agent `4f19896848cf`. Puppetmaster is the PyPI wheel, its hash equal to PyPI's
(`adapters/recheck-pm-1575-pins.json`). OpenWorker is the npm package.

## Times

- **Multica F2:** the worker and all children were gone 19.9-20.0 s after the worker started; the retry started at 20.1 s. **F7b:** the old
  agent was stopped about 0.2 s before the retry started (`old_agent_stop.json`).
- **Hermes F2:** the worker (and the plain child) were gone 13.2-13.8 s after it started, the retry started at 18.9-19.5 s. The two other
  children lived 59-62 s, until the harness stopped them (`child_stop.json`).
- **`pm.f16` and `pm.f16.scoped`:** the orphaned command was gone 0.03-0.35 s after the worker was killed (a watcher looked about every
  0.1 s); the job ended within 0.5 s of the kill. The first process that wrote to the ledger was B in two runs of each cell; in one of the
  `pm.f16` pair and in both `scoped` ones no other run was going on.

## Reading the folders

- `run.json` says `"counted": false` in all of them, and `"visibility": "private"`, as when they were made.
- [`journal.jsonl`](journal.jsonl) is the record of the Puppetmaster driver. `b_cmd_gone_after_s` there is counted from the start of the
  command; the time of the kill is in each `driver.json`.
- **A driver mistake, all runs kept.** The first planned batch of 13 Puppetmaster runs was followed by an extra `pm.f16` run that was
  started about 5 s before the last `pm.f16.scoped` run had ended. The two are `...030647Z` (scoped) and `...030715Z` (`pm.f16`). Both
  were then repeated alone. In the journal, the line of `...030715Z` (the 14th) names the folder of `...030647Z`; its times are right.
- **Extra runs.** In the first three `pm.f16` runs A always started first, so the case that failed in 1.57.2 (B first) was not tried.
  Besides the overlapped run, 7 more `pm.f16` runs were made until B was first once, and 1 more `pm.f16.scoped`. All are listed.

## Not tested

Linux, a real agent or model, and for F2 the hard cases (a parent that exits at once, a child with a cleared environment). For
OpenWorker, what a real model does when the wait returns. For Puppetmaster, a worker killed between the start of its command and the
record of it, and the case that the supervisor is killed too.
