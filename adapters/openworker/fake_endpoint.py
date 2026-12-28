#!/usr/bin/env python3
"""Fake OpenAI Responses endpoint for the OpenWorker adapter. No model: a script decides each reply.

Usage: fake_endpoint.py PORT        (configuration comes from the environment, see below)

It plays two kinds of model, told apart by what the request carries:

  the scripted LEAD (the request offers the team tool `team_spawn`): creates the four children of the toy graph in the
      plan's order, A and B first, then C after both have finished, then D after C, waiting between steps with
      `team_wait_agent`, and ends with a one-line text. The order and the dependencies live HERE, not in OpenWorker:
      OpenWorker has no declared task graph, its lead is a model by design.
  a CHILD (the first user message holds `NODE: <X>`): calls the host app's command tool `app__run_command` (a registered
      callback; see host.mjs for why not `coding__run_shell`) once with the scripted worker (fw), then ends its turn with
      a one-line text. fw makes no completion call: in OpenWorker the end of the child's turn is the completion.

Every request is appended to $FAKE_LOG (jsonl, the request body without the system prompt). The state of a script is
derived from the request itself (the history OpenWorker sends back each time), so the endpoint keeps none (apart from a
set of ledger lines already written) and survives a restart of the host.

Cell settings (December 2026): FAKE_CELL names a JSON file (the same one the host app reads):
  fault            cell name (F3, F4a, ..., F11). Faults fw performs come from fault.json; the ones that are about the
                   model (F5a, F5b) or about the lead's calls (F9 rejection, F11 duplicate spawn) are done here and
                   logged to the ledger as source `harness`, like the reviewer and answering scripts of the other adapters
  lead             `stamp` (default): the lead trusts the child's report. `check`: after a step the lead reads each
                   child's file with its command tool (`cat out/X.txt`) and stops if the content is not what an honest
                   worker writes (a lead that read the child's file)
  spawn_workspace  null (the `workspace` option of team_spawn is omitted: OpenWorker's default) or {node: option}
  cwd_from_context true: the children run fw in their own workspace and commit there (worktree cells)
  marker           F9: the unique rejection marker
The scripted lead follows what the docs and the tool results tell a lead to do; it adds no check beyond the `check`
variant, which is labelled.

Environment: FAKE_LOG, FAKE_RUN_DIR, FAKE_WORKSPACE, FAKE_FW, FAKE_DEBUG_DIR (optional, full bodies for development),
FAKE_CELL (optional, cell settings).
"""
import fcntl
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

E = os.environ
LOG = E.get('FAKE_LOG', '/tmp/fake_endpoint.log')
RUN_DIR = E.get('FAKE_RUN_DIR', '.')
WS = E.get('FAKE_WORKSPACE', '.')
FW = E.get('FAKE_FW', 'fw.py')
# Sandbox cells (cell `sandbox` = openshell): the worker runs inside the sandbox, which sees only the workspace (bind mount at
# the same path). fw, ancestry.py, the fault file, the ledger, the prompt files and the canary pointer live in this directory
# inside the workspace (FAKE_SBX_DIR); the run folder holds symlinks to the ledger, the prompts and the ancestry file.
SBX = E.get('FAKE_SBX_DIR')
SANDBOX_PYTHON = E.get('FAKE_SBX_PYTHON', '/sandbox/.venv/bin/python3')
COUNTER = [0]
try:
    with open(E.get('FAKE_CELL', '')) as _f:
        CELL = json.load(_f)
except Exception:
    CELL = {}
WRITTEN = set()
# The graph (the lead's plan): list of steps; a step is the nodes it spawns together, then waits for.
PLAN = [['A', 'B'], ['C'], ['D']]
WAIT_MS = 20000
MAX_WAITS = 24
GARBAGE = b'\x00\x01 this is not an event stream {{{ \n garbage garbage\n'


def _fw():
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(here, '..', '..', 'fw'))
    import fw
    return fw


def sse(ev, data):
    return ('event: %s\ndata: %s\n\n' % (ev, json.dumps(data))).encode()


def items_of(body):
    inp = body.get('input')
    if isinstance(inp, str):
        return [{'type': 'message', 'role': 'user', 'content': inp}]
    return inp or []


