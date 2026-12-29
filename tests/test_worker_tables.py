import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'oracle'))
import worker_tables as W  # noqa: E402


class WorkerTables(unittest.TestCase):
    def folder(self, at, after, second=20):
        d = tempfile.mkdtemp()
        rows = [{'event': 'start', 'node': 'B', 'fault': 'F7', 'pid': 77, 'ts': 100.0}]
        if second:
            rows.append({'event': 'start', 'node': 'B', 'fault': None, 'pid': 88, 'ts': 100.0 + second})
        with open(d + '/ledger.jsonl', 'w') as f:
            f.write(''.join(json.dumps(r) + '\n' for r in rows))
        for n, t in zip(W.TABLES, (at, after)):
            with open(d + '/' + n, 'w') as f:
                f.write(t + '\n')
        return d

    def gone(self, at, after, second=20, times=(102, 110)):
        return W.judge(self.folder(at, after, second), times)['gone_before_second_start']

    def test_gone_and_still_there(self):
        live = '77 1 77 S python worker'
        self.assertIs(self.gone(live, '5 1 5 S gateway'), True)
        self.assertIs(self.gone(live, live), False)
        self.assertIs(self.gone(live, '77 1 77 Z (python)'), True)

    def test_no_data_is_no_answer(self):
        live = '77 1 77 S python worker'
        self.assertIsNone(self.gone('', ''))                      # never seen: its absence afterwards proves nothing
        self.assertIsNone(self.gone(live, '', second=None))       # no second start
        self.assertIsNone(self.gone(live, '', times=(102, 125)))  # the table came after the second start

    def test_published_records(self):
        self.assertEqual(W.main(['--check']), 0)

    def test_clean(self):
        t = W.clean('{0}/projects/fault-lab/x {0}/.a '.format('/Users' + '/someone') + 'ab12' * 8)
        self.assertEqual(t, '$FAULT_LAB/x $HOME/.a <key>')


if __name__ == '__main__':
    unittest.main()
