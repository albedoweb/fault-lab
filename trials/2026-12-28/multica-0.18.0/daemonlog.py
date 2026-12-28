#!/usr/bin/env python3
"""The harness reads the daemon log of the default profile; with a profile per run the log is in that profile's folder.
This adds the daemon's lines to the records in out/ from the right log. No run is repeated."""
import glob, json, os, re, sys
D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(D, 'repo', 'recheck'))
import runrecords as records  # noqa: E402
inst = os.path.join(D, 'lab/installs/multica/v0.18.0')
import shutil, tempfile  # noqa: E401,E402
observed = []
for p in glob.glob(os.path.join(D, 'lab/work/*/*.report.json')):
    with open(p) as f:
        observed += json.load(f).get('observed') or []
for folder in sorted(glob.glob(os.path.join(D, 'out', 'r2-*'))):
    name = os.path.basename(folder)
    with open(os.path.join(inst, 'runs', name, 'daemon_profile.json')) as f:
        profile = json.load(f)['profile']
    with tempfile.TemporaryDirectory() as tmp:  # the layout the harness reads, holding this run's log
        os.makedirs(os.path.join(tmp, 'multica/home/.multica'))
        shutil.copy(os.path.join(inst, 'multica/home/.multica/profiles', profile, 'daemon.log'),
                    os.path.join(tmp, 'multica/home/.multica/daemon.log'))
        records.evidence(folder, name, tmp, [o for o in observed if o['run'] == name])
    records.sanitize(folder, paths=[(inst, '$FAULT_LAB'), (os.path.join(D, 'lab'), '$RECHECK_LAB'), (os.path.join(D, 'repo'), '$REPO')])
    for n in ('old_agent_stop.json', 'child_stop.json'):
        if os.path.exists(os.path.join(folder, n)):
            j = json.load(open(os.path.join(folder, n)))
            print(name.split('multica.')[1], {k: v for k, v in j.items() if k not in ('processes', 'run', 'system_log')},
                  len(j.get('processes', [])), [x[:150] for x in j.get('system_log', []) if 'left behind' in x],
                  all(p['gone_before_retry_start'] for p in j.get('processes', [])))
