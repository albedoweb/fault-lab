"""squares.py: every cell of cells.json as one square, for the home page and the pages of the systems.

The look is in look/squares.css, the behaviour in look/squares.js, the frame in look/squares.html. The words and the counts come from here.
"""
import html
import json
import os
import re
import sys

from names import NAME, OWN_NAME, setting, split_version

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.append(os.path.join(REPO, 'oracle'))
import restart_halves  # noqa: E402

FAMILIES = [
    ('long', 'Processes that live too long', ['F2', 'F16']),
    ('wait', 'Waiting and noticing', ['F1', 'F15a', 'F15b']),
    ('restart', 'State after a restart', ['F7', 'F7a', 'F7b', 'F17']),
    ('two', 'Two workers, one task', ['F6', 'F11', 'F12a', 'F12b', 'F18']),
    ('checks', 'Checks and promises', ['F3', 'F4a', 'F4b', 'F5a', 'F5b', 'F8', 'F9', 'F10', 'F19']),
    ('access', 'Access', ['F13a', 'F13b', 'F13c', 'F14']),
    ('control', 'Control runs', ['none']),
]
FAULT_NAME = dict(NAME, none='Nothing broken (control run)')
SYSTEM_NAME = {'hermes-dag': 'oh-my-hermes', 'hermes-kanban': 'Hermes Agent', 'multica': 'Multica', 'openworker': 'OpenWorker',
               'paperclip': 'Paperclip', 'puppetmaster': 'Puppetmaster'}
PLATFORM_NAME = {'macos': 'macOS', 'linux': 'Linux'}
# id, value in cells.json, name, css class. The last four are the groups of cells.json that are no results: they are drawn and counted
# apart, so that they add to no result; the card still says what happened.
RESULTS = [
    ('handled', 'handled', 'Handled', 'r-h'),
    ('stopped', 'stopped', 'Stopped', 'r-s'),
    ('warned', 'warned', 'Warned only', 'r-w'),
    ('not-handled', 'not handled', 'Not handled', 'r-n'),
    ('no-result', 'no result', 'No result', 'r-x'),
    ('rerun', 'being run again', 'Being run again', 'r-r'),
    ('control', None, 'Control runs', 'r-c'),
    ('extra', None, 'Extra tests', 'r-e'),
    ('mine', None, 'My mistakes', 'r-m'),
    ('later', None, 'Later trials', 'r-l'),
]
RES_ID = {r[1]: r[0] for r in RESULTS if r[1]}
RES_NAME = {r[0]: r[2] for r in RESULTS}
RES_CLS = {r[0]: r[3] for r in RESULTS}
PROMISE = {'broken': 'The documentation promised this.', 'not promised': 'The documentation did not promise this.',
           'opt-in': 'This works only with an option turned on.'}
ROLE = {'not reachable': 'Extra test, not counted as a result: the normal setup does not let this fault happen.',
        'extra': 'Extra test, run once. By the plan, written before the runs, it is reported but is not a result.',
        'mine': 'My mistake, not counted as a result: my side broke the system’s written rules here.', 'control': 'Control run: nothing was broken.'}

esc = html.escape


def outcomes(o):
    return {RES_ID[k]: v for k, v in o.items()}


def version_name(system, version):
    own, host = split_version(system, version)
    return '%s with %s' % (own, host) if host else own


def documented():
    """{cell id: what its card says} from documented.json: the system's own text describes this. No result and no count changes."""
    with open(os.path.join(HERE, 'documented.json'), encoding='utf-8') as f:
        entries = json.load(f)['cells']
    out = {}
    for cell, d in entries.items():
        repo, ref, path, line = re.fullmatch(r'([^@:]+)@([^:]+):(.+):(\d+)', d['place']).groups()
        harm, only_possible = d['harm'], 'possible, not seen as such in the run: '
        if harm.startswith(only_possible):
            rest = harm[len(only_possible):]
            harm = 'possible, but not seen in these runs: ' + rest[0].lower() + rest[1:]
        out[cell] = {'q': d['line'], 'at': '%s, line %s, at %s' % (path, line, ref), 'h': 'The harm: %s.' % harm,
                     'u': 'https://github.com/%s/blob/%s/%s?plain=1#L%s' % (repo, ref, path, line)}
    return out


# A file that a cell's note points to, shown as a link after the note.
NOTE_LINKS = {'hermes-dag:f2': 'results/reverdict_i4.md', 'openworker:f10-check': 'amendments.md',
              'openworker:f10-stamp': 'amendments.md', 'openworker:f10-stamp-ap-only': 'amendments.md'}
NOTE_LINKS.update(dict.fromkeys(['hermes-dag:f%s-skill' % f for f in ('3', '4a', '4b')], 'trials/2026-12-28/ulw-skill-lead/README.md'))
NOTE_LINKS.update(dict.fromkeys(
    ['hermes-dag:f%s' % f for f in ('3', '4a', '4b', '5a-trust', '6', '9-replan')] + ['hd.f7', 'hd.f7.follow', 'pm.f7.cli', 'pm.f7.wait',
     'hermes-kanban:f6-check', 'openworker:f8-stamp'] +
    ['openworker:%s-%s' % (f, lead) for f in ('f13a', 'f13b', 'f13c', 'f14') for lead in ('stamp', 'check')], 'amendments.md'))


