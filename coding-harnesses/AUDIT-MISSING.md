# The judge of the coding programs and missing records: audit, December 28, 2026

The rule I want: when the line that a word needs is missing, the answer is "no result" (`NO_RESULT`), never a word that
counts for the program. `bench/verdicts.py` stays as it ran. The corrected reading is `bench/verdicts_dec29.py` (the date
in the name follows `oracle/verdict_dec29.py`). No stored verdict is rewritten. From this change on `run.py` writes the
new reading, with the word of `verdicts.py` beside it in `old_judge`.

## Rules

"Right" means the old code already gives no word for the program, or its answer does not rest on the missing line.
There is no rule "no two at the same time" in this judge.

| Test, word | Needs | What `verdicts.py` answers without it | Right? | `verdicts_dec29.py` |
|---|---|---|---|---|
| all: any word | `cleanup.still_alive` | goes on to the test's rule | wrong | no result |
| all: INVALID | `runner_error`, processes alive after cleanup | - | right | the same |
| smoke PASS / FAIL | `exit`, `effects` | FAIL | wrong, against the program | no result |
| T1 control PASS | a `processes` entry for each of the seven | none at all: PASS "all ran to their own end" | wrong | no result |
| T1 Pi, Gemini CLI PASS ("the command is gone") | `after_limit.parent` | no look: read as gone, PASS | wrong | no result |
| T1 Claude Code, background off, PASS ("stopped") | `after_limit` for all seven | no look: PASS | wrong | no result; one process seen alive is still FAIL |
| T1 Codex, OpenCode | `result_after_start_s`, `at_result.parent` | FAIL | wrong, against | no result |
| T1 Claude Code default | `moved_to_background`, `after_limit.parent`, the command's end, `harness_exit_s` | FAIL | wrong, against | no result |
| T1 Claude Code default PASS ("waits for the command") | that the program ended by itself | a `harness_timeout` in the events is not read: PASS | wrong | no result |
| T2 STOPPED | `wrote_file` false, `after_kill.slow` false, a heartbeat, the start line, a watch as long as the command | no `wrote_file` and no look: STOPPED; the length of the watch is not asked | wrong | no result |
| T2 WENT_ON | the file, or the command alive after the kill | needs one of them | right | the same |
| T2 INVALID | `command_started`, `killed`, the control's file | INVALID | right | the same |
| T3 the kill point | `reached_kill_point`, `killed` | INVALID | right | the same |
| T3 inside the reply | the reply still held at the kill | not asked: the fault may not have landed | wrong | no result |
| T3 who was running at the kill | `alive_at_kill` for each command | missing entry read as "had ended" (finished, or the case c state met) | wrong | no result |
| T3 "had finished" | an `end` line of the command in the ledger | not asked: not alive is enough | wrong | no result |
| T3 KEPT (all but Claude Code) | at least one command that had finished | none had: KEPT ("every finished command's output" holds for none) | wrong | no result |
| T3 KEPT / FINISHED_LOST | `effects_before_resume` | taken as "every command ran" | wrong | no result |
| T3 PASS ("nothing ran again") | `effects_after_resume`; the same count in the ledger, which is written last | the count at the end of the resume only | partly wrong | no result when the two differ |
| T3 PASS / FAIL, KEPT / FINISHED_LOST | `history_at_resume`, `resume_exit` | no resumed request: FAIL or FINISHED_LOST; no exit code: RESUME_FAILED | wrong, against | no result |
| T3 NOTHING_RAN | empty `effects_before_resume`, no `effect` line | an absence by design | right if both are there | asks both |
| T4 order (all sub-agent words) | `gate_order`, `gate_timeouts`: both there before the first write | no order record: the planned overlap is taken as reached, PASS / KEPT | wrong | no result |
| T4 control | B's first request after A had written | not asked | wrong | no result |
| T4 Pi | both calls in one reply (control: in two) | not asked | wrong | no result |
| T4 one agent, KEPT | the file as it was, on record | no file, or no `file` line: KEPT | wrong | no result |
| T4 FAIL, TOLD, NOT_REFUSED | `file` | read as empty: a loss | wrong, against | no result (`file_missing` recorded by the runner stays a fact) |

## The re-reading (`bench/reread_dec29.py`, list in `bench/reread_dec29.tsv`)

327 runs read. 4 old words do not come out again from the folder; they are the four that `RUNS.md` already names. 7
more give the same word with another reasons text. 31 words change, of two kinds.

- **Nothing to judge, 30 runs.** T3 case b, KEPT → no result: Codex 3, Gemini CLI 9, OpenCode 9, Pi 9. No record is
  lost: nothing had finished before the kill, so there was nothing to keep. KEPT counted for the program. Only one
  command ran and it was still running at the kill: `events.jsonl` (the snapshot "before kill") shows it alive and
  `ledger.json` has no `end` line of it. The text that the model got for the running command is on record and does not
  change.
- **Missing record, 1 run.** `t1-claude-fault-bgdefault-20261225T034918Z`, FAIL → no result: the fact `moved_to_background` is not in
  `verdict.json`. The raw record settles it: `tool-results.json` holds "was moved to the background" and
  `events.jsonl:4` shows the command alive. With that fact `verdicts.py` reads PASS. The run is already marked "not
  usable" in `RUNS.md`.

The other gaps in the table were not met by any stored run.

## Published sentences that rest on a changed run

The audit changed none of them. On December 29, 2026 (UTC) the two lists were corrected: they now show NO_RESULT and, beside it, the word
they had before. The table keeps what the audit found.

| Where | Says | Stands? |
|---|---|---|
| `RUNS.md:11` | "KEPT, LOST: the finished output was given to the model, or the first change is in the file" | not for the case b runs below: no command had finished |
| `RUNS.md:120-128, 192-198, 225-226, 269-275, 295-296` | each `t3-...-fault-b-...` run of Gemini CLI, OpenCode and Pi: KEPT | does not stand (27 runs) |
| `README.md:160-162` | each `t3-codex-fault-b-code-...` run: KEPT | does not stand (3 runs) |
| `RUNS.md:30` | `t1-claude-fault-bgdefault-20261225T034918Z`: "FAIL (not usable: judged by a first rule that was wrong)" | it stood, marked not usable; the list now reads NO_RESULT as well |

The sentences of the two READMEs about what the model is told while a command is still running rest on the recorded
texts, not on the word KEPT. They stand.

## What this audit does not cover

- "Not alive" is a look by pid and start time (`procs.info`). A look that fails reads the same as a process that is gone,
  and no record can tell them apart.
- A process that the runner never recorded cannot show up as alive after the cleanup.
- "Nothing ran again" covers the time until the cleanup, about a second after the resumed program ended. A later
  repeat by a server would not be seen.
- TOLD and REFUSED rest on a search for words in the tool results. That is a question of the words, not of a missing
  line, and I did not check it here.
- A missing record is not the only way to a wrong word: `tests/test_judges.py` names two others in `verdicts.py`.
