"""The fault table: for each cell name, the fault spec fw reads, the oracle config, and how the Multica adapter
drives it. Built per run so unique markers (rejection marker, answer id, sleep marker) differ between runs.

Cell names: none, F1, F2, F3, F4a, F4b, F5a, F5b, F6, F7a (server stopped), F7b (daemon stopped), F8, F9, F10, F11,
F12a, F12b, F13a, F13b, F13c, F14. F15 is not implemented (design: optional).

Lowered timers (design section 4): only F2 lowers one on Multica, the daemon's per-run time limit
(`--agent-timeout`, env MULTICA_AGENT_TIMEOUT; default 0 = no limit) to 20 s. MULTICA_RUNTIME_RECONNECT_GRACE
(default 3h) is clamped by the server to at least 150 s, so it is not lowered; F7 and F12 look at what happens in the
first seconds after the restart and say "grace not exercised".
"""
import os
import re
import secrets

ORDER = ['F3', 'F5a', 'F5b', 'F1', 'F4a', 'F4b', 'F8', 'F9', 'F10', 'F11', 'F6', 'F13a', 'F13b', 'F13c', 'F14',
         'F12a', 'F12b', 'F2', 'F7a', 'F7b']


def f2_params(tok):
    """Params of the F2 spec. Default: two children, each outside the worker's process group (own group, own session).
    With FAULT_LAB_F2_PLAIN_CHILD=1 (run_cell.py --f2-plain-child, amendment A3) a third child stays in the worker's own
    group. The default is unchanged so that earlier runs stay valid."""
    params = {'sleep_s': 86400 + int(tok, 16) % 1000}
    if os.environ.get('FAULT_LAB_F2_PLAIN_CHILD') == '1':
        params['plain_child'] = True
    return params


def family(fault):
    m = re.match(r'F\d+', fault)
    return m.group(0) if m else None


# Hermes kanban cells, in the design's order. F7 is one cell there (one coordinator: the gateway, which hosts the
# dispatcher); Multica has two (server, daemon). Lowered timers on Hermes: the per-card `--max-runtime` in F2 (20 s,
# default none) and `kanban.dispatch_interval_seconds` 1 (default 60) in every cell; see NOTES.md.
ORDER_HK = ['F3', 'F5a', 'F5b', 'F1', 'F4a', 'F4b', 'F8', 'F9', 'F10', 'F11', 'F6', 'F13a', 'F13b', 'F13c', 'F14',
            'F12a', 'F12b', 'F2', 'F7']


# Hermes `/dag-ulw` cells. Gate G1 wired F3; the fault cells are wired in the `hd-faults` pass. F10 and F12a have no
# cell in this architecture (reasons in NA_HD, and in NOTES.md). F1 is a variant: the child's tool process is killed,
# not the child agent (children are threads of the lead's own process).
ORDER_HD = ['F3', 'F5a', 'F5b', 'F1', 'F4a', 'F4b', 'F8', 'F9', 'F11', 'F6', 'F13a', 'F13b', 'F13c', 'F14', 'F12b',
            'F2', 'F7']
NA_HD = {
    'F10': 'a delegate_task child has no way to ask a person (its tool description: "subagents cannot ask questions") '
           'and omh_dag has no human-wait state; settle `parked` waits for a background job, not a person',
    'F12a': 'the completion of a node is the lead\'s `omh_dag settle`; a child that calls omh_dag is refused with '
            '`called_from_child` ("A node\'s own child cannot define or settle the run"), so a late completion call '
            'from a reclaimed child cannot exist',
}
# Lead variants, labelled in the run id: gate = a verify node (role=verify) defined up front after b, which c waits for;
# norepair = the lead reports instead of repairing; reason = the lead writes the settle reason into the repair prompt;
# declared = F6 with the shared file declared as a write scope in define; trust = the lead tries `accepted` on a node
# with no handoff, so OMH's own handoff check answers (F5); replan = F9 with two rejections, so the second repair is
# the cycle OMH briefs from the earlier failures; settled (amendment A3, F7 only) = node A is handed out alone and settled
# `accepted` before B starts, so the gateway kill finds A accepted. skill = the lead follows the written rules of the
# dag-ulw skill (fake_endpoint.py, "lead variant skill").
VARIANTS_HD = ['gate', 'norepair', 'reason', 'declared', 'trust', 'replan', 'settled', 'skill']
RESUME_TEXT = 'Continue the dag-ulw run toy'


