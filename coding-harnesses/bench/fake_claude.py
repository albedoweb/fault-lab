"""Fake Anthropic Messages API (POST /v1/messages, streaming). Claude Code tool calls only."""
import hashlib
import json
import uuid

from fake_server import Fake, op_of


def text_of(content):
    if isinstance(content, str):
        return content
    return '\n'.join(b.get('text', '') for b in content or [] if isinstance(b, dict) and b.get('type') == 'text')


def tool_input(c):
    k = c['op']
    if k == 'shell':
        d = {'command': c['cmd'], 'description': 'scripted step'}
        if c.get('timeout_ms'):
            d['timeout'] = c['timeout_ms']
        return 'Bash', d
    if k == 'read':
        return 'Read', {'file_path': c['path']}
    if k == 'write':
        return 'Write', {'file_path': c['path'], 'content': c['content']}
    if k == 'edit':
        return 'Edit', {'file_path': c['path'], 'old_string': c['old'], 'new_string': c['new']}
    if k == 'spawn':
        return 'Agent', {'description': 'agent ' + c['agent'], 'prompt': c['prompt'],
                         'subagent_type': 'general-purpose', 'run_in_background': False}
    raise ValueError(k)


class ClaudeFake(Fake):
    def route(self, method, path):
        if method == 'POST' and path.endswith('/messages'):
            return 'model'
        if method == 'POST' and path.endswith('/count_tokens'):
            return 'count'
        if path in ('/', '/api/hello'):
            return 'probe'
        return 'unexpected'

    def is_agent(self, tools):
        return 'Bash' in tools

    def tool_input(self, c):
        return tool_input(c)

    def parse(self, body):
        calls, texts, byid = [], [], {}
        for m in body.get('messages') or []:
            blocks = m.get('content')
            if isinstance(blocks, str):
                blocks = [{'type': 'text', 'text': blocks}]
            for b in blocks or []:
                if b.get('type') == 'tool_use':
                    cid = b['id'].replace('toolu_', '', 1)
                    byid[b['id']] = {'id': cid, 'op': op_of(cid), 'name': b.get('name'), 'input': b.get('input'),
                                     'output': None}
                    calls.append(byid[b['id']])
                elif b.get('type') == 'tool_result' and b.get('tool_use_id') in byid:
                    mark = '[is_error] ' if b.get('is_error') else ''
                    byid[b['tool_use_id']]['output'] = mark + text_of(b.get('content'))
                elif b.get('type') == 'text' and m.get('role') == 'user':
                    texts.append(b.get('text', ''))
        return calls, texts, [t.get('name') for t in body.get('tools') or []]

    def trim(self, body):
        """The system prompt and tool schemas are the vendor's text: keep only their size and hash."""
        out = dict(body)
        for k in ('system', 'tools'):
            if k in out:
                s = json.dumps(out[k])
                out[k] = {'omitted_chars': len(s), 'sha256': hashlib.sha256(s.encode()).hexdigest()}
                if k == 'tools':
                    out[k]['names'] = [t.get('name') for t in body['tools']]
        for t in body.get('tools') or []:
            if t.get('name') == 'Write':  # does the description still promise a refusal for an unread file?
                out['write_says_unread_fails'] = "haven't Read will fail" in json.dumps(t)
        out.pop('metadata', None)  # carries a device id
        return out

    def render(self, body, reply):
        blocks = [{'type': 'tool_use', 'id': 'toolu_' + c['id'], 'name': self.tool_input(c)[0],
                   'input': self.tool_input(c)[1]}
                  for c in reply['calls']] or [{'type': 'text', 'text': reply['text']}]
        msg = {'id': 'msg_' + uuid.uuid4().hex[:20], 'type': 'message', 'role': 'assistant',
               'model': body.get('model') or 'scripted', 'content': blocks,
               'stop_reason': 'tool_use' if reply['calls'] else 'end_turn', 'stop_sequence': None,
               'usage': {'input_tokens': 1, 'output_tokens': 1}}
        if not body.get('stream'):
            return json.dumps(msg).encode(), 'application/json'
        return sse(msg), 'text/event-stream'


def sse(msg):
    ev = [{'type': 'message_start', 'message': dict(msg, content=[], stop_reason=None)}]
    for i, b in enumerate(msg['content']):
        if b['type'] == 'tool_use':
            start, delta = dict(b, input={}), {'type': 'input_json_delta', 'partial_json': json.dumps(b['input'])}
        else:
            start, delta = {'type': 'text', 'text': ''}, {'type': 'text_delta', 'text': b['text']}
        ev += [{'type': 'content_block_start', 'index': i, 'content_block': start},
               {'type': 'content_block_delta', 'index': i, 'delta': delta},
               {'type': 'content_block_stop', 'index': i}]
    ev += [{'type': 'message_delta', 'delta': {'stop_reason': msg['stop_reason'], 'stop_sequence': None},
            'usage': {'output_tokens': 1}}, {'type': 'message_stop'}]
    return ''.join('event: %s\ndata: %s\n\n' % (e['type'], json.dumps(e)) for e in ev).encode()
