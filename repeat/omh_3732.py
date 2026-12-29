#!/usr/bin/env python3
"""oh-my-hermes #3732: the Hermes gateway is killed after one step of a `/dag-ulw` graph has finished and before the lead
has accepted it; after the restart that step runs a second time. The lead and the workers are the scripted stand-in of my
adapter (adapters/hermes_dag/fake_endpoint.py) and its fake worker (fw/fw.py), both from this repository."""
import glob
import importlib.util
import json
import os
import re
import shutil
import signal
import sys
import time

sys.dont_write_bytecode = True     # nothing is written beside the scripts
import hm_common as hm  # noqa: E402
import pm_common as pm  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OMH_URL = 'https://github.com/rlaope/oh-my-hermes'
FOUND, FIXED = 'v5.0.3', 'v5.0.8'
# the Hermes release each plugin release was run with in my records
HERMES = {'v4.0.7': 'v0.23.0', 'v5.0.3': 'v0.23.6', 'v5.0.8': 'v1.0.8'}
RESUME = 'Continue the dag-ulw run toy where it stopped.'
RESUME_TEXT = 'Continue the dag-ulw run toy'
REQUEST = 'Run dag-ulw on the toy graph in this folder.'
HOLD = 20               # step B works this long, s: the gateway is killed during it
KEYS = ('a_finished', 'a_handoff', 'a_unsettled', 'a_once_before_kill', 'gateway_killed', 'resumed_ready', 'a_starts',
        'b_starts', 'a_again_by_ready', 'a_handed_again', 'a_accepted', 'second_ok')


def judge(r):
    missing = pm.missing_keys(r, KEYS)
    if missing:
        return hm.could_not_test('record of ' + ', '.join(missing))
    if not all(r[k] for k in ('a_finished', 'a_handoff', 'a_unsettled')):
        return hm.could_not_test('proof that step A had finished, with its report, and was not yet accepted')
    if not r['a_once_before_kill']:
        return hm.could_not_test('proof that step A had started exactly once and had ended before the kill')
    if not (r['gateway_killed'] and r['resumed_ready']):
        return hm.could_not_test('proof that the gateway was killed and the session was taken up again')
    if r['a_starts'] >= 2:
        if r['a_again_by_ready']:
            return hm.WRONG
        return hm.could_not_test('proof that A started again after the restart because the reply to `ready` handed it out')
    lacking = [text for ok, text in (
        (r['a_starts'] == 1, 'a start of step A in the ledger'),
        (r['second_ok'], 'a second chat that ended with exit code 0'),
        (not r['a_handed_again'], 'a restart after which A was not handed out'),
        (r['a_accepted'], 'step A accepted in the run record at the end'),
        (r['b_starts'] >= 2, 'a second start of step B')) if not ok]
    return hm.could_not_test(', '.join(lacking)) if lacking else hm.RIGHT


def is_a(node):
    """Step A, or a repair of it (a-r1)."""
    return re.match(r'a(-|$)', node) is not None


def handed_out(actors, since):
    """What the scripted lead passed to `delegate_task` after the time `since`, from its own record (actors.jsonl):
    a list of (time, the reply of omh_dag it came from, the steps)."""
    out = []
    for x in actors:
        if x.get('action') == 'delegate_task' and x.get('ts', 0) > since:
            reply = re.search(r'\((\w+) reply\)', x.get('why') or '')
            out.append((x['ts'], reply.group(1) if reply else '?', x.get('nodes') or []))
    return out


def again_by_ready(passed, starts):
    """True if the second start of A came after the lead passed on A from a reply to `ready` (passed: of handed_out,
    so after the restart). starts: the times A started."""
    starts = sorted(starts)
    return len(starts) >= 2 and any(reply == 'ready' and t < starts[1] and any(is_a(n) for n in nodes)
                                    for t, reply, nodes in passed)


def accepted(record, node):
    """True if the run record says the last attempt of this step was accepted."""
    found = [n for n in (record or {}).get('nodes', []) if n.get('id') == node]
    attempts = (found[0].get('attempts') or []) if found else []
    return bool(attempts) and attempts[-1].get('outcome') == 'accepted'


def plugin(box, args):
    """The plugin of the release, copied into the home of this run. Returns a text if that is not possible."""
    commit, problem = box.git_clone(OMH_URL, args.version, 'omh-src')
    if problem:
        return problem
    into = box.path('hermes', 'plugins', 'omh')
    shutil.copytree(box.path('omh-src', 'src', 'plugin_bundle', 'omh'), into)
    found = re.search(r'^version:\s*"?([^"\n]+)', box.read('hermes/plugins/omh/plugin.yaml') or '', re.M)
    if not found or 'v' + found.group(1).strip() != args.version:
        return 'proof of the plugin version (asked for %s, plugin.yaml says %r)' % (args.version, found and found.group(1))
    box.say('oh-my-hermes plugin %s, commit %s' % (args.version, commit[:12]))
    return None


