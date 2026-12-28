"""The count of old workers that the system itself stopped (Dec 28, 2026): from the records, and on the page."""
import json
import os
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*path):
    with open(os.path.join(REPO, *path), encoding='utf-8') as f:
        return f.read()


class OldWorker(unittest.TestCase):
    def test_counts(self):
        got = {c['cell']: c['system_stopped'] for c in json.loads(read('tracker', 'cells.json')) if 'system_stopped' in c}
        self.assertEqual(got, {'mul.f12a': 0, 'mul.f12b': 0, 'pc.f12a.group': 3, 'pc.f12b.group': 3})

    def test_on_the_pages(self):
        self.assertIn('stopped it itself in 6 of 6 runs', read('tracker', 'site', 'systems', 'paperclip', 'index.html'))
        self.assertIn('in 6 runs without a result, the records do not show',
                      read('tracker', 'site', 'systems', 'multica', 'index.html'))


if __name__ == '__main__':
    unittest.main()
