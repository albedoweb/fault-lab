"""Shared parts of the pm_*.py scripts: a temporary folder, one PyPI install in it, and the processes I start there.

POSIX only (macOS, Linux). Standard library only. Nothing outside the temporary folder is written.
"""
import argparse
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

WRONG, RIGHT = 'goes wrong', 'does not go wrong'


def no_result(missing):
    return 'no result: ' + missing


def missing_keys(record, keys):
    """The names in keys that the record lacks. A missing record is never a good result."""
    return [k for k in keys if record.get(k) is None]


class Box:
    """One temporary folder with its own HOME, and every process started from it."""

    def __init__(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix='pm-repeat-'))
        home = os.path.join(self.dir, 'home')
        os.mkdir(home)
        os.mkdir(os.path.join(self.dir, 'tmp'))
        self.env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=home, CFFIXED_USER_HOME=home,
                        TMPDIR=os.path.join(self.dir, 'tmp'), XDG_CONFIG_HOME=home + '/.config',
                        XDG_DATA_HOME=home + '/.local/share', XDG_STATE_HOME=home + '/.local/state',
                        XDG_CACHE_HOME=home + '/.cache', LANG='en_US.UTF-8', DO_NOT_TRACK='1',
                        PYTHONDONTWRITEBYTECODE='1', PUPPETMASTER_PYPI_UPDATE_CHECK='0',
                        PIP_CONFIG_FILE=os.devnull, GIT_CEILING_DIRECTORIES=self.dir)
        for name in ('HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'http_proxy', 'https_proxy', 'no_proxy', 'SSL_CERT_FILE'):
            if name in os.environ:
                self.env[name] = os.environ[name]
        self.python = os.path.join(self.dir, 'venv', 'bin', 'python')
        self.mine = {}      # pid -> start time, so that a reused number is never touched
        self.children = []
        self.began = time.time()

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def write(self, name, text):
        with open(self.path(name), 'w') as f:
            f.write(text)

    def read(self, name):
        """The text of a file in the folder, or None if it is not there."""
        try:
            with open(self.path(name), errors='replace') as f:
                return f.read()
        except OSError:
            return None

    def say(self, text):
        print('  [%6.1f s] %s' % (time.time() - self.began, text), flush=True)

    # processes

    def table(self):
        """{pid: (ppid, state, start time, command)} of the processes that are not dead."""
        out = subprocess.run(['ps', '-A', '-ww', '-o', 'pid=,ppid=,stat=,lstart=,command='], capture_output=True,
                             text=True, timeout=20, env=dict(PATH=self.env['PATH'], LC_ALL='C'), check=True).stdout
        rows = {}
        for line in out.splitlines():
            f = line.split(None, 8)
            if len(f) == 9 and not f[2].startswith('Z'):
                rows[int(f[0])] = (int(f[1]), f[2], ' '.join(f[3:8]), f[8])
        return rows

    def scan(self):
        """Adds the descendants of my processes, and orphans whose command names my folder."""
        rows = self.table()
        while True:
            new = {}
            for pid, (ppid, _, start, command) in rows.items():
                if pid in self.mine or pid == os.getpid():
                    continue
                child = ppid in self.mine and ppid in rows and rows[ppid][2] == self.mine[ppid]
                if child or (ppid == 1 and self.dir + os.sep in command):
                    new[pid] = start
            if not new:
                return rows
            self.mine.update(new)

    def add(self, pid):
        rows = self.table()
        if pid in rows:
            self.mine.setdefault(pid, rows[pid][2])

    def alive(self, pid, rows=None):
        rows = self.scan() if rows is None else rows
        return pid in self.mine and pid in rows and rows[pid][2] == self.mine[pid]

    def stopped(self, pid):
        rows = self.scan()
        return self.alive(pid, rows) and rows[pid][1].startswith('T')

    def signal(self, pid, sig):
        """Sends sig only if pid is still the process I know."""
        if self.alive(pid):
            try:
                os.kill(pid, sig)
                return True
            except ProcessLookupError:
                pass
        return False

    def start(self, args, log, cwd=None, env=None):
        with open(self.path(log), 'w') as out:
            p = subprocess.Popen(args, cwd=cwd or self.dir, env=dict(self.env, **(env or {})), stdin=subprocess.DEVNULL,
                                 stdout=out, stderr=subprocess.STDOUT, preexec_fn=os.setpgrp)
        self.children.append(p)
        self.add(p.pid)
        return p

    def until(self, ready, limit, step=0.1):
        """Waits until ready() is true, watching for new processes. False after limit seconds."""
        end = time.time() + limit
        while True:
            self.scan()
            if ready():
                return True
            if time.time() >= end:
                return False
            time.sleep(step)

    def sleep(self, seconds):
        self.until(lambda: False, seconds)

    def finish(self, p, limit):
        """The exit code of p, or None if it was still going after limit seconds."""
        self.until(lambda: p.poll() is not None, limit)
        return p.poll()

    def call(self, args, log, limit, cwd=None, env=None):
        return self.finish(self.start(args, log, cwd, env), limit)

    # install and cleanup

    def install(self, version):
        self.say('installing puppetmaster-ai==%s from PyPI into a new virtual environment in this folder' % version)
        if self.call([sys.executable, '-m', 'venv', self.path('venv')], 'venv.log', 120) != 0:
            return 'a virtual environment (python -m venv failed)'
        code = self.call([self.python, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-cache-dir',
                          '--index-url', 'https://pypi.org/simple', 'puppetmaster-ai==' + version], 'pip.log', 300)
        if code != 0:
            tail = (self.read('pip.log') or '').strip().splitlines()[-3:]
            return 'the install (pip exit %s): %s' % (code, ' / '.join(tail))
        code = self.call([self.python, '-c', 'from importlib.metadata import version; print(version("puppetmaster-ai"))'],
                         'version.log', 60)
        got = (self.read('version.log') or '').strip()
        if code != 0 or got != version:
            return 'proof of the installed version (asked for %s, read %r)' % (version, got)
        self.say('installed, version read back: ' + got)
        return None

    def close(self, keep=False):
        """Ends what I started. Returns the processes that are still there afterwards."""
        for _ in range(3):
            rows = self.scan()
            left = [p for p in self.mine if self.alive(p, rows)]
            if not left:
                break
            for sig in (signal.SIGKILL, signal.SIGCONT):
                for pid in left:
                    try:
                        os.kill(pid, sig)
                    except (ProcessLookupError, PermissionError):
                        pass
            for p in self.children:
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
            time.sleep(0.3)
        rows = self.scan()
        left = [(p, rows[p][3][-120:]) for p in self.mine if self.alive(p, rows)]
        if left:
            print('  STILL RUNNING, started by this script: %s' % left)
        else:
            print('  cleanup: nothing that this script started is still running')
        if keep or left:
            print('  folder kept: ' + self.dir)
        else:
            shutil.rmtree(self.dir, ignore_errors=True)
            print('  cleanup: temporary folder %s' % ('NOT fully removed: ' + self.dir if os.path.exists(self.dir) else 'removed'))
        return left


def interrupted(*_):
    raise KeyboardInterrupt


def one_version(version, scenario, judge, keep):
    """Install, run the scenario, judge its record, clean up. Returns the one result line."""
    box = Box()
    try:
        print('\nPuppetmaster %s, in the temporary folder %s' % (version, box.dir), flush=True)
        problem = box.install(version)
        if problem:
            return no_result(problem)
        record = {}
        try:
            scenario(box, record)
        except Exception as e:      # a broken step is never a good result
            return no_result('a step of the script failed (%s: %s)' % (type(e).__name__, e))
        return judge(record)
    finally:
        old = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            box.close(keep)
        finally:
            signal.signal(signal.SIGINT, old)


def main(number, title, plan, versions, scenario, judge, condition=lambda: None, argv=None):
    """versions: (the one that goes wrong, the first with the fix). Exit code 0 only if every run has a result."""
    bad, fixed = versions
    ap = argparse.ArgumentParser(description='Puppetmaster #%s: %s' % (number, title))
    ap.add_argument('--version', help='run only this PyPI version (default: %s, then %s)' % (bad, fixed))
    ap.add_argument('--keep', action='store_true', help='keep the temporary folder with its logs')
    args = ap.parse_args(argv)
    if args.version and not re.fullmatch(r'[0-9]+(\.[0-9]+){1,3}', args.version):
        ap.error('--version must look like 1.58.0')
    print('Puppetmaster #%s: %s' % (number, title))
    print('https://github.com/professorpalmer/Puppetmaster/issues/%s' % number)
    print('This computer: %s %s, Python %s' % (platform.system(), platform.release(), platform.python_version()))
    print('What I will do: ' + plan)
    print('No model, no key, no account. The network is used for the install only.')
    problem = 'macOS or Linux' if platform.system() not in ('Darwin', 'Linux') else condition()
    if problem:
        print('\nRESULT: ' + no_result(problem))
        return 2
    for name in ('SIGTERM', 'SIGHUP'):
        signal.signal(getattr(signal, name), interrupted)
    results = []
    try:
        for version in [args.version] if args.version else [bad, fixed]:
            answer = one_version(version, scenario, judge, args.keep)
            print('RESULT %s: %s' % (version, answer), flush=True)
            results.append((version, answer))
    except KeyboardInterrupt:
        print('\nRESULT: ' + no_result('the run was interrupted'))
        return 130
    print()
    for version, answer in results:
        note = {bad: ' (in my runs: %s)' % WRONG, fixed: ' (in my runs: %s)' % RIGHT}.get(version, '')
        print('#%s on %s: %s%s' % (number, version, answer, note))
    return 0 if all(a in (WRONG, RIGHT) for _, a in results) else 2