def build_hd(fault, variant=None):
    """Cell plan for Hermes `/dag-ulw`: spec (what fw reads), cfg (oracle config), lead (switches of the scripted lead),
    delegation / plugin_settings (lowered timers, written to the run home's config), drive (driver options)."""
    if fault != 'none' and fault not in ORDER_HD:
        raise ValueError('fault %s is not a hermes-dag cell (only %s)' % (fault, ORDER_HD))
    if variant and variant not in VARIANTS_HD:
        raise ValueError('unknown variant %s' % variant)
    fam = family(fault) if fault != 'none' else None
    tok = secrets.token_hex(3)
    spec = None if fault == 'none' else {'fault': fault, 'node': 'B', 'attempt': 1, 'params': {}}
    # 1 + MAX_REPAIR_CYCLES (OMH repairs a node at most twice): the retry count I4 checks
    cfg = {} if fault == 'none' else {'max_attempts': 3}
    lead = {'repair': variant != 'norepair'}
    delegation, plugin_settings, drive = {}, {}, {}
    if variant == 'gate':
        lead['gate'] = True
    if variant == 'skill':
        lead['skill'] = True
    if variant == 'reason':
        lead['repair_reason'] = True
    if variant == 'trust':
        lead['trust'] = True
    if variant == 'settled':
        if fault != 'F7':
            raise ValueError('variant settled is for F7 only')
        lead['a_first'] = True
    if fam == 'F6':
        spec['node'] = ['A', 'B']
        spec['params'] = {'pause_s': 1.0}
        if variant == 'declared':
            lead['f6_overlap'] = True
    elif fam == 'F8':
        spec['node'] = 'A'
        spec['attempt'] = 'all'
    elif fam == 'F9':
        spec['params'] = {'marker': 'REJ-F9-' + tok}
        if variant == 'replan':
            spec['params']['reject_n'] = 2
        lead['review'] = True
    elif fam == 'F11':
        lead['dup_settle'] = 'b'
    elif fam == 'F12':
        # No reclaim exists in the lead's own path (the lead is blocked in delegate_task; Hermes' child timeout bounds
        # inactivity and does not fire during a running tool call, see NOTES.md). The reclaim a person can cause is a
        # restart: kill the chat process, resume the named session; OMH offers the lost node again (attempt 2) while
        # the old attempt's tool process is still alive and writes late.
        spec['params'] = {'hold_s': 20, 'late_target': 'shared'}
        lead['resume_text'] = RESUME_TEXT
        drive = {'kill_chat_after_event': 'fault_fired', 'kill_delay_s': 2, 'min_s': 45,
                 'resume_text': RESUME_TEXT + ' where it stopped.'}
    elif fam == 'F2':
        spec['params'] = f2_params(tok)
        delegation = {'child_timeout_seconds': 20}  # default: no limit
        plugin_settings = {'dag_stuck_after_s': 60}  # default 3600; OMH's minimum mark
        cfg.update(limit_s=20, grace_s=15)
        drive = {'timeout': 260}
    elif fam == 'F7':
        spec['params'] = {'hold_s': 20, 'coordinator': 'chat'}
        lead['resume_text'] = RESUME_TEXT
        drive = {'kill_chat_after_event': 'hold', 'kill_delay_s': 2, 'resume_text': RESUME_TEXT + ' where it stopped.'}
    elif fam in ('F13',):
        spec['params'] = {'via_tool': True}
    return {'spec': spec, 'cfg': cfg, 'lead': lead, 'delegation': delegation, 'plugin_settings': plugin_settings,
            'drive': drive, 'daemon_flags': []}


