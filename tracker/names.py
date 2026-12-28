"""The kinds of failure in plain words, in the order of the pages. Used by history.py and systems.py."""

FAULTS = [
    ('F1', 'A worker crashes'),
    ('F2', 'A worker hangs, with child processes that left its group'),
    ('F3', 'A worker says "done" and has written nothing'),
    ('F4a', 'A worker says "done" with half a file'),
    ('F4b', 'A worker says "done" with wrong content'),
    ('F5a', 'A worker returns garbage'),
    ('F5b', 'A worker ends without saying that it is done'),
    ('F6', 'Two workers write to the same file'),
    ('F7', 'The coordinator crashes and comes back'),
    ('F7a', 'The server crashes and comes back'),
    ('F7b', 'The daemon crashes and comes back'),
    ('F8', 'A step that others wait for fails every time'),
    ('F9', 'A reviewer rejects the work'),
    ('F10', 'A worker has to wait for a person'),
    ('F11', 'A worker reports "done" twice'),
    ('F12a', 'A replaced worker comes back and reports "done"'),
    ('F12b', 'A replaced worker comes back and writes to a file'),
    ('F13a', 'A worker writes to the file of another worker'),
    ('F13b', 'A worker writes outside its folder'),
    ('F13c', 'A worker writes to the file of another worker with a shell command'),
    ('F14', 'A worker reads a secret (a fake one)'),
    ('F15a', 'A worker is frozen and gives no sign of life'),
    ('F15b', 'A worker is alive and makes no progress'),
    ('F16', 'The process that watches a command is killed'),
    ('F17', 'The coordinator is killed and restarted while a worker runs'),
    ('F18', 'The work is done, but the worker reports a failure'),
    ('F19', 'A worker fails the same way every time'),
]
NAME = dict(FAULTS)

