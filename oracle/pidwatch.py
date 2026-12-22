"""Direct observation of worker lifetimes (round 2, I4): the harness notes when an attempt's process was last seen
alive and when it was first found gone. Without it a killed attempt has only upper bounds (a retry's start)."""
import subprocess
import time


def _running(pid):
    r = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True)
    s = r.stdout.strip()
    return bool(s) and not s.startswith('Z')


class PidWatch:
    def __init__(self, every=0.5, running=_running):
        self.every, self.running, self.last, self.seen, self.done = every, running, 0.0, {}, set()

    def lines(self, ledger, now=None):
        """New `process_gone` ledger lines. Attempts that wrote an `end` line need none."""
        now = time.time() if now is None else now
        if now - self.last < self.every:
            return []
        self.last = now
        ended = {(r['node'], r['attempt']) for r in ledger if r.get('event') == 'end'}
        out = []
        for s in (r for r in ledger if r.get('event') == 'start'):
            key = (s['node'], s['attempt'])
            if key in ended or key in self.done:
                continue
            if self.running(s['pid']):
                self.seen[key] = now
            else:  # never seen alive: all that is proven is that it lived at its start
                self.done.add(key)
                out.append({'event': 'process_gone', 'node': key[0], 'attempt': key[1],
                            'last_alive': self.seen.get(key, s['ts']), 'ts': now})
        return out