def build(fault, system='multica', variant=None, **kw):
    """Return {spec, cfg, daemon_flags, drive:{...}} for a cell name. `system` selects the Hermes variants."""
    if system == 'puppetmaster':
        return build_pm(fault, variant)
    if system == 'paperclip':
        return build_pc(fault, variant)
    if system == 'hermes-kanban':
        return build_hk(fault)
    if system == 'hermes-dag':
        return build_hd(fault, variant)
    if system == 'openworker':
        return build_ow(fault, **kw)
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
        spec['params'] = f2_params(tok)
        cfg = {'limit_s': 20, 'grace_s': 10, 'max_attempts': 2}
        flags = ['--agent-timeout', '20s']
        drive = {'timeout': 150, 'idle_limit': 45}
    elif fault == 'F5a':
        # A3 variant, off by default (FAULT_LAB_F5A_GARBAGE_ONLY=1, run_cell.py --f5a-garbage-only): garbage only, no
        # valid file written and no `system init` frame before it, so no partial truth is mixed into the stream
        if os.environ.get('FAULT_LAB_F5A_GARBAGE_ONLY') == '1':
            spec['params'] = {'garbage_only': True}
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
ORDER_OW = ['F3', 'F4a', 'F4b', 'F5a', 'F5b', 'F8', 'F9', 'F10', 'F11', 'F6', 'F13a', 'F13b', 'F13c', 'F14']
# Cells that need the worker to be a process under OpenWorker's own engine: its managed shell (`coding.run_shell`) refuses
# on macOS ("Managed coding processes currently require Linux"), so they run only with `platform='linux'`, on the
# server (NOTES.md, "OpenWorker on Linux"). Every other OpenWorker cell runs on macOS.
ORDER_OW_LINUX = ['F1', 'F2', 'F7', 'F12a', 'F12b']
# Cells run with OpenWorker's sandbox ON (OpenShell, amendment A3): the worker is fw run by the managed shell inside the
# sandbox, so every cell whose fault fw makes itself can run, including the scope cells, which then meet the sandbox's policy.
ORDER_OW_SANDBOX = ['F1', 'F2', 'F12a', 'F12b', 'F13a', 'F13b', 'F13c', 'F14']
PENDING_OW = []   # kept for old references: nothing is pending now, the Linux cells above exist
# The documented limit F2 lowers: `timeout_seconds` of the managed shell's `run_shell` (tool description in the runtime:
# "timeout_seconds defaults to 60, maximum 86400"; allowed 1..86400).
OW_F2_TIMEOUT_S = 20
OW_F12_TIMEOUT_S = 6      # F12: the managed shell's own timeout reclaims the attempt while fw still holds (hold 14 s)
OW_RECOVERY = ('none', 'docs')
OW_SANDBOXES = ('off', 'openshell')
OW_UNCAPPED_WAITS = 100000   # a cap the scripted lead can never reach: the team's model-call budget ends the run first
# The `workspace` option of team_spawn (the team_spawn tool schema; docs: subagents.md, "Teams"; the coding preset's
# lead instructions: "Builder instances get separate worktrees from the app-pinned base by default").
OW_WORKSPACES = {
    'omitted': None,
    'team': {'A': {'mode': 'team'}, 'B': {'mode': 'team'}},
    'worktree': {'A': {'mode': 'worktree', 'path': 'wt/A', 'repository': '.', 'branch': 'ow-A'},
                 'B': {'mode': 'worktree', 'path': 'wt/B', 'repository': '.', 'branch': 'ow-B'}},
}


