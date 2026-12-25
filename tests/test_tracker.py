"""The findings table: its data agree with the run folders, and the status follows from the checks."""
import json
import os
import re
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tracker'))
import build  # noqa: E402
import cells  # noqa: E402
import check_releases  # noqa: E402
import versions  # noqa: E402

CLASSES = ('Processes that live too long', 'Waiting and noticing', 'State after a restart', 'Two workers, one task',
           'Promises that do nothing')
SECTIONS = ['What you see', 'Why it happens', 'Check your own system', 'How to fix it', 'Where I saw it', 'Read more']


def recorded_verdicts():
    out = {}
    for name in ('round1.jsonl', 'round2.jsonl'):
        with open(os.path.join(REPO, 'records', name), encoding='utf-8') as f:
            for line in f:
                r = json.loads(line)
                out[r['evidence'].rstrip('/')] = r['verdict']
    return out


def finding(*fixes):
    return {'id': 'x', 'fix_releases': [{'version': v, 'released_at': '2026-01-02T00:00:00Z', 'url': ''} for v in fixes]}


def check(version, ok, failed, date='2026-01-01', inconclusive=0):
    return {'finding': 'x', 'version': version, 'date': date, 'kind': 'trial', 'ok': ok, 'failed': failed, 'inconclusive': inconclusive}


class Data(unittest.TestCase):
    def test_every_run_exists_and_has_the_recorded_verdict(self):
        recorded = recorded_verdicts()
        for c in build.read_lines('checks.jsonl'):
            for r in c['runs']:
                with open(os.path.join(REPO, r['path'], 'verdict.json'), encoding='utf-8') as f:
                    own = json.load(f)['oracle']
                self.assertEqual(r['verdict'], recorded.get(r['path'], own), r['path'])
                self.assertIn(c['date'].replace('-', ''), r['path'])
            for key in ('ok', 'failed', 'inconclusive'):
                self.assertEqual(c[key], sum(r['result'] == key for r in c['runs']))

    def test_result_follows_the_verdict_unless_a_note_says_why(self):
        for c in build.read_lines('checks.jsonl'):
            for r in c['runs']:
                plain = {'PASS': 'ok', 'REFUSED_OK': 'ok', 'FAIL': 'failed', 'INCONCLUSIVE': 'inconclusive'}[r['verdict']]
                if r['result'] != plain:
                    self.assertIn('note', c, r['path'])

    def test_no_run_is_listed_twice_for_one_finding(self):
        seen = [(c['finding'], r['path']) for c in build.read_lines('checks.jsonl') for r in c['runs']]
        self.assertEqual(len(seen), len(set(seen)))

    def test_every_finding_has_a_problem_and_every_problem_a_finding_and_a_text(self):
        folder = os.path.join(REPO, 'tracker', 'problems')
        problems = build.read_lines(os.path.join('problems', 'problems.jsonl'))
        slugs = [p['slug'] for p in problems]
        self.assertEqual(len(slugs), len(set(slugs)))
        self.assertEqual({f['problem'] for f in build.read_lines('findings.jsonl')}, set(slugs))
        self.assertEqual({n[:-3] for n in os.listdir(folder) if n.endswith('.md')}, set(slugs))
        for p in problems:
            self.assertIn(p['class'], CLASSES)
            with open(os.path.join(folder, p['slug'] + '.md'), encoding='utf-8') as f:
                text = f.read()
            self.assertEqual(re.findall(r'^## (.+)$', text, re.M), SECTIONS, p['slug'])
            self.assertEqual(text.count('[cases]'), 1)

    def test_written_files_are_current(self):
        rows = build.load()
        for path, text in build.outputs(rows):
            with open(path, encoding='utf-8') as f:
                self.assertEqual(f.read(), text)

    def test_every_row_has_its_anchor(self):
        text = build.page(build.load())
        ids = re.findall(r'<tbody id="([^"]+)"', text)
        self.assertEqual(sorted(ids), sorted(f['id'] for f in build.read_lines('findings.jsonl')))
        self.assertIn('puppetmaster-332', ids)


    def test_open_first_then_newest_report(self):
        rows = build.load()
        places = [build.ORDER.index(r['status']) for r in rows]
        self.assertEqual(places, sorted(places))
        for a, b in zip(rows, rows[1:]):
            if a['status'] == b['status']:
                self.assertGreater(a['reported_at'], b['reported_at'])

    def test_headline_leaves_out_zero_parts(self):
        text = ' '.join(build.summary([{'status': build.OPEN}, {'status': build.FIXED}]))
        self.assertEqual(text, '2 found 1 fixed and checked 1 open')


