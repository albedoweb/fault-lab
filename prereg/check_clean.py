#!/usr/bin/env python3
"""check_clean.py: fail if a file of this repository carries something that must not be published.

    python3 prereg/check_clean.py            # scan every tracked file and every untracked file git does not ignore
    python3 prereg/check_clean.py --staged   # scan the staged blobs instead (for a pre-commit hook)

What it looks for (one finding per file, line and rule):

  home_path    an absolute path into a user's home directory (/Users/<name>, /home/<name>, C:\\Users\\<name>)
  host_name    the name of the machine the check runs on (read at run time, never written into this file)
  user_name    the account name of the person who runs the check, and the words listed in the environment variable
               CHECK_CLEAN_WORDS (comma separated; the owner's own name and other private words go there, not here)
  secret       a private key block, a well-known token shape, or a long value assigned to a name that says it is a
               secret (token, password, secret, api key)
  email        an e-mail address other than a no-reply or reserved test address
  ip_address   an IPv4 address that is not loopback, unspecified, link-local, documentation or private-range 10/8
  banned_word  words that must never appear in the published material (see BANNED)

An allow-list line can carry the marker `check-clean: ignore` in the same line (used for the patterns in this file's
tests and docs). Exit status 1 when something is found, 0 otherwise. Standard library only.
"""
import getpass
import os
import re
import socket
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Words that must not appear anywhere. Built from fragments so that this file does not match itself.
BANNED = [re.compile('pango' + 'loop', re.I), re.compile('pango' + 'lin', re.I)]

HOME_PATH = re.compile(r'(?<![\w.$}-])(?:/Users/|/home/|[A-Za-z]:\\Users\\)([A-Za-z0-9._-]+)')
ALLOWED_HOME_NAMES = {'user', 'you', 'name', 'username', 'example', 'runner', '$USER', '<user>'}

SECRET_BLOCK = re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----')
SECRET_SHAPES = [
    re.compile(r'\bsk-[A-Za-z0-9_-]{20,}'),
    re.compile(r'\bgh[pousr]_[A-Za-z0-9]{30,}'),
    re.compile(r'\bgithub_pat_[A-Za-z0-9_]{30,}'),
    re.compile(r'\bAKIA[0-9A-Z]{16}\b'),
    re.compile(r'\bxox[abprs]-[A-Za-z0-9-]{10,}'),
    re.compile(r'\bAIza[0-9A-Za-z_-]{35}\b'),
    re.compile(r'\beyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{10,}'),
]
SECRET_ASSIGN = re.compile(
    r'(?i)\b(?:api[_-]?key|secret|token|passw(?:or)?d|credential)[A-Za-z0-9_]*["\']?\s*[:=]\s*["\']([A-Za-z0-9+/_=.-]{20,})["\']')
# the visit counter of the findings site: this value stands in every page, it can only send visits and reads nothing
PUBLIC_VALUES = {'2ecfa71a07834885a9cabd324f9191d5'}
# values that are plainly placeholders or derived from the environment
PLACEHOLDER = re.compile(r'(?i)(fake|dummy|example|placeholder|xxxx|changeme|\$\{|<[a-z_ -]+>|canary)')

EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
EMAIL_OK = re.compile(r'(?i)(noreply|no-reply|@example\.(com|org|net|invalid)|\.invalid$|@localhost)')

IPV4 = re.compile(r'(?<![\d.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\d.])')

# only in these records, explained in their README: addresses inside Docker's own bridge network, and a version of Java
KNOWN_ADDRESSES = {'pairs/payment-twice-conductor/': re.compile(r'172\.18\.0\.\d{1,3}|25\.0\.5\.1')}

IGNORE = 'check-clean: ignore'
TEXT_SKIP_SUFFIX = ('.png', '.jpg', '.gif', '.ico', '.pyc', '.sqlite', '.db', '.zip', '.gz')


def own_names():
    names = set()
    try:
        names.add(getpass.getuser())
    except Exception:
        pass
    for w in os.environ.get('CHECK_CLEAN_WORDS', '').split(','):
        if w.strip():
            names.add(w.strip())
    names = {n for n in names if len(n) >= 3 and n.lower() not in ('root', 'user', 'runner')}
    hosts = set()
    for h in (socket.gethostname(),):
        if h:
            hosts.add(h)
            hosts.add(h.split('.')[0])
    hosts = {h for h in hosts if len(h) >= 4 and h.lower() not in ('localhost',)}
    return names, hosts


