"""After the harness kills a process: write into the ledger whether its pid is gone and when we looked. A fault that
did not land is a harness error (the run is unusable), never a verdict on the system. It only looks: no signal."""
import os
import time

from fw import append_ledger


def look(ledger, what, pid, alive):
    """One look at `pid`, written as a `kill_check` line. Returns True if the process is gone."""
    if not alive(os.getpid()):  # `ps` refused (a sandbox): "not seen" would read as "gone"
        append_ledger(ledger, {'event': 'harness_error', 'source': 'harness',
                               'reason': 'cannot see processes, so cannot tell whether %s pid %d is gone' % (what, pid)})
        return False
    gone = not alive(pid)
    append_ledger(ledger, {'event': 'kill_check', 'what': what, 'pid': pid, 'gone': gone, 'source': 'harness'})
    return gone


def landed(ledger, what, pid, alive, wait_s=5.0):
    """For the process the fault kills: wait up to `wait_s` for it to go, write what was seen, and if it is still
    alive write a `harness_error` line too."""
    t = time.time()
    while alive(pid) and time.time() - t < wait_s:
        time.sleep(0.05)
    gone = look(ledger, what, pid, alive)
    if not gone and alive(os.getpid()):
        append_ledger(ledger, {'event': 'harness_error', 'source': 'harness',
                               'reason': 'kill did not land: %s pid %d still alive' % (what, pid)})
    return gone


def error(records):
    """The first harness error among ledger records, or ''."""
    return next((r['reason'] for r in records if r.get('event') == 'harness_error'), '')
