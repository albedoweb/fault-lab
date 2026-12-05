"""The environment switches used by the latest-version recheck (results/latest_recheck.md): the adapters read the Hermes
checkout under test from FAULT_LAB_HERMES_SRC and never fall back to the user's install when it is set."""
import importlib.util
import os
import subprocess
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


class HermesSrc(unittest.TestCase):
    def test_switch_wins_and_default_is_pinned_install(self):
        ad = load('hd_adapter_sw', 'adapters/hermes_dag/adapter.py')
        old = os.environ.pop('FAULT_LAB_HERMES_SRC', None)
        try:
            self.assertEqual(ad.hermes_src(), os.path.expanduser('~/.hermes/hermes-agent'))
            os.environ['FAULT_LAB_HERMES_SRC'] = '/tmp/some-checkout'
            self.assertEqual(ad.hermes_src(), '/tmp/some-checkout')
        finally:
            os.environ.pop('FAULT_LAB_HERMES_SRC', None)
            if old:
                os.environ['FAULT_LAB_HERMES_SRC'] = old

    def test_kanban_versions_reads_the_switch(self):
        d = tempfile.mkdtemp()
        subprocess.run(['git', '-C', d, 'init', '-q'], check=True)
        subprocess.run(['git', '-C', d, '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-q',
                        '--allow-empty', '-m', 'x'], check=True)
        head = subprocess.run(['git', '-C', d, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
        src = open(os.path.join(REPO, 'adapters/hermes_kanban/adapter.py')).read()
        self.assertIn("os.environ.get('FAULT_LAB_HERMES_SRC')", src)
        os.environ['FAULT_LAB_HERMES_SRC'] = d
        try:
            ad = load('hk_adapter_sw', 'adapters/hermes_kanban/adapter.py')
            os.environ['FAULT_LAB'] = d
            h = ad.HermesKanban.__new__(ad.HermesKanban)
            h.home, h.tick = d, 1
            h.hermes = '/usr/bin/true'
            self.assertEqual(h.versions()['hermes_commit'], head)
        finally:
            os.environ.pop('FAULT_LAB_HERMES_SRC', None)


if __name__ == '__main__':
    unittest.main()