def ip_ok(a, b, c, d):
    o = [int(a), int(b), int(c), int(d)]
    if any(x > 255 for x in o):
        return True  # not an address (version string and the like)
    if o[0] in (0, 127, 10) or (o[0] == 169 and o[1] == 254) or (o[0] == 192 and o[1] == 0 and o[2] == 2) \
            or (o[0] == 198 and o[1] == 51 and o[2] == 100) or (o[0] == 203 and o[1] == 0 and o[2] == 113):
        return True
    return False


def scan_text(path, text, names, hosts):
    """Yield (line number, rule, excerpt) for one file's text."""
    for n, line in enumerate(text.split('\n'), 1):
        if IGNORE in line:
            continue
        for m in HOME_PATH.finditer(line):
            if m.group(1) not in ALLOWED_HOME_NAMES:
                yield n, 'home_path', m.group(0)
        for h in hosts:
            if re.search(r'(?<![A-Za-z0-9])' + re.escape(h) + r'(?![A-Za-z0-9])', line, re.I):
                yield n, 'host_name', '(host name)'
        for w in names:
            if re.search(r'(?<![A-Za-z0-9])' + re.escape(w) + r'(?![A-Za-z0-9])', line, re.I):
                yield n, 'user_name', '(private word)'
        if SECRET_BLOCK.search(line):
            yield n, 'secret', 'private key block'
        for rx in SECRET_SHAPES:
            m = rx.search(line)
            if m:
                yield n, 'secret', m.group(0)[:6] + '...'
        m = SECRET_ASSIGN.search(line)
        if m and m.group(1) not in PUBLIC_VALUES and not PLACEHOLDER.search(line) and not re.fullmatch(r'[0-9a-f]{40,64}', m.group(1)):
            yield n, 'secret', 'long value assigned to a secret-like name'
        for m in EMAIL.finditer(line):
            if not EMAIL_OK.search(m.group(0)):
                yield n, 'email', m.group(0)
        for m in IPV4.finditer(line):
            known = any(path.startswith(d) and rx.fullmatch(m.group(0)) for d, rx in KNOWN_ADDRESSES.items())
            if not known and not ip_ok(*m.groups()):
                yield n, 'ip_address', m.group(0)
        for rx in BANNED:
            if rx.search(line):
                yield n, 'banned_word', '(banned word)'


def files(staged):
    if staged:
        out = subprocess.run(['git', '-C', REPO, 'diff', '--cached', '--name-only', '--diff-filter=ACM', '-z'],
                             capture_output=True).stdout
    else:
        out = subprocess.run(['git', '-C', REPO, 'ls-files', '-co', '--exclude-standard', '-z'],
                             capture_output=True).stdout
    return [p for p in out.decode().split('\0') if p]


def read(path, staged):
    if staged:
        data = subprocess.run(['git', '-C', REPO, 'show', ':' + path], capture_output=True).stdout
    else:
        full = os.path.join(REPO, path)
        if not os.path.isfile(full):
            return None
        with open(full, 'rb') as f:
            data = f.read()
    if b'\0' in data[:4096]:
        return None
    return data.decode('utf-8', 'replace')


def main(argv=None):
    staged = '--staged' in (argv if argv is not None else sys.argv[1:])
    names, hosts = own_names()
    findings = []
    paths = files(staged)
    for p in paths:
        if p.endswith(TEXT_SKIP_SUFFIX):
            continue
        text = read(p, staged)
        if text is None:
            continue
        for n, rule, excerpt in scan_text(p, text, names, hosts):
            findings.append((p, n, rule, excerpt))
        # the file name itself
        for rx in BANNED:
            if rx.search(p):
                findings.append((p, 0, 'banned_word', '(in the file name)'))
    for p, n, rule, excerpt in findings:
        print('%s:%d: %s: %s' % (p, n, rule, excerpt))
    print('scanned %d files, %d findings' % (len(paths), len(findings)))
    return 1 if findings else 0


if __name__ == '__main__':
    sys.exit(main())
