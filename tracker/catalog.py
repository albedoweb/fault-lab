"""catalog.py: the small part of Markdown that the texts of the problem pages use. Standard library only."""
import html
import re

e = html.escape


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
