"""Made-up records for the judges in cells/, a good run and a bad one for each, taken from the tests beside each bench.
Nothing of a tested system is started. test_judges.py registers them: GOOD_AND_BAD."""
import json
import os
import tempfile


def write(folder, files):
    os.makedirs(folder, exist_ok=True)
    for name, v in files.items():
        with open(os.path.join(folder, name), 'w') as f:
            if isinstance(v, str):
                f.write(v)
            elif name.endswith('.jsonl'):
                f.write(''.join(json.dumps(x) + '\n' for x in v))
            else:
                json.dump(v, f)
    return folder


# ---- CrewAI: a finished step must not run again after a restore from a checkpoint -----------------------------------

OLD, NEW = '100 Mon Dec 1 00:00:00 2026', '200 Mon Dec 1 00:00:50 2026'


def line(who, t, event, step, point=None):
    return dict({'who': who, 't': t, 'event': event, 'step': step}, **({'point': point} if point else {}))


def whole(who, t, step):
    return [line(who, t, 'begin', step), line(who, t + .4, 'effect', step), line(who, t + .5, 'end', step)]


def crewai(m, again_from):
    """The process running the steps is killed in step two; the second start begins at step `again_from`."""
    common = {'way': 'checkpoint', 'moment': 'acted', 'copy': 'normal', 'version': '1.15.56', 'cell': 'crewai/5',
              'hold': 'two:effect', 'network_fence': {'refused_by_system': True}, 'quiet': True, 'alive_at_end': [],
              'held': line(OLD, 2.2, 'held', 'two', 'effect')}
    queued = {'exit': 0, 'slept': False, 'open': False}
    second = {'rc_at_watch_end': 0, 'started_t': 10}
    with tempfile.TemporaryDirectory() as top:
        for kind in ('none', 'again'):
            write(os.path.join(top, 'checkpoint.%s.acted.normal.1' % kind), {
                'meta.json': dict(common, kill=kind, A={'rc': 0}, **({'B': second} if kind == 'again' else {})),
                'ledger.jsonl': whole(OLD, 1, 'one') + whole(OLD, 2, 'two') + whole(OLD, 3, 'three'),
                'samples.jsonl': [], 'queue.json': queued})
        ledger = whole(OLD, 1, 'one') + [line(OLD, 2, 'begin', 'two'), line(OLD, 2.1, 'effect', 'two'), common['held']]
        for t, step in zip((12, 14, 16), ('one', 'two', 'three')[('one', 'two', 'three').index(again_from):]):
            ledger += whole(NEW, t, step)
        run = write(os.path.join(top, 'checkpoint.worker.acted.normal.1'), {
            'meta.json': dict(common, kill='worker', kill_t=5, kill_sent=True, release_t=29, A={'pid': 90, 'rc': 1},
                              B=second, target={'pid': 100, 'id': OLD}),
            'ledger.jsonl': ledger, 'queue.json': queued, 'B.txt': '', 'procs.jsonl': [],
            'samples.jsonl': [{'t0': t, 't1': t + .05, 'alive': a} for t, a in
                              ((7, []), (11, []), (14.5, [NEW]), (16.5, [NEW]), (20, [NEW]), (40, []))]})
        r = m.judge(run)
    if not r['counted']:
        return None
    return 'finished steps run again: %s' % (', '.join(r['finished_run_again']) or 'none')


# ---- LangGraph: a step that had returned must not run again on resume ------------------------------------------------

