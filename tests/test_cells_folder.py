"""cells/: every finished test of a cell has its files, its row in cells/README.md and a README whose quoted words are
the third reader's, and whose command still reads the records."""
import os
import re
import subprocess
import sys
import unittest

CELLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'cells')
FOLDERS = sorted(n for n in os.listdir(CELLS) if os.path.isdir(os.path.join(CELLS, n)) and n != '__pycache__')


def read(*parts):
    with open(os.path.join(CELLS, *parts), encoding='utf-8') as f:
        return f.read()


def bare(text):
    return ' '.join(re.sub(r'(?m)^[> ]+', '', text).split())


class Cells(unittest.TestCase):
    def test_the_table_names_every_folder_and_no_other(self):
        self.assertEqual(sorted(re.findall(r'\]\(([a-z0-9.-]+)/\) \|$', read('README.md'), re.M)), FOLDERS)

    def test_quoted_words_are_the_third_readers(self):
        for n in FOLDERS:
            result = bare(read(n, sorted(f for f in os.listdir(os.path.join(CELLS, n)) if f.startswith('RESULT'))[-1]))
            readme = read(n, 'README.md')
            quotes = re.findall(r'(?m)(?:^>.*\n)+', readme)
            self.assertEqual(len(quotes), 2, n)  # the sentence and its limits
            for quote in quotes:
                for part in re.split(r'(?m)^>\s*\n', quote):
                    # a line of the list "where the wording goes further" keeps its own heading here
                    if bare(part) != 'Where the wording goes further than the records:':
                        self.assertIn(bare(part), result, n)

    def test_the_command_reads_the_records(self):
        for n in FOLDERS:
            command = re.search(r'```sh\n(.*)\n```', read(n, 'README.md')).group(1)
            command = command.replace('python3', '"%s"' % sys.executable, 1)
            done = subprocess.run(command, shell=True, cwd=os.path.join(CELLS, n), capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, '%s: %s' % (n, done.stderr[-500:]))
            self.assertTrue(done.stdout.strip(), n)

    def test_published_tests_pass(self):
        for n in FOLDERS:
            if os.path.exists(os.path.join(CELLS, n, 'test_judge.py')):
                done = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'test_judge'], cwd=os.path.join(CELLS, n),
                                      capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, '%s: %s' % (n, done.stderr[-1500:]))

    def test_no_smoke_records(self):
        for folder, names, _ in os.walk(CELLS):
            self.assertFalse([x for x in names if 'smoke' in x.lower()], folder)


if __name__ == '__main__':
    unittest.main()
