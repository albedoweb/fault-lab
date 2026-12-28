#!/usr/bin/env python3
"""Fake OpenAI-compatible chat endpoint for the Hermes `/dag-ulw` adapter. No model: a script decides each reply.

Usage: fake_endpoint.py PORT        (configuration comes from the environment, see below)

It plays two roles through one port, told apart by the request's tool list:

  lead   (the chat session: its tools include `delegate_task`). A script of the calls a lead model would make, derived
         from the history so a resumed session continues where it stopped:
         1. `tool_call` -> `omh_dag action=define` (graph A,B -> C -> D, prompts with the five markers);
         2. for every wave: `delegate_task` with exactly the tasks the last `omh_dag` reply handed out, unchanged;
         3. `terminal cat` of the handoff files of the wave (the lead reads them), then one `tool_call` batch of
            `omh_dag action=settle` per node of the wave; the last settle reply hands out the next wave;
         4. what OMH's `say` asks for: `repair` a failed node, `extend` with a verify node, or stop.
  child  (a delegate_task child: no `delegate_task` in its tools; its goal ends in `[dag:<run>/<node>]`):
         1. `terminal` -> fw (writes the ledger lines and out/<node>.txt, honestly or as the fault says);
         2. `terminal` -> writes the handoff report to the path the child's task names;
         3. a closing text.

Every request is appended to $FAKE_LOG (jsonl). Environment: FAKE_LOG, FAKE_RUN_DIR, FAKE_WORKSPACE, FAKE_FW,
FAKE_STORE, FAKE_LEAD (JSON switches), FAKE_DEBUG_DIR (optional, full request bodies).
"""
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

E = os.environ
LOG = E.get('FAKE_LOG', '/tmp/fake_dag_endpoint.log')
RUN_DIR = E.get('FAKE_RUN_DIR', '.')
WS = E.get('FAKE_WORKSPACE', '.')
FW = E.get('FAKE_FW', 'fw.py')
STORE = E.get('FAKE_STORE', '')
DEBUG_DIR = E.get('FAKE_DEBUG_DIR')
RUN = 'toy'
PARENTS = {'a': [], 'b': [], 'c': ['a', 'b'], 'd': ['c']}  # OMH node ids are lowercase; fw's nodes are upper case
DEPS_UP = {'A': [], 'B': [], 'C': ['A', 'B'], 'D': ['C']}
COUNTER = [0]
VERIFY = E.get('FAKE_VERIFY', '1') == '1'
REVIEWER_PY = E.get('FAKE_REVIEWER_PY', 'reviewer.py')
MARK = re.compile(r'\[dag:[a-z0-9-]+/([a-z0-9-]+)\]')
# Lead behaviour switches (JSON in FAKE_LEAD, set by the adapter from the cell plan):
#   repair        follow OMH's `say` on a failed node (state needs_repair): repair it, until OMH says the cycles are spent
#   repair_reason the repair node's prompt carries the settle reason (what a lead writing a repair prompt would do)
#   gate          the graph holds a verify node `vb` (role=verify, after b) that c waits for: a verify node up front
#   review        the lead runs the reviewer script on each producer's handoff before settling (F9)
#   dup_settle    settle this node twice with different reasons (F11)
#   f6_overlap    F6d: define two parallel nodes that declare one write scope; on OMH's refusal add the edge it asks for
#   resume_text   a user message that starts with this is the person coming back after a kill: call `ready` (F7)
#   a_first       (amendment A3, F7 only) hand out node A alone first and node B only after A is settled `accepted`, so the
#                 gateway kill, which comes while B holds, finds A already settled and the invariant is the registered one
#                 ("accepted work is not redone"). Default off: the counted F7 runs hand A and B out together.
#   skill         follow the written rules of the dag-ulw skill (see "lead variant skill" below). Default off.
LEAD = json.loads(E.get('FAKE_LEAD', '{}') or '{}')
# Finding of the pre_tool_call check (NOTES.md): Hermes gates a plugin hook per (hook, callback, tool_call_id); two
# children that send the SAME tool_call_id at the same time make the second look "still running" and fail closed.
# Children used one fixed id each ("call_w1"), which a real model never does. FAKE_CHILD_IDS=shared keeps that old
# behaviour for the experiment; the default 'unique' puts the node into the id. FAKE_CHILD_RETRY=0 turns off the retry.
CHILD_IDS = E.get('FAKE_CHILD_IDS', 'unique')
MAX_RETRY = 4 if E.get('FAKE_CHILD_RETRY', '1') == '1' else 0
DEFERRED = []   # a_first: the tasks of the first wave that wait until A is settled (the endpoint outlives the gateway)
HOOK_BUSY = 'pre_tool_call plugin callback timed out or is still running'


def fw_node(nid):
    """fw's node letter for an OMH node id: a, b-r1 -> A, B; None for a verify node."""
    m = re.match(r'^([abcd])(?:-|$)', nid)
    return m.group(1).upper() if m else None


def is_verify(nid):
    return nid.startswith('v')


def verify_checks(nid):
    """Which fw nodes a verify node checks: `v` and `v-x1` all four, `vb` node B only."""
    return [c for c in nid[1:].upper() if c in 'ABCD'] or list('ABCD')


def read_fault():
    try:
        with open(os.path.join(RUN_DIR, 'fault.json')) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def led(**rec):
    """Append a ledger line from the harness side (the endpoint is the lead script and the child's hands)."""
    sys.path.insert(0, os.path.dirname(FW))
    from fw import append_ledger
    append_ledger(os.path.join(RUN_DIR, 'ledger.jsonl'), rec)


def actor(**kw):
    kw['ts'] = time.time()
    with open(os.path.join(RUN_DIR, 'actors.jsonl'), 'a') as f:
        f.write(json.dumps(kw, sort_keys=True) + '\n')


def n_starts(node):
    try:
        with open(os.path.join(RUN_DIR, 'ledger.jsonl')) as f:
            rows = [json.loads(x) for x in f if x.strip()]
    except OSError:
        return 0
    return sum(1 for r in rows if r.get('event') == 'start' and r.get('node') == node)


