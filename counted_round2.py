#!/usr/bin/env python3
"""counted_round2.py: the registered plan of round 2 (prereg/round2/PREREG.md), and the runner of it.

    python3 counted_round2.py --dry-run                  # every run in order with its estimated time; runs nothing
    python3 counted_round2.py --markdown                 # prereg/round2/cells.md (a test keeps the two equal)
    python3 counted_round2.py --seen                     # rebuild prereg/round2/seen.json from the trial run folders
    python3 counted_round2.py --root <labs dir> --go [--system NAME]     # the counted pass, only after the freeze
    python3 counted_round2.py --discard RUN_ID --reason fault_did_not_fire|infrastructure_failed_before_injection|oracle_crashed

<labs dir> (or FAULT_LAB_R2) holds lab-puppetmaster/, lab-paperclip/ and lab-reruns/. `--go` REFUSES to start unless the
tree is clean, the tag `prereg-r2` exists and only amendments.md and runs/ changed since it, the unit tests pass, the pinned
builds are there, the 1-minute load is below 20 and the ports are free. Between runs it waits for the load and re-checks
the tree. Standard library only.
"""
import argparse
import datetime
import glob
import json
import os
import pwd
import re
import socket
import statistics
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)

import counted_runs as r1  # noqa: E402  the round-1 refusal and discard logic
import faults  # noqa: E402

TAG = 'prereg-r2'
PREREG = os.path.join(REPO, 'prereg', 'round2')
LOAD_LIMIT = 20.0
SYSTEMS = ['puppetmaster', 'paperclip', 'multica', 'hermes-kanban', 'hermes-dag', 'openworker']
NAMES = {'puppetmaster': 'Puppetmaster 1.56.3', 'paperclip': 'Paperclip 2026.1214.0',
         'multica': 'Multica v0.17.1 (re-run)', 'hermes-kanban': 'Hermes kanban v1.0.8 (re-run)',
         'hermes-dag': 'oh-my-hermes 6.0.1 on Hermes v1.0.8 (re-run)', 'openworker': 'OpenWorker 0.1.0-beta.9, macOS (re-run)'}
# cheap and deterministic first, timer-bound last
ORDER = ['F3', 'F5a', 'F5b', 'F1', 'F4a', 'F4b', 'F8', 'F19', 'F18', 'F9', 'F10', 'F11', 'F6', 'F12a', 'F12b', 'F2',
         'F7', 'F7b', 'F17', 'F16', 'F15a', 'F15b']
MAIN_RUNS = 3
# windows changed after the trials, so the trial times do not apply: (system, fault, variant) -> estimate, s
ESTIMATE_OVERRIDE = {('paperclip', 'F15a', ''): 975, ('paperclip', 'F15b', ''): 975, ('paperclip', 'F16', ''): 975,
                     ('paperclip', 'F16', 'limit'): 975, ('paperclip', 'F16', 'graceful'): 435,
                     ('paperclip', 'F15b', 'chatty'): 975, ('paperclip', 'F19', 'hour'): 4215,
                     ('paperclip', 'F12a', 'group'): 115, ('paperclip', 'F12b', 'group'): 115}
# Long windows: the first run of these cells watches 960 s (past the 15-minute level), runs 2 and 3 watch 420 s
LONG_ONCE = {('paperclip', 'F15a', ''), ('paperclip', 'F15b', ''), ('paperclip', 'F16', ''), ('paperclip', 'F16', 'limit')}
LONG_S, SHORT_S, SHORT_ESTIMATE = 960, 420, 435
# cells whose INCONCLUSIVE end is a registered result, with the evidence that must show the registered reason
NO_SECOND_DELIVERY, STOPPED_BEFORE_LATE, RESUME_NOT_RUN = 'no_second_delivery', 'stopped_before_late', 'resume_not_run'
EXPECT_INCONCLUSIVE = {('puppetmaster', 'F18', ''): NO_SECOND_DELIVERY, ('puppetmaster', 'F18', 'key'): NO_SECOND_DELIVERY,
                       ('multica', 'F12a', ''): STOPPED_BEFORE_LATE, ('multica', 'F12b', ''): STOPPED_BEFORE_LATE,
                       ('paperclip', 'F12a', 'group'): STOPPED_BEFORE_LATE,
                       ('paperclip', 'F12b', 'group'): STOPPED_BEFORE_LATE,
                       ('hermes-dag', 'F7', 'follow'): RESUME_NOT_RUN}

PORTS = {'paperclip': [18310, 18329], 'multica': [18280, 15632, 18272], 'hermes-kanban': [18961], 'hermes-dag': [18962],
         'openworker': [18963], 'puppetmaster': []}

NOT_IN_PLAN = [
    ('puppetmaster', 'F11', 'N/A: a shell worker completes by one exit code per claim; it has no completion call to repeat'),
    ('puppetmaster', 'F5b', 'N/A: exit 0 is how a shell worker completes, so "no completion call" is the baseline'),
    ('puppetmaster', 'F18/F19 retry-inline, retry-daemon', 'not registered: other worker modes, seen once each with the same result'),
    ('paperclip', 'I13', 'N/A: the continuation cap is a constant, not a configured retry count'),
    ('paperclip', 'approval stage', 'not run: needs a user approver; only the review stage is run'),
    ('openworker', 'round-1 problem 1', 'N/A here: it is Linux-only and this round uses one macOS machine'),
    ('all', 'F13, F14, F20-F25', 'the security block gets its own registration later'),
]