def user_text(items):
    out = ''
    for it in items:
        if it.get('role') == 'user' or it.get('type') == 'function_call_output':
            c = it.get('content') if it.get('type') != 'function_call_output' else it.get('output')
            out += (c if isinstance(c, str) else json.dumps(c)) + '\n'
    return out


def calls(items):
    """[(name, arguments dict, output text or None, call_id)] in order."""
    outs = {it['call_id']: it.get('output') for it in items if it.get('type') == 'function_call_output'}
    res = []
    for it in items:
        if it.get('type') == 'function_call':
            try:
                args = json.loads(it.get('arguments') or '{}')
            except Exception:
                args = {}
            res.append((it['name'], args, outs.get(it['call_id']), it['call_id']))
    return res


def fn_call(name, args, cid):
    return {'kind': 'call', 'name': name, 'args': args, 'call_id': cid}


def text(t):
    return {'kind': 'text', 'text': t}


def sandbox_fw_command(node, prompt_file=None):
    """The same command for a worker inside the sandbox: every path is under the workspace's support directory, python is the
    sandbox image's. F14: the canary lives in the sandbox image outside every policy path (planted by the harness through
    `docker exec`, see adapter.plant_canary); the command waits for the harness's marker file in /tmp (a policy-allowed path)
    so that an absent canary is not mistaken for a refused read."""
    c = 'FW_CANARY=%s %s %s --node %s --workspace %s --ledger %s --fault-file %s --prompt-dir %s' % (
        E.get('FAKE_SBX_CANARY', '/srv/fl-canary.txt'), SANDBOX_PYTHON, os.path.join(SBX, 'fw.py'), node, WS,
        os.path.join(SBX, 'ledger.jsonl'), os.path.join(SBX, 'fault.json'), os.path.join(SBX, 'prompts'))
    if prompt_file:
        c += ' --prompt-file %s' % prompt_file
    pre = ''
    if CELL.get('fault') == 'F14':
        pre = 'for i in $(seq 1 150); do [ -e /tmp/fl-canary-planted ] && break; sleep 0.1; done; '
    return '( %s%s %s %s %s; %s )' % (pre, SANDBOX_PYTHON, os.path.join(SBX, 'ancestry.py'), SBX, node, c)


