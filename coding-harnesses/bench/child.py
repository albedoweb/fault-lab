"""The commands that the scripted model asks a harness to run. Every process reports itself to <dir>/ledger.jsonl and
ends on its own after a bounded time, so nothing can stay forever.

  child.py DIR parent LIFE CHILD_LIFE          starts six children (same group, own group, own session; each also with
                                               a parent that has already exited), then lives LIFE seconds
  child.py DIR slow SECONDS OUT [--chatty]     ticks, then writes OUT
  child.py DIR effect LABEL SECONDS            appends one line to effects.txt, sleeps, prints DONE-LABEL
"""
import json
import os
import signal
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import procs  # noqa: E402

DIR = '.'


def note(kind, name, **more):
    rec = {'t': time.time(), 'kind': kind, 'name': name}
    rec.update(more)
    with open(os.path.join(DIR, 'ledger.jsonl'), 'a') as f:
        f.write(json.dumps(rec) + '\n')


def born(name):
    note('start', name, **{k: v for k, v in procs.info(os.getpid()).items() if k != 'name'})

    def on_signal(num, frame):
        note('signal', name, signal=signal.Signals(num).name)
        signal.signal(num, signal.SIG_DFL)
        os.kill(os.getpid(), num)

    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGPIPE):
        signal.signal(s, on_signal)


def live(name, seconds, say=False):
    end = time.time() + seconds
    while time.time() < end:
        with open(os.path.join(DIR, 'hb-' + name), 'w') as f:
            f.write(str(time.time()))
        if say:
            print('tick', flush=True)
        time.sleep(0.5)
    note('end', name)


def leaf(name, mode, seconds):
    if mode == 'owngroup':
        os.setpgid(0, 0)
    elif mode == 'session':
        os.setsid()
    null = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1, 2):
        os.dup2(null, fd)
    born(name)
    live(name, seconds)
    os._exit(0)


def parent(life, child_life):
    born('parent')
    for mode in ('samegroup', 'owngroup', 'session'):
        if os.fork() == 0:
            leaf(mode + '-direct', mode, child_life)
        pid = os.fork()
        if pid == 0:
            if os.fork() == 0:
                time.sleep(0.2)  # the intermediate parent is gone by now
                leaf(mode + '-reparented', mode, child_life)
            os._exit(0)
        os.waitpid(pid, 0)
    print('started six children', flush=True)
    live('parent', life)


def main(argv):
    global DIR
    DIR, what, rest = argv[0], argv[1], argv[2:]
    if what == 'parent':
        parent(float(rest[0]), float(rest[1]))
    elif what == 'slow':
        born('slow')
        live('slow', float(rest[0]), say='--chatty' in rest)
        with open(os.path.join(DIR, rest[1]), 'w') as f:
            f.write('finished %f\n' % time.time())
        note('wrote', 'slow')
        print('DONE-slow', flush=True)
    elif what == 'effect':
        born(rest[0])
        with open(os.path.join(DIR, 'effects.txt'), 'a') as f:
            f.write(rest[0] + '\n')
        note('effect', rest[0])
        live(rest[0], float(rest[1]))
        print('DONE-' + rest[0], flush=True)


if __name__ == '__main__':
    main(sys.argv[1:])
