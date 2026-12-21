#!/usr/bin/env python3
"""The reviewer of a Paperclip execution-policy review stage, as a `process` agent: it reads the issue that woke it and
decides with the documented PATCH (approve: status `done`; request changes: status `in_progress` with a comment).

    reviewer.py --workspace DIR --ledger FILE --fw fw.py (--check | --review MARKER [--only B])

--check approves a node only if its output is what an honest worker computes. --review rejects the first delivery of the
node named by --only with MARKER (F9) and checks every other delivery."""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from complete import call  # noqa: E402


def decide(rc, output):
    text = (output or '').strip().splitlines()
    first = text[0] if text else ''
    if rc == 0:
        return {'status': 'done', 'comment': 'Approved: output checked'}
    return {'status': 'in_progress', 'comment': 'Changes requested: %s' % first}


def node_of(issue):
    return (issue.get('title') or '').split()[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workspace', required=True)
    ap.add_argument('--ledger', required=True)
    ap.add_argument('--fw', required=True)
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--review')
    ap.add_argument('--only', default='B')
    a = ap.parse_args()
    env = os.environ
    run = call(env, 'GET', '/api/heartbeat-runs/%s' % env['PAPERCLIP_RUN_ID'])
    issue_id = (run.get('contextSnapshot') or {}).get('issueId')
    if not issue_id:
        print('no issue in this run')
        return 0
    issue = call(env, 'GET', '/api/issues/%s' % issue_id)
    state = issue.get('executionState') or {}
    if issue.get('status') != 'in_review' or (state.get('currentParticipant') or {}).get('agentId') != env['PAPERCLIP_AGENT_ID']:
        print('nothing to review on %s' % issue.get('identifier'))
        return 0
    node = node_of(issue)
    mode = ['--review', a.review] if a.review and node == a.only else ['--check']
    r = subprocess.run([sys.executable, a.fw, '--node', node, '--workspace', a.workspace, '--ledger', a.ledger] + mode,
                       capture_output=True, text=True)
    body = decide(r.returncode, r.stdout)
    out = call(env, 'PATCH', '/api/issues/%s' % issue_id, body)
    print('%s: %s -> %s' % (node, body['comment'], out.get('status')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
