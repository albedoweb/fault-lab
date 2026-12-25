"""Signals only to processes the lab itself started. A process is known by its pid AND its start time: both are read
again from `ps` before every signal, and a pid whose start time differs (a reused number) is left alone. Processes are
never chosen by name: the set is what the harness started, what a lab worker wrote about itself in the ledger, and the
descendants of those, found through parent pids."""
import collections
import contextlib
import os
import signal
import subprocess
import time

Proc = collections.namedtuple('Proc', 'pid ppid pgid stat start')


def parse_ps(text):
    """{pid: Proc} from `ps -axo pid=,ppid=,pgid=,stat=,lstart=` (C locale: lstart is five words)."""
    out = {}
    for line in text.splitlines():
        p = line.split()
        if len(p) == 9:
            out[int(p[0])] = Proc(int(p[0]), int(p[1]), int(p[2]), p[3], ' '.join(p[4:]))
    return out


def snapshot(pids=()):
    """Only `pids` and their descendants (by `pgrep -P`): the machine's other processes are never listed."""
    seen, todo = set(), [int(p) for p in pids]
    while todo:
        p = todo.pop()
        if p in seen:
            continue
        seen.add(p)
        r = subprocess.run(['/usr/bin/pgrep', '-P', str(p)], capture_output=True, text=True)
        todo += [int(x) for x in r.stdout.split()]
    if not seen:
        return {}
    r = subprocess.run(['/bin/ps', '-o', 'pid=,ppid=,pgid=,stat=,lstart=', '-p', ','.join(map(str, sorted(seen)))],
                       capture_output=True, text=True, env=dict(os.environ, LC_ALL='C'))
    return parse_ps(r.stdout)


def start_epoch(start):
    return time.mktime(time.strptime(start, '%a %b %d %H:%M:%S %Y'))


class ProcSet:
    def __init__(self, snap=None, kill=os.kill):
        self.own = snap is None
        self.snap, self.kill = snap or (lambda *extra: snapshot(list(self.known) + list(extra))), kill
        self.known = {}       # pid -> start time, as recorded when first seen
        self.stopped = set()  # pids a SIGSTOP was sent to and no SIGCONT since

    def _forbidden(self, pid):
        return pid <= 1 or pid in (os.getpid(), os.getppid())

    def add(self, pid, written_at=None):
        """Record a live process. `written_at`: when the lab wrote this pid down; a process that started after that
        is another one that got the same number."""
        p = None if self._forbidden(pid) else (self.snap(pid) if self.own else self.snap()).get(pid)
        if self._forbidden(pid) or p is None or p.stat.startswith('Z'):
            return False
        if written_at is not None and start_epoch(p.start) > written_at + 1:
            return False
        self.known.setdefault(pid, p.start)
        return self.known[pid] == p.start

    def _same(self, table, pid):
        p = table.get(pid)
        return p if p is not None and p.start == self.known.get(pid) else None

    def alive(self, pid):
        p = self._same(self.snap(), pid)
        return p is not None and not p.stat.startswith('Z')

    def discover(self):
        """Add every descendant of a known, still identical process. Returns the pids added."""
        table, added, grew = self.snap(), [], True
        while grew:
            grew = False
            for p in table.values():
                if p.pid not in self.known and not self._forbidden(p.pid) and self._same(table, p.ppid) \
                        and not p.stat.startswith('Z'):
                    self.known[p.pid] = p.start
                    added.append(p.pid)
                    grew = True
        return added

    def signal(self, sig, pids=None):
        """Send `sig` to the recorded processes (or those of `pids` that are recorded). One `ps` reading immediately
        before the sends compares each start time. Returns (sent, skipped)."""
        wanted = list(self.known) if pids is None else [p for p in pids if p in self.known]
        table, sent, skipped = self.snap(), [], []
        for pid in wanted:
            p = self._same(table, pid)
            if p is None or p.stat.startswith('Z') or self._forbidden(pid):
                skipped.append(pid)
                continue
            if sig == signal.SIGSTOP:
                self.stopped.add(pid)  # before the send: whatever happens next, this pid gets its SIGCONT
            try:
                self.kill(pid, sig)
                sent.append(pid)
            except ProcessLookupError:
                skipped.append(pid)
        return sent, skipped

    def states(self):
        """{pid: stat} of the recorded processes that still exist."""
        table = self.snap()
        return {pid: p.stat for pid in self.known if (p := self._same(table, pid)) and not p.stat.startswith('Z')}

    def all_stopped(self):
        st = self.states()
        return bool(st) and all(s.startswith('T') for s in st.values())

    def freeze(self, rounds=20, pause=0.05):
        """SIGSTOP until a whole pass finds nothing new and every process shows `T`. False if it never settles."""
        for _ in range(rounds):
            self.discover()
            self.signal(signal.SIGSTOP)
            time.sleep(pause)
            if not self.discover() and self.all_stopped():
                return True
        return False

    def thaw(self):
        sent, skipped = self.signal(signal.SIGCONT, sorted(self.stopped))
        self.stopped.clear()
        return sent, skipped

    @contextlib.contextmanager
    def frozen(self):
        """Freeze, yield whether every process is stopped, and ALWAYS send SIGCONT on the way out. SIGTERM and SIGHUP
        to the harness become exceptions meanwhile, so that they pass through the `finally` too."""
        def leave(num, frame):
            raise SystemExit('signal %d while the lab was frozen' % num)
        old = {n: signal.signal(n, leave) for n in (signal.SIGTERM, signal.SIGHUP)}
        try:
            yield self.freeze()
        finally:
            try:
                self.thaw()
            finally:
                for n, h in old.items():
                    signal.signal(n, h)

    def end_all(self, grace=2.0):
        """Cleanup: SIGCONT what is stopped, SIGTERM then SIGKILL what is still the same process. Returns leftovers."""
        self.thaw()
        self.discover()
        self.signal(signal.SIGTERM)
        end = time.time() + grace
        while time.time() < end and self.states():
            time.sleep(0.1)
        self.signal(signal.SIGKILL)
        time.sleep(0.2)
        return sorted(self.states())
