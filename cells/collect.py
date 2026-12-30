#!/usr/bin/env python3
"""collect.py SOURCE_FOLDER NAME: copy one finished test of a cell into cells/NAME, byte for byte.

SOURCE_FOLDER is the test's own git repository. Copied, and only files that git tracks there: the plan, the outside
review, the result, the judge and sentence code, the diffs of the changed copies and the counted records
(records/, or the newest records-N/ with PLAN-N.md, REVIEW-N.md and RESULT-N.md). Untracked files are never opened, and
nothing from a folder with "smoke" in its name is read.
A test with records-counted/ is a counted repeat beside older trials: PLAN.md, PLAN-COUNTED.md, REVIEW.md,
RESULT-COUNTED.md and records-counted/ are copied; the older records, RESULT.md and *first-try* diffs are not. README.md in cells/NAME is written by a person and is kept.

Before anything is written, two checks. Clock: a time that is not UTC, or a time in a text with no word on its zone.
Anonymity: prereg/check_clean.py over the copy. A finding stops the whole copy and is listed; no file is ever edited.
After a decision by the owner of the repository:
    --leave-out PATTERN     do not publish these files (they are named in cells/NAME/LEFT-OUT.txt)
    --accept-clock PATTERN  publish these files as they are, although the clock check lists them
    --cut FILES WORDS WHY   (FILES may be a pattern) in the published copy only, put "[cut before publishing: WHY]" in place of WORDS; every cut
                            is written into cells/NAME/CUTS.txt (file, line, reason, not the words). The test's own
                            files are not changed. A later copy of the same test must give every cut and every left-out
                            file again, or it stops.
    --dest FOLDER           write somewhere else (to try a copy)
Words that the anonymity check must also find: environment variable CHECK_CLEAN_WORDS. Standard library only.
"""
import argparse
import collections
import datetime as D
import fnmatch
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
STAMP = re.compile(r'(20\d\d-\d\d-\d\d[ T]\d\d:\d\d:\d\d)(?:[.,]\d+)?(Z|[+-]\d\d(?::?\d\d)?)?'
                   r'|((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) [ \d]\d '
                   r'\d\d:\d\d:\d\d \d{4})')
EPOCH = re.compile(r'(?<![\d.])(1[78]\d{8}(?:\.\d+)?)(?!\d)')
ZONE = re.compile(r'(?<![\w.-])[+-](?:0[1-9]|1[0-4]):?00\b|\b[A-Z][SD]T\b|\b(?:Africa|America|Asia|Atlantic|Australia|Europe|Indian|Pacific)/[A-Z]')
BARE = re.compile(r'(?<![\d:.T])(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?(?![\d:Z]| ?UTC)')


def git(folder, *a):
    return subprocess.run(['git', '-C', folder] + list(a), capture_output=True, text=True, check=True).stdout


def choose(source):
    """(relative paths to copy, the records folder) from the tracked files of the test."""
    tracked = [p for p in git(source, 'ls-files', '-z').split('\0') if p]
    tracked = [p for p in tracked if not any('smoke' in part.lower() for part in p.split('/')[:-1])]
    numbers = [int(m.group(1)) for p in tracked for m in [re.match(r'records-(\d+)/', p)] if m]
    suffix = '-%d' % max(numbers) if numbers else ''
    records = 'records' + suffix
    need = ['PLAN%s.md' % suffix, 'REVIEW%s.md' % suffix, 'RESULT%s.md' % suffix]
    if any(p.startswith('records-counted/') for p in tracked):
        records = 'records-counted'
        need = ['PLAN-COUNTED.md', 'REVIEW.md', 'RESULT-COUNTED.md', 'PLAN.md']
    need.append('judge.py')
    missing = [n for n in need if n not in tracked]
    if missing:
        sys.exit('STOP: not tracked in the test: %s' % ', '.join(missing))
    code = ['judge.py'] + (['sentence.py'] if 'sentence.py' in tracked else [])
    for name in code:  # and what they import from the same folder
        with open(os.path.join(source, name), encoding='utf-8') as f:
            for mod in re.findall(r'^\s*(?:import|from) (\w+)', f.read(), re.M):
                if mod + '.py' in tracked and mod + '.py' not in code:
                    code.append(mod + '.py')
    test = 'test_judge.py'
    if test in tracked:  # published when it runs without the bench: its imports are copied and it asks nothing of my queue
        with open(os.path.join(source, test), encoding='utf-8') as f:
            text = f.read()
        local = {m + '.py' for m in re.findall(r'^\s*(?:import|from) (\w+)', text, re.M)
                 if os.path.isfile(os.path.join(source, m + '.py'))}
        if local <= set(code) and '.set_aside(' not in text:
            code.append(test)
    diffs = [p for p in tracked if p.endswith('.diff') and p.split('/')[0].startswith(('damaged', 'repaired'))
             and 'first-try' not in p]
    runs = [p for p in tracked if p.startswith(records + '/')]
    if not diffs or not runs:
        sys.exit('STOP: no diff of a broken copy, or no records')
    return [p for p in need if p != 'judge.py'] + code + diffs + runs, records


