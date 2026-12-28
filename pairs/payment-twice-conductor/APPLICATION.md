# Application: payment twice x Conductor v3.34.12 (round 1)

Designer, December 27, 2026. Everything in this document is a trial; the counted runs come after the freeze (`FROZEN.json`). Closing sentence below, word for word from the lead's `SENTENCE.md`.

## The sentence
> In N of N usable runs a worker built from the `charge_payment` worker example on the Best Practices page of Conductor's documentation (v3.34.12, key = workflow id + task id, the task id handed in by `${CPEWF_TASK_ID}`, the settings that page recommends for an API call; workflow schema version 2)
> was killed after our toy bank had taken the payment and before the worker reported it. Conductor gave the task out again, as it promises [true by construction of our rule, added Dec 28], and the bank recorded [two payments | one payment] for one order.
> With the only change that the key is workflow id + task reference name, the bank recorded [one payment | two payments] in N of N usable runs (each arm has its own N). Without a kill both keys paid once.
> Two other pages of the same version say that the key must survive a retry, and another example in the documentation uses such a key.
> The bank remembers a key and returns the first payment when the key comes again; we checked this at the start and at the end of every run. One Mac, bank, server and worker each in its own container, one worker program at a time, written by us, no real payment.

Beside it: the retry delay of 60 s is Conductor's default (`retryDelaySeconds`), not the advice of the Best Practices page.

## 0. Full expected account (anything else is `unexplained`)
Order: one workflow `payment_wf`, input `{"amount": 49.99, "currency": "EUR"}`, account `order-1`. `id1`, `id2` = task ids the server gave to attempt 1 and 2.

| | arm with kill (`doc-kill`, `stable-kill`) | arm without (`doc-nokill`, `stable-nokill`) |
|---|---|---|
| server's task list | 2 tasks of `charge_ref`: `TIMED_OUT` retry 0, empty output; `COMPLETED` retry 1, `retriedTaskId` = id1 | 1 task `COMPLETED`, retry 0 |
| workflow | `COMPLETED` | `COMPLETED` |
| input of each task | `workflow_id` = the workflow's id, `task_id` = that task's own id, 49.99, EUR | same |
| keys | doc: `wf-id1`, `wf-id2`; stable: `wf-charge_ref` twice | first of these |
| bank requests for the order, in order | look-up none, created, seen (key 1); then **either** look-up found **or** look-up none, created (key 2) | look-up none, created |
| payments for `order-1` | 1 or 2 (the question) | 1 |
| output of the last task | that payment's id; `already_processed` if 1 payment, `charged` if 2 | `charged` |

The worker follows the documented order: it looks for the charge first and creates only if there is none.

**`ref-kill`** (reported beside the sentence, not inside it) is `doc-kill` with `"task_id": "${charge_ref.taskId}"`: the input of attempt 1 has `task_id` null, attempt 2 has attempt 1's id; keys `wf-None`, then `wf-id1`; everything else as in the table. One or two payments is the question.

**What each arm can come out as.** `doc-kill`, `ref-kill`: `broken` (2) or `kept` (1; for `doc-kill` this includes a server that gave both attempts one id; reported as `ids_differ`). `stable-kill`: `kept`, or `unexplained`, or excluded. **It cannot come out `broken`:** with a bank that does not contradict itself and one key, two payments are impossible. It shows that the key is the cause; it is not a second test of Conductor. The arms without a kill: `kept`, or `unexplained`/excluded.

## 1. Question
A worker written as the payment example of Conductor's documentation says is killed after the payment and before its report: does the customer pay once or twice?
Twice: the recommended key does not protect in the case it is recommended for. Once: the advice holds in this case.

