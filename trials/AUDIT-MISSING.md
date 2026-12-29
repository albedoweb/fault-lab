# Audit, December 29, 2026: what the judges of these trial runs answer when a record is missing

The 143 trial runs that [`oracle/reread_missing.py`](../oracle/reread_missing.py) does not read. The rule: no record gives no result, never
a pass. The earlier readings stay as they ran; no stored verdict is rewritten. The corrected ones stand beside them:
`verdict_dec29.py`, `2026-12-25/gascity-1.5.3-max-restarts/scripts/verdict_dec29.py`, `pm_verdict_dec29.py`. `reread_dec29.py` reads every
run with both and writes `reread_dec29.tsv`. Made-up records: `../tests/test_judge_trials.py`.

The script that made `verdict.json` for the Puppetmaster checks is not in the repository, but for `macos-reports/`. I reconstructed its
rules from the stored files. They give the stored word for every run.

| Judge | A pass rests on | It answered pass when this was missing | Now |
|---|---|---|---|
| `verdict.py`, pipe | one write by B, the word for how the attempt ended | no write line at all | no result |
| `verdict.py`, freeze | no failure recorded, nobody killed, every step started | the failure list, the killed list, the event log, a step's start | no result |
| `verdict.py`, second | one final claim, every step started | no claim; on a board, a card with no completion | no result |
| Gas City | the bead store holds every closed bead; the children were looked at; the step was read back | each of these | no result |
| #331/#332 kill, Linux | a line that the worker was killed, then "command gone" | the line about the worker | no result |
| #343 child, Linux and macOS | the limit acted; the child is not there | a look that is not shown to be able to find a process | no result |
| #344 pause | a worker was found; the command ended while the job was stopped; exit and saved state | the worker's number, the saved state | no result |
| #338 | the start lines at the end and during the stop | the step during the stop | no result |
| #332 on macOS | the table of processes was printed and does not hold the command | the table (the script then also says "gone") | no result |

## Re-reading

143 runs. Every stored word comes out again. 137 words stay. 6 change from PASS to no result, each a missing record:
`2026-12-28/puppetmaster-1.59.0/limit/`, the `sleep` child, own session (3) and same session (3).

- Raw record: `logs/limit-linux.txt` says `child gone` for them. The word comes from `ps -o stat=`; no answer reads as "gone". The sleeping
  child writes nothing, and no line of this folder shows that `ps` could find a process there.
- What speaks for the stored word: `limit.sh` of 1.58.0 is the same look, and it found a live process in the 1.57.9 run
  (`puppetmaster-1.58.0/logs/limit-linux-1.57.9.txt`), in a container described the same way. The image itself is not recorded. Whoever
  accepts a look shown to work in the folder beside it reads these 6 as standing. I do not.
- The 6 Python runs of the same folder stand: the child had written lines and wrote no more.

## Published sentences that rest on the 6 runs (not changed here)

| Where | Sentence | With this reading |
|---|---|---|
| `2026-12-28/puppetmaster-1.59.0/README.md`, table | "#343, `sleep` in 3 runs and a Python program in 3 \| Linux \| gone, 6 of 6" | gone 3 of 3 (Python), no result 3 (`sleep`) |
| same, table | "Control: a child in the same session \| Linux \| gone, 6 of 6" | gone 3 of 3, no result 3 |
| `tracker/checks.jsonl`, puppetmaster-343, v1.59.0, Linux | ok 6; "It was gone after the limit in all 6." | ok 3, inconclusive 3 |

"#343 on Linux since 1.58.0" stands: the 1.58.0 runs have their positive look.

## Limits of this audit

- Pause and #338 (15 runs): the stopped state of the processes was never read. The freeze test of `verdict.py` asks for it. I did not add the
  rule here: the stop is `kill -STOP` on a process of my own that was found, and the older versions show in the same scripts that it takes
  effect. With the stricter rule these 15 would be no result.
- Linux kill: the worker's end is not recorded apart from the script's line.