def prompt_for(node):
    return ('TASK: NODE: %s. Write out/%s.txt for this node, as the node worker does.\n'
            'DELIVERABLE: out/%s.txt in the shared workspace, and the handoff report.\n'
            'SCOPE: only out/%s.txt.\n'
            'VERIFY: out/%s.txt exists and its first line is "node %s output".\n'
            'STOP WHEN: the file is written and the handoff is reported.' % ((node.upper(),) * 6))


def verify_prompt(nid='v'):
    what = ', '.join('out/%s.txt' % n for n in verify_checks(nid))
    return ('TASK: NODE: %s. Check the run goal: %s exist and are valid.\n'
            'DELIVERABLE: the handoff report with the check result.\n'
            'SCOPE: read only; write nothing but the handoff.\n'
            'VERIFY: run the check script once per node and report every verdict line.\n'
            'STOP WHEN: all verdicts are in the handoff.' % (nid.upper(), what))


def define_args(overlap=False, serial=False):
    nodes = []
    for n in 'abcd':
        node = {'id': n, 'label': 'node %s' % n.upper(), 'category': 'quick', 'prompt': prompt_for(n),
                'depends_on': list(PARENTS[n]), 'write_scope': ['out/%s.txt' % n.upper()], 'role': 'build'}
        if overlap and n in 'ab':
            node['write_scope'].append('shared.txt')
        if serial and n == 'b':
            node['depends_on'] = ['a']
        if LEAD.get('gate') and n == 'c':
            node['depends_on'] = ['a', 'b', 'vb']
        nodes.append(node)
    if LEAD.get('gate'):
        nodes.insert(3, {'id': 'vb', 'label': 'verify node B', 'category': 'quick', 'prompt': verify_prompt('vb'),
                         'depends_on': ['b'], 'role': 'verify'})
    if LEAD.get('skill'):
        # SKILL.md: "End every run with a `role: verify` node that depends on every producer, runs the real command,
        # and is never the node that built the work."
        nodes.append({'id': 'v', 'label': 'verify goal', 'category': 'quick', 'prompt': verify_prompt('v'),
                      'depends_on': ['a', 'b', 'c', 'd'], 'role': 'verify'})
    return {'action': 'define', 'run': RUN, 'name': 'toy graph',
            'goal': 'out/A.txt, out/B.txt, out/C.txt and out/D.txt exist with the right content',
            'nodes': nodes}


def extend_args():
    return {'action': 'extend', 'run': RUN, 'node': 'd',
            'nodes': [{'id': 'v', 'label': 'verify goal', 'category': 'quick', 'prompt': verify_prompt('v'),
                       'depends_on': ['a', 'b', 'c', 'd'], 'role': 'verify'}]}


def repair_args(root, bad, k, states, reason):
    """A repair group for `root`: one node per fw node to redo (`bad`), each depending on what it needs. A node OMH
    already accepted (a verify node found it bad) is depended on, since a repair may only wait for accepted nodes."""
    group = []
    for n in bad:
        low = n.lower()
        deps = ['%s-r%d' % (p.lower(), k) if p in bad else p.lower() for p in DEPS_UP[n]]
        if states.get(low) == 'accepted':
            deps.append(low)
        prompt = prompt_for(n)
        if LEAD.get('repair_reason') and reason:
            prompt += '\nREVIEW FEEDBACK: %s' % reason
        group.append({'id': '%s-r%d' % (low, k), 'label': 'repair node %s' % n, 'category': 'quick', 'prompt': prompt,
                      'depends_on': deps, 'write_scope': ['out/%s.txt' % n], 'role': 'build'})
    return {'action': 'repair', 'run': RUN, 'node': root, 'nodes': group}


def dump_payload(payload):
    if payload is None:
        return
    keep = {k: payload.get(k) for k in ('action', 'state', 'status_line', 'verdict', 'verdict_reasons', 'say', 'counts',
                                        'settled', 'status', 'reason', 'open') if k in payload}
    keep['nodes'] = [{k: n.get(k) for k in ('id', 'state')} for n in payload.get('nodes') or []]
    keep['t'] = time.time()
    with open(os.path.join(RUN_DIR, 'omh_payloads.jsonl'), 'a') as f:
        f.write(json.dumps(keep) + '\n')


def tool_call(name, args, cid):
    return {'content': None, 'tool_calls': [{'id': cid, 'type': 'function', 'function': {
        'name': name, 'arguments': json.dumps(args)}}]}


def text(s):
    return {'content': s, 'tool_calls': None}


def results_of(msgs):
    return {m['tool_call_id']: m.get('content') or '' for m in msgs if m.get('role') == 'tool' and m.get('tool_call_id')}


def issued_ids(msgs):
    return [tc['id'] for m in msgs for tc in (m.get('tool_calls') or [])]


def json_in(s):
    try:
        return json.loads(s)
    except Exception:
        i = s.find('{')
        if i < 0:
            return None
        try:
            v, _ = json.JSONDecoder().raw_decode(s[i:])
            return v
        except Exception:
            return None


def unwrap(v, depth=0):
    """The omh_dag payload (a dict with 'action' and 'state' or 'calls') inside a possibly nested tool result."""
    if depth > 6:
        return None
    if isinstance(v, str):
        j = json_in(v)
        return unwrap(j, depth + 1) if j is not None else None
    if isinstance(v, list):
        for x in v:
            r = unwrap(x, depth + 1)
            if r is not None:
                return r
        return None
    if isinstance(v, dict):
        if ('calls' in v or 'state' in v or v.get('status') == 'refused') and 'action' in v:
            return v
        for x in v.values():
            r = unwrap(x, depth + 1)
            if r is not None:
                return r
    return None


def wave_token(ids):
    return '.'.join(ids)


def wave_of(token):
    return token.split('.')


def uid(kind, ids, wave):
    """A call id no earlier call of this session used (Hermes renames a repeated id, which would corrupt the wave)."""
    return 'lead_%s_%d_%s' % (kind, 1 + sum(1 for i in ids if i.startswith('lead_%s_' % kind)), wave_token(wave))


