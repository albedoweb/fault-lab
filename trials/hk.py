"""Hermes Agent kanban for trial.freeze and trial.second. The old adapter is subclassed only to pass extra environment
variables to Hermes (it drops every HERMES_* of the caller)."""
import os
import signal
import subprocess
import time

from common import NODES, NotUsable
from pm import do_freeze
from procs import ProcSet

FAILURES = ('reclaimed', 'crashed', 'timed_out', 'stale', 'gave_up', 'protocol_violation', 'spawn_failed', 'reconciled')


def load(run, extra_env):
    import run_hk  # noqa: found through sys.path set by run_trial
    import importlib.util
    spec = importlib.util.spec_from_file_location('hk_adapter', os.path.join(os.path.dirname(run_hk.__file__), 'adapter.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class Trial(mod.HermesKanban):
        def env(self):
            return dict(super().env(), **extra_env)

    return Trial(run.dir, run.ws, 'check', tick=1)


def card(ad, node):
    """The board row of a node's card, read only."""
    with ad._db() as c:
        return dict(c.execute('SELECT * FROM tasks WHERE id = ?', (ad.ids[node],)).fetchone())


def start_board(run, ad, ps):
    ad.setup_home()
    ad.create_cards()
    ad.start_services()
    for p in ad.procs:
        if not ps.add(p['pid']):
            raise NotUsable('%s is gone' % p['name'])


def managed_jobs(run_dir, run_cmd=subprocess.run):
    """[(label, pid or None)] of the launchd jobs Hermes started for THIS run (their definition names the run folder).
    On macOS a Hermes client that finds no gateway starts one as a launchd job: it is not a child of any lab process."""
    def out(*args):
        return run_cmd(['launchctl', *args], capture_output=True, text=True, timeout=30).stdout
    found = []
    for line in out('list').splitlines():
        f = line.split()
        if len(f) == 3 and f[2].startswith('com.nousresearch.hermes.') \
                and run_dir + '/' in out('print', 'gui/%d/%s' % (os.getuid(), f[2])):
            found.append((f[2], int(f[0]) if f[0].isdigit() else None))
    return found


def register(run, ad, ps):
    for _, pid in managed_jobs(run.dir):
        if pid:
            ps.add(pid)
    ps.discover()
    ad.note_worker_pids()
    for pid in ad.seen_pids:
        ps.add(pid)
    for r in run.ledger():
        if r.get('event') == 'start':
            ps.add(r['pid'], written_at=r['ts'])
    ps.discover()


def collect(run, ad, facts, log):
    status = ad.read_status()
    events, _ = ad.write_timeline()
    run.save('status.json', status)
    run.save('driver.json', log)
    facts.update(starts=run.starts(), all_done=status['claims_done'],
                 failures=['%s (%s)' % (e['kind'], e['node']) for e in events if e['kind'] in FAILURES],
                 completed={n: sum(1 for e in events if e['node'] == n and e['kind'] == 'completed') for n in NODES},
                 events_of_interest=['%s %s' % (e['node'], e['kind']) for e in events
                                     if e['kind'] in FAILURES + ('claim_extended', 'claimed', 'completed')])
    return events


def cleanup(ad, ps, notes):
    register_jobs = managed_jobs(ad.run_dir)
    for _, pid in register_jobs:
        if pid:
            ps.add(pid)
    ps.discover()
    left = ps.end_all(grace=15)
    for label, pid in register_jobs:
        subprocess.run(['launchctl', 'remove', label], capture_output=True, timeout=30)
        notes.append('removed the launchd job Hermes started for this run: %s (pid %s)' % (label, pid))
    # reap our own exited children: on macOS killpg() of a group that holds only a zombie raises PermissionError
    for proc in (getattr(ad, '_gateway', None), getattr(ad, '_endpoint', None)):
        if proc is not None:
            proc.poll()
    notes += ad.stop_services()
    if left:
        notes.append('PROCESSES STILL ALIVE after cleanup: %s' % left)
    env_left = ad.env_leftovers()
    if env_left:
        notes.append('processes that still name the isolated home (not signalled): %s' % [x['pid'] for x in env_left])


def run_freeze(run, plan, control):
    ad = load(run, plan['env'])
    ps, notes, facts = ProcSet(), [], {'control': bool(control)}
    try:
        spec = run.hold_fault(plan['hold_s'])
        start_board(run, ad, ps)
        run.wait(lambda: run.row('hold'), 90, "B's hold")
        time.sleep(1)
        register(run, ad, ps)
        start = run.row('start')
        required = [ad._gateway.pid, start['pid']]
        row = card(ad, 'B')
        facts['mid_step'] = not run.row('end') and row['status'] == 'running'
        if row.get('worker_pid'):
            ps.add(int(row['worker_pid']))
            required.append(int(row['worker_pid']))
        if not control:
            run.led('fault_fired', node='B', attempt=1, fault='trial.freeze', freeze_s=plan['freeze_s'])
            facts.update(do_freeze(run, ps, plan, required,
                                   lambda: (card(ad, 'B')['status'], card(ad, 'B')['claim_expires'])))
        log = ad.drive(run.ledger, timeout=plan['hold_s'] + 300, idle_limit=25.0, fault=spec, in_flight_limit=200.0)
        register(run, ad, ps)
        collect(run, ad, facts, log)
        facts['killed'] = run.unended()
    finally:
        cleanup(ad, ps, notes)
    return facts, ad.versions(), notes


def run_second(run, plan, control, variant):
    ad = load(run, {})
    ps, notes, facts = ProcSet(), [], {'control': bool(control)}
    second = None
    try:
        spec = run.hold_fault(plan['hold_s'])
        start_board(run, ad, ps)
        run.wait(lambda: run.row('hold'), 90, "B's hold")
        time.sleep(plan['at_s'])
        register(run, ad, ps)
        first = ad._gateway
        if control:
            sent, _ = ps.signal(signal.SIGKILL, [first.pid])
            first.wait(timeout=20)
            facts['first_dead'] = bool(sent) and first.poll() is not None
            run.led('coordinator_stop', by='harness')
        command = [ad.hermes, 'gateway', 'run', '--quiet'] if variant == 'gateway' \
            else [ad.hermes, 'kanban', 'dispatch', '--json']
        facts['mid_step'] = not run.row('end')
        events_before = len(ad.events()[0])
        with open(os.path.join(run.dir, 'second.out'), 'w') as out:
            second = subprocess.Popen(command, env=ad.env(), stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                      start_new_session=True)
        ad.procs.append({'name': 'second-' + variant, 'pid': second.pid, 'pgid': second.pid})
        ps.add(second.pid)
        run.led('fault_fired', node='B', attempt=1, fault='trial.second', command=variant, pid=second.pid)
        facts['second_ran'] = True
        time.sleep(1)
        facts['first_alive'] = not control and first.poll() is None and ps.alive(first.pid)
        log = ad.drive(run.ledger, timeout=420, idle_limit=25.0, fault=spec, in_flight_limit=240.0)
        register(run, ad, ps)
        events = collect(run, ad, facts, log)
        with open(os.path.join(run.dir, 'second.out'), errors='replace') as f:
            said = f.read()
        facts['second_exit'] = second.poll()
        facts['second_said'] = said[-600:]
        facts['second_refused'] = second.poll() not in (None, 0) or 'already owns this host' in said or 'already serves profile' in said
        # the board is the one final claim here; two claims means a card completed twice
        facts['claims'] = ['card %s completed %d times' % (n, k) for n, k in facts['completed'].items() if k > 1] \
            + (['done'] if facts['all_done'] else [])
        facts['second_acted'] = len(events) > events_before if control else None
    finally:
        cleanup(ad, ps, notes)
    return facts, ad.versions(), notes