NOTE_LINKS['hermes-dag:f9'] = 'runs/counted-hd-f9-reason-20261205T050350Z/'  # the run with the reason passed on


def load():
    """The cells in the order of the squares: the index of a cell is its number on every page."""
    with open(os.path.join(HERE, 'cells.json'), encoding='utf-8') as f:
        raw = json.load(f)
    family = {f: fid for fid, _, faults in FAMILIES for f in faults}
    order = [f for _, _, faults in FAMILIES for f in faults]
    cells, docs = [], documented()
    unknown = set(docs) - {c['cell'] for c in raw}
    if unknown:
        raise ValueError('documented.json names no such cell: %s' % sorted(unknown))
    for i, c in enumerate(raw):
        role = c['role']
        cell = {'r': c['round'], 's': c['system'], 'v': version_name(c['system'], c['version']), 'p': c['platform'], 'f': c['fault'],
                'g': family[c['fault']], 'w': setting(c) or '',
                'x': c['group'] or RES_ID[c['result']],  # what is drawn, filtered and grouped
                'cx': RES_ID[c['result']],                    # what happened
                'c': outcomes(c['outcomes']), 'u': c['runs']}
        if role in ROLE:
            cell['ro'] = role
        if c['promise']:
            PROMISE[c['promise']]
            cell['pr'] = c['promise']
        if c.get('kind'):
            cell['k'] = c['kind']
        if c['note']:
            cell['n'] = c['note']
        if (c['system'], c['fault']) in OWN_NAME:
            cell['fn'] = OWN_NAME[(c['system'], c['fault'])]
        if c['cell'] in NOTE_LINKS:
            cell['nl'] = NOTE_LINKS[c['cell']]
        if c['cell'] in docs:
            cell['d'] = docs[c['cell']]
        if c['later']:
            cell['l'] = {'x': RES_ID[c['later']['result']], 'c': outcomes(c['later']['outcomes']), 'u': c['later']['runs']}
            if 'version' in c['later']:
                cell['l']['v'] = '%s with %s' % (c['later']['version'], c['later']['with'])
        cells.append(((order.index(c['fault']), SYSTEM_NAME[c['system']].lower(), c['round'], i), cell))
    return [cell for _, cell in sorted(cells, key=lambda x: x[0])]


RERUN_PHRASE = 'Being run again; the run made before stays linked'
RERUN_HOW = (' “Being run again”: my side broke the system’s rules in the run made before; the square counts neither as handled '
             'nor as not handled until the new run.')


def runs_phrase(x, oc):
    """The same wording as runsPhrase() in look/squares.js."""
    total = sum(oc.values())
    if x == 'rerun':
        return RERUN_PHRASE
    if list(oc) == [x]:
        return '%s in the one run' % RES_NAME[x] if total == 1 else '%s in %d of %d runs' % (RES_NAME[x], total, total)
    parts = ['%s in %d' % (RES_NAME[k].lower(), v) for k, v in sorted(oc.items(), key=lambda kv: -kv[1])]
    return 'Counted as %s: %s of %d run%s' % (RES_NAME[x].lower(), ', '.join(parts), total, '' if total == 1 else 's')


GROUP_LABEL = {'control': 'Control run. ', 'extra': 'Extra test, not counted. ', 'mine': 'My mistake, not counted. ',
               'later': 'Later trial, not counted. '}


def square(i, c, base):
    label = '%s %s: %s. %s%s.%s' % (
        SYSTEM_NAME[c['s']], c['v'], c.get('fn') or FAULT_NAME[c['f']], GROUP_LABEL.get(c['x'], ''), runs_phrase(c['cx'], c['c']),
        ' Later runs: %s.' % runs_phrase(c['l']['x'], c['l']['c']).lower() if c.get('l') else '')
    return '<a class="sq %s%s" data-i="%d" href="%s" aria-label="%s" title="%s"></a>' % (
        RES_CLS[c['x']], ' lt' if c.get('l') else '', i, esc(base + c['u'][0]), esc(label), esc(label))


def strip(cells, wanted, base):
    """A still strip: each square is a link to its first run, with the full sentence as its name."""
    return '<div class="sq-block sqs">%s</div>' % ''.join(square(i, c, base) for i, c in enumerate(cells) if wanted(c))


def small_strip(cells, wanted, base):
    """The same in small, as a repeat of squares that the page already has: the Tab key passes over them."""
    return strip(cells, wanted, base).replace('sq-block sqs', 'sq-block sqs sm').replace('<a class="sq', '<a tabindex="-1" class="sq')


def waiting(cells):
    """Whether any cell waits for a new run: without one, the pages do not speak of it."""
    return any(c['x'] == 'rerun' for c in cells)


def results(cells):
    """The cells that are results: no controls, no extra tests, none with my mistake, no later trials."""
    return [c for c in cells if c['x'] not in GROUP_LABEL]


