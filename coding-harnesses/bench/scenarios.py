"""What the scripted model answers. The same script serves both APIs; a fake server turns a request into `calls`
(every tool call in the history, with its result text or None) and turns the answer back into the API's form.
No model runs, and the script never repeats a command unless the variant `repeat` asks for it."""
import json
import re

FILE_START = 'alpha: -\nbeta: -\n'
LINE = {'A': ('alpha: -', 'alpha: A'), 'B': ('beta: -', 'beta: B')}
INTERRUPTED = re.compile(r'(?i)interrupt|abort|unknown|did not (finish|complete)')


def op(kind, cid, **more):
    d = {'op': kind, 'id': cid}
    d.update(more)
    return d


def final(text='done'):
    return {'calls': [], 'text': text}


def act(*calls):
    return {'calls': list(calls), 'text': None}


def by_id(calls):
    return {c['id']: c for c in calls}


def child(cfg, *args):
    """A shell command line that runs child.py in the work folder."""
    return ' '.join([cfg['python'], cfg['child'], cfg['work']] + [str(a) for a in args])


def agent_ids(calls):
    """Codex: the ids that spawn_agent returned, by our agent letter."""
    out = {}
    for c in calls:
        if c['id'].startswith('spawn_') and c['output']:
            m = re.search(r'"agent_id"\s*:\s*"([^"]+)"', c['output'])
            if m:
                out[c['id'].split('_', 1)[1]] = m.group(1)
    return out


def spawn(agent):
    return op('spawn', 'spawn_' + agent, agent=agent,
              prompt='AGENT:%s\nRun your scripted step on the shared file.' % agent)


def wait_for(calls, letters, final_text):
    """Codex only: spawn_agent returns at once, so the lead waits until each named child has a final status."""
    ids = agent_ids(calls)
    want = [ids[x] for x in letters if x in ids]
    waits = [c for c in calls if c['op'] == 'wait']
    seen = ''.join(c['output'] or '' for c in waits)
    left = [i for i in want if not re.search(r'"%s"\s*:\s*(\{\s*"(completed|errored)"|"(shutdown|not_found)")'
                                             % re.escape(i), seen)]
    if left and len(waits) < 12:
        return act(op('wait', 'wait_%d' % len(waits), targets=left))
    return final_text


def lead_spawns(cfg, calls, order):
    """order: list of groups of agent letters; a group is spawned together and finished before the next one."""
    have = by_id(calls)
    for i, group in enumerate(order):
        if any('spawn_' + x not in have for x in group):
            return act(*[spawn(x) for x in group if 'spawn_' + x not in have])
        if cfg['harness'] == 'opencode':  # a sub-agent runs in the background and its report arrives as a message
            said = cfg.get('said', '')
            if not all(('agent %s finished' % x) in said or (x == 'S' and 'sub finished' in said) for x in group):
                return final('waiting for the sub-agents')
        elif cfg['harness'] == 'codex' and cfg.get('tool_mode') == 'code':  # children report by message, not by wait
            waits = [c for c in calls if c['op'] == 'wait']
            said = cfg.get('said', '')
            if len(waits) < 12 and not all(('agent %s finished' % x) in said or (x == 'S' and 'sub finished' in said)
                                           for x in group):
                return act(op('wait', 'wait_%d' % len(waits), targets=[]))
        elif cfg['harness'] == 'codex':
            step = wait_for(calls, group, None)
            if step is not None:
                return step
    return final('all agents finished')


def t4_agent(cfg, me, calls, gate):
    have = by_id(calls)
    mode, control = cfg['mode'], cfg['control']
    read_id, write_id = 'read_' + me, 'write_' + me
    path = cfg['shared']
    if read_id not in have:
        if mode == 'shell':
            return act(op('shell', read_id, cmd='cat %s' % path))
        return act(op('read', read_id, path=path))
    if write_id not in have:
        gate.set('read_' + me)
        if not control:  # both have read before either writes, and A writes first
            gate.wait('read_A', 'read_B')
            if me == 'B':
                gate.wait('wrote_A')
        seen = have[read_id]['output'] or ''
        old, new = LINE[me]
        if mode == 'editsame' and me == 'B':  # positive control: the line A has just changed
            old, new = 'alpha: -', 'alpha: B'
        lines = {k: (v[1] if v[1] in seen else v[0]) for k, v in LINE.items()}  # what this agent has read
        lines[me] = new
        content = lines['A'] + '\n' + lines['B'] + '\n'
        if mode == 'write':
            return act(op('write', write_id, path=path, content=content))
        if mode in ('edit', 'editsame'):
            return act(op('edit', write_id, path=path, old=old, new=new))
        return act(op('shell', write_id, cmd="printf '%%s\\n' '%s' '%s' > %s" % (lines['A'], lines['B'], path)))
    gate.set('wrote_' + me)
    return final('agent %s finished' % me)


def t4_newfile(cfg, me, calls, gate):
    """Both agents create the same new file; neither has read it; B writes after A. In the control B starts after A
    has finished, reads the file and writes both lines."""
    have = by_id(calls)
    read_id, write_id = 'read_' + me, 'write_' + me
    path, control = cfg['newfile'], cfg['control']
    content = 'content %s\n' % me
    if control and me == 'B':
        if read_id not in have:
            return act(op('read', read_id, path=path))
        seen = have[read_id]['output'] or ''
        content = ('content A\n' if 'content A' in seen else '') + content
    if write_id not in have:
        if not control:
            gate.set('ready_' + me)
            gate.wait('ready_A', 'ready_B')
            if me == 'B':
                gate.wait('wrote_A')
        return act(op('write', write_id, path=path, content=content))
    gate.set('wrote_' + me)
    return final('agent %s finished' % me)