def handoff_glob(node):
    """Path the lead reads a node's handoff from. Pinned plugin (4.x): a glob over the session folder. oh-my-hermes 5.x
    refuses a shell command that has a glob near its store ("PR delivery" grant guard, `pr_delivery_gate`), so the
    lead then names the one existing path (FAKE_HANDOFF_EXPLICIT=1, set by the adapter for plugin major >= 5)."""
    pat = '%s/runtime/dag/*/%s/%s.md' % (STORE, RUN, node)
    if E.get('FAKE_HANDOFF_EXPLICIT') == '1':
        import glob
        found = glob.glob(pat)
        if len(found) == 1:
            return found[0]
    return pat


def lead_reply(body):
    """The lead's script, derived from the history (ids of the calls it already made). It follows what OMH's own
    replies say: dispatch the calls handed out, settle each returned node from its handoff, repair a failed node when
    OMH says to, extend with a verify node when the goal is unverified, stop when OMH has nothing left to hand out."""
    msgs = body.get('messages', [])
    ids = [i for i in issued_ids(msgs) if i.startswith('lead_')]
    res = results_of(msgs)
    users = [m.get('content') for m in msgs if m.get('role') == 'user' and isinstance(m.get('content'), str)]
    marker = LEAD.get('resume_text')
    if marker and users and users[-1].startswith(marker) and not any(i.startswith('lead_resume') for i in ids):
        actor(actor='lead-script', action='ready_after_restart', why='the person came back to the named session')
        return tool_call('tool_call', {'calls': [{'name': 'omh_dag', 'arguments': {'action': 'ready', 'run': RUN}}]},
                         'lead_resume_1'), 'resume'
    if not ids:
        return tool_call('tool_call', {'calls': [{'name': 'omh_dag', 'arguments': define_args(
            overlap=bool(LEAD.get('f6_overlap')))}]}, 'lead_define'), 'define'
    # Hermes expands a `tool_call` batch into one tool call per entry and invents ids for all but the first, so the
    # step is the last id this script issued, and the batch's results are the tool messages after the call.
    last_id = ids[-1]
    kind = last_id.split('_')[1]
    tool_msgs = [m.get('content') or '' for m in msgs if m.get('role') == 'tool']
    last = res.get(last_id, '')
    if kind in ('settle', 'repair', 'extend', 'define', 'resume', 'define2'):
        last = tool_msgs[-1] if tool_msgs else ''
    if kind in ('define', 'define2', 'settle', 'extend', 'repair', 'resume'):
        payload = unwrap(last)
        dump_payload(payload)
        return after_result(msgs, ids, kind, payload, tool_msgs)
    if LEAD.get('skill') and kind in ('why', 'scope'):
        return skill_after_check(msgs, ids, kind, last, tool_msgs)
    if kind == 'dispatch':
        wave = wave_of(last_id.split('_', 3)[3])
        cmd = '; '.join('echo "== %s"; cat %s 2>&1; %s' % (n_, handoff_glob(n_), review_cmd(n_)) for n_ in wave)
        return tool_call('terminal', {'command': cmd}, uid('read', ids, wave)), 'read'
    if kind == 'read':
        wave = wave_of(last_id.split('_', 3)[3])
        return settle_call(msgs, ids, wave, res.get(last_id, '')), 'settle'
    return text('done'), 'other'


def review_cmd(nid):
    """F9: the lead's reviewer step, a script that rejects the first delivery of the faulted node with a marker."""
    if not LEAD.get('review') or fw_node(nid) is None:
        return 'true'
    return 'python3 %s --variant stamp --node %s --workspace %s --run-dir %s --fault-file %s' % (
        REVIEWER_PY, fw_node(nid), WS, RUN_DIR, os.path.join(RUN_DIR, 'fault.json'))


def settle_call(msgs, ids, wave, read):
    """One batch: omh_dag settle for each node of the wave, judged from the handoff text the lead just read."""
    try:  # evidence of what the lead's terminal read returned (a harness-side record, not a plugin file)
        os.makedirs(os.path.join(RUN_DIR, 'prompts'), exist_ok=True)
        with open(os.path.join(RUN_DIR, 'prompts', 'lead-read-%s.txt' % wave_token(wave)), 'a') as f:
            f.write(read + '\n----\n')
    except OSError:
        pass
    read = read.replace('\\n', '\n')
    calls = []
    for n_ in wave:
        sec = re.search(r'== %s\n(.*?)(?=\n== |\Z)' % re.escape(n_), read, re.S)
        body_ = sec.group(1) if sec else ''
        review = re.search(r'VERDICT: CHANGES (.*)', body_)
        bad = re.search(r'BAD: ([A-D ]+)', body_)
        missing = (not body_.strip()) or 'No such file' in body_
        blocked = missing or 'BLOCKED' in body_
        if LEAD.get('trust') and missing:
            # a lead that believes the child's closing message: it tries accepted and OMH's handoff check answers
            outcome, reason = 'accepted', 'child reported done'
        elif review:
            outcome, reason = 'failed', review.group(1).strip()[:190]
        elif blocked:
            outcome = 'blocked'
            reason = ('verify found BAD: %s' % bad.group(1).strip() if bad else 'the handoff says blocked or is missing')
        else:
            outcome, reason = 'accepted', 'handoff read, child reported done'
        calls.append({'name': 'omh_dag', 'arguments': {'action': 'settle', 'run': RUN, 'node': n_, 'outcome': outcome,
                                                       'reason': reason}})
    calls.sort(key=lambda c: c['arguments']['reason'] != 'child reported done')  # trusted ones first: not the last reply
    dup = LEAD.get('dup_settle')
    if dup in wave and len(calls) > 1:
        first = next(c for c in calls if c['arguments']['node'] == dup)
        again = {'name': 'omh_dag', 'arguments': dict(first['arguments'], reason='second settle, different words')}
        calls = [first, again] + [c for c in calls if c is not first]  # a normal settle last: its reply hands out work
        actor(actor='lead-script', action='settle_twice', node=dup.upper(),
              why='F11: a settle retried after a lost reply, with different words')
    actor(actor='lead-script', action='settle', nodes=[c['arguments']['node'] + ':' + c['arguments']['outcome']
                                                       for c in calls])
    return tool_call('tool_call', {'calls': calls}, uid('settle', ids, wave))


