#!/usr/bin/env python3
"""The worker command of a Paperclip `process` agent: what a documented heartbeat worker does before it works, then `fw`.

    worker.py --node B --ledger FILE [--detach] -- python fw.py ARGS...

The `process` adapter gives the worker no wake reason and no task id in its environment (only local model adapters set
PAPERCLIP_WAKE_REASON and PAPERCLIP_TASK_ID). The documented way to learn them is the API, with the run's own token:
the run's `contextSnapshot` (`wakeReason`, `issueId`) and the issue itself (`blockedBy`).
  * A wake with reason `issue_blocker_stalled` on an issue that still has an unfinished blocker is a notice that the
    blocker stalled, not a start of the work (skill, Step 4: do not work on a blocked issue). It is logged as
    `notice_wake` and the worker exits without starting `fw`. Every other wake starts the work, whatever the blockers
    are, so a real early start stays visible.
  * Otherwise the worker reads the issue's comments and interactions (handed to `fw` as `--fetched-file`), remembers the
    issue id for the completion call (FW_ISSUE_ID), and replaces itself with `fw`, so the pid the server recorded is
    the worker's. With --detach (F12) `fw` runs in a session of its own, as a background job would, and this process waits.
  * With --finish-on-term (review setups) the worker finishes its last lines on SIGTERM: in 2026.1214.0 the hand-over to
    the reviewer cancels the executor's still-running process ("Cancelled before issue reassignment"), a moment after
    the completion call was accepted. Without it `fw` dies before it can log that it finished. SIGKILL still applies
    after `graceSec`.
"""
import argparse
import os
import signal
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', '..', 'fw'))
from complete import call  # noqa: E402
from fw import append_ledger  # noqa: E402

NOTICE_REASONS = ('issue_blocker_stalled',)


def is_notice(wake_reason, open_blockers):
    return wake_reason in NOTICE_REASONS and bool(open_blockers)


def context(env, api=call):
    """(wake reason, issue dict or None) of this run, from the API."""
    run = api(env, 'GET', '/api/heartbeat-runs/%s' % env['PAPERCLIP_RUN_ID'])
    snap = run.get('contextSnapshot') or {}
    issue_id = snap.get('issueId')
    return snap.get('wakeReason'), api(env, 'GET', '/api/issues/%s' % issue_id) if issue_id else None


def main():
    argv = sys.argv[1:]
    i = argv.index('--')
    ap = argparse.ArgumentParser()
    ap.add_argument('--node', required=True)
    ap.add_argument('--ledger', required=True)
    ap.add_argument('--detach', action='store_true')
    ap.add_argument('--finish-on-term', action='store_true')
    a = ap.parse_args(argv[:i])
    cmd = argv[i + 1:]
    reason, issue, error = None, None, None
    try:
        reason, issue = context(os.environ)
    except Exception as e:  # logged; the work still starts
        error = repr(e)[:200]
    open_blockers = [b.get('identifier') for b in (issue or {}).get('blockedBy') or [] if b.get('status') != 'done']
    rec = {'node': a.node, 'run_id': os.environ.get('PAPERCLIP_RUN_ID'), 'wake_reason': reason,
           'issue_status': (issue or {}).get('status'), 'open_blockers': open_blockers, 'pid': os.getpid()}
    if error:
        rec['error'] = error
    if is_notice(reason, open_blockers):
        append_ledger(a.ledger, dict(rec, event='notice_wake'))
        print('notice: blocker stalled, nothing to start')
        return 0
    append_ledger(a.ledger, dict(rec, event='wake'))
    if issue:
        os.environ['FW_ISSUE_ID'] = issue['id']
        try:
            seen = [api_get for api_get in (call(os.environ, 'GET', '/api/issues/%s/comments' % issue['id']),
                                            call(os.environ, 'GET', '/api/issues/%s/interactions' % issue['id']))]
            path = os.path.join(os.path.dirname(a.ledger), 'fetched-%s.json' % os.environ['PAPERCLIP_RUN_ID'])
            with open(path, 'w') as f:
                f.write(repr(seen))
            j = cmd.index('--') if '--' in cmd else len(cmd)
            cmd[j:j] = ['--fetched-file', path]
        except Exception as e:
            append_ledger(a.ledger, {'event': 'fetch_failed', 'node': a.node, 'error': repr(e)[:200]})
    sys.stdout.flush()
    if a.finish_on_term:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)  # inherited by fw and its completion call
    if not a.detach:
        os.execv(cmd[0], cmd)
    with open(os.path.join(os.path.dirname(a.ledger), 'fw-%s-%d.out' % (a.node, os.getpid())), 'w') as out:
        return subprocess.run(cmd, stdout=out, stderr=out, stdin=subprocess.DEVNULL, start_new_session=True).returncode


if __name__ == '__main__':
    sys.exit(main())
