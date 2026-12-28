"""look.py: the frame of every page: head, menu, footer, styles, and the marks of the statuses.

MARK is the one switch of the look: 'vermilion' or 'tape' (black and yellow). It only sets a class on <html>; the rules are in look/site.css.
The styles, the script and the fonts are files of the site, under look/. Their address holds a hash of the content, so a reader never
gets an old style with a new page.
"""
import hashlib
import html
import os
import re

import build
import drawings
import squares

HERE = os.path.dirname(os.path.abspath(__file__))
MARK = 'vermilion'
SITE_NAME = 'Faults in AI agents'
REQUEST = build.GITHUB + '/issues/new?template=request-a-test.yml'
FONTS = [('Barlow', 300, 'barlow-300.woff2'), ('Barlow', 400, 'barlow-400.woff2'), ('Barlow', 600, 'barlow-600.woff2'),
         ('IBM Plex Mono', 400, 'IBMPlexMono-Regular-Latin1.woff2')]
LICENCES = ['OFL-Barlow.txt', 'OFL-IBM-Plex-Mono.txt']
STYLES = {'home.css': ['squares.css', 'base.css', 'site.css', 'home.css', 'harnesses.css', 'extra.css'],
          'page.css': ['squares.css', 'base.css', 'site.css', 'problem.css', 'pages.css', 'extra.css']}
SCRIPTS = ['squares.js', 'menu.js']  # both only on the home page
ICON = 'mark.svg'  # the mark: before the site name and in the browser tab
MENU = [('tests', 'Tests'), ('types', 'Types of failure'), ('systems', 'Systems'), ('harnesses', 'Harnesses')]  # the blocks of the home page
BLOCK_OF = {'problems': 'types', 'systems': 'systems'}  # the block a page belongs to, by its folder
e = html.escape


def read(name):
    with open(os.path.join(HERE, 'look', name), encoding='utf-8') as f:
        return f.read()


def files():
    """The files of site/look/ with their text; the fonts and their licences are copied by build.py."""
    faces = '\n'.join('@font-face{font-family:"%s";font-style:normal;font-weight:%d;font-display:swap;src:url(fonts/%s) format("woff2")}' % f
                      for f in FONTS)
    out = {name: faces + '\n' + '\n'.join(read(part).strip() for part in parts) + '\n' for name, parts in STYLES.items()}
    out.update((name, read(name)) for name in SCRIPTS + [ICON])
    return out


def address(name):
    return 'look/%s?v=%s' % (name, hashlib.sha256(files()[name].encode()).hexdigest()[:10])


def up(path):
    """The way from the page at `path` ('' for the home page, 'systems/multica/' for a deeper one) to the root of the site."""
    return '../' * path.count('/')


def status(name, text=None):
    return '<span class="st %s"><i class="mk" aria-hidden="true"></i>%s</span>' % (build.CLASS[name], e(text or name))


def menu(path):
    """The fixed menu. Under 860 px the name and the request button are a row of their own that scrolls away, and the links stay."""
    root, here = up(path), BLOCK_OF.get(path.split('/')[0])
    items = ''.join('<li><a class="btn" href="%s#%s" data-b="%s"%s>%s</a></li>' % (
        root, block, block, ' aria-current="true"' if block == here else '', name) for block, name in MENU)
    mark = read(ICON).strip().replace('<svg ', '<svg class="mark" width="18" height="18" aria-hidden="true" ', 1)
    home = '<a class="home" href="%s">%s%s</a>' % (root or '#top', mark, SITE_NAME)
    button = '<a class="btn act" href="%s">Request a test</a>' % e(REQUEST)
    return ('<div class="mhead wrap">%s%s</div>\n<div class="mbar"><div class="wrap"><nav class="menu" aria-label="Site">%s<ul>%s</ul>%s</nav></div></div>' % (
        home, button, home, items, button))


def page(path, title, description, body, styles='page.css', scripts='', image=None, noindex=False):
    """One whole page. `body` is everything between the menu and the visit counter."""
    url = build.URL + path
    full = title if not path else '%s · %s' % (title, SITE_NAME)
    out = ['<!DOCTYPE html>', '<html lang="en"%s>' % (' class="mark-tape"' if MARK == 'tape' else ''), '<head>', '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           '<title>%s</title>' % e(full), '<meta name="description" content="%s">' % e(description),
           '<link rel="canonical" href="%s">' % url, '<meta property="og:type" content="%s">' % ('article' if image else 'website'),
           '<meta property="og:site_name" content="Albedo Lab">', '<meta property="og:url" content="%s">' % url,
           '<meta property="og:title" content="%s">' % e(full), '<meta property="og:description" content="%s">' % e(description)]
    if noindex:
        out.append('<meta name="robots" content="noindex">')
    if image:
        out += ['<meta property="og:image" content="%s">' % (url + image), '<meta property="og:image:width" content="1200">',
                '<meta property="og:image:height" content="630">', '<meta property="og:image:alt" content="%s">' % e(title)]
    out += ['<meta name="twitter:card" content="%s">' % ('summary_large_image' if image else 'summary'), '<link rel="icon" type="image/svg+xml" href="%s">' % (up(path) + address(ICON)),
            '<link rel="stylesheet" href="%s">' % (up(path) + address(styles)), '</head>',
            '<body%s>' % (' class="home"' if styles == 'home.css' else ' class="problem%s"' % ('' if image else ' page'))]
    if MARK == 'tape':
        out.append('<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>%s</defs></svg>' % drawings.TAPE)
    out += [menu(path), body, scripts + build.COUNTER, '</body>', '</html>']
    text = '\n'.join(out) + '\n'
    if re.search(r'\[text:|\[\[|\{\{|class="todo"', text):
        raise ValueError('%s: a placeholder is left on the page' % (path or 'home'))
    return text


def crumb(path, block, *parts):
    """The line above the heading: the block of the home page the page belongs to, then where you are."""
    return '<p class="crumb">%s</p>' % ' · '.join(['<a href="%s#%s">%s</a>' % (up(path), block, dict(MENU)[block])] + list(parts))


def footer(path):
    return ('<footer class="wrap pfoot"><div class="text">\n'
            '<p>Most tests use a scripted worker in place of the model, on one Mac. A few runs show that something happens; they are not a rate. '
            'The test tool and the runs behind this page are in <a href="%s">fault-lab</a>.</p>\n'
            '<p><a href="%s">All tests, types of failure and systems</a></p>\n</div></footer>' % (build.GITHUB, up(path)))


def squares_block(cells):
    markup, data = squares.block(cells, build.FILES)
    return markup, data + '\n' + ''.join('<script src="%s"></script>\n' % address(name) for name in SCRIPTS)