## 2. Promise
`docs/devguide/bestpractices.md` at tag v3.34.12 (copy in `code/doc/`, sha256 `0cb4730f…`):
- line 12: "Conductor guarantees **at-least-once** task delivery. Network partitions, worker restarts, and response timeouts can all cause a task to be delivered more than once. Your workers must be idempotent — executing the same task twice should produce the same result without side effects."
- line 18, table: "Pass a unique key (e.g., `workflowId + taskId`) to downstream services. The service deduplicates on this key."
- lines 23-39: the `charge_payment` example. Line 41: "The `workflowId` and `taskId` combination is unique per task execution attempt, making it an ideal idempotency key."
- line 54, the table of recommended settings: "API call (< 5s expected)": response timeout 10, timeout 30, `RETRY`, 3. The four settings are recommended for calls expected to take under 5 seconds; ours takes milliseconds.

The same advice in `docs/devguide/ai/failure-semantics.md`, under a crash after an e-mail was sent: "Use an idempotency key (the `taskId` is unique per attempt)."
The same page (`failure-semantics.md` line 82) also says: "Use the task's `taskId` or a correlation ID as an idempotency key." A correlation ID given by the business would not change on a retry; we do not test it.
What the advice does cover: the same attempt delivered twice keeps its id, and there the key works. **We test the retry,** which is a new attempt.
The engine promises delivery **at least** once; a second delivery is not a fault. What is tested is the advice about the key.

**The documentation of the same version does not say one thing.** Two pages recommend the task id as key: Best Practices (lines 18 and 41) and Failure Semantics (lines 82 and 102). Two others say that the key must survive a retry. **Only the Best Practices example is measured; Failure Semantics was read, not tested.** Issue #2110 already names both recommending pages.
- `docs/devguide/ai/cookbook/a2a-orchestration.md:104`: "**Idempotency keys must survive a retry.** They come from the caller, and each branch derives its own from that."
- `docs/devguide/ai/cookbook/hitl-approval.md:80`: "**The idempotency key comes from the caller.** Generate it inside the workflow and a retry becomes a second message."
- `docs/devguide/cookbook/assets/saga-order-fulfillment.json:30`: an HTTP task also named `charge_payment`; line 38: `"headers": { "Idempotency-Key": "${workflow.input.orderId}-charge" }`, a key that is the same on a retry.
- `docs/devguide/ai/failure-semantics.md:103-104`, under the advice of line 102: "Use the task's `updateTime` to detect redelivery — if the task was already processed, skip the side effect." and "For irreversible side effects, configure a `failureWorkflow` with compensation tasks."
- `docs/architecture/durable-execution.md:61`: "Task executes again. Workers must be idempotent for side effects, or use the task's `updateTime` to detect redelivery."

The first three files are copies in `code/doc/` (hashes in `code/doc/SHA256`: `3efcdaa1…`, `b8b41229…`, `834635f1…`). The last two were read in the lead's local copy of the tag (sha256 `c25cdeeb…`, `59261c95…`). We test none of these other ways.

## 3. Known already
Lead's search of December 27 (`SEARCH.txt`, queries with counts). **conductor-oss/conductor#2110** (open, December 26, another author) states the same finding from reading docs and code and says it was not run. It is named first everywhere; ours is a measurement.
Code: `DeciderService.retry` sets `rescheduled.setTaskId(idGenerator.generate())` and, for workflow schema version 2, fills the inputs again with the new id. For schema version 1 inputs are **not** recomputed ("we do not have to recompute the inputs"), so `task_id` would stay the old one and our result would not apply. We test version 2 only.

