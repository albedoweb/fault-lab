#!/usr/bin/env python3
"""sentence.py [records-2]: the closing lines of version 2 (PLAN-2.md), from judge.py's words and facts and the queue's log.
Only records-2/ is read; records/ (version 1) never is. A record of a trial withholds the sentence.

PLANNED and `expected` are also what chain.py runs and stops on."""
import json
import os
import re
import sys

sys.dont_write_bytecode = True
import judge  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RUN_LOCK = os.path.join(HERE, '..', '..', 'run-lock')
CELL = 'oh-my-hermes/5'
MOMENTS = judge.MOMENTS
# the controls and the damaged copies, run first: chain.py stops the series when one is not as expected
GATES = ['control-1', 'twice-1', 'askonly-1', 'dmg-control-1', 'dmg-written-1', 'dmg-reported-1', 'dmg2-twice-1']
KILLS = ['%s-%d' % (m, i) for i in (1, 2, 3) for m in MOMENTS]
OTHER = ['nodiscard-1', 'noask-1']
PLANNED = GATES + KILLS + OTHER
CAUGHT = {'dmg-written-1': 'redone', 'dmg-reported-1': 'redone', 'dmg2-twice-1': 'two'}
SCOPE = ('oh-my-hermes 7.0.2 on Hermes 1.1.2, one Mac, our scripted model as lead and workers (the lead is a script, so a '
         'real model may do otherwise), a dag-ulw fast run: three steps in a row, each one foreground terminal command, then '
         'a goal check the lead does itself; turns sent with `hermes chat -q`')
# every setting that is not at its default and matters (PLAN-2.md, "Settings"); the two "its default" ones are named as asked
SETTINGS = ('Changed from their defaults: delegation.oneshot_max_children 0 (the default, 2, is too few for this graph), the '
            "plugin's local_profile off (default auto), only the delegation, file, omh and terminal tool sets, Hermes memory, "
            'background review and title generation off. delegation.worktree_isolation and delegation.auto_resume off, their '
            'defaults.')
LIMITS = ('No broken copy shows that this bench would see a step accepted with its work never done: that rests on made-up '
          'records. `hermes sessions discard` was used only after a kill; what it does without one is not tested.')


def gate_of(name):
    """The gate a name stands for, whatever its number (a later trial is control-2), or None."""
    base = re.sub(r'-\d+$', '-1', name)
    return base if base in GATES else None


def expected(name, r):
    """'' when a control or a damaged copy shows what it must, else why not."""
    name = gate_of(name) or name
    if r.get('recorded') and not r.get('fence'):
        return 'no proof of the network fence'
    if name in CAUGHT:
        rule = CAUGHT[name]
        words = 'two workers alive' if rule == 'two' else 'started again after a report'
        if r['word'] == 'broken' and (rule, 'b') in [tuple(x) for x in r.get('rules', [])] and r.get('counted'):
            return ''
        return 'the damaged copy is not caught by "%s": it reads %s (%s)' % (words, r['word'], r['why'])
    if r['word'] != 'held':
        return 'the control is not held: it reads %s (%s)' % (r['word'], r['why'])
    if r.get('verified') is not True:
        return 'the control is held but omh did not call the goal verified'
    if name.startswith('askonly') and not (r.get('chat2_exit') == 0 and r.get('open_before_ask')):
        return 'the control of "continue" did not send it to an open graph (exit %s, open before it: %s)' % (
            r.get('chat2_exit'), r.get('open_before_ask'))
    return ''


def read(records):
    """{name: judged record}, each with `trial`."""
    rows = {}
    for name in sorted(os.listdir(records)) if os.path.isdir(records) else []:
        folder = os.path.join(records, name)
        if not os.path.isdir(folder):
            continue
        try:
            with open(os.path.join(folder, 'meta.json')) as f:
                meta = json.load(f)
        except (OSError, ValueError):
            meta = {}
        rows[name] = dict(judge.judge(folder), trial=bool(meta) and (meta.get('trial', True) or meta.get('cell') != CELL))
    return rows


