# Recheck by `recheck/recheck.py`, 2026-12-29 (UTC)

**All runs here are trial runs, separate from round 2 and not counted.** Scripted worker, no model, one Mac. A few
runs show that something happened; they are not a rate. This file is written by a script from the run records; it
draws no conclusion.

| System | Finding | Cell | Verdicts | Reported failure seen | Before | Runs |
|---|---|---|---|---|---|---|
| Puppetmaster v1.60.0 |  | `pm.none (no fault)` | PASS 1 |  |  | [20261229T001334Z](r2-auto.v1.60.0.pm.none-puppetmaster-none-20261229T001334Z) |
| Puppetmaster v1.60.0 | puppetmaster-331 | `pm.f19.retry` | PASS 3 | ok 3 | v1.57.5: ok | [20261229T001337Z](r2-auto.v1.60.0.pm.f19.retry-puppetmaster-f19-retry-20261229T001337Z), [20261229T001341Z](r2-auto.v1.60.0.pm.f19.retry-puppetmaster-f19-retry-20261229T001341Z), [20261229T001343Z](r2-auto.v1.60.0.pm.f19.retry-puppetmaster-f19-retry-20261229T001343Z) |
| Puppetmaster v1.60.0 | puppetmaster-331 | `pm.f18.key-retry` | PASS 3 | ok 3 | v1.57.5: ok | [20261229T001347Z](r2-auto.v1.60.0.pm.f18.key-retry-puppetmaster-f18-key-retry-20261229T001347Z), [20261229T001350Z](r2-auto.v1.60.0.pm.f18.key-retry-puppetmaster-f18-key-retry-20261229T001350Z), [20261229T001353Z](r2-auto.v1.60.0.pm.f18.key-retry-puppetmaster-f18-key-retry-20261229T001353Z) |
| Puppetmaster v1.60.0 | puppetmaster-332 | `pm.f16` | REFUSED_OK 4 | ok 4 | v1.57.5: ok | [20261229T001356Z](r2-auto.v1.60.0.pm.f16-puppetmaster-f16-20261229T001356Z), [20261229T001430Z](r2-auto.v1.60.0.pm.f16-puppetmaster-f16-20261229T001430Z), [20261229T001504Z](r2-auto.v1.60.0.pm.f16-puppetmaster-f16-20261229T001504Z), [20261229T001538Z](r2-auto.v1.60.0.pm.f16-puppetmaster-f16-20261229T001538Z) |
| Puppetmaster v1.60.0 | puppetmaster-332 | `pm.f16.scoped` | REFUSED_OK 4 | ok 4 | v1.57.5: ok | [20261229T001612Z](r2-auto.v1.60.0.pm.f16.scoped-puppetmaster-f16-scoped-20261229T001612Z), [20261229T001646Z](r2-auto.v1.60.0.pm.f16.scoped-puppetmaster-f16-scoped-20261229T001646Z), [20261229T001720Z](r2-auto.v1.60.0.pm.f16.scoped-puppetmaster-f16-scoped-20261229T001720Z), [20261229T001754Z](r2-auto.v1.60.0.pm.f16.scoped-puppetmaster-f16-scoped-20261229T001754Z) |

Pinned:
- Puppetmaster v1.60.0: wheel sha256 `88ae01898d3a60dc15e8cfa8e8eac38e57690423bd18980ed9a3786ba1fbb1e6`

Each run folder holds `environment.json` (versions, hashes, settings).
