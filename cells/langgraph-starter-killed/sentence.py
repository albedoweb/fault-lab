#!/usr/bin/env python3
"""sentence.py [RECORDS_FOLDER] [--smoke]: the table of all planned runs and the one closing sentence, made from the
judge's words. Withheld, with every reason, when a planned run is missing, a control or a damaged copy does not read as
planned (the watching is then not proven), or more than a quarter of the cell's runs cannot be counted."""
import os
import sys

import chain
import judge

HERE = os.path.dirname(os.path.abspath(__file__))
MOMENTS = ('begun', 'written', 'returned')
CONTROLS = ('control-1', 'repaired-control-1', 'forget-control-1', 'skip-control-1', 'double-control-1')
MINE = 'strong/langgraph-starter-killed'
QUEUE = os.path.join(HERE, '..', '..', 'run-lock')
OTHER = ('late-written', 'group-written', 'repaired-begun', 'repaired-written')
NAMES = {'begun': 'step A had begun and had written nothing', 'written': 'step A had written its effect and not returned',
         'returned': 'step A had returned and the command of the next step had not begun',
         'late-written': 'the same as "written", but I started it again only after the left command had ended',
         'group-written': 'the same as "written", but I killed the whole process group, commands included',
         'repaired-begun': 'at "begun", with a step of ours that takes a lock and checks what was done before it writes',
         'repaired-written': 'at "written", with the same checking step'}


def read(folder, smoke=False):
    repeats = sorted(n for n in (os.listdir(folder) if os.path.isdir(folder) else [])
                     if n not in chain.ALL and os.path.isdir(os.path.join(folder, n)))
    return {n: (judge.judge(os.path.join(folder, n), smoke) if os.path.isdir(os.path.join(folder, n)) else None)
            for n in chain.ALL + repeats}


def of(words, moment):
    return {n: r for n, r in words.items() if n.rsplit('-', 1)[0] == moment}


def why_not(words):
    out = ['%s: no record' % n for n, r in words.items() if r is None]

    def need(name, **want):
        r = words.get(name)
        for k, v in want.items():
            if r is not None and r.get(k) != v:
                out.append('%s: %s is %r, expected %r' % (name, k, r.get(k), v))

    for n in CONTROLS:
        need(n, word='control ok')
    need('forget-written-1', word='seen', finished_again='yes')
    need('skip-written-1', word='seen', cut_off_again='no', end='no')
    need('double-written-1', word='seen', result_twice=['S'])       # the reviewer's copy: the doubled result is named
    # a side arm that did not run as built proves nothing about two at once, and then the cell's words are not proven
    for arm in OTHER:
        for n in sorted(of(words, arm)):
            r = words[n]
            want = dict(word='seen', two_at_work='no', **({'effect_twice': 'no'} if arm.startswith('repaired') else {}))
            for k, v in want.items():
                if r is not None and r.get(k) != v:
                    out.append('%s: side arm: %s is %r, expected %r' % (n, k, r.get(k), v))
    if times(words) is None:
        out.append('the restart time and the command time are not in the records')
    healthy = [r for m in MOMENTS for r in of(words, m).values() if r]
    bad = sum(r['word'] != 'seen' for r in healthy)
    if healthy and bad * 4 > len(healthy):
        out.append('%d of %d runs cannot be counted (more than a quarter)' % (bad, len(healthy)))
    return out


def set_aside(words, log_lines):
    """JUDGE-RULES 21: a counted run that the queue's log marks (the Mac slept, a listener was open) is not counted.
    Returns the marked lines of this folder's counted runs."""
    sys.path.insert(0, QUEUE)
    import unusable
    bad = [x for x in unusable.split(log_lines, MINE)[1] if ' --smoke' not in x]
    for name in words:
        if any('--name %s\t' % name in x for x in bad):
            words[name] = {'word': 'no result', 'why': ['the queue calls this run not to be used']}
    return bad


def times(words):
    """(the wait before the restart as text, the length of step A's command) from the cell's own records."""
    used = [r for m in MOMENTS for r in of(words, m).values() if r and r['word'] == 'seen']
    wait = sorted({r['restart_s'] for r in used if 'restart_s' in r})
    took = sorted({r['command_s'] for r in used if 'command_s' in r})
    if not wait or not took:
        return None
    return ('%.1f s' % wait[0] if wait[0] == wait[-1] else '%.1f to %.1f s' % (wait[0], wait[-1]),
            '%d s' % took[0] if took[0] == took[-1] else '%d to %d s' % (took[0], took[-1]))


def table(words):
    lines = []
    for m in MOMENTS + OTHER:
        runs = of(words, m)
        usable = sum(bool(r) and r['word'] == 'seen' for r in runs.values())
        lines.append('%-17s planned %d, usable %d' % (m, len(runs), usable))
    for n, r in words.items():
        lines.append('  %-20s %s' % (n, chain.short(r) if r else 'no record'))
    return lines


