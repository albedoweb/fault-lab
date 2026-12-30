"""pages.py: the HTML of every page of the site. The words and numbers come from the data files, the look from look/ and the drawings."""
import html
import json
import os
import re

import build
import catalog
import drawings
import look
import small
import squares
import systems
import versions
from build import code, day, duration, link, plural

e = html.escape

LEDE = ('I crash, hang and delay AI agents on purpose, both teams of agents and single coding programs: here is what broke, '
        'and whether the fix holds when I run the same test again.')
FOOTER = [
    ('https://blog.albedoweb.com/fault-testing-four-multi-agent-systems', 'Article on round 1'),
    (build.BLOB + 'results/RESULTS.md', 'All results of round 1'),
    (build.BLOB + 'results/round2.md', 'All results of round 2'),
    (build.BLOB + 'REPRODUCE.md', 'How to repeat a run'),
    (build.FILES + 'tracker', 'The data behind this page'),
    (build.GITHUB, 'fault-lab on GitHub'),
]
KINDS = ('<p class="kinds"><b>Counted</b>: a run inside the registered plan of a test round. <b>Trial</b>: a run outside that plan, for example '
         'on a new release. <b>Later run</b>: a run made after round 1, sometimes with a changed test or on a newer release, also not counted. '
         'Counted runs and the others are never added up. <b>Broken promise</b>: the documentation says the system handles this, and the runs show otherwise. '
         '<b>Not promised</b>: I found no such statement.</p>')
WORDS = ('<p class="kinds"><b>Handled</b>: ' + squares.HANDLED_FIRST + ' ' + squares.HANDLED_LAST + ' <b>Stopped</b>: the work ended without a false “done”. '
         '<b>Warned only</b>: the system showed the problem and did nothing about it. <b>Not handled</b>: something happened that should not happen, '
         'for example a false “done” or a process that nobody stops. <b>No result</b>: the fault did not happen as planned, or my test was wrong, so the run shows nothing.</p>')
RERUN_WORDS = ' <b>Being run again</b>: I did not follow the system’s rules in the run made before, and the new run is not there yet.</p>'
RUN_KIND = {'counted': 'counted', 'later run': 'later run', 'trial': 'trial'}
PART = {'hermes-agent': 'kanban'}  # the part of the system that was tested, when it is not the whole
COUNT_MARK = {build.FIXED: 'fixed', build.OPEN: 'bad', build.BACK: 'bad'}


def who(row):
    return 'me' if row['reported_by'] == 'us' else 'others'


