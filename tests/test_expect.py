import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'fw'))
import expect  # noqa: E402

V = {'multica_commit': 'bfdc2dcd86', 'multica_cli': 'multica v0.17.1 (commit: bfdc2dcd86)'}


class Expect(unittest.TestCase):
    def test_match_and_mismatch(self):
        self.assertEqual(expect.mismatches(V, {'multica_commit': 'bfdc', 'multica_cli': ['v0.17.1', 'bfdc']}), [])
        self.assertEqual(len(expect.mismatches(V, {'multica_commit': 'e1fe10d6', 'missing': 'x'})), 2)

    def test_require(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            expect.require(lambda: self.fail('no check without the variable'))
        with mock.patch.dict(os.environ, {'FAULT_LAB_EXPECT': json.dumps({'multica_commit': 'e1fe'})}):
            with self.assertRaises(SystemExit):
                expect.require(lambda: V)


if __name__ == '__main__':
    unittest.main()
