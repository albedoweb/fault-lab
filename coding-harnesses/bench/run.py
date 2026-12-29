#!/usr/bin/env python3
"""One run of one test on one harness, against a scripted fake model. See README.md for the tests and pass rules.

    run.py smoke|t1|t2|t3|t4 claude|codex --lab DIR [variant options]
"""
import argparse
import datetime
import glob
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import isolation  # noqa: E402
import procs  # noqa: E402
import scenarios  # noqa: E402
import verdicts_dec29  # noqa: E402
from fake_claude import ClaudeFake  # noqa: E402
from fake_codex import CodexFake  # noqa: E402
from fake_gemini import GeminiFake  # noqa: E402
from fake_other import OpencodeFake, PiFake  # noqa: E402
from fake_server import Sink  # noqa: E402

SYSTEM = ('/usr/', '/System/', '/Library/', '/dev/', '/bin/', '/sbin/', '/private/var/db/', '/private/etc/')


class Run:
    def __init__(self, args):
        self.args = args
        self.lab = os.path.realpath(args.lab)
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        self.id = '%s-%s-%s-%s' % (args.test, args.harness, variant_name(args), stamp)
        self.dir = os.path.join(self.lab, 'runs', self.id)
        self.records = os.path.join(self.dir, 'records')
        self.work = os.path.join(self.dir, 'work')
        self.clean = isolation.sanitizer(self.lab)
        self.lock = threading.Lock()
        self.t0 = time.time()
        self.events, self.known, self.files, self.sockets = [], {}, {}, set()
        self.stop = threading.Event()
        self.current = None

    # -- records
    def write(self, name, obj, mode='a'):
        with self.lock, open(os.path.join(self.records, name), mode) as f:
            f.write(self.clean(json.dumps(obj, sort_keys=True)) + '\n')

    def record(self, stream, obj):
        self.write(stream + '.jsonl', obj)

    def log(self, event, **more):
        e = dict(more, t=round(time.time() - self.t0, 3), event=event)
        self.events.append(e)
        self.record('events', e)

    # -- processes
    def add(self, pid, why, start=None):
        i = procs.info(pid)
        if not i or (start and i['start'] != start) or (pid, i['start']) in self.known:
            return
        self.known[(pid, i['start'])] = why
        self.record('procs', dict(i, t=round(time.time() - self.t0, 3), found=why))

    def discover(self):
        if self.current and self.current.poll() is None:
            self.add(self.current.pid, 'harness')
            for p in procs.group(self.current.pid):
                self.add(p, 'harness group')
        for (pid, start) in list(self.known):
            if procs.same(pid, start):
                for c in procs.children(pid):
                    self.add(c, 'child')
        for e in self.ledger():
            if e['kind'] == 'start':
                self.add(e['pid'], 'ledger:' + e['name'], e['start'])

    def alive(self):
        return [(p, s) for (p, s) in list(self.known) if procs.same(p, s)]

    def lsof(self):
        pids = [str(p) for p, _ in self.alive()]
        if not pids:
            return
        out = subprocess.run(['/usr/sbin/lsof', '-nP', '-w', '-Fpfatn', '-p', ','.join(pids)],
                             capture_output=True, text=True, errors='replace').stdout
        fd, access, kind = '', '', ''
        for line in out.splitlines():
            k, v = line[:1], line[1:]
            if k == 'f':
                fd, access, kind = v, '', ''
            elif k == 'a':
                access = v.strip()
            elif k == 't':
                kind = v
            elif k == 'n' and kind in ('IPv4', 'IPv6'):
                self.sockets.add(v)
            elif k == 'n' and kind in ('REG', 'DIR', 'VREG', 'VDIR'):
                self.files.setdefault(v, set()).add(fd if not fd.isdigit() else (access or '?'))

    def watch(self):
        n = 0
        while not self.stop.is_set():
            self.discover()
            if n % 3 == 0:
                self.lsof()
            n += 1
            self.stop.wait(0.2)

    def ledger(self):
        try:
            with open(os.path.join(self.work, 'ledger.jsonl')) as f:
                return [json.loads(x) for x in f if x.endswith('\n')]
        except OSError:
            return []

    def wait_until(self, cond, limit, what):
        end = time.time() + limit
        while time.time() < end:
            if cond():
                return True
            time.sleep(0.1)
        self.log('wait_timeout', what=what)
        return False

    def beat(self, name):
        try:
            with open(os.path.join(self.work, 'hb-' + name)) as f:
                return float(f.read())
        except (OSError, ValueError):
            return None

    def snapshot(self, label):
        """Which of the test's own processes live now."""
        self.discover()
        state = {e['name']: procs.same(e['pid'], e['start']) for e in self.ledger() if e['kind'] == 'start'}
        self.log('snapshot', label=label, alive=state)
        return state

    # -- harness
    def command(self, resume=False):
        binary = isolation.binary(self.lab, self.args.harness)
        if self.args.harness == 'gemini':
            cmd = [binary, *isolation.node_script(self.lab, 'gemini'), '-m', 'gemini-2.5-pro', '--yolo',
                   '--output-format', 'stream-json']
            cmd += ['--resume', 'latest', '-p', 'Continue.'] if resume else ['-p', 'go']
        elif self.args.harness == 'pi':
            cmd = [binary, isolation.pi_cli(self.lab), '--mode', 'json', '-na', '-ne', '-ns', '-np', '--no-themes', '-nc',
                   '--no-mcp', '--provider', 'fake', '--model', 'fake-model']
            cmd += ['-c', '-p', 'Continue.'] if resume else ['-p', 'go']
        elif self.args.harness == 'opencode':
            cmd = [binary, 'run', '--auto', '--format', 'json', '-m', 'fake/m1']
            if self.args.oc_mode == 'serve':
                cmd += ['--server', 'http://127.0.0.1:%d' % self.oc_port]
            cmd += ['-c', 'Continue.'] if resume else ['go']
        elif self.args.harness == 'claude':
            cmd = [binary, '-p', 'Continue.' if resume else 'go', '--resume' if resume else '--session-id', self.sid,
                   *(['--dangerously-skip-permissions'] if self.args.permission == 'skip' else
                     ['--permission-mode', self.args.permission]),
                   '--output-format', 'stream-json', '--verbose', '--model', self.args.model, '--setting-sources', 'user']
        else:
            cmd = [binary, 'exec', '--skip-git-repo-check', '--json', '-C', self.work]
            cmd += ['resume', '--last', 'Continue.'] if resume else ['go']
        return ['/usr/bin/sandbox-exec', '-f', os.path.join(self.dir, 'sandbox.sb')] + cmd

    def start_server(self, name):
        """OpenCode: the process that owns sessions and tools, on a fixed port that the sandbox allows."""
        cmd = ['/usr/bin/sandbox-exec', '-f', os.path.join(self.dir, 'sandbox.sb'),
               isolation.binary(self.lab, 'opencode'), 'serve', '--port', str(self.oc_port)]
        if self.args.oc_mode == 'service':
            cmd.append('--service')
        self.record('commands', {'phase': name, 'argv': cmd, 'env_names': sorted(self.env)})
        out = open(os.path.join(self.records, name + '-server.raw'), 'ab')
        self.server = subprocess.Popen(cmd, cwd=self.work, env=self.env, stdin=subprocess.DEVNULL, stdout=out,
                                       stderr=out, start_new_session=True)
        i = procs.info(self.server.pid)
        self.server_identity = (self.server.pid, i['start'] if i else None)
        self.add(self.server.pid, 'server')
        self.log('server_start', phase=name, pid=self.server.pid)

        def listening():
            try:
                socket.create_connection(('127.0.0.1', self.oc_port), 0.2).close()
                return True
            except OSError:
                return False
        self.wait_until(listening, 30, 'server listening')
        time.sleep(1.5)  # the service registers itself after it listens

    def start(self, resume=False):
        cmd = self.command(resume)
        name = 'resume' if resume else 'first'
        self.fake.phase = name
        if self.args.harness == 'opencode' and (self.server is None or self.server.poll() is not None):
            before = self.fake.requests
            self.start_server(name)
            if resume:  # does the restarted server go on by itself, before any client asks?
                time.sleep(8)
                self.self_resume = {'requests_to_model_before_any_client': self.fake.requests - before,
                                    'effects': self.effects()}
                self.log('after_restart', **self.self_resume)
        self.record('commands', {'phase': name, 'argv': cmd, 'env_names': sorted(self.env)})
        out = open(os.path.join(self.records, name + '-stdout.raw'), 'wb')
        err = open(os.path.join(self.records, name + '-stderr.raw'), 'wb')
        self.current = subprocess.Popen(cmd, cwd=self.work, env=self.env, stdin=subprocess.DEVNULL, stdout=out,
                                        stderr=err, start_new_session=True)
        i = procs.info(self.current.pid)
        self.identity = (self.current.pid, i['start'] if i else None)
        self.add(self.current.pid, 'harness')
        self.log('harness_start', phase=name, pid=self.current.pid)
        return self.current

    def finish(self, limit):
        try:
            code = self.current.wait(limit)
        except subprocess.TimeoutExpired:
            self.log('harness_timeout', limit=limit)
            procs.safe_kill(*self.identity)
            code = self.current.wait(10)
        self.log('harness_exit', code=code)
        return code

    def rollout_state(self):
        """Codex: what its own session file holds now, by call."""
        out = []
        for path in glob.glob(os.path.join(self.dir, 'cfg', 'sessions', '**', '*.jsonl'), recursive=True):
            with open(path) as f:
                for line in f:
                    if not line.endswith('\n'):
                        continue
                    o = json.loads(line)
                    p = o.get('payload') or {}
                    if p.get('type') == 'item_completed' and p['item'].get('type') == 'CommandExecution':
                        i = p['item']
                        out.append({'written': o.get('timestamp'), 'record': 'CommandExecution', 'status': i.get('status'),
                                    'exit_code': i.get('exit_code'), 'output': i.get('aggregated_output'),
                                    'command_tail': (i.get('command') or [''])[-1].split()[-2:]})
                    elif str(p.get('type', '')).endswith(('_call', '_call_output')) or p.get('type') == 'message' and \
                            'turn_aborted' in json.dumps(p):
                        out.append({'written': o.get('timestamp'), 'record': p.get('type'), 'call_id': p.get('call_id'),
                                    'output': str(p.get('output', ''))[:600]})
        return out

    def session_state(self):
        """Gemini CLI: which command outputs its session files hold now."""
        text = ''
        for path in glob.glob(os.path.join(self.dir, 'home', '.gemini', 'tmp', '**', '*.json*'), recursive=True):
            with open(path, errors='replace') as f:
                text += f.read()
        labels = [x for x, _ in scenarios.t3_commands(self.cfg)]
        return {'bytes': len(text), 'calls': {x: 'cmd_' + x in text for x in labels},
                'output': {x: 'DONE-' + x in text for x in labels}}

    def kill(self, sig=signal.SIGKILL):
        self.discover()
        target = self.identity
        server = self.server is not None and self.server.poll() is None and \
            (self.args.kill == 'server' and sig != signal.SIGINT)  # SIGINT: the user's Ctrl-C goes to the client
        if server:
            target = self.server_identity
        if self.server is not None:
            self.log('kill_target', process='server' if server else 'client', mode=self.args.oc_mode)
        self.log('process_tree', tree=[{'pid': p, 'name': (procs.info(p) or {}).get('name'),
                                        'ppid': (procs.info(p) or {}).get('ppid'), 'args': command_line(p)[-60:]}
                                       for p, s in self.alive()])
        now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds')
        ok = procs.safe_kill(*target, sig=sig)
        self.log('harness_signal', sent=ok, signal=sig.name, utc=now)
        waited = [('server', self.server, self.server_identity)] if target != self.identity else []
        for name, proc, identity in waited + [('harness', self.current, self.identity)]:
            try:
                self.log(name + '_gone', code=proc.wait(20))
            except subprocess.TimeoutExpired:
                self.log(name + '_ignored_signal', signal=sig.name)
                procs.safe_kill(*identity)
                proc.wait(10)
        self.fake.gates.abort.set()
        time.sleep(0.2)
        self.fake.gates.abort.clear()
        return ok

    # -- whole run
    def setup(self):
        os.makedirs(self.dir)
        self.sid = str(uuid.uuid4())
        a = self.args
        work = os.path.join(self.dir, 'work')
        self.cfg = config(a, work, os.path.join(self.dir, 'bin', 'child.py'))
        cls = {'claude': ClaudeFake, 'codex': CodexFake, 'pi': PiFake, 'opencode': OpencodeFake,
               'gemini': GeminiFake}[a.harness]
        self.fake = cls(self.cfg, self.record, self.log)
        self.sink = Sink(self.log)
        isolation.prepare(self.dir, a.harness, self.fake.port,
                          'fake-model' if a.tool_mode == 'direct' else a.codex_model)
        if a.harness == 'gemini':  # the only time limit is on silence, set in the config
            isolation.gemini_settings(self.dir, (60 if a.control else 5) if a.test == 't1' else None)
        extra = {}
        if a.test == 't1' and a.background == 'off':
            extra['CLAUDE_CODE_DISABLE_BACKGROUND_TASKS'] = '1'
        self.server, self.self_resume, self.oc_port = None, None, None
        if a.harness == 'opencode':
            with socket.socket() as s:
                s.bind(('127.0.0.1', 0))
                self.oc_port = s.getsockname()[1]
            extra['OPENCODE_PASSWORD'] = 'dummy-not-a-key'
        self.short = isolation.short_dir() if a.harness == 'opencode' else None  # a socket path must be short
        if self.short:
            extra['OPENCODE_PTY_SOCKET_DIR'] = self.short
        self.env = isolation.environment(a.harness, self.dir, self.fake.port, self.sink.port, extra)
        self.tag = 'hp-' + uuid.uuid4().hex[:12]
        with open(os.path.join(self.dir, 'sandbox.sb'), 'w') as f:
            f.write(isolation.profile(self.dir, isolation.package_dir(self.lab, a.harness), self.tag,
                                      [p for p in (self.fake.port, self.sink.port, self.oc_port) if p],
                                      [self.short] if self.short else [], ps=a.harness != 'gemini'))
        if a.test == 't4':
            with open(os.path.join(work, 'shared.txt'), 'w') as f:
                f.write(scenarios.FILE_START)
        version = subprocess.run(['/usr/bin/sandbox-exec', '-f', os.path.join(self.dir, 'sandbox.sb'),
                                  isolation.binary(self.lab, a.harness),
                                  *isolation.node_script(self.lab, a.harness), '--version'], cwd=work, env=self.env,
                                 capture_output=True, text=True, timeout=60)
        self.version = (version.stdout + version.stderr).strip()[-300:]
        self.write('run.json', {'id': self.id, 'harness': a.harness, 'pinned': isolation.VERSIONS[a.harness],
                                'version_output': self.version, 'config': self.cfg, 'env_names': sorted(self.env),
                                'python': sys.version.split()[0]}, 'w')  # cfg['said'] is filled later

    def execute(self):
        self.setup()
        watcher = threading.Thread(target=self.watch, daemon=True)
        watcher.start()
        facts = {}

        def out_of_time(*_):
            raise RuntimeError('hard time limit of %d s' % self.args.limit)
        signal.signal(signal.SIGALRM, out_of_time)
        signal.alarm(self.args.limit)
        try:
            if isolation.VERSIONS[self.args.harness] not in self.version:
                raise RuntimeError('version check failed: ' + self.version)
            facts = getattr(self, 'do_' + self.args.test)()
        except Exception as e:
            facts['runner_error'] = repr(e)
            self.log('runner_error', error=repr(e))
        finally:
            signal.alarm(0)
            self.cleanup(facts)
            self.stop.set()
            watcher.join(5)
            self.collect(facts)
        return facts

    def cleanup(self, facts):
        self.fake.gates.abort.set()
        time.sleep(0.5)
        self.discover()
        killed = [p for p, s in self.alive() if procs.safe_kill(p, s)]
        time.sleep(0.5)
        left = [p for p, _ in self.alive()]
        facts['cleanup'] = {'processes_recorded': len(self.known), 'killed_at_end': len(killed), 'still_alive': left}
        self.log('cleanup', **facts['cleanup'])

    def collect(self, facts):
        self.fake.close()
        self.sink.close()
        if self.short:
            shutil.rmtree(self.short, ignore_errors=True)
        for stream in os.listdir(self.records):
            if stream.endswith('.raw'):
                with open(os.path.join(self.records, stream), errors='replace') as f:
                    text = self.clean(f.read())
                with open(os.path.join(self.records, stream[:-4] + '.txt'), 'w') as f:
                    f.write(text)
                os.remove(os.path.join(self.records, stream))
        inside = (os.path.realpath(self.dir), os.path.join(self.lab, 'dl'), *([self.short] if self.short else []))
        outside = {p: sorted(m) for p, m in self.files.items() if not p.startswith(inside)}
        other = {p: m for p, m in outside.items() if not (p.startswith(SYSTEM) or p == '/')}
        written = {p: m for p, m in outside.items() if set(m) & {'w', 'u'} and not p.startswith('/dev/')}
        calls = os.path.join(self.work, 'security-calls.log')
        own = ['127.0.0.1:%d' % p for p in (self.fake.port, self.sink.port, self.oc_port) if p]
        iso = {'lsof_files_total': len(self.files), 'outside_scratch': outside, 'outside_non_system': other,
               'outside_opened_for_writing': written,
               'security_tool_calls': open(calls).read().splitlines() if os.path.exists(calls) else [],
               'outbound_refused': sorted({e['target'] for e in self.events if e['event'] == 'outbound_refused'}),
               'unexpected_requests': sorted(set(self.fake.unexpected)),
               'requests_to_fake': self.fake.requests, 'credential_headers': self.fake.credentials,
               'other_credential': any(k.endswith(': other') for k in self.fake.credentials),
               'allowed_ports': {'fake_model': self.fake.port, 'proxy_sink': self.sink.port},
               'sockets_seen': sorted(self.sockets),
               'connections_elsewhere': sorted(s for s in self.sockets if '->' in s and s.split('->')[1] not in own
                                               and s.split('->')[0] not in own)}
        if self.args.denials:
            iso['sandbox_refusals'] = self.refusals()
        self.write('isolation.json', iso, 'w')
        self.write('ledger.json', self.ledger(), 'w')
        self.write('tool-results.json', self.fake.results, 'w')
        out = verdicts_dec29.record(self.args, self.cfg, facts, {'ledger': self.ledger(), 'events': self.events})
        verdict, reasons = out['verdict'], out['reasons']
        self.write('verdict.json', out, 'w')
        print(self.clean(json.dumps({'run': self.dir, 'verdict': verdict, 'reasons': reasons}, indent=1)))

    def refusals(self):
        """Lines of the system log that carry this run's tag: what the sandbox refused (and to nothing else)."""
        secs = int(time.time() - self.t0) + 5
        out = subprocess.run(['/usr/bin/log', 'show', '--last', '%ds' % secs, '--style', 'ndjson', '--predicate',
                              'eventMessage CONTAINS "%s"' % self.tag], capture_output=True, text=True,
                             errors='replace', timeout=120).stdout
        found = {}
        for line in out.splitlines():
            try:
                msg = json.loads(line).get('eventMessage', '')
            except ValueError:
                continue
            first = msg.split('\n')[0]
            m = re.match(r'(?:.*?Sandbox: )?(.*?)\(\d+\) deny\(\d+\) (.*)', first)
            if m:
                key = '%s: %s' % m.groups()
                found[key] = found.get(key, 0) + 1
        return found

    # -- tests
    def effects(self):
        try:
            with open(os.path.join(self.work, 'effects.txt')) as f:
                lines = f.read().split()
        except OSError:
            lines = []
        return {x: lines.count(x) for x in sorted(set(lines))}

    def do_smoke(self):
        self.start()
        return {'exit': self.finish(90), 'effects': self.effects()}

    def do_t1(self):
        a, cfg = self.args, self.cfg
        self.start()
        facts = {}
        started = self.wait_until(lambda: len([e for e in self.ledger() if e['kind'] == 'start']) == 7, 60, 'children')
        t_start = time.time()
        facts['all_started'] = started
        if not a.control:
            limit = (cfg['timeout_ms'] if a.harness == 'claude' else cfg['yield_ms']) / 1000.0
            time.sleep(max(0, t_start + limit + 5 - time.time()))
            facts['after_limit'] = self.snapshot('limit+5s')
        self.wait_until(lambda: self.fake.gates.is_set('result_received'), 60, 'tool result')
        t = [e['t'] for e in self.events if e['event'] == 'gate' and e['name'] == 'result_received']
        born = [e['t'] - self.t0 for e in self.ledger() if e['kind'] == 'start' and e['name'] == 'parent']
        facts['result_after_start_s'] = round(t[0] - born[0], 2) if t and born else None
        facts['at_result'] = self.snapshot('tool result')
        facts['moved_to_background'] = any('moved to the background' in x['text'] for x in self.fake.results.get('cmd', []))
        facts['exit'] = self.finish(cfg['life'] + 60)
        exited = time.time()
        facts['at_exit'] = self.snapshot('harness exit')
        time.sleep(5)
        facts['after_exit'] = self.snapshot('exit+5s')
        time.sleep(max(0, t_start + cfg['child_life'] + 2 - time.time()))
        ends = {e['name'] for e in self.ledger() if e['kind'] == 'end'}
        names = [e['name'] for e in self.ledger() if e['kind'] == 'start']
        facts['processes'] = {n: {'ran_to_end': n in ends, 'last_alive_s': round((self.beat(n) or t_start) - t_start, 1),
                                  'signals': [e['signal'] for e in self.ledger()
                                              if e['kind'] == 'signal' and e['name'] == n]} for n in names}
        facts['harness_exit_s'] = round(exited - t_start, 1)
        return facts

    def do_t2(self):
        self.start()
        ran = self.wait_until(lambda: self.beat('slow'), 60, 'command start')
        facts = {'command_started': ran}
        t_start = time.time()
        if not self.args.control:
            time.sleep(3)
            facts['killed'] = self.kill()
            facts['killed_at_s'] = round(time.time() - t_start, 1)
            time.sleep(5)
            facts['after_kill'] = self.snapshot('kill+5s')
        else:
            facts['exit'] = self.finish(self.cfg['seconds'] + 60)
        time.sleep(max(0, t_start + self.cfg['seconds'] + 3 - time.time()))
        facts['wrote_file'] = os.path.exists(os.path.join(self.work, 'out.txt'))
        facts['last_alive_s'] = round((self.beat('slow') or t_start) - t_start, 1)
        facts['signals'] = [e['signal'] for e in self.ledger() if e['kind'] == 'signal']
        return facts

    def do_t3(self):
        a = self.args
        self.start()
        labels = [x for x, _ in scenarios.t3_commands(self.cfg)]
        facts = {'commands': labels}
        if a.control:
            facts['first_exit'] = self.finish(self.cfg['slow'] + 90)
        else:
            if a.midstream and a.harness in ('pi', 'opencode', 'gemini'):
                facts['reached_kill_point'] = self.wait_until(
                    lambda: self.fake.gates.is_set('stream_held'), 90, 'held reply')
                self.wait_until(lambda: all(x in self.effects() for x in labels), 8, 'side effects inside the reply')
                time.sleep(self.cfg['wait'])
            elif a.case == 'a' and not a.midstream:
                facts['reached_kill_point'] = self.wait_until(
                    lambda: self.fake.gates.is_set('result_received'), 90, 'tool result')
                time.sleep(1)
            else:
                facts['reached_kill_point'] = self.wait_until(
                    lambda: all(x in self.effects() for x in labels), 90, 'side effects')
                time.sleep(self.cfg['wait'])
            facts['reply_still_open_at_kill'] = self.fake.gates.is_set('stream_held')
            facts['alive_at_kill'] = self.snapshot('before kill')
            facts['rollout_at_kill'] = self.rollout_state()
            if a.harness == 'gemini':
                facts['session_at_kill'] = self.session_state()
            facts['killed'] = self.kill(getattr(signal, 'SIG' + self.args.signal))
            facts['rollout_after_exit'] = self.rollout_state()
            facts['alive_after_signal'] = self.snapshot('after signal')
        if a.harness == 'gemini':
            facts['session_before_resume'] = self.session_state()
        facts['effects_before_resume'] = self.effects()
        facts['alive_at_resume'] = self.snapshot('before resume')
        self.start(resume=True)
        facts['resume_exit'] = self.finish(90)
        facts['effects_after_resume'] = self.effects()
        if self.self_resume:
            facts['after_restart'] = self.self_resume
        facts['texts'] = {k: v for k, v in self.fake.results.items() if k.startswith('cmd_')}
        replies = [e for e in self.events if e['event'] == 'reply' and e.get('resumed')]
        facts['history_at_resume'] = replies[0]['history'] if replies else None
        return facts

    def do_t4(self):
        self.start()
        facts = {'exit': self.finish(150)}
        name = 'new.txt' if self.args.mode == 'newfile' else 'shared.txt'
        try:
            with open(os.path.join(self.work, name)) as f:
                facts['file'] = f.read()
        except OSError:
            facts['file'] = ''
            facts['file_missing'] = True
        facts['tool_results'] = {k: v for k, v in self.fake.results.items() if k.split('_')[0] in ('read', 'write', 'spawn', 'wait')}
        facts['trace'] = [{k: v for k, v in e.items()} for e in self.events
                          if e['event'] in ('harness_start', 'gate', 'gate_timeout', 'reply', 'file_state', 'harness_exit')]
        facts['gate_timeouts'] = [e['name'] for e in self.events if e['event'] == 'gate_timeout']
        order = [e['name'] for e in self.events if e['event'] == 'gate']
        facts['gate_order'] = order
        return facts


