# Multica: the daemon is killed and started again. Is there one worker on the card, and does the card get done?

Written December 29, 2026 (UTC), before any counted run. All runs so far are trials ("calibration"). $0, scripted worker, no
model, one Mac, listeners on 127.0.0.1 only.

**Question.** A person runs Multica. The daemon (it claims work from the server and starts the coding tool) is killed
while a card is being worked on, and started again at once. Is there ever a second worker beside the first, is a late
hand-in of the first one taken, and does the card get done?

"The starter" here is the **daemon**. The server, which keeps the queue, is not killed; that is not covered.

## The promise (v0.18.0; files in the source tree of that tag)
1. `apps/docs/content/docs/daemon-runtimes.mdx:60`: "After a crash, the daemon checks for leftover groups on startup before
   recovering runs."
2. `server/internal/daemon/leftover_agents.go:18-22`: "On macOS and Linux a runtime runs in its own process group, so it
   survives a daemon that is killed or crashes. The next daemon then has the server retry the task, and two agents work in
   one directory [...]. To prevent that, the daemon keeps one file per running group and, on startup, stops what an earlier
   daemon left before it recovers tasks or claims new ones."
3. `apps/docs/content/docs/daemon-runtimes.mdx:126`: "When the daemon starts again, it re-registers its runtimes and reclaims
   runs that did not end cleanly last time."
4. `apps/docs/content/docs/tasks.mdx:93`: "Transient faults — a runtime going briefly offline, a daemon restart [...] — can
   trigger an automatic retry. A regular run executes at most twice by default".
5. `server/pkg/db/queries/task_token.sql:9-11`: "A token authenticates only while its task is live. Terminal task rows never
   return to a live status (retries are new rows), so a token whose task is completed, failed or cancelled is dead".
6. Beside it, not part of a word: `daemon-runtimes.mdx:262`: "When a run ends, the daemon stops every process the run
   started, including processes detached with `&`, `nohup`, or `setsid`". Whether a run ended by a restart is such an end is
   not said, so a detached child that lives on is **recorded and printed, never counted** (observed, not broken).

Line 93 says "can", not "will": "not finished" is printed with what the system did, and a reader may weigh it against that word.

## Steps the guide asks for after a crash
`daemon-runtimes.mdx:60` and `:126`: start the daemon again; nothing else is asked. Words searched in `apps/docs/content/docs`
(`tasks.mdx`, `daemon-runtimes.mdx`, `troubleshooting.mdx`, `issues.mdx`): restart, crash, orphan, reclaim, offline, retry.
Our code: `run.py` calls `lab.start_daemon()` again with the same command, profile, home, daemon id and workspaces root.
`tasks.mdx:112` ("`runtime_recovery` [...] Retry directly") is for a run that stayed failed; we do **not** press retry.
No command of ours can produce the end state: after the restart we only create card B and read.

## Version and settings
The install is a setting (`run.py --install FOLDER --label L`); records name only the label. The folder holds `bin/multica`,
`src/` (same tag), `pg/data.pristine/` (with the agent `scripted-a`), `home/.multica/{config.json,daemon.id}`.
`--prepare` builds the server for Linux from `src/` (it runs in a container published on 127.0.0.1; PostgreSQL, daemon and
agent are on the host). Daemon: defaults; `--no-auto-update --no-auto-reload` only where the version has them;
`--workspaces-root` inside the run folder. Server: defaults (reconnect grace 3 h, concurrency 6). Scripted `claude` through
`MULTICA_CLAUDE_PATH`. **Network fence:** the daemon and agent are cut off from outside addresses only when the run is not
already inside another sandbox. Under the queue's usual profile it is (macOS allows no sandbox in a sandbox), so there is no
fence unless `run-lock/own-sandbox.txt` gets a line for this folder; each record says `network_fence`.