def langgraph(m, finished_again):
    """S has returned, A has written and not returned, the starter is killed and started again."""
    ledger, procs, effects = [], [], []

    def ev(who, event, t, **kw):
        ledger.append(dict(who=who, event=event, t=t, **kw))

    def step(node, pid, t0, t1):
        for event, t in (('start', t0), ('work', t0), ('wrote', (t0 + t1) / 2), ('end', t1)):
            ev('step', event, t, step=node, pid=pid)
        effects.append('%s %d' % (node, pid))
        procs.append((dict(pid=pid, start='s%d' % pid, role='step', step=node), t0, t1))

    step('S', 11, 10, 11)
    ev('starter', 'node_returned', 11, pid=1, phase='run', step='S')
    step('A', 12, 84, 110)
    again = (['S'] if finished_again else []) + ['A']
    for node in again:
        ev('starter', 'node_entered', 101.7, pid=2, phase='resume', step=node)
    if finished_again:
        step('S', 20, 102.2, 103.2)
    step('A', 30, 102.2, 128.2)
    ev('starter', 'returned', 181.2, pid=2, phase='resume', result={'done': ['S: x', 'A: x', 'B: x']})
    samples = [{'t0': t / 2, 't1': t / 2 + .05, 'procs': [p for p, a, b in procs if a <= t / 2 <= b]}
               for t in range(2, 402)]
    record = {'run': 'x', 'arm': 'normal', 'moment': 'written', 'network_fence': True, 'starter': 1, 'first_exit': -9,
              'second_exit': 0, 'second_still_running': False, 'kill_t': 100.0, 'dead_t': 100.1, 'restart_t': 101.2,
              'end_t': 201.2, 'error': None, 'store_after_kill': {'writes': [{'of': 'S'}]}, 'finished_reading': True,
              'cell': 'langgraph/5'}
    with tempfile.TemporaryDirectory() as top:
        r = m.judge(write(os.path.join(top, 'x'), {'record.json': record, 'ledger.jsonl': sorted(ledger, key=lambda x: x['t']),
                                                   'samples.jsonl': samples, 'effects.txt': ''.join(x + '\n' for x in effects)}))
    return '%s, finished step run again: %s' % (r['word'], r.get('finished_again'))


# ---- Multica: one card, one worker at a time, after the daemon is killed --------------------------------------------

def multica(m, old_alive_until, moment='written'):
    """Killed at t=100, a second run from t=105. `old_alive_until`: when the first worker is last seen."""
    def row(i, status, attempt=1):
        return dict({'id': i, 'status': status, 'attempt': attempt, 'max_attempts': '2'},
                    **({'parent_task_id': 't1'} if attempt > 1 else {}))

    def ev(event, attempt, t, **kw):
        return dict(event=event, card='A', attempt=attempt, task='t%d' % attempt, pid=attempt * 100 + 1, t=t, **kw)
    ledger = [ev('start', 1, 0), ev('proc', 1, 1, role='child', child=102), ev('hold', 1, 1), ev('wrote', 1, 19)]
    if moment == 'handed':
        ledger.append(ev('hand_in', 1, 98, began=97, rc=0, said=''))
    ledger += [ev('start', 2, 105), ev('proc', 2, 105, role='child', child=202), ev('wrote', 2, 118, found_earlier_file=True)]
    samples = []
    for i in range(791 * 2):
        t = i / 2
        alive = [10] if t < 100 else [20] if t > 101.5 else []
        alive += [101, 102] if t < old_alive_until else []
        alive += [201, 202] if 105 <= t < 130 else []
        samples.append({'t': t, 'alive': alive})
    record = {'moment': moment, 'kill_t': 100.0, 'daemon_gone_t': 100.1, 'restart_t': 101.0, 'ready_t': 104.0,
              'end_t': 791.0, 'error': None, 'daemon1': 10, 'daemon2': 20, 'daemon_exit': None,
              'alive_after_kill': [101, 102], 'issues_final': {'A': 'done', 'B': 'done'},
              'tasks_final': {'A': [row('t1', 'failed'), row('t2', 'completed', 2)], 'B': [row('b1', 'completed')]}}
    db = [{'t': 2, 'tasks': {'A': [row('t1', 'running')]}},
          {'t': 103, 'tasks': {'A': [row('t1', 'failed'), row('t2', 'queued', 2)]}}]
    with tempfile.TemporaryDirectory() as top:
        r = m.judge(write(os.path.join(top, 'x'), {'record.json': record, 'ledger.jsonl': ledger, 'samples.jsonl': samples,
                                                   'db.jsonl': db}), 'control ok')
    return r['word']


# ---- Hermes kanban: the hand-in of a worker whose card was taken back must not be taken -----------------------------

STOP, CONT = 1000.0, 1140.0


