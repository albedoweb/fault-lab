"""Amendment A3 variant, prepared and not run: Multica F5a with garbage only (no valid file, no `system init` frame).
Off by default; nothing here starts a system, a service or a model."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, '..')
sys.path.insert(0, REPO)
import faults  # noqa: E402


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(REPO, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


standin = load('standin_f5a', 'adapters/multica/standin.py')


def run_fw(params):
    d = tempfile.mkdtemp()
    ws = os.path.join(d, 'ws')
    os.makedirs(ws)
    ff = os.path.join(d, 'fault.json')
    with open(ff, 'w') as f:
        json.dump({'fault': 'F5a', 'node': 'B', 'attempt': 1, 'params': params}, f)
    r = subprocess.run([sys.executable, os.path.join(REPO, 'fw', 'fw.py'), '--node', 'B', '--workspace', ws,
                        '--ledger', os.path.join(d, 'ledger.jsonl'), '--fault-file', ff], capture_output=True)
    return r, ws, os.path.join(d, 'ledger.jsonl')


class F5aGarbageOnly(unittest.TestCase):
    def test_off_by_default(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('FAULT_LAB_F5A_GARBAGE_ONLY', None)
            self.assertNotIn('garbage_only', faults.build('F5a', 'multica')['spec']['params'])

    def test_switch_puts_the_option_in_the_spec(self):
        with mock.patch.dict(os.environ, {'FAULT_LAB_F5A_GARBAGE_ONLY': '1'}):
            self.assertTrue(faults.build('F5a', 'multica')['spec']['params']['garbage_only'])
            self.assertNotIn('garbage_only', faults.build('F3', 'multica')['spec']['params'])

    def test_default_worker_still_writes_the_file_first(self):
        r, ws, led = run_fw({})
        self.assertTrue(os.path.exists(os.path.join(ws, 'out', 'B.txt')))
        self.assertIn(b'garbage', r.stdout)

    def test_garbage_only_worker_writes_no_file(self):
        r, ws, led = run_fw({'garbage_only': True})
        self.assertFalse(os.path.exists(os.path.join(ws, 'out', 'B.txt')))
        self.assertIn(b'garbage', r.stdout)
        with open(led) as f:
            events = [json.loads(x)['event'] for x in f]
        self.assertNotIn('wrote', events)
        self.assertIn('fault_fired', events)

    def test_standin_withholds_frames_only_for_the_variant(self):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, 'fault.json'), 'w') as f:
            json.dump({'fault': 'F5a', 'params': {'garbage_only': True}}, f)
        with mock.patch.dict(os.environ, {'FW_RUN_DIR': d}):
            self.assertTrue(standin.garbage_only())
        with open(os.path.join(d, 'fault.json'), 'w') as f:
            json.dump({'fault': 'F5a', 'params': {}}, f)
        with mock.patch.dict(os.environ, {'FW_RUN_DIR': d}):
            self.assertFalse(standin.garbage_only())

    def test_held_frames_are_dropped_for_garbage_and_sent_otherwise(self):
        sent = []
        with mock.patch.object(standin.sys, 'stdout') as out:
            out.write.side_effect = sent.append
            standin.HELD = []
            standin.emit({'type': 'system', 'subtype': 'init'})
            self.assertEqual(sent, [])
            standin.release_held()
            self.assertEqual(len(sent), 1)
            self.assertIsNone(standin.HELD)


if __name__ == '__main__':
    unittest.main()
