# The part of the plan about `die`

Copied word for word from the plan for a larger batch of tests. That plan is in my local repository, on a branch that is not
public, because it also covers cases whose records are not published. By that repository this part was committed on December 25,
2026, at 18:05 UTC (`a7a55f54`); the first run in this folder started at 20:26 UTC. You cannot check the commit time from here.

The third part belongs to a group of cases; `chk`, `retry` and `nobound` are other cases of it. "Bench" is the test scripts.

## Promises used

- P1 [how-gas-city-works](https://github.com/gastownhall/gascity/blob/v1.5.3/docs/getting-started/how-gas-city-works.md):
  "if an agent dies, its beads stay open and a fresh agent picks up the same work"; "holds each step back until its
  dependencies close, retries what fails".
- P3 [health-patrol.md](https://github.com/gastownhall/gascity/blob/v1.5.3/engdocs/architecture/health-patrol.md): "When
  an agent exceeds `max_restarts` within `restart_window`, it enters quarantine. The controller stops attempting to
  restart it until the window expires." Defaults 5 and 1h
  ([config.md](https://github.com/gastownhall/gascity/blob/v1.5.3/docs/reference/config.md)).

## The case

- `die` (default `max_restarts = 5`): every worker that takes B SIGKILLs itself at 25 s. The bench stops at 15 starts
  or 20 minutes. PASS: no more than 6 starts, then none for 10 minutes. FAIL: a 7th start (more than 5 restarts within
  the hour). Else UNCLEAR. A stop by the bench is reported as "no bound seen up to N", never as "infinite".
- Promise: P1, P3, P5. Prediction: `chk` PASS, `retry` PASS, `nobound` PASS; `die` FAIL: quarantine counts restarts of
  one agent name, and a pool makes a new session each time.
- Broken system: a 4th start (chk, retry), D started, workflow closed with pass, a 7th start (die).