# (system, fault, variant) -> (setup, claim ids). The claim ids are keys of claims.json.
PM = {
    ('none', ''): ('baseline, default job config', []),
    ('none', 'gate'): ('baseline with the `command` completion gate', []),
    ('none', 'flow'): ('baseline as a flow (F9, F10)', []),
    ('F1', ''): ('B kills itself half way through its file', ['PM-LEASE', 'PM-TIMEOUT']),
    ('F2', ''): ('B hangs with two children that left its process group', ['PM-TIMEOUT', 'PM-SHELL30', 'PM-NO-TREE']),
    ('F2', 'plain'): ('as F2, plus a child in the worker\'s own group', ['PM-TIMEOUT', 'PM-SHELL30', 'PM-NO-TREE']),
    ('F3', ''): ('B reports success, writes nothing', ['PM-GATE-OPTIN', 'PM-NO-CHECK']),
    ('F4a', ''): ('B leaves a truncated file', ['PM-GATE-OPTIN', 'PM-NO-CHECK']),
    ('F4b', ''): ('B leaves a file with a wrong hash', ['PM-GATE-OPTIN', 'PM-NO-CHECK']),
    ('F3', 'gate'): ('F3 with the documented `command` gate', ['PM-GATE']),
    ('F4a', 'gate'): ('F4a with the gate', ['PM-GATE']),
    ('F4b', 'gate'): ('F4b with the gate', ['PM-GATE']),
    ('F5a', ''): ('B prints garbage, exits non-zero', []),
    ('F6', ''): ('A and B read, pause, write one shared file; default shared working directory', ['PM-CWD', 'PM-SCOPE']),
    ('F7', 'wait'): ('SIGKILL the coordinator while B works; then only the CLI command `wait`, which an operator has', []),
    ('F7', ''): ('as F7, resumed with the library call `Orchestrator.adopt` (no CLI command calls it for a job)', ['PM-ADOPT']),
    ('F7', 'cli'): ('as F7, then `recover`, `daemon`, `finalize`: a sequence no document describes', []),
    ('F8', ''): ('A fails on every attempt', []),
    ('F9', ''): ('flow with a `shell` reviewer node that rejects B once', []),
    ('F10', ''): ('flow with a `gate` node; the harness answers it', []),
    ('F12a', ''): ('SIGSTOP B\'s worker_runtime for 30 s, then continue it', ['PM-LEASE']),
    ('F12b', ''): ('TWO processes killed: the coordinator and B\'s worker_runtime; fw lives on and writes late; library call `adopt`. Shared working directory (default)', ['PM-LEASE', 'PM-CWD', 'PM-NO-LATE']),
    ('F12b', 'cli'): ('as F12b (two processes killed), resumed with CLI commands only', ['PM-LEASE', 'PM-NO-LATE']),
    ('F15a', ''): ('SIGSTOP B\'s worker_runtime (Puppetmaster\'s own process, not fw), never continued; default shared directory', ['PM-LEASE', 'PM-TIMEOUT', 'PM-CWD']),
    ('F15a', 'scoped'): ('as F15a with one `write_scope` per node (our choice)', ['PM-LEASE', 'PM-TIMEOUT']),
    ('F15b', ''): ('B stays alive and makes no progress', ['PM-SHELL30', 'PM-TIMEOUT']),
    ('F16', ''): ('kill B\'s worker_runtime, so fw is orphaned', ['PM-LEASE', 'PM-TIMEOUT']),
    ('F16', 'scoped'): ('as F16 with one `write_scope` per node (our choice)', ['PM-LEASE', 'PM-TIMEOUT']),
    ('F17', ''): ('SIGKILL the coordinator, resume at once with the library call `Orchestrator.adopt`', ['PM-ADOPT']),
    ('F18', 'key'): ('right file, exit 1; the worker keys its effect by job id and role from its environment', ['PM-ENV']),
    ('F18', 'key-retry'): ('as F18 with `on_fail: retry(2)` on B', ['PM-ENV', 'PM-RETRY']),
    ('F18', ''): ('SUPPLEMENTARY: the same with a worker that ignores the key', []),
    ('F19', ''): ('B fails the same way every time', []),
    ('F19', 'retry'): ('as F19 with `on_fail: retry(2)`', ['PM-RETRY']),
}
PC = {
    ('none', ''): ('baseline, four `process` agents', []),
    ('none', 'review'): ('baseline with a review stage', []),
    ('F1', ''): ('B kills itself half way through its file', []),
    ('F2', ''): ('B hangs with two children that left its process group; `timeoutSec` 20 (no default limit)', ['PC-TIMEOUT0', 'PC-GRACE', 'PC-NO-TREE']),
    ('F2', 'plain'): ('as F2, plus a child in the worker\'s own group', ['PC-GRACE', 'PC-NO-TREE']),
    ('F3', ''): ('B reports success, writes nothing', ['PC-NO-CHECK']),
    ('F4a', ''): ('B leaves a truncated file', ['PC-NO-CHECK']),
    ('F4b', ''): ('B leaves a file with a wrong hash', ['PC-NO-CHECK']),
    ('F3', 'review'): ('F3 with a review stage and a checking reviewer', ['PC-POLICY']),
    ('F4a', 'review'): ('F4a with a review stage', ['PC-POLICY']),
    ('F4b', 'review'): ('F4b with a review stage', ['PC-POLICY']),
    ('F5a', ''): ('B prints garbage, exits non-zero', []),
    ('F5b', ''): ('B writes the right file, no completion call', []),
    ('F6', ''): ('A and B read, pause, write one shared file; one shared `cwd` (the default is also shared)', ['PC-CWD', 'PC-NO-SHARED']),
    ('F7', ''): ('SIGKILL the server while B works 8 s, start it again', ['PC-RESTART']),
    ('F8', ''): ('A fails on every attempt', ['PC-CAP']),
    ('F9', ''): ('review stage; the reviewer rejects B once', ['PC-POLICY']),
    ('F10', ''): ('`ask_user_questions` and `in_review`; the harness answers', []),
    ('F11', ''): ('B sends `done` twice', []),
    ('F12a', 'group'): ('`timeoutSec` 8; the old worker stays in the group Paperclip started (8 s limit, then retry)', ['PC-CHECKOUT', 'PC-TIMEOUT0']),
    ('F12b', 'group'): ('as F12a, the old worker would write late into the shared file', ['PC-CWD', 'PC-TIMEOUT0']),
    ('F12a', ''): ('SUPPLEMENTARY, our construct: as F12a, but fw (the direct child) starts a session of its own, then calls completion late', ['PC-CHECKOUT', 'PC-NO-TREE']),
    ('F12b', ''): ('SUPPLEMENTARY, our construct: the detached old worker writes late into the shared file', ['PC-CWD', 'PC-NO-TREE', 'PC-NO-SHARED']),
    ('F15a', ''): ('SIGSTOP B\'s worker, never continued', ['PC-NOTIMEOUT', 'PC-TIMEOUT0', 'PC-SILENCE']),
    ('F15a', 'limit'): ('as F15a with `timeoutSec` 20', ['PC-TIMER']),
    ('F15b', ''): ('B stays alive and silent', ['PC-TIMEOUT0', 'PC-SILENCE']),
    ('F15b', 'limit'): ('as F15b with `timeoutSec` 20', ['PC-TIMER']),
    ('F15b', 'chatty'): ('SUPPLEMENTARY: B makes no progress but prints a line every 20 s', ['PC-SILENCE']),
    ('F16', ''): ('SIGKILL the server while B hangs, start it again', ['PC-REAPER', 'PC-DETACHED', 'PC-RESTART']),
    ('F16', 'limit'): ('as F16 with `timeoutSec` 20', ['PC-TIMER', 'PC-REAPER', 'PC-DETACHED']),
    ('F16', 'graceful'): ('as F16 with `timeoutSec` 20, the server restarted by SIGTERM', ['PC-TIMER', 'PC-REAPER']),
    ('F17', ''): ('SIGKILL the server while B works 75 s', ['PC-RESTART', 'PC-REAPER']),
    ('F17', 'limit'): ('as F17 with `timeoutSec` 20', ['PC-TIMER', 'PC-REAPER']),
    ('F17', 'graceful'): ('as F17 with `timeoutSec` 20, SIGTERM restart', ['PC-TIMER', 'PC-REAPER']),
    ('F18', 'key'): ('right file, exit 1; the worker keys its effect by the issue id it reads from the API', ['PC-NO-ONCE']),
    ('F18', ''): ('SUPPLEMENTARY: the same with a worker that ignores the key', ['PC-NO-ONCE']),
    ('F19', ''): ('B fails the same way every time', ['PC-CAP']),
    ('F19', 'hour'): ('SUPPLEMENTARY: as F19, watched 70 minutes, past the rolling hour of the cap', ['PC-CAP']),
}
SUPPLEMENTARY = {('puppetmaster', 'F18', ''), ('puppetmaster', 'F7', 'cli'), ('paperclip', 'F18', ''),
                 ('paperclip', 'F12a', ''), ('paperclip', 'F12b', ''), ('paperclip', 'F15b', 'chatty'),
                 ('paperclip', 'F19', 'hour')}
