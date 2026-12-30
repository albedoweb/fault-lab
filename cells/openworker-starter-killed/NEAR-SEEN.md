# The "page opened" case is known: search of December 30

The search before the runs asked about the second start only. After the third reading I searched for the lost start
(words: `seen automation`, `mark seen next_run`, `next_run once`, `one-time automation restart`, `catch-up missed run`,
`scheduled task never runs again`, `seen`; repository andrewyng/openworker).

- [#1003](https://github.com/andrewyng/openworker/pull/1003), rudycelekli, open pull request of December 7: opening an automation's
  run history "can silently advance an already-due schedule, skipping that run". **First.**
- [#1099](https://github.com/andrewyng/openworker/pull/1099), pj991207, open pull request of December 26: saving the "seen" time
  recalculates `next_run`; one-time tasks too.
- [#1117](https://github.com/andrewyng/openworker/pull/1117), pj991207, open: a cut run stays "running".

Same cause as in our three runs, by reading: the call for "seen" clears the due time that would start the task again. What
our runs add is the moment: the run had begun and the server was then killed. We did not test the two changes.
So this is a known fault, seen by us too; it is not our finding and needs no new report.