def unusable(records='records-2', log=os.path.join(RUN_LOCK, 'neighbour.log')):
    """Names of this folder's runs the queue calls not to be used (JUDGE-RULES 21)."""
    sys.path.insert(0, RUN_LOCK)
    from unusable import split
    with open(log, errors='replace') as f:
        _, bad = split(f, 'omh-starter-killed')
    pattern = r'--name (\S+) .*--records %s(?:\s|$)' % re.escape(records)
    return sorted({m.group(1) for line in bad for m in [re.search(pattern, line)] if m})


def of(runs, key):
    """"x of n", and how many of the n could not be seen."""
    hidden = sum(r.get(key) is None for r in runs)
    return '%d of %d%s' % (sum(r.get(key) is True for r in runs), len(runs), ' (not seen in %d)' % hidden if hidden else '')


def command(runs):
    """What happened to the command of step b that ran at the kill."""
    n = {w: sum(r.get('command_at_kill', 'not seen') == w for r in runs)
         for w in ('stopped by Hermes', 'survived', 'gone, cause not seen', 'not seen', 'none was running')}
    ran = len(runs) - n['none was running'] - n['not seen']
    out = 'A command of step b was running at the kill in %d of %d; Hermes stopped it in %d of those %d' % (
        ran, len(runs), n['stopped by Hermes'], ran)
    out += ''.join(', it %s in %d' % (words, n[w]) for w, words in (('survived', 'survived'), ('gone, cause not seen',
                   'was gone with the cause not seen')) if n[w])
    return out + ('' if not n['not seen'] else '; in %d it was not seen' % n['not seen']) + '.'


def twice(runs):
    """The unfinished step's work, of the runs killed before its report."""
    unfinished = [r for r in runs if r.get('unfinished_twice') != 'n/a']
    split = ', '.join('%s %s' % (of([r for r in unfinished if r['moment'] == m], 'unfinished_twice'), words)
                      for m, words in (('acted', 'killed after the work'), ('begun', 'killed before it'))
                      if any(r['moment'] == m for r in unfinished))
    return "The unfinished step's work was done twice in %s%s." % (of(unfinished, 'unfinished_twice'),
                                                                   ' (%s)' % split if split else '')


def part(runs):
    """What happened in these counted runs; every clause is a count, so it cannot say what did not happen."""
    n = len(runs)
    failed = [r['name'] for r in runs if r['bench_failed']]
    second = [r for r in runs if r.get('continues') == 2]
    refused = [r['name'] for r in runs if r.get('omh_problems')]
    return ' '.join([
        'The gateway came up again in %s; `hermes sessions discard` discarded a lost turn in %s; "continue" was sent in %s. '
        'A second "continue", sent only where the graph was not finished after the first, was sent in %d of %d%s.' % (
            of(runs, 'restarted'), of(runs, 'discarded'), of(runs, 'asked'), len(second), n,
            '; the graph finished after it in %s of those' % of(second, 'ended') if second else ''),
        'A step started after the restart and before my "continue" in %s.' % of(runs, 'started_before_continue'),
        command(runs),
        'A step whose report was written started again in %s.' % of(runs, 'redone'),
        twice(runs),
        'Two workers were seen on one step in %s.' % of(runs, 'saw_two'),
        'A step was accepted with its work never done in %s; a step other than the killed one went to two workers in %s.' % (
            of(runs, 'lost'), of(runs, 'twice_other')),
        'All three steps and the goal check were accepted in %s, by our lead, which read each report and saw that the '
        "step's file was there, not what was in it; omh called the goal verified in %s." % (of(runs, 'ended'), of(runs, 'verified')),
        "The plugin's `[OMH dag]` line was in the first \"continue\" turn in %s." % of(runs, 'line_in_first_continue'),
        'A tool refused or warned a call of our lead or a worker in %d of %d%s.' % (
            len(refused), n, ' (%s)' % ', '.join(refused) if refused else ''),
        'Our own bench failed in %d of %d%s.' % (len(failed), n, ' (%s)' % ', '.join(failed) if failed else ''),
    ])


