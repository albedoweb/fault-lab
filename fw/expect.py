"""Refuse to run on a build other than the intended one.

Round 1 had 23 Multica runs on the wrong build because the variable that names the build directory was not set; the
record said so, nobody read it. FAULT_LAB_EXPECT is a JSON object {version key: string or list of strings}; every string
must occur in the value the adapter records under that key (`versions` in run.json). Unset = no check (old behaviour).
"""
import json
import os


def mismatches(versions, expect):
    bad = []
    for key, wanted in expect.items():
        got = str(versions.get(key, ''))
        for w in wanted if isinstance(wanted, list) else [wanted]:
            if w not in got:
                bad.append('%s: expected %r in %r' % (key, w, got))
    return bad


def require(versions_fn):
    """Call before any service starts. `versions_fn` is the adapter's versions()."""
    raw = os.environ.get('FAULT_LAB_EXPECT')
    if not raw:
        return
    bad = mismatches(versions_fn(), json.loads(raw))
    if bad:
        raise SystemExit('wrong build, refusing to run: ' + '; '.join(bad))
