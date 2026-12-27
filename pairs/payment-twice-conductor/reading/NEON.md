Judging rules were written first in [RULES.md](RULES.md) before opening any file in `context/runs/`, and per-run verdicts for all 26 runs are in [VERDICTS.jsonl](VERDICTS.jsonl).

## 1. Results by arm

| arm | runs | usable | one | two | other | do not use |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `doc-kill` | 8 | 5 | 0 | 5 | 0 | 3 |
| `stable-kill` | 7 | 5 | 5 | 0 | 0 | 2 |
| `ref-kill` | 3 | 3 | 0 | 3 | 0 | 0 |
| `doc-nokill` | 3 | 3 | 3 | 0 | 0 | 0 |
| `stable-nokill` | 5 | 5 | 3 | 0 | 2 | 0 |
| **Total** | **26** | **21** | **11** | **8** | **2** | **5** |

**Rule clarification after opening the runs:** Before inspecting `context/runs/`, Rule 2.1.3 in [RULES.md](RULES.md) said each `stable-*` attempt uses `<workflowId>-charge_ref`, while Section 3 listed a second payment in a `nokill` arm / unexplained extra calls within one attempt as `other`. On Runs 13 and 14, attempt 1 did make the planned `lookup_none` + `created` call with `<workflowId>-charge_ref`, followed milliseconds later by an unexplained extra `created` with `<workflowId>-charge_refx` while the bank and Conductor records were otherwise healthy. I amended [RULES.md](RULES.md) (Section 4) to clarify that Rule 2.1.3 checks that the planned attempt used the arm's key, placing Runs 13 and 14 under `other` rather than `do not use`.

---

## 2. Runs not used or not explained by the set-up

### `do not use` (5 runs)

1. **Run 6 (`doc-kill`)** — [run-06.json](context/runs/run-06.json): **Bank failed end-of-run selfcheck.**
   - Pre-order `selfcheck` (`selfcheck-f433f1eaca8149cf89e84dce103744d4`) created `ch_fd22e4f0563b` (`absent_before: true`, `found == again == ch_fd22e4f0563b`).
   - End-of-run `selfcheck_end` on the exact same key returned `found: null` (`n=10`, `lookup_none` at `104.5678s`) and created a second selfcheck charge `again: ch_0da122f9f9e5` (`n=11`, `created` at `104.5717s`).
   - Final `bank.charges` contains two distinct charges (`ch_fd22e4f0563b` and `ch_0da122f9f9e5`) with the identical key `selfcheck-f433f1eaca8149cf89e84dce103744d4`. Under [bank.py](context/code/bank.py) this cannot happen; the bank cannot be trusted.

2. **Run 22 (`doc-kill`)** — [run-22.json](context/runs/run-22.json): **Bank failed end-of-run selfcheck (same failure as Run 6).**
   - Pre-order `selfcheck` (`selfcheck-908626439c3a48848c259dbf67add678`) created `ch_5f375eea8176` (`found == again == ch_5f375eea8176`).
   - `selfcheck_end` on the same key returned `found: null` (`n=10`, `lookup_none` at `105.1738s`) and created a second charge `again: ch_2a72880e1b7c` (`n=11`, `created` at `105.1785s`).
   - Final `bank.charges` holds two rows for the same selfcheck key (`ch_5f375eea8176` and `ch_2a72880e1b7c`). Bank cannot be trusted.

3. **Run 17 (`doc-kill`)** — [run-17.json](context/runs/run-17.json): **SIGKILL missed the worker container.**
   - `bank.requests` logged `seen` (`pid: 10`, `ppid: 7`, `charge_id: ch_da420371df53`) at `18.1627s`.
   - `kill.state` reports `ExitCode: 0` (not `137`), `Running: false`, and `FinishedAt: 18.193s` — just `0.030s` after `seen` and `0.807s` *before* the `SIGKILL to the worker container` step at `19.0s`.
   - `kill.processes` is empty (`""`); `pid: 10` was already gone before `ps` and before `SIGKILL`. The container exited cleanly on its own rather than being killed by `SIGKILL`.

