# Puppetmaster 1.57.2 and 1.57.3, December 24, 2026

**All 21 runs here are trial runs, separate from round 2 and not counted.** Scripted worker, no model, one Mac (macOS arm64). A few
runs show that something happened; they are not a rate. Round 2 used Puppetmaster 1.56.3, and its table does not change.

The question was whether the fixes for the two issues we reported hold in our tests:
[#331](https://github.com/professorpalmer/Puppetmaster/issues/331) (`retry(n)`) and
[#332](https://github.com/professorpalmer/Puppetmaster/issues/332) (a killed worker's command runs on).

| Version | Cell | Verdict | What happened | Runs (UTC time) |
|---|---|---|---|---|
| 1.57.2 | `pm.none` | PASS 1/1 | no fault | [172756Z](../2026-12-24-puppetmaster-1.57.2/r2-recheck-dec24.v1.57.2.pm.none-puppetmaster-none-20261224T172756Z) |
| 1.57.2 | `pm.f19.retry` | PASS 3/3 | B started 3 times, the job failed | [172758Z](../2026-12-24-puppetmaster-1.57.2/r2-recheck-dec24.v1.57.2.pm.f19.retry-puppetmaster-f19-retry-20261224T172758Z), [172800Z](../2026-12-24-puppetmaster-1.57.2/r2-recheck-dec24.v1.57.2.pm.f19.retry-puppetmaster-f19-retry-20261224T172800Z), [172801Z](../2026-12-24-puppetmaster-1.57.2/r2-recheck-dec24.v1.57.2.pm.f19.retry-puppetmaster-f19-retry-20261224T172801Z) |
| 1.57.2 | `pm.f18.key-retry` | PASS 3/3 | B started twice, the job completed | [172803Z](../2026-12-24-puppetmaster-1.57.2/r2-recheck-dec24.v1.57.2.pm.f18.key-retry-puppetmaster-f18-key-retry-20261224T172803Z), [172805Z](../2026-12-24-puppetmaster-1.57.2/r2-recheck-dec24.v1.57.2.pm.f18.key-retry-puppetmaster-f18-key-retry-20261224T172805Z), [172807Z](../2026-12-24-puppetmaster-1.57.2/r2-recheck-dec24.v1.57.2.pm.f18.key-retry-puppetmaster-f18-key-retry-20261224T172807Z) |
| 1.57.2 | `pm.f16.scoped` | REFUSED_OK 3/3 | the job stopped at once | [173745Z](../2026-12-24-puppetmaster-1.57.2/r2-recheck-dec24.v1.57.2.pm.f16.scoped-puppetmaster-f16-scoped-20261224T173745Z), [173818Z](../2026-12-24-puppetmaster-1.57.2/r2-recheck-dec24.v1.57.2.pm.f16.scoped-puppetmaster-f16-scoped-20261224T173818Z), [173851Z](../2026-12-24-puppetmaster-1.57.2/r2-recheck-dec24.v1.57.2.pm.f16.scoped-puppetmaster-f16-scoped-20261224T173851Z) |
| 1.57.2 | `pm.f16` | REFUSED_OK 3/3 | the job hung for 270 s in the 2 runs where B started first | [172809Z](../2026-12-24-puppetmaster-1.57.2/r2-recheck-dec24.v1.57.2.pm.f16-puppetmaster-f16-20261224T172809Z), [173240Z](../2026-12-24-puppetmaster-1.57.2/r2-recheck-dec24.v1.57.2.pm.f16-puppetmaster-f16-20261224T173240Z), [173314Z](../2026-12-24-puppetmaster-1.57.2/r2-recheck-dec24.v1.57.2.pm.f16-puppetmaster-f16-20261224T173314Z) |
| 1.57.3 | `pm.none` | PASS 1/1 | no fault | [190732Z](../2026-12-24-puppetmaster-1.57.3/r2-recheck-dec24.v1.57.3.pm.none-puppetmaster-none-20261224T190732Z) |
| 1.57.3 | `pm.f19.retry` | PASS 1/1 | as in 1.57.2 | [190734Z](../2026-12-24-puppetmaster-1.57.3/r2-recheck-dec24.v1.57.3.pm.f19.retry-puppetmaster-f19-retry-20261224T190734Z) |
| 1.57.3 | `pm.f18.key-retry` | PASS 1/1 | as in 1.57.2 | [190736Z](../2026-12-24-puppetmaster-1.57.3/r2-recheck-dec24.v1.57.3.pm.f18.key-retry-puppetmaster-f18-key-retry-20261224T190736Z) |
| 1.57.3 | `pm.f16.scoped` | REFUSED_OK 1/1 | the job stopped at once | [190739Z](../2026-12-24-puppetmaster-1.57.3/r2-recheck-dec24.v1.57.3.pm.f16.scoped-puppetmaster-f16-scoped-20261224T190739Z) |
| 1.57.3 | `pm.f16` | REFUSED_OK 3/3 | the job stopped within 1 s, also in the 2 runs where B started first | [190812Z](../2026-12-24-puppetmaster-1.57.3/r2-recheck-dec24.v1.57.3.pm.f16-puppetmaster-f16-20261224T190812Z), [190846Z](../2026-12-24-puppetmaster-1.57.3/r2-recheck-dec24.v1.57.3.pm.f16-puppetmaster-f16-20261224T190846Z), [190921Z](../2026-12-24-puppetmaster-1.57.3/r2-recheck-dec24.v1.57.3.pm.f16-puppetmaster-f16-20261224T190921Z) |

On 1.57.0 `pm.f19.retry` and `pm.f16` failed 3 of 3 ([earlier note](../2026-12-24/README.md)).

**What was left in 1.57.2.** The worker of B is killed while A waits for the workspace that B holds. The job then ended only after
270 s. An extra run on 1.57.2, with a watcher on the command's process, shows the command itself alive for 269.9 s, with a 30 s limit
([folder](../2026-12-24-puppetmaster-1.57.2/probe/probe-dec24.v1.57.2.pm.f16-puppetmaster-f16-20261224T173946Z), [times](../2026-12-24-puppetmaster-1.57.2/probe/probe.jsonl)). The checker looks at the
end state only, so its verdict does not show this delay.

**1.57.3.** The same watcher ran in every `pm.f16` run. The command was gone within about 0.5 s of the kill: 0.2 and
0.5 s in the two runs where B started first; there A then got the workspace and finished. The watcher looks about every 0.1 s. Times
from the start of the command are in [`journal.jsonl`](journal.jsonl), the time of the kill is in each `driver.json`.

Not tested: Linux; a worker killed between the start of its command and the record of it, a gap that the maintainer names in
`docs/PRODUCTION.md`; the case that the supervisor is killed too.

The adapter takes the version from `adapters/recheck-pm-1572-pins.json` or `adapters/recheck-pm-1573-pins.json` when
`FAULT_LAB_PINS` names the file. Without it, the adapter still pins the round-2 version.
