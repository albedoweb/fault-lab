"""Shared parts of hm_77862.py and omh_3732.py: a temporary folder with its own HOME and HERMES_HOME, one Hermes Agent
release installed there from its Git tag, a scripted stand-in for the model on 127.0.0.1, and the processes started there.

POSIX only (macOS, Linux). Python standard library only; git and uv from your PATH. The process handling is that of
pm_common.py. Your own ~/.hermes is not used: every process gets a new environment in which HOME and HERMES_HOME are
inside the temporary folder, and nothing is started if HERMES_HOME resolves anywhere else. No `gateway install`, no
`setup`. On macOS Hermes starts its own background gateway through launchd; here `launchctl` and `osascript` are
stand-ins that refuse, so that gateway is a plain child process and no launchd job is made.
"""
import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pm_common as pm

WRONG, RIGHT = pm.WRONG, pm.RIGHT
REPO_URL = 'https://github.com/NousResearch/hermes-agent'
COMMITS = {'v0.23.0': '2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19', 'v0.23.6': 'a6d60eda2aa6d0bf59189a79647ca8e35600a141',
           'v1.0.8': 'a6a705983d77be85fa50121eb5f7768f4f6c321d', 'v1.1.2': 'd8778557d325ba4ad5c7da02ec9717c7e7b72e66'}
PYTHON = '3.14'             # what I ran Hermes with
NEEDS_GB = 3


def could_not_test(missing):
    return 'could not test: ' + missing


def check_home(env, folder):
    """Refuses an environment whose HERMES_HOME or HOME is not inside this folder, after resolving links."""
    root = os.path.realpath(folder) + os.sep
    for name in ('HERMES_HOME', 'HOME'):
        value = env.get(name)
        if not value or not os.path.realpath(value).startswith(root):
            raise RuntimeError('refused: %s is %r, not a folder inside %s' % (name, value, folder))


def socket_folder(home, root='/tmp'):
    """Where Hermes puts the control socket if HERMES_HOME is too long a path: the same rule as its gateway/control_socket.py."""
    return os.path.join(root, 'hermes-gw-' + hashlib.sha256(os.path.realpath(home).encode()).hexdigest()[:16])


def remove_socket_folder(home, root='/tmp', seen=None):
    """Removes only the folder that belongs to this HERMES_HOME (a killed gateway leaves it behind) and says in one line
    what became of it. seen: whether the script saw the folder during the run, None if it did not look."""
    folder = socket_folder(home, root)
    if not os.path.lexists(folder):
        was = {True: 'was made by this run and is gone already', False: 'was not seen during this run and is not there',
               None: 'is not there'}[seen]
    else:
        try:
            if os.path.islink(folder) or not os.path.isdir(folder):
                raise OSError(0, 'it is not a plain folder')
            if os.path.lexists(os.path.join(folder, 'control.sock')):
                os.unlink(os.path.join(folder, 'control.sock'))
            os.rmdir(folder)
            was = 'was made by this run and is removed now'
        except OSError as e:
            was = 'stays (%s)' % e.strerror
    print('  cleanup: control socket folder %s %s' % (folder, was))


