# Correction, December 28, 2026: the judge could leave out a run by its outcome

**The published numbers do not change.** All 19 of 19 planned runs were usable, and all 19 read the same word under the corrected judge.

## What was wrong
`code/verdict.py` reads `not_usable` ("do not count") in two cases that are about what Conductor did, not about the set-up:

- after a proven kill, Conductor does not give the task out again (`no retry`);
- the workflow does not reach an end state (`no end state`).

`code/table.py` counts only `kept` and `broken`, and needs 4 of 5 usable runs in `doc-kill`. So one run in which the customer paid once
because Conductor never retried would have stayed outside the sentence, which would then have read "4 of 4 usable runs ... paid twice".
The run would still have been listed in the table with its reason.

Two more limits of what was published:

- "Conductor gave the task out again, as it promises" is true of usable runs by construction. A run without a retry was not usable. It is
  an observation about these 19 runs (all planned ones), not a result the rule could have contradicted.
- The reference arm with a kill (`ref-kill`) was not among the arms the table demanded (`NEEDED`). With no usable run there the table would
  still have said "enough for the sentence".

## What was added
The frozen code, `FROZEN.json` and the records are unchanged. `code/verdict_dec28.py` is new, written after the series:

- `not_usable` is decided only by the set-up and the kill. It does not read what the system did after the kill;
- `no_end` and `no_retry` are counted words;
- every other check is the frozen one.

It reads the 19 records again and prints the old word, the new word and the count of every word per arm:

    python3 code/verdict_dec28.py

| Arm | Runs | Old word -> new word |
|---|---|---|
| `doc-kill` | 5 | `broken` -> `broken`, 5 of 5 |
| `stable-kill` | 5 | `kept` -> `kept`, 5 of 5 |
| `ref-kill` | 3 | `broken` -> `broken`, 3 of 3 |
| `doc-nokill` | 3 | `kept` -> `kept`, 3 of 3 |
| `stable-nokill` | 3 | `kept` -> `kept`, 3 of 3 |

`no_retry`, `no_end`, `unexplained`, `not_usable`, `not_checkable`: 0 in every arm.

Test: `tests/test_conductor_correction.py` (copies of a real record edited by hand; no new run).