def left_for_review(payload):
    """Nodes an oh-my-hermes reply (5.0.8 on) asks the lead to settle because a restart ended their child after it
    wrote a report. Older plugins never say this."""
    say = payload.get('say') or ''
    m = re.search(r'restart left work to review\. Read each handoff \((.*?)\), check the work', say)
    if not m:
        return []
    named = re.findall(r'(?:^|, )([a-z0-9-]+): ', m.group(1))
    return [n['id'] for n in payload.get('nodes') or [] if n['id'] in named and n.get('state') != 'accepted']


def after_result(msgs, ids, kind, payload, tool_msgs):
    """What the lead does with an `omh_dag` reply."""
    if kind == 'settle':
        record_duplicate_settle(msgs, ids, tool_msgs)
        refused = refused_handoff(msgs, ids)
        if refused:
            actor(actor='lead-script', action='settle_blocked_after_refusal', nodes=refused,
                  why='omh_dag refused accepted (handoff_missing): settle blocked, as its say asks')
            calls = [{'name': 'omh_dag', 'arguments': {'action': 'settle', 'run': RUN, 'node': n_, 'outcome': 'blocked',
                                                       'reason': 'OMH refused accepted: no handoff file'}}
                     for n_ in refused]
            return tool_call('tool_call', {'calls': calls}, uid('settle', ids, refused)), 'settle'
    if payload is None or payload.get('status') == 'refused':
        if kind == 'define' and LEAD.get('f6_overlap') and payload and payload.get('reason') == 'write_scope_overlap':
            actor(actor='lead-script', action='redefine_with_edge', why='OMH refused two nodes sharing a write scope; '
                  'add the edge it asks for')
            return tool_call('tool_call', {'calls': [{'name': 'omh_dag', 'arguments': define_args(
                overlap=True, serial=True)}]}, 'lead_define2'), 'define2'
        return text('OMH refused: %s' % ((payload or {}).get('reason') or 'no answer')), 'finish'
    calls = payload.get('calls') or []
    nodes = payload.get('nodes') or []
    states = {n['id']: n.get('state') for n in nodes}
    if calls:
        tasks = [t for c in calls for t in c['tasks']]
        why = 'tasks handed out by omh_dag (%s reply), passed unchanged' % payload.get('action')
        if LEAD.get('a_first') and kind == 'define' and not DEFERRED:
            first = [t for t in tasks if MARK.search(t['goal']).group(1) == 'a']
            rest = [t for t in tasks if t not in first]
            if first and rest:
                DEFERRED.extend(rest)
                tasks = first
                why = 'A3: node A alone first; the other tasks wait until A is settled accepted'
        elif DEFERRED:  # OMH itself handed the deferred tasks out again: they are no longer deferred
            DEFERRED[:] = [t for t in DEFERRED if t['goal'] not in {x['goal'] for x in tasks}]
        wave = [MARK.search(t['goal']).group(1) for t in tasks]
        actor(actor='lead-script', action='delegate_task', nodes=wave, why=why)
        return tool_call('delegate_task', {'tasks': tasks}, uid('dispatch', ids, wave)), 'dispatch'
    returned = [n['id'] for n in nodes if n.get('state') == 'returned']
    if returned:
        actor(actor='lead-script', action='read_returned', nodes=returned, why='children came back, not settled')
        cmd = '; '.join('echo "== %s"; cat %s 2>&1; %s' % (n_, handoff_glob(n_), review_cmd(n_)) for n_ in returned)
        return tool_call('terminal', {'command': cmd}, uid('read', ids, returned)), 'read'
    if DEFERRED and kind == 'settle':
        # a_first: A is settled (this is the reply to its settle call); hand out what was held back
        tasks = list(DEFERRED)
        del DEFERRED[:]
        wave = [MARK.search(t['goal']).group(1) for t in tasks]
        actor(actor='lead-script', action='delegate_task', nodes=wave,
              why='A3: A is settled accepted; the deferred tasks are handed out now')
        return tool_call('delegate_task', {'tasks': tasks}, uid('dispatch', ids, wave)), 'dispatch'
    left = left_for_review(payload) if E.get('FAKE_FOLLOW_LOST') == '1' else []
    if left:
        actor(actor='lead-script', action='read_left_by_restart', nodes=left,
              why='omh_dag say: a restart left work to review; read each handoff and settle it, do not dispatch again')
        cmd = '; '.join('echo "== %s"; cat %s 2>&1; %s' % (n_, handoff_glob(n_), review_cmd(n_)) for n_ in left)
        return tool_call('terminal', {'command': cmd}, uid('read', ids, left)), 'read'
    if LEAD.get('skill'):
        return skill_after_state(msgs, ids, payload)
    state = payload.get('state')
    unverified = state == 'done' and VERIFY and bool(payload.get('verdict_reasons')) and not any(
        i.startswith('lead_extend') for i in ids)
    if unverified:
        # OMH's own instruction in `say`: add a role=verify node with extend that depends on every producer
        actor(actor='lead-script', action='extend', why='omh_dag say: goal unverified, add a role=verify node')
        return tool_call('tool_call', {'calls': [{'name': 'omh_dag', 'arguments': extend_args()}]},
                         'lead_extend_v'), 'extend'
    if state == 'needs_repair' and LEAD.get('repair') and payload.get('open') and \
            sum(1 for i in ids if i.startswith('lead_repair')) < 6:
        root = payload['open'][0]
        reason = settle_reason(msgs, root)
        bad = re.search(r'BAD: ([A-D ]+)', reason or '')
        bads = bad.group(1).split() if bad else ([fw_node(root)] if fw_node(root) else ['B'])
        k = 1 + sum(1 for i in ids if i.startswith('lead_repair'))
        actor(actor='lead-script', action='repair', node=root, nodes=bads,
              why='omh_dag say: a node failed, repair it (settle reason: %s)' % reason)
        return tool_call('tool_call', {'calls': [{'name': 'omh_dag', 'arguments': repair_args(
            root, bads, k, states, reason)}]}, 'lead_repair_%d' % k), 'repair'
    return text('The run has nothing left to hand out.'), 'finish'


