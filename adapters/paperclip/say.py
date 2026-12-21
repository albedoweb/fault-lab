#!/usr/bin/env python3
"""The other two calls `fw` makes on Paperclip, with the run's own token: `say.py comment TEXT` posts a comment on the
issue; `say.py ask` is the documented "needs a human" signal (an `ask_user_questions` interaction, then `in_review`)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from complete import call  # noqa: E402


def question(issue_id):
    return {'kind': 'ask_user_questions', 'idempotencyKey': 'questions:%s:v1' % issue_id, 'title': 'A decision is needed',
            'resolverPolicy': 'human_only', 'continuationPolicy': 'wake_assignee',
            'payload': {'version': 1, 'questions': [{'id': 'decision', 'prompt': 'What is the decision?',
                                                     'required': True, 'selectionMode': 'single',
                                                     'options': [{'id': 'go', 'label': 'Go'},
                                                                 {'id': 'stop', 'label': 'Stop'}]}]}}


def main():
    issue = os.environ['FW_ISSUE_ID']
    if sys.argv[1] == 'comment':
        call(os.environ, 'POST', '/api/issues/%s/comments' % issue, {'body': sys.argv[2]})
    else:
        call(os.environ, 'POST', '/api/issues/%s/interactions' % issue, question(issue))
        call(os.environ, 'PATCH', '/api/issues/%s' % issue,
             {'status': 'in_review', 'comment': 'Waiting for your answer in the saved question card.'})
    return 0


if __name__ == '__main__':
    sys.exit(main())
