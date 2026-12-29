"""Direct observation of worker lifetimes (round 2, I4): the harness notes when an attempt's process was last seen
alive and when it was first found gone. Without it a killed attempt has only upper bounds (a retry's start).

`PidWatch` decides what to write; `WorkerWatch` is the one thread every adapter runs beside its drive loop, so that a
death is seen also while the loop blocks (restarting a service, waiting for a chat turn). A process is known by its
number and its start time: numbers are used again."""
import calendar
import json
import os
import subprocess
import sys
import threading
import time

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'fw'))
from fw import append_ledger  # noqa: E402

EVERY = 0.25                  # seconds between looks
REUSE_SLACK = 1.5             # ps gives whole seconds
# lines the watch adds. A drive loop that stops on "nothing changed" must not count them as a change.
WATCH_EVENTS = ('process_gone', 'survivor_at_harness_stop', 'watch_unavailable')
UTC_C = {'TZ': 'UTC', 'LC_ALL': 'C'}


class Unavailable(Exception):
    """The process table that holds the workers cannot be read."""


def ps_command(pids):
    return ['ps', '-o', 'pid=,stat=,lstart=', '-p', ','.join(str(p) for p in pids)]


def parse_ps(r):
    """{pid: start time (epoch s)} of the live processes in the output of `ps_command`; a zombie counts as gone."""
    if r.returncode and r.stderr.strip():  # ps exits 1 and says nothing when none of the numbers exists
        raise Unavailable(r.stderr.strip()[:200])
    out = {}
    for line in r.stdout.splitlines():
        a = line.split()
        if len(a) == 7 and not a[1].startswith('Z'):
            out[int(a[0])] = calendar.timegm(time.strptime(' '.join(a[2:]), '%a %b %d %H:%M:%S %Y'))
    return out


def probe_local(pids):
    try:
        r = subprocess.run(ps_command(pids), capture_output=True, text=True, env=dict(os.environ, **UTC_C), timeout=20)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Unavailable(repr(e)[:200])
    return parse_ps(r)


class PidWatch:
    def __init__(self, every=0.5, running=None, probe=None):
        """`probe(pids)` -> {pid: start time or None} of those alive. `running(pid)` -> bool is the form without start
        times (tests)."""
        if running:
            probe = lambda pids: {p: None for p in pids if running(p)}
        self.every, self.probe, self.last = every, probe or probe_local, 0.0
        self.seen, self.done, self.started = {}, set(), {}

    def _open(self, ledger):
        ended = {(r['node'], r['attempt']) for r in ledger if r.get('event') == 'end'}
        return [s for s in ledger if s.get('event') == 'start'
                and (s['node'], s['attempt']) not in ended and (s['node'], s['attempt']) not in self.done]

    def _same(self, key, s, started):
        """Is the live process with this number the attempt's own?"""
        if started is None:
            return True
        if key in self.started:
            return abs(started - self.started[key]) <= 1
        if started > s['ts'] + REUSE_SLACK:  # it began after the worker wrote its `start` line
            return False
        self.started[key] = started
        return True

    def _look(self, ledger, now):
        """(new `process_gone` lines, start records of the attempts still alive)."""
        todo = self._open(ledger)
        live = self.probe(sorted({s['pid'] for s in todo})) if todo else {}
        now = time.time() if now is None else now
        gone, alive = [], []
        for s in todo:
            key = (s['node'], s['attempt'])
            if s['pid'] in live and self._same(key, s, live[s['pid']]):
                self.seen[key] = now
                alive.append(s)
            else:  # never seen alive: all that is proven is that it lived at its start
                self.done.add(key)
                gone.append({'event': 'process_gone', 'node': key[0], 'attempt': key[1],
                             'last_alive': self.seen.get(key, s['ts']), 'ts': now})
        return gone, alive

    def lines(self, ledger, now=None):
        """New `process_gone` ledger lines. Attempts that wrote an `end` line need none."""
        at = time.time() if now is None else now
        if at - self.last < self.every:
            return []
        self.last = at
        return self._look(ledger, now)[0]

    def final(self, ledger, now=None):
        """The last look before the harness stops its own services: `process_gone` for what died, and
        `survivor_at_harness_stop` for an attempt still alive that has no such line yet."""
        gone, alive = self._look(ledger, now)
        noted = {r.get('pid') for r in ledger if r.get('event') == 'survivor_at_harness_stop'}
        return gone + [{'event': 'survivor_at_harness_stop', 'node': s['node'], 'attempt': s['attempt'],
                        'pid': s['pid'], 'source': 'harness'} for s in alive if s['pid'] not in noted]


class WorkerWatch:
    """The thread. `start()` at the top of `drive` (again is a no-op), `stop()` before anything of the harness is
    stopped: it joins the thread and takes the last look; again, or without a start, is a no-op.

    `probe`: where the workers' process table is (default: this machine). `stopping()`: true once a part of the harness
    that the adapter does not call itself is about to stop the system (OpenWorker's host app); it must wait until
    `on_stopped()` was called."""

    def __init__(self, ledger_path, every=EVERY, probe=None, stopping=None, on_stopped=None):
        self.path, self.every, self.stopping, self.on_stopped = ledger_path, every, stopping, on_stopped
        self.watch = PidWatch(every=0, probe=probe)
        self.thread, self.halt, self.closed, self.stopped = None, threading.Event(), False, False
        self.looks, self.reasons = 0, []

    def start(self):
        if self.thread or self.stopped:
            return
        self.thread = threading.Thread(target=self._run, name='worker-watch', daemon=True)
        self.thread.start()

    def _run(self):
        while True:
            if self.stopping and self.stopping():
                self._close()
                return
            self._pass(self.watch.lines)
            if self.halt.wait(self.every):
                return

    def _ledger(self):
        out = []
        try:
            with open(self.path) as f:
                for x in f:
                    if x.endswith('\n') and x.strip():  # a line still being written is read next time
                        out.append(json.loads(x))
        except FileNotFoundError:
            pass
        return out

    def _pass(self, look):
        try:
            ledger = self._ledger()
            for rec in look(ledger):
                append_ledger(self.path, rec)
            self.looks += 1
        except Exception as e:  # say so in the record; never silently nothing
            reason = str(e) if isinstance(e, Unavailable) else 'watch error: %r' % e
            reason = reason[:200]
            if not self.reasons:
                try:
                    append_ledger(self.path, {'event': 'watch_unavailable', 'reason': reason, 'source': 'harness'})
                except OSError:
                    pass
            if reason not in self.reasons:
                self.reasons.append(reason)

    def _close(self):
        if not self.closed:
            self.closed = True
            self._pass(self.watch.final)
            if self.on_stopped:
                self.on_stopped()

    def stop(self):
        if self.stopped or not self.thread:
            return
        self.stopped = True
        self.halt.set()
        self.thread.join(timeout=60)
        if self.thread.is_alive():
            self.reasons.append('the watch thread did not stop within 60 s')
            return
        self._close()

    def record(self):
        """Fields for run.json."""
        out = {'worker_watch': bool(self.thread) and self.looks > 0, 'worker_watch_interval_s': self.every}
        if self.reasons:
            out['worker_watch_unavailable'] = self.reasons[:3]
        return out