class Box(pm.Box):
    """One temporary folder, and every process started from it."""

    def __init__(self, uv, git, uv_cache=None):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix='hm-repeat-'))
        for name in ('home', 'hermes', 'tmp', 'bin', 'run'):
            os.mkdir(self.path(name))
        for name, real in (('uv', uv), ('git', git), ('python3', sys.executable)):
            os.symlink(os.path.abspath(real), self.path('bin', name))
        if platform.system() == 'Darwin':
            # `launchctl print` 113 is "no such service"; everything else fails
            self.stand_in('launchctl', 'echo "$@" >> "%s"\n[ "$1" = print ] && exit 113\n[ "$1" = list ] && exit 0\nexit 1'
                          % self.path('launchctl.log'))
            self.stand_in('osascript', 'exit 1')
        home = self.path('home')
        self.env = dict(PATH=self.path('bin') + ':/usr/bin:/bin:/usr/sbin:/sbin', HOME=home, HERMES_HOME=self.path('hermes'),
                        CFFIXED_USER_HOME=home, TMPDIR=self.path('tmp'), XDG_CONFIG_HOME=home + '/.config',
                        XDG_DATA_HOME=home + '/.local/share', XDG_STATE_HOME=home + '/.local/state',
                        XDG_CACHE_HOME=home + '/.cache', LANG='en_US.UTF-8', DO_NOT_TRACK='1',
                        PYTHONDONTWRITEBYTECODE='1', PYTHONUNBUFFERED='1', GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CONFIG_NOSYSTEM='1', GIT_CEILING_DIRECTORIES=self.dir, UV_NO_CONFIG='1',
                        UV_CACHE_DIR=uv_cache or self.path('uv-cache'), UV_PYTHON_INSTALL_DIR=self.path('python'),
                        UV_PROJECT_ENVIRONMENT=self.path('venv'))
        for name in ('HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'http_proxy', 'https_proxy', 'no_proxy', 'SSL_CERT_FILE'):
            if name in os.environ:
                self.env[name] = os.environ[name]
        self.python = self.path('venv', 'bin', 'python')
        self.hermes = self.path('venv', 'bin', 'hermes')
        self.mine, self.children = {}, []
        self.socket_seen = None     # whether the control socket folder was there during the run
        self.began = time.time()

    def stand_in(self, name, body):
        self.write(os.path.join('bin', name), '#!/bin/sh\n%s\n' % body)
        os.chmod(self.path('bin', name), 0o755)

    def start(self, args, log, cwd=None, env=None):
        check_home(dict(self.env, **(env or {})), self.dir)
        return super().start(args, log, cwd, env)

    def table(self):
        check_home(self.env, self.dir)
        out = subprocess.run(['ps', '-A', '-ww', '-o', 'pid=,ppid=,stat=,lstart=,command='], capture_output=True,
                             text=True, timeout=20, env=dict(self.env, LC_ALL='C'), check=True).stdout
        rows = {}
        for line in out.splitlines():
            f = line.split(None, 8)
            if len(f) == 9 and not f[2].startswith('Z'):
                rows[int(f[0])] = (int(f[1]), f[2], ' '.join(f[3:8]), f[8])
        return rows

    def adopt_by_environment(self):
        """Also mine: a process whose environment names the HERMES_HOME of this folder (it may have left my tree)."""
        mark = 'HERMES_HOME=' + self.path('hermes')
        try:
            out = subprocess.run(['ps', 'eww', '-ax', '-o', 'pid=,command='], capture_output=True, text=True, timeout=30,
                                 env=dict(self.env, LC_ALL='C'), errors='replace').stdout
        except (OSError, subprocess.SubprocessError):
            return
        rows = self.table()
        for line in out.splitlines():
            f = line.split(None, 1)
            if len(f) == 2 and f[0].isdigit() and mark in f[1] and int(f[0]) in rows and int(f[0]) != os.getpid():
                self.mine.setdefault(int(f[0]), rows[int(f[0])][2])

    def lines(self, name):
        """The records of a .jsonl file of the folder (whole lines only)."""
        out = []
        for line in (self.read(name) or '').splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
        return out

    def output(self, args, limit=60, cwd=None):
        """Runs a command to its end and returns (exit code, output)."""
        code = self.call(args, 'command.log', limit, cwd=cwd)
        return code, (self.read('command.log') or '').strip()

    def git_clone(self, url, tag, into):
        code, text = self.output(['git', 'clone', '--quiet', '--depth', '1', '--branch', tag, url, self.path(into)], 600)
        if code != 0:
            return None, 'the clone of %s at %s (git exit %s): %s' % (url, tag, code, text[-300:])
        code, text = self.output(['git', '-C', self.path(into), 'rev-parse', 'HEAD'])
        if code != 0 or not re.fullmatch(r'[0-9a-f]{40}', text):
            return None, 'the commit of the clone'
        return text, None

    def install(self, tag):
        free = shutil.disk_usage(self.dir).free / 2**30
        if free < NEEDS_GB:
            return '%d GB of free disk (there are %.1f GB)' % (NEEDS_GB, free)
        self.say('installing Hermes Agent %s from its Git tag into this folder (this can take minutes)' % tag)
        commit, problem = self.git_clone(REPO_URL, tag, 'src')
        if problem:
            return problem
        if COMMITS.get(tag) not in (None, commit):
            return 'the release I ran (tag %s points at %s here, at %s in my runs)' % (tag, commit[:12], COMMITS[tag][:12])
        code = self.call(['uv', 'sync', '--frozen', '--no-dev', '--python', PYTHON], 'uv.log', 1200, cwd=self.path('src'))
        if code != 0:
            tail = (self.read('uv.log') or '').strip().splitlines()[-5:]
            return 'the install (uv sync exit %s): %s' % (code, ' / '.join(tail))
        code, text = self.output([self.python, '-c', 'import hermes_cli, os; print(os.path.realpath(hermes_cli.__file__))'])
        if code != 0 or not text.splitlines()[-1].startswith(self.path('src') + os.sep):
            return 'proof that the installed Hermes is the one of this clone (%s)' % text[-200:]
        code, text = self.output([self.hermes, '--version'], 120)
        if code != 0:
            return 'a Hermes that starts (`hermes --version` exit %s): %s' % (code, text[-300:])
        self.say('installed, commit %s; `hermes --version` says: %s' % (commit[:12], (text.splitlines() or [''])[0][:120]))
        return None

    def gateways(self):
        """The `hermes gateway run` processes of this folder."""
        rows = self.scan()
        return [p for p in self.mine if self.alive(p, rows) and 'gateway run' in rows[p][3] and self.dir + os.sep in rows[p][3]]

    def close(self, keep=False):
        for pid in self.gateways():
            self.signal(pid, signal.SIGTERM)
        self.until(lambda: not self.gateways(), 20, 0.5)
        self.adopt_by_environment()
        calls = (self.read('launchctl.log') or '').splitlines()
        if calls:
            print('  launchctl was asked %d times and refused by the stand-in; no launchd job was made' % len(calls))
        left = super().close(keep)
        if not left:
            remove_socket_folder(self.path('hermes'), seen=self.socket_seen)
        return left


# the stand-in for the model: an OpenAI-compatible chat endpoint on 127.0.0.1

def tool_call(name, args, cid):
    return {'content': None, 'tool_calls': [{'id': cid, 'type': 'function', 'function': {
        'name': name, 'arguments': json.dumps(args)}}]}


def text(s):
    return {'content': s, 'tool_calls': None}


def serve(reply_for):
    """Starts the endpoint in a thread of this script, on a free port of 127.0.0.1. reply_for(request body) -> reply."""
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, kind, data):
            self.send_response(200)
            self.send_header('content-type', kind)
            self.send_header('content-length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.send('application/json', json.dumps({'object': 'list', 'data': [{'id': 'fake', 'object': 'model'}]}).encode())

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get('content-length', 0))) or b'{}')
            r = reply_for(body) if 'messages' in body else text('ok')
            usage = {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}
            end = 'tool_calls' if r['tool_calls'] else 'stop'
            base = {'id': 'x', 'model': 'fake'}
            if not body.get('stream'):
                message = dict(role='assistant', content=r['content'])
                if r['tool_calls']:
                    message['tool_calls'] = r['tool_calls']
                self.send('application/json', json.dumps(dict(base, object='chat.completion', usage=usage, choices=[
                    {'index': 0, 'message': message, 'finish_reason': end}])).encode())
                return
            delta = {'tool_calls': [dict(r['tool_calls'][0], index=0)]} if r['tool_calls'] else {'content': r['content']}
            chunks = [dict(choices=[{'index': 0, 'delta': d, 'finish_reason': f}])
                      for d, f in (({'role': 'assistant'}, None), (delta, None), ({}, end))]
            chunks.append(dict(choices=[], usage=usage))
            data = ''.join('data: %s\n\n' % json.dumps(dict(base, object='chat.completion.chunk', **c)) for c in chunks)
            self.send('text/event-stream', (data + 'data: [DONE]\n\n').encode())

    server = ThreadingHTTPServer(('127.0.0.1', 0), H)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def base_config(port):
    """The settings both scripts share."""
    return ('updates:\n  check: false\nsecurity:\n  allow_lazy_installs: false\ncli:\n  expose_on_path: false\n'
            'model:\n  provider: custom\n  default: fake\n  base_url: http://127.0.0.1:%d/v1\n  api_key: fake-not-a-secret\n'
            'memory:\n  memory_enabled: false\n  user_profile_enabled: false\n'
            'auxiliary:\n  title_generation:\n    enabled: false\n  background_review:\n    enabled: false\n'
            % port)