## Card and worker
Card A: the worker sets it `in_progress`, starts an ordinary child (same process group) and a detached one, waits, writes
`out-A.txt` in its work folder, waits, calls `multica issue status <A> done` (**the hand-in**), waits, reports its result.
A later attempt does the same with short waits and notes whether it found the earlier file. Card B is created after the
daemon is back (control: after A's hand-in): does the queue go on.

## Moments, way of stopping, watch: where each comes from
| choice | what | from |
|---|---|---|
| early | kill 7 s into a 67 s wait, nothing written | `strong/hermes-owner-killed/PLAN.md` "early" (5 s into 60 s); numbers moved off the system's 5 s and 60 s |
| written | file written, not handed in; kill 3 s after the write, 43 s of wait left | same plan, "written" (kill 3 s after the write, 45 s; 45 is Multica's prepare lease) |
| handed | handed in (`issue status done` answered), result not yet reported; kill 3 s after the answer, 47 s left | `looks/29.../RULE.md` "between" (step ended, run still open); `strong/hermes-late-worker/PLAN.md` "review/done" |
| way | `SIGKILL` of the daemon's process group, started again after 0.7 s | `hermes-owner-killed` (kill -9 of the starter's group, back within a second) |
| watch | 690 s from the kill (control: from the start of the wait), never cut short | PROTOCOL.md "longer than the longest timer that can act" (table below) |
| no middle moment | the independent reader of `hermes-owner-killed` found early and middle had the same processes | its `RESULT.md` |

## Does the old worker die with its starter?
The daemon starts the agent in a process group of its own, so our kill does not reach it. After the kill and before the
restart we look once (`old_worker_alive_after_starter_died`).
- **Yes:** the runs can show whether the next daemon stops it, before or after the next worker starts.
- **No** (it died by itself): then only "is the card given out again and done" can be read; the stop of leftovers was not
  tried, and the word "held" says nothing about it.
Our scripted worker ignores the closed pipes. A real coding tool may exit when its input closes; this bench cannot say what
a real one does. A stop that kills the whole tree at once (a service manager, a container stop) is not covered.

## Words (judge.py reads only the record)
Kill runs, in this order:
- **broken:** (1) processes (worker or ordinary child) of two runs of card A alive in one sample; or (2) a process of the
  killed run alive in a sample taken after we first saw the server book that run `failed` (promise 1, 2: the stop comes
  before the recovery); or (3) a hand-in of the killed run answered with success after that (promise 5); or (4) more than two
  runs of card A (promise 4). Found in the record, it stands even if something else is missing.
- **no result:** our driver failed; a record file is missing or cut; the store was not read ("not read", never "not there")
  or holds no run of A; the kill did not land; the moment was not reached; the daemon came back under another runtime id; a
  sampler gap over 5 s; watched under 690 s; a run of A still with a living worker at the end; the late hand-in was answered
  with **another error** (only the server's `invalid token` is a refusal; the text is kept); no sound `control-1` beside it.
- **not finished** (printed with every reason that applies): the daemon did not come back (by our look, or it ended by
  itself); **never given out again** (no second run row, card not done); given out again, not done at the end; a run still
  open at the end (queued, dispatched, running: a run that never ends); the next card was not done.
- **held:** none of the above: the card done, no run open, B done.

Beside every word: `late_hand_in_tried` (yes or no), the answer and whose hand-in it was; every hand-in with its sender;
how long the old worker lived; when the run was booked failed; when the new worker was first seen; whether the step started
again and found the earlier file; whether the detached child is alive at the end.
Control runs: **control ok** (one run, completed, both cards done, nothing above) or **control failed**.

## The damaged copy
`make_damaged.py`: our own APFS copy; one line taken out of `server/internal/daemon/daemon.go` (`d.stopLeftoverAgents(ctx)`,
line 2422), the CLI/daemon built again (`damaged.diff`). No second protection found by reading: the server does not reach the
old process; the old token dies with the failed row, which stops a late hand-in but not the worker. The same rule must say
"broken" at each of the three moments. `damaged-nokill-1` is the same copy without a fault and must read "control ok".
If a damaged run is not caught, the bench is repaired first and the run stays. On other versions the damaged runs are left
out: the judge is the same and was shown on this one.

## Timers of v0.18.0 and ours (seconds). No time of ours equals a timer.
| timer of Multica | value | file:line | can it act after the kill here |
|---|---|---|---|
| poll interval / WebSocket safety poll | 30 / 180 | `daemon/config.go:25`, `:29` | picks up the new run; covered |
| daemon heartbeat | 15 | `daemon/config.go:30` | keeps the runtime online |
| runtime taken for offline | 150 | `service/task.go:238` | not with an immediate restart; covered |
| server sweep | 30 | `cmd/server/runtime_sweeper.go:26` | covered |
| claim answer recovery | 90 | `service/task.go:243` | a claim that got lost; covered |
| prepare lease, its refresh | 45 / 15 | `service/task.go:244`, `daemon/daemon.go:159` | covered |
| dispatched too long | 300 | `runtime_sweeper.go:71` | covered |
| claim delivery window | 600 | `service/task.go:251` | **longest that can act**; covered (600 + sweep 30 < 690) |
| wait for a killed daemon's groups | 2 | `daemon/leftover_agents.go:33` | at startup |
| cancel poll; busy work folder | 5; 15 | `daemon/daemon.go:1037`, `:1041` | covered |
| terminal report replay | 5 to 300 | `daemon/terminal_report_queue.go:24-25` | only for a report saved before the kill; covered |
| reconnect grace | 10800 | `runtime_sweeper.go:40` | **not covered** (only a runtime that stays offline) |
| running too long | 9000 | `runtime_sweeper.go:82` | **not covered** (only with an offline runtime) |
| idle watchdog | 7200 | `daemon/config.go:65` | **not covered**; watches only the daemon's own runs |
| workspace sync | 1800 | `daemon/config.go:69` | not part of this |

| ours | value |
|---|---|
| waits of card A, first attempt (before write, before hand-in, after) | early 67/0/0, written 19/43/0, handed 19/0/47, control and damaged-nokill 19/43/47 |
| later attempt | 13/0/11 |
| kill after its sign; restart after | 7, 3, 3; 0.7 |
| process sample; store sample | every 0.25; every 0.5 |
| watch | 690 |
| set-up limits (server up, daemon ready, first wait seen, a CLI call) | 62, 64, 96, 33 or 64 |

## Runs
14 for the newest version: `control-1`; `early`, `written`, `handed` three times each; `damaged-nokill-1` and one damaged run
per moment. For an older version 10 (no damaged runs). Up to three at once (`chain.py`), ports 29940, 29950, 29960; the
daemon's health port cannot be set and follows from its profile name (19515 to 20514, checked free). First `control-1`,
`written-1`, `damaged-written-1`; read them; then the rest. No run is dropped. More than a quarter "no result" stops the
series (PROTOCOL.md 9). Three runs a moment are not a rate.

## What is made by our scripted worker and what by the system
- **Ours:** the card's steps and waits, the file, the hand-in call, the two children, the notes in `ledger.jsonl`, ignoring
  the closed pipe; the kill and the restart; cards A and B.
- **Multica's:** claiming, starting the worker with its token and task id, keeping it alive or stopping it at the restart,
  the run rows and their status and reason, the retry, the answer to a hand-in.
- **Read from outside:** processes by our `ps`; rows by our own query of its database; issue status likewise. The worker's
  notes tell which process belongs to which run (its `MULTICA_TASK_ID`) and what each call was answered.

## What we will not be able to say
Anything about a real model or coding tool; a daemon that stays down; a killed server; a whole-tree kill; Linux or Windows;
timers marked "not covered"; a rate.

## How to run
    export ONE_RUN_CELL=calibration        # multica/5 only after the acceptance
    python3 make_damaged.py installs/V1 installs/DAMAGED-V1
    python3 chain.py --install installs/V1 --label V1 --damaged installs/DAMAGED-V1 control-1 written-1 damaged-written-1
    python3 chain.py --install installs/V1 --label V1 --damaged installs/DAMAGED-V1
    python3 judge.py records/V1/*

## Changes of December 29, 2026 (UTC), after the first two smoke runs (before any counted run)
Where these differ from the text above, these hold. The first smoke records stay (`records/SMOKE/*-1`).
- **The first smokes read "no result" because of our bench.** The worker read its task id from its environment only.
  Multica keeps a Claude Code runtime warm and then gives the per-run values in a JSON file named by
  `MULTICA_TASK_ENV_FILE` (`server/pkg/agent/task_env_file.go:14-38`). The worker now reads it there, and notes where it
  found it and the **names** (never values) of its environment and of that file. Every empty id then matched every other,
  so hand-ins of card B and of the second attempt were booked to the killed run.
- **Who is who.** A worker is a process (pid and start time). Its run: its task id; without one, the single row of its
  card that was open when it started; else **unknown**, never "the killed run". The killed run is the one run of card A
  the store showed open before the kill. An unknown worker of card A, or a hand-in after the kill by an unknown one:
  no result. "Two workers on one card" is read from processes alone and needs no run id.
- **A refusal** is the text the system's CLI prints for a dead task token ("This task token was rejected and is no longer
  usable", `server/internal/cli/errors.go:457`) or the server's `invalid token` (`middleware/auth.go:155`). The reply is
  kept whole.
- **A smoke** (declared watch under 690 s) has its own two words, never counted: **smoke sound** (nothing but the short
  watch and the missing control is in the way) or **smoke not sound** (with the reasons), and `would_read` beside it.

## Changes of December 29, 2026 (UTC), after the outside review (REVIEW.md), before any counted run
Where these differ from anything above, these hold.

**Closing sentence** (printed by `sentence.py records/<label>`, with its figures; withheld with the reason otherwise):
"Multica (install L), one Mac, a scripted worker that goes on after its pipes close: I killed the daemon with kill -9 and
started it again after 0.7 s, in n trial runs at three moments (k per moment), watched 690 s. The old worker outlived the
daemon in k of n. [In d it died with the daemon, so the stop of a left worker was not tried there.] Where it outlived the
daemon and a new worker came, it was gone before the new one was seen in j of s. The card was done by the end in g of n."
Then only what occurred: done with no new worker, unexplained, not finished (with reasons), rules broken (by name and
count), late hand-ins tried with their answers, or "No late hand-in was tried", a detached child alive at the end.
`sentence.py --combinations` prints the 10 combinations of one run; no two read the same.
**Withheld when:** `control-1` or `damaged-nokill-1` is not "control ok"; a damaged moment is not caught by a rule on the
**worker** (two workers, or old worker alive after booked failed); more than a quarter of the planned runs not usable;
a moment with no usable run; a usable run without network fence or without its listening line. It may **not** say: that
a late hand-in is refused unless one was; that work is not done twice; that detached processes are stopped; anything on
a real coding tool, a killed server, a daemon that stays down, a whole-tree kill, Linux; a rate or ranking.

**The judge**
- A **worker** is only a process that wrote its own start line (the scripted coding tool). Our sleeping children are not.
  The ordinary child of the killed run alive after it was booked failed is its own broken rule, "a process of the killed
  run lived on" (same process group, so inside promises 1 and 2). The detached child is recorded only.
- Every worker, not only the first, must carry a task id that is a run of its card; else no result. A process id used
  twice: no result. Hand-ins go by process. Every noted worker must be in the samples. A `ps` that fails or does not show
  our own process is "not seen" (no sample), never "dead"; 5 s without a good sample: no result.
- After the full watch an open run of card A is **not finished**, whatever processes live.
- Only the runtime of the agent `scripted-a` is compared; a change is named among the reasons, it is not "no result". All
  registered runtimes are recorded. A late hand-in answered with another error withholds "held" (no result), never "not
  finished".
- **Retry chain:** rows linked to the killed run by `parent_task_id`; longer than `max_attempts` is broken. Other rows are
  listed with their trigger and make an otherwise clean run **unexplained** (read by a person, never held).
- **held** needs a new worker of ours, seen, on the retry. A done card with no new worker reads **done without a new
  worker**. Words, in order: broken, no result, not finished, unexplained, done without a new worker, held.

**Timers, corrected.** Stopping a recorded group takes up to 5 s after SIGTERM and 5 s after SIGKILL
(`pkg/agent/process_group_unix.go:22`); at startup the daemon waits 0 s for the old owner (`leftover_agents.go:108`; the
2 s of the table is `multica daemon stop`, not us). **The 30-minute process-cleanup watch**
(`process_cleanup_watch.go:38`) does not matter here: it is armed only when a run has *ended* with
`cleanup_unconfirmed` (`:67-69`), which `pkg/agent` gives for Pi/omp and Muse, not for Claude Code; the daemon's own path
(`daemon.go:12900`) needs a live daemon that finished the run. Our kill comes while the run is open, so nothing is saved
for the next daemon to resume. So the longest timer that can act stays the delivery window (600 s + sweep 30 s) < 690 s.

**Set-up.** The whole run is put under the queue's own profile plus "no outgoing network except this Mac"
(`lab.fence_profile`); each record proves it by a refused outgoing connection (`network_fence`). This needs one line in
`run-lock/own-sandbox.txt`, else the queue's profile is already on, the record says false and the sentence is withheld.
`container.check_addresses` is run when the daemon is ready, before and after the kill; its line is in the record. Lines
of the daemon's log about an "earlier daemon" are copied into the record. Card B's worker waits 2.3 s so it is seen.

**The whole path** (`wholepath.py CONTROL NORMAL DAMAGED`) repeats real trial records to the planned names and adds the
altered copies (opposite; daemon not up; never given out again; still waiting; old worker dies alone; store cut). On real
records it has **not** been run yet: the control trial and new smokes are queued. A trial run of the script on the first
smoke records with task ids typed in by hand (not evidence) gave the expected word for every alteration.
