import importlib.util
import os
import unittest

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'adapters', 'hermes_dag', 'fake_endpoint.py')


class LeftForReview(unittest.TestCase):
    def test_parse(self):
        spec = importlib.util.spec_from_file_location('hd_fe', P)
        fe = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fe)
        say = ('b: ok. A Hermes restart left work to review. Read each handoff (a: /x/a.md), check the work and call '
               'omh_dag action=settle')
        nodes = [{'id': 'a', 'state': 'handed_out'}, {'id': 'b', 'state': 'accepted'}]
        self.assertEqual(fe.left_for_review({'say': say, 'nodes': nodes}), ['a'])
        self.assertEqual(fe.left_for_review({'say': 'all good', 'nodes': nodes}), [])


if __name__ == '__main__':
    unittest.main()