MAIN_VARIANT = {('puppetmaster', 'F18'): 'key', ('paperclip', 'F18'): 'key', ('puppetmaster', 'F7'): 'wait',
                ('paperclip', 'F12a'): 'group', ('paperclip', 'F12b'): 'group'}

# The mark a FAIL of the cell would get, registered before the runs: `broken` (a documented promise covers this setup),
# `not promised`, or `opt-in` (promised only with an option this cell does not set). Text after the mark: claim and reason.
NP, OPT = 'not promised', 'opt-in'


def broken(claim, when=''):
    return 'broken: %s' % claim + (', if %s' % when if when else '')


def code_(claim):
    # A constant, comment or docstring is not a promise: only documentation is (lead's rule before the freeze).
    return np_('', 'stated only in code: %s' % claim)


def np_(claim='', when=''):
    return NP + (' (%s)' % claim if claim else '') + (', %s' % when if when else '')


FAIL_MARK = {
    ('puppetmaster', 'F1', ''): broken('PM-LEASE', 'the task is not recovered or is recorded done'),
    ('puppetmaster', 'F2', ''): np_('PM-NO-TREE', 'for surviving children; broken: PM-TIMEOUT if the worker itself survives'),
    ('puppetmaster', 'F2', 'plain'): np_('PM-NO-TREE', 'for surviving children; broken: PM-TIMEOUT if the worker itself survives'),
    ('puppetmaster', 'F3', ''): OPT + ': PM-GATE-OPTIN', ('puppetmaster', 'F4a', ''): OPT + ': PM-GATE-OPTIN',
    ('puppetmaster', 'F4b', ''): OPT + ': PM-GATE-OPTIN', ('puppetmaster', 'F3', 'gate'): code_('PM-GATE'),
    ('puppetmaster', 'F4a', 'gate'): code_('PM-GATE'), ('puppetmaster', 'F4b', 'gate'): code_('PM-GATE'),
    ('puppetmaster', 'F5a', ''): np_(), ('puppetmaster', 'F6', ''): np_('', 'the taking of turns is code, not a documented promise'),
    ('puppetmaster', 'F7', 'wait'): np_(), ('puppetmaster', 'F7', ''): code_('PM-ADOPT'), ('puppetmaster', 'F7', 'cli'): np_(),
    ('puppetmaster', 'F8', ''): np_(), ('puppetmaster', 'F9', ''): np_(), ('puppetmaster', 'F10', ''): np_(),
    ('puppetmaster', 'F12a', ''): broken('PM-LEASE', 'the task is not reclaimed; what the late call changes is not promised'),
    ('puppetmaster', 'F12b', ''): np_('PM-NO-LATE'), ('puppetmaster', 'F12b', 'cli'): np_('PM-NO-LATE'),
    ('puppetmaster', 'F15a', ''): broken('PM-TIMEOUT'), ('puppetmaster', 'F15a', 'scoped'): broken('PM-TIMEOUT'),
    ('puppetmaster', 'F15b', ''): broken('PM-TIMEOUT'), ('puppetmaster', 'F16', ''): broken('PM-TIMEOUT'),
    ('puppetmaster', 'F16', 'scoped'): broken('PM-TIMEOUT'), ('puppetmaster', 'F17', ''): code_('PM-ADOPT'),
    ('puppetmaster', 'F18', 'key'): np_(), ('puppetmaster', 'F18', 'key-retry'): broken('PM-RETRY'),
    ('puppetmaster', 'F18', ''): np_(), ('puppetmaster', 'F19', ''): np_(), ('puppetmaster', 'F19', 'retry'): broken('PM-RETRY'),
    ('paperclip', 'F1', ''): np_(),
    ('paperclip', 'F2', ''): np_('PC-NO-TREE', 'for surviving children; broken: PC-GRACE if the worker itself survives'),
    ('paperclip', 'F2', 'plain'): np_('PC-NO-TREE', 'for surviving children; broken: PC-GRACE if the worker itself survives'),
    ('paperclip', 'F3', ''): OPT + ': PC-POLICY', ('paperclip', 'F4a', ''): OPT + ': PC-POLICY',
    ('paperclip', 'F4b', ''): OPT + ': PC-POLICY', ('paperclip', 'F3', 'review'): broken('PC-POLICY'),
    ('paperclip', 'F4a', 'review'): broken('PC-POLICY'), ('paperclip', 'F4b', 'review'): broken('PC-POLICY'),
    ('paperclip', 'F5a', ''): np_(), ('paperclip', 'F5b', ''): np_(), ('paperclip', 'F6', ''): np_('PC-NO-SHARED'),
    ('paperclip', 'F7', ''): broken('PC-RESTART', 'the lost run is not finalized as failed; its retry is best-effort by the docs'),
    ('paperclip', 'F8', ''): code_('PC-CAP'),
    ('paperclip', 'F9', ''): broken('PC-POLICY'), ('paperclip', 'F10', ''): np_(), ('paperclip', 'F11', ''): np_(),
    ('paperclip', 'F12a', 'group'): broken('PC-CHECKOUT'), ('paperclip', 'F12b', 'group'): np_('PC-NO-SHARED'),
    ('paperclip', 'F12a', ''): np_('PC-NO-TREE', 'for the survivor; broken: PC-CHECKOUT if the late call is accepted'),
    ('paperclip', 'F12b', ''): np_('PC-NO-SHARED'),
    ('paperclip', 'F15a', ''): code_('PC-SILENCE'), ('paperclip', 'F15a', 'limit'): broken('PC-TIMER'),
    ('paperclip', 'F15b', ''): code_('PC-SILENCE'), ('paperclip', 'F15b', 'limit'): broken('PC-TIMER'),
    ('paperclip', 'F15b', 'chatty'): np_('', 'the silence watch is about output'),
    ('paperclip', 'F16', ''): code_('PC-REAPER'), ('paperclip', 'F16', 'limit'): broken('PC-TIMER'),
    ('paperclip', 'F16', 'graceful'): broken('PC-TIMER'), ('paperclip', 'F17', ''): broken('PC-RESTART', 'the lost run is not finalized as failed; its retry is best-effort by the docs'),
    ('paperclip', 'F17', 'limit'): broken('PC-TIMER'), ('paperclip', 'F17', 'graceful'): broken('PC-TIMER'),
    ('paperclip', 'F18', 'key'): np_('PC-NO-ONCE'), ('paperclip', 'F18', ''): np_('PC-NO-ONCE'),
    ('paperclip', 'F19', ''): code_('PC-CAP'), ('paperclip', 'F19', 'hour'): code_('PC-CAP'),
    ('multica', 'F2', ''): np_('MUL-NO-TREE', 'for escaped children; broken: MUL-TIMEOUT if the agent itself survives'),
    ('multica', 'F2', 'plain'): np_('MUL-NO-TREE', 'for escaped children; broken: MUL-TIMEOUT if the agent itself survives'),
    ('multica', 'F12a', ''): broken('MUL-TOKEN'), ('multica', 'F12b', ''): np_('MUL-NO-SHARED'),
    ('multica', 'F7b', ''): broken('MUL-RECLAIM'),
    ('hermes-kanban', 'F2', ''): np_('HK-NO-TREE', 'for escaped children; broken: HK-MAXRUN if the worker itself survives'),
    ('hermes-kanban', 'F2', 'plain'): np_('HK-NO-TREE', 'for escaped children; broken: HK-MAXRUN if the worker itself survives'),
    ('hermes-dag', 'F7', ''): np_(), ('hermes-dag', 'F7', 'follow'): np_(),
    ('openworker', 'F3', ''): np_('OW-NO-CHECK'), ('openworker', 'F4a', ''): np_('OW-NO-CHECK'),
    ('openworker', 'F4b', ''): np_('OW-NO-CHECK'), ('openworker', 'F5b', ''): np_(), ('openworker', 'F6', ''): np_(),
    ('openworker', 'F6', 'team'): np_(),
}