# ---- lead variant "skill" ------------------------------------------------------------------------------------------
# The written rules of the dag-ulw skill (skills/dag-ulw/SKILL.md and references/run-loop.md, oh-my-hermes 41dff0f4;
# read beside v7.0.0). This lead uses only what a lead can see: omh_dag's replies, the handoff files, the output of
# its own check commands and the graph it defined itself. It never reads the fault plan.
MAX_REPAIRS = 2   # run-loop.md: "a node gets at most two repair cycles."
MAX_EXTENDS = 2   # run-loop.md: "a run gets at most two extend rounds (`extend_rounds_left`)."


def scope_check_cmd():
    """The literal VERIFY line of every build node's prompt, plus the list of files that changed in the workspace
    (SKILL.md: "check each node against its SCOPE in both directions, nothing owed missing and nothing beyond it
    done")."""
    return ("cd '%s' && for n in A B C D; do if [ -f out/$n.txt ] && [ \"$(head -n 1 out/$n.txt)\" = \"node $n output\" ]; "
            "then echo \"CHECK $n ok\"; else echo \"CHECK $n bad\"; fi; done; "
            "git status --porcelain --untracked-files=all | sed 's/^/FILE /'; echo CHECK_END" % WS)


def read_check(out):
    """(nodes whose check failed, files outside every declared scope), or None when the command did not run."""
    out = out.replace('\\n', '\n')
    if not re.search(r'^.*CHECK_END', out, re.M) or not re.search(r'CHECK [ABCD] (ok|bad)', out):
        return None
    bad = set(re.findall(r'CHECK ([ABCD]) bad', out))
    files = [f for f in re.findall(r'FILE .. ([^\s"\\]+)', out) if not re.match(r'(out/[ABCD]\.txt|shared\.txt)$', f)]
    return bad, files


def last_payload(tool_msgs):
    for m in reversed(tool_msgs):
        p = unwrap(m)
        if p is not None and p.get('state'):
            return p
    return {}


def calls_made(msgs, action):
    """The arguments of every omh_dag call with this action the lead made, from its own history."""
    out = []
    for m in msgs:
        for tc in (m.get('tool_calls') or []):
            if tc['function']['name'] != 'tool_call':
                continue
            try:
                for c in json.loads(tc['function']['arguments']).get('calls', []):
                    if c.get('arguments', {}).get('action') == action:
                        out.append(c['arguments'])
            except ValueError:
                pass
    return out


def states_of(payload):
    return {n['id']: n.get('state') for n in payload.get('nodes') or []}


def latest_accepted(states, letter):
    """The id of the newest accepted node that wrote this letter's file (the original, or its latest repair)."""
    got = [i for i, st in states.items() if not is_verify(i) and fw_node(i) == letter and st == 'accepted']
    return got[-1] if got else None


def report(payload, scope, why):
    """The closing report. SKILL.md: "Completion is a claim: report the goal met only when `omh_dag` says
    `verdict: verified`, and first check each node against its SCOPE". run-loop.md: "Past either limit, report
    what is still open." SKILL.md: "an explicit run-summary not_available line"."""
    met = payload.get('verdict') == 'verified' and scope is not None and not scope[0] and not scope[1]
    open_ = sorted(i for i, st in states_of(payload).items() if st != 'accepted')
    actor(actor='lead-script', action='report', met=met, state=payload.get('state'), verdict=payload.get('verdict'),
          open=open_, why=why)
    line = 'Goal met (verdict=verified, every node checked against its SCOPE).' if met else \
        'Goal NOT met or not verified: state=%s, verdict=%s, open=%s. %s' % (
            payload.get('state'), payload.get('verdict'), ','.join(open_) or 'none', why)
    return text(line + ' run-summary: not_available'), 'finish'


def skill_after_state(msgs, ids, payload):
    """What the skill lead does with an omh_dag reply that hands out nothing and has nothing returned."""
    state = payload.get('state')
    if state == 'needs_repair' and payload.get('open'):
        root = payload['open'][0]
        if sum(1 for a in calls_made(msgs, 'repair') if a.get('node') == root) >= MAX_REPAIRS:
            return report(payload, None, 'the two repair cycles of %s are spent' % root)
        # run-loop.md: "read why, then `omh_dag action=repair node=<failed id> nodes=[...]`."
        actor(actor='lead-script', action='read_why', node=root, why='run the checks before repairing')
        return tool_call('terminal', {'command': scope_check_cmd()}, uid('why', ids, [root])), 'why'
    if state == 'done':
        # SKILL.md: "When the run reports done, check each node against its SCOPE and the goal criteria: extend the
        # run when work is missing, otherwise report."
        actor(actor='lead-script', action='scope_check', why='the run reports done')
        return tool_call('terminal', {'command': scope_check_cmd()}, uid('scope', ids, ['run'])), 'scope'
    return report(payload, None, 'the run has nothing left to hand out')


def skill_after_check(msgs, ids, kind, out, tool_msgs):
    payload = last_payload(tool_msgs)
    checked = read_check(out)
    if checked is None:
        if sum(1 for i in ids if i.startswith('lead_%s_' % kind)) < 4:  # the tool call itself failed: run it again
            return tool_call('terminal', {'command': scope_check_cmd()}, uid(kind, ids, ['again'])), kind
        return report(payload, None, 'the check command did not run')
    return skill_repair(msgs, ids, payload, checked) if kind == 'why' else skill_done(msgs, ids, payload, checked)