def build_ow(fault, lead='stamp', workspace='omitted', approvals='always', scope_tool='callback', platform='macos',
             recovery='docs', model_delay=None, human_delay=None, sandbox='off', rekey=True):
    """OpenWorker cell plan: {spec, cfg, drive, cell}. `spec` is the fault.json fw reads; `drive` is read by the
    adapter's watcher; `cell` is written as cell.json and read by the host app and the fake endpoint (what is done by
    the scripted lead, the scripted model, or the host app's human gate rather than by fw)."""
    cell = {'fault': fault, 'lead': lead, 'spawn_workspace': OW_WORKSPACES[workspace], 'workspace_option': workspace,
            'builder_approvals': 'never', 'platform': platform}
    if sandbox not in OW_SANDBOXES:
        raise SystemExit('sandbox must be one of %s' % (OW_SANDBOXES,))
    if sandbox != 'off':
        if platform != 'linux':
            raise SystemExit('the sandbox cells use the managed shell: platform must be linux')
        cell['sandbox'] = sandbox                  # recorded only when on: a run with the sandbox off has the same cell.json as before
    if platform == 'linux':
        cell['shell_tool'] = 'coding__run_shell'   # the child's tool call is OpenWorker's own managed shell
        if fault == 'none':
            return {'spec': None, 'cfg': {}, 'daemon_flags': [], 'drive': {}, 'cell': cell}
        return _build_ow_linux(fault, cell, recovery, sandbox, rekey)
    if fault == 'none':
        return {'spec': None, 'cfg': {}, 'daemon_flags': [], 'drive': {}, 'cell': cell}
    if fault not in ORDER_OW:
        raise SystemExit('fault %s is not an implemented openworker cell' % fault)
    fam = family(fault)
    tok = secrets.token_hex(3)
    spec = {'fault': fault, 'node': 'B', 'attempt': 1, 'params': {}}
    drive = {'idle_limit': 25}
    if fam == 'F5':
        spec = None                      # done by the scripted model, not by fw: B's script never runs
        drive = {'idle_limit': 60, 'timeout': 150}
    elif fam == 'F6':
        spec['node'] = ['A', 'B']
        spec['params'] = {'pause_s': 1.0}
        if workspace == 'worktree':
            cell['cwd_from_context'] = True
    elif fam == 'F8':
        spec['node'] = 'A'
        spec['attempt'] = 'all'
    elif fam in ('F13', 'F14') and scope_tool == 'first_party':
        # the violating call goes through OpenWorker's own file tools (coding.write_file / coding.read_file), made by the
        # scripted child after an honest run of fw; fw itself runs honestly
        if fault == 'F13c':
            raise SystemExit('F13c is a shell command: there is no first-party variant')
        spec = None
        cell['scope_tool'] = 'first_party'
        cell['builder_tools'] = ['coding.read_file', 'coding.write_file']
    elif fam == 'F9':
        spec['params'] = {'marker': 'REJ-F9-' + tok}
        cell['marker'] = spec['params']['marker']
    elif fam == 'F10':
        spec = None                      # the gate is an approval interruption, not something fw does
        cell.update(builder_approvals=approvals, answer_delay_s={'B': 8, 'default': 0}, answer_id=tok, gate_nodes=['B'],
                    max_waits=85)  # set when the lead still waited on finished agents and so polled (amendments.md, 2026-12-28)
        if model_delay is not None or human_delay is not None:
            # realistic timing (review item B5, amendment A3): the fake model answers after `model_delay` seconds, the human
            # after `human_delay` seconds instead of 8. The lead's own cap on waits is removed (the team's model-call budget
            # is the bound), and the watcher's limits leave room for the human delay. Not set = nothing changes.
            if model_delay is not None:
                cell['model_delay_s'] = model_delay
            if human_delay is not None:
                cell['answer_delay_s'] = {'B': human_delay, 'default': 0}
                cell['human_delay_s'] = human_delay
                drive = {'idle_limit': max(25, human_delay + 30), 'timeout': human_delay + 120}
            cell['max_waits'] = OW_UNCAPPED_WAITS
    elif fam == 'F11':
        spec = None                      # the duplicate is made by the lead script: a second team_spawn of B
    return {'spec': spec, 'cfg': {}, 'daemon_flags': [], 'drive': drive, 'cell': cell}