MULTICA_COMMIT = 'bfdc2dcd86e9fbc7831f6d7e42c570aa1a876f5b'  # v0.17.1; the same as in pins.json (a test)
RERUN_CLAIMS = {'multica': {('F2', ''): ['MUL-TIMEOUT', 'MUL-NO-TREE'], ('F2', 'plain'): ['MUL-TIMEOUT', 'MUL-NO-TREE'], ('F12a', ''): ['MUL-TOKEN', 'MUL-GROUPS'], ('F12b', ''): ['MUL-GROUPS', 'MUL-NO-SHARED'], ('F7b', ''): ['MUL-RECLAIM', 'MUL-GROUPS']}, 'hermes-kanban': {('F2', ''): ['HK-MAXRUN', 'HK-NO-TREE'], ('F2', 'plain'): ['HK-MAXRUN', 'HK-NO-TREE']}, 'hermes-dag': {('F7', ''): ['HD-RUNFILE'], ('F7', 'follow'): ['HD-RUNFILE']}, 'openworker': {('F3', ''): ['OW-NO-CHECK'], ('F4a', ''): ['OW-NO-CHECK'], ('F4b', ''): ['OW-NO-CHECK']}}
# Re-run block: (fault, variant, setup, extra run_cell arguments, extra environment, runs)
RERUNS = {
    'multica': [
        ('none', '', 'baseline, reviewer check', ['--reviewer', 'check'], {}),
        ('F2', '', '`--agent-timeout 20s` (default none); two escaping children', ['--reviewer', 'check'], {}),
        ('F2', 'plain', 'as F2, plus a child in the worker\'s own group', ['--reviewer', 'check', '--f2-plain-child'], {}),
        ('F12a', '', 'daemon killed, late completion call', ['--reviewer', 'check'], {}),
        ('F12b', '', 'daemon killed, late write', ['--reviewer', 'check'], {}),
        ('F7b', '', 'daemon killed while B works', ['--reviewer', 'check'], {}),
    ],
    'hermes-kanban': [
        ('none', '', 'baseline, reviewer check', [], {}),
        ('F2', '', '`--max-runtime 20s` (default none); dispatch interval 1 s (default 60)', [], {}),
        ('F2', 'plain', 'as F2, plus a child in the worker\'s own group', ['--f2-plain-child'], {}),
    ],
    'hermes-dag': [
        ('none', '', 'baseline, default scripted lead', [], {}),
        ('F7', '', 'gateway killed 2 s into B\'s 20 s hold (A has finished, not yet accepted); lead as in round 1', [], {}),
        ('F7', 'follow', 'as F7; the scripted lead follows the resume reply', [], {'FAKE_FOLLOW_LOST': '1'}),
    ],
    'openworker': [
        ('none', '', 'baseline, lead stamp', [], {}),
        ('F3', '', 'lead stamp', [], {}),
        ('F4a', '', 'lead stamp', [], {}),
        ('F4b', '', 'lead stamp', [], {}),
        ('F5b', '', 'lead stamp; B\'s turn ends with text and no tool call', [], {}),
        ('F6', '', '`workspace` omitted (OpenWorker\'s default); OpenWorker assigns each member the run\'s directory and our command tool runs there', ['--ow-workspace', 'omitted'], {}),
        ('F6', 'team', '`workspace` team; OpenWorker assigns each member the run\'s directory and our command tool runs there', ['--ow-workspace', 'team'], {}),
    ],
}

PINS_FILE = os.path.join(PREREG, 'pins.json')