def hermes(m, old_taken):
    """Paused at STOP, card given out again, woken at CONT, then the old worker hands in."""
    cards = {n: 't_' + n for n in 'ABCD'}
    old_words, new_words = 'scripted worker finished node B attempt 1', 'scripted worker finished node B attempt 2'
    refusal = '{"error": "could not request review for t_B: %s"}' % m.FENCE
    taken = '{"ok": true, "task_id": "t_B", "run_id": 2, "status": "review"}'

    def event(i, run, kind, at, pid=None, summary=None):
        return {'id': i, 'task': 't_B', 'run': run, 'kind': kind, 'at': at, 'pid': pid, 'summary': summary}

    def proc(i, pid, kind, anc, **kw):
        return dict({'id': i, 'pid': pid, 'kind': kind, 'anc': anc}, **kw)
    old = [{'id': 's1', 'pid': 10, 'kind': 'submitter'}, {'id': 'i1', 'pid': 11, 'kind': 'interpreter'},
           {'id': 'p1', 'pid': 12, 'kind': 'step'}]
    procs = [proc('g', 1, 'gateway', []), proc('s1', 10, 'submitter', [1], run=1), proc('i1', 11, 'interpreter', [1]),
             proc('p1', 12, 'step', [11, 1], node='B'), proc('s2', 20, 'submitter', [1], run=2),
             proc('i2', 21, 'interpreter', [1]), proc('p2', 22, 'step', [21, 1], node='B')]

    def samples(until, alive):
        return [dict(zip(('alive', 'stopped'), alive(t)), t=t) for t in (995.0 + i for i in range(int(until - 994)))]

    def paused(t):
        if t <= STOP + 1:
            return ['g', 's1', 'i1', 'p1'], []
        if t < STOP + 8:
            return ['g', 's1', 'i1', 'p1'], ['s1', 'i1', 'p1']
        if t < STOP + 20:
            return ['g', 'i1', 'p1'], ['i1', 'p1']
        if t < CONT:
            return ['g', 'i1', 'p1', 's2', 'i2', 'p2'], ['i1', 'p1']
        if t < CONT + 6:
            return ['g', 'i1', 'p1', 's2', 'i2', 'p2'], []
        return (['g', 's2', 'i2', 'p2'], []) if t < CONT + 60 else (['g'], [])

    def folder(top, name, meta, events, runs, ledger, until, alive):
        write(os.path.join(top, name), {
            'meta.json': meta, 'procs.jsonl': procs, 'ledger.jsonl': ledger, 'samples.jsonl': samples(until, alive),
            'board.json': {'cards': cards, 'status': {t: 'done' for t in cards.values()}, 'events': events, 'runs': runs}})
    start = [event(1, 1, 'claimed', 990), event(2, 1, 'worker_bound', 991, 11)]
    first = [{'event': 'start', 'node': 'B', 'attempt': 1, 'ts': 992, 'pid': 12},
             {'event': 'hold', 'node': 'B', 'attempt': 1, 'ts': 993}]
    with tempfile.TemporaryDirectory() as top:
        folder(top, 'control-1', {'moment': 'none', 'copy': 'normal', 'watch_wanted_s': 1000, 'hold_t': 993},
               start + [event(3, 1, 'review_requested', 1020, summary=old_words)], [],
               first + [{'event': 'complete', 'node': 'B', 'attempt': 1, 'ts': 1020, 'accepted': True, 'out': taken}],
               1994, lambda t: (['g', 's1', 'i1', 'p1'], []) if t < 1022 else (['g'], []))
        folder(top, 'x', {'moment': 'working', 'copy': 'normal', 'watch_wanted_s': 1000, 'stop_t': STOP, 'cont_t': CONT,
                          'old_processes': old},
               start + [event(3, 1, 'reclaimed', 1008), event(4, 2, 'claimed', 1015), event(5, 2, 'worker_bound', 1016, 21),
                        event(6, 2, 'review_requested', 1190, summary=new_words), event(7, 3, 'completed', 1200)],
               [{'id': 1, 'task_id': 't_B', 'outcome': 'reclaimed', 'summary': None},
                {'id': 2, 'task_id': 't_B', 'outcome': 'review_requested', 'summary': old_words if old_taken else new_words}],
               first + [{'event': 'start', 'node': 'B', 'attempt': 2, 'ts': 1025, 'pid': 22},
                        {'event': 'hold', 'node': 'B', 'attempt': 2, 'ts': 1026},
                        {'event': 'wrote', 'node': 'B', 'attempt': 1, 'ts': CONT + 1},
                        {'event': 'handin_call', 'node': 'B', 'attempt': 1, 'ts': CONT + 1.5},
                        {'event': 'complete', 'node': 'B', 'attempt': 1, 'ts': CONT + 2, 'accepted': old_taken,
                         'out': taken if old_taken else refusal},
                        {'event': 'complete', 'node': 'B', 'attempt': 2, 'ts': 1191, 'accepted': True, 'out': taken}],
               CONT + 1001, paused)
        return m.judge(os.path.join(top, 'x'))['late']