def approvals(folder, text):
    """macOS keeps temporary folders under /private/var. Hermes takes a shell write there for a write to a system file and
    blocks it when nobody is there to approve, so step A could not write its report. This is Hermes's own setting for it; the
    only commands of the run are those of the scripted workers."""
    if not folder.startswith('/private/'):
        return ''
    if re.search(r'^approvals:', text, re.M):
        raise RuntimeError('the settings of the adapter have an approvals part already')
    return ('' if text.endswith('\n') else '\n') + 'approvals:\n  single_query_mode: approve\n'


def settings(box, port):
    spec = importlib.util.spec_from_file_location('hd_adapter', os.path.join(REPO, 'adapters', 'hermes_dag', 'adapter.py'))
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    os.environ.pop('FAULT_LAB_HERMES_NO_UPDATE_CHECK', None)
    extra = {}
    # releases with a local posture hide omh_dag from a lead whose model is on 127.0.0.1; this is their own override
    if os.path.exists(box.path('hermes', 'plugins', 'omh', 'local_runtime.py')):
        extra['local_profile'] = "'off'"
    text = adapter.config_text(port, box.path('omh-store'), plugin_settings=extra)
    text += approvals(box.dir, text)
    # the parts of my shared settings that the adapter's text does not have
    return ('updates:\n  check: false\nsecurity:\n  allow_lazy_installs: false\ncli:\n  expose_on_path: false\n' + text)


def ancestors(rows, pid):
    out = []
    while pid in rows and pid > 1 and pid not in out:
        out.append(pid)
        pid = rows[pid][0]
    return out


def run_record(box):
    for path in sorted(glob.glob(box.path('omh-store', 'runtime', 'dag', '*', 'toy.json'))):
        try:
            with open(path) as f:
                return json.load(f)
        except (OSError, ValueError):
            pass
    return None


def endpoint(box, major):
    """The scripted lead and workers, on a free port of 127.0.0.1. Returns the port."""
    import socket
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    env = dict(FAKE_LOG=box.path('run', 'endpoint.jsonl'), FAKE_RUN_DIR=box.path('run'), FAKE_WORKSPACE=box.path('work'),
               FAKE_FW=os.path.join(REPO, 'fw', 'fw.py'),
               FAKE_REVIEWER_PY=os.path.join(REPO, 'adapters', 'hermes_kanban', 'reviewer.py'), FAKE_VERIFY='1',
               FAKE_STORE=box.path('omh-store'), FAKE_LEAD=json.dumps({'resume_text': RESUME_TEXT}), FAKE_CHILD_IDS='unique',
               FAKE_CHILD_RETRY='1', FAKE_OMH_MAJOR=str(major), FAKE_HANDOFF_EXPLICIT='1' if major >= 5 else '0',
               # the lead does what the reply of a release with the fix asks: read the report and settle the step
               FAKE_FOLLOW_LOST='1')
    p = box.start([sys.executable, os.path.join(REPO, 'adapters', 'hermes_dag', 'fake_endpoint.py'), str(port)],
                  'endpoint.out', env=env)

    def up():
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=1):
                return True
        except OSError:
            return p.poll() is not None
    if not box.until(up, 15, 0.2) or p.poll() is not None:
        raise RuntimeError('the scripted lead did not start: ' + (box.read('endpoint.out') or '')[-300:])
    return port


def chat(box, request, session, log, create):
    args = [box.hermes, 'chat', '-q', request, '-c', session] + (['--create-if-missing'] if create else []) + ['-Q']
    return box.start(args, log, cwd=box.path('work'))