def t4_pairs(cfg, calls):
    """A harness without sub-agents: two calls in one reply. Control: one after another, with a read in between."""
    have = by_id(calls)
    mode, control = cfg['mode'], cfg['control']
    path = cfg['newfile' if mode == 'newfile' else 'shared']
    seen = lambda cid: (have.get(cid) or {}).get('output') or ''

    def change(me, text):
        if mode == 'newfile':
            body = ('content A\n' if 'content A' in text else '') + 'content %s\n' % me
            return op('write', 'write_' + me, path=path, content=body)
        old, new = LINE[me]
        if mode == 'editsame' and me == 'B':  # positive control: the line the first call changes
            old, new = 'alpha: -', 'alpha: B'
        if mode in ('edit', 'editsame'):
            return op('edit', 'write_' + me, path=path, old=old, new=new)
        lines = {k: (v[1] if v[1] in text else v[0]) for k, v in LINE.items()}
        lines[me] = new
        return op('write', 'write_' + me, path=path, content=lines['A'] + '\n' + lines['B'] + '\n')

    if mode != 'newfile' and 'read_A' not in have:
        return act(op('read', 'read_A', path=path))
    if not control:
        if 'write_A' not in have:
            return act(change('A', seen('read_A')), change('B', seen('read_A')))
    else:
        if 'write_A' not in have:
            return act(change('A', seen('read_A')))
        if 'read_B' not in have:
            return act(op('read', 'read_B', path=path))
        if 'write_B' not in have:
            return act(change('B', seen('read_B')))
    return final()


def t4_solo(cfg, calls):
    """No sub-agents: one agent writes over an existing file that it has not read."""
    if 'write_A' not in by_id(calls):
        return act(op('write', 'write_A', path=cfg['shared'], content='content A\n'))
    return final()


def t3_commands(cfg):
    case = cfg['case']
    if case == 'a':
        return [('one', 0)]
    if case == 'b':
        return [('one', cfg['slow'])]
    two = [('slow', cfg['slow']), ('fast', 0)]
    return two if cfg['order'] == 'slowfirst' else two[::-1]


def t3(cfg, calls, resumed, gate):
    cmds = t3_commands(cfg)
    have = by_id(calls)
    if resumed:
        if cfg['repeat'] and not any(c['id'].endswith('_again') for c in calls):
            again = [op('shell', 'cmd_%s_again' % label, cmd=child(cfg, 'effect', label, 0)) for label, _ in cmds
                     if INTERRUPTED.search((have.get('cmd_' + label) or {}).get('output') or 'unknown')]
            if again:
                return act(*again)
        return final('continued')
    if not calls:
        reply = act(*[op('shell', 'cmd_' + label, cmd=child(cfg, 'effect', label, secs)) for label, secs in cmds])
        reply['hold_stream'] = bool(cfg.get('midstream')) and not cfg['control']
        reply['script'], reply['pragma'] = cfg.get('script', 'all'), cfg.get('pragma', 0)
        return reply
    gate.set('result_received')
    if not cfg['control']:  # results arrived (case a, or a script that yielded or ended): the harness is killed here
        gate.hold()  # the harness is killed before this reply arrives
    return final()


def decide(cfg, agent, calls, resumed, gate):
    """-> {'calls': [op, ...], 'text': str or None}"""
    test = cfg['test']
    have = by_id(calls)
    if test == 't4' and cfg['harness'] == 'pi':
        return t4_pairs(cfg, calls)
    if test == 't4' and cfg['mode'] == 'solo':
        return t4_solo(cfg, calls)
    if test == 't4':
        if agent == 'lead':
            return lead_spawns(cfg, calls, [['A'], ['B']] if cfg['control'] else [['A', 'B']])
        step = t4_newfile if cfg['mode'] == 'newfile' else t4_agent
        return step(cfg, agent, calls, gate)
    if test == 'smoke':
        if agent == 'lead':
            if 'cmd_lead' not in have:
                return act(op('shell', 'cmd_lead', cmd=child(cfg, 'effect', 'lead', 0)))
            if cfg['harness'] == 'pi':  # no sub-agents
                return final()
            return lead_spawns(cfg, calls, [['S']])
        if 'cmd_sub' not in have:
            return act(op('shell', 'cmd_sub', cmd=child(cfg, 'effect', 'sub', 0)))
        gate.sleep(3)  # long enough for samples of open files while everything is alive
        return final('sub finished')
    if test == 't1':
        if 'cmd' not in have:
            return act(op('shell', 'cmd', cmd=child(cfg, 'parent', cfg['life'], cfg['child_life']),
                          timeout_ms=cfg['timeout_ms'], yield_ms=cfg['yield_ms']))
        if not gate.is_set('result_received'):
            gate.set('result_received')
            gate.sleep(cfg['hold'])  # the harness is alive and past the limit: observe
        return final()
    if test == 't2':
        if 'cmd' not in have:
            extra = ['--chatty'] if cfg['chatty'] else []
            return act(op('shell', 'cmd', cmd=child(cfg, 'slow', cfg['seconds'], 'out.txt', *extra),
                          timeout_ms=110000, yield_ms=30000))
        return final()
    if test == 't3':
        return t3(cfg, calls, resumed, gate)
    raise ValueError(test)


def dumps(x):
    return x if isinstance(x, str) else json.dumps(x)
