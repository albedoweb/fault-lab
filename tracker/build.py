#!/usr/bin/env python3
"""build.py: make tracker/FINDINGS.md, the table in README.md, systems.json and the files of tracker/site from the data files.

    python3 tracker/build.py            # write them
    python3 tracker/build.py --check    # exit 1 when a written file differs from the data

Input: findings.jsonl, checks.jsonl (lines are only added; a finding that I withdraw leaves both for withdrawn.jsonl), systems.jsonl, cells.json (from cells.py), releases.json (from
check_releases.py), reports_without_row.jsonl, problems/. The look is in look/ and look.py, the pages are in pages.py. The status is worked out here and is written in no
data file. The same input gives the same bytes. Standard library only.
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
import versions  # noqa: E402

GITHUB = 'https://github.com/albedoweb/fault-lab'
FILES = GITHUB + '/tree/harness/'
BLOB = GITHUB + '/blob/harness/'
MD = os.path.join(HERE, 'FINDINGS.md')
SITE = os.path.join(HERE, 'site')
PAGE = os.path.join(SITE, 'index.html')
FRONT = os.path.join(REPO, 'README.md')
MARKS = ('<!-- reports: written by tracker/build.py, do not edit by hand -->\n', '<!-- end of reports -->\n')
HOST = 'faults.albedoweb.com'
URL = 'https://%s/' % HOST

OPEN, RELEASED, FIXED, INCOMPLETE, BACK = 'Open', 'Fix released', 'Fixed, checked', 'Fix incomplete', 'Came back'
CLASS = {OPEN: 'open', RELEASED: 'part', FIXED: 'fixed', INCOMPLETE: 'part', BACK: 'open'}
ORDER = [OPEN, BACK, INCOMPLETE, RELEASED, FIXED]  # what still fails comes first
SHORT = {'counted': '', 'later run': ', later run', 'trial': ', trial'}
KIND = {'counted': 'counted', 'later run': 'later run, not counted', 'trial': 'trial'}

TITLE = 'Faults in AI agents: found, fixed, checked'
METHOD = ('I crash, hang and delay parts of multi-agent AI systems on purpose. A scripted worker takes the place of the model, '
          'and a checker reads what really happened. This page lists failures that have a public issue, and whether the fix '
          'holds when I run the same test again.')
RULES = [
    ('Fixed, checked', 'My own runs pass on a version with the fix. A maintainer\'s word alone gives "Fix released".'),
    ('Broken promise', 'The project\'s documentation says it, and the runs show otherwise. The quote is in the row\'s details. '
                       '"Not promised" means I found no such statement.'),
    ('Trial, later run', 'A run outside the registered plan of a test round, not counted. The other runs are counted runs of a round. '
                           'The two are never added up.'),
    ('A few runs', 'They show that something happens. They are not a rate. All runs on this page were made on one Mac.'),
    ('No scores, no ranking', 'The systems got different numbers of tests, so more rows do not mean a worse system. '
                              'Open failures come first, then the fixed ones; in each group the newest report is on top.'),
]
DESCRIPTION = 'Failures found by injecting faults into teams of AI agents and single coding agents, with the versions where each was found, fixed and checked again.'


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
    """Status and fixed-in version, from the checks and the releases that claim a fix. The newest version run decides.
    A finding that speaks about one platform (`platform`) is judged by the checks there; the others stand in its table."""
    checks = [c for c in checks if c['finding'] == finding['id'] and c['ok'] + c['failed'] > 0
              and finding.get('platform') in (None, c.get('platform'))]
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
        row['checks'] = sorted((dict(c, elsewhere=f.get('platform') not in (None, c.get('platform'))) for c in checks if c['finding'] == f['id']),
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


def still_open(row):
    """The other platforms where a check still fails on the version checked last, or a newer one. Only a finding with
    `platform` can have them: its status speaks about that platform only."""
    top = versions.key(row['last']['version'])
    return sorted({c['platform'] for c in row['checks'] if c['elsewhere'] and c['failed'] and versions.key(c['version']) >= top})


def status_label(row):
    """The status as a reader sees it."""
    still = still_open(row)
    if row['status'] == FIXED and still:
        return 'Fixed on %s; still open on %s' % (row['platform'], ' and '.join(still))
    return row['status']


def checked_on(row):
    """' on Linux' after the last result, when it must not be read as covering another platform: the failure is still open
    elsewhere, or the last version was not run on the platform where the failure was first seen."""
    if still_open(row):
        return ' on %s' % row['platform']
    last = {c['platform'] for c in row['checks'] if not c['elsewhere'] and c['version'] == row['last']['version']}
    return '' if row['first']['platform'] in last else ' on %s' % ' and '.join(sorted(last))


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


COUNTER = """<script>
if (location.hostname === '%s' && !navigator.webdriver && !/Headless/.test(navigator.userAgent)) {
  var beacon = document.createElement('script');
  beacon.type = 'module';
  beacon.src = 'https://static.cloudflareinsights.com/beacon.min.js';
  beacon.setAttribute('data-cf-beacon', '{"token": "2ecfa71a07834885a9cabd324f9191d5"}');
  document.body.appendChild(beacon);
}
</script>""" % HOST


def problems():
    """The problems in the order of the classes, each with its text. The drawings are in drawings.py and small.py."""
    found = read_lines(os.path.join('problems', 'problems.jsonl'))
    for p in found:
        with open(os.path.join(HERE, 'problems', p['slug'] + '.md'), encoding='utf-8') as f:
            p['text'] = f.read()
    return found


def and_closed(w):
    """' and closed on December 28', when the withdrawn report itself is closed."""
    if not w.get('closed'):
        return ''
    day = datetime.date.fromisoformat(w['closed'])
    return ' and closed on %s %d' % (day.strftime('%B'), day.day)


def withdrawn():
    """Findings of mine that were wrong. They are in no table and no count; the pages say that they were withdrawn."""
    return read_lines('withdrawn.jsonl')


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
        fixed = '**%s**' % status_label(r)
        release = r['fixed_in'] or (r['claimed'][-1] if r['claimed'] else None)
        if release:
            fixed += ', [%s](%s)' % (release['version'], release['url'])
        runs = ' '.join('[%d](../%s)' % (i, run['path']) for i, run in enumerate(last['runs'], 1))
        cells = ['<a id="%s"></a>%s' % (r['id'], r['system']), md(r['what']),
                 'Broken promise' if r['promise'] == 'broken' else 'Not promised', r['first']['version'],
                 '[%s](%s), by %s' % (r['report'], r['report_url'], 'me' if r['reported_by'] == 'us' else 'others'), fixed,
                 '%s, %s%s' % (last['version'], day(last['date']), SHORT[last['kind']]),
                 '[%s](%s)%s' % (r['newest']['version'], r['newest']['url'], ', not checked' if r['stale'] else ''),
                 '%s%s: %s' % (result(last), checked_on(r), runs), '[%s](%s)' % (r['article_label'], r['article_url']) if r['article_url'] else 'none yet']
        out.append('| ' + ' | '.join(cells) + ' |')
    out += ['', '## How to read it', '']
    out += ['- **%s:** %s' % rule for rule in RULES]
    out += ['', 'All checks, also on older versions: [`checks.jsonl`](checks.jsonl).']
    out += ['', '## Withdrawn', '']
    out += ['- <a id="%s"></a>%s, [%s](%s): %s. Withdrawn%s: %s. [Correction](../%s).' % (
        w['id'], w['system'], w['report'], w['report_url'], w['what'], and_closed(w), w['why'], w['correction']) for w in withdrawn()]
    return '\n'.join(out) + '\n'


def front(rows):
    """The table of my reports in the README of the repository, between its two marks. Rows reported by others are only counted."""
    mine = [r for r in rows if r['reported_by'] == 'us']
    fixed = [r for r in mine if r['status'] == FIXED]
    waiting = read_lines('reports_without_row.jsonl')
    by_system = {s: sum(r['system'] == s for r in fixed) for s in {r['system'] for r in fixed}}
    top = max(sorted(by_system), key=by_system.get)
    closed = [w for w in waiting if w['state'] != 'open']
    seen = [w for w in closed if w.get('checked')]  # checked again, but without a row in the full table
    words = ''.join('%d closed as fixed and %s, ' % (len(x), say) for x, say in
                    (([w for w in closed if not w.get('checked')], 'not checked again yet'), (seen, 'checked again in trial runs only')) if x)
    out = ['**%d reports by me: %d fixed by the maintainers and checked again, %s%d open.** %d of the %d fixes are in one project, %s.'
           % (len(mine) + len(waiting), len(fixed), words,
              len(mine) + len(waiting) - len(fixed) - len(closed), by_system[top], len(fixed), top), '',
           '| System | What broke | Report | The maintainer\'s fix | My last check |', '|---|---|---|---|---|']
    for r in sorted(mine, key=lambda r: r['status'] != FIXED):
        last, release = r['last'], r['fixed_in'] or (r['claimed'][-1] if r['claimed'] else None)
        word = '[%s](%s)' % (release['version'], release['url']) if release else 'none yet'
        if r['status'] != FIXED and release:
            word += ', ' + r['status'].lower()
        still = still_open(r)
        if still:
            word += ' on %s; **still open on %s**' % (r['platform'], ' and '.join(still))
        out.append('| %s | %s | [%s](%s) | %s | [%s: %s%s](tracker/FINDINGS.md#%s) |' % (
            r['system'], md(r['what']), r['report'], r['report_url'], word, last['version'], result(last), checked_on(r), r['id']))
    for w in waiting:
        out.append('| %s | %s | [%s](%s) | %s | %s |' % (w['system'], md(w['what']), w['report'], w['report_url'],
                   'none yet' if w['state'] == 'open' else w['fix'],
                   '[%s](%s)' % (w.get('checked', 'records'), w['records']) if w['records'] else 'records not published yet'))
    out += ['', '"Passed" means that the failure did not come back in those few runs; it is not a rate. %s were open on %s%s. '
            'The site counts %d findings: the %d here %s, and %d that others had reported before me ([full table](tracker/FINDINGS.md)). '
            'The other %d reports here are not on it.'
            % ('The open reports outside the full table' if seen else 'The reports without a last check',
               day(min(w['state_read_on'] for w in waiting)),
               ', except ' + ', '.join(w['report'] for w in closed) if closed and not seen else '', len(rows), len(mine),
               'whose last check links to the full table' if seen else 'with a last check',
               len(rows) - len(mine), len(waiting)), '']
    with open(FRONT, encoding='utf-8') as f:
        text = f.read()
    if any(text.count(m) != 1 for m in MARKS):
        raise ValueError('README.md needs each mark of the reports exactly once')
    head, rest = text.split(MARKS[0])
    return head + MARKS[0] + '\n'.join(out) + MARKS[1] + rest.split(MARKS[1])[1]


def outputs(rows):
    """Every written file with its text, or its bytes for a font."""
    import look  # these modules import this one
    import pages
    import systems
    changed = max([looked_up(rows)[:10]] + [c['date'] for r in rows for c in r['checks']] + [w['date'] for w in withdrawn()])
    made = pages.outputs(rows)
    gone = {'problems/%s/' % w['slug'] for w in withdrawn()}  # kept at their address, in no list
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
               + ''.join('  <url><loc>%s</loc><lastmod>%s</lastmod></url>\n' % (URL + path, changed) for path, _ in made if path not in gone) + '</urlset>\n')
    out = [(systems.OUT, systems.text()), (MD, markdown(rows)), (FRONT, front(rows))]
    out += [(os.path.join(SITE, path, 'index.html'), text) for path, text in made]
    out += [(os.path.join(SITE, 'look', name), text) for name, text in look.files().items()]
    for name in [f[2] for f in look.FONTS] + look.LICENCES:
        with open(os.path.join(HERE, 'look', 'fonts', name), 'rb') as f:
            out.append((os.path.join(SITE, 'look', 'fonts', name), f.read()))
    return out + [(os.path.join(SITE, 'sitemap.xml'), sitemap),
                  (os.path.join(SITE, 'robots.txt'), 'User-agent: *\nAllow: /\n\nSitemap: %ssitemap.xml\n' % URL),
                  (os.path.join(SITE, 'CNAME'), HOST + '\n'), (os.path.join(SITE, '.nojekyll'), '')]


def by_hand():
    """Files of the site that are not made here: the previews, from make_previews.py."""
    return {os.path.join(SITE, 'problems', p['slug'], 'preview.png') for p in problems()}


def main(argv):
    rows = load()
    status = 0
    wanted = {path: text if isinstance(text, bytes) else text.encode('utf-8') for path, text in outputs(rows)}
    present = {os.path.join(folder, name) for folder, _, names in os.walk(SITE) for name in names}
    for path in sorted(present - set(wanted) - by_hand()):
        if '--check' in argv:
            print('not made by build.py: ' + os.path.relpath(path, REPO))
            status = 1
        else:
            os.remove(path)
    for path, text in wanted.items():
        old = None
        if os.path.exists(path):
            with open(path, 'rb') as f:
                old = f.read()
        if old == text:
            continue
        if '--check' in argv:
            print('out of date: ' + os.path.relpath(path, REPO))
            status = 1
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'wb') as f:
                f.write(text)
    print(' · '.join(summary(rows)))
    return status


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
