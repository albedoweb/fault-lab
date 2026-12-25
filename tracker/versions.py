"""Version order for the tracker. Standard library only."""
import re

_VERSION = re.compile(r'v?(\d+(?:\.\d+)+)(?:-([0-9A-Za-z.]+))?(?: \(commit [0-9a-f]{7,40}\))?$')


def key(version):
    """Sort key. A pre-release comes before its release: 0.1.0-beta.9 < 0.1.0-beta.10 < 0.1.0."""
    m = _VERSION.match(version)
    if not m:
        raise ValueError('not a version: %r' % version)
    numbers = tuple(int(n) for n in m.group(1).split('.'))
    pre = m.group(2)
    if pre is None:
        return numbers, 1, ()
    return numbers, 0, tuple((0, int(p), '') if p.isdigit() else (1, 0, p) for p in pre.split('.'))


def is_stable(version):
    m = _VERSION.match(version)
    return bool(m) and m.group(2) is None
