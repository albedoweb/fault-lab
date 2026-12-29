"""The findings table: its data agree with the run folders, and the status follows from the checks."""
import collections
import json
import os
import re
import sys
import unittest
import unittest.mock
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tracker'))
import build  # noqa: E402
import cells  # noqa: E402
import check_releases  # noqa: E402
import look  # noqa: E402
import names  # noqa: E402
import pages  # noqa: E402
import squares  # noqa: E402
import systems  # noqa: E402
import versions  # noqa: E402

CLASSES = ('Processes that live too long', 'State after a restart', 'Two workers, one task',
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


def own_verdict(folder):
    """The rounds write `oracle`, the trial.* runs `verdict`; the runs of trials/stall_pm.py only count the starts of the one step."""
    path = os.path.join(folder, 'verdict.json')
    report = os.path.join(folder, 'report.txt')
    if not os.path.exists(path) and os.path.exists(report):  # hermes-1.1.2-children: which children were alive after the limit
        with open(report, encoding='utf-8') as f:
            children = [line.split() for line in f if ' child ' in line and ' pid ' in line]
        assert children, report
        return 'FAIL' if any(words[-1] == 'alive' for words in children) else 'PASS'
    if not os.path.exists(path):
        with open(os.path.join(folder, 'result.json'), encoding='utf-8') as f:
            return 'FAIL' if json.load(f)['starts'] > 1 else 'PASS'
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    return data['oracle'] if 'oracle' in data else data['verdict']


def finding(*fixes):
    return {'id': 'x', 'fix_releases': [{'version': v, 'released_at': '2026-01-02T00:00:00Z', 'url': ''} for v in fixes]}


def check(version, ok, failed, date='2026-01-01', inconclusive=0):
    return {'finding': 'x', 'version': version, 'date': date, 'kind': 'trial', 'ok': ok, 'failed': failed, 'inconclusive': inconclusive}


class Data(unittest.TestCase):
    def test_every_run_exists_and_has_the_recorded_verdict(self):
        recorded = recorded_verdicts()
        for c in build.read_lines('checks.jsonl'):
            for r in c['runs']:
                own = own_verdict(os.path.join(REPO, r['path']))
                self.assertEqual(r['verdict'], recorded.get(r['path'], own), r['path'])
                self.assertIn(c['date'].replace('-', ''), r['path'].replace('-', ''))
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

    def test_every_problem_has_a_finding_and_a_text_and_a_finding_without_one_has_a_title(self):
        folder = os.path.join(REPO, 'tracker', 'problems')
        problems = build.read_lines(os.path.join('problems', 'problems.jsonl'))
        slugs = [p['slug'] for p in problems]
        self.assertEqual(len(slugs), len(set(slugs)))
        findings = build.read_lines('findings.jsonl')
        self.assertEqual({f['problem'] for f in findings if f['problem']}, set(slugs))
        for f in findings:
            self.assertTrue(f['problem'] or f['title'], f['id'])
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
            with open(path, 'rb') as f:
                self.assertEqual(f.read(), text if isinstance(text, bytes) else text.encode('utf-8'), path)

    def test_the_front_page_holds_every_report_of_mine_once(self):
        text, rows = build.front(build.load()), build.load()
        table = text.split(build.MARKS[0])[1].split(build.MARKS[1])[0]
        waiting = build.read_lines('reports_without_row.jsonl')
        mine = [r for r in rows if r['reported_by'] == 'us']
        self.assertFalse({w['report_url'] for w in waiting} & {r['report_url'] for r in rows})
        for r in mine + waiting:
            self.assertEqual(table.count('](%s)' % r['report_url']), 1, r['report_url'])
        self.assertEqual(table.count('\n| '), len(mine) + len(waiting) + 1)
        closed = [w for w in waiting if w['state'] != 'open']
        self.assertEqual('closed as fixed and not checked again yet' in table, any(not w.get('checked') for w in closed))
        self.assertEqual('closed as fixed and checked again in trial runs only' in table, any(w.get('checked') for w in closed))
        for w in closed:
            row = next(x for x in table.splitlines() if w['report_url'] in x)
            self.assertIn(w['fix'], row)
            self.assertIn(w.get('checked', 'records'), row)
            self.assertNotIn('none yet', row)
        for w in waiting:
            self.assertTrue(w['records'] is None or w['records'].startswith('https://') or os.path.isdir(os.path.join(REPO, w['records'])))

    def test_every_row_has_its_anchor(self):
        text = dict(pages.outputs(build.load()))['']
        for f in build.read_lines('findings.jsonl'):
            self.assertEqual(text.count(' id="%s"' % f['id']), 1, f['id'])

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
        counted = [[c for c in self.pick(r) if 'kind' not in c] for r in (1, 2)]
        self.assertEqual([len(x) for x in counted], [125, 91])
        self.assertEqual([sum(len(c['runs']) for c in x) for x in counted], [161, 241])
        self.assertEqual([c['cell'] for c in self.cells if 'kind' in c], ['hermes-dag:f%s-skill' % f for f in ('3', '4a', '4b')])
        self.assertEqual(len({c['cell'] for c in self.cells}), 219)
        runs = [r for c in self.cells for r in c['runs']]
        self.assertEqual(len(set(runs)), 411)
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
            if c['role'] != 'not reachable' and 'kind' not in c:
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
            if c['cell'] in cells.OUR_COMMAND:  # the table keeps the word of the round; the line under it corrects it
                self.assertEqual((m.group(1), c['result'], c['promise']), ('NOT HANDLED', 'no result', None))
                continue
            if c['cell'] == 'mul.f7b':  # the same: a missing record, amendments.md, December 29, 2026
                self.assertEqual((m.group(1), c['result'], c['promise']), ('HANDLED', 'no result', None))
                continue
            self.assertEqual(c['result'], word[m.group(1)], c['cell'])
            self.assertEqual(int(re.search(r'(\d+)/(\d+)', outcome).group(2)), len(c['runs']), c['cell'])
            self.assertEqual(promise is not None, c['result'] == 'not handled', c['cell'])

    def test_only_published_faults(self):
        known = {'none', 'F1', 'F7a', 'F7b', 'F2', 'F3', 'F4a', 'F4b', 'F5a', 'F5b', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12a', 'F12b',
                 'F15a', 'F15b', 'F16', 'F17', 'F18', 'F19'}
        self.assertLessEqual({c['fault'] for c in self.pick(2)}, known)
        self.assertEqual({c['fault'] for c in self.pick(1)} - known, {'F13a', 'F13b', 'F13c', 'F14'})


class DriverRules(unittest.TestCase):
    """amendments.md, "my driver and the system's own rules"."""

    def setUp(self):
        with open(cells.OUT) as f:
            self.cells = {c['cell']: c for c in json.load(f)}

    def test_the_main_cell_is_the_one_that_follows_the_rules(self):
        """No label of a cell says the lead does what the system tells it: my lead follows the tool's answers, not the skill."""
        for c in self.cells.values():
            label = names.setting(c) or ''
            self.assertNotRegex(label, r'lead does what .* tells it', c['cell'])
        for main, extra in (('hermes-dag:f6-declared', 'hermes-dag:f6'), ('hermes-dag:f9-reason', 'hermes-dag:f9'),
                            ('hd.f7.follow', 'hd.f7'), ('openworker:f13b-stamp-fp', 'openworker:f13b-stamp'),
                            ('openworker:f14-check-fp', 'openworker:f14-check'), ('hermes-dag:f3-skill', 'hermes-dag:f3'),
                            ('hermes-dag:f4a-skill', 'hermes-dag:f4a'), ('hermes-dag:f4b-skill', 'hermes-dag:f4b')):
            self.assertEqual(self.cells[main]['role'], 'main', main)
            got = self.cells[extra]['group'], self.cells[main]['group']
            self.assertIn(got, ((None, None), ('mine', None), (None, 'later')), (main, extra))

    def test_which_tests_are_results(self):
        """amendments.md, "which tests count as results": the numbers of the entry, counted from the records."""
        drawn = squares.load()
        got = collections.Counter(c['x'] for c in drawn)
        self.assertEqual(got, {'handled': 75, 'stopped': 17, 'warned': 3, 'not-handled': 77, 'no-result': 10,
                               'control': 18, 'extra': 11, 'mine': 5, 'later': 3})
        self.assertEqual((len(squares.results(drawn)), len(drawn)), (182, 219))
        by = {}
        for c in self.cells.values():
            by.setdefault(c['group'], []).append(c)
        self.assertEqual(sorted(c['cell'] for c in by['mine']), sorted(cells.MINE))
        self.assertEqual({c.get('kind') for c in by['later']}, {'later run'})
        self.assertEqual({c['role'] for c in by['extra']}, {'extra', 'not reachable'})
        self.assertEqual({c['role'] for c in by[None]}, {'main', 'option'})
        self.assertEqual(sum(c['round'] == 2 for c in by['extra']), 7)  # the supplementary cells of the plan of round 2
        # what the 16 tests that now stand apart and the 3 later trials say on their cards
        self.assertEqual(collections.Counter(c['result'] for g in ('extra', 'mine', 'later') for c in by[g]),
                         {'not handled': 9, 'no result': 6, 'handled': 3, 'stopped': 1})
        for c in drawn:
            if c['x'] in ('extra', 'mine'):
                self.assertIn('not', squares.ROLE[c['ro']])

    def test_what_handled_means_is_counted_from_the_cells(self):
        drawn = squares.load()
        good = [len(c['u']) for c in drawn if c['x'] == 'handled']
        words = squares.handled_how(drawn)
        self.assertIn('Of these %d tests, %d were run once and %d were run three times' % (len(good), good.count(1), good.count(3)), words)
        self.assertEqual(good.count(1) + good.count(3), len(good))
        self.assertIn('no proof', words)
        self.assertIn(squares.HANDLED_LAST, pages.WORDS)
        with self.assertRaises(KeyError):  # a number of runs with no word is not left out in silence
            squares.handled_how([{'x': 'handled', 'u': ['r'] * 7}])

    def test_being_run_again_has_its_own_count(self):
        drawn = squares.load()
        waiting = [c for c in drawn if c['x'] == 'rerun']
        self.assertEqual(len(waiting), len(cells.RERUN))
        for name in cells.RERUN:
            c = self.cells[name]
            self.assertEqual(c['result'], cells.AGAIN, name)
            self.assertEqual(list(c['outcomes']), [cells.AGAIN], name)
            self.assertIn('FAIL', c['verdicts'], name)  # the old record says what it said
            self.assertTrue(c['runs'] and all(os.path.isdir(os.path.join(REPO, r)) for r in c['runs']), name)
        block, data = squares.block(drawn, '')
        self.assertEqual('data-val="rerun"' in block, bool(cells.RERUN))
        self.assertEqual('Being run again' in block, bool(cells.RERUN))
        for c in waiting:
            self.assertEqual(squares.runs_phrase(c['cx'], c['c']), squares.RERUN_PHRASE)

    def test_the_later_runs_with_a_lead_that_follows_the_skill(self):
        """The frozen checker decides; the versions stay apart; the F3 text tells both halves."""
        for fault, result in (('3', 'not handled'), ('4a', 'handled'), ('4b', 'handled')):
            c = self.cells['hermes-dag:f%s-skill' % fault]
            self.assertEqual((c['result'], c['later']['result'], c['kind']), (result, result, 'later run'))
            self.assertEqual((len(c['runs']), len(c['later']['runs']), c['later']['version']), (3, 3, 'v7.0.0'))
            for part in ('my script', 'not counted', '4.0.7', 'v7.0.0', 'not added up'):
                self.assertIn(part, c['note'])
        note = self.cells['hermes-dag:f3-skill']['note']
        self.assertIn('before B’s file existed', note)
        self.assertIn('all four files were valid at the end', note)

    def test_two_cells_that_read_handled_for_my_side(self):
        for name in ('hermes-kanban:f6-check', 'openworker:f8-stamp'):
            self.assertEqual(self.cells[name]['result'], 'no result', name)


class Documented(unittest.TestCase):
    """tracker/documented.json: a second field beside the result. It never changes a result or a count."""

    def setUp(self):
        with open(os.path.join(build.HERE, 'documented.json')) as f:
            self.entries = json.load(f)['cells']
        with open(cells.OUT) as f:
            self.cells = {c['cell']: c for c in json.load(f)}
        self.files = {os.path.relpath(path, build.SITE): text for path, text in build.outputs(build.load())}

    def test_the_25_tests_and_their_results(self):
        self.assertEqual(collections.Counter(self.cells[c]['result'] for c in self.entries), {'not handled': 23, 'warned': 2})
        for cell, d in self.entries.items():
            self.assertEqual(set(d), {'line', 'place', 'harm'}, cell)
            self.assertRegex(d['place'], r'^[\w.-]+/[\w.-]+@[\w.-]+:[^:]+:\d+$', cell)
            self.assertIsNone(self.cells[cell]['promise'], cell)

    def test_every_one_says_it_on_its_card_and_in_the_table(self):
        self.assertEqual(sum('d' in c for c in squares.load()), 25)
        table = ''.join(t for n, t in self.files.items() if n.startswith('systems/'))
        self.assertEqual(table.count('Documented by the system. Its own text says:'), 25)
        for d in squares.documented().values():
            self.assertIn(build.e(d['u']), table)
            self.assertIn(squares.js(d['u']), self.files['index.html'])
        self.assertIn('documented does not mean safe', self.files['index.html'])

    def test_without_the_file_the_squares_are_the_same(self):
        with_it = squares.load()
        with mock.patch.object(squares, 'documented', return_value={}):
            without = squares.load()
        self.assertEqual([{k: v for k, v in c.items() if k != 'd'} for c in with_it], without)

    def test_an_unknown_cell_stops_the_build(self):
        with mock.patch.object(squares, 'documented', return_value={'no:such': {}}):
            self.assertRaises(ValueError, squares.load)

    @unittest.skipUnless(os.environ.get('FAULT_CASES'), 'FAULT_CASES is not set')
    def test_agrees_with_the_catalog(self):
        with open(os.environ['FAULT_CASES']) as f:
            rows = json.load(f)['rows']
        want = {r['cell']: r for r in rows if r['result'] == 'went wrong' and r.get('breaks') == 'documented by the system' and r.get('cell')}
        self.assertEqual(set(want), set(self.entries))
        for cell, d in self.entries.items():
            self.assertEqual(d['harm'], want[cell]['harm'])
            self.assertIn(d['line'], want[cell]['promise_where'])
            self.assertIn(d['place'], want[cell]['promise_where'])


class Systems(unittest.TestCase):
    """systems.json: the data of the pages of the systems."""

    def setUp(self):
        with open(systems.OUT) as f:
            self.systems = f.read()
        self.pages = json.loads(self.systems)['systems']

    def test_file_is_what_the_data_gives(self):
        self.assertEqual(self.systems, systems.text())

    def test_systems_are_alphabetical_and_hold_every_cell(self):
        names = [p['name'] for p in self.pages]
        self.assertEqual(names, sorted(names, key=str.lower))
        with open(cells.OUT) as f:
            want = sorted(c['cell'] for c in json.load(f))
        got = [c['cell'] for p in self.pages for group in [p['control']] + [f['cells'] for f in p['faults']] for c in group]
        self.assertEqual(sorted(got), want)
        self.assertEqual(sorted(f['id'] for p in self.pages for f in p['findings']), sorted(r['id'] for r in build.load()))

    def test_a_missing_test_is_explained_and_was_not_run(self):
        for p in self.pages:
            run = {f['fault'] for f in p['faults']}
            for m in p['not_tested']:
                self.assertFalse(run & set(m['faults']), p['name'])
                self.assertLessEqual(set(m['faults']), set(systems.EXPLAINED))
            for q in p['promises']:
                self.assertLessEqual(set(q['faults']), run, q['id'])

    def test_links_into_the_repository_exist(self):
        for path in set(re.findall(r'fault-lab/(?:tree|blob)/harness/([^"#]+)', self.systems)):
            self.assertTrue(os.path.exists(os.path.join(REPO, path)), path)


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
                path = path.partition('?')[0]
                found = os.path.normpath(os.path.join(os.path.dirname(name), path)) if path else name
                if path and (path.endswith('/') or path in ('.', '..')):
                    found = os.path.normpath(os.path.join(found, 'index.html'))
                self.assertIn(found, self.files, (name, target))
                if anchor and '=' not in anchor and anchor != 'top':  # "#by=system&..." is a view of the squares, "#top" is known to browsers
                    self.assertIn('id="%s"' % anchor, self.files[found], (name, target))

    def test_only_the_visit_counter_loads_something_from_outside(self):
        # A browser run by a program is no visitor; Chrome's --screenshot has navigator.webdriver false, only its name says so.
        self.assertIn("if (location.hostname === 'faults.albedoweb.com' && !navigator.webdriver && "
                      "!/Headless/.test(navigator.userAgent)) {", build.COUNTER)
        self.assertEqual(re.findall(r'https?://[^\'"]+', build.COUNTER), ['https://static.cloudflareinsights.com/beacon.min.js'])
        for name, text in self.pages.items():
            self.assertEqual(text.count(build.COUNTER + '\n</body>'), 1, name)
            rest = text.replace(build.COUNTER, '')
            self.assertNotRegex(rest, r'<iframe|rel="(preload|preconnect|dns-prefetch)|@import', name)
            self.assertNotRegex(rest, r'(src|srcset)="(https?:)?//', name)
            self.assertNotRegex(rest, r'<link rel="stylesheet" href="(https?:)?//', name)
        for name, text in self.files.items():
            if name.endswith(('.css', '.html')):
                for target in re.findall(r'url\(["\']?([^)"\']+)', text):
                    self.assertRegex(target, r'^(#|data:|fonts/)', name)
            if name.endswith('.js'):
                self.assertNotRegex(text, r'\b(fetch|XMLHttpRequest|sendBeacon|WebSocket)\b|\bimport\b', name)

    def test_the_fonts_are_in_the_site_with_their_licences(self):
        css = self.files['look/page.css']
        for name in re.findall(r'url\(fonts/([^)]+)\)', css):
            self.assertEqual(self.files['look/fonts/' + name][:4], b'wOF2', name)
        for name in look.LICENCES:
            self.assertIn(b'SIL OPEN FONT LICENSE', self.files['look/fonts/' + name].upper(), name)

    def test_the_menu_is_on_every_page_and_has_the_only_request_button(self):
        for name, text in self.pages.items():
            menu = re.search(r'<nav class="menu".*?</nav>', text, re.S).group(0)
            self.assertEqual(re.findall(r'<li><a [^>]*href="[^"]*#(\w+)"', menu), [block for block, _ in look.MENU], name)
            self.assertIn(look.REQUEST, menu, name)
            # the same button stands twice, in the row for phones and in the menu; the styles show one of them
            phone = re.search(r'<div class="mhead wrap">.*?</div>', text, re.S).group(0)
            self.assertIn(look.REQUEST, phone, name)
            self.assertNotIn('/issues/new', text.replace(phone, '').replace(menu, ''), name)
        form = look.REQUEST.partition('template=')[2]
        self.assertTrue(os.path.exists(os.path.join(REPO, '.github', 'ISSUE_TEMPLATE', form)))

    def test_every_page_is_in_the_sitemap(self):
        listed = re.findall(r'<loc>([^<]+)</loc>', self.files['sitemap.xml'])
        gone = {os.path.join('problems', w['slug'], 'index.html') for w in build.withdrawn()}
        self.assertEqual(sorted(listed), sorted(build.URL + name[:-len('index.html')] for name in set(self.pages) - gone))

    def test_a_withdrawn_finding_is_in_no_list_and_keeps_its_address(self):
        home, rows = self.pages['index.html'], build.load()
        for w in build.withdrawn():
            self.assertNotIn(w['id'], [r['id'] for r in rows])
            self.assertNotIn(w['slug'], [p['slug'] for p in build.problems()])
            self.assertNotIn('problems/%s/' % w['slug'], home)
            gone = self.pages[os.path.join('problems', w['slug'], 'index.html')]
            self.assertIn('<meta name="robots" content="noindex">', gone)
            self.assertIn('This page was wrong', gone)
            self.assertIn(build.BLOB + w['correction'], gone)
            self.assertIn('Withdrawn: %d.' % len(build.withdrawn()), home)
            with open(os.path.join(REPO, 'amendments.md'), encoding='utf-8') as f:
                heads = [re.sub(r'[^a-z0-9 -]', '', h.lower()).replace(' ', '-') for h in re.findall(r'^## (.+)$', f.read(), re.M)]
            self.assertIn(w['correction'].split('#')[1], heads)

    def test_a_placeholder_stops_the_build(self):
        with self.assertRaises(ValueError):
            look.page('', 'x', 'x', '<p>[text: what it is]</p>')

    def test_the_mark_is_one_switch(self):
        old = look.MARK
        try:
            look.MARK = 'vermilion'
            plain = look.page('', 'x', 'x', '<p>y</p>')
            look.MARK = 'tape'
            tape = look.page('', 'x', 'x', '<p>y</p>')
        finally:
            look.MARK = old
        self.assertIn('<html lang="en">', plain)
        self.assertIn('<html lang="en" class="mark-tape">', tape)

    def test_problem_pages_are_complete(self):
        for p in build.problems():
            text = self.pages[os.path.join('problems', p['slug'], 'index.html')]
            self.assertNotRegex(text, r'\*\*|```|\[(picture|cases)')
            self.assertEqual(text.count('<figure'), p['text'].count('[picture: '), p['slug'])
            self.assertIn('<link rel="canonical" href="%sproblems/%s/">' % (build.URL, p['slug']), text)
            self.assertIn('href="problems/%s/"' % p['slug'], self.pages['index.html'])
            self.assertTrue(os.path.exists(os.path.join(build.SITE, 'problems', p['slug'], 'preview.png')), p['slug'])
            self.assertLessEqual(len(p['description']), 160)

    def test_the_home_page_has_its_blocks_and_old_addresses(self):
        text, rows = self.pages['index.html'], build.load()
        at = [text.index('<section class="blk" id="%s"' % block) for block, _ in look.MENU]
        self.assertEqual(at, sorted(at))
        for old in ('problems', 'table'):
            self.assertEqual(text.count('id="%s"' % old), 1, old)
        for r in rows:
            self.assertGreater(text.index('<li id="%s">' % r['id']), at[2])
        names = [re.sub(r'<[^>]+>', '', n) for n in re.findall(r'<section class="srow"><h3><a [^>]*>(.*?)</a>', text)]
        self.assertEqual(names, sorted((s['name'] for s in build.read_lines('systems.jsonl')), key=str.lower))
        self.assertEqual(len(re.findall('class="tilea"', text)), len(build.problems()))

    def test_the_coding_harnesses_are_whole_and_apart_from_the_counts(self):
        with open(os.path.join(build.HERE, 'harnesses.json'), encoding='utf-8') as f:
            data = json.load(f)
        text = self.pages['index.html']
        block = text[text.index('<section class="blk" id="harnesses"'):]
        self.assertEqual(block.count('<td data-h='), len(data['programs']) * len(data['rows']))
        for row in data['rows']:
            self.assertEqual(len(row['answers']), len(data['programs']), row['name'])
        self.assertNotIn('class="sq ', block)  # no answer is one of the squares of the tests
        systems = {s['name'] for s in build.read_lines('systems.jsonl')}
        self.assertFalse(systems & {name for name, _ in data['programs']})

    def test_the_home_page_repeats_every_square_once(self):
        text = self.pages['index.html']
        self.assertEqual(text.count('<a tabindex="-1" class="sq '), len(squares.load()))
        self.assertEqual(text.count('<a class="sq '), len(squares.load()))

    def test_no_page_shows_a_code_of_a_fault(self):
        for name, text in self.pages.items():
            seen = re.sub(r'<(style|pre|script|svg)\b.*?</\1>|<[^>]+>', ' ', text, flags=re.S)
            self.assertNotRegex(seen, r'\bF\d+[a-z]?\b|\*\*', name)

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


class OtherPlatform(unittest.TestCase):
    """A finding shown as fixed names every platform where a check on the same or a newer version still fails."""

    def test_fixed_rows_name_the_platform_that_still_fails(self):
        self.look(build.read_lines)

    def test_a_row_fixed_on_one_platform_only(self):
        """#343 as it stood with 1.58.0: fixed on Linux, open on macOS. No row of today is like that."""
        def then(name, real=build.read_lines):
            lines = real(name)
            if name == 'checks.jsonl':
                return [c for c in lines if c['finding'] != 'puppetmaster-343' or build.versions.key(c['version']) < build.versions.key('v1.59.0')]
            if name == 'findings.jsonl':
                return [dict(f, platform='Linux', fix_releases=f['fix_releases'][:1]) if f['id'] == 'puppetmaster-343' else f for f in lines]
            return lines
        self.assertEqual(self.look(then), 1)

    def look(self, read_lines):
        with unittest.mock.patch.object(build, 'read_lines', read_lines):
            rows = build.load()
            checks = build.read_lines('checks.jsonl')
        out = {path: text for path, text in build.outputs(rows) if isinstance(text, str)}
        front = out[os.path.join(build.SITE, '', 'index.html')]
        seen = 0
        for r in (r for r in rows if r['status'] == build.FIXED):
            mine = [c for c in checks if c['finding'] == r['id']]
            passed = max((c for c in mine if build.holds(c)), key=lambda c: versions.key(c['version']))
            still = {c['platform'] for c in mine if c['failed'] and c['platform'] != passed['platform']
                     and versions.key(c['version']) >= versions.key(passed['version'])}
            if not still:
                continue
            seen += 1
            places = {
                'front page': re.search(r'<li id="%s">.*?</li>' % r['id'], front, re.S).group(0),
                'FINDINGS.md': next(x for x in out[build.MD].splitlines() if 'id="%s"' % r['id'] in x),
                'README.md': next(x for x in out[build.FRONT].splitlines() if '#%s)' % r['id'] in x),
            }
            for place, row in places.items():
                for platform in still:
                    self.assertRegex(row, r'(?i)still open on [^.;<|*]*%s' % platform, '%s, %s' % (r['id'], place))
                self.assertIn('on %s' % passed['platform'], row, '%s, %s' % (r['id'], place))
        return seen


class Releases(unittest.TestCase):
    def test_a_finding_about_one_platform_is_judged_there(self):
        """#343: fixed on Linux, still there on macOS. The macOS runs neither reopen it nor close it."""
        linux, mac = dict(check('1.1', 3, 0), platform='Linux'), dict(check('1.1', 3, 3), platform='macOS')
        old = dict(check('1.0', 0, 3), platform='Linux')
        about = dict(finding('1.1'), platform='Linux')
        self.assertEqual(build.assess(about, [old, linux, mac])['status'], build.FIXED)
        self.assertEqual(build.assess(about, [old, linux, mac])['last'], linux)
        self.assertNotEqual(build.assess(finding('1.1'), [old, linux, mac])['status'], build.FIXED)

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