def clause(moment, runs):
    used = [r for r in runs.values() if r and r['word'] == 'seen']
    bad = ['%s (%s: %s)' % (n, r['word'], '; '.join(r['why'])) for n, r in runs.items() if r and r['word'] != 'seen']
    n = len(used)
    lead = 'When' if moment in MOMENTS else 'Side run,'
    count = lambda k, v: sum(r.get(k) == v for r in used)
    if not n:
        s = '%s %s: no usable run.' % (lead, NAMES[moment])
    else:
        step = 'B' if moment == 'returned' else 'A'
        unread = [name for name, r in runs.items() if r and r['word'] == 'seen' and r.get('effect_twice') == 'not read']
        read_n = n - len(unread)
        effect = ('an effect stood twice in %d of %d' % (count('effect_twice', 'yes'), read_n) if read_n else
                  'whether an effect stood twice was not read in any run')
        s = ('%s %s: a finished step was run again in %d of %d; the cut-off step, %s, was given out again in %d of %d; '
             'two commands of one step were at work together in %d of %d; %s; the graph reached its end with all '
             'results in %d of %d.'
             % (lead, NAMES[moment], count('finished_again', 'yes'), n, step, count('cut_off_again', 'yes'), n,
                count('two_at_work', 'yes'), n, effect, count('end', 'yes'), n))
        if unread:
            s += ' The effects were not read in %s; nothing is said there about an effect standing twice.' % ', '.join(unread)
        if moment == 'returned':
            both = count('two_at_work', 'yes')
            if both:
                s += (' No command of step B was left from the first process here, so in %s both were started after the '
                      'restart.' % ('that run' if both == 1 else 'those %d runs' % both))
            else:
                s += (' Step B had been entered and no command of it was alive at the kill, so a command left by the first '
                      'process could not be at work beside a new one here: "at work together" at this moment does not '
                      'speak for LangGraph.')
        twice = sum('result_twice' in r for r in used)
        if twice:
            s += ' In %d the returned state held the result of a step more than once.' % twice
        if count('two_at_work', 'not seen'):
            s += ' In %d, whether two were at work together was not seen.' % count('two_at_work', 'not seen')
        if count('end', 'still moving'):
            s += ' In %d the second process was still running when I stopped watching, after %d s.' % (
                count('end', 'still moving'), judge.WATCH)
        errors = sorted({r['second_call_error'] for r in used if r.get('second_call_error')})
        if errors:
            s += ' The second call raised: %s.' % ' | '.join(errors)
        odd = sum(any(w.startswith('unexplained') for w in r['why']) for r in used)
        if odd:
            s += ' %d runs hold something unexplained and are to be read.' % odd
    if bad:
        s += ' Not counted: %s.' % ', '.join(bad)
    return s


def sentence(words):
    wait, took = times(words) or ('(not read)', '(not read)')
    text = ['LangGraph 1.3.6 as a library (no server), SqliteSaver, default durability ("async"), a graph of ours with a '
            'short and a long step side by side and a third after both, each step a separate child process started with '
            'subprocess.run, no model, one Mac: at one of three moments of the run I killed the process that ran the '
            'graph with kill -9, and %s after it was dead (except where said) started a new process that called '
            'invoke(None, config) with the same thread_id, as the documentation says. The command of step A takes %s '
            'from its start to its end, longer than that wait: two commands at work together depend on these two '
            'times.' % (wait, took)]
    text += [clause(m, of(words, m)) for m in MOMENTS + OTHER]
    text.append('LangGraph\'s documentation describes this repeat after a crash, the second run of the unfinished step '
                'and with it a possible second effect, and says of side effects in a node: "Application code must make '
                'those effects idempotent." So both are a documented choice, not a broken promise, and our plain step '
                'does not do what is asked there. A child process that lives on after its parent is killed is the '
                'operating system\'s behaviour; the subprocess.run call is ours. In the four documentation pages we read '
                'we found no sentence about a command of the first run that is still alive. These words are what was '
                'seen, not a rate. A real model, the LangGraph server, other savers and other durability modes were '
                'not run.')
    return ' '.join(text)


def main(argv):
    smoke = '--smoke' in argv
    argv = [a for a in argv if a != '--smoke']
    words = read(argv[0] if argv else os.path.join(HERE, 'smoke' if smoke else 'records'), smoke)
    if not smoke and not argv:          # the counted records of this folder: JUDGE-RULES 21
        with open(os.path.join(QUEUE, 'neighbour.log'), errors='replace') as f:
            log = f.read().splitlines()
        print('queue log: %d counted runs of this folder not to be used' % len(set_aside(words, log)))
    if not smoke and argv:
        print('NOTE: a folder was named, so the queue log was NOT read (JUDGE-RULES 21); for the result run without it')
    print('\n'.join(table(words)))
    stop = why_not(words)
    if stop:
        print('\nSENTENCE WITHHELD:\n  ' + '\n  '.join(stop))
        return 1
    print('\n' + sentence(words))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
