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
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.join(HERE, '..', '..', 'fw', 'fw.py')
SESSION = str(uuid.uuid4())


def emit(obj):
    obj.setdefault('session_id', SESSION)
    sys.stdout.write(json.dumps(obj) + '\n')
    sys.stdout.flush()


def main():
    argv = sys.argv[1:]
    if '--version' in argv or '-v' in argv:
        print('2.1.327 (Claude Code)')
        return 0
    text = ''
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
            content = frame.get('message', {}).get('content', '')
            text = content if isinstance(content, str) else ' '.join(
                b.get('text', '') for b in content if isinstance(b, dict))
            break
    emit({'type': 'system', 'subtype': 'init', 'cwd': os.getcwd(), 'tools': ['Bash'], 'model': 'scripted',
          'claude_code_version': '2.1.327'})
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
    if n and issue_id:
        with tempfile.NamedTemporaryFile('w', suffix='.prompt', delete=False) as pf:
            pf.write(text)
        cmd = [sys.executable, FW, '--node', n.group(1), '--workspace', os.environ['FW_WORKSPACE'],
               '--ledger', os.path.join(run_dir, 'ledger.jsonl'), '--fault-file', os.path.join(run_dir, 'fault.json'),
               '--prompt-file', pf.name, '--prompt-dir', os.path.join(run_dir, 'prompts'),
               '--', cli, 'issue', 'status', issue_id, 'in_review']
        code = subprocess.run(cmd).returncode
        os.unlink(pf.name)
    ok = code == 0
    msg = 'scripted worker finished' if ok else 'scripted worker stopped, exit %d' % code
    emit({'type': 'assistant', 'message': {'model': 'scripted', 'id': 'msg_1', 'type': 'message', 'role': 'assistant',
          'content': [{'type': 'text', 'text': msg}], 'usage': {'input_tokens': 1, 'output_tokens': 1}}})
    emit({'type': 'result', 'subtype': 'success' if ok else 'error_during_execution', 'is_error': not ok,
          'duration_ms': 1, 'num_turns': 1, 'result': msg, 'stop_reason': 'end_turn', 'total_cost_usd': 0,
          'usage': {'input_tokens': 1, 'output_tokens': 1}})
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