class Cells(unittest.TestCase):
    """tracker/cells.json: one entry per tested cell, for the block of squares."""

    def setUp(self):
        with open(cells.OUT) as f:
            self.text = f.read()
        self.cells = json.loads(self.text)

    def pick(self, rnd):
        return [c for c in self.cells if c['round'] == rnd]

    def test_file_is_what_the_records_give(self):
        self.assertEqual(self.text, cells.text())

    def test_counts(self):
        self.assertEqual([len(self.pick(r)) for r in (1, 2)], [125, 91])
        self.assertEqual([sum(len(c['runs']) for c in self.pick(r)) for r in (1, 2)], [161, 241])
        self.assertEqual(len({c['cell'] for c in self.cells}), 216)
        runs = [r for c in self.cells for r in c['runs']]
        self.assertEqual(len(set(runs)), 402)
        for c in self.cells:
            self.assertEqual(sum(c['outcomes'].values()), len(c['runs']), c['cell'])
            for r in c['runs'] + (c['later'] or {'runs': []})['runs']:
                self.assertTrue(os.path.isdir(os.path.join(REPO, r)), r)

    def test_round1_agrees_with_results_md(self):
        with open(os.path.join(REPO, 'results', 'RESULTS.md')) as f:
            line = re.search(r'Verdicts of the other 157 runs: (.*?)\.', f.read()).group(1)
        want = {k: int(n) for k, n in re.findall(r'([A-Z_]+\*?) (\d+)', line)}
        got = {}
        for c in self.pick(1):
            if c['role'] != 'not reachable':
                for v, n in c['verdicts'].items():
                    got[v] = got.get(v, 0) + n
        self.assertEqual(got, want)
        self.assertEqual(sum(c['role'] == 'not reachable' for c in self.pick(1)), 4)

    def test_round2_agrees_with_round2_md(self):
        word = {'HANDLED': 'handled', 'FLAGGED': 'warned', 'STOPPED': 'stopped', 'NOT HANDLED': 'not handled',
                'NOT EXERCISED': 'no result'}
        published = cells.published_round2()
        self.assertEqual({c['cell'] for c in self.pick(2)}, set(published))
        for c in self.pick(2):
            _, outcome, promise = published[c['cell']]
            m = re.match(r'(NOT HANDLED|NOT EXERCISED|HANDLED|FLAGGED|STOPPED)', outcome)
            self.assertEqual(c['result'], word[m.group(1)], c['cell'])
            self.assertEqual(int(re.search(r'(\d+)/(\d+)', outcome).group(2)), len(c['runs']), c['cell'])
            self.assertEqual(promise is not None, c['result'] == 'not handled', c['cell'])

    def test_only_published_faults(self):
        known = {'none', 'F1', 'F7a', 'F7b', 'F2', 'F3', 'F4a', 'F4b', 'F5a', 'F5b', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12a', 'F12b',
                 'F15a', 'F15b', 'F16', 'F17', 'F18', 'F19'}
        self.assertLessEqual({c['fault'] for c in self.pick(2)}, known)
        self.assertEqual({c['fault'] for c in self.pick(1)} - known, {'F13a', 'F13b', 'F13c', 'F14'})


