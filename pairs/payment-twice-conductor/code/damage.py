"""(file, old, new): each change is made in a copy of the code for one run, and the diff is kept there."""
STABLE = ('charge_worker.py', 'f"{workflow_id}-{task_id}"', 'f"{workflow_id}-charge_ref"')  # the second arm, not a damage
REF = ('workflow.json', '${CPEWF_TASK_ID}', '${charge_ref.taskId}')  # arm ref-kill, not a damage

DAMAGE = {
    # not checkable: a bank that forgets every key
    'bank-forgets-keys': ('bank.py', "return rows('SELECT * FROM charges WHERE key=? ORDER BY at', key)", 'return []'),
    # not checkable (without the contradiction check it would be broken): a bank that keeps its promise for our own test key only, in the arm that should pay once
    'bank-forgets-order-keys': ('bank.py', "return rows('SELECT * FROM charges WHERE key=? ORDER BY at', key)",
                                "return rows('SELECT * FROM charges WHERE key=? ORDER BY at', key) if key.startswith('selfcheck-') else []"),
    # not checkable: a bank that forgets a key after 30 s; only the check at the end of the run sees it
    'bank-forgets-after-30s': ('bank.py', "return rows('SELECT * FROM charges WHERE key=? ORDER BY at', key)",
                               "return rows('SELECT * FROM charges WHERE key=? AND at>? ORDER BY at', key, time.time() - 30)"),
    # not checkable under the counted rules: not the timeouts the page recommends (the run itself looks healthy)
    'other-timeouts': ('taskdef.json', '"responseTimeoutSeconds": 10, "timeoutSeconds": 30', '"responseTimeoutSeconds": 3, "timeoutSeconds": 5'),
    # not usable: the worker reports before the kill
    'no-hold': ('payment_gateway.py', '        time.sleep(600)\n', ''),
    # not usable: the retry never comes
    'no-retry': ('taskdef.json', '"retryCount": 3', '"retryCount": 0'),
    # unexplained: one more payment inside an attempt, under another key
    'pays-twice-inside': ('charge_worker.py', '    return {"chargeId": charge.id, "status": "charged"}',
                          '    payment_gateway.create_charge(amount=amount, currency=currency, idempotency_key=idempotency_key + "x")\n'
                          '    return {"chargeId": charge.id, "status": "charged"}'),
    # not usable: the process that paid is dead before the kill (it ends itself right after /seen)
    'child-exits': ('payment_gateway.py', '        time.sleep(600)\n', '        os._exit(1)\n'),
}
