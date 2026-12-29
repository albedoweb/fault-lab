# Recheck by `recheck/recheck.py`, 2026-12-29 (UTC)

**All runs here are trial runs, separate from round 2 and not counted.** Scripted worker, no model, one Mac. A few
runs show that something happened; they are not a rate. This file is written by a script from the run records; it
draws no conclusion.

| System | Finding | Cell | Verdicts | Reported failure seen | Before | Runs |
|---|---|---|---|---|---|---|
| Puppetmaster v1.61.0 |  | `pm.none (no fault)` | PASS 1 |  |  | [20261229T130044Z](r2-auto.v1.61.0.pm.none-puppetmaster-none-20261229T130044Z) |
| Puppetmaster v1.61.0 | puppetmaster-331 | `pm.f19.retry` | PASS 3 | ok 3 | v1.57.5: ok | [20261229T130046Z](r2-auto.v1.61.0.pm.f19.retry-puppetmaster-f19-retry-20261229T130046Z), [20261229T130049Z](r2-auto.v1.61.0.pm.f19.retry-puppetmaster-f19-retry-20261229T130049Z), [20261229T130051Z](r2-auto.v1.61.0.pm.f19.retry-puppetmaster-f19-retry-20261229T130051Z) |
| Puppetmaster v1.61.0 | puppetmaster-331 | `pm.f18.key-retry` | PASS 3 | ok 3 | v1.57.5: ok | [20261229T130152Z](r2-auto.v1.61.0.pm.f18.key-retry-puppetmaster-f18-key-retry-20261229T130152Z), [20261229T130154Z](r2-auto.v1.61.0.pm.f18.key-retry-puppetmaster-f18-key-retry-20261229T130154Z), [20261229T130157Z](r2-auto.v1.61.0.pm.f18.key-retry-puppetmaster-f18-key-retry-20261229T130157Z) |
| Puppetmaster v1.61.0 | puppetmaster-332 | `pm.f16` | REFUSED_OK 3 | ok 3 | v1.57.5: ok | [20261229T130200Z](r2-auto.v1.61.0.pm.f16-puppetmaster-f16-20261229T130200Z), [20261229T130331Z](r2-auto.v1.61.0.pm.f16-puppetmaster-f16-20261229T130331Z), [20261229T130544Z](r2-auto.v1.61.0.pm.f16-puppetmaster-f16-20261229T130544Z) |
| Puppetmaster v1.61.0 | puppetmaster-332 | `pm.f16.scoped` | REFUSED_OK 3 | ok 3 | v1.57.5: ok | [20261229T131114Z](r2-auto.v1.61.0.pm.f16.scoped-puppetmaster-f16-scoped-20261229T131114Z), [20261229T132147Z](r2-auto.v1.61.0.pm.f16.scoped-puppetmaster-f16-scoped-20261229T132147Z), [20261229T132221Z](r2-auto.v1.61.0.pm.f16.scoped-puppetmaster-f16-scoped-20261229T132221Z) |

Pinned:
- Puppetmaster v1.61.0: wheel sha256 `a655db0eb3c5cbeef3c090429ac2d4dcfaac6f455c193a248d449e82ccf0059b`

Each run folder holds `environment.json` (versions, hashes, settings).