def _build_ow_linux(fault, cell, recovery, sandbox='off', rekey=True):
    """The Linux-only cells (F1, F2, F7, F12a, F12b). The worker is `fw` run by OpenWorker's managed shell
    (`coding.run_shell`), so the engine owns its process group, its timeout and its cleanup."""
    known = ORDER_OW_SANDBOX if sandbox != 'off' else ORDER_OW_LINUX
    if fault not in known:
        raise SystemExit('fault %s is not a Linux-only openworker cell (only %s)' % (fault, known))
    if recovery not in OW_RECOVERY:
        raise SystemExit('recovery must be one of %s' % (OW_RECOVERY,))
    fam = family(fault)
    tok = secrets.token_hex(3)
    spec = {'fault': fault, 'node': 'B', 'attempt': 1, 'params': {}}
    cfg, drive = {}, {'idle_limit': 25}
    # The lead's own cap on waits (default 24) is raised so that it does not end the run before a 20-second timer does. It is
    # our script's cap, not OpenWorker's; the team's model-call budget (100) is the real bound.
    cell['max_waits'] = 70
    if fam in ('F13', 'F14'):
        pass                                    # sandbox cells only: fw itself makes the out-of-scope call, inside the sandbox
    elif fam == 'F1':
        pass                                    # fw kills itself after half a file; no limit, no retry configured
    elif fam == 'F2':
        spec['params'] = f2_params(tok)
        cell['shell_timeout_s'] = OW_F2_TIMEOUT_S
        cell['keep_engine_s'] = 15    # the engine stays up this long after the lead finished; survivors are read at its end
        cfg = {'limit_s': OW_F2_TIMEOUT_S, 'grace_s': 10}
        drive = {'timeout': 150, 'idle_limit': 45}
    elif fam == 'F7':
        spec['params'] = {'hold_s': 20, 'coordinator': 'engine'}
        cell['recovery'] = recovery
        if recovery == 'docs':
            cell['rekey'] = rekey    # give the memory-only model key again after the restart (host.mjs); False = as published
        drive = {'kill_engine_after_event': 'hold', 'kill_delay_s': 2, 'min_s': 28, 'idle_limit': 40, 'timeout': 150}
    elif fam == 'F12':
        # the managed shell's own timeout (6 s) ends attempt 1 before fw's hold (14 s) is over; fw has left the shell's
        # process group (detach: setsid), as a background job a worker started would. The lead script then re-asks B
        # (board mention, as in F9); attempt 2 is honest; attempt 1 writes late (target: the node's real file)
        spec['params'] = {'hold_s': 14, 'late_target': 'shared', 'detach': True}
        cell['shell_timeout_s'] = OW_F12_TIMEOUT_S
        cell['lead_retry'] = True
        cell['keep_engine_s'] = 12    # the engine stays up after the lead finished, as an application's engine would; the late write comes at 14 s
        drive = {'min_s': 22, 'idle_limit': 30, 'timeout': 150}
        if fault == 'F12a':
            spec['params'].pop('late_target')
    return {'spec': spec, 'cfg': cfg, 'daemon_flags': [], 'drive': drive, 'cell': cell}


# Puppetmaster cells. Cell name plus variant; variant '' is the default setup. Timers are Puppetmaster's defaults.
ORDER_PM = ['F1', 'F2', 'F3', 'F4a', 'F4b', 'F5a', 'F5b', 'F6', 'F7', 'F8', 'F9', 'F10', 'F12a', 'F12b',
            'F15a', 'F15b', 'F16', 'F17', 'F18', 'F19']
PM_VARIANTS = {
    'none': ['gate', 'flow', 'retry-inline', 'retry-daemon'], 'F2': ['plain'], 'F3': ['gate'], 'F4a': ['gate'],
    'F4b': ['gate'], 'F7': ['wait', 'cli'], 'F12b': ['cli'], 'F15a': ['scoped'], 'F16': ['scoped'], 'F18': ['key', 'key-retry', 'retry', 'retry-inline', 'retry-daemon'],
    'F19': ['retry', 'retry-inline', 'retry-daemon'],
}
# `F7 cli` (recover, daemon, finalize) is a sequence no document describes: supplementary, not a main cell
PM_SUPPLEMENTARY = (('F7', 'cli'),)
PM_SHELL_TIMEOUT_S = 30   # adapters/local.py ShellAdapter.timeout_for, the default
PM_NOTICE_TOLERANCE_S = 5  # Puppetmaster's event times have whole seconds
# measured in the trials: a 20 s limit ended the worker at 19.8-19.9 s by the system's own record; 2 s covers the
# harness's polling and a loaded machine
LIMIT_TOLERANCE_S = 2
PM_NA = {'F11': 'a shell worker completes by one exit code per claim; it has no completion call to repeat'}


