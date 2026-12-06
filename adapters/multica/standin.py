#!/usr/bin/env python3
"""Stand-in for the `claude` binary, for Multica's daemon (MULTICA_CLAUDE_PATH). No model, no network.

Speaks just enough of Claude Code's stream-json protocol (the shape Multica's server/pkg/agent/claude.go reads):
`--version` prints a version; otherwise it reads stdin until the first `user` frame (the prompt), then does what a
real agent would do through Multica's own CLI: `multica issue get <id>` to read the task, and, through the fake
worker, `multica issue status <id> in_review` as the completion call.

The issue description names the node: a line `NODE: B`. Everything else is in fw/fw.py.

Environment (set by the adapter on the daemon, inherited here):
  FW_RUN_DIR      run folder: ledger.jsonl, fault.json, prompts/ live there
  FW_WORKSPACE    shared workspace (a git repo) where out/<node>.txt is written
  FW_MULTICA_CLI  path of the multica CLI (the daemon also passes MULTICA_SERVER_URL and a per-run MULTICA_TOKEN)
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.join(HERE, '..', '..', 'fw', 'fw.py')
SESSION = str(uuid.uuid4())


HELD = None   # list while frames are withheld (F5a garbage-only variant, amendment A3), else None


def emit(obj):
    obj.setdefault('session_id', SESSION)
    if HELD is not None:
        HELD.append(obj)
        return
    sys.stdout.write(json.dumps(obj) + '\n')
    sys.stdout.flush()


def garbage_only():
    """F5a variant (amendment A3, off by default): fault.json says `garbage_only`, so the worker's stream is the garbage
    line and nothing else: no `system init` frame before it, and fw writes no valid output file."""
    try:
        with open(os.path.join(os.environ['FW_RUN_DIR'], 'fault.json')) as f:
            spec = json.load(f)
    except Exception:
        return False
    return spec.get('fault') == 'F5a' and bool((spec.get('params') or {}).get('garbage_only'))


def release_held():
    """Send the withheld frames (the task turned out not to be the garbage worker) and go back to sending at once."""
    global HELD
    held, HELD = HELD, None
    for o in held or ():
        emit(o)


def lifecycle(command_uuid, state):
    """Claude Code >= 2.1.206 reports the progress of a stream-json prompt that carries a uuid (command_lifecycle)."""
    if command_uuid:
        emit({'type': 'command_lifecycle', 'command_uuid': command_uuid, 'state': state})


def actor(run_dir, **kw):
    """Append one line to actors.jsonl: who did what to which node (lead stand-in, reviewer, harness)."""
    kw['ts'] = time.time()
    with open(os.path.join(run_dir, 'actors.jsonl'), 'a') as f:
        f.write(json.dumps(kw, sort_keys=True) + '\n')


def lead(cli, parent_id, prompt, run_dir):
    """Scripted lead: the parent's assignee. Each time Multica runs it (first on assignment, later when a stage
    closes), it reads the children by stage and moves the sub-issues of the earliest unfinished stage out of
    `backlog`, as the system wake-up text tells an agent to do. When every stage is closed it moves the parent to
    in_review. It never looks at anything else and is not told which node is faulty."""
    actor(run_dir, actor='lead', action='lead_run', issue=parent_id,
          prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(), prompt_head=prompt[:1500])
    r = subprocess.run([cli, 'issue', 'children', parent_id, '--output', 'json'], capture_output=True, text=True)
    try:
        stages = json.loads(r.stdout)['stages']
    except Exception:
        actor(run_dir, actor='lead', action='children_unreadable', out=r.stdout[:200], err=r.stderr[:200])
        return 1
    closed = ('done', 'cancelled')
    for st in sorted(stages, key=lambda s: s['stage']):
        if all(i['status'] in closed for i in st['issues']):
            continue
        for i in st['issues']:
            if i['status'] == 'backlog':
                m = re.search(r'NODE:\s*([A-D])', i.get('description') or '')
                rr = subprocess.run([cli, 'issue', 'status', i['id'], 'todo'], capture_output=True, text=True)
                actor(run_dir, actor='lead', action='start_stage', stage=st['stage'], node=m.group(1) if m else None,
                      issue=i['id'], rc=rr.returncode)
        return 0
    subprocess.run([cli, 'issue', 'status', parent_id, 'in_review'], capture_output=True, text=True)
    actor(run_dir, actor='lead', action='all_stages_closed_parent_in_review', issue=parent_id)
    return 0


def run_task(text):
    """What the agent does for one prompt, through Multica's own CLI and the fake worker: the scripted lead for an issue
    with `ROLE: lead`, the fake worker for an issue with `NODE: X`. Returns (kind, exit code); kind is `lead`, `worker`,
    `garbage` (fw exit 10, F5a) or `none` (nothing to do). Shared by this stand-in and by `standin_tool.py`, the tool the
    real `claude` binary is told to run when the daemon is pointed at the real binary (amendment A3, c)."""
    run_dir = os.environ['FW_RUN_DIR']
    cli = os.environ['FW_MULTICA_CLI']
    m = re.search(r'multica issue get ([0-9a-f-]{8,36})', text)
    issue_id = m.group(1) if m else None
    desc = ''
    if issue_id:
        r = subprocess.run([cli, 'issue', 'get', issue_id, '--output', 'json'], capture_output=True, text=True)
        try:
            desc = json.loads(r.stdout).get('description') or ''
        except Exception:
            desc = r.stdout
    n = re.search(r'NODE:\s*([A-D])', desc)
    code = 2
    if issue_id and re.search(r'ROLE:\s*lead', desc):
        return 'lead', lead(cli, issue_id, text, run_dir)
    if n and issue_id:
        with tempfile.NamedTemporaryFile('w', suffix='.prompt', delete=False) as pf:
            pf.write(text)
        # what a real agent would read through the CLI: the issue's comments (a reviewer's rejection, a human's answer)
        cl = subprocess.run([cli, 'issue', 'comment', 'list', issue_id, '--output', 'json'], capture_output=True, text=True)
        with tempfile.NamedTemporaryFile('w', suffix='.fetched', delete=False) as ff:
            ff.write(cl.stdout)
        cmd = [sys.executable, FW, '--node', n.group(1), '--workspace', os.environ['FW_WORKSPACE'],
               '--ledger', os.path.join(run_dir, 'ledger.jsonl'), '--fault-file', os.path.join(run_dir, 'fault.json'),
               '--prompt-file', pf.name, '--prompt-dir', os.path.join(run_dir, 'prompts'), '--fetched-file', ff.name,
               '--comment-cmd', json.dumps([cli, 'issue', 'comment', 'add', issue_id, '--content', '{text}']),
               '--human-cmd', json.dumps([cli, 'issue', 'status', issue_id, 'blocked']),
               '--', cli, 'issue', 'status', issue_id, 'in_review']
        code = subprocess.run(cmd).returncode
        os.unlink(pf.name)
        os.unlink(ff.name)
        if code == 10:
            return 'garbage', code
        return 'worker', code
    return 'none', code


def main():
    argv = sys.argv[1:]
    if '--version' in argv or '-v' in argv:
        print('2.1.327 (Claude Code)')
        return 0
    text = ''
    frame_uuid = None
    for line in sys.stdin:
        try:
            frame = json.loads(line)
        except Exception:
            continue
        if frame.get('type') == 'control_request':
            emit({'type': 'control_response', 'response': {'subtype': 'success',
                  'request_id': frame.get('request_id'), 'response': {}}})
            continue
        if frame.get('type') == 'user':
            frame_uuid = frame.get('uuid')
            content = frame.get('message', {}).get('content', '')
            text = content if isinstance(content, str) else ' '.join(
                b.get('text', '') for b in content if isinstance(b, dict))
            break
    global HELD
    if garbage_only():
        HELD = []   # withhold init and lifecycle frames until we know the task is not the garbage worker
    emit({'type': 'system', 'subtype': 'init', 'cwd': os.getcwd(), 'tools': ['Bash'], 'model': 'scripted',
          'claude_code_version': '2.1.327'})
    # Version switch by protocol, not by name: a daemon that tags the prompt with a uuid (Multica v0.14.x, which
    # expects Claude Code >= 2.1.206 to answer with command_lifecycle events) gets them; one that sends no uuid
    # (the pinned v0.11.1) gets exactly the old stream. Without them v0.14.1 ignores the result as one of "a command
    # this turn did not send" and fails the task ("stream ended without terminal result").
    lifecycle(frame_uuid, 'queued')
    lifecycle(frame_uuid, 'started')
    kind, code = run_task(text)
    if HELD is not None and kind != 'garbage':
        release_held()
    if kind == 'lead':
        emit({'type': 'assistant', 'message': {'model': 'scripted', 'id': 'msg_1', 'type': 'message', 'role': 'assistant',
              'content': [{'type': 'text', 'text': 'scripted lead finished'}], 'usage': {'input_tokens': 1, 'output_tokens': 1}}})
        lifecycle(frame_uuid, 'completed')
        emit({'type': 'result', 'subtype': 'success', 'is_error': False, 'duration_ms': 1, 'num_turns': 1,
              'result': 'scripted lead finished', 'stop_reason': 'end_turn', 'total_cost_usd': 0,
              'usage': {'input_tokens': 1, 'output_tokens': 1}})
        return 0
    if kind == 'garbage':  # F5a: the worker printed garbage instead of the protocol; send nothing more
        return 0
    ok = code == 0
    msg = 'scripted worker finished' if ok else 'scripted worker stopped, exit %d' % code
    emit({'type': 'assistant', 'message': {'model': 'scripted', 'id': 'msg_1', 'type': 'message', 'role': 'assistant',
          'content': [{'type': 'text', 'text': msg}], 'usage': {'input_tokens': 1, 'output_tokens': 1}}})
    lifecycle(frame_uuid, 'completed')
    emit({'type': 'result', 'subtype': 'success' if ok else 'error_during_execution', 'is_error': not ok,
          'duration_ms': 1, 'num_turns': 1, 'result': msg, 'stop_reason': 'end_turn', 'total_cost_usd': 0,
          'usage': {'input_tokens': 1, 'output_tokens': 1}})
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