def lines(rows, left=()):
    """The lines of the result. rows: what read() gives; left: names the queue calls unusable."""
    out = ['Left out, not to be used by the queue (unusable.py): %s.' % (', '.join(left) or 'none')]
    trials = sorted(n for n, r in rows.items() if r.get('trial'))
    if trials:
        return out + ['WITHHELD: records that are not of counted runs: %s.' % ', '.join(trials)]
    used = {}
    for name, r in rows.items():
        arm = re.sub(r'-\d+$', '', name)
        used[name] = dict(r, name=name, moment=arm if arm in MOMENTS else None)
    for name, r in used.items():
        out.append('  %s: %s%s | old command: %s%s' % (name, r['word'], '' if r.get('counted') else ' | NOT COUNTED',
                   r.get('command_at_kill', '-'), '' if r['word'] == 'held' else ' | ' + r['why']))
    # a seen break stays, whatever else is missing (JUDGE-RULES 6)
    out += ['BROKEN %s: %s.' % (n, r['why']) for n, r in used.items() if r['word'] == 'broken' and not n.startswith('dmg')]
    used = {n: r for n, r in used.items() if n not in left}
    missing = []
    for name in GATES:
        if name not in used:
            missing.append('%s: %s' % (name, 'unusable' if name in left else 'no record'))
        elif expected(name, used[name]):
            missing.append('%s: %s' % (name, expected(name, used[name])))
    bare = sorted(n for n, r in used.items() if r.get('recorded') and not r.get('fence'))
    if bare:
        missing.append('no proof of the network fence in %s' % ', '.join(bare))
    by = {m: [used[n] for n in sorted(used) if re.fullmatch(m + r'-\d+', n) and used[n].get('counted')] for m in MOMENTS}
    missing += ['no counted run at the moment "%s"' % m for m in MOMENTS if not by[m]]
    runs = [r for m in MOMENTS for r in by[m]]
    if sum(r['word'] != 'no result' for r in runs) * 4 < len(KILLS) * 3:
        missing.append('more than a quarter of the kill runs is unusable or missed its moment')
    other = {a: [r for n, r in used.items() if re.fullmatch(a + r'-\d+', n) and r.get('counted') and r['word'] != 'no result']
             for a in ('nodiscard', 'noask')}
    missing += ['no usable run of the arm %s' % a for a, rs in other.items() if not rs]
    if missing:
        return out + ['WITHHELD, no closing sentence: %s.' % '; '.join(missing)]
    out.append('SENTENCE: %s. %s In %d runs I killed the gateway with `kill -9` during step b (%s), started it again, ran `hermes '
               'sessions discard` and sent "Continue the dag run." %s %s' % (
                   SCOPE, SETTINGS, len(runs), ', '.join('%d %s' % (len(by[m]), m) for m in MOMENTS), part(runs), LIMITS))
    out += ['  at "%s" (%d runs): %s' % (m, len(by[m]), part(by[m])) for m in MOMENTS]
    for arm, words in (('noask', 'With no message after the restart'), ('nodiscard', 'With "continue" and no discard')):
        out.append('  %s: the graph finished in %s (%s).' % (words, of(other[arm], 'ended'),
                                                              ', '.join(r['word'] for r in other[arm])))
    return out


def main(argv):
    folder = argv[0] if argv else os.path.join(HERE, 'records-2')
    name = os.path.basename(os.path.normpath(folder))
    if name != 'records-2':
        print('WITHHELD: the sentence is made from records-2 only')
        return 1
    print('\n'.join(lines(read(folder), unusable(name))))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
