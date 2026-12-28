"""Every public text about a result was read against the records by somebody else, and again after a change or a new run."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tracker'))
import readings  # noqa: E402


class Readings(unittest.TestCase):
    def ask(self, text='It stops.', folders=1, seen=1, extra=None):
        read = {'texts': {'finding x': {'sha': readings.sha('It stops.'), 'by': 'reader 1'}},
                'folders': {'trials/a': {'folders': seen, 'by': 'reader 1', 'texts': ['finding x']}}}
        return readings.problems({'finding x': text}, {'trials/a': folders, **(extra or {})}, read)

    def test_all_read(self):
        self.assertEqual(self.ask(), [])

    def test_a_changed_sentence_is_refused(self):
        self.assertIn('changed since', self.ask(text='It always stops.')[0])

    def test_new_runs_in_a_new_folder_are_refused(self):
        self.assertIn('new runs', self.ask(extra={'trials/b': 1})[0])

    def test_new_runs_in_a_known_folder_are_refused(self):
        self.assertIn('2 folders in it, 1 when', self.ask(folders=2)[0])

    def test_the_public_texts(self):
        self.assertEqual(readings.problems(readings.texts(), readings.folders(), readings.load()), [])


if __name__ == '__main__':
    unittest.main()