def clock(source, paths, records):
    """{file pattern: [count, first example]} of times that are not UTC. A record's time with no zone is compared with
    the Unix times of the same run."""
    found = collections.defaultdict(lambda: [0, ''])
    texts = {}
    for p in paths:
        with open(os.path.join(source, p), 'rb') as f:
            texts[p] = f.read().decode('utf-8', 'replace')
    span = {}
    for p, t in texts.items():
        if p.startswith(records + '/') and p.count('/') > 1:
            span.setdefault(p.split('/')[1], []).extend(float(x) for x in EPOCH.findall(t))
    for p, t in texts.items():
        run = p.split('/')[1] if p.startswith(records + '/') and p.count('/') > 1 else None
        key = re.sub(r'^(%s)/[^/]+/' % records, r'\1/*/', p)

        def hit(what):
            found[key][0] += 1
            found[key][1] = found[key][1] or what

        for m in ZONE.finditer(t):
            if not p.endswith(('.py', '.diff')):
                hit(m.group(0))
        for m in STAMP.finditer(t):
            stamp, zone, ps = m.groups()
            if zone:
                if zone not in ('Z', '+00', '+00:00', '+0000'):
                    hit(m.group(0))
                continue
            when = D.datetime.strptime(ps, '%a %b %d %H:%M:%S %Y') if ps else D.datetime.fromisoformat(stamp)
            seconds = when.replace(tzinfo=D.timezone.utc).timestamp()
            if not run or not span.get(run):
                hit(m.group(0))
            elif not min(span[run]) - 3600 < seconds < max(span[run]) + 3600:
                hit(m.group(0) + ' (not UTC: the run\'s Unix times say otherwise)')
        if p.endswith('.md'):
            for n, line in enumerate(t.split('\n'), 1):
                for m in BARE.finditer(STAMP.sub('', line)):
                    hit('line %d: %s, no zone' % (n, m.group(0)))
    return found


def anonymity(folder):
    spec = importlib.util.spec_from_file_location('check_clean', os.path.join(HERE, '..', 'prereg', 'check_clean.py'))
    mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    subprocess.run(['git', 'init', '-q', folder], check=True)
    mod.REPO = folder
    bad = mod.main([])
    shutil.rmtree(os.path.join(folder, '.git'))
    return bad


def cut(stage, paths, cuts):
    """Apply each (file pattern, words, why) to the staged copy; the lines of CUTS.txt."""
    lines = []
    for pattern, words, why in cuts:
        old, found = words.encode('utf-8'), 0
        for name in (p for p in paths if fnmatch.fnmatch(p, pattern)):
            with open(os.path.join(stage, name), 'rb') as f:
                data = f.read()
            if not old or old not in data:
                continue
            at = [data[:m.start()].count(b'\n') + 1 for m in re.finditer(re.escape(old), data)]
            with open(os.path.join(stage, name), 'wb') as f:
                f.write(data.replace(old, ('[cut before publishing: %s]' % why).encode('utf-8')))
            lines += ['%s line %d: %s' % (name, n, why) for n in at]
            found += len(at)
        if not found:
            sys.exit('STOP: --cut: the words are in no copied file that matches %s' % pattern)
    return lines


