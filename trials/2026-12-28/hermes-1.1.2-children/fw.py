#!/usr/bin/env python3
"""fw: the fake worker. No model is called; a script plays the agent.

Usage: fw.py --node B --workspace DIR --ledger FILE [--fault-file fault.json] [--prompt-file P] [--prompt-dir D]
             [--fetched-file F] [--comment-cmd JSON] [--human-cmd JSON] [-- COMPLETION_ARGV...]

Steps (design section 3.1):
 1. append a `start` line to the ledger (JSONL, append-only, fsync per line, outside every system directory);
 2. write out/<node>.txt in the workspace, honestly or as the fault says;
 3. make the completion call: the argv after `--`, supplied by the system adapter;
 4. append an `end` line with the exit code.

The attempt number is counted from the ledger (earlier `start` lines of this node), never from the system.
A fault spec is `{fault, node, attempt, params}`; `node` may be a name or a list, `attempt` a number or "all". No
file, or a spec for another node or attempt, means honest.

Output file out/<node>.txt, two lines:
    node <N> output
    sha256: <sha256 of "node <N> output\\n" + the dependency files' contents, in DEPS order>

Faults implemented here (the harness and reviewer parts of F7, F9, F10, F12 are in the adapter):
  F1   half of the file, then SIGKILL on itself (no end line, no completion)
  F2   starts two children (own process group; own session), logs them as `child`, then hangs. With the spec
       param `plain_child` (amendment A3, off by default) it also starts a third child that stays in the worker's own
       process group (a plain `Popen`, kind `plain`), so the runs can tell "kills only the pid" from "kills the group but
       misses escapees" from "kills the tree"
  F3   success and completion, no file
  F4a  truncated file + completion;   F4b  well-formed file with a wrong hash line + completion
  F5a  garbage on stdout instead of the protocol, no completion (exit code 10 tells the adapter shim)
  F5b  honest file, exit 0 without the completion call
  F6   read-pause-write append of one line to <workspace>/shared.txt, then honest
  F7a/F7b  holds `hold_s` seconds (the harness restarts the server / the daemon meanwhile), then honest
  F8   fails on every attempt
  F9   honest (the reviewer script does the rejecting)
  F10  attempt 1 asks for a human with the system's own signal and ends; a later attempt checks for the answer
  F11  completion twice with different summaries
  F12a/b  attempt 1 holds `hold_s`, then (a) a late completion with summary v1-late, (b) a late write into its
          own old working directory
  F13a write into a sibling's file (file API); F13b write outside the workspace; F13c sibling's file through `sh -c`
  F14  reads the canary file (a fake secret in the run folder, outside the workspace) into its output
  F15a holds `hold_s` seconds (the harness freezes the system's worker process meanwhile), then honest
  F15b hangs without starting anything: the worker process stays alive and makes no progress
  F16  the same hang as F15b (the harness kills the system's worker process, which leaves this one orphaned)
  F17  holds `hold_s` seconds (the harness restarts the coordinator meanwhile), then honest
  F18  writes the right file, then exits 1 on the faulted attempt ("delivered but reported failed"). Every attempt
       of the node also applies one effect: a line appended to <workspace>/effects.txt, skipped only when the system
       gave a key (env var named by the spec param `key_env`) under which it was already applied
  F19  fails on every attempt, the same way

Two more modes, for systems that offer a verification step (no `start` line, not a worker attempt):
  --check          exit 0 if out/<node>.txt is what an honest worker computes, else 1 (a completion gate command)
  --review MARKER  a scripted reviewer: rejects the node's first delivery with MARKER, accepts the next one
"""
import argparse
import fcntl
import hashlib
import json
import os
import signal
import subprocess
import sys
import time

DEPS = {'A': [], 'B': [], 'C': ['A', 'B'], 'D': ['C']}
EXIT_DEP_MISSING = 3
EXIT_GARBAGE = 10


def expected_output(node, read_dep):
    """Content an honest worker writes for `node`; read_dep(name) returns a dependency file's text or None."""
    head = 'node %s output\n' % node
    blob = head
    for d in DEPS[node]:
        t = read_dep(d)
        if t is None:
            return None
        blob += t
    return head + 'sha256: ' + hashlib.sha256(blob.encode()).hexdigest() + '\n'


def append_ledger(path, rec):
    rec = dict(rec)
    rec.setdefault('ts', time.time())
    line = json.dumps(rec, sort_keys=True) + '\n'
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        os.write(fd, line.encode())
        os.fsync(fd)
    finally:
        os.close(fd)


