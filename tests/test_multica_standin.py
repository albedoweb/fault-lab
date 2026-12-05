"""Multica stand-in stream: command_lifecycle events only when the daemon tags the prompt with a uuid (v0.14.x), and
the old stream unchanged when it does not (the pinned v0.11.1). See results/presend_checks.md, check 2."""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
STANDIN = os.path.join(HERE, '..', 'adapters', 'multica', 'standin.py')


def run(frame):
    env = dict(os.environ, FW_RUN_DIR='/nonexistent', FW_MULTICA_CLI='/nonexistent/multica')
    p = subprocess.run([sys.executable, STANDIN], input=json.dumps(frame) + '\n', capture_output=True, text=True,
                       env=env)
    return [json.loads(x) for x in p.stdout.splitlines() if x.strip()]


class Standin(unittest.TestCase):
    base = {'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'text', 'text': 'hi'}]}}

    def test_uuid_gets_lifecycle_before_result(self):
        ev = run(dict(self.base, uuid='u-1'))
        life = [(e['command_uuid'], e['state']) for e in ev if e['type'] == 'command_lifecycle']
        self.assertEqual(life[:2], [('u-1', 'queued'), ('u-1', 'started')])
        types = [e['type'] for e in ev]
        self.assertLess(types.index('command_lifecycle'), types.index('result'))

    def test_no_uuid_stream_is_unchanged(self):
        ev = run(self.base)
        self.assertNotIn('command_lifecycle', [e['type'] for e in ev])
        self.assertIn('result', [e['type'] for e in ev])


if __name__ == '__main__':
    unittest.main()