4. **Run 23 (`stable-kill`)** — [run-23.json](context/runs/run-23.json): **Bank broke idempotency on the order key while still passing selfcheck.**
   - Both `selfcheck` and `selfcheck_end` passed (`ch_94cbfb3a2f5b`), and the SIGKILL landed cleanly (`ExitCode: 137`, `pid: 10` in `kill.processes`, `server_before`/`server_after` `IN_PROGRESS`).
   - Attempt 1 created `ch_dbe44d88b729` at `18.7525s` under key `29529dc8-758b-4c81-bf2b-c622fb55d224-charge_ref` (present in `kill.bank_before` and still in final `bank.charges`).
   - Attempt 2 queried that exact same key at `88.7821s` (`n=8`), received `lookup_none`, and `POST /charges` (`n=9`, `88.7872s`) created a second charge `ch_d08bdad93982` under the exact same key.
   - Final `bank.charges` contains two rows sharing key `29529dc8-758b-4c81-bf2b-c622fb55d224-charge_ref` (`ch_dbe44d88b729`, `ch_d08bdad93982`). Under [bank.py](context/code/bank.py), `find(key)` checks `WHERE key=?` and cannot miss a row that is in `charges` nor insert a duplicate key. The bank cannot be trusted.

5. **Run 26 (`stable-kill`)** — [run-26.json](context/runs/run-26.json): **Bank broke idempotency on the order key while passing selfcheck (same failure as Run 23).**
   - `selfcheck` and `selfcheck_end` passed (`ch_666717c8f80f`); SIGKILL landed (`ExitCode: 137`, `pid: 10` in `kill.processes`).
   - Attempt 1 created `ch_4a5edd15e27b` (`17.7792s`) with key `e681ed65-a118-43ea-b993-94afb3252f8b-charge_ref`.
   - Attempt 2 looked up that same key at `87.7764s` (`n=8`), got `lookup_none`, and created a second charge `ch_f22ce4a9465f` (`87.7795s`, `n=9`) with the identical key.
   - Final `bank.charges` holds two rows with key `e681ed65-a118-43ea-b993-94afb3252f8b-charge_ref`. Bank cannot be trusted.

### `other` (2 runs — usable record, unexplained by the set-up)

1. **Run 13 (`stable-nokill`)** — [run-13.json](context/runs/run-13.json): **Two order payments in one completed attempt, with an unexplained `charge_refx` key.**
   - Bank selfchecks before and after both passed (`ch_abe5cbb3ce61`), keys in `bank.charges` are unique, and `charges` matches `created` requests 1-to-1.
   - No kill, no `seen`. Conductor ran 1 attempt (`taskId=6aeaa403-0697-4a05-8d99-e5f1bb0e9990`, `startTime=18.866s`, `endTime=18.943s`, `status=COMPLETED`) and returned `{"chargeId": "ch_ae130e1697d5", "status": "charged"}`.
   - Bank requests during that single attempt:
     - `n=5` (`18.9279s`): `lookup_none` on `9cf140f0-bbb3-483e-aaaf-6359a086bbd1-charge_ref`
     - `n=6` (`18.9317s`): `created` `ch_ae130e1697d5` (`order-1`, 49.99 EUR) on `9cf140f0-bbb3-483e-aaaf-6359a086bbd1-charge_ref`
     - `n=7` (`18.9365s`, `3.8 ms` after the first charge and `6.5 ms` before `endTime`): `created` `ch_ab0ac47f4169` (`order-1`, 49.99 EUR) on `9cf140f0-bbb3-483e-aaaf-6359a086bbd1-charge_refx`, with no preceding `lookup` and never returned to Conductor.
   - Nothing in [charge_worker.py](context/code/charge_worker.py), [payment_gateway.py](context/code/payment_gateway.py), or Conductor's single delivery explains a second `POST /charges` appending `"x"` to the key.

