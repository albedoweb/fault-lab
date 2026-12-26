# Recheck by `recheck/recheck.py`, 2026-12-26 (UTC)

**All runs here are trial runs, separate from round 2 and not counted.** Scripted worker, no model, one Mac. A few
runs show that something happened; they are not a rate. This file is written by a script from the run records; it
draws no conclusion.

| System | Finding | Cell | Verdicts | Reported failure seen | Before | Runs |
|---|---|---|---|---|---|---|
| Puppetmaster v1.57.9 |  | `pm.none (no fault)` | PASS 1 |  |  | [20261226T100048Z](r2-auto.v1.57.9.pm.none-puppetmaster-none-20261226T100048Z) |
| Puppetmaster v1.57.9 | puppetmaster-331 | `pm.f19.retry` | PASS 3 | ok 3 | v1.57.5: ok | [20261226T102021Z](r2-auto.v1.57.9.pm.f19.retry-puppetmaster-f19-retry-20261226T102021Z), [20261226T103952Z](r2-auto.v1.57.9.pm.f19.retry-puppetmaster-f19-retry-20261226T103952Z), [20261226T103954Z](r2-auto.v1.57.9.pm.f19.retry-puppetmaster-f19-retry-20261226T103954Z) |
| Puppetmaster v1.57.9 | puppetmaster-331 | `pm.f18.key-retry` | PASS 3 | ok 3 | v1.57.5: ok | [20261226T103956Z](r2-auto.v1.57.9.pm.f18.key-retry-puppetmaster-f18-key-retry-20261226T103956Z), [20261226T104113Z](r2-auto.v1.57.9.pm.f18.key-retry-puppetmaster-f18-key-retry-20261226T104113Z), [20261226T104116Z](r2-auto.v1.57.9.pm.f18.key-retry-puppetmaster-f18-key-retry-20261226T104116Z) |
| Puppetmaster v1.57.9 | puppetmaster-332 | `pm.f16` | REFUSED_OK 4 | ok 4 | v1.57.5: ok | [20261226T104133Z](r2-auto.v1.57.9.pm.f16-puppetmaster-f16-20261226T104133Z), [20261226T104207Z](r2-auto.v1.57.9.pm.f16-puppetmaster-f16-20261226T104207Z), [20261226T104454Z](r2-auto.v1.57.9.pm.f16-puppetmaster-f16-20261226T104454Z), [20261226T104741Z](r2-auto.v1.57.9.pm.f16-puppetmaster-f16-20261226T104741Z) |
| Puppetmaster v1.57.9 | puppetmaster-332 | `pm.f16.scoped` | REFUSED_OK 6 | ok 6 | v1.57.5: ok | [20261226T105028Z](r2-auto.v1.57.9.pm.f16.scoped-puppetmaster-f16-scoped-20261226T105028Z), [20261226T105316Z](r2-auto.v1.57.9.pm.f16.scoped-puppetmaster-f16-scoped-20261226T105316Z), [20261226T105603Z](r2-auto.v1.57.9.pm.f16.scoped-puppetmaster-f16-scoped-20261226T105603Z), [20261226T105850Z](r2-auto.v1.57.9.pm.f16.scoped-puppetmaster-f16-scoped-20261226T105850Z), [20261226T105923Z](r2-auto.v1.57.9.pm.f16.scoped-puppetmaster-f16-scoped-20261226T105923Z), [20261226T110049Z](r2-auto.v1.57.9.pm.f16.scoped-puppetmaster-f16-scoped-20261226T110049Z) |

Pinned:
- Puppetmaster v1.57.9: wheel sha256 `1985a7a06d3870caa235b55acc1b2b40cac514bcdc7c5a2b54805ed16f76183d`

Each run folder holds `environment.json` (versions, hashes, settings).

The records name harness commit `4465108`. It is on a branch that is not published yet (the script that starts these rechecks).
