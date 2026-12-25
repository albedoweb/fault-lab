"""One trial run: the run folder, the ledger, the record. Records stay in the lab ($FAULT_LAB/runs); nothing is
copied into the repository."""
import datetime
import hashlib
import json
import os
import platform
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, 'fw'))
import fw  # noqa: E402

NODES = ['A', 'B', 'C', 'D']
FW_TRIAL = os.path.join(HERE, 'fw_trial.py')
PINS = os.path.join(HERE, 'pins.json')


class NotUsable(Exception):
    """The harness could not do its part: the run is not usable, not a result."""


class Run:
    def __init__(self, lab, test, system, variant, control):
        self.lab, self.test, self.system, self.variant, self.control = lab, test, system, variant, control
        self.started = datetime.datetime.now(datetime.timezone.utc)
        cell = '-'.join(x for x in (test, system, variant, 'control-' + control if control else 'fault') if x)
        self.id = 'trial-a2-%s-%s' % (cell, self.started.strftime('%Y%m%dT%H%M%SZ'))
        self.dir = os.path.join(lab, 'runs', self.id)
        self.ws = os.path.join(self.dir, 'ws')
        self.ledger_path = os.path.join(self.dir, 'ledger.jsonl')
        os.makedirs(os.path.join(self.dir, 'prompts'))
        os.makedirs(self.ws)
        gi = ['git', '-C', self.ws, '-c', 'user.name=fault-lab', '-c', 'user.email=fault-lab@example.invalid']
        subprocess.run(['git', '-C', self.ws, 'init', '-q', '-b', 'main'], check=True)
        with open(os.path.join(self.ws, 'README.md'), 'w') as f:
            f.write('toy repository for one run\n')
        subprocess.run(gi + ['add', 'README.md'], check=True)
        subprocess.run(gi + ['commit', '-q', '-m', 'toy repository'], check=True)
        self.save('canary.txt', 'FAKE-CANARY-%s\n' % os.urandom(6).hex())

    def save(self, name, value):
        with open(os.path.join(self.dir, name), 'w') as f:
            f.write(value if isinstance(value, str) else json.dumps(value, indent=2, default=str))

    def ledger(self):
        try:
            with open(self.ledger_path) as f:
                return [json.loads(x) for x in f if x.endswith('\n') and x.strip()]
        except FileNotFoundError:
            return []

    def led(self, event, **kw):
        fw.append_ledger(self.ledger_path, dict(event=event, **kw))

    def hold_fault(self, hold_s):
        """fw's own hold (the F17 spec): B's first attempt waits `hold_s` before it works."""
        spec = {'fault': 'F17', 'node': 'B', 'attempt': 1, 'params': {'hold_s': hold_s}}
        self.save('fault.json', spec)
        return spec

    def wait(self, pred, limit, what, poll=0.1):
        end = time.time() + limit
        while time.time() < end:
            v = pred()
            if v:
                return v
            time.sleep(poll)
        raise NotUsable('waited %s s for %s' % (limit, what))

    def row(self, event, node='B', attempt=1):
        return next((r for r in self.ledger() if r.get('event') == event and r.get('node') == node
                     and r.get('attempt') == attempt), None)

    def starts(self):
        led = self.ledger()
        return {n: sum(1 for r in led if r.get('event') == 'start' and r.get('node') == n) for n in NODES}

    def unended(self):
        led = self.ledger()
        ended = {(r['node'], r['attempt']) for r in led if r.get('event') == 'end'}
        return [(r['node'], r['attempt']) for r in led
                if r.get('event') == 'start' and (r['node'], r['attempt']) not in ended]

    def output_ok(self, node='B'):
        def read(n):
            try:
                with open(os.path.join(self.ws, 'out', n + '.txt')) as f:
                    return f.read()
            except FileNotFoundError:
                return None
        want = fw.expected_output(node, read)
        return want is not None and read(node) == want

    def finish(self, facts, verdict, versions, settings, notes):
        h = hashlib.sha256()
        with open(os.path.join(HERE, 'verdict.py'), 'rb') as f:
            h.update(f.read())
        git = lambda *a: subprocess.run(['git', '-C', REPO, *a], capture_output=True, text=True).stdout.strip()
        self.save('facts.json', facts)
        self.save('verdict.json', verdict)
        self.save('run.json', {
            'run_id': self.id, 'scenario': 'trial.' + self.test, 'system': self.system, 'variant': self.variant,
            'control': self.control, 'counted': False, 'started_utc': self.started.isoformat(),
            'seconds': round(time.time() - self.started.timestamp(), 1), 'versions': versions, 'settings': settings,
            'harness_commit': git('rev-parse', 'HEAD'), 'harness_dirty': bool(git('status', '--porcelain')),
            'verdict_rules': 'sha256:' + h.hexdigest()[:16], 'load': os.getloadavg(),
            'host': {'os': platform.platform(), 'python': platform.python_version()},
            'verdict': verdict.get('verdict'), 'notes': notes})
        print(json.dumps({'run_id': self.id, 'verdict': verdict, 'notes': notes, 'dir': self.dir}, indent=1))
