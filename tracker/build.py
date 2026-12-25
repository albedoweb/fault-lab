#!/usr/bin/env python3
"""build.py: make tracker/FINDINGS.md and the files of tracker/site from the data files.

    python3 tracker/build.py            # write them
    python3 tracker/build.py --check    # exit 1 when a written file differs from the data

Input: findings.jsonl, checks.jsonl (lines are only added), releases.json (from check_releases.py), problems/. The status is worked out
here and is written in no data file. The same input gives the same bytes. Standard library only.
"""
import datetime
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import catalog  # noqa: E402
import versions  # noqa: E402

GITHUB = 'https://github.com/albedoweb/fault-lab'
FILES = GITHUB + '/tree/harness/'
BLOB = GITHUB + '/blob/harness/'
MD = os.path.join(HERE, 'FINDINGS.md')
SITE = os.path.join(HERE, 'site')
PAGE = os.path.join(SITE, 'index.html')
HOST = 'faults.albedoweb.com'
URL = 'https://%s/' % HOST

OPEN, RELEASED, FIXED, INCOMPLETE, BACK = 'Open', 'Fix released', 'Fixed, checked', 'Fix incomplete', 'Came back'
MARK = {OPEN: '○', RELEASED: '◐', FIXED: '●', INCOMPLETE: '◐', BACK: '○'}
CLASS = {OPEN: 'open', RELEASED: 'part', FIXED: 'fixed', INCOMPLETE: 'part', BACK: 'open'}
ORDER = [OPEN, BACK, INCOMPLETE, RELEASED, FIXED]  # what still fails comes first
SHORT = {'counted': '', 'later run': ', not counted', 'trial': ', trial'}
KIND = {'counted': 'counted', 'later run': 'later run, not counted', 'trial': 'trial'}

TITLE = 'Faults in multi-agent systems: found, fixed, checked'
METHOD = ('I crash, hang and delay parts of multi-agent AI systems on purpose. A scripted worker takes the place of the model, '
          'and a checker reads what really happened. This page lists failures that have a public issue, and whether the fix '
          'holds when I run the same test again.')
RULES = [
    ('Fixed, checked', 'My own runs pass on a version with the fix. A maintainer\'s word alone gives "Fix released".'),
    ('Broken promise', 'The project\'s documentation says it, and the runs show otherwise. The quote is in the row\'s details. '
                       '"Not promised" means I found no such statement.'),
    ('Trial, not counted', 'A run outside the registered plan of a test round. The other runs are counted runs of a round. '
                           'The two are never added up.'),
    ('A few runs', 'They show that something happens. They are not a rate. All runs on this page were made on one Mac.'),
    ('No scores, no ranking', 'The systems got different numbers of tests, so more rows do not mean a worse system. '
                              'Open failures come first, then the fixed ones; in each group the newest report is on top.'),
]
DESCRIPTION = 'Failures found by injecting faults into multi-agent AI systems, with the versions where each was found, fixed and checked again.'
ISSUES = GITHUB + '/issues'
CALL = 'Send me your system to test!'
CALL_TEXT = ('Open an issue in ', 'fault-lab', ' with a link to it, and tell me what must never happen in it.')


