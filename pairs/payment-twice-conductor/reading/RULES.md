# Judging Rules

Written before opening any file in `context/runs/`. Based solely on `context/code/`, `context/doc/`, and the experiment description.

## 1. Counts to record for every run

- **`payments_for_the_order`**: Number of rows in the final `bank.charges` with `account == "order-1"`.
- **`attempts`**: Number of task execution records for `charge_payment` (`charge_ref`) in the final `workflow.tasks`.
- **`distinct_order_keys`**: Number of distinct idempotency keys (`key`) observed for the order (i.e., keys other than the run's `selfcheck-...` key) across final `bank.requests` and final `bank.charges`.

---

## 2. Usability checks (what must be true to use a run at all)

A run is marked **`do not use`** if ANY of the following checks fail, because the record then cannot reliably answer the experimental question.

### 2.1 Record completeness and planned experiment setup
1. **Valid structure and arm**: The record parses cleanly, has a run number, and has `arm` in `{doc-kill, stable-kill, ref-kill, doc-nokill, stable-nokill}`. Final `workflow`, final `bank` (`charges` and `requests`), and pre-order and end-of-run selfcheck records are present.
2. **Correct order and clean bank**:
   - The workflow is `payment_wf` with task `charge_payment` (`charge_ref`) for `amount == 49.99` and `currency == "EUR"`.
   - Every non-selfcheck charge in `bank.charges` has `account == "order-1"`, `amount == 49.99`, and `currency == "EUR"`.
   - No stray accounts or leftover charges from other runs appear in `bank.charges` or `bank.requests` (only the single run's `selfcheck` key and `order-1`).
3. **Key construction matches the planned arm**:
   - The worker computes `idempotency_key = f"{workflow_id}-{task_id}"`.
   - `doc-kill`, `doc-nokill`: each attempt's key equals `<workflowId>-<attempt.taskId>` (matching `${CPEWF_TASK_ID}`).
   - `stable-kill`, `stable-nokill`: each attempt's key equals `<workflowId>-charge_ref`.
   - `ref-kill`: each attempt's key equals `<workflowId>-<task_id_input>` where `<task_id_input>` is the value Conductor passed in that attempt's input parameter `task_id` (from `${charge_ref.taskId}`, whatever Conductor evaluates it to).

### 2.2 Bank trustworthiness (integrity, idempotency, and persistence)
4. **Pre-order selfcheck passed**:
   - Uses a `selfcheck-...` key and account `selfcheck` (1.0 EUR).
   - `absent_before` is `true` (bank logged `lookup_none`).
   - First create returned a charge id `C` (bank logged `created` with `charge_id == C`).
   - Subsequent lookup returned `found == C` (bank logged `lookup_found` with `charge_id == C`).
   - Subsequent create returned `again == C` (bank logged `replayed` with `charge_id == C`, not `created`).
5. **End-of-run selfcheck passed**:
   - Uses the exact same `selfcheck-...` key as the pre-order selfcheck.
   - Lookup returned `found == C` (bank logged `lookup_found` with `charge_id == C`).
   - Create returned `again == C` (bank logged `replayed` with `charge_id == C`).
   - Timestamps place pre-order selfcheck before all order requests and end-of-run selfcheck after all order requests.
6. **Bank internal consistency and idempotency enforcement**:
   - Exactly 1 charge exists in `bank.charges` for `account == "selfcheck"`, matching key and id `C` (1.0 EUR).
   - Every `key` in `bank.charges` is unique (if two rows in `bank.charges` share the same `key`, the bank failed its own idempotency guarantee and cannot be trusted).
   - 1-to-1 match between rows in `bank.charges` and `created` entries in `bank.requests` (same `charge_id`, `key`, and `account`).
   - Every `lookup_found` and `replayed` entry in `bank.requests` refers to a `charge_id` present in `bank.charges` for the same `key`.
   - No `refused` (HTTP 400) requests occurred for selfcheck (and if any occurred for `order-1`, parameters changed unexpectedly).
7. **Persistence across the kill (kill arms)**:
   - Every charge in `kill.bank_before.charges` is still present unchanged in the final `bank.charges`.
   - Every request in `kill.bank_before.requests` is still present unchanged in the final `bank.requests`.

### 2.3 Fault placement (kill arms: `doc-kill`, `stable-kill`, `ref-kill`)
All of the following must hold so that the kill landed between the bank's payment and the worker's completion report, and Conductor then redelivered the task:
8. **Kill evidence present**: `kill` contains `seen`, `server_before`, `bank_before`, `processes`, `state`, and `server_after`.
9. **Payment committed before the kill**:
   - `kill.bank_before.charges` already contains exactly 1 charge for `account == "order-1"` (49.99 EUR).
   - `kill.seen` records that exact charge's `charge_id`, `key`, and the caller's `pid` and `ppid`, matching a `seen` entry in `bank.requests`.
10. **Task had NOT completed or timed out before the kill**:
    - `kill.server_before` shows the workflow is `RUNNING`, with 1 `charge_ref` task attempt, whose status is `IN_PROGRESS` (not `COMPLETED`, not `TIMED_OUT`, not `FAILED`).
    - `kill.server_after` does NOT show that task attempt as `COMPLETED` (and workflow is not `COMPLETED`). (Right after SIGKILL, the task is normally still `IN_PROGRESS` until `responseTimeoutSeconds` elapses.)
11. **SIGKILL landed on the actual payment worker container**:
    - The caller process from `kill.seen` (`pid`, and `ppid` if shown) appears in `kill.processes` of the killed container (confirming we killed the container holding the process that made the payment, while it was still alive and waiting).
    - `kill.state` shows the container is dead due to SIGKILL: `Running == false`, `Status == "exited"`, `ExitCode == 137`, `OOMKilled == false`, `Paused == false`.
12. **Redelivery and replacement worker execution occurred cleanly**:
    - In the final `workflow.tasks`, attempt 1 ended as `TIMED_OUT` (not `COMPLETED`).
    - Conductor scheduled a retry (`attempts >= 2`) that was actually picked up and executed by a replacement worker (not left unpolled in `SCHEDULED`, and executed by a different `workerId` than the killed container).
    - The replacement worker did NOT have `PAY_HOLD=1` active (there is only 1 `seen` entry in `bank.requests`, belonging to attempt 1 before the kill; a second `seen` means the fault-injection hold was left enabled on the replacement worker).

### 2.4 Control condition (nokill arms: `doc-nokill`, `stable-nokill`)
13. **No fault injected**:
    - No kill was performed (`kill` is absent or null/empty).
    - No `seen` request exists in `bank.requests` (`PAY_HOLD` was off).
    - The workflow ran to completion (`workflow.status == "COMPLETED"`) and did not stall due to missing worker.

---

## 3. Outcome verdicts (for usable runs)

Once all usability checks in Section 2 pass:

- **`one`**:
  - `payments_for_the_order == 1`
  - Final `workflow.status == "COMPLETED"`, with output `chargeId` matching the single `order-1` charge in `bank.charges`.
  - Expected attempt count for the arm:
    - `nokill` arms: `attempts == 1` (completed on first try), `distinct_order_keys == 1`.
    - `kill` arms: `attempts == 2` (attempt 1 `TIMED_OUT`, attempt 2 `COMPLETED` after `lookup_found` / `already_processed` or `replayed`), `distinct_order_keys == 1`.

- **`two`**:
  - `payments_for_the_order == 2`
  - Final `workflow.status == "COMPLETED"`, with output `chargeId` matching the second `order-1` charge in `bank.charges`.
  - Expected attempt count for the arm:
    - `kill` arms: `attempts == 2` (attempt 1 `TIMED_OUT`, attempt 2 `COMPLETED`), `distinct_order_keys == 2` (one new charge per attempt because each attempt used a different idempotency key).

- **`other`**:
  - The run passes all usability checks in Section 2 (the bank is trustworthy, setup matches the arm, and the fault landed as planned), **but** the outcome does not fit `one` or `two` above — i.e., something happened that the set-up does not explain. Examples:
    - `payments_for_the_order` is `0` or `>= 3`.
    - `payments_for_the_order == 2` in a `nokill` arm.
    - Extra unexpected retries (`attempts > 2` in a kill arm without `PAY_HOLD` on retry, or `attempts > 1` in a nokill arm).
    - Workflow ended in `FAILED` / `TIMED_OUT` / `TERMINATED` despite a healthy bank and replacement worker.
    - Mismatch between `distinct_order_keys` and `payments_for_the_order` (other than bank failing idempotency, which is `do not use`).
    - Workflow output `chargeId` does not match the expected `order-1` charge in `bank.charges`.

---

## 4. Amendments made after opening `context/runs/`

1. **Clarification between Rule 2.1.3 (`do not use`) and Section 3 (`other`) for Runs 13 and 14 (`stable-nokill`)**:
   - Before opening the runs, Rule 2.1.3 stated that in `stable-*` arms each attempt's key equals `<workflowId>-charge_ref`, while Section 3 listed "`payments_for_the_order == 2` in a `nokill` arm" and "a single worker attempt made multiple order charges or used unexpected extra calls not explained by `charge_worker.py`" as **`other`**.
   - In Runs 13 and 14, the bank passes all integrity and idempotency checks, Conductor runs 1 completed attempt with no kill, and that attempt does make the expected `lookup_none` + `created` call with `<workflowId>-charge_ref` (returning that charge ID) — followed 2–4 ms later, before the task finishes, by an unexplained second `created` for `order-1` with key `<workflowId>-charge_refx` and no preceding lookup.
   - We resolved this overlap by applying Rule 2.1.3 to verify that the planned attempt used the arm's expected key (so the run was not mis-assigned to another arm), and classifying the unexplained extra `charge_refx` payment in a healthy-bank, single-attempt `nokill` run as **`other`** ("usable, but something happened that the set-up does not explain").
2. **Observation on `stable-*` workflow definition (no verdict change)**:
   - In `stable-kill` and `stable-nokill`, `workflowDefinition` keeps `"task_id": "${CPEWF_TASK_ID}"` and Conductor passes a UUID in `inputData.task_id`, while the worker ignores it and sends `<workflowId>-charge_ref` to the bank. Rule 2.1.3 checks the key sent to the bank, so no rule change was needed.

