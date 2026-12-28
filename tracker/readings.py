#!/usr/bin/env python3
"""A public sentence must have been read against the raw records, and read again when it or the runs change.

readings.json holds two lists. `texts`: each text about a result (a finding, a problem page, the answers of the coding harnesses), with the
fingerprint of the words that were read and who read them; the reader is never the writer. `folders`: each folder of later runs, with the
number of folders with files in it, who looked at it and which texts it bears on. So a changed sentence and a new run both make `problems()` speak
until somebody has read. What this cannot see: whether the reading was good.

    readings.py                                   list what is missing; exit 1 if anything is
    readings.py --read NAME TEXT [TEXT ...]       NAME has read these texts as they stand now ("all" for every one)
    readings.py --looked NAME FOLDER [TEXT ...]   NAME has looked at this folder; it bears on these texts (none: on no text)"""
import glob
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
FILE = os.path.join(HERE, 'readings.json')


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def texts():
    """name -> the words that a reader has to check."""
    out = {}
    with open(os.path.join(HERE, 'findings.jsonl'), encoding='utf-8') as f:
        for r in map(json.loads, f):
            out['finding ' + r['id']] = '\n'.join(str(r.get(k)) for k in ('what', 'note', 'case_note', 'promise', 'promise_quote', 'fix_releases'))
    for path in glob.glob(os.path.join(HERE, 'problems', '*.md')):
        with open(path, encoding='utf-8') as f:
            out['page ' + os.path.basename(path)[:-3]] = f.read()
    with open(os.path.join(HERE, 'harnesses.json'), encoding='utf-8') as f:
        out['coding harnesses'] = f.read()
    return out


def folders():
    """The folders of later runs -> how many folders with files are in them (Git keeps no empty ones)."""
    found = glob.glob(os.path.join(REPO, 'trials', '20*', '*', '')) + glob.glob(os.path.join(REPO, 'rechecks', '20*', ''))
    return {os.path.relpath(d, REPO): sum(bool(files) for _, _, files in os.walk(d)) for d in found}


def problems(now, runs, read):
    bad = []
    for name, text in sorted(now.items()):
        r = read['texts'].get(name)
        if not r:
            bad.append('%s: read by nobody' % name)
        elif r['sha'] != sha(text):
            bad.append('%s: changed since %s read it' % (name, r['by']))
    bad += ['%s: a reading of a text that is not there' % n for n in read['texts'] if n not in now]
    for d, n in sorted(runs.items()):
        r = read['folders'].get(d)
        if not r:
            bad.append('%s: new runs; look which texts they bear on' % d)
        elif r['folders'] != n:
            bad.append('%s: %d folders in it, %d when %s looked' % (d, n, r['folders'], r['by']))
        else:
            bad += ['%s: bears on "%s", which is not there' % (d, t) for t in r['texts'] if t not in now]
    return bad


def load():
    if not os.path.exists(FILE):
        return {'texts': {}, 'folders': {}}
    with open(FILE, encoding='utf-8') as f:
        return json.load(f)


def main(args):
    now, runs, read = texts(), folders(), load()
    if args[:1] in (['--read'], ['--looked']):
        who, rest = args[1], args[2:]
        if args[0] == '--read':
            read['texts'] = {n: r for n, r in read['texts'].items() if n in now}
            for name in (now if rest == ['all'] else rest):
                read['texts'][name] = {'sha': sha(now[name]), 'by': who}
        else:
            for t in rest[1:]:
                now[t]
            read['folders'][rest[0]] = {'folders': runs[rest[0]], 'by': who, 'texts': rest[1:]}
        with open(FILE, 'w', encoding='utf-8') as f:
            json.dump(read, f, indent=1, sort_keys=True, ensure_ascii=False)
            f.write('\n')
    bad = problems(now, runs, read)
    print('\n'.join(bad) or 'OK: %d texts read, %d folders of later runs looked at' % (len(now), len(runs)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