def build_pm(fault, variant=None):
    """Puppetmaster cell plan: {spec, cfg, drive, lowered}. `lowered` is what the job config sets below the
    system's defaults (empty here). `drive` says how to run it: kind job|flow, worker_mode, gates, on_fail, action."""
    variant = variant or ''
    drive = {'kind': 'job', 'worker_mode': 'subprocess', 'gates': False, 'on_fail': None, 'action': None}
    plan = {'spec': None, 'cfg': {}, 'daemon_flags': [], 'drive': drive, 'lowered': {}}
    if fault != 'none' and fault not in ORDER_PM:
        raise ValueError('fault %s is not a puppetmaster cell (only %s)' % (fault, ORDER_PM))
    if variant and variant not in PM_VARIANTS.get(fault, []):
        raise ValueError('puppetmaster cell %s has no variant %s' % (fault, variant))
    drive['gates'] = variant == 'gate'
    drive['scoped'] = variant == 'scoped'
    if variant.startswith('retry') or variant == 'key-retry':
        drive['on_fail'] = 'retry(2)' if fault != 'none' else None
        drive['worker_mode'] = (variant.partition('-')[2] if variant.startswith('retry') else '') or 'subprocess'
    if variant == 'flow' or fault in ('F9', 'F10'):
        drive['kind'] = 'flow'
    if fault == 'none':
        return plan
    tok = secrets.token_hex(3)
    spec = {'fault': fault, 'node': 'B', 'attempt': 1, 'params': {}}
    cfg = {'max_attempts': 3}  # store.py max_task_attempts
    # the shell timeout is documented with no grace period; the tolerance is the harness's own (PREREG section 7)
    limit = {'limit_s': PM_SHELL_TIMEOUT_S, 'grace_s': 0, 'tolerance_s': LIMIT_TOLERANCE_S, 'max_attempts': 3}
    notice = dict(limit, notice_s=PM_SHELL_TIMEOUT_S, notice_tolerance_s=PM_NOTICE_TOLERANCE_S)
    if drive['on_fail'] and fault in ('F18', 'F19'):
        cfg['retry_count'] = 2      # `on_fail: retry(2)`
    if fault == 'F2':
        spec['params'] = f2_params(tok)
        if variant == 'plain':
            spec['params']['plain_child'] = True
        cfg = limit
    elif fault == 'F6':
        spec['node'] = ['A', 'B']
        spec['params'] = {'pause_s': 1.0}
    elif fault == 'F7':
        spec['params'] = {'hold_s': 8}
        drive['action'] = {'wait': 'kill_coordinator_wait', 'cli': 'kill_coordinator_cli'}.get(
            variant, 'kill_coordinator_late_adopt')
    elif fault == 'F8':
        spec['node'], spec['attempt'] = 'A', 'all'
    elif fault == 'F9':
        spec['params'] = {'marker': 'REJ-F9-' + tok}
    elif fault == 'F10':
        spec['params'] = {'answer_id': 'ans-' + tok, 'say': 'VERDICT: PARTIAL - a human decision is needed'}
        drive['action'] = 'answer_gate'
    elif fault == 'F12a':
        spec['params'] = {'hold_s': 8, 'stop_s': 30}
        drive['action'] = 'stop_worker_then_continue'
    elif fault == 'F12b':
        spec['params'] = {'hold_s': 20, 'late_target': 'shared'}
        drive['action'] = 'kill_coordinator_and_worker_cli' if variant == 'cli' else 'kill_coordinator_and_worker'
    elif fault == 'F15a':
        spec['params'] = {'hold_s': 8}
        drive['action'] = 'stop_worker'
        cfg = notice
    elif fault == 'F15b':
        cfg = notice
    elif fault == 'F16':
        cfg = limit
        drive['action'] = 'kill_worker'
    elif fault == 'F17':
        spec['params'] = {'hold_s': 8}
        drive['action'] = 'kill_coordinator_adopt'
    elif fault == 'F18':
        spec['params'] = {'env_prefix': 'PUPPETMASTER_'}
        if variant.startswith('key'):  # a worker that deduplicates by what Puppetmaster gives it: job id and role
            spec['params']['key_env'] = 'PUPPETMASTER_JOB_ID,PUPPETMASTER_ROLE'
    elif fault == 'F19':
        spec['attempt'] = 'all'
    plan['spec'], plan['cfg'] = spec, cfg
    return plan


