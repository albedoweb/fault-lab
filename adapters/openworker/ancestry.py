#!/usr/bin/env python3
"""ancestry.py RUN_DIR NODE: append the chain of parent processes of this process (pid, parent pid, command name) to
RUN_DIR/ancestry.jsonl. The Linux cells run it in the managed shell just before fw, in the same subshell, so the record
shows who the worker's ancestors were: the shell OpenWorker started, then (if the worker really runs under it) the engine.
Linux only (/proc); standard library only."""
import json
import os
import sys
import time


def stat(pid):
    with open('/proc/%d/stat' % pid) as f:
        s = f.read()
    comm = s[s.index('(') + 1:s.rindex(')')]
    rest = s[s.rindex(')') + 2:].split()
    return comm, int(rest[1]), int(rest[2])      # comm, ppid, pgrp


def main():
    run_dir, node = sys.argv[1], sys.argv[2]
    chain, pid = [], os.getpid()
    for _ in range(12):
        try:
            comm, ppid, pgrp = stat(pid)
        except OSError:
            break
        chain.append({'pid': pid, 'ppid': ppid, 'pgrp': pgrp, 'comm': comm})
        if ppid <= 1:
            break
        pid = ppid
    with open(os.path.join(run_dir, 'ancestry.jsonl'), 'a') as f:
        f.write(json.dumps({'ts': time.time(), 'node': node, 'chain': chain}) + '\n')


if __name__ == '__main__':
    main()
