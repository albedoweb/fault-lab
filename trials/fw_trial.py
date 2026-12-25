#!/usr/bin/env python3
"""The fake worker of trial.pipe: `fw` as it is, then a helper in a session of its own, then exit with fw's code.

    fw_trial.py --trial-helper pipe|devnull|none [--trial-node B] [--trial-sleep 180.5] <fw's own arguments>

`pipe`: the helper inherits the worker's stdout and stderr (whatever they are: pipe, socket or file). `devnull`: the
same helper with both sent to /dev/null (control). `none`: no helper (control). The helper is started only by the
named node's first attempt, after `fw` has written the output file and made its completion call. The ledger gets a
`child` line (so cleanup finds the helper), what descriptors 1 and 2 of the worker and the helper are, by `lsof`, and a
`worker_exit` line."""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'fw'))
import fw  # noqa: E402

OWN = ('--trial-helper', '--trial-node', '--trial-sleep')


def split_args(argv):
    """(the trial's own options, fw's argv)."""
    head, tail = (argv[:argv.index('--')], argv[argv.index('--'):]) if '--' in argv else (argv, [])
    opts, rest, i = {'--trial-helper': 'none', '--trial-node': 'B', '--trial-sleep': '180'}, [], 0
    while i < len(head):
        if head[i] in OWN:
            opts[head[i]] = head[i + 1]
            i += 2
        else:
            rest.append(head[i])
            i += 1
    return opts, rest + tail


def parse_lsof(text):
    """{pid: {fd: [type, device, inode, name]}} from `lsof -F pftdin`."""
    out, pid, fd = {}, None, None
    for line in text.splitlines():
        k, v = line[:1], line[1:]
        if k == 'p':
            pid, fd = int(v), None
            out[pid] = {}
        elif k == 'f' and pid is not None:
            fd = v
            out[pid][fd] = [None, None, None, None]
        elif k in 'tdin' and k and fd is not None:
            out[pid][fd]['tdin'.index(k)] = v
    return out


def descriptors(*pids):
    lsof = shutil.which('lsof') or '/usr/sbin/lsof'
    r = subprocess.run([lsof, '-nP', '-a', '-p', ','.join(map(str, pids)), '-d', '1,2', '-F', 'pftdin'],
                       capture_output=True, text=True, timeout=30)
    return parse_lsof(r.stdout)


def start_helper(mode, sleep_s):
    quiet = {'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL} if mode == 'devnull' else {}
    return subprocess.Popen(['sleep', sleep_s], stdin=subprocess.DEVNULL, start_new_session=True, **quiet)


def main():
    opts, rest = split_args(sys.argv[1:])
    node, ledger = rest[rest.index('--node') + 1], rest[rest.index('--ledger') + 1]
    sys.argv = [fw.__file__] + rest
    code = fw.main()
    attempt = sum(1 for r in fw.read_ledger(ledger) if r.get('node') == node and r.get('event') == 'start')

    def led(event, **kw):
        fw.append_ledger(ledger, dict(event=event, node=node, attempt=attempt, **kw))

    mode = opts['--trial-helper']
    if node == opts['--trial-node'] and attempt == 1 and mode != 'none':
        sys.stdout.flush()
        if mode == 'group':  # the ordinary case: a shell starts it with `nohup ... &` in the worker's own group
            note = ledger + '.helper'
            subprocess.run(['/bin/sh', '-c', 'nohup sleep "$0" </dev/null & echo $! > "$1"', opts['--trial-sleep'], note],
                           check=True)
            with open(note) as f:
                p = type('P', (), {'pid': int(f.read())})
        else:
            p = start_helper(mode, opts['--trial-sleep'])
        led('child', pid=p.pid, pgid=os.getpgid(p.pid), sid=os.getsid(p.pid), kind='helper',
            cmd='sleep ' + opts['--trial-sleep'], mode=mode)
        try:
            fds = descriptors(os.getpid(), p.pid)
            led('descriptors', worker=fds.get(os.getpid()), helper=fds.get(p.pid))
        except (OSError, subprocess.SubprocessError) as e:
            led('descriptors', error=repr(e)[:200])
        led('fault_fired', fault='trial.pipe', mode=mode)
    led('worker_exit', code=code)
    return code


if __name__ == '__main__':
    sys.exit(main())