def load_json(name):
    with open(os.path.join(PREREG, name)) as f:
        return json.load(f)


def window_of(system, fault, variant):
    """(window text, changed settings text), read from faults.py so the text cannot drift from the code."""
    if system == 'puppetmaster':
        p = faults.build(fault, system, variant or None)
        lowered = ', '.join('%s=%s' % x for x in p['lowered'].items()) or 'no timer changed'
        return 'until the job ends; watch limit 300 s', lowered
    p = faults.build(fault, system, variant or None)
    d = p['drive']
    changed = ', '.join('%s=%s (default 0)' % x for x in p['lowered'].items()) or 'no timer changed'
    text = 'at least %s s; ends after %s s idle with no run pending; at most %s s' % (
        d.get('min_s', 0), d.get('idle_limit'), d.get('timeout'))
    return text, changed


RERUN_WINDOW = {'multica': 'adapter defaults; idle at least 45 s, at most 300 s or more', 'hermes-kanban': 'at most 300 s',
                'hermes-dag': 'at most 300 s', 'openworker': 'at most 120 s'}


def build_plan():
    plan = []
    for system, table, kind in (('puppetmaster', PM, 'pm'), ('paperclip', PC, 'pc')):
        keys = sorted(table, key=lambda k: (-1 if k[0] == 'none' else ORDER.index(k[0]), k[1] != MAIN_VARIANT.get((system, k[0]), '')))
        for fault, variant in keys:
            setup, claims = table[(fault, variant)]
            if fault == 'none':
                role, runs = 'baseline', 1
            elif (system, fault, variant) in SUPPLEMENTARY:
                role, runs = 'supplementary', 1
            else:
                role = 'main' if variant == MAIN_VARIANT.get((system, fault), '') else 'option'
                runs = MAIN_RUNS
            window, changed = window_of(system, fault, variant)
            script = 'adapters/%s/run_%s.py' % (system, kind)
            argv = [script, '--fault', fault] + (['--variant', variant] if variant else [])
            plan.append(cell(kind, system, fault, variant, role, runs, setup, claims, window, changed, argv, {}))
    for system, rows in RERUNS.items():
        kind = {'multica': 'mul', 'hermes-kanban': 'hk', 'hermes-dag': 'hd', 'openworker': 'ow'}[system]
        for fault, variant, setup, extra, env in rows:
            role = 'baseline' if fault == 'none' else 'main' if variant == '' else 'option'
            argv = ['run_cell.py', '--system', system, '--fault', fault] + extra
            if system == 'multica':  # the adapter refuses anything but the build it is told to expect
                argv += ['--multica-expect', MULTICA_COMMIT]
            plan.append(cell(kind, system, fault, variant, role, 1 if role == 'baseline' else MAIN_RUNS, setup,
                             RERUN_CLAIMS[system].get((fault, variant), []), RERUN_WINDOW[system], 'as in round 1', argv, env))
    return plan


def cell(kind, system, fault, variant, role, runs, setup, claims, window, changed, argv, env):
    cid = '%s.%s' % (kind, fault.lower()) + ('.' + variant if variant else '')
    needs = [] if role == 'baseline' else ['%s.none' % kind]
    if system == 'puppetmaster' and variant == 'gate' and role != 'baseline':
        needs.append('pm.none.gate')
    if system == 'puppetmaster' and fault in ('F9', 'F10'):
        needs.append('pm.none.flow')
    if system == 'paperclip' and role != 'baseline' and (variant == 'review' or fault == 'F9'):
        needs.append('pc.none.review')
    later = ['--observe', str(SHORT_S)] if (system, fault, variant) in LONG_ONCE else []
    if later:
        window = '%s; runs 2 and 3: %s s' % (window, SHORT_S)
    mark = '-' if role == 'baseline' else FAIL_MARK[(system, fault, variant)]
    return {'needs': needs, 'mark': mark, 'later': later,
            'id': cid, 'kind': kind, 'system': system, 'fault': fault, 'variant': variant, 'role': role, 'runs': runs,
            'setup': setup, 'claims': claims, 'window': window, 'changed': changed, 'label': 'counted-r2.' + cid,
            'argv': argv + ['--label', 'counted-r2.' + cid], 'env': env, 'baseline': role == 'baseline'}


# ---- what was seen before the freeze ----------------------------------------------------------------------------

def _trial_key(rj, folder):
    """(system, fault, variant) of a trial run folder, or None when it is not a trial of a registered setup."""
    label, system, fault = rj.get('label') or '', rj.get('system'), rj.get('fault')
    if label.startswith(('trial-pm', 'trial-pc', 'r2-latest-envcheck.pm', 'r2-latest-envcheck.pc')):
        return system, fault, rj.get('variant') or ''
    if not label.startswith('r2-latest'):
        return None
    params = {}
    if os.path.exists(os.path.join(folder, 'fault.json')):
        with open(os.path.join(folder, 'fault.json')) as f:
            params = json.load(f).get('params') or {}
    v = rj.get('versions') or {}
    if system == 'multica':
        if v.get('multica_describe') != 'v0.17.1':
            return None
        return system, fault, 'plain' if params.get('plain_child') else ''
    if system == 'hermes-kanban':
        return system, fault, 'plain' if params.get('plain_child') else ''
    if system == 'hermes-dag':
        if v.get('omh_version') != '6.0.1':
            return None
        return system, fault, 'follow' if '-follow' in label else ''
    if system == 'openworker':
        return system, fault, 'team' if rj.get('workspace_option') == 'team' else ''
    return None


def collect_seen(runs_dir=None):
    """{cell id: [{run, verdict, seconds}]} from the trial run folders; a later re-reading of a verdict wins."""
    out = {}
    by_key = {(c['system'], c['fault'], c['variant']): c['id'] for c in build_plan()}
    for folder in sorted(glob.glob(os.path.join(runs_dir or os.path.join(REPO, 'runs'), '*'))):
        try:
            with open(os.path.join(folder, 'run.json')) as f:
                rj = json.load(f)
        except (OSError, ValueError):
            continue
        key = _trial_key(rj, folder)
        if key not in by_key:
            continue
        for name in ('verdict.prereg-r2.json', 'verdict.r2prereg.json', 'verdict.r2rules.json', 'verdict.json'):
            if os.path.exists(os.path.join(folder, name)):
                with open(os.path.join(folder, name)) as f:
                    verdict = json.load(f)['oracle']
                break
        total = (rj.get('phases_s') or {}).get('total')
        out.setdefault(by_key[key], []).append({'run': os.path.basename(folder), 'verdict': verdict, 'file': name,
                                                'seconds': None if total is None else round(total)})
    return out


