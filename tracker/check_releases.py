#!/usr/bin/env python3
"""check_releases.py: ask GitHub and npm for the newest release of each system and write tracker/releases.json.

    python3 tracker/check_releases.py

Read only towards the outside, run by hand, no key needed. When one system cannot be read, its old entry stays with its old
date and the exit status is 1: a failed lookup is not "no new release". Then run tracker/build.py. Standard library only.
"""
import datetime
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import versions  # noqa: E402

OUT = os.path.join(HERE, 'releases.json')

# OpenWorker's harness SDK has only pre-releases, so there the newest pre-release counts.
SOURCES = {
    'Hermes Agent': ('github', 'NousResearch/hermes-agent'),
    'Multica': ('github', 'multica-ai/multica'),
    'oh-my-hermes': ('github', 'rlaope/oh-my-hermes'),
    'OpenWorker': ('npm', '@openworkerai/harness-sdk'),
    'Paperclip': ('github', 'paperclipai/paperclip'),
    'Puppetmaster': ('github', 'professorpalmer/Puppetmaster'),
}


def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'release-check', 'Accept': 'application/json'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def newest_github(releases, repo):
    """The stable release published last. Not the highest number: Hermes had tags like v2026.9.24 before v1.0.x.
    Tags of other products in the same repository do not parse as versions and are skipped."""
    found = [r for r in releases if not r['draft'] and not r['prerelease'] and versions.is_stable(r['tag_name'])]
    best = max(found, key=lambda r: r['published_at'])
    return {'version': best['tag_name'], 'released_at': best['published_at'],
            'url': 'https://github.com/%s/releases/tag/%s' % (repo, best['tag_name'])}


def newest_npm(document, package):
    found = [v for v in document['versions'] if v in document['time'] and not v.startswith('0.0.0')]
    best = max(found, key=versions.key)
    return {'version': best, 'released_at': document['time'][best][:19] + 'Z',
            'url': 'https://www.npmjs.com/package/%s/v/%s' % (package, best)}


def look_up(kind, name, get=fetch):
    if kind == 'github':
        return newest_github(get('https://api.github.com/repos/%s/releases?per_page=100' % name), name)
    return newest_npm(get('https://registry.npmjs.org/' + name.replace('/', '%2F')), name)


def update(old, now, get=fetch):
    new, errors = dict(old), []
    for system, (kind, name) in sorted(SOURCES.items()):
        try:
            new[system] = dict(look_up(kind, name, get), looked_up_at=now)
        except Exception as error:  # any failure keeps the old entry
            errors.append('%s: %s: %s' % (system, type(error).__name__, error))
    return new, errors


def main():
    old = {}
    if os.path.exists(OUT):
        with open(OUT, encoding='utf-8') as f:
            old = json.load(f)
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    new, errors = update(old, now)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(new, f, indent=1, sort_keys=True)
        f.write('\n')
    for system in sorted(new):
        print('%-14s %-16s released %s' % (system, new[system]['version'], new[system]['released_at']))
    for error in errors:
        print('NOT READ  ' + error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