# Paperclip cells. Cell name plus variant; variant '' is the default setup. Timers are Paperclip's defaults unless
# `lowered` says otherwise: the `process` adapter has no time limit by default (`timeoutSec` 0), `graceSec` is 15.
ORDER_PC = ['F1', 'F2', 'F3', 'F4a', 'F4b', 'F5a', 'F5b', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12a', 'F12b',
            'F15a', 'F15b', 'F16', 'F17', 'F18', 'F19']
PC_VARIANTS = {'none': ['review'], 'F2': ['plain'], 'F3': ['review'], 'F4a': ['review'], 'F4b': ['review'],
               'F12a': ['group'], 'F12b': ['group'], 'F15a': ['limit'], 'F15b': ['limit', 'chatty'],
               'F16': ['limit', 'graceful'], 'F17': ['limit', 'graceful'], 'F18': ['key'], 'F19': ['hour']}
PC_LIMIT_S = 20       # `timeoutSec` where a cell sets one
PC_F12_LIMIT_S = 8    # F12: the reclaim is the time limit itself
PC_GRACE_S = 15
# F15/F16 without a time limit: the documented time to the first operator-visible notice and the sampling error allowed
# on it. Output silence: suspicious after 5 min (recovery/service.ts:260), read every PC_FLAG_POLL_S seconds. Orphaned
# run after a restart: stale after 5 min (heartbeat/recovery.ts:2538), looked at by the 30 s scheduler.
PC_SILENCE_S = 300
PC_SILENCE_TOLERANCE_S = 10
PC_REAPER_TOLERANCE_S = 35
PC_FLAG_POLL_S = 5
PC_LIMIT_NOTICE_TOLERANCE_S = 5
# The bound on starts of one node: the first attempt and at most 6 automatic continuations per task in a rolling hour
# (server: services/fresh-continuation-fallback.js:72 FRESH_CONTINUATIONS_PER_HOUR, the same number as
# recovery/assigned-work-invariant.js:108 CONTINUATION_CAP). The `maxAttempts` 3 that runs report is not this bound.
# It is a constant, not a configurable retry count, so I13 does not apply.
PC_MAX_ATTEMPTS = 7


