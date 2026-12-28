# Reruns of December 24, 2026

**All 34 runs listed here are trial runs, separate from round 2.** They are not among its 241 counted runs and change nothing in
`results/round2.md` or `records/round2.jsonl`. Scripted worker, no model, one Mac (macOS arm64), three runs per fault cell and
one run without a fault per system. Three runs show that something happened; they are not a rate.

The question was whether selected failures are still there in newer releases. The checker is the one of round 2, unchanged.

| System | Cell | Verdict | Runs (UTC time) |
|---|---|---|---|
| Multica v0.17.2 | no fault | PASS 1/1 | [094305Z](../../runs/r2-latest-multica-v0.17.2-multica-none-check-20261224T094305Z) |
| Multica v0.17.2 | F2, children in their own group and own session | PASS 3/3 | [094411Z](../../runs/r2-latest-multica-v0.17.2-multica-f2-check-20261224T094411Z), [094513Z](../../runs/r2-latest-multica-v0.17.2-multica-f2-check-20261224T094513Z), [094615Z](../../runs/r2-latest-multica-v0.17.2-multica-f2-check-20261224T094615Z) |
| Multica v0.17.2 | F2, the same plus a plain child | PASS 3/3 | [094718Z](../../runs/r2-latest-multica-v0.17.2-multica-f2-check-20261224T094718Z), [094820Z](../../runs/r2-latest-multica-v0.17.2-multica-f2-check-20261224T094820Z), [094922Z](../../runs/r2-latest-multica-v0.17.2-multica-f2-check-20261224T094922Z) |
| Hermes Agent v1.1.0 | no fault | PASS 1/1 | [095236Z](../../runs/r2-latest-hk-v1.1.0-q-none-check-20261224T095236Z) |
| Hermes Agent v1.1.0 | F2, children in their own group and own session | FAIL 3/3 | [095351Z](../../runs/r2-latest-hk-v1.1.0-q-f2-check-20261224T095351Z), [095519Z](../../runs/r2-latest-hk-v1.1.0-q-f2-check-20261224T095519Z), [095647Z](../../runs/r2-latest-hk-v1.1.0-q-f2-check-20261224T095647Z) |
| Hermes Agent v1.1.0 | F2, the same plus a plain child | FAIL 3/3 | [095813Z](../../runs/r2-latest-hk-v1.1.0-q-f2-check-20261224T095813Z), [095950Z](../../runs/r2-latest-hk-v1.1.0-q-f2-check-20261224T095950Z), [100122Z](../../runs/r2-latest-hk-v1.1.0-q-f2-check-20261224T100122Z) |
| Puppetmaster 1.57.0 | `pm.none` | PASS 1/1 | [100202Z](../../rechecks/2026-12-24/r2-recheck-dec24.v1.57.0.pm.none-puppetmaster-none-20261224T100202Z) |
| Puppetmaster 1.57.0 | `pm.f16` | FAIL 3/3 | [100239Z](../../rechecks/2026-12-24/r2-recheck-dec24.v1.57.0.pm.f16-puppetmaster-f16-20261224T100239Z), [100711Z](../../rechecks/2026-12-24/r2-recheck-dec24.v1.57.0.pm.f16-puppetmaster-f16-20261224T100711Z), [101143Z](../../rechecks/2026-12-24/r2-recheck-dec24.v1.57.0.pm.f16-puppetmaster-f16-20261224T101143Z) |
| Puppetmaster 1.57.0 | `pm.f19.retry` | FAIL 3/3 | [100236Z](../../rechecks/2026-12-24/r2-recheck-dec24.v1.57.0.pm.f19.retry-puppetmaster-f19-retry-20261224T100236Z), [100237Z](../../rechecks/2026-12-24/r2-recheck-dec24.v1.57.0.pm.f19.retry-puppetmaster-f19-retry-20261224T100237Z), [100238Z](../../rechecks/2026-12-24/r2-recheck-dec24.v1.57.0.pm.f19.retry-puppetmaster-f19-retry-20261224T100238Z) |
| Paperclip 2026.1221.0 | `pc.none` | PASS 1/1 | [100204Z](../../rechecks/2026-12-24/r2-recheck-dec24.v2026.1221.0.pc.none-paperclip-none-20261224T100204Z) |
| Paperclip 2026.1221.0 | `pc.f16.limit` | FAIL 3/3 | [104637Z](../../rechecks/2026-12-24/r2-recheck-dec24.v2026.1221.0.pc.f16.limit-paperclip-f16-limit-20261224T104637Z), [110327Z](../../rechecks/2026-12-24/r2-recheck-dec24.v2026.1221.0.pc.f16.limit-paperclip-f16-limit-20261224T110327Z), [111118Z](../../rechecks/2026-12-24/r2-recheck-dec24.v2026.1221.0.pc.f16.limit-paperclip-f16-limit-20261224T111118Z) |
| Paperclip 2026.1221.0 | `pc.f17.limit` | FAIL 3/3 | [101217Z](../../rechecks/2026-12-24/r2-recheck-dec24.v2026.1221.0.pc.f17.limit-paperclip-f17-limit-20261224T101217Z), [101426Z](../../rechecks/2026-12-24/r2-recheck-dec24.v2026.1221.0.pc.f17.limit-paperclip-f17-limit-20261224T101426Z), [101635Z](../../rechecks/2026-12-24/r2-recheck-dec24.v2026.1221.0.pc.f17.limit-paperclip-f17-limit-20261224T101635Z) |
| Paperclip 2026.1221.0 | `pc.f16.graceful` | PASS 3/3 | [102512Z](../../rechecks/2026-12-24/r2-recheck-dec24.v2026.1221.0.pc.f16.graceful-paperclip-f16-graceful-20261224T102512Z), [103221Z](../../rechecks/2026-12-24/r2-recheck-dec24.v2026.1221.0.pc.f16.graceful-paperclip-f16-graceful-20261224T103221Z), [103930Z](../../rechecks/2026-12-24/r2-recheck-dec24.v2026.1221.0.pc.f16.graceful-paperclip-f16-graceful-20261224T103930Z) |
| Paperclip 2026.1221.0 | `pc.f17.graceful` | PASS 3/3 | [101844Z](../../rechecks/2026-12-24/r2-recheck-dec24.v2026.1221.0.pc.f17.graceful-paperclip-f17-graceful-20261224T101844Z), [102053Z](../../rechecks/2026-12-24/r2-recheck-dec24.v2026.1221.0.pc.f17.graceful-paperclip-f17-graceful-20261224T102053Z), [102303Z](../../rechecks/2026-12-24/r2-recheck-dec24.v2026.1221.0.pc.f17.graceful-paperclip-f17-graceful-20261224T102303Z) |

