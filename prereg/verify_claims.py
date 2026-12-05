#!/usr/bin/env python3
"""verify_claims.py: check every quote in claims/*.json against the pinned source and, optionally, the public web.

    python3 prereg/verify_claims.py --out prereg/claims_verification.json [--web]

Source roots come from environment variables, never from the repository:

    SRC_MULTICA      clone of multica-ai/multica at tag v0.11.1 (docs under apps/docs/content/docs/)
    SRC_HERMES_DOCS  folder holding kanban.md, kanban-worker-lanes.md, kanban-tutorial.md as published in
                     NousResearch/hermes-agent at commit 2bd378e... (website/docs/user-guide/features/)
    SRC_OMH          the plugin directory `omh/` of oh-my-hermes 4.0.7 (src/plugin_bundle/omh/ at 41dff0f...)
    SRC_OPENWORKER   clone of andrewyng/openworker at 83dc779b...

A quote counts as found when, after collapsing whitespace, it occurs in the file. A quote with `[...]` is split there and
every piece must occur, in order. For Python sources (OMH) two more levels are tried and recorded in `match_level`:
`joined_literals` (adjacent string literals joined, as the claims file says it did) and `no_quotes` (string quote
characters removed on both sides). `exact` means the first level.

With --web the script also (1) fetches the file at the pinned commit or tag from the public hosting service and compares
its hash with the local copy, and (2) for Multica and Hermes fetches the rendered documentation page and looks for the
quote with all punctuation and markup ignored (`web_loose`). The page can be newer than the pin; a quote missing there
is recorded, not hidden.

Exit status 0 always; the verdicts are in the output file. Standard library only.
"""
import argparse
import datetime
import hashlib
import html.parser
import json
import os
import re
import sys
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PINS = {
    'multica': {'tag': 'v0.11.1', 'commit': 'e1fe10d6694848e35dd1aa00e08cd11d93e545ac', 'repo': 'multica-ai/multica',
                'base': 'apps/docs/content/docs/', 'env': 'SRC_MULTICA', 'site': 'https://multica.ai/docs/'},
    'hermes-kanban': {'version': 'v0.23.0', 'commit': '2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19', 'repo': 'NousResearch/hermes-agent',
                      'base': 'website/docs/user-guide/features/', 'env': 'SRC_HERMES_DOCS',
                      'site': 'https://hermes-agent.nousresearch.com/docs/user-guide/features/'},
    'hermes-dag': {'version': '4.0.7', 'commit': '41dff0f4029fd50f62041b74ce55ad598fde2ee1', 'repo': 'rlaope/oh-my-hermes',
                   'base': 'src/plugin_bundle/omh/', 'env': 'SRC_OMH', 'site': None},
    'openworker': {'commit': '83dc779b6e6f36316b4886a7ba460b687d5ae183', 'repo': 'andrewyng/openworker', 'base': '',
                   'env': 'SRC_OPENWORKER', 'site': None},
}
CLAIM_FILES = {'multica': 'claims/multica.json', 'hermes-kanban': 'claims/hermes-kanban.json',
               'hermes-dag': 'claims/hermes-dag.json', 'openworker': 'claims/openworker.json'}


def ws(s):
    return re.sub(r'\s+', ' ', s).strip()


def loose(s):
    s = s.lower().replace('’', "'")
    return re.sub(r'[^a-z0-9]+', '', s)


def pieces(quote):
    return [p for p in (ws(x) for x in re.split(r'\[\.\.\.\]', quote)) if p]


def variants(text):
    """The source text in the levels tried, as {level: normalised text}."""
    v0 = ws(text)
    joined = re.sub(r'["\']\s*\n\s*[fFrR]?["\']', '', text)
    return {'exact': v0, 'joined_literals': ws(joined), 'no_quotes': ws(text.replace('"', '').replace("'", '')),
            'markup_stripped': ws(re.sub(r'[*`]', '', text))}


def find(quote, text):
    """Return (level, ok). Every piece of the quote must occur in order."""
    vs = variants(text)
    for level, body in vs.items():
        pos, ok = 0, True
        for p in pieces(quote):
            q = p
            if level == 'no_quotes':
                q = p.replace('"', '').replace("'", '')
            elif level == 'markup_stripped':
                q = re.sub(r'[*`]', '', p)
            i = body.find(q, pos)
            if i < 0:
                ok = False
                break
            pos = i + len(q)
        if ok:
            return level, True
    return None, False