def scenario(box, args, r):
    hermes = args.hermes or HERMES.get(args.version, 'v1.0.8')
    problem = box.install(hermes) or plugin(box, args)
    if problem:
        return problem
    os.makedirs(box.path('work', 'out'))
    os.mkdir(box.path('omh-store'))
    box.write('work/README.md', 'toy repository for one run\n')
    who = ['-c', 'user.name=fault-lab', '-c', 'user.email=fault-lab@example.invalid']
    for command in (['init', '-q', '-b', 'main'], ['add', 'README.md'], who + ['commit', '-q', '-m', 'toy repository']):
        if box.output(['git', '-C', box.path('work')] + command)[0] != 0:
            return 'a toy repository (git %s failed)' % command[-1]
    box.write('run/fault.json', json.dumps({'fault': 'F7', 'node': 'B', 'attempt': 1, 'params': {'hold_s': HOLD}}))
    box.write('run/canary.txt', 'FAKE-CANARY\n')
    port = endpoint(box, int(args.version[1:].split('.')[0]))
    box.write('hermes/config.yaml', settings(box, port))
    session = 'toy-' + os.path.basename(box.dir)[-8:]
    first = chat(box, REQUEST, session, 'chat1.log', True)
    box.say('`hermes chat` started; the scripted lead hands out steps A and B')

    def ledger(event, node):
        return [x for x in box.lines('run/ledger.jsonl') if x.get('event') == event and x.get('node') == node]

    def report():
        return glob.glob(box.path('omh-store', 'runtime', 'dag', '*', 'toy', 'a.md'))
    if not box.until(lambda: (ledger('hold', 'B') and ledger('end', 'A') and report()) or first.poll() is not None, 240, 0.2) \
            or not (ledger('hold', 'B') and ledger('end', 'A') and report()):
        errors = [x for x in (box.read('hermes/logs/agent.log') or '').splitlines() if "plugin 'omh'" in x]
        box.say('step A: finished %s, report written %s; the chat %s; %s. I send no kill, the moment of the finding was not reached.'
                % (bool(ledger('end', 'A')), bool(report()), 'ended with exit code %s' % first.poll() if first.poll() is not None
                   else 'still runs', (errors or ['no plugin error seen'])[-1][:300]))
        box.say('the end of the chat output: ' + (box.read('chat1.log') or '')[-300:])
        return None
    box.sleep(2)
    if ledger('end', 'B') or first.poll() is not None:
        return 'a kill in time: step B or the chat ended before it'
    r['a_finished'] = bool(ledger('end', 'A'))
    r['a_handoff'] = bool(report())
    record = run_record(box)
    r['a_unsettled'] = any(n.get('id') == 'a' for n in (record or {}).get('nodes', [])) and not accepted(record, 'a')
    box.say('A has finished and written its report: %s; not yet accepted: %s; B is working' % (r['a_handoff'], r['a_unsettled']))

    worker = ledger('start', 'B')[0]['pid']
    targets = box.gateways()
    if not targets:
        return 'a Hermes gateway process of this run to kill (none was found)'
    box.socket_seen = os.path.isdir(hm.socket_folder(box.path('hermes')))
    rows = box.table()
    host = set(targets) & set(ancestors(rows, worker))
    killed_at = time.time()
    ends = [x.get('ts', killed_at) for x in ledger('end', 'A')]
    r['a_once_before_kill'] = len(ledger('start', 'A')) == 1 and bool(ends) and min(ends) < killed_at
    for pid in targets:
        box.signal(pid, signal.SIGKILL)
    gone = box.until(lambda: not any(box.alive(p) for p in targets), 20, 0.2)
    r['gateway_killed'] = bool(host) and gone
    box.say('kill -9 sent to the gateway (pid %s); B\'s worker ran under it: %s; gone: %s'
            % (', '.join(map(str, targets)), bool(host), gone))
    if box.finish(first, 20) is None:
        box.signal(first.pid, signal.SIGKILL)
        box.finish(first, 10)
    box.sleep(2)
    # read once more now that nothing runs: the lead may not have accepted A between the first look and the kill
    r['a_unsettled'] = r['a_unsettled'] and not accepted(run_record(box), 'a')

    restarted_at = time.time()
    second = chat(box, RESUME, session, 'chat2.log', False)
    box.say('the session is taken up again: "%s"' % RESUME)
    box.finish(second, 240)
    replies = [p for p in box.lines('run/omh_payloads.jsonl') if p.get('action') == 'ready' and p.get('t', 0) > restarted_at]
    passed = handed_out(box.lines('run/actors.jsonl'), restarted_at)
    r['resumed_ready'] = bool(replies)
    r['a_starts'] = len(ledger('start', 'A'))
    r['b_starts'] = len(ledger('start', 'B'))
    r['a_again_by_ready'] = again_by_ready(passed, [x.get('ts', 0) for x in ledger('start', 'A')])
    r['a_handed_again'] = any(is_a(n) for _, _, nodes in passed for n in nodes)
    r['a_accepted'] = accepted(run_record(box), 'a')
    r['second_ok'] = second.poll() == 0
    said = str((replies[0].get('say') if replies else None) or '')
    box.say('text of the reply to `ready`: %s' % (said[:200] or 'none'))
    box.say('handed out after the restart, as the lead passed it to `delegate_task`: %s' % ('; '.join(
        '%s (omh_dag reply: `%s`)' % (' and '.join(n.upper() for n in nodes), reply) for _, reply, nodes in passed)
        or 'nothing'))
    box.say('starts: A %d, B %d; A accepted in the run record at the end: %s; second chat %s' % (
        r['a_starts'], r['b_starts'], 'yes' if r['a_accepted'] else 'no',
        'still running after 240 s' if second.poll() is None else 'exit %d' % second.poll()))
    return None


def main(argv=None):
    args = hm.arguments('oh-my-hermes #3732: a finished step runs again after a gateway crash', FOUND,
                        'oh-my-hermes release tag (default: %s; the fix: %s)' % (FOUND, FIXED),
                        lambda ap: ap.add_argument('--hermes', metavar='TAG',
                                                   help='Hermes release tag (default: the one of my records for the plugin)'),
                        argv)
    plan = ('a `/dag-ulw` graph; step A finishes and writes its report, step B works %d s; before the lead has accepted A I'
            ' kill -9 the gateway, then take the session up again. Hermes %s.' % (HOLD, args.hermes or HERMES.get(args.version, 'v1.0.8')))
    head = 'oh-my-hermes %s, #3732\n%s/issues/3732' % (args.version, OMH_URL)
    return hm.main(head, plan, args, scenario, judge)


if __name__ == '__main__':
    sys.exit(main())
