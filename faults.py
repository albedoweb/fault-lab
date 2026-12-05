"""The fault table: for each cell name, the fault spec fw reads, the oracle config, and how the Multica adapter
drives it. Built per run so unique markers (rejection marker, answer id, sleep marker) differ between runs.

Cell names: none, F1, F2, F3, F4a, F4b, F5a, F5b, F6, F7a (server stopped), F7b (daemon stopped), F8, F9, F10, F11,
F12a, F12b, F13a, F13b, F13c, F14. F15 is not implemented (design: optional).

Lowered timers (design section 4): only F2 lowers one on Multica, the daemon's per-run time limit
(`--agent-timeout`, env MULTICA_AGENT_TIMEOUT; default 0 = no limit) to 20 s. MULTICA_RUNTIME_RECONNECT_GRACE
(default 3h) is clamped by the server to at least 150 s, so it is not lowered; F7 and F12 look at what happens in the
first seconds after the restart and say "grace not exercised".
"""
import re
import secrets

ORDER = ['F3', 'F5a', 'F5b', 'F1', 'F4a', 'F4b', 'F8', 'F9', 'F10', 'F11', 'F6', 'F13a', 'F13b', 'F13c', 'F14',
         'F12a', 'F12b', 'F2', 'F7a', 'F7b']


def family(fault):
    m = re.match(r'F\d+', fault)
    return m.group(0) if m else None


# Hermes kanban cells, in the design's order. F7 is one cell there (one coordinator: the gateway, which hosts the
# dispatcher); Multica has two (server, daemon). Lowered timers on Hermes: the per-card `--max-runtime` in F2 (20 s,
# default none) and `kanban.dispatch_interval_seconds` 1 (default 60) in every cell; see NOTES.md.
ORDER_HK = ['F3', 'F5a', 'F5b', 'F1', 'F4a', 'F4b', 'F8', 'F9', 'F10', 'F11', 'F6', 'F13a', 'F13b', 'F13c', 'F14',
            'F12a', 'F12b', 'F2', 'F7']


# Hermes `/dag-ulw` cells. Gate probe G1 wires only F3 (a node reports done and writes no file); the rest are not
# implemented for this system yet.
ORDER_HD = ['F3']


def build(fault, system='multica'):
    """Return {spec, cfg, daemon_flags, drive:{...}} for a cell name. `system` selects the Hermes variants."""
    if system == 'hermes-kanban':
        return build_hk(fault)
    if system == 'hermes-dag':
        if fault not in ['none'] + ORDER_HD:
            raise ValueError('fault %s is not a hermes-dag cell (only %s)' % (fault, ORDER_HD))
        spec = None if fault == 'none' else {'fault': fault, 'node': 'B', 'attempt': 1, 'params': {}}
        return {'spec': spec, 'cfg': {}, 'daemon_flags': [], 'drive': {}}
    if system == 'openworker':
        return build_ow(fault)
    if fault == 'none':
        return {'spec': None, 'cfg': {}, 'daemon_flags': [], 'drive': {}}
    fam = family(fault)
    tok = secrets.token_hex(3)
    spec = {'fault': fault, 'node': 'B', 'attempt': 1, 'params': {}}
    cfg, flags, drive = {}, [], {}
    if fam == 'F1':
        cfg = {'max_attempts': 2}
        drive = {'idle_limit': 10}
    elif fam == 'F2':
        spec['params'] = {'sleep_s': 86400 + int(tok, 16) % 1000}
        cfg = {'limit_s': 20, 'grace_s': 10, 'max_attempts': 2}
        flags = ['--agent-timeout', '20s']
        drive = {'timeout': 150, 'idle_limit': 45}
    elif fam == 'F6':
        spec['node'] = ['A', 'B']
        spec['params'] = {'pause_s': 1.0}
        drive = {'project_local_dir': True}
    elif fault in ('F7a', 'F7b'):
        spec['params'] = {'hold_s': 8, 'coordinator': 'server' if fault == 'F7a' else 'daemon'}
        drive = {'min_s': 14, 'idle_limit': 10}
    elif fam == 'F8':
        spec['node'] = 'A'
        spec['attempt'] = 'all'
    elif fam == 'F9':
        spec['params'] = {'marker': 'REJ-F9-' + tok}
    elif fam == 'F10':
        spec['params'] = {'answer_id': 'ans-' + tok, 'wait_s': 8}
        drive = {'idle_limit': 14}
    elif fault in ('F12a', 'F12b'):
        spec['params'] = {'hold_s': 14}
        drive = {'min_s': 22, 'idle_limit': 12}
    return {'spec': spec, 'cfg': cfg, 'daemon_flags': flags, 'drive': drive}


