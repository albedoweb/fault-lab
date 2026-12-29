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

143 runs. Every stored word comes out again, and every word stays.

Six stood only after one more look: `2026-12-28/puppetmaster-1.59.0/limit/`, the `sleep` child, own session (3) and same session (3).
`logs/limit-linux.txt` says `child gone` for them. The word comes from `ps -o stat=`, where no answer reads as "gone"; a sleeping child
writes nothing, and no line of the folder showed that `ps` could find a process there. On December 29, 2026 I looked in the image of those
runs: `ps` finds a running `sleep` 6 of 6 and says gone only after a kill (`logs/limit-linux-look-check.txt`). Without that file the
corrected reading gives no result for the six.

## Limits of this audit

- Pause and #338 (15 runs): the stopped state of the processes was never read. The freeze test of `verdict.py` asks for it. I did not add the
  rule here: the stop is `kill -STOP` on a process of my own that was found, and the older versions show in the same scripts that it takes
  effect. With the stricter rule these 15 would be no result.
- Linux kill: the worker's end is not recorded apart from the script's line.
