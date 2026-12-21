#!/usr/bin/env python3
"""The completion call `fw` makes on Paperclip: PATCH its own issue to `done` with the token of the run.

Reads only the environment the `process` adapter gave the worker (PAPERCLIP_API_URL, PAPERCLIP_API_KEY,
PAPERCLIP_RUN_ID). In 2026.1214.0 the `process` adapter sets no PAPERCLIP_TASK_ID, so the issue is found as the
protocol says for a heartbeat without one: the issue assigned to this agent that is `in_progress`. Exit 0 only if the
server accepted the change."""
import json
import os
import sys
import urllib.error
import urllib.request


def call(env, method, path, body=None):
    headers = {'authorization': 'Bearer ' + env['PAPERCLIP_API_KEY'], 'content-type': 'application/json',
               'x-paperclip-run-id': env.get('PAPERCLIP_RUN_ID', '')}
    req = urllib.request.Request(env['PAPERCLIP_API_URL'].rstrip('/') + path, method=method, headers=headers,
                                 data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def pick_issue(rows, run_id):
    """The issue this run holds: the one checked out by the run, else the only `in_progress` one, else None."""
    held = [i for i in rows if run_id in (i.get('checkoutRunId'), i.get('executionRunId'))]
    rows = held or rows
    return rows[0] if len(rows) == 1 else None


def complete(env, api=call):
    task = env.get('PAPERCLIP_TASK_ID') or env.get('FW_ISSUE_ID')  # FW_ISSUE_ID: what worker.py read at the start
    if not task:
        me = api(env, 'GET', '/api/agents/me')
        rows = api(env, 'GET', '/api/companies/%s/issues?assigneeAgentId=%s&status=in_progress'
                   % (me['companyId'], me['id']))
        issue = pick_issue(rows, env.get('PAPERCLIP_RUN_ID'))
        if issue is None:
            return 1, 'no single in_progress issue for this agent (%d found)' % len(rows)
        task = issue['id']
    out = api(env, 'PATCH', '/api/issues/%s' % task, {'status': 'done', 'comment': 'done'})
    status = out.get('status')  # with a review stage the server takes `done` as a hand-over to the reviewer
    return (0, 'status changed to %s' % status) if status in ('done', 'in_review') else (1, 'status is %r' % status)


def main():
    if not os.environ.get('PAPERCLIP_API_KEY'):
        print('no PAPERCLIP_API_KEY in the worker environment')
        return 1
    try:
        rc, msg = complete(os.environ)
    except urllib.error.HTTPError as e:
        rc, msg = 1, 'HTTP %d: %s' % (e.code, e.read().decode(errors='replace')[:200])
    print(msg)
    return rc


if __name__ == '__main__':
    sys.exit(main())
