"""catalog.py: the pieces of the problem pages: figures as SVG, and the small part of Markdown the texts use.

The words are in problems/*.md, problems/*.jsonl and problems/figures.json. Nothing here knows a finding. Standard library only.
"""
import html
import re

e = html.escape

# ---- Figures --------------------------------------------------------------------------------------------------------
# One figure is one or more rows of boxes. It is drawn twice: side by side for a wide screen, one below another for a phone.

COLOR = {'plain': ('#eef5fa', '#8ba6ba'), 'bad': ('#fdf0eb', '#c9593a'), 'dead': ('#fdf0eb', '#c9593a'), 'good': ('#edf6f0', '#42805b')}
INK, SOFT, ARROW = '#232f3e', '#5f6b7a', '#687078'
FONT = '-apple-system,Helvetica,Arial,sans-serif'
BOX_H = 124


def _text(x, y, text, size=17, fill=SOFT, weight=400, anchor='middle', family=''):
    return '<text x="%d" y="%d" font-size="%d" fill="%s" font-weight="%d" text-anchor="%s"%s xml:space="preserve">%s</text>' % (
        x, y, size, fill, weight, anchor, ' font-family="%s"' % family if family else '', e(text))


def _box(x, y, w, box, big):
    title, lines, kind = box
    fill, line = COLOR[kind]
    out = ['<rect x="%d" y="%d" width="%d" height="%d" rx="6" fill="%s" stroke="%s" stroke-width="2"%s/>' % (
        x, y, w, BOX_H, fill, line, ' stroke-dasharray="8 6"' if kind == 'dead' else '')]
    top = y + (40 if len(lines) == 2 else 52)
    out.append(_text(x + w // 2, top, title, 24 if big else 21, INK, 600))
    out += [_text(x + w // 2, top + 32 + 25 * i, line, 20 if big else 17) for i, line in enumerate(lines)]
    return out


def _right(x1, x2, y):
    return '<path d="M%d %d H%d" stroke="%s" stroke-width="2.4"/><path d="M%d %d l-13 -8 v16 z" fill="%s"/>' % (x1, y, x2 - 10, ARROW, x2, y, ARROW)


def _down(x, y1, y2, color=ARROW):
    return '<path d="M%d %d V%d" stroke="%s" stroke-width="2.4"/><path d="M%d %d l-8 -13 h16 z" fill="%s"/>' % (x, y1, y2 - 10, color, x, y2, color)


def _record(x, y, w, record, wide):
    green = COLOR['good'][1]
    h = 104 if wide else 170
    out = ['<path d="M%d %d H%d l32 32 V%d H%d Z" fill="%s" stroke="%s" stroke-width="2"/>' % (x, y, x + w - 32, y + h, x, COLOR['good'][0], green),
           _text(x + 24, y + 40, record['title'], 24 if wide else 21, INK, 600, 'start'), _text(x + 24, y + 74, record['text' if wide else 'phone'], 20 if wide else 17, SOFT, 400, 'start')]
    at = (x + 470, y + 40) if wide else (x + 24, y + 114)
    size = 20 if wide else 17
    out += [_text(at[0], at[1] + (36 if wide else 30) * i, line, size, INK, 400, 'start', 'Menlo,Consolas,monospace') for i, line in enumerate(record['lines'])]
    return out, h


def svg(figure, wide):
    out, y = [], 20
    width = 1200 if wide else 400
    for row in figure['rows']:
        boxes = row['boxes']
        if row['label']:
            out.append(_text(2 if wide else 20, y + 22, row['label'], 24 if wide else 22, INK, 600, 'start'))
            y += 42
        if wide:
            gap = 44
            w = (1196 - gap * (len(boxes) - 1)) // len(boxes)
            for i, box in enumerate(boxes):
                x = 2 + i * (w + gap)
                out += _box(x, y, w, box, True)
                if i:
                    out.append(_right(x - gap, x, y + BOX_H // 2))
            y += BOX_H + 36
        else:
            for i, box in enumerate(boxes):
                if i:
                    out.append(_down(width // 2, y, y + 34))
                    y += 34
                out += _box(20, y, 360, box, False)
                y += BOX_H
            y += 36
    if figure.get('record'):
        green = COLOR['good'][1]
        if wide:
            top = y + 30
            shape, h = _record(2, top, 1196, figure['record'], True)
            x1, x2 = 2 + w // 2, 1198 - w // 2
            out += shape + [_down(x1, y - 36, top, green), _text(x1 + 16, y + 4, 'writes', 19, SOFT, 400, 'start'),
                            '<path d="M%d %d V%d" stroke="%s" stroke-width="2.4"/><path d="M%d %d l-8 13 h16 z" fill="%s"/>' % (
                                x2, top, y - 26, green, x2, y - 36, green), _text(x2 - 16, y + 4, 'reads', 19, SOFT, 400, 'end')]
            y = top + h + 36
        else:
            shape, h = _record(20, y - 6, 360, figure['record'], False)
            out += shape
            y += h + 30
    height = y - 16
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family="%s">'
            '<rect width="100%%" height="100%%" fill="#fff"/>%s</svg>\n' % (width, height, width, height, FONT, ''.join(out))), width, height


def alt(figure):
    rows = []
    for row in figure['rows']:
        steps = ['%s: %s' % (title, ' '.join(lines)) for title, lines, _ in row['boxes']]
        rows.append((row['label'] + '. ' if row['label'] else '') + '. '.join('%d. %s' % (i, s) for i, s in enumerate(steps, 1)) + '.')
    if figure.get('record'):
        rows.append('%s. %s' % (figure['record']['title'], figure['record']['text']))
    return ' '.join(rows)


# ---- Text -----------------------------------------------------------------------------------------------------------

def inline(text):
    """Links, `code` and **bold**. The three are not nested in the texts."""
    out = []
    for part in re.split(r'(`[^`]+`|\[[^\]]+\]\([^)]+\)|\*\*[^*]+\*\*)', text):
        if part.startswith('`'):
            out.append('<code>%s</code>' % e(part[1:-1]))
        elif part.startswith('**'):
            out.append('<strong>%s</strong>' % e(part[2:-2]))
        elif part.startswith('['):
            label, url = re.fullmatch(r'\[([^\]]+)\]\(([^)]+)\)', part).groups()
            out.append('<a href="%s">%s</a>' % (e(url), e(label)))
        else:
            out.append(e(part))
    return ''.join(out)


def text_html(text, blocks):
    """Headings, paragraphs, lists and code. `blocks` gives the HTML for a line in square brackets such as [cases]."""
    out, items, kind = [], [], None

    def close():
        nonlocal items, kind
        if kind:
            out.append('<%s>%s</%s>' % (kind, ''.join('<li>%s</li>' % i for i in items), kind))
        items, kind = [], None

    lines = iter(text.split('\n'))
    for line in lines:
        numbered, dotted = re.match(r'\d+\. (.+)', line), re.match(r'- (.+)', line)
        block = re.fullmatch(r'\[([^\]]+)\]', line)
        if line.startswith('```'):
            body = []
            for line in lines:
                if line.startswith('```'):
                    break
                body.append(line)
            pre = '<pre><code>%s</code></pre>' % e('\n'.join(body))
            if kind == 'ol':
                items[-1] += pre
            else:
                close()
                out.append(pre)
        elif numbered or dotted:
            wanted = 'ol' if numbered else 'ul'
            if kind != wanted:
                close()
                kind = wanted
            items.append(inline((numbered or dotted).group(1)))
        elif line.startswith('## '):
            close()
            out.append('<h2>%s</h2>' % e(line[3:]))
        elif block:
            close()
            out.append(blocks[block.group(1)])
        elif line.strip():
            close()
            out.append('<p>%s</p>' % inline(line))
    close()
    return '\n'.join(out)
