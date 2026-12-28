"""systems.py: one entry per system, for the pages of the systems.

    python3 tracker/systems.py            # writes tracker/systems.json
    python3 tracker/systems.py --check    # exit 1 if the file is not what the data gives

The texts are in systems.jsonl, by hand. Everything else comes from cells.json, findings.jsonl, checks.jsonl and the quotes in
`claims/` and `prereg/round2/claims.json`. Alphabetical, without totals: the systems got different numbers of tests.
"""
import glob
import json
import os
import re
import sys

import build
from names import FAULTS, OWN_NAME, setting, split_version

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT = os.path.join(HERE, 'systems.json')
NOTE = 'In alphabetical order. This is not a ranking: the systems got different numbers of tests.'
SETUP_NOTE = 'A few runs show that something happens. They are not a rate.'
PLATFORM = {'macos': 'macOS', 'linux': 'Linux'}
# Crash, time and completion failures: for these, a page says why a test is missing.
EXPLAINED = [f for f, _ in FAULTS if re.match(r'F([1-6]|8|9|1[0-2]|1[5-9])[ab]?$', f)]
ADDED = ('F15a', 'F15b', 'F16', 'F17', 'F18', 'F19')
ADDED_TEXT = 'I added these tests in the second round and ran them only on Paperclip and Puppetmaster.'
SOURCES = {'multica': 'https://github.com/multica-ai/multica/blob/v0.17.1/',
           'paperclip': 'https://github.com/paperclipai/paperclip/blob/v2026.1214.0/',
           'puppetmaster': 'https://github.com/professorpalmer/Puppetmaster/blob/v1.56.3/'}


def run_time(path):
    d, t = re.search(r'(\d{8})T(\d{6})Z', path.rstrip('/').rsplit('-', 1)[-1]).groups()
    return '%s-%s-%sT%s:%s:%sZ' % (d[:4], d[4:6], d[6:], t[:2], t[2:4], t[4:])


def claims():
    out = {}
    for path in sorted(glob.glob(os.path.join(REPO, 'claims', '*.json'))):
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        out.update(data.get('claims', data))
    with open(os.path.join(REPO, 'prereg', 'round2', 'claims.json'), encoding='utf-8') as f:
        for key, c in json.load(f)['claims'].items():
            if c['system'] in SOURCES:
                c = dict(c, url='%s%s#L%d-L%d' % (SOURCES[c['system']], c['file'], c['lines'][0], c['lines'][1]))
            out[key] = c
    return out


def cell(c, rows):
    """`reported` is the finding that was seen in the counted runs of this cell. Runs that only checked the fix do not count."""
    reported = next((r for r in rows if c['result'] != 'handled' and any(
        x['path'].rstrip('/') in {p.rstrip('/') for p in c['runs']} for k in r['checks'] for x in k['runs'] if x['result'] == 'failed')), None)
    version, host = split_version(c['system'], c['version'])
    later = c['later'] and dict(c['later'], runs=[build.FILES + r.rstrip('/') for r in c['later']['runs']])
    return dict({k: c[k] for k in ('cell', 'round', 'role', 'result', 'outcomes', 'promise', 'note', 'kind') if k in c}, version=version,
                platform=PLATFORM[c['platform']], setting=setting(c), later=later, reported=reported and reported['id'], runs=[build.FILES + r.rstrip('/') for r in c['runs']],
                **{'with': host})


def tested_versions(mine, rows):
    """Every version that was run, newest date first: the rounds from the cells, later tests from the checks."""
    out = {}

    def add(version, host, platform, date, kind):
        dates = out.setdefault((version, host, platform, kind), [])
        dates.append(date)
    for c in mine:
        version, host = split_version(c['system'], c['version'])
        for r in c['runs']:
            add(version, host, PLATFORM[c['platform']], run_time(r)[:10], 'not counted' if c.get('kind') else 'round %d' % c['round'])
        later = c['later'] or {}
        if 'version' in later:  # run on another version
            for r in later['runs']:
                add(later['version'], later['with'], PLATFORM[c['platform']], run_time(r)[:10], 'not counted')
    for r in rows:
        for k in r['checks']:
            if k['kind'] != 'counted':
                add(k['version'], k.get('with'), k['platform'], k['date'], {'later run': 'not counted', 'trial': 'trial'}[k['kind']])
    out = [{'version': v, 'with': w, 'platform': p, 'kind': k, 'from': min(d), 'to': max(d)} for (v, w, p, k), d in out.items()]
    return sorted(out, key=lambda x: (x['to'], x['from'], x['version'], x['with'] or '', x['kind'], x['platform']), reverse=True)


