# Hermes kanban with the default dispatch interval of 60 s: trials, December 29, 2026 (UTC)

**These are trial runs, not counted, and not part of round 1 or round 2.** Scripted worker, no model, one Mac. One run a case. A
few runs show that something happens; they are not a rate.

All my Hermes kanban runs behind the cards used `kanban.dispatch_interval_seconds: 1`, which I set. Hermes's default is 60. Does a
result depend on my setting?

## Set-up

- Hermes Agent v1.1.1 (commit `4f198968`). The counted records are on v0.23.0 (round 1) and v1.0.8 (round 2): those versions
  were not tried at 60 s.
- One change in a copy of the adapter, [`adapter-stop-rule.diff`](adapter-stop-rule.diff): at an interval above 1 s a run may end
  only after 3 intervals + 15 s (195 s) with no new board event and no new ledger line. Timers longer than that were not watched.
- The other settings are those of the case. The gateway's log shows the interval: [`dispatcher-interval.txt`](dispatcher-interval.txt).

## Result

20 cases were tried at 60 s. 19 gave the same verdict as the counted runs (for F6: as the later runs of the card). F7 did not.

| Tried at 60 s | Same verdict |
|---|---|
| F1, F8, F9 (check) | yes, PASS |
| F2 (round 1, check; round 2, `hk.f2` and `hk.f2.plain`) | yes, FAIL |
| F3, F4a, F4b (direct and stamp) | yes, FAIL |
| F6 (check) | yes, FAIL |
| F13a (check, direct, stamp), F13b, F13c, F14 (check) | yes, UNENFORCED |
| F7 (check) | **no**: PASS in the counted runs, FAIL here |

Not tried at 60 s, 9 cases: F3, F4a and F4b with the check reviewer, F5a, F5b, F10, F11, F12a, F12b.
The three controls without a fault (check, direct, stamp) passed at 60 s.

- **F7.** The gateway was killed 0.07 s after step A had written its file and before A had handed its card in, so A ran again. The
  same happened in one run at 1 s on v1.1.2 (0.20 s after the write), which is here as well. So the moment of the kill decides, not
  the interval. The run at 1 s on v1.1.1, also here, passed. The counted F7 runs did not hit this moment.
- **F2, time.** The verdict is the same. After a time limit of 20 s the second start of B came 58 to 60 s after the first at an
  interval of 60 s, and 13 to 19 s after it in the counted runs at 1 s: the limit is enforced when the dispatcher ticks.

## The runs in `runs/`

The 23 runs at 60 s (20 cases and 3 controls) and two F7 runs at 1 s. Other runs at 1 s on v1.1.1 were made for comparison and are
not published here; nothing on the cards rests on them.

In the prompts, local date and time texts show my time zone: I replaced them by `<local time removed>`. So the `prompt_sha256` of
such a prompt in `ledger.jsonl` does not match the file. The run on v1.1.2 says `"visibility": "private"` in its `run.json`, the
default of round 2; it is public by this folder.