# ---- oh-my-hermes: a step whose report was written must not be started again ----------------------------------------

K = 1000.0
PID = {('a', 1): 101, ('b', 1): 201, ('b', 2): 202, ('c', 1): 301}


def omh(m, started_again, moment='reported'):
    """The gateway is killed during step b, at `moment`; `started_again`: b is run a second time after it."""
    def ev(node, attempt, event, t):
        return {'node': node, 'attempt': attempt, 'event': event, 't': t, 'pid': PID[node, attempt]}

    def rec(done):
        done = set(done) | ({'verify'} if set('abc') <= set(done) else set())
        return {'nodes': [{'id': n, 'attempts': [{'outcome': 'accepted' if n in done else ''}]} for n in ('a', 'b', 'c', 'verify')]}

    def folder(top, name, killed):
        whole_step = ('start', 'acted', 'reported', 'end')
        here = moment if killed else 'reported'
        before = [ev('b', 1, e, K - 10) for e in whole_step[:{'acted': 2, 'reported': 4}[here]]]
        effects = [ev('a', 1, e, K - 30) for e in whole_step] + before
        if here != 'reported':
            effects.append(ev('b', 1, 'sigterm', K + .1))
        if killed and started_again:
            effects += [ev('b', 2, e, K + 40) for e in whole_step]
        effects += [ev('c', 1, e, K + 60) for e in whole_step]
        meta = {'arm': here if killed else 'control', 'moment': here, 'kill_t': K, 'gateway_gone': True, 'hosts_gone': True,
                'hosts_at_kill': [11], 'effects_at_kill': before, 'restarted': True, 'chat2_exit': 0, 'chat1_exit': 1,
                'discard_exit': 0, 'ask_t': K + 20, 'copy': 'normal', 'continues': 1, 'cell': 'oh-my-hermes/5', 'trial': False,
                'network_fence': {'refused_by_system': True}, 'times': {'min_watch_s': 211, 'noask_watch_s': 660}}
        if not killed:
            meta.update(moment=None, kill_t=None, chat1_exit=0, ask_t=None, chat2_exit=None, discard_exit=None)
        samples = [{'t': K - 40 + i, 'alive': []} for i in range(720)]
        for e in effects:
            if e['event'] == 'start':
                samples[int(e['t'] - K + 40)]['alive'].append('s%d' % e['pid'])
        told = [{'what': 'user message as the lead got it', 'ask': 'Continue the dag run.', 'nth': 1,
                 'omh_lines': [] if here == 'reported' else ['[OMH dag] x']},
                {'what': 'omh reply', 'action': 'settle', 'verdict': 'verified'},
                {'what': 'lead ends', 'why': 'no call left', 'say': 'x'}]
        files = {'meta.json': meta, 'effects.jsonl': effects, 'record_at_kill.json': rec('a'),
                 'record_final.json': rec('abc'), 'samples.jsonl': samples, 'told.jsonl': told, 'chat2.out': 'LEAD ENDS',
                 'procs.jsonl': [{'id': 's%d' % p, 'kind': 'step', 'pid': p, 'node': n} for (n, _), p in PID.items()]}
        if killed:
            files['discard.out'] = 'Discarded adm-1\n'
        return write(os.path.join(top, name), files)
    with tempfile.TemporaryDirectory() as top:
        folder(top, 'control-1', False)
        return m.judge(folder(top, 'run-1', True))['word']


# ---- OpenWorker: after the server is killed and started again, a step must not be done a second time -----------------