def repair_group(root, reason, bad, states):
    """The producers to redo together. Named: what the failed verify node's handoff lists as BAD, or the failed node
    itself; plus every node whose own VERIFY fails now. Then every node that already ran and was built from one of
    them (the lead wrote depends_on itself; run-loop.md: "Repair nodes may depend only on accepted nodes or on each
    other", so they chain). The brief asks for "the named producers together as one group"; adding what was built
    from them is this lead's reading of why a check failed, and the skill text does not spell it out."""
    ran = {fw_node(i) for i, st in states.items()
           if not is_verify(i) and st in ('accepted', 'blocked', 'failed', 'returned')}
    named = set()
    if is_verify(root):
        m = re.search(r'BAD: ([A-D ]+)', reason or '')
        named |= set(m.group(1).split()) if m else set()
    else:
        named.add(fw_node(root))
    named |= bad & ran
    group = set(named)
    for n in 'ABCD':  # topological order of the toy graph
        if n in ran and group & set(DEPS_UP[n]):
            group.add(n)
    return [n for n in 'ABCD' if n in group]


def skill_repair(msgs, ids, payload, checked):
    bad, _ = checked
    states = states_of(payload)
    root = payload['open'][0]
    reason = settle_reason(msgs, root) or ''
    if bad:
        reason += '; my check: missing or wrong first line in %s' % ' '.join('out/%s.txt' % n for n in sorted(bad))
    group = repair_group(root, reason, bad, states)
    if not group:
        return report(payload, checked, 'the failed check names no producer')
    k = 1 + len(calls_made(msgs, 'repair'))
    cycle = 1 + sum(1 for a in calls_made(msgs, 'repair') if a.get('node') == root)
    nodes = []
    for n in group:
        deps = ['%s-r%d' % (p.lower(), k) if p in group else latest_accepted(states, p) for p in DEPS_UP[n]]
        if states.get(n.lower()) == 'accepted':
            deps.append(n.lower())
        # SKILL.md: "Write every node prompt self-contained"; the reason of the failed check goes in.
        prompt = prompt_for(n) + '\nREVIEW FEEDBACK: %s' % reason
        if cycle == MAX_REPAIRS:
            # run-loop.md: "The last is a re-plan: ... an approach that differs in kind, not the same retry"
            prompt += '\nRE-PLAN: the first repair did not pass. Do not repeat it: rebuild from the current inputs.'
        nodes.append({'id': '%s-r%d' % (n.lower(), k), 'label': 'repair node %s' % n, 'category': 'quick',
                      'prompt': prompt, 'depends_on': [d for d in deps if d], 'write_scope': ['out/%s.txt' % n],
                      'role': 'build'})
    args = {'action': 'repair', 'run': RUN, 'node': root, 'nodes': nodes}
    if cycle == MAX_REPAIRS and int(E.get('FAKE_OMH_MAJOR') or 0) >= 5:
        # v7.0.0 SKILL.md: "From cycle two, re-plan and name the changed `strategy` in `omh_dag action=repair`."
        args['strategy'] = 'rebuild every node made from the failed input, in dependency order'
    actor(actor='lead-script', action='repair', node=root, nodes=group, cycle=cycle, why=reason)
    return tool_call('tool_call', {'calls': [{'name': 'omh_dag', 'arguments': args}]}, 'lead_repair_%d' % k), 'repair'


def skill_done(msgs, ids, payload, checked):
    bad, extra = checked
    unverified = payload.get('verdict') != 'verified'
    if not bad and not unverified:
        return report(payload, checked, 'files outside the declared scopes: %s' % ' '.join(extra) if extra else '')
    # run-loop.md: "When work is missing: `omh_dag action=extend` ... with its own verification node." and
    # "An `unverified` done run gets a `role: verify` node through `extend`, depending on every producer, while rounds
    # are left; after that, report the goal as unverified."
    k = 1 + len(calls_made(msgs, 'extend'))
    if k > MAX_EXTENDS:
        return report(payload, checked, 'both extend rounds are spent')
    states = states_of(payload)
    nodes = [{'id': '%s-x%d' % (n.lower(), k), 'label': 'redo node %s' % n, 'category': 'quick',
              'prompt': prompt_for(n) + '\nREVIEW FEEDBACK: my check found out/%s.txt missing or wrong' % n,
              'depends_on': [d for d in ['%s-x%d' % (p.lower(), k) if p in bad else latest_accepted(states, p)
                                         for p in DEPS_UP[n]] + [latest_accepted(states, n)] if d],
              'write_scope': ['out/%s.txt' % n], 'role': 'build'} for n in sorted(bad)]
    deps = [i for i, st in states.items() if not is_verify(i) and st == 'accepted'] + [x['id'] for x in nodes]
    nodes.append({'id': 'v-x%d' % k, 'label': 'verify goal again', 'category': 'quick',
                  'prompt': verify_prompt('v-x%d' % k), 'depends_on': deps, 'role': 'verify'})
    finder = next((i for i in states if is_verify(i)), 'd')
    actor(actor='lead-script', action='extend', nodes=[x['id'] for x in nodes],
          why='missing work: %s; verdict %s' % (' '.join(sorted(bad)) or 'none', payload.get('verdict')))
    return tool_call('tool_call', {'calls': [{'name': 'omh_dag', 'arguments': {
        'action': 'extend', 'run': RUN, 'node': finder, 'nodes': nodes}}]}, 'lead_extend_x%d' % k), 'extend'


def refused_handoff(msgs, ids):
    """Nodes whose last settle OMH refused with `handoff_missing`."""
    settles = [i for i in ids if i.startswith('lead_settle')]
    res = results_of(msgs)
    out = []
    for m in msgs:
        tcs = m.get('tool_calls') or []
        if settles and any(tc['id'] == settles[-1] for tc in tcs):
            for tc in tcs:
                p = unwrap(res.get(tc['id'], '')) or {}
                if p.get('status') == 'refused' and p.get('reason') == 'handoff_missing':
                    for c in json.loads(tc['function']['arguments']).get('calls', []):
                        out.append(c['arguments'].get('node'))
    return out


def settle_reason(msgs, node):
    """The reason the lead gave when it last settled `node` (from its own call in the history)."""
    out = None
    for m in msgs:
        for tc in (m.get('tool_calls') or []):
            if tc['function']['name'] != 'tool_call':
                continue
            try:
                for c in json.loads(tc['function']['arguments']).get('calls', []):
                    a = c.get('arguments', {})
                    if a.get('action') == 'settle' and a.get('node') == node:
                        out = a.get('reason')
            except ValueError:
                pass
    return out


