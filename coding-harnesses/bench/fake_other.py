"""Pi 1.11.0 and OpenCode 2.6.7 through the same fake Anthropic Messages API: only the tool names and inputs differ."""
from fake_claude import ClaudeFake


class PiFake(ClaudeFake):
    def is_agent(self, tools):
        return 'bash' in tools

    def held_cut(self, data):
        return data.index(b'event: message_delta')  # every block is complete, the reply has not ended

    def tool_input(self, c):
        k = c['op']
        if k == 'shell':
            d = {'command': c['cmd']}
            if c.get('timeout_ms'):
                d['timeout'] = c['timeout_ms'] // 1000
            return 'bash', d
        if k == 'read':
            return 'read', {'path': c['path']}
        if k == 'write':
            return 'write', {'path': c['path'], 'content': c['content']}
        if k == 'edit':
            return 'edit', {'path': c['path'], 'edits': [{'oldText': c['old'], 'newText': c['new']}]}
        raise ValueError(k)


class OpencodeFake(ClaudeFake):
    def is_agent(self, tools):
        return 'shell' in tools

    def held_cut(self, data):
        return data.index(b'event: message_delta')

    def final_texts(self, body):
        """What reached this agent as text: a sub-agent's report shows up here."""
        out = []
        for m in body.get('messages') or []:
            blocks = m.get('content')
            out += [blocks] if isinstance(blocks, str) else \
                [b.get('text', '') for b in blocks or [] if b.get('type') == 'text' and m.get('role') == 'user']
        return '\n'.join(out)

    def tool_input(self, c):
        k = c['op']
        if k == 'shell':
            d = {'command': c['cmd']}
            if c.get('timeout_ms'):
                d['timeout'] = c['timeout_ms']
            return 'shell', d
        if k == 'read':
            return 'read', {'path': c['path']}
        if k == 'write':
            return 'write', {'path': c['path'], 'content': c['content']}
        if k == 'edit':
            return 'edit', {'path': c['path'], 'oldString': c['old'], 'newString': c['new']}
        if k == 'spawn':
            return 'subagent', {'agent': 'general', 'description': 'agent ' + c['agent'], 'prompt': c['prompt']}
        raise ValueError(k)