def promise(p, quotes):
    """One quote. `also` takes the second quote of the same claim, `join` adds the rest of the line, which is a claim of its own."""
    c = quotes[p['id']]
    if 'also' in p:
        also = c['also'] if isinstance(c['also'], list) else [c['also']]
        second = also[p['also']]
        c = {'quote': second['quote'], 'file': second['file'], 'url': c['url'].replace(c['file'], second['file'])}
        assert c['url'].endswith(second['file']), p['id']
    text, path = c['quote'], c['file']
    if 'join' in p:
        rest = quotes[p['join']]
        assert (rest['file'], rest['lines']) == (path, c['lines']), p['id']
        text = '%s %s)' % (text, rest['quote'])
    return {'id': p['id'], 'quote': text, 'url': c['url'], 'file': path, 'faults': p['faults'], 'note': p.get('note'),
            'source': 'code comment or message' if path.endswith('.py') else 'documentation'}


def system(s, cells, rows, quotes):
    mine = [c for c in cells if c['system'] in s['cells']]
    rows = [r for r in rows if r['system'] == s['name']]
    faults, missing = [], []
    for f, name in FAULTS:
        got = [c for c in mine if c['fault'] == f]
        if got:
            faults.append({'fault': f, 'name': OWN_NAME.get((s['slug'], f), name), 'cells': [cell(c, rows) for c in got]})
        elif f in EXPLAINED:
            reason = s['not_run'].get(f) or (ADDED_TEXT if f in ADDED else None)
            if reason is None:
                raise ValueError('%s: no reason why %s was not run' % (s['name'], f))
            if missing and missing[-1]['why'] == reason:
                missing[-1]['faults'].append(f)
                missing[-1]['names'].append(name)
            else:
                missing.append({'faults': [f], 'names': [name], 'why': reason})
    findings = [{'id': r['id'], 'faults': r['fault'].split(', ') if r['fault'] else [], 'what': r['what'], 'problem': r['problem'], 'status': r['status'], **({'open_on': build.still_open(r)} if build.still_open(r) else {}),
                 'report': r['report'], 'report_url': r['report_url'], 'reported_by': r['reported_by'], 'reported_at': r['reported_at'],
                 'promise': r['promise'], 'fixed_in': r['fixed_in'], 'last_version': r['last']['version'], 'last_date': r['last']['date'],
                 'note': r['note'], 'anchor': '/#' + r['id']} for r in rows]
    return {'slug': s['slug'], 'name': s['name'], 'about': s['about'], 'about_sources': s['about_sources'], 'setup': s['setup'],
            'versions': tested_versions(mine, rows), 'faults': faults,
            'control': [cell(c, rows) for c in mine if c['fault'] == 'none'], 'findings': findings,
            'promises': [promise(p, quotes) for p in s['promises']], 'not_tested': missing, 'limits': s['limits']}


def text():
    with open(os.path.join(HERE, 'cells.json')) as f:
        cells = json.load(f)
    rows, quotes = build.load(), claims()
    out = [system(s, cells, rows, quotes) for s in sorted(build.read_lines('systems.jsonl'), key=lambda s: s['name'].lower())]
    return json.dumps({'note': NOTE, 'setup_note': SETUP_NOTE, 'systems': out}, ensure_ascii=False, indent=1) + '\n'


if __name__ == '__main__':
    new = text()
    if '--check' in sys.argv[1:]:
        with open(OUT, encoding='utf-8') as f:
            sys.exit(0 if f.read() == new else 'systems.json is out of date: run python3 tracker/systems.py')
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(new)