# the run of one script

def arguments(description, version, version_help, more=lambda ap: None, argv=None):
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument('--version', default=version, help=version_help)
    ap.add_argument('--keep', action='store_true', help='keep the temporary folder with its logs')
    ap.add_argument('--uv-cache', metavar='DIR', help='uv cache to use and keep (default: a new one, removed with the folder)')
    more(ap)
    args = ap.parse_args(argv)
    if not re.fullmatch(r'v[0-9]+(\.[0-9]+){2}', args.version):
        ap.error('--version must look like v5.0.8')
    if args.uv_cache:
        args.uv_cache = os.path.abspath(args.uv_cache)
    return args


def one_run(uv, git, args, scenario, judge):
    box = Box(uv, git, args.uv_cache)
    try:
        print('\nIn the temporary folder %s' % box.dir, flush=True)
        record = {}
        try:
            problem = scenario(box, args, record)   # a text: what stopped it before the steps
        except Exception as e:      # a broken step is never a good result
            return could_not_test('a step of the script failed (%s: %s)' % (type(e).__name__, e))
        return could_not_test(problem) if problem else judge(record)
    finally:
        old = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            box.close(args.keep)
        finally:
            signal.signal(signal.SIGINT, old)


def main(head, plan, args, scenario, judge):
    """One version per call. Exit code 0 only with an answer; the last lines are RESULT and END."""
    began = time.time()
    try:
        print(head)
        print('This computer: %s %s, Python %s' % (platform.system(), platform.release(), platform.python_version()))
        print('What I will do: ' + plan)
        print('The model is a script on 127.0.0.1. No real model, no key, no account. The network is used to fetch the code and'
              ' its packages; the update check and the lazy installs of Hermes are switched off.')
        uv, git = shutil.which('uv'), shutil.which('git')
        if platform.system() not in ('Darwin', 'Linux'):
            answer = could_not_test('macOS or Linux')
        elif not uv or not git:
            answer = could_not_test('git and uv on the PATH')
        else:
            for name in ('SIGTERM', 'SIGHUP'):
                signal.signal(getattr(signal, name), pm.interrupted)
            answer = one_run(uv, git, args, scenario, judge)
    except KeyboardInterrupt:
        answer = could_not_test('the run was interrupted')
    except Exception as e:
        answer = could_not_test('the script failed (%s: %s)' % (type(e).__name__, e))
    print('\nTook %.0f s.' % (time.time() - began))
    print('RESULT: ' + answer)
    print('END', flush=True)
    return 0 if answer in (WRONG, RIGHT) else 2