def forgotten(dest, cuts, left):
    """What an earlier copy cut or left out and this call would publish."""
    def before(name, pattern):
        path = os.path.join(dest, name)
        if not os.path.isfile(path):
            return []
        with open(path, encoding='utf-8') as f:
            return re.findall(pattern, f.read(), re.M)
    out = ['CUTS.txt: ' + p for p in before('CUTS.txt', r'^(.+) line \d+: ') if not any(fnmatch.fnmatch(p, c[0]) for c in cuts)]
    out += ['LEFT-OUT.txt: ' + p for p in before('LEFT-OUT.txt', r'^([^:\n]+/[^:\n]+)$') if p not in left]
    return sorted(set(out))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('source')
    ap.add_argument('name')
    ap.add_argument('--leave-out', action='append', default=[])
    ap.add_argument('--accept-clock', action='append', default=[])
    ap.add_argument('--cut', action='append', default=[], nargs=3, metavar=('FILE', 'WORDS', 'WHY'))
    ap.add_argument('--dest')
    a = ap.parse_args(argv)
    if not re.fullmatch(r'[a-z0-9][a-z0-9.-]*', a.name):
        sys.exit('STOP: NAME is lower case letters, digits, dots and dashes')
    source = os.path.abspath(a.source)
    if os.path.realpath(git(source, 'rev-parse', '--show-toplevel').strip()) != os.path.realpath(source):
        sys.exit('STOP: SOURCE_FOLDER must be the test\'s own git repository')
    paths, records = choose(source)
    left = sorted(p for p in paths if any(fnmatch.fnmatch(p, x) for x in a.leave_out))
    paths = [p for p in paths if p not in left]
    changed = git(source, 'status', '--porcelain', '--', *paths)
    if changed:
        sys.exit('STOP: differs from the test\'s last commit:\n' + changed)

    listed = {k: v for k, v in clock(source, paths, records).items()
              if not any(fnmatch.fnmatch(k, x) for x in a.accept_clock)}
    for k, (n, first) in sorted(listed.items()):
        print('CLOCK %s: %d, first: %s' % (k, n, first))
    dest = os.path.abspath(a.dest or os.path.join(HERE, a.name))
    lost = forgotten(dest, a.cut, left)
    if lost:
        sys.exit('STOP: cut or left out before and not asked for now:\n' + '\n'.join(lost))
    with tempfile.TemporaryDirectory() as tmp:
        stage = os.path.join(tmp, a.name)
        for p in paths:
            os.makedirs(os.path.dirname(os.path.join(stage, p)), exist_ok=True)
            shutil.copyfile(os.path.join(source, p), os.path.join(stage, p))
        cuts = cut(stage, paths, a.cut)
        dirty = anonymity(stage)
        if listed or dirty:
            print('STOP: nothing written for %s' % a.name)
            return 1
        readme = os.path.join(dest, 'README.md')
        if os.path.isfile(readme):
            shutil.copyfile(readme, os.path.join(stage, 'README.md'))
        if left:
            with open(os.path.join(stage, 'LEFT-OUT.txt'), 'w') as f:
                f.write('Files of this test that are not published here:\n' + ''.join(p + '\n' for p in left))
        if cuts:
            with open(os.path.join(stage, 'CUTS.txt'), 'w', encoding='utf-8') as f:
                f.write('Words replaced in the published copy of this test:\n' + ''.join(x + '\n' for x in cuts))
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        shutil.copytree(stage, dest)
    size = sum(os.path.getsize(os.path.join(dest, p)) for p in paths)
    print('copied %d files, %.1f MB, into cells/%s (%d left out, %d cut)' % (len(paths), size / 1e6, a.name, len(left), len(cuts)))
    if not os.path.isfile(os.path.join(dest, 'README.md')):
        print('NEXT: write cells/%s/README.md and add the row to cells/README.md (tests/test_cells_folder.py)' % a.name)
    with open(os.path.join(HERE, '..', 'tests', 'cell_records.py'), encoding='utf-8') as f:
        if "'cells/%s/judge.py'" % a.name not in f.read():
            print('NEXT: the tests FAIL until tests/cell_records.py has a good and a bad made-up run for cells/%s/judge.py '
                  '(GOOD_AND_BAD)' % a.name)
    return 0


if __name__ == '__main__':
    sys.exit(main())