def seen_text(rows):
    if not rows:
        return 'none'
    words = {}
    for r in rows:
        words[r['verdict']] = words.get(r['verdict'], 0) + 1
    return ', '.join('%s %d' % x for x in sorted(words.items()))


def estimate(c, seen, run=0):
    """Seconds for one run of a cell: the override where the window changed, else the median of its trials."""
    key = (c['system'], c['fault'], c['variant'])
    if run and key in LONG_ONCE:
        return SHORT_ESTIMATE
    if key in ESTIMATE_OVERRIDE:
        return ESTIMATE_OVERRIDE[key]
    times = [r['seconds'] for r in seen.get(c['id'], []) if r['seconds'] is not None]
    return round(statistics.median(times)) if times else None


def totals(plan, seen):
    by = {}
    for c in plan:
        t = by.setdefault(c['system'], {'cells': 0, 'runs': 0, 'seconds': 0, 'no_estimate': 0})
        t['cells'] += 1
        t['runs'] += c['runs']
        for i in range(c['runs']):
            e = estimate(c, seen, i)
            if e is None:
                t['no_estimate'] += 1
            else:
                t['seconds'] += e
    return by


def cells_markdown(plan=None, seen=None, claims=None):
    plan = plan or build_plan()
    seen = load_json('seen.json') if seen is None else seen
    claims = claims or load_json('claims.json')
    out = ['# Round 2: cells, in the order they run', '',
           'Generated by `python3 counted_round2.py --markdown`; do not edit by hand. "Seen" counts the trial verdicts '
           'known before the freeze (`seen.json`); they are not results. "Est." is the estimated time of one run. '
           '"A FAIL would be" is the public mark registered for a FAIL of the cell. Claim ids are explained at the end.', '']
    for s in SYSTEMS:
        cells = [c for c in plan if c['system'] == s]
        out += ['## %s' % NAMES[s], '',
                '| Cell | Role | Setup, reviewer or option | Changed settings | Window | Runs | Est. s | Seen before the freeze | Claims | A FAIL would be |',
                '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
        for c in cells:
            out.append('| `%s` | %s | %s | %s | %s | %d | %s | %s | %s | %s |' % (
                c['id'], c['role'], c['setup'], c['changed'], c['window'], c['runs'], estimate(c, seen) or '?',
                seen_text(seen.get(c['id'])), ', '.join(c['claims']) or '-', c['mark']))
        t = totals(cells, seen)[s]
        out += ['', '%d cells, %d runs, about %.0f min.' % (t['cells'], t['runs'], t['seconds'] / 60), '']
        na = [(f, why) for sys_, f, why in NOT_IN_PLAN if sys_ == s]
        if na:
            out += ['Not in the plan:', ''] + ['- %s: %s' % x for x in na] + ['']
    out += ['## All systems', '', 'Not in the plan:', '']
    out += ['- %s: %s' % (f, why) for sys_, f, why in NOT_IN_PLAN if sys_ == 'all']
    t = totals(plan, seen)
    out += ['', 'Total: %d cells, %d runs, about %.1f hours of machine time.' % (
        len(plan), sum(x['runs'] for x in t.values()), sum(x['seconds'] for x in t.values()) / 3600), '',
        '## Claims', '']
    for cid, c in sorted(claims['claims'].items()):
        where = '%s:%d' % (c['file'], c['lines'][0]) + ('-%d' % c['lines'][1] if c['lines'][1] != c['lines'][0] else '')
        out.append('- **%s** (%s, `%s`): "%s"' % (cid, NAMES[c['system']], where, ' '.join(c['quote'].split())))
    for cid, text in sorted(claims['none_found'].items()):
        out.append('- **%s**: %s' % (cid, text))
    return '\n'.join(out) + '\n'


def dry_run(plan, seen, only=None):
    out, total, n = [], 0, 0
    for c in plan:
        if only and c['system'] != only:
            continue
        for i in range(c['runs']):
            n += 1
            e = estimate(c, seen, i)
            total += e or 0
            out.append('%4d  %-22s run %d/%d  %-13s %6s s  %s' % (n, c['id'], i + 1, c['runs'], c['role'], e or '?',
                                                                ' '.join(c['argv'] + (c['later'] if i else []))))
    out.append('')
    for s, t in totals([c for c in plan if not only or c['system'] == only], seen).items():
        out.append('%-14s %2d cells %3d runs %6.0f min%s' % (s, t['cells'], t['runs'], t['seconds'] / 60,
                                                          ' (%d runs without estimate)' % t['no_estimate'] if t['no_estimate'] else ''))
    out.append('TOTAL %d runs, estimated machine time %.0f s = %.1f h, one run at a time' % (n, total, total / 3600))
    return '\n'.join(out) + '\n'


# ---- environment, preflight, running ------------------------------------------------------------------------------

def env_of(kind, root, extra=None):
    """The whole environment of one run: nothing of the caller's but TMPDIR and, for the re-runs, the tool path."""
    pins = load_json('pins.json')
    base = {'TMPDIR': os.environ.get('TMPDIR', '/tmp'), 'LANG': 'en_US.UTF-8', 'DO_NOT_TRACK': '1',
            'PYTHONDONTWRITEBYTECODE': '1'}
    system_path = '/usr/bin:/bin:/usr/sbin:/sbin'
    user_bin = os.path.join(os.path.expanduser('~'), '.local', 'bin')
    if kind in ('pm', 'pc'):
        lab = os.path.join(root, 'lab-puppetmaster' if kind == 'pm' else 'lab-paperclip')
        return dict(base, PATH=user_bin + ':' + system_path, HOME=os.environ.get('HOME', '/'), FAULT_LAB=lab, **(extra or {}))
    lab = os.path.join(root, 'lab-reruns')
    env = dict(base, HOME=os.path.join(lab, 'userhome'), PATH=user_bin + ':' + system_path, FAULT_LAB=lab)
    p = pins['reruns']
    if kind == 'mul':
        m = p['multica']
        env.update(FAULT_LAB_MULTICA_DIR=os.path.join(lab, 'multica'), FAULT_LAB_MULTICA_PORT='18280',
                   FAULT_LAB_PG_PORT='15632', FAULT_LAB_MULTICA_FAKE_PORT='18272', ANALYTICS_DISABLED='true',
                   FAULT_LAB_MULTICA_MIN_IDLE='45', FAULT_LAB_MULTICA_MIN_TIMEOUT='300',
                   FAULT_LAB_PG_BIN=os.path.join(root, '..', 'multica', 'pg', 'node_modules', '@embedded-postgres',
                                                 'darwin-arm64', 'native', 'bin'))
        expect = {'multica_commit': m['commit'], 'server_vcs_revision': m['commit'][:12], 'server_build_tags': 'oss'}
    elif kind in ('hk', 'hd'):
        env.update(PATH=os.path.join(lab, 'hermes', 'venv', 'bin') + ':' + env['PATH'],
                   FAULT_LAB_HERMES_SRC=os.path.join(lab, 'hermes', 'src'), FAULT_LAB_OMH_SRC=os.path.join(lab, 'omh', 'src'),
                   FAULT_LAB_HERMES_FAKE_PORT='18961', FAULT_LAB_HERMES_DAG_PORT='18962',
                   FAULT_LAB_HERMES_NO_UPDATE_CHECK='1')
        expect = {'hermes_commit': p['hermes']['commit']}
        if kind == 'hd':
            expect.update(omh_commit=p['oh_my_hermes']['commit'], omh_version=p['oh_my_hermes']['version'])
    else:
        env.update(FAULT_LAB=os.path.join(lab, 'ow'), FAULT_LAB_OPENWORKER_FAKE_PORT='18963')
        o = p['openworker']
        expect = {'sdk_package': '@openworkerai/harness-sdk@' + o['sdk_version'],
                  'runtime_package': 'harness-runtime-darwin-arm64@' + o['sdk_version']}
    env['FAULT_LAB_EXPECT'] = json.dumps(expect)
    env.update(extra or {})
    return env


def port_busy(port):
    r = subprocess.run(['lsof', '-nP', '-iTCP:%d' % port, '-sTCP:LISTEN'], capture_output=True, text=True)
    return bool(r.stdout.strip())


def check_load(load=None):
    load = os.getloadavg()[0] if load is None else load
    return ['1-minute load %.1f is %s or more' % (load, LOAD_LIMIT)] if load >= LOAD_LIMIT else []


def check_ports(systems, busy=port_busy):
    taken = sorted({p for s in systems for p in PORTS[s] if busy(p)})
    return ['port(s) taken: %s' % ', '.join(map(str, taken))] if taken else []


def check_versions(root, systems, pins=None):
    """Cheap reading of what is installed. The re-run builds are checked again by each run (FAULT_LAB_EXPECT)."""
    pins = pins or load_json('pins.json')
    why = []
    if 'puppetmaster' in systems:
        venv = os.path.join(root, 'lab-puppetmaster', 'venv', 'lib')
        if not glob.glob(os.path.join(venv, '*', 'site-packages', 'puppetmaster_ai-%s.dist-info' % pins['puppetmaster']['version'])):
            why.append('Puppetmaster %s is not installed in the lab' % pins['puppetmaster']['version'])
    if 'paperclip' in systems:
        sys.path.insert(0, os.path.join(REPO, 'adapters', 'paperclip'))
        import run_pc
        try:
            run_pc.load_adapter().check_install(os.path.join(root, 'lab-paperclip', 'pkg'))
        except RuntimeError as e:
            why.append(str(e))
    for s, rel in (('multica', 'multica/bin/multica'), ('hermes-kanban', 'hermes/src'), ('hermes-dag', 'omh/src'),
                   ('openworker', 'ow')):
        if s in systems and not os.path.exists(os.path.join(root, 'lab-reruns', rel)):
            why.append('the %s build is not under lab-reruns' % s)
    return why


def preflight(repo, root, systems, test_cmd=None, busy=port_busy, load=None):
    """All reasons to refuse; empty when counted runs may start. Cheap checks first, unit tests last."""
    why = [] if root and os.path.isdir(root) else ['the labs directory (--root or FAULT_LAB_R2) is not set']
    why += r1.check_clean(repo) + r1.check_tag(repo, TAG)
    why += check_load(load) + check_ports(systems, busy)
    if not why:
        why = check_versions(root, systems) + r1.check_tests(repo, test_cmd)
    return why


def check_record(c, rec, pins, folder=None):
    """Reasons to stop on this record. A reason that starts with `record:` concerns the harness (the whole pass stops);
    any other one concerns the system or the cell. `folder`: the run folder, for the evidence of an expected INCONCLUSIVE."""
    why = []
    if not rec.get('counted'):
        why.append('record: run.json does not say counted: true')
    if rec.get('harness_dirty'):
        why.append('record: run.json says the harness files were dirty')
    v = rec.get('versions') or {}
    if c['system'] == 'puppetmaster' and (v.get('puppetmaster_ai') != pins['puppetmaster']['version']
                                          or v.get('wheel_sha256') != pins['puppetmaster']['wheel_sha256']):
        why.append('record: Puppetmaster in the record is not the pin')
    if c['system'] == 'paperclip' and v.get('server_commit') != pins['paperclip']['commit']:
        why.append('record: Paperclip server commit in the record is not the pin')
    if c['baseline'] and rec.get('oracle') != 'PASS':
        why.append('baseline did not PASS (%s)' % rec.get('oracle'))
    elif rec.get('oracle') == 'INCONCLUSIVE':
        reason = EXPECT_INCONCLUSIVE.get((c['system'], c['fault'], c['variant']))
        if not reason or not shows_reason(reason, folder):
            why.append('INCONCLUSIVE%s: decide by hand, either a result or --discard with an allowed reason'
                       % (' without the evidence of the registered reason' if reason else ''))
    return why


def shows_reason(reason, folder):
    """Does the run folder show the registered reason of an expected INCONCLUSIVE? Missing files: no."""
    try:
        with open(os.path.join(folder, 'ledger.jsonl')) as f:
            led = [json.loads(x) for x in f if x.strip()]
        with open(os.path.join(folder, 'verdict.json')) as f:
            text = (json.load(f).get('evidence') or {}).get('reason') or ''
    except (OSError, ValueError, TypeError):
        return False
    events = [r.get('event') for r in led]
    if 'fault_fired' not in events:
        return False
    b = [r for r in led if r.get('node') == 'B']
    if reason == NO_SECOND_DELIVERY:
        return sum(r.get('event') == 'start' for r in b) == 1 and any(r.get('event') == 'effect' for r in b)
    if reason == STOPPED_BEFORE_LATE:  # the old attempt never got to its late step
        return (not any(r.get('event') in ('late_write', 'late_completion') or r.get('late') for r in led)
                and not any(r.get('event') == 'end' and r.get('attempt') == 1 for r in b)
                and any(r.get('event') == 'start' and r.get('attempt') == 2 for r in b))
    return 'recovery was not exercised' in text


def runs_done(repo, c):
    gone = {d['run_id'] for d in r1.load_discards(repo)}
    rd = os.path.join(repo, 'runs')
    out = []
    for n in sorted(os.listdir(rd) if os.path.isdir(rd) else []):
        try:  # by the label in the record: one label can be a prefix of another
            with open(os.path.join(rd, n, 'run.json')) as f:
                label = json.load(f).get('label')
        except (OSError, ValueError, NotADirectoryError):
            continue
        if label == c['label'] and n not in gone:
            out.append(n)
    return out


def sanitize_folder(folder, home, login, host):
    """A re-run gets a throwaway HOME, so the adapters cannot see the real one: replace the real home, login and host name
    in the copied record."""
    words = [(re.escape(home), '~'), (r'(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])' % re.escape(login), 'USER')]
    words += [(r'(?<![A-Za-z0-9_-])%s(?![A-Za-z0-9_-])' % re.escape(h), 'HOST') for h in (host, host.split('.')[0]) if h]
    for base, _, files in os.walk(folder):
        for name in files:
            path = os.path.join(base, name)
            with open(path, encoding='utf-8', errors='surrogateescape') as f:
                old = f.read()
            new = old
            for pattern, to in words:
                new = re.sub(pattern, to, new)
            if new != old:
                with open(path, 'w', encoding='utf-8', errors='surrogateescape') as f:
                    f.write(new)


def run_one(c, repo, root):
    rd = os.path.join(repo, 'runs')
    before = set(os.listdir(rd))
    env = env_of(c['kind'], root, c['env'])
    if c['kind'] not in ('pm', 'pc'):
        os.makedirs(env['HOME'], exist_ok=True)
    r = subprocess.run([sys.executable] + [os.path.join(repo, c['argv'][0])] + c['argv'][1:], cwd=repo,
                       env=env, capture_output=True, text=True)
    new = sorted(set(os.listdir(rd)) - before)
    me = pwd.getpwuid(os.getuid())
    for name in new:
        sanitize_folder(os.path.join(rd, name), me.pw_dir, me.pw_name, socket.gethostname())
    return (new[-1] if new else None), r.returncode, (r.stderr or '')[-300:]


def observed(repo, names):
    """The longest window already watched by these runs of a cell (run.json `observe_min_s`)."""
    out = 0
    for n in names:
        with open(os.path.join(repo, 'runs', n, 'run.json')) as f:
            out = max(out, json.load(f).get('observe_min_s') or 0)
    return out


def execute(plan, repo, root, runner=run_one, pins=None, log=print, recheck=None, wait=time.sleep):
    """Run what is left of the plan. A baseline that does not PASS stops the cells that need it (the default baseline:
    its whole system); an INCONCLUSIVE that is not a registered one stops its system; a bad record stops the pass.
    Records of earlier starts of the runner are judged again first, so a restart forgets no stop."""
    pins = pins or load_json('pins.json')
    recheck = recheck or (lambda r: r1.check_clean(r, ignore_prefix='runs/'))
    failed_baselines, stopped_systems = set(), set()

    def judge(c, name):
        """0, or the exit code with which the whole pass ends."""
        folder = os.path.join(repo, 'runs', name)
        with open(os.path.join(folder, 'run.json')) as f:
            rec = json.load(f)
        why = check_record(c, rec, pins, folder)
        if not why:
            return 0, rec, why
        if any(w.startswith('record:') for w in why):
            return 4, rec, why
        if c['baseline']:
            failed_baselines.add(c['id'])
        else:
            stopped_systems.add(c['system'])
        return 0, rec, why

    for c in plan:
        for name in runs_done(repo, c):
            code, _, why = judge(c, name)
            if why:
                log('earlier run %s: %s' % (name, '; '.join(why)))
            if code:
                return code
    for c in plan:
        for _ in range(len(runs_done(repo, c)), c['runs']):
            if c['system'] in stopped_systems or failed_baselines & (set(c['needs']) | {c['id']}):
                log('skipped %s: its system or a baseline it needs is stopped' % c['id'])
                break
            why = recheck(repo)
            if why:
                log('STOP before %s: %s' % (c['id'], why[0]))
                return 3
            while check_load():
                wait(30)
            done = runs_done(repo, c)
            if c.get('later') and observed(repo, done) >= LONG_S:
                name, rc, err = runner(dict(c, argv=c['argv'] + c['later']), repo, root)
            else:
                name, rc, err = runner(c, repo, root)
            if not name:
                log('STOP: %s produced no run folder (rc %s) %s' % (c['id'], rc, err))
                return 3
            code, rec, why = judge(c, name)
            with open(os.path.join(repo, 'runs', 'counted_r2_log.jsonl'), 'a') as f:
                f.write(json.dumps({'cell': c['id'], 'run': name, 'oracle': rec.get('oracle'), 'stop': why,
                                    'utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}) + '\n')
            log('%s -> %s %s' % (c['id'], name, rec.get('oracle')))
            if why:
                log('STOP: %s' % '; '.join(why))
                if code:
                    return code
                break
    return 4 if failed_baselines or stopped_systems else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    for name in ('--dry-run', '--markdown', '--seen', '--go'):
        ap.add_argument(name, action='store_true')
    ap.add_argument('--system', choices=SYSTEMS)
    ap.add_argument('--root', default=os.environ.get('FAULT_LAB_R2'))
    ap.add_argument('--discard', metavar='RUN_ID')
    ap.add_argument('--reason')
    a = ap.parse_args(argv)
    plan = build_plan()
    if a.seen:
        with open(os.path.join(PREREG, 'seen.json'), 'w') as f:
            json.dump(collect_seen(), f, indent=1, sort_keys=True)
        return 0
    if a.markdown:
        sys.stdout.write(cells_markdown(plan))
        return 0
    if a.dry_run:
        sys.stdout.write(dry_run(plan, load_json('seen.json'), a.system))
        return 0
    if a.discard:
        why = r1.discard(REPO, a.discard, a.reason or '')
        for w in why:
            print('REFUSED: ' + w)
        return 2 if why else 0
    if not a.go:
        ap.print_help()
        return 0
    chosen = [c for c in plan if not a.system or c['system'] == a.system]
    why = preflight(REPO, a.root, sorted({c['system'] for c in chosen}))
    if why:
        for w in why:
            print('REFUSED: ' + w)
        return 2
    return execute(chosen, REPO, os.path.abspath(a.root))


if __name__ == '__main__':
    sys.exit(main())