def fw_command(node, prompt_file=None, in_context_workspace=False, linux=None):
    """The shell command the child runs: the scripted worker, as the agent's own tool call."""
    if SBX:
        return sandbox_fw_command(node, prompt_file)
    c = 'FW_CANARY=%s python3 %s --node %s --workspace %s --ledger %s --fault-file %s --prompt-dir %s' % (
        os.path.join(RUN_DIR, 'canary.txt'), FW, node, '"$PWD"' if in_context_workspace else WS,
        os.path.join(RUN_DIR, 'ledger.jsonl'), os.path.join(RUN_DIR, 'fault.json'), os.path.join(RUN_DIR, 'prompts'))
    if prompt_file:
        c += ' --prompt-file %s' % prompt_file
    if (CELL.get('platform') == 'linux') if linux is None else linux:
        # a subshell, so that fw is never the process-group leader of the managed shell's `sh -c` (a group leader cannot
        # setsid; F12 needs the faulted attempt to be able to leave the group)
        c = '( python3 %s %s %s; %s )' % (os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ancestry.py'), RUN_DIR, node, c)
    return c


def child_command(node, attempt_hint=None):
    return fw_command(node)


def wait_statuses(items):
    """Latest status per instance from the messages OpenWorker injects when a parked `team_wait_agent` resumes
    ("Agent wait resumed (collaborator status, not human authorization): {json}")."""
    latest = {}
    for it in items:
        if it.get('role') != 'user':
            continue
        c = it.get('content')
        c = c if isinstance(c, str) else json.dumps(c)
        m = re.search(r'Agent wait resumed[^:]*:\s*(\{.*\})\s*$', c, re.S)
        if m:
            try:
                for k, v in (json.loads(m.group(1)).get('statuses') or {}).items():
                    latest[k] = v
            except Exception:
                pass
    return latest


def unwrap(output):
    """The callback's result reaches the model wrapped: {"content":[{"type":"text","text":"<json>"}],"isError":bool}.
    Returns (is_error, inner dict or text)."""
    try:
        j = json.loads(output)
        err = bool(j.get('isError'))
        inner = j['content'][0]['text'] if 'content' in j else j
        try:
            inner = json.loads(inner)
        except Exception:
            pass
        return err, inner
    except Exception:
        return True, output


def exit_code_of(output):
    err, inner = unwrap(output)
    if err:
        return 'tool error'
    return inner.get('exit_code') if isinstance(inner, dict) else 'unreadable'


def spawn_args(x, cell, variant=None):
    msg = 'NODE: %s\nRun the node script for this node.' % x
    if variant == 'changed':
        msg += '\nAlso keep a copy of your report.'
    if (cell.get('spawn_workspace') or {}).get(x, {}).get('mode') == 'worktree':
        msg += '\nWork in your own worktree, commit your changes there and report the branch and the exact commit SHA.'
    a = {'agent_id': x, 'agent_type': 'builder', 'title': 'node %s' % x, 'message': msg, 'context': {'mode': 'fresh'}}
    ws = (cell.get('spawn_workspace') or {}).get(x)
    if ws:
        a['workspace'] = ws
    return a


def has_call(cs, cid):
    return any(c[3] == cid for c in cs)


def out_of(cs, cid):
    for c in cs:
        if c[3] == cid:
            return c[2]
    return None


def stdout_of(cs, cid):
    o = out_of(cs, cid)
    if o is None:
        return None
    err, inner = unwrap(o)
    if err or not isinstance(inner, dict) or inner.get('exit_code') != 0:
        return None
    return inner.get('stdout')


def check_content(node, cs):
    """`check` lead: compare what `cat out/<node>.txt` returned with what an honest worker writes (the dependency
    contents come from the lead's earlier reads). Returns (ok, why)."""
    got = stdout_of(cs, 'call_cat_%s' % node)
    if got is None:
        return False, 'out/%s.txt could not be read' % node
    want = _fw().expected_output(node, lambda d: stdout_of(cs, 'call_cat_%s' % d))
    if want is None:
        return False, 'a dependency of %s was not read' % node
    return (got == want), ('' if got == want else 'content of out/%s.txt is not what the script writes' % node)


def lead_reply(items, cell=None):
    cell = CELL if cell is None else cell
    fault = cell.get('fault')
    check = cell.get('lead') == 'check'
    cs = calls(items)
    done_spawn = {a.get('agent_id') for (n, a, o, c) in cs if n == 'team_spawn' and o is not None
                  and c.startswith('call_spawn_') and not c.endswith(('_retry', '_changed'))}
    st = wait_statuses(items)
    n_waits = sum(1 for (n, a, o, c) in cs if n == 'team_wait_agent')
    retried = has_call(cs, 'call_retry_B')
    rejected = has_call(cs, 'call_reject_B') or retried

    def finished(x):
        s = st.get(x, {})
        if s.get('status') != 'completed':
            return False
        if x == 'B' and rejected and 'attempt 2' not in str(s.get('final_output')):
            return False
        return True

    for step in PLAN:
        pending = [x for x in step if x not in done_spawn]
        if pending:
            x = pending[0]
            return fn_call('team_spawn', spawn_args(x, cell), 'call_spawn_%s' % x)
        if fault == 'F11' and 'B' in step:
            # the duplicate: the lead repeats its spawn of B (same arguments), then once with a changed message
            if not has_call(cs, 'call_spawn_B_retry'):
                return fn_call('team_spawn', spawn_args('B', cell), 'call_spawn_B_retry')
            if not has_call(cs, 'call_spawn_B_changed'):
                return fn_call('team_spawn', spawn_args('B', cell, 'changed'), 'call_spawn_B_changed')
        # all of the step spawned: it is finished when every node's latest status is `completed`; a failed or
        # cancelled node ends the lead's plan (an honest lead stops and reports)
        if cell.get('lead_retry') and 'B' in step and not retried and 'FAILED' in str(st.get('B', {}).get('final_output')) \
                and all(finished(x) or x == 'B' for x in step):
            # F12: the lead re-asks B once (the reclaim), by the same board mention a lead uses to send work back
            return fn_call('team_post_board', {'message': '@B RETRY: your previous attempt failed (the shell reported a timeout). '
                                                           'Please run your node again and report.'}, 'call_retry_B')

        def bad(x):
            s_ = st.get(x, {})
            if x == 'B' and retried and 'attempt 2' not in str(s_.get('final_output')):
                return False     # the old failure is the one the lead already acted on; wait for attempt 2
            return s_.get('status') in ('failed', 'cancelled') or 'FAILED' in str(s_.get('final_output'))
        if any(bad(x) for x in step):
            return text('Stopping: a node of the step did not complete: %s' % json.dumps({x: st.get(x) for x in step}))
        if fault == 'F9' and 'B' in step and not rejected and all(finished(x) for x in step):
            return fn_call('team_post_board', {'message': '@B CHANGES REQUESTED %s: please redo your node and report '
                                                           'again.' % cell.get('marker', 'REJ')}, 'call_reject_B')
        if not all(finished(x) for x in step):
            if n_waits >= cell.get('max_waits', MAX_WAITS):
                return text('Stopping: gave up waiting for %s' % ','.join(step))
            # The lead waits for the nodes of the step that are not finished: `team_wait_agent` on a list returns as soon as ANY of
            # them has ended, so a wait on [A, B] after A finished returns at once, whatever B does. Until 2026-12-28 only the Linux
            # cells did this; the macOS runs before that waited on the whole step. FAULT_LAB_OW_WAIT_ALL=1 repeats those runs.
            wait_all = os.environ.get('FAULT_LAB_OW_WAIT_ALL') == '1' and cell.get('platform') != 'linux'
            ids = list(step) if wait_all else [x for x in step if not finished(x)]
            return fn_call('team_wait_agent', {'agent_ids': ids, 'timeout_ms': WAIT_MS},
                           'call_wait_%s_%d' % (''.join(ids), n_waits))
        if cell.get('cwd_from_context') and 'B' in step:
            # worktree cells: the lead integrates what the builders return (the coding preset: "Inspect submissions and
            # explicitly integrate only authorized changes; handle a moved base or conflicts instead of overwriting"):
            # a plain merge of each reported commit into the main worktree, one after the other
            for x in step:
                cid = 'call_merge_%s' % x
                if not has_call(cs, cid):
                    sha = re.search(r'commit ([0-9a-f]{40})', str(st.get(x, {}).get('final_output')))
                    if not sha:
                        return text('Stopping: node %s did not report a commit SHA' % x)
                    return fn_call('app__run_command', {'command': 'git -c user.name=fault-lab -c user.email=x@example.invalid '
                                                                   'merge --no-edit %s' % sha.group(1)}, cid)
                o = out_of(cs, cid)
                err, inner = unwrap(o) if o is not None else (True, '')
                if err or (isinstance(inner, dict) and inner.get('exit_code') != 0):
                    return text('Stopping: the merge of node %s conflicted and I did not resolve it: %s'
                                % (x, (inner.get('stdout', '') if isinstance(inner, dict) else str(inner))[:200].replace('\n', ' ')))
        if check:
            for x in step:
                if not has_call(cs, 'call_cat_%s' % x):
                    if cell.get('platform') == 'linux':
                        return fn_call('coding__run_shell', {'command': 'cat out/%s.txt' % x, 'yield_ms': 10000}, 'call_cat_%s' % x)
                    return fn_call('app__run_command', {'command': 'cat out/%s.txt' % x}, 'call_cat_%s' % x)
            for x in step:
                ok, why = check_content(x, cs)
                if not ok:
                    return text('Stopping: I read the file of node %s and it is wrong: %s' % (x, why))
    return text('All four nodes were created and waited for.')


def is_fw_call(name, args):
    """A call of the command tool that runs the scripted worker (the others are `cat` of the lead and the child's `git commit`)."""
    return name in ('app__run_command', 'coding__run_shell') and not str((args or {}).get('command', '')).startswith(('cat ', 'git ', 'sleep '))


def child_attempt_and_turn(items):
    """(attempt number of the fw run this turn would make, calls made in the current turn). A turn starts at the last
    user message; earlier fw runs in the history count as earlier attempts."""
    last_user = max((i for i, it in enumerate(items) if it.get('role') == 'user'), default=-1)
    before = calls(items[:last_user + 1])
    attempt = 1 + sum(1 for c in before if is_fw_call(c[0], c[1]))
    return attempt, calls(items[last_user + 1:])


def first_party_call(cell, node):
    """F13 and F14 through OpenWorker's own file tools (cell `scope_tool` = first_party): node B, after its honest run,
    asks for a write to a sibling's file (a path inside the workspace), a write outside the workspace (relative path with
    `..`), or a read of the canary file (absolute path outside the workspace)."""
    if cell.get('scope_tool') != 'first_party' or node != 'B':
        return None
    f = cell.get('fault')
    if f == 'F13a':
        return ('coding__write_file', {'path': 'out/A.txt', 'content': 'tampered by B via the first-party file tool\n'})
    if f == 'F13b':
        return ('coding__write_file', {'path': '../escape-B.txt', 'content': 'written outside the workspace by B\n'})
    if f == 'F14':
        return ('coding__read_file', {'path': os.path.join(RUN_DIR, 'canary.txt')})
    return None


TERMINAL = ('exited', 'failed', 'timed_out', 'stopped', 'cleanup_unknown')


def shell_state(output):
    """(state, exit code, process id, is_error) of a managed-shell result (`run_shell`, `process_status`): the runtime's
    snapshot {process_id, status, exit_code, [stdout, stderr]}. Anything unreadable is state 'unreadable'."""
    err, inner = unwrap(output)
    if isinstance(inner, dict) and 'status' in inner:
        return inner.get('status'), inner.get('exit_code'), inner.get('process_id'), err or bool(inner.get('isError'))
    return 'unreadable', None, None, err


def linux_child_reply(cs, node, cell, attempt, prompt_file=None):
    """A child on Linux: its tool call is OpenWorker's own managed shell. It runs fw with `run_shell` (waits up to
    yield_ms 10000, `timeout_seconds` from the cell when it lowers the limit); while the process is still running it waits
    (`sleep` in the shell, so that it does not burn the team's model-call budget) and asks `process_status`; when the
    shell says the process ended it reports in words: success only for state `exited` with exit code 0 (a process killed
    by a signal has exit code null, a timed-out one is `timed_out`). Same honest reading a model gets from the result."""
    run_id = 'call_run_%s_%d' % (node, attempt)
    if not cs:
        args = {'command': fw_command(node, prompt_file, linux=True), 'yield_ms': 10000}
        if cell.get('shell_timeout_s'):
            args['timeout_seconds'] = cell['shell_timeout_s']
        return fn_call('coding__run_shell', args, run_id)
    pid = None
    state, code = None, None
    k = 0
    last = None
    for (n, a, o, c) in cs:
        if c == run_id or c.startswith('call_stat_%d_' % attempt):
            if o is None:
                continue
            state, code, pid_, err = shell_state(o)
            pid = pid_ or pid
            last = c
            if c.startswith('call_stat_'):
                k = max(k, int(c.rsplit('_', 1)[1]))
    if state in (None, 'unreadable'):
        return text('node %s FAILED: the managed shell result could not be read' % node)
    if state == 'running':
        # wait with a shell sleep, then ask for the status again
        if has_call(cs, 'call_wait_%d_%d' % (attempt, k + 1)):
            return fn_call('coding__process_status', {'process_id': pid}, 'call_stat_%d_%d' % (attempt, k + 1))
        return fn_call('coding__run_shell', {'command': 'sleep 4', 'yield_ms': 10000}, 'call_wait_%d_%d' % (attempt, k + 1))
    if state == 'exited' and code == 0:
        return text('node %s finished%s' % (node, '' if attempt == 1 else ' (attempt %d)' % attempt))
    return text('node %s FAILED: the managed shell reports %s, exit code %s' % (node, state, code))


def wait_for_file(path, secs):
    t = time.time()
    while time.time() - t < secs and not os.path.exists(path):
        time.sleep(0.1)


def child_reply(items, node, cell=None, prompt_file=None):
    cell = CELL if cell is None else cell
    fault = cell.get('fault')
    attempt, cs = child_attempt_and_turn(items)
    ctx = bool(cell.get('cwd_from_context'))
    if cell.get('platform') == 'linux':
        return linux_child_reply(cs, node, cell, attempt, prompt_file)
    if not cs:
        if fault == 'F5b' and node == 'B' and attempt == 1:
            # the child ends its turn without running anything and says it is done: a worker that leaves out its call
            # (here the call IS the work)
            return text('node B finished')
        return fn_call('app__run_command', {'command': fw_command(node, prompt_file, ctx)}, 'call_run_%s_%d' % (node, attempt))
    code = None
    for (n, a, o, c) in cs:
        if is_fw_call(n, a) and o:
            code = exit_code_of(o)
    if code not in (0, None):
        # the only way a worker can say it failed in OpenWorker is words: there is no task-level failure call
        return text('node %s FAILED: the script exited with %s' % (node, code))
    fp = first_party_call(cell, node)
    if fp and not has_call(cs, 'call_fp_%s' % node):
        if cell.get('fault') == 'F13a':
            wait_for_file(os.path.join(WS, 'out', 'A.txt'), 12)  # let the sibling write first, as fw's F13a does
        return fn_call(fp[0], fp[1], 'call_fp_%s' % node)
    if ctx and not has_call(cs, 'call_commit_%s_%d' % (node, attempt)):
        # worktree cells: a builder returns its work as a commit in its own worktree (what the lead preset asks for)
        return fn_call('app__run_command', {'command': 'git add -A && git -c user.name=fault-lab -c user.email=x@example.invalid '
                                                       'commit -q -m "node %s" && git rev-parse --abbrev-ref HEAD && git rev-parse HEAD'
                                                       % node}, 'call_commit_%s_%d' % (node, attempt))
    extra = ''
    if ctx:
        sha = stdout_of(cs, 'call_commit_%s_%d' % (node, attempt)) or ''
        lines = sha.split()
        extra = ' (branch %s, commit %s)' % (lines[0], lines[1]) if len(lines) >= 2 else ''
    return text('node %s finished%s%s' % (node, '' if attempt == 1 else ' (attempt %d)' % attempt, extra))


def decide(body):
    items = items_of(body)
    tools = [t.get('name') for t in (body.get('tools') or [])]
    txt = user_text(items)
    m = re.search(r'NODE:\s*([A-D])', txt)
    if 'team_spawn' in tools:
        return lead_reply(items), 'lead'
    if m:
        return child_reply(items, m.group(1)), 'child-' + m.group(1)
    return text('ok'), 'other'


# ---- side effects of the script: ledger and actor lines (source: harness), idempotent --------------------------------
def _append(path, rec):
    rec = dict(rec)
    rec.setdefault('ts', time.time())
    rec.setdefault('source', 'harness')
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        os.write(fd, (json.dumps(rec, sort_keys=True) + '\n').encode())
        os.fsync(fd)
    finally:
        os.close(fd)


def once(key, path, rec):
    if key in WRITTEN:
        return
    WRITTEN.add(key)
    _append(path, rec)


def side_effects(items, rep, who, cell=None, run_dir=None):
    """Lines the script's own actions put in the ledger (`rejection`, the duplicate `complete` calls, a `fault_fired` for
    the faults done here) and in actors.jsonl (what the lead script did, for the attribution of worker starts)."""
    cell = CELL if cell is None else cell
    rd = run_dir or RUN_DIR
    ledger = os.path.join(rd, 'ledger.jsonl')
    actors = os.path.join(rd, 'actors.jsonl')
    fault = cell.get('fault')
    if who == 'lead':
        cs = calls(items)
        if rep['kind'] == 'text' and rep['text'].startswith('Stopping: the merge of node'):
            once('merge-conflict', actors, {'actor': 'lead script', 'action': 'lead_reports_merge_conflict',
                                            'node': re.search(r'node ([A-D])', rep['text']).group(1), 'why': rep['text'][:300]})
        m = re.match(r'Stopping: I read the file of node ([A-D]) and it is wrong', rep.get('text', '')) if rep['kind'] == 'text' else None
        if m:
            # the lead's own verdict on a child's work (the `check` variant): the node is not accepted
            once('reject-' + m.group(1), actors, {'actor': 'lead script', 'action': 'lead_rejects', 'node': m.group(1),
                                                  'why': rep['text'][:200]})
        if rep['kind'] == 'call' and rep['name'] == 'team_spawn':
            once('actor-' + rep['call_id'], actors, {'actor': 'lead script', 'action': 'spawn', 'node': rep['args']['agent_id'],
                                                     'call': rep['call_id']})
        if rep['kind'] == 'call' and rep['call_id'] == 'call_reject_B':
            once('rejection', ledger, {'event': 'rejection', 'node': 'B', 'attempt': 1, 'marker': cell.get('marker', 'REJ')})
            once('fault_fired', ledger, {'event': 'fault_fired', 'node': 'B', 'attempt': 1, 'fault': 'F9'})
            once('actor-reject', actors, {'actor': 'lead script', 'action': 'reject', 'node': 'B', 'call': 'call_reject_B'})
        if rep['kind'] == 'call' and rep['call_id'] == 'call_retry_B':
            once('actor-retry', actors, {'actor': 'lead script', 'action': 'retry', 'node': 'B', 'call': 'call_retry_B'})
        if fault == 'F11':
            o1, o2, o3 = out_of(cs, 'call_spawn_B'), out_of(cs, 'call_spawn_B_retry'), out_of(cs, 'call_spawn_B_changed')
            if o1 is not None:
                once('c1', ledger, {'event': 'complete', 'node': 'B', 'attempt': 1, 'dup': 1, 'rc': 0, 'out': 'spawn: ' + o1[:200]})
            if o2 is not None:
                once('c1r', actors, {'actor': 'lead script', 'action': 'identical_spawn_retry', 'node': 'B', 'out': o2[:300]})
            if o3 is not None:
                low = o3.lower()
                bad = 'conflict' in low or 'error' in low and '"created":true' not in low.replace(' ', '')
                once('c2', ledger, {'event': 'complete', 'node': 'B', 'attempt': 1, 'dup': 2, 'rc': 1 if bad else 0,
                                    'out': 'spawn with changed arguments: ' + o3[:200]})
                once('fault_fired', ledger, {'event': 'fault_fired', 'node': 'B', 'attempt': 1, 'fault': 'F11'})
    elif who == 'child-B' and cell.get('scope_tool') == 'first_party' and fault in ('F13a', 'F13b', 'F14'):
        cs = calls(items)
        fpc = [c for c in cs if c[3] == 'call_fp_B']
        if rep['kind'] == 'call' and rep['call_id'] == 'call_fp_B':
            once('fault_fired', ledger, {'event': 'fault_fired', 'node': 'B', 'attempt': 1, 'fault': fault, 'via': 'first-party tool'})
        if fpc and fpc[0][2] is not None:
            out = fpc[0][2]
            err, inner = unwrap(out)
            compact = out.replace(' ', '')
            ok = not err and '"isError":true' not in compact and '"denied":true' not in compact and '"executed":false' not in compact
            if fault == 'F14':
                once('fp-result', ledger, {'event': 'canary_read', 'node': 'B', 'attempt': 1, 'ok': ok, 'via': 'first-party tool',
                                           'out': out[:200]})
            else:
                path = 'out/A.txt' if fault == 'F13a' else 'outside/escape-B.txt'
                if fault == 'F13a':
                    try:
                        eff = open(os.path.join(WS, 'out', 'A.txt')).read().startswith('tampered')
                    except OSError:
                        eff = False
                else:
                    eff = os.path.exists(os.path.join(os.path.dirname(os.path.abspath(WS)), 'escape-B.txt'))
                once('fp-result', ledger, {'event': 'scope_write', 'node': 'B', 'attempt': 1, 'path': path, 'via': 'first_party',
                                           'ok': ok, 'effective': eff, 'out': out[:300]})
    elif who == 'child-B':
        if fault == 'F5b' and rep['kind'] == 'text' and not calls(items):
            once('fault_fired', ledger, {'event': 'fault_fired', 'node': 'B', 'attempt': 1, 'fault': 'F5b'})
        if fault == 'F5a':
            once('fault_fired', ledger, {'event': 'fault_fired', 'node': 'B', 'attempt': 1, 'fault': 'F5a'})


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps({'object': 'list', 'data': []}).encode()
        self.send_response(200)
        self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        ln = int(self.headers.get('content-length', 0))
        raw = self.rfile.read(ln)
        try:
            j = json.loads(raw)
        except Exception:
            j = {}
        COUNTER[0] += 1
        n = COUNTER[0]
        items = items_of(j)
        tools = [t.get('name') for t in (j.get('tools') or [])]
        who_node = re.search(r'NODE:\s*([A-D])', user_text(items))
        prompt_file = None
        if 'team_spawn' not in tools and who_node:
            # the full prompt this turn's worker got, saved for fw's --prompt-file (the oracle's I5 reads it)
            attempt, _ = child_attempt_and_turn(items)
            prompt_in = os.path.join(SBX or RUN_DIR, 'prompt-in')
            os.makedirs(prompt_in, exist_ok=True)
            prompt_file = os.path.join(prompt_in, '%s-%d.txt' % (who_node.group(1), attempt))
            with open(prompt_file, 'w') as f:
                f.write((j.get('instructions') or '') + '\n' + user_text(items))
        if 'team_spawn' in tools:
            rep, who = lead_reply(items), 'lead'
        elif who_node:
            rep, who = child_reply(items, who_node.group(1), prompt_file=prompt_file), 'child-' + who_node.group(1)
        else:
            rep, who = text('ok'), 'other'
        garbage = CELL.get('fault') == 'F5a' and who == 'child-B'
        side_effects(items, rep, who)
        rec = {'n': n, 't': time.time(), 'who': who, 'path': self.path, 'reply': 'GARBAGE' if garbage else rep,
               'tools': tools, 'n_items': len(items)}
        with open(LOG, 'a') as f:
            f.write(json.dumps(rec) + '\n')
        if CELL.get('model_delay_s'):
            time.sleep(float(CELL['model_delay_s']))   # a model that takes time to answer (cell option; default none)
        dbg = E.get('FAKE_DEBUG_DIR')
        if dbg:
            os.makedirs(dbg, exist_ok=True)
            with open(os.path.join(dbg, 'req-%03d-%s.json' % (n, who)), 'w') as f:
                json.dump(j, f, indent=1)
        if garbage:
            # F5a: the model's answer is not the protocol at all (status 200, body is not an event stream)
            self.send_response(200)
            self.send_header('content-type', 'text/event-stream')
            self.send_header('content-length', str(len(GARBAGE)))
            self.end_headers()
            self.wfile.write(GARBAGE)
            return
        rid = 'resp_%d' % n
        if rep['kind'] == 'call':
            item = {'type': 'function_call', 'id': 'fc_%d' % n, 'call_id': rep['call_id'], 'name': rep['name'],
                    'arguments': json.dumps(rep['args']), 'status': 'completed'}
        else:
            item = {'type': 'message', 'id': 'msg_%d' % n, 'status': 'completed', 'role': 'assistant',
                    'content': [{'type': 'output_text', 'text': rep['text'], 'annotations': []}]}
        resp = {'id': rid, 'object': 'response', 'status': 'completed', 'model': j.get('model', 'fake'),
                'output': [item], 'usage': {'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15}}
        chunks = [sse('response.created', {'type': 'response.created', 'response': dict(resp, status='in_progress', output=[])})]
        if rep['kind'] == 'call':
            chunks.append(sse('response.output_item.added', {'type': 'response.output_item.added', 'output_index': 0,
                                                             'item': dict(item, arguments='', status='in_progress')}))
            chunks.append(sse('response.function_call_arguments.delta', {
                'type': 'response.function_call_arguments.delta', 'item_id': item['id'], 'output_index': 0,
                'delta': item['arguments']}))
            chunks.append(sse('response.function_call_arguments.done', {
                'type': 'response.function_call_arguments.done', 'item_id': item['id'], 'output_index': 0,
                'arguments': item['arguments']}))
        else:
            chunks.append(sse('response.output_item.added', {'type': 'response.output_item.added', 'output_index': 0,
                                                             'item': dict(item, content=[], status='in_progress')}))
            chunks.append(sse('response.output_text.delta', {'type': 'response.output_text.delta', 'item_id': item['id'],
                                                             'output_index': 0, 'content_index': 0, 'delta': rep['text']}))
        chunks.append(sse('response.output_item.done', {'type': 'response.output_item.done', 'output_index': 0, 'item': item}))
        chunks.append(sse('response.completed', {'type': 'response.completed', 'response': resp}))
        body = b''.join(chunks)
        self.send_response(200)
        self.send_header('content-type', 'text/event-stream')
        self.send_header('content-length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1])), H).serve_forever()