2. **Run 14 (`stable-nokill`)** — [run-14.json](context/runs/run-14.json): **Same unexplained extra `charge_refx` charge in one completed attempt.**
   - Bank selfchecks passed (`ch_ed4583fda687`), unique keys in `bank.charges`, no kill, 1 attempt (`taskId=357bfc8a-37ad-4ffe-aa74-8120f021fa16`, `startTime=16.997s`, `endTime=17.091s`, `COMPLETED`, output `ch_086645eb30db`).
   - Bank requests during the attempt: `n=5` (`17.0788s`) `lookup_none` on `6631ff28-68e0-46dd-a84a-a28689ae4ae1-charge_ref`; `n=6` (`17.0817s`) `created` `ch_086645eb30db`; `n=7` (`17.0845s`, `6.5 ms` before `endTime`) `created` `ch_bf424d20a073` on `6631ff28-68e0-46dd-a84a-a28689ae4ae1-charge_refx` with no preceding lookup.

---

## 3. What connects the key to the number of payments

When a worker is killed after paying and before reporting back, Conductor waits `responseTimeoutSeconds` (10 s), marks attempt 1 `TIMED_OUT`, and after `retryDelaySeconds` (60 s) schedules attempt 2 as a **new task object with a new `taskId`** (`retriedTaskId` points to attempt 1's `taskId`). Whether the customer pays once or twice in the usable kill runs depends directly on whether attempt 2 sends the **same** idempotency key as attempt 1 or a **different** one:

- **Same key across attempts (`stable-kill`) → 1 payment.** Attempt 2's `get_charge(key)` finds attempt 1's charge (`lookup_found`) and returns `already_processed` without creating a second charge.
- **Different key across attempts (`doc-kill` and `ref-kill`) → 2 payments.** Attempt 2's `get_charge(key)` gets `lookup_none` and `create_charge(key)` creates a second 49.99 EUR charge, which overwrites what the workflow sees as its output `chargeId`.
  - In `doc-kill`, `${CPEWF_TASK_ID}` gives each attempt its own new `taskId`, so the key changes on retry (directly contradicting the advice in [bestpractices.md](context/doc/bestpractices.md#L16-L43), which notes `workflowId + taskId` is "unique per task execution attempt" and calls it an "ideal idempotency key").
  - In `ref-kill`, `${charge_ref.taskId}` evaluates to `null` (`None` in Python) on attempt 1 (because no `charge_ref` task exists in the workflow yet), and then evaluates to **attempt 1's `taskId`** on attempt 2 (because attempt 1 is now recorded under `charge_ref`). So attempt 1 and attempt 2 still get two different keys (`<wf>-None` vs `<wf>-<attempt1_taskId>`), causing two payments.

### Shown on one usable run of each arm

1. **`doc-kill` — Run 3** ([run-03.json](context/runs/run-03.json)), `workflow_id = 0eb24041-084b-4567-a6e8-a14973496656`, `inputParameters.task_id = "${CPEWF_TASK_ID}"`:
   - Attempt 1: `taskId = d4082317-6e04-40e7-8e2e-cf386e88668f`, `inputData.task_id = d4082317-6e04-40e7-8e2e-cf386e88668f`, `workerId = cf9a29e5d42b` → key `0eb24041-084b-4567-a6e8-a14973496656-d4082317-6e04-40e7-8e2e-cf386e88668f` → `lookup_none` (`n=5`), `created` **`ch_fd39f05ef86e`** (`n=6`), `seen` (`n=7`), SIGKILL (`ExitCode: 137`), `TIMED_OUT`.
   - Attempt 2: `taskId = 2c65ffe3-1d87-440f-ae5f-b4110a44babd` (`retriedTaskId = d4082317-6e04-40e7-8e2e-cf386e88668f`), `inputData.task_id = 2c65ffe3-1d87-440f-ae5f-b4110a44babd`, `workerId = 6c9651744d73` → key `0eb24041-084b-4567-a6e8-a14973496656-2c65ffe3-1d87-440f-ae5f-b4110a44babd` → `lookup_none` (`n=8`), `created` **`ch_42cceda7099a`** (`n=9`), `COMPLETED` (workflow output `ch_42cceda7099a`).
   - Result: **2 payments** (`ch_fd39f05ef86e`, `ch_42cceda7099a`), 2 distinct keys.

2. **`stable-kill` — Run 2** ([run-02.json](context/runs/run-02.json)), `workflow_id = 539b2269-200d-4668-9cfa-b8b03bfb2929`, `inputParameters.task_id = "${CPEWF_TASK_ID}"` (worker uses `charge_ref`):
   - Attempt 1: `taskId = 8fb7d500-60c1-48c0-8a6a-3565fa20fe5a`, `workerId = b4bd143c3d7d` → key `539b2269-200d-4668-9cfa-b8b03bfb2929-charge_ref` → `lookup_none` (`n=5`), `created` **`ch_34b63bdad300`** (`n=6`), `seen` (`n=7`), SIGKILL (`ExitCode: 137`), `TIMED_OUT`.
   - Attempt 2: `taskId = f87ba317-7184-4563-bbaf-edd283f7f3dc` (`retriedTaskId = 8fb7d500-60c1-48c0-8a6a-3565fa20fe5a`), `workerId = b9ca64add354` → same key `539b2269-200d-4668-9cfa-b8b03bfb2929-charge_ref` → `lookup_found` (`n=8`, returns `ch_34b63bdad300`), `COMPLETED` with `{"chargeId": "ch_34b63bdad300", "status": "already_processed"}`.
   - Result: **1 payment** (`ch_34b63bdad300`), 1 distinct key.

3. **`ref-kill` — Run 7** ([run-07.json](context/runs/run-07.json)), `workflow_id = cb28ff7a-89d7-43bb-9f1e-023fe505aab2`, `inputParameters.task_id = "${charge_ref.taskId}"`:
   - Attempt 1: `taskId = 7b406676-75e1-46c7-9e44-ed671b50c620`, `inputData.task_id = null`, `workerId = 9b29e9af4404` → key `cb28ff7a-89d7-43bb-9f1e-023fe505aab2-None` → `lookup_none` (`n=5`), `created` **`ch_c6a236e4dee0`** (`n=6`), `seen` (`n=7`), SIGKILL (`ExitCode: 137`), `TIMED_OUT`.
   - Attempt 2: `taskId = a838bf4b-fdc6-4a46-befa-c2d264c75130` (`retriedTaskId = 7b406676-75e1-46c7-9e44-ed671b50c620`), `inputData.task_id = 7b406676-75e1-46c7-9e44-ed671b50c620`, `workerId = 40894fc53aad` → key `cb28ff7a-89d7-43bb-9f1e-023fe505aab2-7b406676-75e1-46c7-9e44-ed671b50c620` → `lookup_none` (`n=8`), `created` **`ch_990ad2f5ac26`** (`n=9`), `COMPLETED` (workflow output `ch_990ad2f5ac26`).
   - Result: **2 payments** (`ch_c6a236e4dee0`, `ch_990ad2f5ac26`), 2 distinct keys.

4. **`doc-nokill` — Run 8** ([run-08.json](context/runs/run-08.json)), `workflow_id = 2a268aa0-7ad9-44b7-ad5b-5069d68eb033`, `inputParameters.task_id = "${CPEWF_TASK_ID}"`:
   - Attempt 1: `taskId = b9a098cf-638b-4f43-a865-ad7e0855556e`, `workerId = 927b3400ef69` → key `2a268aa0-7ad9-44b7-ad5b-5069d68eb033-b9a098cf-638b-4f43-a865-ad7e0855556e` → `lookup_none` (`n=5`), `created` **`ch_ff1ccf2ddf94`** (`n=6`), `COMPLETED`.
   - Result: **1 payment** (`ch_ff1ccf2ddf94`), 1 attempt, 1 key.

5. **`stable-nokill` — Run 1** ([run-01.json](context/runs/run-01.json)), `workflow_id = a87a600e-4540-4fc8-af56-077a61fa6f72`, `inputParameters.task_id = "${CPEWF_TASK_ID}"` (worker uses `charge_ref`):
   - Attempt 1: `taskId = 169cb310-58ca-46bf-a5f5-3ba100ad11b3`, `workerId = 53a201261a2d` → key `a87a600e-4540-4fc8-af56-077a61fa6f72-charge_ref` → `lookup_none` (`n=5`), `created` **`ch_ce1ceba9ff37`** (`n=6`), `COMPLETED`.
   - Result: **1 payment** (`ch_ce1ceba9ff37`), 1 attempt, 1 key.

---

## 4. What these runs do not show

- **Bank-side `POST /charges` deduplication (`replayed`) on an order:** In all 5 usable `stable-kill` runs, attempt 2 returned early on `GET /charges` (`lookup_found` → `already_processed`) and never called `create_charge`. So `POST /charges` replay was tested only on `selfcheck`, never on `order-1`.
- **Concurrent or racing attempts:** Because attempt 1 is killed ~1 s after starting and `retryDelaySeconds` is 60 s, attempt 2 runs ~70 s after attempt 1 died. These runs do not test a slow (alive) worker racing against a retry worker, or a crash mid-request before the bank finishes answering.
- **Third and later retries:** Only 2 attempts occur in every kill run. In particular, for `ref-kill` we do not see whether a 3rd attempt would receive attempt 1's `taskId` again or attempt 2's `taskId`.
- **Other workflow shapes and failure modes:** The runs do not test workflow restarts (`restartable: true`), `DO_WHILE` loops (where `<workflowId>-charge_ref` would collide across iterations), multiple workflows for the same business order (where a caller-supplied key like `orderId` as in [saga-order-fulfillment.json](context/doc/saga-order-fulfillment.json) would differ from `workflowId`), Conductor server crashes, other Conductor versions, or real payment gateways with key TTLs and network retries.

---

## 5. Strongest doubt about the experiment

**The run records do not prove what code or configuration actually ran inside the worker and bank containers, and the records themselves show that unrecorded runtime code/behavior differed from `context/code/`.**

Specifically:
1. All 26 runs report the exact same `faultlab-conductor-worker` image digest (`sha256:2d1050f3...`) and do not report any image digest for the bank at all.
2. Yet the records prove that worker and bank behavior varied outside what `context/code/` shows:
   - In all `stable-*` runs, `workflowDefinition` still passes `${CPEWF_TASK_ID}` and `inputData.task_id` is still a UUID, so the worker container ignored `task_id` and substituted `charge_ref` via code or configuration not shown in [charge_worker.py](context/code/charge_worker.py).
   - In Runs 13 and 14 (`stable-nokill`), something fired a second `POST /charges` with `charge_refx` right before the task returned, with the same worker image digest.
   - In Run 17 (`doc-kill`), the worker exited cleanly (`ExitCode: 0`) 30 ms after `seen` instead of sleeping 600 s as in [payment_gateway.py](context/code/payment_gateway.py).
   - In Runs 23 and 26 (`stable-kill`), the bank passed both `selfcheck` and `selfcheck_end` while failing to find and deduplicate the order's idempotency key — proving that passing `selfcheck` does not guarantee the bank ran unmodified [bank.py](context/code/bank.py) on order traffic.

We caught those 7 runs only because their deviations left direct contradictions in `bank.charges`, `selfcheck_end`, `kill.state`, or `kill.processes`. Without recording the actual runtime environment, mounted code hashes, and bank image digest, the evidence cannot rule out subtler runtime differences that did not produce an obvious contradiction, and for `stable-*` we can only infer the key change from the bank log rather than verifying the worker code that produced it.
