"""Tests for prereg/check_clean.py: each rule fires on a planted example, ordinary text passes, the ignore marker works,
and the repository itself is clean. The planted values are assembled from fragments so that this file passes its own
scan."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, os.path.join(ROOT, 'prereg'))
sys.path.insert(0, ROOT)
import check_clean as cc  # noqa: E402
import counted_runs as cr  # noqa: E402

NAMES = {'planted-owner'}
HOSTS = {'planted-host'}


def rules(text):
    return sorted({r for _, r, _ in cc.scan_text('f.txt', text, NAMES, HOSTS)})


class RuleTests(unittest.TestCase):
    def test_ordinary_text_passes(self):
        self.assertEqual(rules('run the cell with FAULT_LAB set; sha256 ' + 'a' * 64 + '\nhttp://127.0.0.1:18951/v1\n'), [])

    def test_home_paths(self):
        self.assertEqual(rules('open ' + '/Us' + 'ers/jane/projects/x'), ['home_path'])
        self.assertEqual(rules('cd ' + '/ho' + 'me/jane/x'), ['home_path'])
        self.assertEqual(rules('C:' + '\\Us' + 'ers\\jane\\x'), ['home_path'])

    def test_relative_paths_that_contain_home_are_not_home_paths(self):
        self.assertEqual(rules('$FAULT_LAB/hermes/home/installs and multica-pin/home/.multica'), [])

    def test_placeholder_home_names_pass(self):
        self.assertEqual(rules('~/.config and ' + '/ho' + 'me/user/x and ' + '/Us' + 'ers/you/x'), [])

    def test_host_and_owner_names(self):
        self.assertEqual(rules('ssh planted-host now'), ['host_name'])
        self.assertEqual(rules('written by Planted-Owner'), ['user_name'])
        self.assertEqual(rules('xplanted-hostx'), [])   # inside a longer word

    def test_secret_shapes(self):
        self.assertEqual(rules('key = ' + 'sk' + '-' + 'a1' * 15), ['secret'])
        self.assertEqual(rules('t = ' + 'ghp' + '_' + 'A' * 36), ['secret'])
        self.assertEqual(rules('-----BEGIN ' + 'RSA PRIVATE KEY-----'), ['secret'])
        self.assertEqual(rules('AKIA' + 'ABCDEFGHIJKLMNOP'), ['secret'])

    def test_secret_assignment_needs_a_real_looking_value(self):
        self.assertEqual(rules('api_key = "' + 'Zx9' * 8 + '"'), ['secret'])
        self.assertEqual(rules('api_key = "fake-key-for-the-fake-endpoint"'), [])
        self.assertEqual(rules('token = os.environ["X"]'), [])
        self.assertEqual(rules('"sha256": "' + 'a' * 64 + '"'), [])

    def test_email(self):
        self.assertEqual(rules('write to jane@corp.' + 'io'), ['email'])
        self.assertEqual(rules('4894089+someone@users.noreply.github.com and lab@example.invalid'), [])

    def test_ip_addresses(self):
        self.assertEqual(rules('server 203' + '.1.2.3'), ['ip_address'])
        self.assertEqual(rules('127.0.0.1 0.0.0.0 169.254.1.2 10.0.0.5 192.0.2.7 version 3.15.2'), [])

    def test_banned_words(self):
        self.assertEqual(rules('the ' + 'Pango' + 'loop engine'), ['banned_word'])
        self.assertEqual(rules('a ' + 'pango' + 'lin'), ['banned_word'])

    def test_ignore_marker(self):
        self.assertEqual(rules('server 203' + '.1.2.3  # check-clean: ignore'), [])

    def test_line_numbers(self):
        got = list(cc.scan_text('f.txt', 'ok\nok\nserver 203' + '.1.2.3\n', NAMES, HOSTS))
        self.assertEqual([n for n, _, _ in got], [3])


class RepositoryTests(unittest.TestCase):
    def test_own_names_are_read_at_run_time(self):
        names, hosts = cc.own_names()
        self.assertTrue(all(isinstance(n, str) for n in names | hosts))

    def test_known_addresses_only_in_their_records(self):
        hit = lambda path, text: [f[1] for f in cc.scan_text(path, text, set(), set())]
        inside, docker = 'pairs/payment-twice-conductor/counted/x/bank.log', '.'.join(('172', '18', '0', '4'))
        self.assertEqual(hit(inside, docker), [])
        self.assertEqual(hit('tracker/x.md', docker), ['ip_address'])
        self.assertEqual(hit(inside, '.'.join(('172', '19', '0', '4'))), ['ip_address'])

    def test_the_repository_is_clean(self):
        """Every tracked file and every untracked file git does not ignore, scanned with this machine's login and host
        name (and the words in CHECK_CLEAN_WORDS). On a finding the message names file and line, never the value."""
        names, hosts = cc.own_names()
        bad = []
        for p in cc.files(False):
            if p.endswith(cc.TEXT_SKIP_SUFFIX):
                continue
            text = cc.read(p, False)
            if text is None:
                continue
            for n, rule, _ in cc.scan_text(p, text, names, hosts):
                bad.append('%s:%d %s' % (p, n, rule))
            for rx in cc.BANNED:
                if rx.search(p):
                    bad.append('%s file name %s' % (p, 'banned_word'))
        self.assertEqual(bad[:10], [])

    def test_main_reports_a_planted_finding_in_a_temporary_file(self):
        # scan_text on a temporary file's text, as main() does for each file
        d = tempfile.mkdtemp()
        p = os.path.join(d, 'x.txt')
        with open(p, 'w') as f:
            f.write('see ' + '/Us' + 'ers/jane/x\n')
        with open(p) as f:
            got = list(cc.scan_text(p, f.read(), set(), set()))
        self.assertEqual([r for _, r, _ in got], ['home_path'])


class PinTests(unittest.TestCase):
    def test_missing_scratch_pins_are_refused(self):
        d = tempfile.mkdtemp()
        why = cr.check_pins({'FAULT_LAB': d})
        self.assertEqual(len(why), 2)


if __name__ == '__main__':
    unittest.main()