def read_lines(name):
    with open(os.path.join(HERE, name), encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


def when(text):
    return datetime.datetime.strptime(text, '%Y-%m-%dT%H:%M:%SZ')


def day(text):
    d = datetime.date.fromisoformat(text[:10])
    return '%s %d, %d' % (d.strftime('%b'), d.day, d.year)


def holds(check):
    return check['failed'] == 0 and check['ok'] > 0


def plural(n, word):
    return '%d %s%s' % (n, word, '' if n == 1 else 's')


def duration(hours):
    return plural(round(hours), 'hour') if hours < 72 else plural(round(hours / 24), 'day')


def assess(finding, checks):
    """Status and fixed-in version, from the checks and the releases that claim a fix. The newest version run decides."""
    checks = [c for c in checks if c['finding'] == finding['id'] and c['ok'] + c['failed'] > 0]
    top = max(versions.key(c['version']) for c in checks)
    on_top = [c for c in checks if versions.key(c['version']) == top]
    last = max(on_top, key=lambda c: c['date'])
    top_holds = all(holds(c) for c in on_top)
    failing = [versions.key(c['version']) for c in checks if c['failed']]
    fixes = sorted(finding['fix_releases'], key=lambda r: versions.key(r['version']))
    reached = [r for r in fixes if versions.key(r['version']) <= top]
    fixed_in = None
    if top_holds:
        if not reached:
            raise ValueError('%s: passes on %s, but no release claims a fix' % (finding['id'], last['version']))
        # the first claimed fix after the newest version that still failed
        fixed_in = next((r for r in reached if not failing or versions.key(r['version']) > max(failing)), None)
        if fixed_in is None:
            raise ValueError('%s: no claimed fix after the last failure' % finding['id'])
        status = FIXED
    elif any(holds(c) and versions.key(c['version']) < top for c in checks):
        status = BACK
    elif len(fixes) > len(reached):
        status = RELEASED
    elif reached:
        status = INCOMPLETE
    else:
        status = OPEN
    first = min(checks, key=lambda c: versions.key(c['version']))
    return {'status': status, 'fixed_in': fixed_in, 'claimed': fixes, 'first': first, 'last': last}


def load():
    checks = read_lines('checks.jsonl')
    with open(os.path.join(HERE, 'releases.json'), encoding='utf-8') as f:
        releases = json.load(f)
    rows = []
    for f in read_lines('findings.jsonl'):
        row = dict(f, **assess(f, checks))
        row['checks'] = sorted((c for c in checks if c['finding'] == f['id']),
                               key=lambda c: (versions.key(c['version']), c['date'], c['kind'] == 'counted'), reverse=True)
        row['newest'] = releases[f['system']]
        row['stale'] = versions.key(row['newest']['version']) > versions.key(row['last']['version'])
        row['hours'] = None
        if row['fixed_in']:
            row['hours'] = (when(row['fixed_in']['released_at']) - when(f['reported_at'])).total_seconds() / 3600
        rows.append(row)
    rows.sort(key=lambda r: r['reported_at'], reverse=True)
    rows.sort(key=lambda r: ORDER.index(r['status']))
    unknown = {c['finding'] for c in checks} - {r['id'] for r in rows}
    if unknown:
        raise ValueError('checks without a finding: %s' % sorted(unknown))
    return rows


def index(rows):
    return {s: sum(1 for r in rows if r['status'] == s) for s in (FIXED, RELEASED, INCOMPLETE, BACK, OPEN)}


def cells_tested():
    """Cells of the counted runs, from the published tables: a cell is one fault on one system in one setting."""
    with open(os.path.join(REPO, 'results', 'round2.md'), encoding='utf-8') as f:
        found = re.search(r'\b(\d+) main, (\d+) option, (\d+) supplementary, (\d+) baseline', f.read())
    with open(os.path.join(REPO, 'results', 'counted_vs_trial.md'), encoding='utf-8') as f:
        first = re.search(r'All (\d+) registered cells', re.sub(r'\s+', ' ', f.read()))
    return int(first.group(1)), sum(int(n) for n in found.groups())


def result(check):
    total = check['ok'] + check['failed'] + check['inconclusive']
    word = 'passed %d of %d' % (check['ok'], total) if check['ok'] else 'failed %d of %d' % (check['failed'], total)
    if check['ok'] and check['failed']:
        word = 'failed %d of %d' % (check['failed'], total)
    return word + (', %d inconclusive' % check['inconclusive'] if check['inconclusive'] else '')


def looked_up(rows):
    return min(r['newest']['looked_up_at'] for r in rows)


def summary(rows):
    n = index(rows)
    words = [(FIXED, 'fixed and checked'), (RELEASED, 'fix released, not checked'), (INCOMPLETE, 'fix incomplete'), (BACK, 'came back'), (OPEN, 'open')]
    return ['%d found' % len(rows)] + ['%d %s' % (n[status], word) for status, word in words if n[status]]


def median_hours(rows):
    hours = sorted(r['hours'] for r in rows if r['hours'] is not None)
    if not hours:
        return None
    mid = len(hours) // 2
    return hours[mid] if len(hours) % 2 else (hours[mid - 1] + hours[mid]) / 2


# ---- HTML -----------------------------------------------------------------------------------------------------------

e = html.escape


def link(url, text, label=None):
    return '<a href="%s"%s>%s</a>' % (e(url), ' aria-label="%s"' % e(label) if label else '', e(text))


def code(text):
    """Escape, and turn `x` into <code>x</code>."""
    return re.sub(r'`([^`]+)`', r'<code>\1</code>', e(text))


def run_links(check):
    out = []
    for i, r in enumerate(check['runs'], 1):
        out.append(link(FILES + r['path'], str(i), 'run %d on %s, %s: %s' % (i, check['version'], check['kind'], r['result'])))
    return ' '.join(out)


def html_row(r):
    last = r['last']
    status = status_mark(r)
    if r['fixed_in']:
        status += '<br>' + link(r['fixed_in']['url'], r['fixed_in']['version'])
        status += '<small>%s after the report</small>' % duration(r['hours'])
    elif r['claimed']:
        status += '<br>' + link(r['claimed'][-1]['url'], r['claimed'][-1]['version'])
    newest = link(r['newest']['url'], r['newest']['version'])
    if r['stale']:
        newest += '<small class="stale">newer release, not checked</small>'
    cells = [
        ('System', e(r['system'])),
        ('What breaks', code(r['what'])),
        ('Promised?', '<strong>Broken promise</strong>' if r['promise'] == 'broken' else 'Not promised'),
        ('Found in', e(r['first']['version'])),
        ('Reported', '%s<small>by %s, %s</small>' % (link(r['report_url'], r['report']), 'me' if r['reported_by'] == 'us' else 'others', day(r['reported_at']))),
        ('Fixed in', status),
        ('Last checked', '%s<small>%s%s</small>' % (e(last['version']), day(last['date']), SHORT[last['kind']])),
        ('Newest release', newest),
        ('Evidence', '%s<small class="runs">runs %s</small>' % (e(result(last)), run_links(last))),
        ('Article', '<span class="nw">%s</span>' % link(r['article_url'], r['article_label']) if r['article_url'] else '<span class="none">none yet</span>'),
    ]
    out = ['<tbody id="%s">' % e(r['id']), '<tr>']
    for i, (name, body) in enumerate(cells):
        tag = 'th scope="row"' if i == 0 else 'td'
        out.append('<%s data-label="%s"><div>%s</div></%s>' % (tag, name, body, tag.split()[0]))
    out.append('</tr>')
    out.append('<tr class="more"><td colspan="%d"><details><summary>Details and %s of %s</summary>' % (len(cells), plural(len(r['checks']), 'check'), e(r['report'])))
    out.append('<p>%s</p>' % code(r['note']))
    if r['promise_quote']:
        out.append('<p>The documentation: “%s” %s</p>' % (code(r['promise_quote']), link(r['promise_url'], 'Source')))
    out.append('<ul>')
    for c in r['checks']:
        extra = (' with ' + c['with']) if c.get('with') else ''
        note = ' ' + code(c['note']) if c.get('note') else ''
        out.append('<li><b>%s</b>%s, %s, %s: %s. Runs %s.%s</li>' % (e(c['version']), e(extra), day(c['date']), KIND[c['kind']], e(result(c)), run_links(c), note))
    out.append('</ul>')
    out.append('<p>%s</p>' % link('#' + r['id'], 'Link to this row'))
    out.append('</details></td></tr></tbody>')
    return '\n'.join(out)


CSS = '''
:root{--ink:#1f2328;--soft:#59636e;--line:#d8dee4;--accent:#0b5cad;--warn:#8a4b00}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:#fff;color:var(--ink);font:17px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main,footer{max-width:1200px;margin:0 auto;padding:0 24px}
main{padding-top:48px}
.text{max-width:800px}
h1{font-size:34px;line-height:1.2;margin:0 0 16px;letter-spacing:-.01em;text-wrap:balance}
h2{font-size:22px;margin:48px 0 8px}
p{margin:0 0 14px}
a{color:var(--accent);text-underline-offset:2px}
a:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.index{font-size:21px;margin:24px 0 6px}
.index b{font-weight:650}
.soft,small{color:var(--soft)}
.soft{font-size:15px}
table{width:100%;border-collapse:collapse;margin-top:28px;font-size:15px;line-height:1.45}
thead th{text-align:left;font-weight:600;color:var(--soft);padding:8px 9px;border-bottom:2px solid var(--ink);vertical-align:bottom}
tbody{border-bottom:1px solid var(--line);scroll-margin-top:12px}
tbody th,tbody td{padding:14px 9px 4px;text-align:left;vertical-align:top;font-weight:400}
tbody th{font-weight:650}
tbody:target{box-shadow:inset 4px 0 0 var(--accent)}
small{display:block;font-size:14px}
.nw{white-space:nowrap}
.stale{color:var(--warn)}
.none{color:var(--soft)}
.status{font-weight:650;white-space:nowrap}
.fixed{color:var(--accent)}
.c-what{width:24%}
.more td{padding:0 9px 14px}
summary{cursor:pointer;color:var(--soft);width:fit-content}
details>*:not(summary){max-width:800px}
details p{margin:10px 0}
ul{margin:10px 0;padding-left:20px}
li{margin:5px 0}
code{font:0.92em ui-monospace,Menlo,Consolas,monospace;overflow-wrap:anywhere}
dt{font-weight:650}
dd{margin:0 0 10px}
footer{padding-bottom:64px}
h3{font-size:18px;margin:28px 0 4px}
.problem{margin:14px 0 14px;padding-left:16px;border-left:3px solid var(--line)}
.problem p{margin:0 0 4px}
.problem b{font-weight:650}
pre{margin:10px 0 16px;padding:12px 14px;background:#f6f8fa;white-space:pre-wrap;overflow-wrap:anywhere;font-size:15px;line-height:1.5}
figure{margin:20px 0 24px}
figure img{display:block;width:100%;height:auto}
.case{margin:0 0 16px}
@media (max-width:1100px){
 table,tbody,tr,td,tbody th{display:block}
 thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
 table{font-size:16px}
 tbody{border:1px solid var(--line);border-radius:6px;margin-bottom:18px;padding:14px 16px}
 tbody th,tbody td{padding:5px 0;display:grid;grid-template-columns:118px minmax(0,1fr);gap:12px}
 tbody th::before,tbody td[data-label]::before{content:attr(data-label);color:var(--soft);font-weight:400;font-size:15px}
 tbody th{font-size:19px}
 tbody th::before{content:none}
 tbody th,tbody td[data-label="What breaks"]{display:block}
 tbody td[data-label="What breaks"]::before{content:none}
 .more td{display:block;padding:8px 0 0}
 .runs a{display:inline-block;padding:2px 4px}
}
@media (max-width:600px){
 main,footer{padding-left:16px;padding-right:16px}
 main{padding-top:28px}
 h1{font-size:27px}
 .index{font-size:19px}
 figure img{max-width:400px}
}
'''


# Counts visits with Cloudflare Web Analytics, without cookies. The token is public. A local copy of the page sends nothing.
COUNTER = """<script>
if (location.hostname === '%s') {
  var beacon = document.createElement('script');
  beacon.type = 'module';
  beacon.src = 'https://static.cloudflareinsights.com/beacon.min.js';
  beacon.setAttribute('data-cf-beacon', '{"token": "2ecfa71a07834885a9cabd324f9191d5"}');
  document.body.appendChild(beacon);
}
</script>""" % HOST


def head(title, description, url, image=None):
    out = ['<!DOCTYPE html>', '<html lang="en">', '<head>', '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           '<title>%s</title>' % e(title), '<meta name="description" content="%s">' % e(description),
           '<link rel="canonical" href="%s">' % url, '<meta property="og:type" content="%s">' % ('article' if image else 'website'),
           '<meta property="og:site_name" content="Albedo Lab">', '<meta property="og:url" content="%s">' % url,
           '<meta property="og:title" content="%s">' % e(title), '<meta property="og:description" content="%s">' % e(description)]
    if image:
        out += ['<meta property="og:image" content="%s">' % image, '<meta property="og:image:width" content="1200">',
                '<meta property="og:image:height" content="630">', '<meta property="og:image:alt" content="%s">' % e(title)]
    out += ['<meta name="twitter:card" content="%s">' % ('summary_large_image' if image else 'summary'),
            '<link rel="icon" href="data:,">', '<style>%s</style>' % CSS, '</head>', '<body>', '<main>']
    return out


def problems():
    """The problems in the order of the classes, each with its text and figures."""
    found = read_lines(os.path.join('problems', 'problems.jsonl'))
    with open(os.path.join(HERE, 'problems', 'figures.json'), encoding='utf-8') as f:
        figures = json.load(f)
    for p in found:
        with open(os.path.join(HERE, 'problems', p['slug'] + '.md'), encoding='utf-8') as f:
            p['text'] = f.read()
        p['figures'] = figures[p['slug']]
    return found


def status_mark(r):
    return '<span class="status %s"><span aria-hidden="true">%s</span> %s</span>' % (CLASS[r['status']], MARK[r['status']], e(r['status']))


def catalog_html(rows):
    out = []
    listed = problems()
    for group in read_lines(os.path.join('problems', 'classes.jsonl')):
        out += ['<h3>%s</h3>' % e(group['class']), '<p>%s</p>' % e(group['text'])]
        for p in listed:
            if p['class'] != group['class']:
                continue
            seen = ' · '.join('<span class="nw">%s: %s</span>' % (link('#' + r['id'], r['system']), status_mark(r)) for r in rows if r['problem'] == p['slug'])
            out.append('<div class="problem"><p><b>%s</b></p><p>%s</p><p class="soft">%s</p></div>' % (
                link('problems/%s/' % p['slug'], p['name']), e(p['card']), seen))
    return out


def case_html(r):
    first, last = r['first'], r['last']
    text = '<b>%s</b>, %s. %s ' % (link('../../#' + r['id'], r['system']), status_mark(r), code(r['what']))
    text += 'Found in %s. ' % e(first['version'])
    if r['fixed_in']:
        text += 'Fixed in %s. ' % link(r['fixed_in']['url'], r['fixed_in']['version'])
    text += 'Last checked on %s, %s: %s%s. ' % (e(last['version']), day(last['date']), e(result(last)), SHORT[last['kind']])
    text += 'Issue %s, reported by %s.' % (link(r['report_url'], r['report']), 'me' if r['reported_by'] == 'us' else 'others')
    return '<p class="case">%s</p>' % text


def figure_html(p, kind):
    figure = p['figures'][kind]
    _, w, h = catalog.svg(figure, True)
    _, pw, ph = catalog.svg(figure, False)
    return ('<figure><picture><source media="(max-width:600px)" srcset="%s-phone.svg" width="%d" height="%d">'
            '<img src="%s.svg" width="%d" height="%d" alt="%s"></picture></figure>' % (kind, pw, ph, kind, w, h, e(catalog.alt(figure))))


def problem_page(p, rows):
    url = URL + 'problems/%s/' % p['slug']
    cases = [r for r in rows if r['problem'] == p['slug']]
    blocks = {'cases': '\n'.join(case_html(r) for r in cases) + '\n<p>The runs are linked in the table, in the details of the row.</p>'}
    for name, kind in (('picture: what happens', 'problem'), ('picture: the fix', 'fix')):
        if kind in p['figures']:
            blocks[name] = figure_html(p, kind)
    out = head(p['name'] + ' · Faults in multi-agent systems', p['description'], url, url + 'preview.png')
    out += ['<div class="text">', '<p class="soft">%s · %s</p>' % (link('../../', 'All problems and the table'), e(p['class'])),
            '<h1>%s</h1>' % e(p['name']), catalog.text_html(p['text'], blocks), '</div>', '</main>', '<footer><div class="text">',
            '<p class="soft">Most tests use a scripted worker in place of the model, on one Mac. A few runs show that something happens; '
            'they are not a rate. The test tool and the runs behind this page are in %s.</p>' % link(GITHUB, 'fault-lab'),
            '<p class="soft">%s · %s</p>' % (link('../../', 'All problems and the table'), link('../../#send', 'Send me your system to test')),
            '</div></footer>', COUNTER, '</body>', '</html>']
    return '\n'.join(out) + '\n'


def page(rows):
    heads = ['System', 'What breaks', 'Promised?', 'Found in', 'Reported', 'Fixed in', 'Last checked', 'Newest release', 'Evidence', 'Article']
    parts = summary(rows)
    first, second = cells_tested()
    median = median_hours(rows)
    out = head(TITLE, DESCRIPTION, URL) + [
           '<div class="text">', '<h1>%s</h1>' % e(TITLE), '<p>%s</p>' % e(METHOD),
           '<p>Do you build such a system? %s</p>' % link('#send', 'Send it to me to test.'),
           '<p class="index"><b>%s</b></p>' % ' · '.join(e(p) for p in parts)]
    text = 'Tested: %d cells in round 1, %d in round 2. A cell is one fault on one system in one setting.' % (first, second)
    if median is not None:
        text += ' Median time from the report to the release with the fix: %s, over the %s fixed and checked.' % (duration(median), plural(index(rows)[FIXED], 'failure'))
    out.append('<p class="soft">%s</p>' % e(text))
    stamp = when(looked_up(rows))
    out.append('<p class="soft">Newest releases looked up on %s, %s UTC.</p>' % (day(looked_up(rows)), stamp.strftime('%H:%M')))
    out += ['<h2 id="problems">The problems</h2>'] + catalog_html(rows)
    out += ['<h2 id="table">The table</h2>', '<p>One row for each failure in each system.</p>', '</div>', '<table>', '<thead><tr>%s</tr></thead>' % ''.join(
        '<th scope="col"%s>%s</th>' % (' class="c-what"' if h == 'What breaks' else '', h) for h in heads)]
    out += [html_row(r) for r in rows]
    out += ['</table>', '<div class="text">', '<h2>How to read it</h2>', '<dl>']
    out += ['<dt>%s</dt><dd>%s</dd>' % (e(a), e(b)) for a, b in RULES]
    out += ['</dl>', '</div>', '</main>', '<footer><div class="text">', '<h2>More</h2>', '<ul>']
    for url, text in FOOTER:
        out.append('<li>%s</li>' % link(url, text))
    out += ['</ul>', '<h2 id="send">%s</h2>' % e(CALL), '<p>%s%s%s</p>' % (CALL_TEXT[0], link(ISSUES, CALL_TEXT[1]), CALL_TEXT[2])]
    out += ['</div></footer>', COUNTER, '</body>', '</html>']
    return '\n'.join(out) + '\n'


FOOTER = [
    ('https://blog.albedoweb.com/fault-testing-four-multi-agent-systems', 'Article on round 1: Fault-testing four multi-agent systems'),
    (BLOB + 'results/RESULTS.md', 'All results of round 1'),
    (BLOB + 'results/round2.md', 'All results of round 2, with the cells that have no issue'),
    (BLOB + 'REPRODUCE.md', 'How to repeat a run'),
    (FILES + 'tracker', 'The data behind this page'),
]


# ---- Markdown -------------------------------------------------------------------------------------------------------

def md(text):
    return text.replace('|', '\\|')


def markdown(rows):
    out = ['# ' + TITLE, '', 'Generated by `tracker/build.py` from the data files here. Do not edit by hand.', '', METHOD, '',
           '**%s**' % ' · '.join(summary(rows)), '',
           'Newest releases looked up on %s.' % day(looked_up(rows)), '',
           '| System | What breaks | Promised? | Found in | Reported | Fixed in | Last checked | Newest release | Evidence | Article |',
           '|---|---|---|---|---|---|---|---|---|---|']
    for r in rows:
        last = r['last']
        fixed = '**%s**' % r['status']
        release = r['fixed_in'] or (r['claimed'][-1] if r['claimed'] else None)
        if release:
            fixed += ', [%s](%s)' % (release['version'], release['url'])
        runs = ' '.join('[%d](../%s)' % (i, run['path']) for i, run in enumerate(last['runs'], 1))
        cells = ['<a id="%s"></a>%s' % (r['id'], r['system']), md(r['what']),
                 'Broken promise' if r['promise'] == 'broken' else 'Not promised', r['first']['version'],
                 '[%s](%s), by %s' % (r['report'], r['report_url'], 'me' if r['reported_by'] == 'us' else 'others'), fixed,
                 '%s, %s%s' % (last['version'], day(last['date']), SHORT[last['kind']]),
                 '[%s](%s)%s' % (r['newest']['version'], r['newest']['url'], ', not checked' if r['stale'] else ''),
                 '%s: %s' % (result(last), runs), '[%s](%s)' % (r['article_label'], r['article_url']) if r['article_url'] else 'none yet']
        out.append('| ' + ' | '.join(cells) + ' |')
    out += ['', '## How to read it', '']
    out += ['- **%s:** %s' % rule for rule in RULES]
    out += ['', 'All checks, also on older versions: [`checks.jsonl`](checks.jsonl).',
            '', '**%s** %s[%s](%s)%s' % (CALL, CALL_TEXT[0], CALL_TEXT[1], ISSUES, CALL_TEXT[2])]
    return '\n'.join(out) + '\n'


def outputs(rows):
    """Every written file with its text."""
    changed = max([looked_up(rows)[:10]] + [c['date'] for r in rows for c in r['checks']])
    listed = problems()
    urls = [URL] + [URL + 'problems/%s/' % p['slug'] for p in listed]
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
               + ''.join('  <url><loc>%s</loc><lastmod>%s</lastmod></url>\n' % (u, changed) for u in urls) + '</urlset>\n')
    pages = []
    for p in listed:
        folder = os.path.join(SITE, 'problems', p['slug'])
        pages.append((os.path.join(folder, 'index.html'), problem_page(p, rows)))
        for kind, figure in p['figures'].items():
            pages.append((os.path.join(folder, kind + '.svg'), catalog.svg(figure, True)[0]))
            pages.append((os.path.join(folder, kind + '-phone.svg'), catalog.svg(figure, False)[0]))
    return [(MD, markdown(rows)), (PAGE, page(rows)), (os.path.join(SITE, 'sitemap.xml'), sitemap),
            (os.path.join(SITE, 'robots.txt'), 'User-agent: *\nAllow: /\n\nSitemap: %ssitemap.xml\n' % URL),
            (os.path.join(SITE, 'CNAME'), HOST + '\n'), (os.path.join(SITE, '.nojekyll'), '')] + pages


def main(argv):
    rows = load()
    status = 0
    for path, text in outputs(rows):
        if '--check' in argv:
            with open(path, encoding='utf-8') as f:
                if f.read() != text:
                    print('out of date: ' + os.path.relpath(path, REPO))
                    status = 1
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
    print(' · '.join(summary(rows)))
    return status


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
