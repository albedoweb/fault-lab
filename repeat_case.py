#!/usr/bin/env python3
"""Repeat one case of this repository: a step set to be retried after a failure is never retried (Puppetmaster #331).

    python3 repeat_case.py

It installs two versions of puppetmaster-ai from PyPI, each into its own environment in a new temporary folder, and runs the same
small job on both. The job has one step that always fails and may be retried twice, so it should start three times. No model, no key.
Only the two installs use the network. Your own Puppetmaster, if you have one, is not used, and the folder is removed at the end.

Exit: 0 both versions behave as in the records here, 1 they do not, 2 could not test. Needs Python 3.9 or newer with venv.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import venv

RECORDED = [('1.56.3', 1, 'the fault'), ('1.57.9', 3, 'after the fix, which came in 1.57.1')]
WANTED = 3
LIMIT = 300  # seconds for one install or one job


def starts(folder, version):
    """How often the step started on this version. The step itself writes the line; Puppetmaster's own word is not asked."""
    here = os.path.join(folder, version)
    log, home, work = (os.path.join(here, n) for n in ('starts.txt', 'home', 'work'))
    os.makedirs(home)
    os.makedirs(work)
    env = {'PATH': os.path.join(here, 'env', 'bin') + ':/usr/bin:/bin', 'HOME': home, 'TMPDIR': here, 'DO_NOT_TRACK': '1', 'LOG': log}
    python = os.path.join(here, 'env', 'bin', 'python')
    venv.create(os.path.join(here, 'env'), symlinks=True, with_pip=True)  # a copied Python does not find its library on macOS
    subprocess.run([python, '-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', 'puppetmaster-ai==' + version],
                   check=True, timeout=LIMIT)
    job = {'workers': [{'role': 'B', 'instruction': 'always fails', 'adapter': 'shell', 'on_fail': 'retry(2)',
                        'payload': {'command': ['/bin/sh', '-c', 'echo start >> "%s"; exit 1' % log], 'cwd': work}}]}
    config = os.path.join(here, 'job.json')
    with open(config, 'w') as f:
        json.dump(job, f)
    done = subprocess.run([python, '-m', 'puppetmaster', '--state-dir', os.path.join(here, 'state'), 'run', '--config', config, 'retry'],
                          cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=LIMIT)
    if not os.path.exists(log):
        raise RuntimeError('the step never started; Puppetmaster said: ' + (done.stderr or done.stdout).strip()[-600:])
    with open(log) as f:
        return len(f.readlines())


def main():
    folder = tempfile.mkdtemp(prefix='fault-lab-repeat-')
    same = True
    try:
        print('One step that always fails, with "retry twice": it should start %d times.' % WANTED, flush=True)
        for version, recorded, what in RECORDED:
            seen = starts(folder, version)
            same = same and seen == recorded
            print('Puppetmaster %s: started %d of %d times. Recorded here: %d (%s).' % (version, seen, WANTED, recorded, what), flush=True)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print('Could not test: %s' % error)
        return 2
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print('The same as in the records.' if same else
          'Not the same as in the records. Please tell me: https://github.com/albedoweb/fault-lab/issues')
    return 0 if same else 1


if __name__ == '__main__':
    sys.exit(main())
