"""Fake OpenAI Responses API (POST /v1/responses, streaming). Codex CLI tool calls in direct tool mode. With an unknown
model name Codex offers no apply_patch tool, so the write and edit steps send an `apply_patch` heredoc through
exec_command, which Codex recognises and applies with its own patch code."""
import hashlib
import json
import uuid

from fake_server import MARKER, Fake, op_of


def patch_command(c):
    if c['op'] == 'write':
        body = '*** Add File: %s\n' % c['path'] + ''.join('+%s\n' % x for x in c['content'].splitlines())
    else:
        body = '*** Update File: %s\n@@\n-%s\n+%s\n' % (c['path'], c['old'], c['new'])
    return "apply_patch <<'PATCH'\n*** Begin Patch\n%s*** End Patch\nPATCH" % body


def item_of(c):
    k = c['op']
    ns = None
    if k == 'shell':
        name, args = 'exec_command', {'cmd': c['cmd'], 'yield_time_ms': c.get('yield_ms') or 30000}
    elif k == 'read':
        name, args = 'exec_command', {'cmd': 'cat %s' % c['path']}
    elif k in ('write', 'edit'):
        name, args = 'exec_command', {'cmd': patch_command(c)}
    elif k == 'spawn':
        name, args, ns = 'spawn_agent', {'message': c['prompt']}, 'multi_agent_v1'
    elif k == 'wait':
        name, args, ns = 'wait_agent', {'targets': c['targets'], 'timeout_ms': 30000}, 'multi_agent_v1'
    else:
        raise ValueError(k)
    item = {'type': 'function_call', 'call_id': c['id'], 'name': name, 'arguments': json.dumps(args)}
    if ns:
        item['namespace'] = ns
    return item


def tools_of(body):
    """The tools offered: a field of the request, or (newer models) an `additional_tools` item of the input."""
    out = list(body.get('tools') or [])
    for it in body.get('input') or []:
        if isinstance(it, dict) and it.get('type') == 'additional_tools':
            out += it.get('tools') or []
    return out


def code_mode_items(calls, shape='all', pragma=0):
    """Code mode sends one tool call per reply (parallel_tool_calls is false): commands, reads and patches go into one
    `exec` script, the multi-agent tools are called directly."""
    first = calls[0]
    if first['op'] in ('spawn', 'wait'):
        if first['op'] == 'spawn':
            name, args = 'spawn_agent', {'task_name': 'agent_' + first['agent'].lower(), 'message': first['prompt'],
                                         'fork_turns': 'none'}
        else:
            name, args = 'wait_agent', {'timeout_ms': 30000}
        return [{'type': 'function_call', 'call_id': first['id'], 'namespace': 'collaboration', 'name': name,
                 'arguments': json.dumps(args)}]
    return [{'type': 'custom_tool_call', 'call_id': 'js_' + '+'.join(c['id'] for c in calls), 'name': 'exec',
             'input': script_of(calls, shape, pragma)}]


def script_of(calls, shape='all', pragma=0):
    """Code mode: the JavaScript a model sends to `exec`; several calls of one reply run together in one script."""
    parts = []
    for c in calls:
        item = item_of(c)
        args = json.loads(item['arguments'])
        if c['op'] in ('write', 'edit'):
            parts.append('tools.apply_patch(%s)' % json.dumps(patch_command(c).split('\n', 1)[1].rsplit('\n', 1)[0] + '\n'))
        else:
            parts.append('tools.%s(%s)' % (item['name'], json.dumps(args)))
    head = '// @exec: {"yield_time_ms": %d}\n' % pragma if pragma else ''
    if shape == 'seq':
        return head + ''.join('const r%d = await %s;\n' % (i, x) for i, x in enumerate(parts)) + \
            ''.join('text(r%d);\n' % i for i in range(len(parts)))
    if shape == 'seqtext':
        return head + ''.join('text(await %s);\n' % x for x in parts)
    return head + ('const results = await Promise.all([\n  %s\n]);\n'
                   'for (const r of results) text(r);\n' % ',\n  '.join(parts))


def tool_list(tools):
    out = []
    for t in tools or []:
        if t.get('type') == 'namespace':
            out += ['%s.%s' % (t.get('name'), x.get('name')) for x in t.get('tools') or []]
        else:
            out.append(t.get('name') or t.get('type'))
    return out