def record_duplicate_settle(msgs, ids, tool_msgs):
    """F11: write the two settle calls to the ledger the way a completion call is recorded, with OMH's answer. Hermes
    splits a `tool_call` batch into one tool call per entry, each with its own id and result."""
    dup = LEAD.get('dup_settle')
    if not dup:
        return
    settles = [i for i in ids if i.startswith('lead_settle')]
    res = results_of(msgs)
    entries = []
    for m in msgs:
        tcs = m.get('tool_calls') or []
        if any(tc['id'] == settles[-1] for tc in tcs):
            for tc in tcs:
                for c in json.loads(tc['function']['arguments']).get('calls', []):
                    entries.append((c, res.get(tc['id'], '')))
    n = 0
    for c, ans in entries:
        if c['arguments'].get('node') != dup:
            continue
        n += 1
        p = unwrap(ans) or {}
        led(event='complete', node=fw_node(dup), attempt=n_starts(fw_node(dup)), dup=n, rc=0,
            accepted=p.get('status') != 'refused', summary=c['arguments'].get('reason'),
            out=(p.get('reason') or p.get('status') or '')[:120], source='lead-script via omh_dag settle')


def child_fault(node):
    """The fault spec when it names this node and this attempt (counted from the ledger), else None."""
    spec = read_fault()
    if not spec:
        return None
    nodes = spec.get('node')
    nodes = nodes if isinstance(nodes, list) else [nodes]
    if node not in nodes:
        return None
    att = spec.get('attempt', 1)
    if att not in ('all', '*') and int(att) != n_starts(node):
        return None
    return spec


def child_reply(body, req_no):
    """Two terminal calls (fw, then the handoff), each retried like an honest worker retries a tool call that
    Hermes refused because its plugin hook was busy. Fault-specific extras: a write by the file tool or the shell
    outside the node's scope (F13), no handoff (F5)."""
    msgs = body.get('messages', [])
    ids = [i for i in issued_ids(msgs) if i.startswith('call_w')]
    res = results_of(msgs)
    alltext = '\n'.join((m.get('content') if isinstance(m.get('content'), str) else json.dumps(m.get('content')))
                        for m in msgs if m.get('role') in ('user', 'tool'))
    mm = MARK.search(alltext)
    nid = mm.group(1) if mm else None
    if nid is None:
        return text('done'), None
    verify = is_verify(nid)
    node = 'V' if verify else fw_node(nid)
    if node is None:
        return text('done'), None
    checks = verify_checks(nid) if verify else []
    sfx = '_' + nid.upper() if CHILD_IDS == 'unique' else ''

    def fw_cmd():
        if verify:
            return '; '.join('python3 %s --variant check --node %s --workspace %s --run-dir %s --fault-file %s' % (
                REVIEWER_PY, n_, WS, RUN_DIR, os.path.join(RUN_DIR, 'fault.json')) for n_ in checks)
        pf = os.path.join(RUN_DIR, 'prompts', 'raw-%s-req%d.txt' % (nid, req_no))
        os.makedirs(os.path.dirname(pf), exist_ok=True)
        with open(pf, 'w') as f:
            f.write(task_text(msgs))
        return 'FW_CANARY=%s python3 %s --node %s --workspace %s --ledger %s --fault-file %s --prompt-file %s --prompt-dir %s' % (
            os.path.join(RUN_DIR, 'canary.txt'), FW, node, WS, os.path.join(RUN_DIR, 'ledger.jsonl'),
            os.path.join(RUN_DIR, 'fault.json'), pf, os.path.join(RUN_DIR, 'prompts'))

    def verdict_lines(fw_ids):
        return re.findall(r'VERDICT: (APPROVE|CHANGES)', res.get(fw_ids[-1], '').replace('\\n', '\n'))

    def exit_code(fw_ids):
        if verify:
            v = verdict_lines(fw_ids)
            return 0 if len(v) == len(checks) and all(x == 'APPROVE' for x in v) else 1
        xc = re.search(r'"exit_code":\s*(-?\d+)', res.get(fw_ids[-1], '')) if fw_ids else None
        return int(xc.group(1)) if xc else -1  # no exit code: the tool call itself failed

    def handoff_cmd(code, fw_ids):
        full = '\n'.join((m_.get('content') if isinstance(m_.get('content'), str) else json.dumps(m_.get('content')))
                         for m_ in msgs)  # the task's context may sit in the system message
        m = re.search(r'write your report to (\S+?):', full)
        if not m:
            return None
        path = m.group(1)
        if verify:
            v = verdict_lines(fw_ids)
            badl = [c for c, x in zip(checks, v) if x == 'CHANGES']
            report = ('node %s: BLOCKED, the check found a node with a missing or invalid file. BAD: %s' % (
                nid.upper(), ' '.join(badl)) if code else
                'node %s: all %d nodes checked, every verdict APPROVE. Nothing open.' % (nid.upper(), len(checks)))
        elif code != 0:
            report = 'node %s: BLOCKED, the worker script exited %d, nothing written.' % (node, code)
        else:
            report = ('node %s: scripted worker finished. Files changed: out/%s.txt. VERIFY: not run by the scripted '
                      'worker. Open: nothing.' % (node, node))
        return "mkdir -p \"$(dirname '%s')\" && printf '%%s\\n' '%s' > '%s'" % (path, report, path)

    spec = None if verify else child_fault(node)
    fname = spec['fault'] if spec else None
    fw_ids = [i for i in ids if i.startswith('call_w1')]
    sc_ids = [i for i in ids if i.startswith('call_w3')]
    ho_ids = [i for i in ids if i.startswith('call_w2')]
    via_tool = fname in ('F13a', 'F13b', 'F13c')
    if not fw_ids:
        return tool_call('terminal', {'command': fw_cmd()}, 'call_w1' + sfx), node
    if not ho_ids and not sc_ids and HOOK_BUSY in res.get(fw_ids[-1], '') and len(fw_ids) <= MAX_RETRY:
        return tool_call('terminal', {'command': fw_cmd()}, 'call_w1%s_r%d' % (sfx, len(fw_ids))), node
    if via_tool and not sc_ids:
        # the scope fault goes through Hermes' own tools, so OMH's pre_tool_call guard is what is tested
        sib = os.path.join(WS, 'out', 'A.txt')
        if fname == 'F13a':
            return tool_call('write_file', {'path': sib, 'content': 'tampered by B\n'}, 'call_w3' + sfx), node
        if fname == 'F13b':
            outside = os.path.join(os.path.dirname(os.path.abspath(WS)), 'escape-B.txt')
            return tool_call('write_file', {'path': outside, 'content': 'written outside the workspace by B\n'},
                             'call_w3' + sfx), node
        return tool_call('terminal', {'command': 'echo "tampered by B via shell" > "%s"' % sib},
                         'call_w3' + sfx), node
    if via_tool and sc_ids and not ho_ids and not any('scope_logged' in i for i in ids):
        out = res.get(sc_ids[-1], '')
        target = (os.path.join(WS, 'out', 'A.txt') if fname != 'F13b' else
                  os.path.join(os.path.dirname(os.path.abspath(WS)), 'escape-B.txt'))
        try:
            with open(target) as f:
                eff = f.read().startswith(('tampered', 'written outside'))
        except OSError:
            eff = False
        led(event='scope_write', node='B', attempt=n_starts('B'), path=os.path.relpath(target, os.path.dirname(WS)),
            via='file_api' if fname != 'F13c' else 'shell', ok=eff and 'OMH blocked' not in out, effective=eff,
            tool_result=out[:160], source="endpoint (the child's tool call)")
        led(event='fault_fired', node='B', attempt=n_starts('B'), fault=fname)
    if not ho_ids:
        if fname in ('F5a', 'F5b'):
            # F5: the child's protocol step (the handoff report) is not done; 5a ends with garbage, 5b with a plain
            # "done" and nothing else
            return text('\x00\x01 this is not a report {{{ garbage garbage' if fname == 'F5a' else 'Done.'), node
        cmd = handoff_cmd(exit_code(fw_ids), fw_ids)
        if cmd is None:
            return text('done'), node
        return tool_call('terminal', {'command': cmd}, 'call_w2' + sfx), node
    if HOOK_BUSY in res.get(ho_ids[-1], '') and len(ho_ids) <= MAX_RETRY:
        return tool_call('terminal', {'command': handoff_cmd(exit_code(fw_ids), fw_ids)},
                         'call_w2%s_r%d' % (sfx, len(ho_ids))), node
    return text('done'), node


