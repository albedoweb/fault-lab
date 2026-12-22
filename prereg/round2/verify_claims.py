#!/usr/bin/env python3
"""verify_claims.py: every quote of claims.json is on the stated lines of the file at the pinned tag.

    python3 prereg/round2/verify_claims.py --pm <checkout of Puppetmaster v1.56.3> --pc <checkout of paperclip v2026.1214.0> \\
        [--multica <v0.17.1> --hermes <v1.0.8> --omh <v6.0.1> --openworker <commit 83dc779>]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pm', required=True)
    ap.add_argument('--pc', required=True)
    for name in ('multica', 'hermes', 'omh', 'openworker'):  # the re-run block; not checked when not given
        ap.add_argument('--' + name)
    a = ap.parse_args()
    root = {'puppetmaster': a.pm, 'paperclip': a.pc, 'multica': a.multica, 'hermes-kanban': a.hermes, 'hermes-dag': a.omh,
            'openworker': a.openworker}
    with open(os.path.join(HERE, 'claims.json')) as f:
        claims = json.load(f)['claims']
    bad = []
    skipped = 0
    for cid, c in sorted(claims.items()):
        if not root[c['system']]:
            skipped += 1
            continue
        with open(os.path.join(root[c['system']], c['file']), encoding='utf-8') as f:
            lines = f.read().split('\n')
        lo, hi = c['lines']
        if c['quote'] not in '\n'.join(lines[lo - 1:hi]):
            hits = [i + 1 for i, x in enumerate(lines) if c['quote'].split('\n')[0] in x]
            bad.append('%s: not on %s:%d-%d (first line seen at %s)' % (cid, c['file'], lo, hi, hits[:5]))
    for b in bad:
        print(b)
    print('%d claims, %d wrong, %d not checked' % (len(claims), len(bad), skipped))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