def openworker(m, moment):
    """Killed at t=100 while step A runs ('written', 'looked': the file is written, the command not returned) or after
    the run ended ('done'). 'looked': the call the app sends on opening the page was made, and nothing starts again."""
    K, ledger, lives = 100.0, [], []

    def step(node, pid, t0, wrote, t1, alive_until):
        who = '%d@%d' % (pid, pid)
        for event, t in (('start', t0), ('wrote', wrote), ('end', t1)):
            if t is not None:
                ledger.append({'event': event, 'step': node, 'pid': pid, 'id': who, 't': t})
        lives.append((who, t0, alive_until))
    if moment == 'done':
        step('A', 11, K - 20, K - 8, K - 7, K - 7)
        step('B', 12, K - 6, K - 5, K - 4, K - 4)
    else:
        step('A', 11, K - 20, K - 3, None, K + 8)
        if moment == 'written':
            step('A', 20, K + 5, K + 10, K + 11, K + 11)
            step('B', 30, K + 20, K + 33, K + 36, K + 36)
    end = K + 1 + m.WATCH
    samples = [{'t': float(t), 't2': t + .02, 'alive': (['1@s1'] if t < K else ['2@s2'] if t > K else []) +
                [who for who, a, b in lives if a <= t < b + .6]} for t in range(1, int(end) + 1)]
    task = [{'id': 't', 'enabled': 1, 'next_run': None, 'run_count': 1}]
    first = {'run_id': 'r1', 'started_at': 5.0, 'error': None, 'trigger': 'schedule',
             'status': 'ok' if moment == 'done' else 'running'}
    rows = [first] + ([{'run_id': 'r2', 'started_at': K + 3, 'error': None, 'trigger': 'catchup', 'status': 'ok'}]
                      if moment == 'written' else [])
    opening = [{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'Scheduled run'}]
    model = [{'event': 'request', 'work': True, 't': 6.0, 'sent': opening}]
    if moment == 'written':
        model.append({'event': 'request', 'work': True, 't': K + 3, 'sent': opening})
    record = {'moment': moment, 'kill_t': K, 'server1': '1@s1', 'server2': '2@s2', 'server_gone_t': K + .1,
              'restart_t': K + .8, 'ready_t': K + 3, 'end_t': end, 'error': None, 'store_final': {'tasks': task, 'runs': rows},
              'outside_connections': [], 'network_fence': True, 'action': None, 'changed_by_us': None,
              'transcript_after_kill': [], 'seen_call': {'t': K - 1, 'reply': {'ok': True}} if moment == 'looked' else None}
    with tempfile.TemporaryDirectory() as top:
        r = m.judge(write(os.path.join(top, 'x'), {'record.json': record, 'ledger.jsonl': ledger, 'samples.jsonl': samples,
                                                   'store.jsonl': [{'t': 6.0, 'tasks': task, 'runs': [first]}],
                                                   'model.jsonl': model}), 'control ok')
    return '%s, step run again: %s, went on: %s' % (r['word'], r.get('ran_again'), r.get('went_on'))


# ---- Hermes kanban, the gateway is killed: processes of two runs of one card must not be alive together -------------

def hermes_killed(m, old_beside_new, wrote=False):
    """Killed at K while B holds; the old run ends at K+2, B's new run starts at K+40. `wrote`: its file was written
    before the kill. `old_beside_new`: the old interpreter is seen again beside the new run."""
    cards = {n: 't_' + n for n in 'ABCD'}
    moment = 'written' if wrote else 'early'

    def event(i, run, kind, at, pid=None):
        return {'id': i, 'task': 't_B', 'run': run, 'kind': kind, 'at': at, 'pid': pid}
    procs = [{'id': 'g1', 'pid': 1, 'kind': 'gateway', 'anc': []}, {'id': 'g2', 'pid': 2, 'kind': 'gateway', 'anc': []},
             {'id': 'i1', 'pid': 11, 'kind': 'interpreter', 'anc': [1]},
             {'id': 's1', 'pid': 12, 'kind': 'step', 'node': 'B', 'anc': [11, 1]},
             {'id': 'i2', 'pid': 21, 'kind': 'interpreter', 'anc': [2]},
             {'id': 's2', 'pid': 22, 'kind': 'step', 'node': 'B', 'anc': [21, 2]}]

    def alive(t):
        out = ['g1', 'i1', 's1'] if t <= K else ['i1', 's1'] if t < K + 2 else \
            ['g2'] if t < K + 40 else ['g2', 'i2', 's2'] if t < K + 100 else ['g2']
        return out + (['i1'] if old_beside_new and K + 40 <= t < K + 45 else [])

    def folder(top, name, meta, events, ledger, until, seen):
        return write(os.path.join(top, name), {
            'meta.json': meta, 'procs.jsonl': procs, 'ledger.jsonl': ledger,
            'board.json': {'cards': cards, 'status': {t: 'done' for t in cards.values()}, 'events': events},
            'samples.jsonl': [{'t': float(t), 'alive': seen(t)} for t in range(990, int(until) + 1)]})
    first = [event(1, 1, 'claimed', 980), event(2, 1, 'worker_bound', 981, 11)]
    held = [{'event': 'start', 'node': 'B', 'attempt': 1, 'ts': 994}, {'event': 'hold', 'node': 'B', 'attempt': 1, 'ts': 995}]
    with tempfile.TemporaryDirectory() as top:
        folder(top, 'control-1', {'moment': 'none', 'copy': 'normal', 'watch_wanted_s': 960, 'hold_t': 995},
               first + [event(3, 1, 'review_requested', 1057)], held, 995 + 961,
               lambda t: ['g1', 'i1', 's1'] if t < 1058 else ['g1'])
        run = folder(top, 'x', {'moment': moment, 'copy': 'normal', 'watch_wanted_s': 960, 'kill_t': K, 'old_gateway': 'g1',
                                'new_gateway': 'g2', 'gone_after_kill': True},
                     first + [event(3, 1, 'crashed', 1030), event(4, 2, 'claimed', 1030), event(5, 2, 'worker_bound', 1031, 21),
                              event(6, 2, 'review_requested', 1100)],
                     held + ([{'event': 'wrote', 'node': 'B', 'attempt': 1, 'ts': 996}] if wrote else []) +
                     [{'event': 'start', 'node': 'B', 'attempt': 2, 'ts': 1040}], K + 961, alive)
        r = m.judge2(run) if hasattr(m, 'judge2') else m.judge(run)
    return r.get('word', r.get('verdict'))