class Pages(unittest.TestCase):
    """The site as it is built: links between the pages, placeholders, figures."""

    @classmethod
    def setUpClass(cls):
        cls.files = {os.path.relpath(path, build.SITE): text for path, text in build.outputs(build.load())}
        cls.pages = {name: text for name, text in cls.files.items() if name.endswith('.html')}

    def test_every_link_and_picture_inside_the_site_exists(self):
        for name, text in self.pages.items():
            for target in re.findall(r'(?:href|src|srcset)="([^"]+)"', text):
                if re.match(r'https?:|data:', target):
                    continue
                path, _, anchor = target.partition('#')
                found = os.path.normpath(os.path.join(os.path.dirname(name), path)) if path else name
                if path in ('', '.') or path.endswith('/'):
                    found = name if not path else os.path.normpath(os.path.join(found, 'index.html'))
                self.assertIn(found, self.files, (name, target))
                if anchor:
                    self.assertIn('id="%s"' % anchor, self.files[found], (name, target))

    def test_only_the_visit_counter_loads_something_from_outside(self):
        self.assertIn("if (location.hostname === 'faults.albedoweb.com') {", build.COUNTER)
        self.assertEqual(re.findall(r'https?://[^\'"]+', build.COUNTER), ['https://static.cloudflareinsights.com/beacon.min.js'])
        for name, text in self.pages.items():
            self.assertEqual(text.count(build.COUNTER + '\n</body>'), 1, name)
            rest = text.replace(build.COUNTER, '')
            self.assertNotRegex(rest, r'<(script|iframe|link rel="(stylesheet|preload|preconnect))|@import|url\(', name)
            self.assertNotRegex(rest, r'(src|srcset)="(https?:)?//', name)

    def test_problem_pages_are_complete(self):
        for p in build.problems():
            text = self.pages[os.path.join('problems', p['slug'], 'index.html')]
            url = build.URL + 'problems/%s/' % p['slug']
            self.assertNotRegex(text, r'\*\*|```|\[(picture|cases)')
            self.assertIn('<link rel="canonical" href="%s">' % url, text)
            self.assertIn('<loc>%s</loc>' % url, self.files['sitemap.xml'])
            self.assertIn('href="problems/%s/"' % p['slug'], self.pages['index.html'])
            self.assertTrue(os.path.exists(os.path.join(build.SITE, 'problems', p['slug'], 'preview.png')), p['slug'])
            self.assertLessEqual(len(p['description']), 160)
            self.assertNotRegex(re.sub(r'<(style|pre)>.*?</\1>', '', text, flags=re.S), r'\b[FC]\d+[a-z]?\b')

    def test_every_class_is_used_and_described(self):
        listed = [c['class'] for c in build.read_lines(os.path.join('problems', 'classes.jsonl'))]
        self.assertEqual(listed, list(CLASSES))
        self.assertEqual(set(listed), {p['class'] for p in build.problems()})


class Status(unittest.TestCase):
    def status(self, f, *checks):
        a = build.assess(f, list(checks))
        return a['status'], a['fixed_in'] and a['fixed_in']['version']

    def test_statuses(self):
        self.assertEqual(self.status(finding(), check('1.0', 0, 3)), (build.OPEN, None))
        self.assertEqual(self.status(finding('1.1'), check('1.0', 0, 3)), (build.RELEASED, None))
        self.assertEqual(self.status(finding('1.1'), check('1.0', 0, 3), check('1.2', 3, 0)), (build.FIXED, '1.1'))
        self.assertEqual(self.status(finding('1.1'), check('1.0', 0, 3), check('1.2', 2, 1)), (build.INCOMPLETE, None))
        self.assertEqual(self.status(finding('1.1'), check('1.1', 3, 0), check('1.2', 0, 3)), (build.BACK, None))

    def test_second_fix_after_an_incomplete_one(self):
        old = check('1.0', 0, 3), check('1.2', 2, 1)
        self.assertEqual(self.status(finding('1.1', '1.3'), *old), (build.RELEASED, None))
        self.assertEqual(self.status(finding('1.1', '1.3'), *old, check('1.3', 3, 0)), (build.FIXED, '1.3'))

    def test_an_inconclusive_run_alone_decides_nothing(self):
        self.assertEqual(self.status(finding('1.1'), check('1.0', 0, 3), check('1.1', 0, 0, inconclusive=1)), (build.RELEASED, None))

    def test_a_pass_without_a_claimed_fix_is_refused(self):
        with self.assertRaises(ValueError):
            build.assess(finding(), [check('1.0', 3, 0)])


class Releases(unittest.TestCase):
    def test_version_order(self):
        order = ['0.1.0-beta.9', '0.1.0-beta.10', '0.1.0', 'v0.9.1', 'v0.10.0']
        self.assertEqual(sorted(order, key=versions.key), order)

    def test_newest_github_is_the_last_published_stable_one(self):
        def r(tag, at, pre=False):
            return {'tag_name': tag, 'published_at': at, 'prerelease': pre, 'draft': False}
        found = check_releases.newest_github([r('v2026.9.24', '2026-09-24T00:00:00Z'), r('v1.1.1', '2026-12-24T00:00:00Z'),
                                              r('other-v9.0.0', '2026-12-25T00:00:00Z'), r('v1.2.0', '2026-12-25T00:00:00Z', True)], 'a/b')
        self.assertEqual(found['version'], 'v1.1.1')

    def test_a_failed_lookup_keeps_the_old_entry_and_is_reported(self):
        def broken(url):
            raise OSError('no network')
        old = {'Multica': {'version': 'v1.0.0', 'looked_up_at': 'then'}}
        new, errors = check_releases.update(old, 'now', broken)
        self.assertEqual(new, old)
        self.assertEqual(len(errors), len(check_releases.SOURCES))


if __name__ == '__main__':
    unittest.main()