def legend(cells):
    """The key of the squares that are on the page."""
    shown = [r for r in RESULTS if any(c['x'] == r[0] for c in cells)]
    return '<p class="sq-block leg">%s</p>' % ''.join('<span><i class="sq-sw %s"></i>%s</span>' % (r[3], r[2]) for r in shown)


def chips(dim, items):
    return ''.join(
        '<button type="button" class="sq-chip" data-dim="%s" data-val="%s" aria-pressed="false" disabled>%s<span class="t">%s</span> '
        '<span class="n">%d</span></button>' % (dim, esc(str(val)), mark, esc(name), n) for val, name, n, mark in items if n)


# What "handled" means, the same words on the front page and on the page of each system.
HANDLED_FIRST = 'the rule of the test was not broken while I watched.'
HANDLED_LAST = ('I may have stopped watching before the system’s own longest timer ran out. So a handled square is no proof that the system '
                'always holds.')
TIMES = {1: 'once', 2: 'twice', 3: 'three times'}


def partly_tested(cells):
    """[(cell, sentence)] of the handled restart tests in which not every run tested the whole rule, from their ledgers."""
    out = []
    for c in cells:
        if c['x'] == 'handled' and restart_halves.oracle.family(c.get('f', 'none')) in ('F7', 'F17'):
            sentence = restart_halves.card_sentence([restart_halves.of_run(os.path.join(REPO, u)) for u in c['u']])
            if sentence:
                out.append((c, sentence))
    return out


def partly_words(n):
    """The exception to "handled"; empty when there is none."""
    if not n:
        return ''
    return 'In %d of the restart tests not every run tested the whole rule; %s which part.' % (
        n, 'its card says' if n == 1 else 'their cards say')


def handled_how(cells):
    """What "handled" means today, with the number of runs behind these squares taken from the cells."""
    n = {}
    for c in cells:
        if c['x'] == 'handled':
            n[len(c['u'])] = n.get(len(c['u']), 0) + 1
    # A number of runs that has no word in TIMES stops the build.
    runs = ' and '.join('%d were run %s' % (n[k], TIMES[k]) for k in sorted(n))
    part = partly_words(len(partly_tested(cells)))
    return '“Handled” means: %s Of these %d tests, %s, with the fault at one moment. %s%s' % (
        HANDLED_FIRST, sum(n.values()), runs, part + ' ' if part else '', HANDLED_LAST)


def js(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')


def block(cells, base):
    """The block of the home page: the markup and the data for look/squares.js."""
    def count(key, value):
        return sum(1 for c in cells if c[key] == value)
    rounds = sorted({c['r'] for c in cells})
    systems = sorted({c['s'] for c in cells}, key=lambda s: SYSTEM_NAME[s].lower())
    groups = []
    for fid, name, _ in FAMILIES:
        if count('g', fid):
            groups.append('<section class="sq-g" aria-labelledby="sq-g-%s"><h3 id="sq-g-%s"><span class="gn">%s</span> <span class="gc">%d</span></h3>'
                          '<div class="sqs">%s</div></section>' % (fid, fid, esc(name), count('g', fid), ''.join(
                              square(i, c, base) for i, c in enumerate(cells) if c['g'] == fid)))
    meta = {'base': base, 'fam': [{'id': f[0], 'name': f[1]} for f in FAMILIES], 'fault': FAULT_NAME, 'sys': {s: SYSTEM_NAME[s] for s in systems},
            'platform': PLATFORM_NAME, 'res': [{'id': r[0], 'name': r[2], 'cls': r[3]} for r in RESULTS], 'promise': PROMISE, 'role': ROLE}
    with open(os.path.join(HERE, 'look', 'squares.html'), encoding='utf-8') as f:
        out = f.read()
    for key, value in {
        'TOTAL': str(len(cells)), 'ROUND_WORDS': ', '.join(['%d from round %d' % (sum(1 for c in cells if c['r'] == r and 'k' not in c), r) for r in rounds] + (
            ['%d from later runs that are not counted' % sum(1 for c in cells if 'k' in c)] if any('k' in c for c in cells) else [])),
        'HANDLED_HOW': esc(handled_how(cells)),
        'N_RESULTS': str(len(results(cells))), 'N_CONTROL': str(count('x', 'control')), 'N_EXTRA': str(count('x', 'extra')),
        'N_MINE': str(count('x', 'mine')), 'N_LATER': str(count('x', 'later')), 'RERUN_HOW': RERUN_HOW if waiting(cells) else '',
        'RES_CHIPS': chips('result', [(r[0], r[2], count('x', r[0]), '<i class="sq-sw %s"></i>' % r[3]) for r in RESULTS]),
        'SYS_CHIPS': chips('system', [(s, SYSTEM_NAME[s], count('s', s), '') for s in systems]),
        'ROUND_CHIPS': chips('round', [(r, 'Round %d' % r, count('r', r), '') for r in rounds]), 'GROUPS': '\n'.join(groups),
    }.items():
        out = out.replace('{{%s}}' % key, value)
    data = '<script type="application/json" id="sq-meta">%s</script>\n<script type="application/json" id="sq-data">%s</script>' % (js(meta), js(cells))
    return out, data
