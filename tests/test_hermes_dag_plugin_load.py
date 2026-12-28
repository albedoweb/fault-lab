"""A plugin that did not load is named by what Hermes logged: only a logged time out is called a time limit."""
import importlib.util
import os
import tempfile
import unittest

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(REPO, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rh = load('hd_run_load', 'adapters/hermes_dag/run_hd.py')
ad = load('hd_ad_load', 'adapters/hermes_dag/adapter.py')

REFUSED = 'omh plugin requires Hermes ">=0.21.1"; running Hermes <unknown>'
SLOW = 'load timed out after 10s (import + register() never returned)'


class PluginLoad(unittest.TestCase):
    def stats(self, error):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, 'home', 'logs'))
        with open(os.path.join(d, 'home', 'logs', 'agent.log'), 'w') as f:
            f.write("2026-01-01 WARNING hermes_cli.plugins: Failed to load plugin 'omh': %s\n" % error)
        a = ad.HermesDag.__new__(ad.HermesDag)
        a.home, a.run_dir = os.path.join(d, 'home'), d
        return a.hook_stats()

    def test_a_refusal_is_not_called_a_time_limit(self):
        s = self.stats(REFUSED)
        self.assertEqual((s['plugin_load_failed'], s['plugin_load_error']), (1, REFUSED))
        reason, note = rh.plugin_load_notes(s['plugin_load_error'])
        for text in (reason, note):
            self.assertIn(REFUSED, text)
            self.assertNotIn('machine load', text)
            self.assertNotIn('10 s', text)

    def test_a_logged_time_out_still_reads_as_one(self):
        reason, note = rh.plugin_load_notes(self.stats(SLOW)['plugin_load_error'])
        self.assertIn('timed out', reason)
        self.assertIn('machine load', note)


if __name__ == '__main__':
    unittest.main()