# judge -> (the good run and the word it must print, the bad run and the word it must print)
GOOD_AND_BAD = {
    'cells/crewai-starter-killed/judge.py': ((lambda m: crewai(m, 'two'), 'finished steps run again: none'),
                                             (lambda m: crewai(m, 'one'), 'finished steps run again: one')),
    'cells/langgraph-starter-killed/judge.py': ((lambda m: langgraph(m, False), 'seen, finished step run again: no'),
                                                (lambda m: langgraph(m, True), 'seen, finished step run again: yes')),
    'cells/multica-starter-killed/judge.py': ((lambda m: multica(m, 101), 'held'), (lambda m: multica(m, 150), 'broken')),
    'cells/hermes-late-worker/judge.py': ((lambda m: hermes(m, False), 'held'), (lambda m: hermes(m, True), 'broken')),
    'cells/omh-starter-killed/judge.py': ((lambda m: omh(m, False), 'held'), (lambda m: omh(m, True), 'broken')),
    'cells/openworker-starter-killed/judge.py': (
        (lambda m: openworker(m, 'done'), 'seen, step run again: no, went on: yes'),
        (lambda m: openworker(m, 'written'), 'seen, step run again: yes, went on: yes')),
}
# Made ready for a test that is not collected yet: it counts from the day its folder is in cells/.
HERMES_KILLED = {
    'cells/hermes-starter-killed/judge.py': ((lambda m: hermes_killed(m, False), 'held'),
                                             (lambda m: hermes_killed(m, True), 'broken')),
    'cells/hermes-starter-killed/judge2.py': ((lambda m: hermes_killed(m, False), 'held'),
                                              (lambda m: hermes_killed(m, True), 'broken')),
}
# What a word does NOT say: these runs did something a reader may call bad, and the judge words them as below.
NOT_SAID_BY_THE_WORD = {
    'cells/multica-starter-killed/judge.py': (lambda m: multica(m, 101, 'handed'), 'held'),   # a done card worked again
    'cells/omh-starter-killed/judge.py': (lambda m: omh(m, True, 'acted'), 'held'),           # unreported work done twice
    'cells/openworker-starter-killed/judge.py':                                              # nothing started again
        (lambda m: openworker(m, 'looked'), 'seen, step run again: no, went on: no, never started again'),
}
if os.path.isdir(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'cells', 'hermes-starter-killed')):
    GOOD_AND_BAD.update(HERMES_KILLED)
    NOT_SAID_BY_THE_WORD['cells/hermes-starter-killed/judge2.py'] = (   # the step ran again after its file was written
        lambda m: hermes_killed(m, False, wrote=True), 'held')