class CodexFake(Fake):
    def route(self, method, path):
        if method == 'POST' and path.endswith('/responses'):
            return 'model'
        return 'unexpected'

    def is_agent(self, tools):
        return 'exec_command' in tools or 'functions.exec' in tools

    def marker(self, body, texts):
        """Which agent asks: the mark in what it was given before its first tool call (a sub-agent's task arrives as a
        message item of its own kind in the newer multi-agent form)."""
        found = []
        for it in body.get('input') or []:
            if str(it.get('type', '')).endswith(('_call', '_call_output')):
                break
            if it.get('type') != 'additional_tools' and it.get('role') != 'developer':
                found += MARKER.findall(json.dumps(it))
        return found[-1] if found else 'lead'

    def final_texts(self, body):
        """Everything said to this agent outside its own tool calls: where a sub-agent's final answer shows up."""
        return json.dumps([it for it in body.get('input') or []
                           if not str(it.get('type', '')).endswith(('_call', 'additional_tools'))
                           and it.get('role') != 'developer'])

    def parse(self, body):
        calls, texts, byid = [], [], {}
        for it in body.get('input') or []:
            t = it.get('type')
            if t == 'custom_tool_call':  # code mode: one script may stand for several scripted calls
                for cid in it['call_id'].replace('js_', '', 1).split('+'):
                    entry = {'id': cid, 'op': op_of(cid), 'name': it.get('name'), 'input': it.get('input'),
                             'output': None}
                    byid.setdefault(it['call_id'], []).append(entry)
                    calls.append(entry)
            elif t == 'custom_tool_call_output':
                o = it.get('output')
                o = o if isinstance(o, str) else '\n'.join(b.get('text', '') for b in o or [])
                for entry in byid.get(it.get('call_id'), []):
                    entry['output'] = o if entry['output'] is None else entry['output'] + '\n' + o
            elif t == 'function_call':
                byid[it['call_id']] = {'id': it['call_id'], 'op': op_of(it['call_id']), 'name': it.get('name'),
                                       'input': it.get('arguments'), 'output': None}
                calls.append(byid[it['call_id']])
            elif t == 'function_call_output' and it.get('call_id') in byid:
                o = it.get('output')
                byid[it['call_id']]['output'] = o if isinstance(o, str) else json.dumps(o)
            elif it.get('role') == 'user':
                c = it.get('content')
                texts += [c] if isinstance(c, str) else [x.get('text', '') for x in c or []]
        return calls, texts, tool_list(tools_of(body))

    def trim(self, body):
        out = dict(body)
        for k in ('instructions', 'tools'):
            if k in out:
                s = json.dumps(out[k])
                out[k] = {'omitted_chars': len(s), 'sha256': hashlib.sha256(s.encode()).hexdigest()}
                if k == 'tools':
                    out[k]['names'] = tool_list(body['tools'])
        items = []
        for it in out.get('input') or []:  # the vendor's instructions and tool list, when sent as input items
            if it.get('type') == 'additional_tools' or it.get('role') == 'developer':
                s = json.dumps(it)
                it = {'type': it.get('type'), 'role': it.get('role'), 'omitted_chars': len(s)}
            items.append(it)
        if items:
            out['input'] = items
        out.pop('prompt_cache_key', None)
        out.pop('client_metadata', None)
        return out

    def render(self, body, reply):
        rid = 'resp_' + uuid.uuid4().hex[:20]
        calls = reply['calls']
        if calls and 'functions.exec' in tool_list(tools_of(body)):
            made = code_mode_items(calls, reply.get('script', 'all'), reply.get('pragma', 0))
        else:
            made = [item_of(c) for c in calls]
        items = made or [
            {'type': 'message', 'role': 'assistant', 'id': 'msg_' + rid[5:],
             'content': [{'type': 'output_text', 'text': reply['text']}]}]
        ev = [{'type': 'response.created', 'response': {'id': rid}}]
        ev += [{'type': 'response.output_item.done', 'item': i} for i in items]
        ev.append({'type': 'response.completed', 'response': {
            'id': rid, 'usage': {'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 2}}})
        data = ''.join('event: %s\ndata: %s\n\n' % (e['type'], json.dumps(e)) for e in ev).encode()
        return data, 'text/event-stream'
