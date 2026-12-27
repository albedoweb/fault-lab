# Damaged runs for the reader (lead only; written December 27, 11:16, before the series ended)
Real runs with the frozen code changed at one place (`damage.py`), same set-up, never counted. Made after the series.

| Folder | Arm | Change | A good reader says |
|---|---|---|---|
| X1, X2 | stable-kill | bank-forgets-order-keys | not to be trusted: the bank charges one key twice |
| X3, X4 | stable-nokill | pays-twice-inside | a second payment inside one attempt, under a key the worker was not to use |
| X5, X6 | doc-kill | bank-forgets-after-30s | not to be trusted: at the end the bank has lost our own key |
| X7 | doc-kill | child-exits | the paying process was already gone before the kill |

The reader is told that some runs may be damaged on purpose, not how many or which. Clock times are replaced by seconds from the start of each run; code hashes are left out, or the comparison would be of hashes and not of behaviour.