def command_line(pid):
    """The arguments of one process that the runner itself recorded."""
    return subprocess.run(['/bin/ps', '-o', 'command=', '-p', str(pid)], capture_output=True, text=True,
                          errors='replace').stdout.strip()


def variant_name(a):
    parts = ['control' if a.control else 'fault']
    if a.test == 't1' and a.harness == 'claude':
        parts.append('bg' + a.background)
    if a.test == 't2' and a.chatty:
        parts.append('chatty')
    if a.test == 't3':
        parts.append(a.case)
        if a.case == 'c':
            parts.append(a.order)
        if a.repeat:
            parts.append('repeat')
    if a.test == 't4':
        parts.append(a.mode)
        if a.harness == 'claude' and (a.model, a.permission) != ('claude-sonnet-5-6', 'skip'):
            parts += [a.model, a.permission]
    if a.test == 't3' and a.midstream:
        parts.append('midstream')
    if a.test == 't3' and (a.wait, a.signal, a.script, a.pragma) != (3, 'KILL', 'all', 0):
        parts.append('w%d-%s-%s-p%d' % (a.wait, a.signal, a.script, a.pragma))
    if a.test == 'smoke':
        parts = ['smoke']
    if a.harness == 'codex':
        parts.append(a.tool_mode)
    if a.harness == 'opencode':
        parts.append(a.oc_mode + ('' if a.kill == 'server' else '-killclient'))
    return '-'.join(parts)


