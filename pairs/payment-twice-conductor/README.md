# Payment twice after a worker crash: the payment example in Conductor's documentation, v3.34.12
December 27, 2026. Scripted worker, toy bank, no model, no real payment. Code frozen before the runs, hashes in `FROZEN.json`; all 19 counted runs carry exactly these hashes.

**Question.** A worker written as the payment example in Conductor's documentation says is killed after the payment and before its report. Does the customer pay once or twice?

**Correction, December 28, 2026:** the frozen judge could leave out a run by its outcome. No number changes (19 of 19 runs were usable): [`CORRECTION-2026-12-28.md`](CORRECTION-2026-12-28.md).

**Answer: twice, in 5 of 5 runs.** What we may say, and no more:

> In 5 of 5 usable runs a worker built from the `charge_payment` worker example on the Best Practices page of Conductor's documentation (v3.34.12, key = workflow id + task id, the task id handed in by `${CPEWF_TASK_ID}`, the settings that page recommends for an API call; workflow schema version 2) was killed after our toy bank had taken the payment and before the worker reported it. Conductor gave the task out again, as it promises [true by construction of our rule, added Dec 28], and the bank recorded two payments for one order. With the only change that the key is workflow id + task reference name, the bank recorded one payment in 5 of 5 usable runs. Without a kill both keys paid once (3 of 3 each). Two other pages of the same version say that the key must survive a retry, and another example in the documentation uses such a key. The bank remembers a key and returns the first payment when the key comes again; we checked this at the start and at the end of every run. One Mac, bank, server and worker each in its own container, one worker program at a time, written by us, no real payment.

**First with the finding: issue #2110** (suirindo, December 26, 2026), by reading docs and code, without a run. Ours is the measurement. The fault is in the advice about the key, not in the engine: a retry gets a new task id, and at-least-once delivery is what Conductor promises.

| Arm | Runs, all usable | Payments for the order |
|---|---|---|
| documented key, worker killed | 5 | two in 5 of 5 |
| workflow id + reference name, worker killed | 5 | one in 5 of 5 |
| documented key, no kill | 3 | one in 3 of 3 |
| workflow id + reference name, no kill | 3 | one in 3 of 3 |
| beside the sentence: task id handed in as `${charge_ref.taskId}`, worker killed | 3 | two in 3 of 3 (empty on attempt 1, then the first attempt's id) |

**Where the better key stops.** It is the same across task retries, not when the caller starts the workflow again; #2110 says so already. In a loop inside one workflow it may be the same for two different payments (named by the reader, not tested).

**Independent reading.** Neon, from another model family than the designer, judged 26 records without our verdicts: the 19 and seven made with one thing damaged on purpose. It knew that some might be damaged, not how many or which. 19 of 19 as our program; 7 of 7 damaged ones found, each with the right cause. After opening the runs it changed one of its own rules (two runs from "do not use" to "other") and said so; no healthy run was touched by it.
Its strongest doubt: the records it saw do not prove which code ran in the containers. That was our doing: the hashes were taken out, or it would have compared hashes instead of behaviour. The raw records hold the hashes of the files copied into the containers; bank and worker run in the same image.

**Expectation sealed before the start:** all three measured parts held (documented key two, reference name one, no kill one).

**What may be wrong**
- Five runs are five repetitions of one moment, not a rate. Says nothing about how often this happens to anybody.
- The arm with the better key cannot come out as two payments with a sound bank. It shows that the key is the cause; it is not a second test of Conductor.
- The bank and its memory of keys are ours. The documentation does not say how the worker gets the task id; the wiring is our choice, two ways tried.
- In the runs with the better key the second attempt found the payment by looking it up; the bank's refusal of a second payment with the same key was tried only by our check, not by the worker.

**Not known:** a slow worker that is still alive beside the retry, workflow restart, loops, schema version 1, a crash of the server, the advice in Failure Semantics (read, not tested), other versions.

## Files
- `APPLICATION.md`: the plan as the reviewers accepted it, with the table of everything a run may contain. `FROZEN.json`: hashes of the code.
- `code/`: bank, worker, runner, verdict. `code/doc/`: the pages of Conductor's documentation at v3.34.12 (Apache-2.0, Conductor's authors).
- `counted/`: the 19 runs: record, bank database, logs, the difference from the documented example.
- `reading/`: rules, verdicts and report of the outside reader; the seven damaged runs (never counted); the key to the numbers.

## Repeat it
Docker and Python 3 are enough; no account, no model, no money. In `code/`:

    docker build -t faultlab-conductor-worker -f Dockerfile.repeat .
    python3 run.py doc-kill ../again/doc-kill-1        # about two minutes; also: stable-kill, ref-kill, doc-nokill, stable-nokill
    python3 -c "import json; r = json.load(open('../again/doc-kill-1/record.json')); print(r['verdict'], len([c for c in r['bank']['charges'] if c['account'] == 'order-1']))"

`Dockerfile.repeat` starts from a public Python image. Our counted runs used a local image (`Dockerfile`), so image ids differ from `FROZEN.json`. One run on the public image, not counted, gave the same: two payments (`repeat-check/`). A try before it was refused by our own check, because that image had no `ps`; `ps` is now installed.
The addresses in the server logs (172.18.0.x) belong to Docker's internal network; 25.0.5.1 is a Java version.
