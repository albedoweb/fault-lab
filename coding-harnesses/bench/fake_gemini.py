"""Fake Gemini API (POST .../models/NAME:streamGenerateContent) for Gemini CLI 0.74.1."""
import hashlib
import json

from fake_server import Fake, op_of


def tools_of(body):
    return [d.get('name') for t in body.get('tools') or [] for d in t.get('functionDeclarations') or []]


def call_of(c):
    k = c['op']
    if k == 'shell':
        return 'run_shell_command', {'command': c['cmd'], 'description': 'scripted step'}
    if k == 'read':
        return 'read_file', {'file_path': c['path']}
    if k == 'write':
        return 'write_file', {'file_path': c['path'], 'content': c['content']}
    if k == 'edit':
        return 'replace', {'file_path': c['path'], 'instruction': 'scripted change', 'old_string': c['old'],
                           'new_string': c['new']}
    if k == 'spawn':
        return 'invoke_agent', {'agent_name': 'generalist', 'prompt': c['prompt']}
    raise ValueError(k)


class GeminiFake(Fake):
    count_reply = b'{"totalTokens": 1}'

    def route(self, method, path):
        if method == 'POST' and path.endswith(':streamGenerateContent'):
            return 'model'
        if method == 'POST' and path.endswith(':generateContent'):
            return 'model'
        if method == 'POST' and path.endswith(':countTokens'):
            return 'count'
        return 'unexpected'

    def handle(self, h, method):
        h.gemini_stream = ':streamGenerateContent' in h.path
        self.local.stream = h.gemini_stream
        super().handle(h, method)

    def is_agent(self, tools):
        return 'run_shell_command' in tools

    def parse(self, body):
        calls, texts, open_calls = [], [], []
        for m in body.get('contents') or []:
            for p in m.get('parts') or []:
                if 'functionCall' in p:
                    f = p['functionCall']
                    cid = (f.get('id') or '?').split('__', 1)[-1]  # the CLI prefixes the tool's name
                    if f.get('name') == 'complete_task':
                        continue
                    entry = {'id': cid, 'op': op_of(cid), 'name': f.get('name'), 'input': f.get('args'), 'output': None}
                    calls.append(entry)
                    open_calls.append(entry)
                elif 'functionResponse' in p:
                    f = p['functionResponse']
                    match = [c for c in open_calls if c['id'] == (f.get('id') or '').split('__', 1)[-1]] or \
                        [c for c in open_calls if c['name'] == f.get('name')]
                    if match:
                        match[0]['output'] = json.dumps(f.get('response'))
                        open_calls.remove(match[0])
                elif 'text' in p and m.get('role') == 'user':
                    texts.append(p['text'])
        return calls, texts, tools_of(body)

    def held_cut(self, data):
        return data.rstrip(b'\n').rfind(b'\n\n') + 2  # before the chunk that carries finishReason

    def trim(self, body):
        out = dict(body)
        for k in ('systemInstruction', 'tools'):
            if k in out:
                s = json.dumps(out[k])
                out[k] = {'omitted_chars': len(s), 'sha256': hashlib.sha256(s.encode()).hexdigest()}
                if k == 'tools':
                    out[k]['names'] = tools_of(body)
        return out

    def render(self, body, reply):
        parts = []
        for c in reply['calls']:
            name, args = call_of(c)
            parts.append({'functionCall': {'id': c['id'], 'name': name, 'args': args}})
        if not parts and 'complete_task' in tools_of(body):  # a sub-agent ends by calling this
            parts = [{'functionCall': {'id': 'complete_1', 'name': 'complete_task', 'args': {'result': {'response': reply['text']}}}}]
        parts = parts or [{'text': reply['text']}]
        first = {'candidates': [{'content': {'role': 'model', 'parts': parts}, 'index': 0}]}
        last = {'candidates': [{'content': {'role': 'model', 'parts': []}, 'finishReason': 'STOP', 'index': 0}],
                'usageMetadata': {'promptTokenCount': 1, 'candidatesTokenCount': 1, 'totalTokenCount': 2}}
        if not self.local.stream:
            first['candidates'][0]['finishReason'] = 'STOP'
            return json.dumps(first).encode(), 'application/json'
        return ''.join('data: %s\n\n' % json.dumps(x) for x in (first, last)).encode(), 'text/event-stream'