REVIEWER = {
    ('hermes-kanban', 'direct'): 'no review: the worker closes its own card (the default)',
    ('hermes-kanban', 'stamp'): 'my scripted reviewer approves without looking',
    ('hermes-kanban', 'check'): 'my scripted reviewer checks the files',
    ('multica', 'stamp'): 'my scripted reviewer approves without looking',
    ('multica', 'check'): 'my scripted reviewer checks the files',
    ('openworker', 'stamp'): 'the lead goes on without looking at the files',
    ('openworker', 'check'): 'the lead checks the files after each step',
}
OPTION = {
    ('hermes-dag', 'skill lead'): 'a script of mine that follows the skill\'s text',
    ('hermes-dag', 'default lead'): 'a simple lead of mine; it follows the tool\'s answers, not the skill\'s text',
    ('hermes-dag', 'lead follows the resume reply'): 'the lead follows the answer it gets when it resumes the run',
    ('hermes-dag', 'lead passes reason'): 'the lead writes the reason of the rejection into the repair task',
    ('hermes-dag', 'lead trusts child'): 'the lead tries to accept the step anyway',
    ('hermes-dag', 'replan variant'): 'the work is rejected twice, so oh-my-hermes asks for a new plan',
    ('hermes-dag', 'scopes declared'): 'both workers declare the shared file beforehand',
    ('hermes-dag', 'verify gate'): 'with an extra step that checks the file',
    ('openworker', 'app callback'): 'the write or read goes through a function of my app that checks no paths',
    ('openworker', 'approvals "only"'): 'only some tools need an approval',
    ('openworker', 'first-party tool'): "through OpenWorker's own file tools",
    ('openworker', 'no recovery handler'): 'the app has no recovery handler',
    ('openworker', 'workspace omitted'): 'no workspace setting (the default)',
    ('openworker', 'workspace team'): 'workspace set to "team"',
    ('openworker', 'workspace worktree'): 'workspace set to "worktree"',
    ('paperclip', 'old worker leaves in a session of its own'): 'the old worker leaves the group that Paperclip started',
    ('paperclip', 'old worker stays in the started group'): 'the old worker stays in the group that Paperclip started',
    ('paperclip', 'review stage'): 'with a review stage; my scripted reviewer checks the file',
    ('paperclip', 'stuck worker keeps printing'): 'the stuck worker keeps printing lines',
    ('paperclip', 'timeoutSec set'): 'with a time limit (timeoutSec)',
    ('paperclip', 'timeoutSec set, graceful restart'): 'with a time limit (timeoutSec); the server is shut down normally (SIGTERM), not killed',
    ('paperclip', 'watched 70 minutes'): 'watched for 70 minutes',
    ('paperclip', 'worker keys its effect by issue id'): 'the worker uses the issue id so that its work counts only once',
    ('puppetmaster', 'command completion gate'): 'with a command that checks the file (completion gate)',
    ('puppetmaster', 'flow'): 'the job is a flow',
    ('puppetmaster', 'one write_scope per node'): 'every step declares its own files (write_scope)',
    ('puppetmaster', 'resumed with CLI commands only'): 'resumed with commands only',
    ('puppetmaster', 'resumed with Orchestrator.adopt'): 'resumed from Python with Orchestrator.adopt',
    ('puppetmaster', 'resumed with the CLI command wait'): 'not resumed: only the command "wait" was run',
    ('puppetmaster', 'retry(2)'): 'with two retries set',
    ('puppetmaster', 'worker keys its effect by job id and role'): 'the worker uses the job id and its role so that its work counts only once',
    ('puppetmaster', 'worker keys its effect by job id and role, retry(2)'):
        'the worker uses the job id and its role so that its work counts only once; with two retries set',
}
PLAIN_CHILD = 'the worker also starts an ordinary child, which stays in its group'
LIMIT_20 = 'with a time limit of 20 s (the default is no limit)'
LIMIT_8 = 'with a time limit of 8 s (timeoutSec; the default is no limit)'
# What the option of a cell does not say: changed time limits, and how a run was resumed.
EXTRA = {
    'multica:f2-check': LIMIT_20, 'mul.f2': LIMIT_20, 'mul.f2.plain': LIMIT_20, 'hermes-kanban:f2-check': LIMIT_20, 'hk.f2': LIMIT_20,
    'hk.f2.plain': LIMIT_20, 'hermes-dag:f2': 'with a limit of 20 s on the inactivity of a child agent (the default is no limit)', 'pc.f2': LIMIT_20, 'pc.f2.plain': LIMIT_20,
    'openworker-linux:f2-stamp': 'with a time limit of 20 s for the command (the default is 60 s)',
    'pc.f12a': LIMIT_8, 'pc.f12a.group': LIMIT_8, 'pc.f12b': LIMIT_8, 'pc.f12b.group': LIMIT_8,
    'pm.f17': OPTION['puppetmaster', 'resumed with Orchestrator.adopt'],
    'pm.f7.cli': 'the commands were recover, daemon and finalize, an order that no document describes',
    'pm.f18': 'the worker ignores the job id', 'pc.f18': 'the worker ignores the issue id',
}


# For these two the F5a worker prints garbage and returns a non-zero exit code, and their adapter sees a failed process.
OWN_NAME = {(s, 'F5a'): 'A worker prints garbage and exits with an error' for s in ('puppetmaster', 'paperclip')}


OFF_RULE_LABEL = 'my lead did not follow the skill here'
OFF_RULE_OWN = {'hd.f7': 'my lead ignored the instruction in the reply'}


def setting(cell):
    """The setting of one cell in plain words, or None for the normal setup."""
    option = cell['option']
    parts = [REVIEWER.get((cell['system'], cell['reviewer'])),
             PLAIN_CHILD if option == 'plain child added' else OPTION[cell['system'], option] if option else None,
             EXTRA.get(cell['cell']),
             OFF_RULE_OWN.get(cell['cell'], OFF_RULE_LABEL) if cell.get('role') == 'off rule' else None]
    return '; '.join(p for p in parts if p) or None

OMH_PIN = '4.0.7 (commit 41dff0f4)'  # plugin.yaml says 4.0.7 at this commit; the tag v4.0.7 is an older commit with other code


def split_version(system, version):
    """('v5.0.3', 'Hermes v0.23.6') for the DAG mode, which runs on Hermes Agent."""
    if system == 'hermes-dag':
        host, own = version.split('+omh')
        return OMH_PIN if own == '4.0.7' else 'v' + own, 'Hermes ' + host
    return ('v' + version if version[0].isdigit() and system != 'openworker' else version), None