def quote(text):
    """A quote from Markdown, without its marks."""
    return re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', code(text.replace('``', '`'))).replace('\n- ', '<br>')


def version_text(version, host=None):
    return '%s with %s' % (version, host) if host else version


def happens(c):
    """The result after the failure is named: does it still happen or not."""
    total = c['ok'] + c['failed'] + c['inconclusive']
    runs = 'run' if total == 1 else 'runs'
    if c['failed'] and c['ok']:
        text = 'happens in %d of %d %s, not in %d' % (c['failed'], total, runs, c['ok'])
    elif c['failed']:
        text = 'happens in %d of %d %s' % (c['failed'], total, runs)
    elif c['ok']:
        text = 'does not happen in %d of %d %s' % (c['ok'], total, runs)
    else:
        return 'no result in %d of %d %s' % (c['inconclusive'], total, runs)
    return text + (', no result in %d' % c['inconclusive'] if c['inconclusive'] else '')


# ---- Withdrawn -------------------------------------------------------------------------------------------------------

def correction(w):
    return link(build.BLOB + w['correction'], 'Correction')


def withdrawn_note(system, kind):
    """The line that stands where the findings of a system stood. Its id is the old address of the finding."""
    return ''.join('<p class="%s" id="%s">My report %s from these tests %s withdrawn%s: %s. %s</p>' % (
        kind, w['id'], link(w['report_url'], w['report']), 'was' if w.get('closed') else 'is', build.and_closed(w), e(w['why']), correction(w))
        for w in build.withdrawn() if w['system'] == system)


def gone_page(w):
    path = 'problems/%s/' % w['slug']
    body = '\n'.join(['<main class="wrap">', '<div class="text">', '<h1>This page was wrong</h1>',
                      '<p>%s</p>' % e(' '.join(w['page'])), '<p>%s</p>' % link(build.BLOB + w['correction'], 'Read the correction'),
                      '</div>', '</main>', look.footer(path)])
    return look.page(path, 'This page was wrong', 'A finding that I withdrew: the mistake was in my test.', body, noindex=True)


# ---- Home ------------------------------------------------------------------------------------------------------------

def key():
    marks = [('run', 'a running process'), ('kill', 'killed or crashed'), ('stop', 'stopped properly'), ('bad', 'what should not happen')]
    return '<p class="key" aria-label="How to read the drawings">%s</p>' % ''.join('<span>%s%s</span>' % (small.mark(k), t) for k, t in marks)


def tiles():
    """One tile per type of failure, the whole tile is the link to its page."""
    return '<div class="tiles">%s</div>' % '\n'.join(
        '<a class="tilea" href="problems/%s/">%s<span class="tn">%s</span><span class="tc">%s</span></a>' % (
            p['slug'], small.small(p['slug']), e(p['name']), e(p['class'])) for p in build.problems())


def system_row(s, cells, rows, names):
    """One system: its name, its tests, its findings with a line each. The ids of the lines are old addresses: never change them."""
    found = ''.join('<li id="%s">%s<a href="%s">%s</a><a class="iss" href="%s" aria-label="Issue %s">%s</a></li>' % (
        r['id'], look.status(r['status'], build.status_label(r)), 'problems/%s/' % r['problem'] if r['problem'] else 'systems/%s/#%s' % (s['slug'], r['id']),
        e(names[r['problem']] if r['problem'] else r['title']), e(r['report_url']), e(r['report']), e(r['report']))
        for r in rows if r['system'] == s['name'])
    part = ' <small>(%s)</small>' % PART[s['slug']] if s['slug'] in PART else ''
    under = ('<ul class="fl">%s</ul>' % found if found else '') + withdrawn_note(s['name'], 'bnote')
    return '<section class="srow"><h3><a href="systems/%s/">%s</a>%s</h3>%s%s</section>' % (
        s['slug'], e(s['name']), part, squares.small_strip(cells, of_system(s), build.FILES), under or '<p class="bnote">No public report from these tests.</p>')


def harnesses():
    """The coding harnesses: four questions, one answer per program. Kept apart from the squares and from the counts of failures."""
    with open(build.os.path.join(build.HERE, 'harnesses.json'), encoding='utf-8') as f:
        data = json.load(f)
    head = ''.join('<th scope="col">%s <small>%s</small></th>' % (e(name), e(version)) for name, version in data['programs'])
    body = ''.join('<tr><th scope="row"><b>%s</b><span>%s</span></th>%s</tr>' % (e(row['name']), e(row['question']), ''.join(
        '<td data-h="%s">%s<span>%s</span></td>' % (e(program[0]), '<i class="sq-sw r-%s" aria-hidden="true"></i>' % mark if mark else '', e(answer))
        for program, (mark, answer) in zip(data['programs'], row['answers'], strict=True))) for row in data['rows'])
    return ('<div class="sq-block"><table class="hx"><thead><tr><td></td>%s</tr></thead><tbody>%s</tbody></table></div>'
            '<p class="terms1"><b>How to read it.</b> Most of these answers break no written promise. A scripted worker takes the place of the model, '
            'so the table does not say what a real model would do next. “Killed” means <code>kill -9</code>; after a normal stop signal (SIGTERM) Pi gave the finished output in 3 of 3 runs and Gemini CLI in 7 of 9. OpenCode runs as two processes, a background server and a client: where no word '
            'says otherwise, its server was killed; in the other four, the program itself. “Goes on” means that the command did its work and wrote its file; '
            'in Codex, Gemini CLI and Pi it then got SIGPIPE on its last print. In Codex, in its default mode, the finished output is held back only while the script still runs, with '
            'my two parallel commands and default settings about the first 10 seconds: %s, reported by me. '
            'Several others were known before. %s.</p>' % (
                head, body, link('https://github.com/openai/codex/issues/70754', '#70754'),
                link(build.FILES + 'coding-harnesses', 'All answers, known issues and limits')))


def slug_of(name):
    return next(s['slug'] for s in build.read_lines('systems.jsonl') if s['name'] == name)


def home(rows):
    n = build.index(rows)
    words = [(build.FIXED, 'fixed and checked'), (build.RELEASED, 'fix released, not checked'), (build.INCOMPLETE, 'fix incomplete'),
             (build.BACK, 'came back'), (build.OPEN, 'open')]
    counts = [('kill', len(rows), 'found')] + [(COUNT_MARK.get(s, 'found'), n[s], w) for s, w in words if n[s]]
    counts = ''.join('<li>%s<span><b>%d</b> %s</span></li>' % (small.mark(m), k, w) for m, k, w in counts)
    cells = squares.load()
    markup, scripts = look.squares_block(cells)
    gone = build.withdrawn()
    gone_line = '' if not gone else '<li class="note"><span>Withdrawn: %d. %s</span></li>' % (len(gone), ' '.join(
        '%s, %s: %s. %s.' % (e(w['system']), e(w['what']), e(w['why']), correction(w)) for w in gone))
    names = {p['slug']: p['name'] for p in build.problems()}
    listed = sorted(build.read_lines('systems.jsonl'), key=lambda s: s['name'].lower())
    median = build.median_hours(rows)
    speed = '' if median is None else ' Median time from the report to the release with the fix: %s, over the %s fixed and checked.' % (
        duration(median), plural(n[build.FIXED], 'failure'))

    def heading(block, extra=''):
        return '<div class="bhrow"><h2 class="bh" id="h-%s">%s</h2>%s</div>' % (block, dict(look.MENU, harnesses='Coding harnesses')[block], extra)
    # `problems` and `table` are old addresses
    body = '\n'.join([
        '<header class="top wrap">',
        '<h1>Faults in <span class="nw">AI agents:</span> <span class="l2">found, fixed, checked</span></h1>',
        '<p class="lede">%s</p>' % e(LEDE), '<ul class="counts">%s</ul>' % (counts + gone_line), '</header>', '<main class="wrap">',
        '<section class="blk" id="tests" aria-labelledby="h-tests">', heading('tests'), markup, '</section>',
        '<div id="problems"><section class="blk" id="types" aria-labelledby="h-types">', heading('types', key()), tiles(), '</section></div>',
        '<div id="table"><section class="blk" id="systems" aria-labelledby="h-systems">',
        heading('systems', '<p class="bnote">In alphabetical order. Not a ranking: the systems got different numbers of tests.</p>'),
        '<div class="srows">', '\n'.join(system_row(s, cells, rows, names) for s in listed), '</div>',
        '<p class="terms1"><b>Fixed, checked.</b> My own runs pass on a version with the fix.%s</p>' % e(speed),
        '<p class="terms1"><b>How I test.</b> In most tests a scripted worker takes the place of the model, and a checker reads what really happened. '
        'A few runs show that something happens; they are not a rate.</p>',
        '<p class="terms1"><b>More tests.</b> %s: planned and accepted before the runs, recounted after them. '
        'The numbers above do not count them. %s.</p>' % (
            e(', '.join(sorted({n for n, _ in cell_tests()}, key=str.lower))), link(build.FILES + 'cells', 'Their results and records')),
        '</section></div>',
        '<section class="blk" id="harnesses" aria-labelledby="h-harnesses">',
        heading('harnesses', '<p class="bnote">Single programs, not teams of agents. Three or more trial runs per answer, December 24, 25 and 28, 2026. Not a ranking.</p>'),
        harnesses(), '</section>',
        '<footer><span>Faults in AI agents, a catalog by Albedo Lab.</span>%s</footer>' % ''.join(link(u, t) for u, t in FOOTER), '</main>'])
    return look.page('', build.TITLE, build.DESCRIPTION, body, 'home.css', scripts)


def cell_tests():
    """(system, folder) of each row of the table in cells/README.md: tests that the counts of this site do not hold."""
    with open(os.path.join(build.REPO, 'cells', 'README.md'), encoding='utf-8') as f:
        rows = re.findall(r'^\| ([^|]+?) \|.*\]\(([a-z0-9.-]+)/\) \|$', f.read(), re.M)
    return [(re.sub(r',? v?\d.*$', '', name), folder) for name, folder in rows]


# ---- One problem ----------------------------------------------------------------------------------------------------

def case(r):
    first, last = r['first'], r['last']
    text = '<b>%s</b>, %s. %s ' % (link('../../systems/%s/#%s' % (slug_of(r['system']), r['id']), r['system']), look.status(r['status'], build.status_label(r)), code(r['what']))
    text += 'Found in %s. ' % e(first['version'])
    if r['fixed_in']:
        text += 'Fixed in %s. ' % link(r['fixed_in']['url'], r['fixed_in']['version'])
    text += 'Last checked on %s, %s: %s%s. ' % (e(last['version']), day(last['date']), e(build.result(last) + build.checked_on(r)), build.SHORT[last['kind']])
    if r.get('case_note'):
        text += code(r['case_note']) + ' '
    return '<p class="case">%sIssue %s, reported by %s.</p>' % (text, link(r['report_url'], r['report']), who(r))


def problem(p, rows):
    path = 'problems/%s/' % p['slug']

    def figure(kind):
        return '</div><figure class="fig-%s">%s</figure><div class="text">' % (kind, drawings.inline(p['slug'], kind))
    blocks = {'cases': '\n'.join(case(r) for r in rows if r['problem'] == p['slug']) + '\n<p>All runs are linked on the page of the system.</p>'}
    for name, kind in (('picture: what happens', 'problem'), ('picture: the fix', 'fix')):
        if '[%s]' % name in p['text']:
            blocks[name] = figure(kind)
    body = '\n'.join(['<main class="wrap">', '<div class="text">', look.crumb(path, 'types', e(p['class'])),
                      '<h1>%s</h1>' % e(p['name']), catalog.text_html(p['text'], blocks), '</div>', '</main>', look.footer(path)])
    return look.page(path, p['name'], p['description'], body, image='preview.png')


# ---- One system ------------------------------------------------------------------------------------------------------

def runs_link(runs):
    if len(runs) == 1:
        return link(runs[0], '1 run')
    return 'runs ' + ' '.join(link(u, str(i), 'run %d of %d' % (i, len(runs))) for i, u in enumerate(runs, 1))


def versions_line(s):
    newest = sorted(s['versions'], key=lambda v: (versions.key(v['version']), v['with'] or ''), reverse=True)
    seen = list(dict.fromkeys(version_text(v['version'], v['with']) for v in newest))
    return '<p class="vers"><span class="cap">Versions tested</span> %s</p>' % e(', '.join(seen))


def of_system(s):
    keys = {key_ for key_, name in squares.SYSTEM_NAME.items() if name == s['name']}
    return lambda c: c['s'] in keys


def status_now(r):
    """The status of a finding in one line, with the release that fixed it and the version checked last."""
    fixed, last = r['fixed_in'] and r['fixed_in']['version'], r['last']['version']
    if not fixed:
        return r['status'].lower()
    if build.still_open(r):
        return '%s (checked in %s)' % (build.status_label(r).replace('Fixed', 'fixed', 1), last)
    where = build.checked_on(r)
    return 'fixed and checked in %s%s' % (last, where) if fixed == last else 'fixed in %s, checked in %s%s' % (fixed, last, where)


def cell_row(name, c, first, count, found):
    result = squares.runs_phrase(squares.RES_ID[c['result']], squares.outcomes(c['outcomes']))
    if c['role'] in squares.ROLE:
        result += '<small>%s</small>' % e(squares.ROLE[c['role']])
    if c['promise'] and c['result'] == 'not handled':
        result += '<small>%s</small>' % e(squares.PROMISE[c['promise']])
    if c['note']:
        link_to = squares.NOTE_LINKS.get(c['cell'])
        result += '<small>%s%s</small>' % (code(c['note']), ' ' + link(build.FILES + link_to, link_to) if link_to else '')
    if c['reported']:
        r = found[c['reported']]
        result += '<small>Reported as <a href="#%s">%s</a>. Status now: %s.</small>' % (
            r['id'], e(r['report']), e(status_now(r)))
    doc = squares.documented().get(c['cell'])
    if doc:
        result += '<small>Documented by the system. Its own text says: “%s” %s. %s</small>' % (e(doc['q']), link(doc['u'], doc['at']), e(doc['h']))
    runs = runs_link(c['runs'])
    if c['later']:
        on = ' on %s with %s' % (c['later']['version'], c['later']['with']) if 'version' in c['later'] else ''
        result += '<small>Run again later%s, not counted: %s.</small>' % (e(on), squares.runs_phrase(
            squares.RES_ID[c['later']['result']], squares.outcomes(c['later']['outcomes'])).lower())
        runs += '<small>later: %s</small>' % runs_link(c['later']['runs'])
    where = version_text(c['version'], c['with']) + (', ' + c['platform'] if c['platform'] != 'macOS' else '')
    head = '<th scope="rowgroup" rowspan="%d">%s</th>' % (count, e(name)) if first else ''
    return '<tr>%s<td data-l="Setting">%s<small>%s, %s</small></td><td data-l="Result">%s</td><td data-l="Records">%s</td></tr>' % (
        head, e(c['setting'][0].upper() + c['setting'][1:]) if c['setting'] else 'Normal setup',
        'later run, not counted' if c.get('kind') else 'round %d' % c['round'], e(where), result, runs)


def tests_table(s, rows):
    out, found = [], {r['id']: r for r in rows}
    for f in s['faults'] + ([{'name': squares.FAULT_NAME['none'], 'cells': s['control']}] if s['control'] else []):
        out.append('<tbody>%s</tbody>' % ''.join(cell_row(f['name'], c, i == 0, len(f['cells']), found) for i, c in enumerate(f['cells'])))
    return ('<details class="note tests"><summary>The same tests as a table, with settings and records</summary><table class="ct"><thead><tr>%s</tr></thead>%s</table></details>' % (
        ''.join('<th scope="col">%s</th>' % h for h in ('What I broke', 'Setting', 'Result', 'Records')), ''.join(out)))


def finding(r, names):
    promise = 'Broken promise' if r['promise'] == 'broken' else 'Not promised'
    if r['promise_quote']:
        promise += '. The documentation: “%s” %s' % (quote(r['promise_quote']), link(r['promise_url'], 'Source'))
    problem = '<a href="../../problems/%s/">%s</a>' % (r['problem'], e(names[r['problem']])) if r['problem'] else e(r['title'])
    facts = [('Problem', problem), ('Promised?', promise),
             ('Reported', '%s, by %s, %s' % (link(r['report_url'], r['report']), who(r), day(r['reported_at'])))]
    if r['fixed_in']:
        facts.append(('Fixed in', '%s, %s, %s after the report' % (link(r['fixed_in']['url'], r['fixed_in']['version']), day(r['fixed_in']['released_at']), duration(r['hours']))))
    elif r['claimed']:
        facts.append(('Releases with a fix', ', '.join(link(x['url'], x['version']) for x in r['claimed'])))
    if r['stale']:
        facts.append(('Newer, not checked', '%s, looked up on %s' % (link(r['newest']['url'], r['newest']['version']), day(r['newest']['looked_up_at']))))
    facts.append(('Note', code(r['note'])))
    rows = ''.join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
        day(c['date']), e(version_text(c['version'], c.get('with'))), RUN_KIND[c['kind']],
        ('<b>%s:</b> ' % e(c['platform']) if c['elsewhere'] else '') + happens(c) + ('<small>%s</small>' % code(c['note']) if c.get('note') else ''), runs_link([build.FILES + x['path'] for x in c['runs']])) for c in r['checks'])
    return ('<article class="finding" id="%s"><p class="fhead">%s <b>%s</b></p><dl>%s</dl><table class="vt"><caption>Versions checked</caption>'
            '<thead><tr>%s</tr></thead><tbody>%s</tbody></table></article>' % (
                r['id'], look.status(r['status'], build.status_label(r)), code(r['what']), ''.join('<dt>%s</dt><dd>%s</dd>' % f for f in facts),
                ''.join('<th scope="col">%s</th>' % h for h in ('Date', 'Version', 'Kind of run', 'Result', 'Records')), rows))


def old_worker(mine_cells):
    """One paragraph with the counts of `system_stopped` in cells.json; empty for a system without such cells."""
    with open(os.path.join(build.HERE, 'cells.json'), encoding='utf-8') as f:
        cells = [c for c in json.load(f) if 'system_stopped' in c and c['system'] in mine_cells]
    total = sum(len(c['runs']) for c in cells)
    if not total:
        return ''
    n = sum(c['system_stopped'] for c in cells)
    head = '<div class="text" style="padding-top:22px"><p class="kinds"><b>Old worker that could come back late</b> (added Dec 28, 2026): '
    if n:
        text = ('the system stopped it itself in %d of %d runs, at the time limit I had set. That is a pass of the system. The '
                'squares of these tests still read “No result”, because a late report or write was never tried.' % (n, total))
    else:
        text = ('in %d runs without a result, the records do not show that the system stopped the old worker. They are not '
                'counted as passes.' % total)
    return head + text + '</p></div>'


def partly(mine_cells):
    """The handled restart tests of a system in which not every run tested the whole rule, readable beside the squares."""
    got = squares.partly_tested(mine_cells)
    if not got:
        return ''
    head = 'In %d of the restart tests here not every run tested the whole rule (added Dec 29, 2026):' % len(got)
    items = ''.join('<li><b>%s</b> (%s). %s</li>' % (e(c.get('fn') or squares.FAULT_NAME[c['f']]), e(c['v']), e(s)) for c, s in got)
    return '<div class="text" style="padding-top:22px"><p class="kinds">%s</p><ul class="limits">%s</ul></div>' % (head, items)


def counted_words(cells):
    """How many of these squares are results, and what the others are."""
    words = (('control', 'control run'), ('extra', 'extra test'), ('mine', 'test with a mistake of mine'), ('later', 'later trial'))
    got = [(sum(c['x'] == x for c in cells), w) for x, w in words]
    apart = [('%d tests with a mistake of mine' % n if x == words[2][1] and n != 1 else plural(n, x)) for n, x in got if n]
    return '%d of them are results; counted apart: %s.' % (len(squares.results(cells)), ', '.join(apart)) if apart else 'All are results.'


def system_page(s, setup_note, rows):
    path = 'systems/%s/' % s['slug']
    cells = squares.load()
    mine = of_system(s)
    own = [c for c in cells if mine(c)]
    names = {p['slug']: p['name'] for p in build.problems()}
    sources = {x['url']: 'its README' if x['url'].split('#')[0].lower().endswith('readme.md') else 'its documentation' for x in s['about_sources']}
    sources = ' and '.join(link(u, t) for u, t in sources.items())
    out = ['<main class="wrap">', '<div class="text">', look.crumb(path, 'systems'), '<h1>%s</h1>' % e(s['name']),
           '<p class="lede">%s</p>' % code(s['about']), '<p class="kinds">What the system is, I took from %s.</p>' % sources, versions_line(s), '</div>',
           '<section class="part"><h2>What was tested</h2>', '<div class="text"><p>%s %s</p></div>' % (code(s['setup']), e(setup_note)), (WORDS.replace('</p>', RERUN_WORDS) if squares.waiting(cells) else WORDS).replace('</p>', ' These squares show the versions of the two rounds. Later fixes are under Findings.</p>'),
           '<p class="sub">%s, by type of failure. %s One square is one fault in one setting; it links to the first run.</p>' % (plural(len(own), 'test'), counted_words(own)),
           squares.legend(own), '<div class="fams">']
    for fid, name, _ in squares.FAMILIES:
        n = sum(1 for c in cells if mine(c) and c['g'] == fid)
        if n:
            out.append('<div class="fam"><h3>%s <span>%d</span></h3>%s</div>' % (e(name), n, squares.strip(cells, lambda c, g=fid: mine(c) and c['g'] == g, build.FILES)))
    folders = [folder for name, folder in cell_tests() if name == s['name']]
    links = [link(build.FILES + 'cells/' + f, 'result and records' + (' (%s)' % f if len(folders) > 1 else '')) for f in folders]
    head = 'A further test, not counted here and without a square' if len(links) == 1 else 'Further tests, not counted here and without squares'
    more = ['<p class="sub">%s: %s.</p>' % (head, '; '.join(links))] if links else []
    out += ['</div>' + partly(own), old_worker({k for k, name in squares.SYSTEM_NAME.items() if name == s['name']}), tests_table(s, rows)] + more + ['</section>', '<section class="part"><h2>Findings</h2>']
    found = [r for r in rows if r['system'] == s['name']]
    note = withdrawn_note(s['name'], 'none')
    out += [KINDS] + [finding(r, names) for r in found] if found else [] if note else ['<p class="none">No public report from these tests.</p>']
    out += [note]
    out += ['</section>', '<section class="part"><h2>What the docs say</h2>',
            '<p class="sub">The sentences I tested against. Some are promises, some only describe a setting or say what is not covered.</p>', '<ul class="promises">']
    for p in s['promises']:
        fault_names = '; '.join(squares.FAULT_NAME[f][0].lower() + squares.FAULT_NAME[f][1:] for f in p['faults'])
        out.append('<li><q>%s</q><small>%s, %s. Tested with: %s.%s</small></li>' % (
            quote(p['quote']), link(p['url'], p['file']), p['source'], e(fault_names), ' ' + e(p['note']) if p['note'] else ''))
    out += ['</ul>', '</section>', '<section class="part"><h2>What I did not test</h2>', '<ul class="limits">']
    out += ['<li>%s</li>' % code(x) for x in s['limits']]
    out += ['<li>%s. <span class="why">%s</span></li>' % ('; '.join(e(n) for n in m['names']), code(m['why'])) for m in s['not_tested']]
    out += ['</ul>', '</section>', '</main>', look.footer(path)]
    return look.page(path, s['name'], 'What I broke on purpose in %s, what happened, the reported failures with their status, and the versions checked.' % s['name'], '\n'.join(out))


def outputs(rows):
    """(path in the site, HTML) of every page."""
    data = json.loads(systems.text())
    out = [('', home(rows))]
    out += [('problems/%s/' % p['slug'], problem(p, rows)) for p in build.problems()]
    out += [('systems/%s/' % s['slug'], system_page(s, data['setup_note'], rows)) for s in data['systems']]
    out += [('problems/%s/' % w['slug'], gone_page(w)) for w in build.withdrawn()]
    return out