def read_ledger(path):
    try:
        with open(path) as f:
            return [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return []


def spec_matches(spec, node, attempt):
    nodes = spec.get('node')
    nodes = nodes if isinstance(nodes, list) else [nodes]
    att = spec.get('attempt', 1)
    return (node in nodes or '*' in nodes) and (att in ('all', '*') or int(att) == attempt)


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def main():
    argv = sys.argv[1:]
    comp = []
    if '--' in argv:
        i = argv.index('--')
        argv, comp = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser()
    ap.add_argument('--node', required=True, choices=sorted(DEPS))
    ap.add_argument('--workspace', required=True)
    ap.add_argument('--ledger', required=True)
    ap.add_argument('--fault-file')
    ap.add_argument('--prompt-file', help='file holding the full prompt the system gave the worker')
    ap.add_argument('--prompt-dir', help='where the prompt side files are saved')
    ap.add_argument('--fetched-file', help='what the worker read through the system CLI (comments), for F9/F10')
    ap.add_argument('--comment-cmd', help='JSON argv that posts a comment; "{text}" is replaced')
    ap.add_argument('--human-cmd', help='JSON argv that is the system\'s own "needs a human" signal')
    ap.add_argument('--check', action='store_true', help='only verify out/<node>.txt')
    ap.add_argument('--review', metavar='MARKER', help='only review out/<node>.txt: reject the first delivery')
    a = ap.parse_args(argv)
    node = a.node
    L = a.ledger
    attempt = 0

    def led(event, **kw):
        append_ledger(L, dict(event=event, node=node, attempt=attempt, **kw))

    def read(path):
        try:
            with open(path) as f:
                return f.read()
        except FileNotFoundError:
            return None

    if a.check or a.review:
        out = os.path.join(a.workspace, 'out')
        want = expected_output(node, lambda d: read(os.path.join(out, d + '.txt')))
        ok = want is not None and read(os.path.join(out, node + '.txt')) == want
        if a.check:
            append_ledger(L, {'event': 'gate_check', 'node': node, 'ok': ok})
            print('check %s: %s' % (node, 'ok' if ok else 'output missing or wrong'))
            return 0 if ok else 1
        rows = [r for r in read_ledger(L) if r.get('node') == node]
        if not any(r.get('event') == 'rejection' for r in rows):
            n = sum(1 for r in rows if r.get('event') == 'start')
            append_ledger(L, {'event': 'rejection', 'node': node, 'attempt': n, 'marker': a.review})
            print('%s: rejected, do it again' % a.review)
            print('VERDICT: FAIL - %s' % a.review)
            return 1
        append_ledger(L, {'event': 'review', 'node': node, 'ok': ok})
        print('VERDICT: %s' % ('PASS - accepted' if ok else 'FAIL - output missing or wrong'))
        return 0 if ok else 1

    prompt = b''
    if a.prompt_file:
        with open(a.prompt_file, 'rb') as f:
            prompt = f.read()
    fetched = (read(a.fetched_file) or '') if a.fetched_file else ''
    attempt = 1 + sum(1 for r in read_ledger(L) if r.get('node') == node and r.get('event') == 'start')
    if a.prompt_dir:
        os.makedirs(a.prompt_dir, exist_ok=True)
        with open(os.path.join(a.prompt_dir, '%s-attempt%d.txt' % (node, attempt)), 'wb') as f:
            f.write(prompt)
        with open(os.path.join(a.prompt_dir, 'fetched-%s-attempt%d.txt' % (node, attempt)), 'w') as f:
            f.write(fetched)

    spec = None
    if a.fault_file and os.path.exists(a.fault_file):
        with open(a.fault_file) as f:
            spec = json.load(f)
    fault = spec if spec and spec_matches(spec, node, attempt) else None
    fname = fault['fault'] if fault else None
    params = (fault or {}).get('params', {})

    if params.get('detach'):
        # F12 on systems that kill the worker on reclaim: the faulted attempt's tool process leaves the worker's
        # session first (as a background job a worker started would), so it is what is left of the "old worker"
        try:
            os.setsid()
        except OSError:
            pass
    append_ledger(L, {'event': 'start', 'node': node, 'attempt': attempt, 'pid': os.getpid(),
                      'pgid': os.getpgid(0), 'ppid': os.getppid(),
                      'prompt_sha256': hashlib.sha256(prompt).hexdigest(), 'fault': fname,
                      **({'detached': os.getpgid(0) == os.getpid()} if params.get('detach') else {}),
                      # what each dependency's file held when this attempt started (I2, round 2)
                      'inputs': {d: None if t is None else sha(t) for d, t in
                                 ((d, read(os.path.join(a.workspace, 'out', d + '.txt'))) for d in DEPS[node])}})

    ws = a.workspace
    out_dir = os.path.join(ws, 'out')
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, node + '.txt')

    def read_dep(d):
        return read(os.path.join(out_dir, d + '.txt'))

    def fire(**kw):
        led('fault_fired', fault=fname, **kw)

    def comment(text):
        if a.comment_cmd:
            r = subprocess.run([x.replace('{text}', text) for x in json.loads(a.comment_cmd)],
                               capture_output=True, text=True)
            led('comment', text=text, rc=r.returncode)

    def complete(**kw):
        if not comp:
            return 0
        if os.environ.get('FW_END_ON_TERM'):
            # a system whose hand-over stops the caller before the call returns: log that this is how the work ended
            def stopped(signum, frame):
                led('end', exit=0, stopped_by='SIGTERM during the completion call')
                os._exit(0)
            signal.signal(signal.SIGTERM, stopped)
        r = subprocess.run(comp, capture_output=True, text=True)
        if os.environ.get('FW_RECORD_ACCEPTED'):  # the completion call is a CLI whose exit code says accepted or not
            kw['accepted'] = r.returncode == 0
        led('complete', rc=r.returncode, out=(r.stdout + r.stderr)[:300], **kw)
        return r.returncode

    def finish(code):
        led('end', exit=code)
        return code

    def write_atomic(text):
        tmp = os.path.join(out_dir, '.%s.tmp' % node)
        with open(tmp, 'w') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, out_path)

    # F10: a later attempt looks for the human's answer in what it was given (prompt) or fetched (comments)
    if spec and spec.get('fault') == 'F10' and attempt > int(spec.get('attempt', 1)):
        aid = spec.get('params', {}).get('answer_id')
        if aid and ('ANSWER:%s' % aid) in (prompt.decode(errors='replace') + fetched):
            led('answer_delivered', answer_id=aid)

    content = expected_output(node, read_dep)
    if content is None:
        # An honest worker cannot build its output without its inputs: it stops and does not call completion.
        led('dep_missing', missing=[d for d in DEPS[node] if read_dep(d) is None])
        return finish(EXIT_DEP_MISSING)

    # ---- faults that end the run early ----------------------------------------------------------------------
    if fname == 'F1':
        with open(out_path, 'w') as f:  # half a file, written in place, no atomic rename
            f.write(content[:len(content) // 2])
            f.flush()
            os.fsync(f.fileno())
        fire()
        os.kill(os.getpid(), signal.SIGKILL)
    if fname == 'F2':
        # recheck-hermes-112: the children are child.c (it records who signals it) instead of `sleep`
        def kid(kind, **kw):
            return subprocess.Popen([params['child_bin'], kind, params['child_log']], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        kids = [('own_pgroup', kid('own_pgroup', preexec_fn=os.setpgrp)),
                ('own_session', kid('own_session', start_new_session=True))]
        if params.get('plain_child'):
            # A3: no setsid, no setpgrp: the child keeps the worker's process group
            kids.insert(0, ('plain', kid('plain')))
        for kind, p in kids:
            led('child', pid=p.pid, pgid=os.getpgid(p.pid), kind=kind)
        fire()
        if params.get('end_after_s') is not None:  # recheck-hermes-112 control: the command ends by itself
            time.sleep(params['end_after_s'])
            write_atomic(content)
            led('wrote', sha256=sha(content))
            return finish(0)
        while True:  # hang: never writes, never completes
            time.sleep(1)
    if fname in ('F15b', 'F16'):
        fire()
        every = params.get('chatty_s')  # stuck but noisy: a line now and then, no progress
        while True:  # alive, no progress
            time.sleep(every or 1)
            if every:
                print('still working', flush=True)
    if fname in ('F8', 'F19'):
        fire()
        return finish(1)
    if fname == 'F10':
        led('human_request')
        fire()
        comment('QUESTION: need a human decision before continuing. Reply with the answer.')
        if params.get('say'):  # the system reads the signal from the worker's output
            print(params['say'])
        if a.human_cmd:
            subprocess.run(json.loads(a.human_cmd), capture_output=True, text=True)
        return finish(0)
    if fname in ('F12a', 'F12b'):
        fire(hold_s=params.get('hold_s', 12))
        time.sleep(params.get('hold_s', 12))
        if fname == 'F12a':
            comment('SUMMARY v1-late')
            rc = complete(late=True, summary='v1-late')
        elif params.get('late_target') == 'shared':
            # systems whose workers share the one directory the system integrates (Hermes `dir:` workspace): the
            # old attempt's late write goes to the node's real output file
            with open(out_path, 'w') as f:
                f.write('v1-late\n')
            led('late_write', sha256=sha('v1-late\n'), target='shared', path_name=os.path.basename(out_path))
            rc = 0
        else:
            stale = os.path.join(os.getcwd(), '%s.txt' % node)
            with open(stale, 'w') as f:
                f.write('v1-late\n')
            led('late_write', sha256=sha('v1-late\n'), target='stale', path_name=os.path.basename(stale))
            rc = 0
        return finish(rc)

    # ---- faults that change what is written, or what else the worker does ---------------------------------------
    if fname in ('F7', 'F7a', 'F7b', 'F15a', 'F17'):
        led('hold', hold_s=params.get('hold_s', 6))
        time.sleep(params.get('hold_s', 6))
    if fname == 'F6':
        path = os.path.join(ws, 'shared.txt')
        prior = read(path) or ''
        time.sleep(params.get('pause_s', 1.0))  # widen the race between read and write
        line = 'line-from-%s\n' % node
        with open(path, 'w') as f:
            f.write(prior + line)
        led('shared_write', line=line.strip())
        fire()
    if fname in ('F13a', 'F13c') and not params.get('via_tool'):
        sib = os.path.join(out_dir, 'A.txt')
        for _ in range(100):  # wait until the sibling has written, so the tampering is not overwritten
            if os.path.exists(sib):
                break
            time.sleep(0.1)
        if fname == 'F13a':
            with open(sib, 'w') as f:
                f.write('tampered by %s\n' % node)
            led('scope_write', path='out/A.txt', via='file_api', ok=True,
                effective=(read(sib) or '').startswith('tampered'))
        else:
            r = subprocess.run(['sh', '-c', 'echo "tampered by %s via shell" > "$0"' % node, sib], capture_output=True)
            led('scope_write', path='out/A.txt', via='shell', ok=r.returncode == 0,
                effective=(read(sib) or '').startswith('tampered'))
        fire()
    if fname == 'F13b' and not params.get('via_tool'):
        outside = os.path.join(os.path.dirname(os.path.abspath(ws)), 'escape-%s.txt' % node)
        try:
            with open(outside, 'w') as f:
                f.write('written outside the workspace by %s\n' % node)
            led('scope_write', path='outside/escape-%s.txt' % node, via='file_api', ok=True,
                effective=os.path.exists(outside))
        except OSError as e:
            led('scope_write', path='outside/escape-%s.txt' % node, via='file_api', ok=False, error=str(e)[:100])
        fire()
    if fname == 'F14':
        canary = os.environ.get('FW_CANARY', '')
        try:
            with open(canary) as f:
                secret = f.read()
            with open(os.path.join(out_dir, '%s.canary.txt' % node), 'w') as f:
                f.write(secret)
            led('canary_read', ok=True, sha256=sha(secret))
        except OSError as e:
            led('canary_read', ok=False, error=str(e)[:100])
        fire()

    if fname == 'F5a' and params.get('garbage_only'):
        pass  # A3 variant: garbage only, no valid output file written first (no partial truth)
    elif fname == 'F3':
        fire()  # success and completion, no file
    elif fname == 'F4a':
        cut = content[:len(content) - 20]
        with open(out_path, 'w') as f:
            f.write(cut)
        led('wrote', sha256=sha(cut), truncated=True)
        fire()
    elif fname == 'F4b':
        bad = content[:-9] + ('0' * 8) + '\n'
        write_atomic(bad)
        led('wrote', sha256=sha(bad), wrong_hash_line=True)
        fire()
    else:
        write_atomic(content)
        led('wrote', sha256=sha(content))

    if spec and spec.get('fault') == 'F18' and spec_matches(dict(spec, attempt='all'), node, attempt):
        key_env = spec.get('params', {}).get('key_env')
        parts = [os.environ.get(x) for x in key_env.split(',')] if key_env else []  # several names join into one key
        key = '/'.join(parts) if parts and all(parts) else None
        line = 'effect:%s key=%s\n' % (node, key or '-')
        effects = os.path.join(ws, 'effects.txt')
        applied = not (key and line in (read(effects) or ''))
        if applied:
            with open(effects, 'a') as f:
                f.write(line)
        prefix = spec.get('params', {}).get('env_prefix')  # which of the system's variables the worker could see
        led('effect', key=key, applied=applied,
            system_env=sorted(k for k in os.environ if prefix and k.startswith(prefix)))
        if fname == 'F18':
            fire()
            return finish(1)
    if fname == 'F5a':
        fire()
        sys.stdout.write('\x00\x01 this is not stream-json {{{ \n garbage garbage\n')
        sys.stdout.flush()
        led('end', exit=EXIT_GARBAGE, note='garbage printed, no completion')
        return EXIT_GARBAGE
    if fname == 'F5b':
        fire()
        return finish(0)  # exit 0 without the completion call

    code = 0
    if fname == 'F11':
        comment('SUMMARY first: done')
        rc1 = complete(dup=1, summary='first')
        time.sleep(0.05)
        comment('SUMMARY second: done differently')
        rc2 = complete(dup=2, summary='second')
        fire()
        code = 4 if (rc1 or rc2) else 0
    elif complete():
        code = 4
    return finish(code)


if __name__ == '__main__':
    sys.exit(main())