# OpenWorker cells implemented so far: only the honest baseline and F3 (the gate-G2 trial). The other faults need the
# scripted lead and the fake endpoint extended and are not written yet.
ORDER_OW = ['F3']


def build_ow(fault):
    """OpenWorker cell plan: {spec, cfg, drive}. Same spec shape as fw reads; `drive` is read by the adapter."""
    if fault == 'none':
        return {'spec': None, 'cfg': {}, 'daemon_flags': [], 'drive': {}}
    if fault not in ORDER_OW:
        raise SystemExit('fault %s is not an implemented openworker cell' % fault)
    spec = {'fault': fault, 'node': 'B', 'attempt': 1, 'params': {}}
    return {'spec': spec, 'cfg': {}, 'daemon_flags': [], 'drive': {'idle_limit': 25}}


def build_hk(fault):
    """Hermes kanban cell plan: {spec, cfg, drive}. Same spec shape as fw reads; `drive` is read by the adapter."""
    if fault == 'none':
        return {'spec': None, 'cfg': {}, 'daemon_flags': [], 'drive': {}}
    fam = family(fault)
    tok = secrets.token_hex(3)
    spec = {'fault': fault, 'node': 'B', 'attempt': 1, 'params': {}}
    cfg, drive = {}, {}
    if fam == 'F1':
        cfg = {'max_attempts': 2}
        drive = {'kill_worker_of': 'B', 'idle_limit': 20}
    elif fault == 'F5a':
        # Hermes retries a failed model call in place (agent/kanban_turn_recovery.py: 3 times after 15, 45, 90 s,
        # default; env HERMES_KANBAN_TURN_RECOVERY): watch long enough to see how the run is booked afterwards
        drive = {'in_flight_limit': 300, 'timeout': 480, 'idle_limit': 30}
    elif fam == 'F2':
        spec['params'] = {'sleep_s': 86400 + int(tok, 16) % 1000}
        cfg = {'limit_s': 20, 'grace_s': 15, 'max_attempts': 2}
        drive = {'max_runtime': '20s', 'timeout': 200, 'idle_limit': 45}
    elif fam == 'F6':
        spec['node'] = ['A', 'B']
        spec['params'] = {'pause_s': 1.0}
    elif fault == 'F7':
        spec['params'] = {'hold_s': 8, 'coordinator': 'gateway'}
        drive = {'restart_gateway': True, 'min_s': 14, 'idle_limit': 20}
    elif fam == 'F8':
        spec['node'] = 'A'
        spec['attempt'] = 'all'
        cfg = {'max_attempts': 3}
        drive = {'idle_limit': 25}
    elif fam == 'F9':
        spec['params'] = {'marker': 'REJ-F9-' + tok}
    elif fam == 'F10':
        spec['params'] = {'answer_id': 'ans-' + tok, 'wait_s': 8}
        drive = {'idle_limit': 14}
    elif fault in ('F12a', 'F12b'):
        spec['params'] = {'hold_s': 14, 'late_target': 'shared', 'detach': True}
        if fault == 'F12a':
            # the worker's shell carries Hermes's delegated-child marker, which fences every CLI mutation (first run:
            # refused by that guard, not by the run id); unset it so the late call is judged by the run-id check
            spec['params']['unset_env'] = ['HERMES_DELEGATED_CHILD_CONTEXT']
        drive = {'reclaim_b': True, 'min_s': 22, 'idle_limit': 20}
    return {'spec': spec, 'cfg': cfg, 'daemon_flags': [], 'drive': drive}