def line_of(quote, text, level):
    first = pieces(quote)[0] if pieces(quote) else ''
    if level == 'no_quotes':
        first = first.replace('"', '').replace("'", '')
    elif level == 'markup_stripped':
        first = re.sub(r'[*`]', '', first)
    key = first[:30]
    lines = text.split('\n')
    for i in range(len(lines)):
        win = '\n'.join(lines[i:i + 4])
        if level == 'joined_literals':
            win = re.sub(r'["\']\s*\n\s*[fFrR]?["\']', '', win)
        elif level == 'no_quotes':
            win = win.replace('"', '').replace("'", '')
        elif level == 'markup_stripped':
            win = re.sub(r'[*`]', '', win)
        if key in ws(win) and ws(first[:10]) in ws(lines[i] if level not in ('no_quotes', 'markup_stripped') else re.sub(r'[*`]', '', lines[i]).replace('"', '') if level == 'markup_stripped' else lines[i].replace('"', '').replace("'", '')):
            return i + 1
    return None


class Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'fault-lab-claims-check'})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()


def quotes_of(entry):
    """[(role, quote, file)] for one claim entry; `also` may be a list/dict of quotes or free text (then only the
    double-quoted passages of at least 20 characters are taken)."""
    out = []
    q = entry.get('quote')
    if q and q != 'NO-CLAIM':
        out.append(('main', q, entry.get('file')))
    also = entry.get('also')
    if isinstance(also, dict):
        also = [also]
    if isinstance(also, list):
        for a in also:
            if a.get('quote'):
                out.append(('also', a['quote'], a.get('file') or entry.get('file')))
    elif isinstance(also, str):
        for m in re.finditer(r'"([^"]{20,})"', also):
            out.append(('also_text', m.group(1), None))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--web', action='store_true')
    ap.add_argument('--fill-claims', action='store_true',
                    help='write url / site_url / retrieved into claims/*.json where they are empty (needs --web)')
    a = ap.parse_args()
    today = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')
    result = {'retrieved_utc_date': today, 'systems': {}}
    with open(os.path.join(REPO, 'prereg', 'claims_support.json')) as f:
        support = json.load(f)
    for system, cf in CLAIM_FILES.items():
        pin = PINS[system]
        root = os.environ.get(pin['env'])
        if not root:
            sys.exit('set %s' % pin['env'])
        with open(os.path.join(REPO, cf)) as f:
            claims = json.load(f)
        items = {}
        for cid, entry in claims.items():
            if cid.startswith('_'):
                continue
            rec = {'fault': entry.get('fault') or re.search(r'f(\d+)', cid).group(0).upper(),
                   'no_claim': entry.get('quote') == 'NO-CLAIM', 'note': entry.get('note') or entry.get('suggest'),
                   'items': []}
            for role, quote, file in quotes_of(entry) + [('support', x['quote'], x['file']) for x in support.get(cid, [])]:
                it = {'role': role, 'file': file, 'quote': quote}
                files = [file] if file else []
                if system == 'hermes-kanban' and file:
                    local = os.path.join(root, os.path.basename(file))
                elif file:
                    local = os.path.join(root, file)
                else:
                    local = None
                    # free-text `also`: search the whole claim's main file(s), then every doc of the system
                    local = None
                text = None
                if local and os.path.exists(local):
                    with open(local, encoding='utf-8') as f:
                        text = f.read()
                    it['sha256'] = hashlib.sha256(text.encode()).hexdigest()
                if text is None and role == 'also_text':
                    # look in every file of the system's source root that the claim set uses
                    for fn in sorted(os.listdir(root)):
                        p = os.path.join(root, fn)
                        if os.path.isfile(p) and fn.endswith('.md'):
                            with open(p, encoding='utf-8') as f:
                                t = f.read()
                            if find(quote, t)[1]:
                                text, it['file'] = t, 'website/docs/user-guide/features/' + fn
                                it['sha256'] = hashlib.sha256(t.encode()).hexdigest()
                                break
                if text is None:
                    it['pin'] = 'NOT FOUND'
                    it['why'] = 'source file not found' if file else 'quote not located in any source file'
                else:
                    level, ok = find(quote, text)
                    it['pin'] = 'VERIFIED' if ok else 'NOT FOUND'
                    if ok:
                        it['match_level'] = level
                        it['line'] = line_of(quote, text, level)
                    else:
                        it['why'] = 'quote text not in the file at the pin'
                if it['file']:
                    rel = (it['file'] if system != 'multica' else it['file'])
                    full = (pin['base'] + os.path.basename(rel)) if system in ('multica', 'hermes-kanban') else \
                        (pin['base'] + rel if system == 'hermes-dag' else rel)
                    if system == 'hermes-kanban':
                        full = pin['base'] + os.path.basename(rel)
                    ref = pin.get('tag') or pin['commit']
                    it['pin_url'] = 'https://github.com/%s/blob/%s/%s' % (pin['repo'], ref, full)
                    it['_raw'] = 'https://raw.githubusercontent.com/%s/%s/%s' % (pin['repo'], ref, full)
                    it['_stem'] = os.path.splitext(os.path.basename(rel))[0]
                rec['items'].append(it)
            items[cid] = rec
        result['systems'][system] = {'pin': {k: v for k, v in pin.items() if k != 'env'}, 'claims': items}

    if a.web:
        cache = {}

        def get(url):
            if url not in cache:
                try:
                    cache[url] = fetch(url)
                except Exception as e:  # recorded, not hidden
                    cache[url] = e
            return cache[url]

        for system, s in result['systems'].items():
            pin = PINS[system]
            for cid, rec in s['claims'].items():
                for it in rec['items']:
                    raw = it.pop('_raw', None)
                    stem = it.pop('_stem', None)
                    if raw and it.get('sha256'):
                        b = get(raw)
                        if isinstance(b, Exception):
                            it['pin_url_check'] = 'fetch failed: %s' % type(b).__name__
                        else:
                            it['pin_url_check'] = 'same file' if hashlib.sha256(b).hexdigest() == it['sha256'] else \
                                'differs from local copy'
                        it['pin_url_retrieved'] = today
                    if pin['site'] and stem and it.get('file'):
                        site = pin['site'] + stem
                        b = get(site)
                        it['site_url'] = site
                        it['site_retrieved'] = today
                        if isinstance(b, Exception):
                            it['site'] = 'fetch failed: %s' % (getattr(b, 'code', None) or type(b).__name__)
                        else:
                            p = Text()
                            p.feed(b.decode('utf-8', 'replace'))
                            body = loose(' '.join(p.out))
                            ok = all(loose(x) in body for x in pieces(it['quote']))
                            it['site'] = 'web_loose match' if ok else 'quote not on the live page'
                    if raw:
                        main_raw = raw.replace('/' + (pin.get('tag') or pin['commit']) + '/', '/main/')
                        b = get(main_raw)
                        if isinstance(b, Exception):
                            it['main_now'] = 'fetch failed: %s' % type(b).__name__
                        else:
                            ok = find(it['quote'], b.decode('utf-8', 'replace'))[1]
                            it['main_now'] = 'quote still present on main' if ok else 'quote not on main now'
                        it['main_retrieved'] = today
    else:
        for s in result['systems'].values():
            for rec in s['claims'].values():
                for it in rec['items']:
                    it.pop('_raw', None)
                    it.pop('_stem', None)
    if a.fill_claims and a.web:
        for system, cf in CLAIM_FILES.items():
            path = os.path.join(REPO, cf)
            with open(path) as f:
                claims = json.load(f)
            for cid, rec in result['systems'][system]['claims'].items():
                entry = claims[cid]
                mains = [i for i in rec['items'] if i['role'] == 'main'] or rec['items'][:1]
                if mains:
                    entry.setdefault('url', mains[0].get('pin_url'))
                    if not entry.get('url'):
                        entry['url'] = mains[0].get('pin_url')
                    if mains[0].get('site_url'):
                        entry.setdefault('site_url', mains[0]['site_url'])
                if entry.get('retrieved') is None:
                    entry['retrieved'] = result['retrieved_utc_date']
                if isinstance(entry.get('also'), dict) and entry['also'].get('retrieved') is None:
                    entry['also']['retrieved'] = result['retrieved_utc_date']
            with open(path, 'w') as f:
                json.dump(claims, f, indent=1, ensure_ascii=False)
                f.write('\n')
    with open(a.out, 'w') as f:
        json.dump(result, f, indent=1, ensure_ascii=False)
        f.write('\n')
    for system, s in result['systems'].items():
        c = {'VERIFIED': 0, 'NOT FOUND': 0}
        for rec in s['claims'].values():
            for it in rec['items']:
                c[it['pin']] += 1
        print(system, c)


if __name__ == '__main__':
    main()