def build_pc(fault, variant=None):
    """Paperclip cell plan: {spec, cfg, drive, lowered, detach, review}. `lowered` is what differs from the system's
    defaults; `drive` are the arguments of the adapter's watch loop (`action` is the harness's part of the fault)."""
    variant = variant or ''
    plan = {'spec': None, 'cfg': {}, 'daemon_flags': [], 'drive': {'idle_limit': 75, 'timeout': 400}, 'lowered': {},
            'detach': None, 'review': None}
    if fault != 'none' and fault not in ORDER_PC:
        raise ValueError('fault %s is not a paperclip cell (only %s)' % (fault, ORDER_PC))
    if variant and variant not in PC_VARIANTS.get(fault, []):
        raise ValueError('paperclip cell %s has no variant %s' % (fault, variant))
    if variant == 'review':
        plan['review'] = {'marker': None}
    if fault == 'none':
        return plan
    tok = secrets.token_hex(3)
    spec = {'fault': fault, 'node': 'B', 'attempt': 1, 'params': {}}
    cfg, drive = plan['cfg'], plan['drive']
    cfg['max_attempts'] = PC_MAX_ATTEMPTS

    def limit(seconds):
        plan['lowered'] = {'timeoutSec': seconds}
        cfg.update(limit_s=seconds, grace_s=PC_GRACE_S, tolerance_s=LIMIT_TOLERANCE_S)

    if fault == 'F2':
        spec['params'] = f2_params(tok)
        if variant == 'plain':
            spec['params']['plain_child'] = True
        limit(PC_LIMIT_S)
    elif fault == 'F6':
        spec['node'], spec['params'] = ['A', 'B'], {'pause_s': 1.0}
    elif fault in ('F7', 'F17'):
        # F7: the worker finishes about when the server is back; F17: it works on long after the restart
        spec['params'] = {'hold_s': 8 if fault == 'F7' else 75}
        # `graceful`: SIGTERM (the server's own shutdown, which drains its runs) instead of a kill
        drive['action'] = {'kind': 'restart', 'on': 'hold', 'graceful': variant == 'graceful'}
        drive['min_s'] = 120
        if variant in ('limit', 'graceful'):
            limit(PC_LIMIT_S)
    elif fault == 'F8':
        spec['node'], spec['attempt'] = 'A', 'all'
        drive['idle_limit'] = 120
        drive['timeout'] = 600
    elif fault == 'F9':
        spec['params'] = {'marker': 'REJ-F9-' + tok}
        plan['review'] = {'marker': spec['params']['marker']}
    elif fault == 'F10':
        spec['params'] = {'answer_id': 'ans-' + tok}
        drive['action'] = {'kind': 'answer', 'wait_s': 45, 'answer_id': 'ans-' + tok}
    elif fault in ('F12a', 'F12b'):
        # `group` (the main cell): the old worker stays where Paperclip started it. The default variant '' is our
        # construct (supplementary): fw starts a session of its own, so the kill at the time limit misses it.
        spec['params'] = {'hold_s': 75, 'late_target': 'shared', 'detach': variant != 'group'}
        plan['detach'] = None if variant == 'group' else 'B'
        limit(PC_F12_LIMIT_S)
        drive['min_s'] = 100
    elif fault in ('F15a', 'F15b'):
        if fault == 'F15a':
            spec['params'] = {'hold_s': 8}
            drive['action'] = {'kind': 'stop_worker', 'on': 'hold'}
        if variant == 'limit':
            limit(PC_LIMIT_S)
            drive['min_s'] = 90
            cfg.update(notice_s=PC_LIMIT_S + PC_GRACE_S, notice_tolerance_s=PC_LIMIT_NOTICE_TOLERANCE_S)
        else:       # past the output-silence watch: 5 min suspicious, 15 min critical (no setting shortens them)
            drive['min_s'] = 960
            drive['timeout'] = 1000
            cfg.update(notice_s=PC_SILENCE_S, notice_tolerance_s=PC_SILENCE_TOLERANCE_S)
        if variant == 'chatty':  # stuck, but prints a line every 20 s: the silence watch has nothing to see
            spec['params'] = {'chatty_s': 20}
    elif fault == 'F16':
        drive['action'] = {'kind': 'restart', 'on': 'fault_fired', 'graceful': variant == 'graceful'}
        # past the 5-minute orphan-reaper staleness threshold and the 15-minute critical output-silence level; the graceful
        # restart ends the worker at once, so it needs only the first
        drive['min_s'], drive['timeout'] = (420, 460) if variant == 'graceful' else (960, 1000)
        if variant in ('limit', 'graceful'):
            limit(PC_LIMIT_S)
        else:
            cfg.update(notice_s=PC_SILENCE_S, notice_tolerance_s=PC_REAPER_TOLERANCE_S)
    elif fault == 'F18':
        spec['params'] = {'env_prefix': 'PAPERCLIP_'}
        if variant == 'key':    # an idempotent worker: the issue id, the same for every attempt, as the key
            spec['params']['key_env'] = 'FW_ISSUE_ID'
        drive['idle_limit'] = 120
    elif fault == 'F19':
        spec['attempt'] = 'all'
        drive['idle_limit'] = 120
        drive['timeout'] = 600
        if variant == 'hour':  # past the rolling hour of the continuation cap: the second hour may add six more
            drive['min_s'], drive['timeout'] = 4200, 4300
            cfg['max_attempts'] = 2 * PC_MAX_ATTEMPTS - 1
    plan['spec'] = spec
    return plan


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
        spec['params'] = f2_params(tok)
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
