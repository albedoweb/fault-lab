"""The Multica adapter refuses a build other than the expected one. No binary is run: the build record is given."""
import importlib.util
import os
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')


def load():
    spec = importlib.util.spec_from_file_location('mul_adapter_build', os.path.join(ROOT, 'adapters', 'multica',
                                                                                   'adapter.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ad = load()
PIN = ad.BUILDS['v0.11.1']
MAIN = '4ceffd536603c67620c7460f6c412dcbf092299e'


def info(server, cli=None, modified='false'):
    revs = {'server': server, 'multica': cli or server}
    return lambda path: {'vcs.revision': revs[os.path.basename(path)], 'vcs.modified': modified}


class CheckBuild(unittest.TestCase):
    def setUp(self):
        self.saved = os.environ.pop('FAULT_LAB_MULTICA_EXPECT', None)
        if self.saved:
            self.addCleanup(os.environ.__setitem__, 'FAULT_LAB_MULTICA_EXPECT', self.saved)

    def test_pinned_accepted(self):
        self.assertEqual(ad.check_build('d', info=info(PIN)), PIN)

    def test_main_build_refused_by_default(self):
        with self.assertRaisesRegex(RuntimeError, 'refusing'):
            ad.check_build('d', info=info(MAIN))

    def test_only_one_binary_wrong_is_refused(self):
        with self.assertRaisesRegex(RuntimeError, 'bin/multica'):
            ad.check_build('d', info=info(PIN, cli=MAIN))

    def test_named_build_accepted(self):
        self.assertEqual(ad.check_build('d', MAIN, info=info(MAIN)), MAIN)
        self.assertEqual(ad.check_build('d', 'v0.14.1', info=info(ad.BUILDS['v0.14.1'])), ad.BUILDS['v0.14.1'])

    def test_modified_tree_unknown_name_and_unstamped_binary_refused(self):
        for kwargs in (dict(info=info(PIN, modified='true')), dict(expected='main', info=info(PIN)),
                       dict(info=lambda path: {})):
            with self.assertRaises(RuntimeError):
                ad.check_build('d', **kwargs)


if __name__ == '__main__':
    unittest.main()
