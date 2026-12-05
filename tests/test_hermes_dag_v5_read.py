"""oh-my-hermes 5.x refuses a shell command with a glob near its store, so the scripted lead names the handoff path
itself there; 4.x keeps the glob (pinned behaviour unchanged). results/presend_checks.md, check 1."""
import importlib.util
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, '..')
sys.path.insert(0, REPO)


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(REPO, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Switch(unittest.TestCase):
    def setUp(self):
        self.store = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.store, 'runtime', 'dag', 'sess1', 'toy'))
        open(os.path.join(self.store, 'runtime', 'dag', 'sess1', 'toy', 'a.md'), 'w').write('x')
        os.environ['FAKE_STORE'] = self.store
        os.environ['FAKE_RUN_DIR'] = tempfile.mkdtemp()

    def test_pinned_keeps_glob(self):
        os.environ['FAKE_HANDOFF_EXPLICIT'] = '0'
        ep = load('hd_ep_pin', 'adapters/hermes_dag/fake_endpoint.py')
        self.assertIn('/dag/*/toy/a.md', ep.handoff_glob('a'))

    def test_v5_names_the_path(self):
        os.environ['FAKE_HANDOFF_EXPLICIT'] = '1'
        ep = load('hd_ep_v5', 'adapters/hermes_dag/fake_endpoint.py')
        self.assertEqual(ep.handoff_glob('a'), os.path.join(self.store, 'runtime', 'dag', 'sess1', 'toy', 'a.md'))
        self.assertIn('*', ep.handoff_glob('b'))  # nothing to resolve: falls back to the glob

    def test_omh_major(self):
        ad = load('hd_ad_v5', 'adapters/hermes_dag/adapter.py')
        d = tempfile.mkdtemp()
        self.assertEqual(ad.omh_major(d), 0)
        open(os.path.join(d, 'plugin.yaml'), 'w').write('name: omh\nversion: "5.0.3"\n')
        self.assertEqual(ad.omh_major(d), 5)
        open(os.path.join(d, 'plugin.yaml'), 'w').write('name: omh\nversion: "4.0.7"\n')
        self.assertEqual(ad.omh_major(d), 4)


if __name__ == '__main__':
    unittest.main()