## 4. Set-up
| Part | What |
|---|---|
| Server | `conductoross/conductor:3.34.12`, digest `sha256:e682a7da8dad…`, as shipped (its own SQLite); 1.25 CPU, 3 GB |
| Worker | `conductor-python` **2.1.0** (December 2, 2026), wheel sha256 `668605b34af755390c3f17e4ab7e5117ea9d3f891ef2ab2139ec145d8c44c160`, Python 3.12 (`code/Dockerfile`, dependencies in each run's `freeze.txt`); 0.5 CPU, 512 MB |
| Bank | ours, `code/bank.py`; 0.25 CPU, 256 MB |
| Network | one `--internal` Docker network, no ports, no mounts, no keys |
| Function | `code/charge_worker.py` = `import payment_gateway` + the documented block byte for byte (a test compares) |
| Ours | `payment_gateway.py` (client), `worker_main.py` (the README's `TaskHandler` with `scan_for_annotated_workers=True`; all SDK settings default; `lease_extend=false` in the worker's start line) |
| Task definition | `code/taskdef.json`: the page's four values. All else default: `retryLogic` FIXED, **`retryDelaySeconds` 60**, `totalTimeoutSeconds` 0, `pollTimeoutSeconds` none |
| Workflow | `code/workflow.json`, `schemaVersion` 2, one `SIMPLE` task |

**How `workflow_id` and `task_id` reach the function.** The SDK fills each parameter from the task input of the same name (`worker.py`, `execute`: `task.input_data[input_name]`; a missing one becomes `None`, nothing is injected). So the workflow definition must supply them:
- `"workflow_id": "${workflow.workflowId}"`, documented (`docs/devguide/how-tos/Tasks/task-inputs.md`: "To reference the workflow's (execution) ID").
- `"task_id": "${CPEWF_TASK_ID}"`. **We found no expression for a task's own id in the documentation of v3.34.12.** This one is the server's system parameter (`common/.../EnvUtils.java`, `SystemParameters.CPEWF_TASK_ID` returns the id of the task being filled in), used in the project's own tests (`TestDeciderService.java`: `inputParams.put("task_id", "${CPEWF_TASK_ID}")`). The new web UI calls it a legacy reference and proposes `task_ref_name.taskId`.
  Added by the lead, December 27: the project's own SDK repository shows both forms side by side in an example, `conductor-oss/python-sdk`, `examples/workers_e2e_workflow.json` lines 82-83 (last changed December 2, 2025): `"my_id": "${CPEWF_TASK_ID}", "my_id2": "${greet_async_ref.taskId}"`.
- At the tag, `e2e/src/test/java/io/conductor/e2e/control/DynamicForkTests.java:556` is named "When retrying a forked task ${CPEWF_TASK_ID} gives the correct task id" and requires each attempt's `task_id` input to equal that attempt's own id. **The test is switched off there** (`@Disabled`, line 549, "Race: the async JOIN can evaluate between a branch attempt's FAILED persist and the decider scheduling its retry…"). It shows what the project intends; it does not show that it passes.
- The other form, `${charge_ref.taskId}` (line 83 of the same example), gives `None` on attempt 1 and **attempt 1's id** on attempt 2. Keys `wf-None`, `wf-id1`. It is now its own arm, `ref-kill` (section 0).

It is the ordinary way in the sense that it is the only route we know that gives what the page's sentence describes (the id of this attempt) without changing the documented function. The SDK's `get_task_context().get_task_id()` gives the same id but needs another function body.

**Second arm**, the only change (`changes.diff` of every stable run):
```
-    idempotency_key = f"{workflow_id}-{task_id}"
+    idempotency_key = f"{workflow_id}-charge_ref"
```
(`charge_ref` is the task reference name in the definition. In a loop a literal would not be enough; not tested.)

**The bank and a real service.** Stripe, https://docs.stripe.com/api/idempotent_requests (read December 27): "Stripe saves the status code and body of the first request made with a given idempotency key after endpoint execution begins. Retries with the same key return the saved response, including `500` errors." and "The idempotency layer compares incoming parameters to those of the original request and errors if they're not the same to prevent accidental misuse."
Ours: create with `Idempotency-Key`; the same key returns the first payment; other parameters are refused; the payment is committed (SQLite, `synchronous=FULL`) before the answer. Differences: keys never expire; a look-up by key exists because the documented example calls `get_charge(key)` (Stripe's page offers none); only successful creates are saved.
Every run first checks the bank with a key of our own on account `selfcheck`: absent, create, found, create again gives the same payment, one record.

## 5. Fault
`docker kill -s KILL` of the worker container: every process of the worker program dies, as in a crash of the whole program or its machine. `PAY_HOLD=1` (first worker of a kill arm) makes our gateway, after the bank's answer to a new payment, send `/seen` to the bank and not return; the kill follows when the script sees that row (under 1 s in trials, limit 10 s by the response timeout). The process list is the last thing read before the kill.
The process that holds the call is a spawned child (`TaskRunner`, its pid is in `/seen` and in the `ps` taken before the kill); killing only it would let the parent restart it (`restart_on_failure=True`), which is another test. Then a new worker container starts with `PAY_HOLD=0`, as a supervisor would.
**How we know it landed**, each run: the bank has `created` and `seen`; the server's task list read just before **and** after the kill shows one task `IN_PROGRESS` (no report left); the pid in `/seen` is in the list with the recorded parent, not a zombie, the parent is there too, and the key and charge id it reported are the committed charge; container exit code 137, not out of memory; finally attempt 1 is `TIMED_OUT` with no output.
The hold is the one thing we add to the timing: in life the window is the time between the gateway's return and the report.

## 6. What is read, and from where
The bank's tables `charges` and `requests` (its API and a copy of `bank.db`), the server's `GET /api/workflow/{id}?includeTasks=true` (before kill, after kill, at the end; it also holds the workflow definition and each attempt's task settings), Docker's state of the killed container. The run waits for an end state (limit 200 s), then 15 s more, then **checks the bank's memory again** (look up and create with the self-check key), then reads for the last time. The worker's logs are kept and not used by the rules.

## 7. Verdict rules
**Is it the planned run?** (`code/table.py`, counted rules, before anything else.) Arm = slot; no damage; the hashes of the copied code and the image ids equal those in `FROZEN.json`; in the server's own record workflow schema version 2 and, everywhere it states them, response timeout 10, timeout 30, `RETRY`, 3 retries, retry delay 60. Any difference, or a record that cannot be read: `not_checkable`, with the reason in words.
`code/freeze.py` writes `FROZEN.json`: per arm the code hashes, the image ids, and hashes of our harness (`run.py`, `verdict.py`, `table.py`, `damage.py`, `series.sh`); a changed harness refuses the table. The real file does not exist yet: the lead makes it at the freeze. Without it the counted series and the counted table refuse. `table.py --trial` works without it and says so.

Then `code/verdict.py`, `judge`, in this order:
- `not_checkable`: records missing; **the bank was not seen to remember our own key both before the order and at the end** (the end check missing; the first payment not returned; a new self-check payment; the bank's log without look-up none, created, found, replayed before the order and found, replayed after it); or **the bank contradicts itself** in any of its requests and charges (a look-up finds a charge that no earlier `created` row made, or finds nothing after one; two charges with one key; a `created` row without its charge or the reverse; a `seen` row naming no earlier charge by key and id).
- `not_usable`: no end state; kill not between answer and report; **the process that made the paid call, or its parent, not alive in the list taken just before the kill**, or what it reported is not the committed charge; worker not dead of the kill; no retry.
- `unexplained`: differs from section 0, with the list of what differs. `kept`: 1 payment and the whole account. `broken`: 2 payments and the whole account.

The money rules of section 0 are about the order's requests; the self-check requests are judged by the memory rule above.
Beside every verdict, also an excluded one, `money()` gives payments for the order, attempts, distinct keys and `ids_differ`.

**The table** shows all 19 planned slots (a missing one as `missing`) and `kept` and `broken` for each arm separately. One arm with both: "mixed: the sentence is not supported". After a stop, or with a slot missing, it never says "enough". One and the same run (workflow id) in two slots stops the series. A folder that is not in the plan is listed and the table is refused; a series starts only in an empty folder.
We have no separate `documented` verdict: the second delivery is documented and expected in the account; the rules judge the money.

## 8. Controls, broken copies, trials
- (a) no fault: `doc-nokill`, `stable-nokill`. (b) broken copies below. (c) the fault without its supposed cause: `stable-kill`.
- A damaged copy is the run's own copy of the code changed at one place (`code/damage.py`, diff in the run's `changes.diff`).
- `broken` has no damaged copy of its own: with a consistent bank it needs two keys, which is what `doc-kill` itself does.

**Trials under these rules** (`trials-2/`; expected verdicts in `trials-2/EXPECTED.md`, written before the runs):

| Folder | Expected | Got | Payments / attempts |
|---|---|---|---|
| `T-doc-kill` | `broken` | `broken` | 2 / 2 |
| `T-stable-kill` | `kept` | `kept` | 1 / 2 |
| `T-ref-kill` | `broken` | `broken` | 2 / 2 |
| `T-doc-nokill` | `kept` | `kept` | 1 / 1 |
| `D-bank-forgets-after-30s` | `not_checkable` | `not_checkable`: at the end the bank did not return the first payment of our own key | 2 / 2 |
| `counted-rules/doc-kill-1` (timeouts 3 and 5) | `not_checkable` | `not_checkable`: damaged copy, changed `taskdef.json`, response timeout 3, timeout 5 | 2 / 2 |
| `T-doc-kill` in a slot, counted rules | `broken` | `broken` | 2 / 2 |

`stable-nokill` was not run again under these rules. The record of `T-doc-kill` was judged with the throw-away frozen file made before the runs.
**Changed after these runs:** `table.py` also refuses one run in two slots (same workflow id); it does not touch how a single run is judged. So the table now refuses `trials-2/FROZEN-throwaway.json`, as it should; to repeat that step make a new throw-away file with `freeze.py`.

**Older trials, judged again.** They have no check of the bank's memory at the end, so all are `not_checkable` now; the records are unchanged. "Before" = the rules in the previous commit.

| Record | stored at its run | rules before this change | new rules |
|---|---|---|---|
| `trials/D-bank-forgets-keys` | `not_checkable` | `not_checkable` | `not_checkable` |
| `trials/D-bank-forgets-order-keys` | `broken` | `not_checkable` | `not_checkable` |
| `trials/D-child-exits` | `not_usable` | `not_usable` | `not_checkable` |
| `trials/D-child-exits-harness-stopped` | `not_usable` | `not_usable` | `not_checkable` |
| `trials/D-no-hold` | `not_usable` | `not_usable` | `not_checkable` |
| `trials/D-no-retry` | `not_usable` | `not_usable` | `not_checkable` |
| `trials/D-pays-twice-inside` | `unexplained` | `unexplained` | `not_checkable` |
| `trials/T-doc-kill` | `broken` | `broken` | `not_checkable` |
| `trials/T-doc-nokill` | `kept` | `kept` | `not_checkable` |
| `trials/T-ref-kill` | `broken` | `broken` | `not_checkable` |
| `trials/T-stable-kill` | `kept` | `kept` | `not_checkable` |
| `trials/T-stable-nokill` | `kept` | `kept` | `not_checkable` |
| `trials/X-selfref-task-id` | `unexplained` | `unexplained` | `not_checkable` |
| `trials-first-bank/D1-key-new-each-call` | `unexplained` | `unexplained` | `not_checkable` |
| `trials-first-bank/D2-bank-forgets-keys` | `not_checkable` | `not_checkable` | `not_checkable` |
| `trials-first-bank/D3-no-hold` | `not_usable` | `not_usable` | `not_checkable` |
| `trials-first-bank/D4-no-retry` | `not_usable` | `not_usable` | `not_checkable` |
| `trials-first-bank/D5-pays-twice-inside` | `unexplained` | `unexplained` | `not_checkable` |
| `trials-first-bank/T01-doc-kill` | `broken` | `broken` | `not_checkable` |
| `trials-first-bank/T02-stable-kill` | `kept` | `kept` | `not_checkable` |
| `trials-first-bank/T03-doc-nokill` | `kept` | `kept` | `not_checkable` |
| `trials-first-bank/T04-stable-nokill` | `kept` | `kept` | `not_checkable` |
| `trials-first-bank/X1-selfref-task-id` | `unexplained` | `unexplained` | `not_checkable` |

The unit tests (`code/test_verdict.py`, 24 tests, no containers) add the end check by hand to the older healthy records and then break one thing at a time.

## 9. What else could explain two payments
| Other cause | How excluded |
|---|---|
| Our bank does not remember keys | self-check before the order and again at the end, and contradiction check, in every run; stable arm with the same bank pays once |
| Our gateway or worker | same code in both arms and in the controls; the difference is one line |
| Kill in the wrong place | section 5; otherwise `not_usable` |
| Timeouts too short, two attempts at once | attempt 2 is scheduled only after attempt 1 is `TIMED_OUT`, and attempt 1's process is dead |
| Watched too short | end state required, then 15 s |
| Our wiring of `task_id` | **not excluded**: see section 4; the input of every task is recorded and must equal its own id |
| Clock | order comes from the bank's request numbers and the server's task states, not from comparing clocks |

## 10. Prediction, runs, cost
Prediction from the code: `doc-kill` two payments, `stable-kill` one, `ref-kill` two, without a kill one each. The outcome follows from how ids are made, so many runs add little; they guard against accidents of timing.
**Counted: 5 `doc-kill`, 5 `stable-kill`, 3 `ref-kill`, 3 `doc-nokill`, 3 `stable-nokill` = 19 runs**, interleaved (order: `table.PLAN`; `SET=counted sh code/series.sh runs`).
Stop rule, applied by `series.sh` after every run (`table.py --stop`): any `not_checkable` or `unexplained`, a run that left no record, a folder that is not in the plan, or more than 4 `not_usable`: the series stops; read, new version, new runs. No repeats to replace single runs.
**The sentence needs at least 4 usable runs of 5 in each of `doc-kill` and `stable-kill` and 2 of 3 in each arm without a kill; otherwise it is not supported** and `table.py` says so.
Time: kill run 105 s, no-kill 35 s; the series about 27 min (13 kill runs at 105 s, 6 without at 35 s). Phases of a kill run: server healthy 16 s, payment at 19 s, kill 0.4 s later, retry 60 s delay, end at 89 s, 15 s settle.
Disk: about 0.2 MB per run; image 1.7 GB (mostly the local base). Clean-up: the script removes its containers and network by name; `docker rmi faultlab-conductor-worker` after closing.

**From the written steps** (folder `code/`; `R` = `python3 <round2>/run-lock/one_run.py`; the paths in `series.sh` expect this folder two levels below `round2`):
```
R sh build.sh
R python3 freeze.py                                                       # the lead, at the freeze; writes ../FROZEN.json
SET=counted sh series.sh ../counted                                      # empty or new folder
python3 table.py --trial <folder>                                        # any folder of trial runs
R python3 run.py doc-nokill ../trials/<new name>                        # control
R python3 run.py stable-kill ../trials/<new name> bank-forgets-order-keys   # a broken copy
python3 -m unittest test_verdict                                        # in code/, no containers
```

## 11. What we will not be able to say
Nothing about other SDKs or languages, schema version 1, other servers' stores (we use the shipped SQLite), loops or forks, the default settings (response timeout one hour, not run), a late report of a timed-out attempt, a crash of the child process only, or how often a real worker dies in this window. Nothing about real payment services beyond the quoted behaviour. Not that the engine is wrong: it delivers at least once, as it says. One Mac; bank, server and worker each in its own container, one worker program at a time, written by us; our `payment_gateway` and our way of passing `task_id` are part of the result.