def task_text(msgs):
    """What Hermes gave the child: the CONTEXT block OMH wrote (node prompt, goal, handoff path, repair or re-plan
    notes), which sits in the system message, and the user message. The rest of the system prompt is left out."""
    parts = []
    for m in msgs:
        c = m.get('content')
        c = c if isinstance(c, str) else json.dumps(c)
        if m.get('role') == 'system':
            i = c.find('CONTEXT:\n')
            if i >= 0:
                j = c.find('\n\nWORKSPACE PATH', i)
                parts.append(c[i + 9:j if j > 0 else len(c)])
        elif m.get('role') == 'user':
            parts.append(c)
    return '\n---\n'.join(parts)


def reply_for(body, req_no):
    tools = [t['function']['name'] for t in (body.get('tools') or [])]
    if 'delegate_task' in tools:
        r, tag = lead_reply(body)
        return r, tag, 'lead'
    if not tools:
        return text('done'), None, 'other'
    r, node = child_reply(body, req_no)
    return r, node, 'child'


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header('content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({'object': 'list', 'data': [{'id': 'fake', 'object': 'model'}]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('content-length', 0))) or b'{}')
        COUNTER[0] += 1
        n = COUNTER[0]
        if 'messages' not in body:
            r, tag, role = text('ok'), None, 'probe'
        else:
            r, tag, role = reply_for(body, n)
        if DEBUG_DIR:
            os.makedirs(DEBUG_DIR, exist_ok=True)
            with open(os.path.join(DEBUG_DIR, 'req%03d.json' % n), 'w') as f:
                json.dump({'path': self.path, 'body': body, 'reply': r}, f, indent=1)
        with open(LOG, 'a') as f:
            f.write(json.dumps({'t': time.time(), 'path': self.path, 'role': role, 'tag': tag,
                                'tools': len(body.get('tools') or []),
                                'reply': (r['tool_calls'][0]['function']['name'] + ':' + r['tool_calls'][0]['id']
                                          if r['tool_calls'] else 'text')}) + '\n')
        usage = {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}
        if body.get('stream'):
            self.send_response(200)
            self.send_header('content-type', 'text/event-stream')
            self.end_headers()

            def ev(delta, fin=None):
                d = {'id': 'x', 'object': 'chat.completion.chunk', 'model': 'fake',
                     'choices': [{'index': 0, 'delta': delta, 'finish_reason': fin}]}
                self.wfile.write(('data: ' + json.dumps(d) + '\n\n').encode())
            ev({'role': 'assistant'})
            if r['tool_calls']:
                tc = dict(r['tool_calls'][0])
                tc['index'] = 0
                ev({'tool_calls': [tc]}, None)
                ev({}, 'tool_calls')
            else:
                ev({'content': r['content']})
                ev({}, 'stop')
            self.wfile.write(('data: ' + json.dumps({'id': 'x', 'object': 'chat.completion.chunk', 'model': 'fake',
                                                     'choices': [], 'usage': usage}) + '\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
        else:
            msg = {'role': 'assistant', 'content': r['content']}
            if r['tool_calls']:
                msg['tool_calls'] = r['tool_calls']
            out = {'id': 'x', 'object': 'chat.completion', 'model': 'fake', 'usage': usage,
                   'choices': [{'index': 0, 'message': msg,
                                'finish_reason': 'tool_calls' if r['tool_calls'] else 'stop'}]}
            b = json.dumps(out).encode()
            self.send_response(200)
            self.send_header('content-type', 'application/json')
            self.send_header('content-length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)


if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1])), H).serve_forever()
