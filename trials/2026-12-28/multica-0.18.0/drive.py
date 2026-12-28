#!/usr/bin/env python3
"""Run cells of repo/recheck/table.json on one Multica version, one step per call, with the functions of recheck.py.

    drive.py install VERSION
    drive.py run VERSION CELL N        CELL: multica.none, multica.f2, multica.f2.plain, multica.f7b
Run folders go to out/<cell>-<time>/; one line per run is appended to out/results.jsonl."""
import json, os, shutil, sys, time
D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(D, 'repo', 'recheck'))
import common, installs, recheck  # noqa: E402

table, conf = common.table(), common.settings()
lab = recheck.Lab(table, conf, common.Runner(conf, 3600))
what, version = sys.argv[1], sys.argv[2]
inst = installs.install('Multica', version, lab.runner, lab.conf)
print('install', version, inst['commit'], json.dumps(inst['meta']['binaries_sha256']), flush=True)
if what == 'run':
    cell, n = sys.argv[3], int(sys.argv[4])
    cells = {table['systems']['Multica']['control']['cell']: ({}, table['systems']['Multica']['control'])}
    for f in ('multica-7615', 'multica-12944'):
        for c in table['findings'][f]['cells']:
            cells[c['cell']] = (table['findings'][f], c)
    finding, c = cells[cell]
    os.makedirs(os.path.join(D, 'out'), exist_ok=True)
    for i in range(n):
        before = set(os.listdir(lab.kept))
        r = lab.one('Multica', inst, version, cell, finding, c['argv'], c.get('env'))
        shutil.copytree(os.path.join(lab.kept, r['name']), os.path.join(D, 'out', r['name']))
        with open(os.path.join(D, 'out', 'results.jsonl'), 'a') as f:
            f.write(json.dumps(dict(r, version=version, commit=inst['commit'])) + '\n')
print('waited %.0f s' % lab.runner.waited)
