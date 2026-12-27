#!/usr/bin/env python3
"""python3 <round2>/run-lock/one_run.py python3 freeze.py [FILE]   writes the frozen file (default ../FROZEN.json): the hashes of each arm's
code as a run copies it, of our harness, and the image ids. The real one is the lead's, at the freeze. It never overwrites."""
import json, pathlib, sys, tempfile
import run, table


def make(out, image_id):
    out = pathlib.Path(out)
    if out.exists():
        sys.exit('REFUSED: %s exists' % out)
    code = {}
    for arm in table.ARMS:
        with tempfile.TemporaryDirectory() as d:
            app = run.stage(arm, None, pathlib.Path(d))
            code[arm] = {f: table.sha(app / f) for f in run.CODE}
    out.write_text(json.dumps({'code': code, 'images': {i: image_id(i) for i in (run.IMAGE, run.SERVER_IMAGE)},
                               'harness': {f: table.sha(table.HERE / f) for f in table.HARNESS}}, indent=1) + '\n')


if __name__ == '__main__':
    make(sys.argv[1] if len(sys.argv) > 1 else table.FROZEN, lambda i: run.sh('docker', 'image', 'inspect', '-f', '{{.Id}}', i).strip())
    print('written')