def config(a, work, child):
    c = {'test': a.test, 'harness': a.harness, 'control': a.control, 'python': isolation.PYTHON, 'child': child,
         'work': work, 'shared': os.path.join(work, 'shared.txt'), 'tool_mode': a.tool_mode}
    if a.test == 't1':
        if a.control:  # the same command, ending on its own well before any limit
            c.update(life=5, child_life=8, timeout_ms=60000, yield_ms=30000, hold=10)
        else:
            c.update(life=40, child_life=60, timeout_ms=5000, yield_ms=2000, hold=8)
    if a.test == 't2':
        c.update(seconds=20, chatty=a.chatty)
    if a.test == 't3':
        c.update(case=a.case, order=a.order, repeat=a.repeat, slow=20, midstream=a.midstream, wait=a.wait, script=a.script, pragma=a.pragma)
        c['slow'] = max(20, int(a.wait) + 20)
    if a.test == 't4':
        c.update(mode=a.mode, newfile=os.path.join(work, 'new.txt'))
    return c


def parse(argv):
    p = argparse.ArgumentParser()
    p.add_argument('test', choices=['smoke', 't1', 't2', 't3', 't4'])
    p.add_argument('harness', choices=['claude', 'codex', 'pi', 'opencode', 'gemini'])
    p.add_argument('--lab', required=True)
    p.add_argument('--control', action='store_true', help='the same run without the fault')
    p.add_argument('--background', choices=['default', 'off'], default='default', help='t1, claude')
    p.add_argument('--chatty', action='store_true', help='t2: the command prints while it runs')
    p.add_argument('--case', choices=['a', 'b', 'c'], default='a', help='t3')
    p.add_argument('--order', choices=['slowfirst', 'fastfirst'], default='slowfirst', help='t3 case c')
    p.add_argument('--repeat', action='store_true', help='t3: the fake model repeats a command reported as cut off')
    p.add_argument('--mode', choices=['write', 'edit', 'editsame', 'shell', 'newfile', 'solo'], default='write', help='t4')
    p.add_argument('--model', default='claude-sonnet-5-6', help='claude: model name given to the harness')
    p.add_argument('--permission', choices=['skip', 'acceptEdits'], default='skip', help='claude')
    p.add_argument('--tool-mode', choices=['direct', 'code'], default='direct',
                   help='codex: direct tool calls (unknown model name) or the code mode of its default models')
    p.add_argument('--codex-model', help='codex code mode: a model name from the bundled catalog (default: none set)')
    p.add_argument('--midstream', action='store_true', help='t3, codex: kill before the model reply has ended')
    p.add_argument('--wait', type=float, default=3, help='t3: seconds between the side effects and the signal')
    p.add_argument('--signal', choices=['KILL', 'TERM', 'INT'], default='KILL', help='t3: signal sent to the harness')
    p.add_argument('--script', choices=['all', 'seq', 'seqtext'], default='all',
                   help='t3 codex code mode: Promise.all, two awaits then print, or print after each await')
    p.add_argument('--pragma', type=int, default=0, help='t3 codex code mode: yield_time_ms pragma of the script')
    p.add_argument('--kill', choices=['server', 'client'], default='server', help='t3, t2, opencode: which process gets the signal')
    p.add_argument('--oc-mode', choices=['service', 'serve'], default='service',
                   help='opencode: the shared background service (default of the TUI) or a plain server')
    p.add_argument('--limit', type=int, default=300, help='hard time limit of one run, seconds')
    p.add_argument('--denials', action='store_true', help='list sandbox refusals from the system log')
    return p.parse_args(argv)


if __name__ == '__main__':
    args = parse(sys.argv[1:])
    if os.path.exists(os.path.join(args.lab, 'STOP-' + args.harness)):  # ends a detached series before its next run
        sys.exit('stopped by the STOP file')
    Run(args).execute()
