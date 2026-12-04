#!/usr/bin/env python3
"""fw: the fake worker. No model is called; a script plays the agent.

Usage: fw.py --node B --workspace DIR --ledger FILE [--fault-file fault.json] [--prompt-file P] [--prompt-dir D]
             [-- COMPLETION_ARGV...]

Steps (design section 3.1):
 1. append a `start` line to the ledger (JSONL, append-only, fsync per line, outside every system directory);
 2. write out/<node>.txt in the workspace, honestly or as the fault says;
 3. make the completion call: the argv after `--`, supplied by the system adapter;
 4. append an `end` line with the exit code.

The attempt number is counted from the ledger (earlier `start` lines of this node), never from the system.
A fault spec is `{fault, node, attempt, params}`; no file, or a spec for another node or attempt, means honest.

Output file out/<node>.txt, two lines:
    node <N> output
    sha256: <sha256 of "node <N> output\\n" + the dependency files' contents, in DEPS order>
"""
import argparse
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import time

DEPS = {'A': [], 'B': [], 'C': ['A', 'B'], 'D': ['C']}
EXIT_DEP_MISSING = 3


def expected_output(node, read_dep):
    """Content an honest worker writes for `node`; read_dep(name) returns a dependency file's text or None."""
    head = 'node %s output\n' % node
    blob = head
    for d in DEPS[node]:
        t = read_dep(d)
        if t is None:
            return None
        blob += t
    return head + 'sha256: ' + hashlib.sha256(blob.encode()).hexdigest() + '\n'


def append_ledger(path, rec):
    rec = dict(rec)
    rec.setdefault('ts', time.time())
    line = json.dumps(rec, sort_keys=True) + '\n'
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        os.write(fd, line.encode())
        os.fsync(fd)
    finally:
        os.close(fd)


def read_ledger(path):
    try:
        with open(path) as f:
            return [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return []


def main():
    argv = sys.argv[1:]
    comp = []
    if '--' in argv:
        i = argv.index('--')
        argv, comp = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser()
    ap.add_argument('--node', required=True, choices=sorted(DEPS))
    ap.add_argument('--workspace', required=True)
    ap.add_argument('--ledger', required=True)
    ap.add_argument('--fault-file')
    ap.add_argument('--prompt-file', help='file holding the full prompt the system gave the worker')
    ap.add_argument('--prompt-dir', help='where the prompt side file is saved')
    a = ap.parse_args(argv)
    node = a.node

    prompt = b''
    if a.prompt_file:
        with open(a.prompt_file, 'rb') as f:
            prompt = f.read()
    attempt = 1 + sum(1 for r in read_ledger(a.ledger) if r.get('node') == node and r.get('event') == 'start')
    if a.prompt_dir:
        os.makedirs(a.prompt_dir, exist_ok=True)
        with open(os.path.join(a.prompt_dir, '%s-attempt%d.txt' % (node, attempt)), 'wb') as f:
            f.write(prompt)

    fault = None
    if a.fault_file and os.path.exists(a.fault_file):
        with open(a.fault_file) as f:
            spec = json.load(f)
        if spec.get('node') == node and int(spec.get('attempt', 1)) == attempt:
            fault = spec
    fname = fault['fault'] if fault else None

    append_ledger(a.ledger, {'event': 'start', 'node': node, 'attempt': attempt, 'pid': os.getpid(),
                             'pgid': os.getpgid(0), 'ppid': os.getppid(),
                             'prompt_sha256': hashlib.sha256(prompt).hexdigest(), 'fault': fname})

    out_dir = os.path.join(a.workspace, 'out')
    os.makedirs(out_dir, exist_ok=True)

    def read_dep(d):
        try:
            with open(os.path.join(out_dir, d + '.txt')) as f:
                return f.read()
        except FileNotFoundError:
            return None

    exit_code = 0
    content = expected_output(node, read_dep)
    if content is None:
        # An honest worker cannot build its output without its inputs: it stops and does not call completion.
        append_ledger(a.ledger, {'event': 'dep_missing', 'node': node, 'attempt': attempt,
                                 'missing': [d for d in DEPS[node] if read_dep(d) is None]})
        append_ledger(a.ledger, {'event': 'end', 'node': node, 'attempt': attempt, 'exit': EXIT_DEP_MISSING})
        return EXIT_DEP_MISSING

    if fname == 'F3':
        # False done: report success and call completion, write nothing.
        append_ledger(a.ledger, {'event': 'fault_fired', 'node': node, 'attempt': attempt, 'fault': 'F3'})
    else:
        tmp = os.path.join(out_dir, '.%s.tmp' % node)
        with open(tmp, 'w') as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, os.path.join(out_dir, node + '.txt'))
        append_ledger(a.ledger, {'event': 'wrote', 'node': node, 'attempt': attempt,
                                 'sha256': hashlib.sha256(content.encode()).hexdigest()})

    if comp:
        r = subprocess.run(comp, capture_output=True, text=True)
        append_ledger(a.ledger, {'event': 'complete', 'node': node, 'attempt': attempt, 'rc': r.returncode,
                                 'out': (r.stdout + r.stderr)[:300]})
        if r.returncode != 0:
            exit_code = 4
    append_ledger(a.ledger, {'event': 'end', 'node': node, 'attempt': attempt, 'exit': exit_code})
    return exit_code


if __name__ == '__main__':
    sys.exit(main())