What the faults are:

- **F2:** the worker's child processes outlive its time limit. Multica's daemon stopped them before the retry. On Hermes the
  children that had left the worker's process group ran on beside the retry; the worker itself and the plain child were stopped.
  `child_stop.json` in each F2 folder says which process ended when.
- **`pm.f16`:** the worker's runtime is killed and its shell command stays. The command was still alive at the end of the watch
  (270, 270 and 32 s after B started), past its 30 s limit.
- **`pm.f19.retry`:** `retry(2)` promises more attempts after a failure. B was started once, three starts were expected.
- **`pc.f16.limit`, `pc.f17.limit`:** the server is killed (SIGKILL) and started again while B runs with a 20 s limit. In F16 B
  hangs and was still alive after 1000, 459 and 459 s; in F17 it finishes by itself after 75 s (37 s allowed, with grace).
- **`pc.*.graceful`:** the same with SIGTERM. The shutdown itself ended the worker about 1 s in, so these runs do not show that the time
  limit survives a restart.

Not tested: Linux, a real agent, and for F2 the hard cases (a parent that exits at once, a child with a cleared environment).

Reading the folders:

- The F2 folders are in `runs/`, the others here, in `rechecks/2026-12-24/`. `run.json` says `"counted": false` in all of them.
  It also says `"visibility": "private"`, as when they were made.
- `harness_commit` 85a37810239f in the Puppetmaster and Paperclip runs is a local commit; the same change is in this
  branch under another hash ("adapters: optional pins file"). On top of 884f9de it only let the adapters take the pinned version
  from a file (`FAULT_LAB_PINS`) and made the Puppetmaster adapter refuse a build that is not the pinned one. Without that file the adapters still pin the round-2 versions.
