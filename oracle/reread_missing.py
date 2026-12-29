#!/usr/bin/env python3
"""Read every stored run of runs/, rechecks/ and trials/ again with the judge of December 28 and with the one that gives
no result for a missing record (verdict_dec29). Read only: no verdict.json, card or count is changed.

    python3 oracle/reread_missing.py            # writes oracle/reread_missing*.tsv and prints the totals
    python3 oracle/reread_missing.py --stdout   # prints the totals only

`old` is verdict_dec28 over the invariants saved in verdict.json; `new` is verdict_dec29 over the same invariants,
corrected. A run "reproduces" when the judge as it ran (oracle.verdict_of, invariants.i3_restart) gives the saved word
and the saved I3 from the saved records; the others are listed apart. The workspace is not stored, so I12 keeps its saved
answer. The process table is taken from the saved I4 text. Four records outside the ledger are used here as death records
(the judge itself reads the ledger only): Multica's old_agent_stop.json (the daemon's own line that it stopped the old
process group before attempt 2); for Puppetmaster 1.60.0, gone.json (my watch of the step's command from outside); for
oh-my-hermes F7, old_worker_gone.json (the process tables of the run); and for Puppetmaster the look at the process table
that ended the run, with its time from run.json."""
import argparse
import collections
import copy
import csv
import datetime
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(REPO, 'fw'), REPO]
import invariants  # noqa: E402
import invariants_dec29  # noqa: E402
import oracle  # noqa: E402
import run_cell  # noqa: E402
import verdict_dec28  # noqa: E402
import verdict_dec29  # noqa: E402

# when the rules of round 2 entered oracle.py (commit ae31931b): a run made before was judged without them
ROUND2_RULES = '20261222T002712Z'
COLUMNS = ['run', 'system', 'cell', 'counted', 'card', 'reproduces', 'stored', 'old', 'new', 'invariant', 'old_held',
           'new_held', 'reason']


def load(folder, name, default=None):
    try:
        with open(os.path.join(folder, name)) as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return default


def seen_alive(inv):
    """The pids that the process table of the run showed, as the saved I4 text names them."""
    detail = (inv.get('I4') or {}).get('detail')
    text = ' '.join(detail) if isinstance(detail, list) else str(detail)
    pids = set()
    for m in re.finditer(r'(?:processes still alive: |faulted attempt\'s process )\[([\d, ]+)\]', text):
        pids.update(int(x) for x in m.group(1).split(','))
    return lambda pid: pid in pids


def with_agent_stop(folder, ledger):
    """The ledger plus a death line for B attempt 1, where old_agent_stop.json proves one."""
    stop = load(folder, 'old_agent_stop.json')
    b = {r['attempt']: r for r in ledger if r.get('event') == 'start' and r.get('node') == 'B'}
    if not stop or not stop.get('stop_before_attempt2') or 2 not in b or b.get(1, {}).get('pgid') != stop.get('attempt1_pgid'):
        return ledger
    return ledger + [{'event': 'process_gone', 'node': 'B', 'attempt': 1, 'ts': b[2]['ts'], 'last_alive': b[1]['ts']}]


def with_gone(folder, ledger):
    """Puppetmaster 1.60.0, F16: gone.json says how long after the kill of its supervisor the step's command was still
    there, watched from outside the run. That command is the fake worker of B attempt 1."""
    gone = load(folder, 'gone.json') or {}
    after = gone.get('command_gone_s_after_worker_kill')
    kill = next((r['ts'] for r in ledger if r.get('event') == 'supervisor_killed'), None)
    first = next((r['ts'] for r in ledger if r.get('event') == 'start' and r.get('node') == 'B' and r['attempt'] == 1), None)
    if after is None or kill is None or first is None:
        return ledger
    return ledger + [{'event': 'process_gone', 'node': 'B', 'attempt': 1, 'ts': kill + after, 'last_alive': first}]


def with_worker_table(folder, ledger):
    """oh-my-hermes, F7: the process table made after the kill does not show the old worker (oracle/worker_tables.py)."""
    rec = load(folder, 'old_worker_gone.json') or {}
    b = next((r for r in ledger if r.get('event') == 'start' and r.get('node') == rec.get('node')
              and r.get('pid') == rec.get('old_worker_pid')), None)
    if b is None or not rec.get('gone_before_second_start') or rec.get('in_table_after_kill') is not False:
        return ledger
    return ledger + [{'event': 'process_gone', 'node': b['node'], 'attempt': b['attempt'], 'last_alive': b['ts'],
                      'ts': b['ts'] + rec['seconds_after_its_start']['table_after_kill']}]


def with_end_look(folder, ledger, system, rj, alive):
    """Puppetmaster: run_pm.py starts the judge right after the run, before it stops anything, and the judge looks for every
    worker in the process table. The time of that look, at the latest, is the start of the run plus the phases up to the
    judge's end. Other systems: not used, their harness stops services first."""
    p = rj.get('phases_s') or {}
    if system != 'puppetmaster' or not rj.get('started_utc') or not {'setup', 'service_start', 'fault_run', 'oracle'} <= set(p):
        return ledger
    t = datetime.datetime.fromisoformat(rj['started_utc'].replace('Z', '+00:00')).timestamp()
    t += p['setup'] + p['service_start'] + p['fault_run'] + p['oracle']
    ended = {(r['node'], r['attempt']) for r in ledger if r.get('event') == 'end'}
    return ledger + [{'event': 'end_look', 'node': r['node'], 'attempt': r['attempt'], 'ts': t} for r in ledger
                     if r.get('event') == 'start' and (r['node'], r['attempt']) not in ended and not alive(r['pid'])]


def reread(folder):
    """-> None for a verdict.json of another judge, else a dict about the run."""
    saved = load(folder, 'verdict.json')
    ev = (saved or {}).get('evidence')
    if not isinstance(ev, dict) or 'invariants' not in ev:
        return None
    rj = load(folder, 'run.json', {})
    fault, inv = saved['fault'], ev['invariants']
    round_no = run_cell.round_of(rj.get('label'))
    status, cfg = load(folder, 'status.json', {}), load(folder, 'config.json', {})
    driver = load(folder, 'driver.json')
    ledger = oracle.load_ledger(os.path.join(folder, 'ledger.jsonl'))
    made = re.search(r'-(\d{8}T\d{6}Z)$', os.path.basename(folder))
    if made and made.group(1) < ROUND2_RULES:
        round_no = 1
    actors = oracle.load_ledger(os.path.join(folder, 'actors.jsonl'))
    valid = {n: t['valid'] for n, t in ev.get('truth', {}).items()}
    alive = seen_alive(inv)
    done = ev.get('truth_all_done')
    args = (status, actors, driver)

    why_not = []
    as_ran = oracle.verdict_of(fault, ledger, copy.deepcopy(inv), done, *args, round_no=round_no, cfg=cfg)[0]
    if as_ran != saved['oracle']:
        why_not.append('oracle.py reads %s' % as_ran)
    if 'I3' in inv:
        i3 = invariants.i3_restart(ledger, valid, alive, round_no=round_no)['held']
        if inv['I3']['held'] is not None and i3 != inv['I3']['held']:
            why_not.append('invariants.py reads I3 %s' % i3)

    old = verdict_dec28.verdict_of(fault, ledger, copy.deepcopy(inv), done, *args, round_no=round_no, cfg=cfg)[0]
    extra = with_worker_table(folder, with_gone(folder, with_agent_stop(folder, ledger)))
    extra = with_end_look(folder, extra, saved['system'], rj, alive)
    new_inv = invariants_dec29.correct(inv, extra, status, cfg, round_no, fault, actors, valid, alive,
                                       settled=ev.get('settled_before_stop') or [],
                                       reviewer=bool(rj.get('review')) or rj.get('variant') in ('stamp', 'check'))
    new, reason = verdict_dec29.verdict_of(fault, extra, copy.deepcopy(new_inv), done, *args, round_no=round_no, cfg=cfg)
    changed = [(k, inv[k].get('held'), new_inv[k]['held'], new_inv[k]['detail'])
               for k in sorted(inv) if k in new_inv and inv[k].get('held') != new_inv[k]['held']]
    if 'SCOPE' in inv and inv['SCOPE'].get('outcome') != new_inv['SCOPE'].get('outcome'):
        changed.append(('SCOPE', inv['SCOPE'].get('outcome'), None, new_inv['SCOPE']['detail']))
    return {'run': os.path.relpath(folder, REPO), 'system': saved['system'], 'label': rj.get('label') or '',
            'fault': fault, 'variant': rj.get('variant') or '', 'counted': bool(rj.get('counted')),
            'run_id': rj.get('run_id') or os.path.basename(folder), 'stored': saved['oracle'], 'old': old, 'new': new,
            'why': reason, 'changed': changed, 'why_not': why_not}


def cards():
    """run folder -> the cells of tracker/cells.json that name it, and the cells themselves."""
    with open(os.path.join(REPO, 'tracker', 'cells.json')) as f:
        cells = json.load(f)
    named = collections.defaultdict(list)
    for c in cells:
        for part, runs in (('', c.get('runs')), ('later', (c.get('later') or {}).get('runs'))):
            for r in runs or []:
                named[r.rstrip('/')].append((c, part))
    return named


def read_all():
    found, other = [], 0
    for top in ('runs', 'rechecks', 'trials'):
        for path in sorted(glob.glob(os.path.join(REPO, top, '**', 'verdict.json'), recursive=True)):
            r = reread(os.path.dirname(path))
            if r is None:
                other += 1
            else:
                found.append(r)
    discards = os.path.join(REPO, 'runs', 'discards.jsonl')
    gone = {x['run_id'] for x in oracle.load_ledger(discards)}
    named = cards()
    for r in found:
        r['counted'] = 'discarded' if r['run_id'] in gone else 'yes' if r['counted'] else 'no'
        r['cards'] = named.get(r['run'], [])
        r['card'] = ' '.join(c['cell'] + (' (later runs)' if part else '') for c, part in r['cards']) or '-'
        r['cell'] = r['label'] or r['fault']
    return found, other


def lines(r):
    for k, was, now, detail in r['changed'] or [('-', '', '', '')]:
        word = lambda x: 'none' if x is None else str(x)
        text = r['why'] if r['old'] != r['new'] else '; '.join(detail) if isinstance(detail, list) else str(detail)
        if r['why_not']:
            text = 'not reproduced: %s. %s' % ('; '.join(r['why_not']), text)
        yield [r['run'], r['system'], r['cell'], r['counted'], r['card'], 'no' if r['why_not'] else 'yes', r['stored'],
               r['old'], r['new'], k, word(was), word(now), text]


def card_lines(found):
    cells = collections.OrderedDict()
    for r in found:
        for c, part in r['cards']:
            cells.setdefault((c['cell'], part), (c, []))[1].append(r)
    for (name, part), (c, runs) in sorted(cells.items()):
        changed = [r for r in runs if r['old'] != r['new']]
        if not changed:
            continue
        rec = c['later'] if part else c
        yield [name, part or 'card', c['system'], c['version'] if not part else rec.get('version', c['version']),
               c['group'] or c['cls'], rec['result'], '%d of %d' % (len(changed), len(runs)),
               ', '.join(sorted({'%s -> %s' % (r['old'], r['new']) for r in changed})),
               ', '.join(sorted({k for r in changed for k, _, now, _ in r['changed'] if now is None})),
               'no' if any(r['why_not'] for r in changed) else 'yes']


def write(name, head, rows):
    with open(os.path.join(HERE, name), 'w', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(head)
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--stdout', action='store_true')
    a = ap.parse_args(argv)
    found, other = read_all()
    moved = [r for r in found if r['old'] != r['new'] or r['changed']]
    apart = [r for r in found if r['why_not']]
    cl = list(card_lines(found))
    if not a.stdout:
        write('reread_missing.tsv', COLUMNS, [x for r in moved if not r['why_not'] for x in lines(r)])
        write('reread_missing_unreproduced.tsv', COLUMNS, [x for r in apart for x in lines(r)])
        write('reread_missing_cards.tsv', ['cell', 'part', 'system', 'version', 'group', 'card_result', 'runs_changed',
                                           'verdicts', 'no_result_from', 'reproduces'], cl)
    print('runs read: %d (other judges, not read: %d)' % (len(found), other))
    print('do not reproduce: %d' % len(apart))
    print('runs with a changed invariant or verdict: %d; with a changed verdict: %d'
          % (len(moved), sum(r['old'] != r['new'] for r in moved)))
    for title, keys in (('changed invariants', lambda r: [(r['system'], k, str(was), str(now))
                                                          for k, was, now, _ in r['changed']]),
                        ('changed verdicts', lambda r: [(r['system'], r['fault'] + (' ' + r['variant'] if r['variant']
                                                                                    else ''), r['old'], r['new'],
                                                         'counted=' + r['counted'],
                                                         'not reproduced' if r['why_not'] else '')]
                         if r['old'] != r['new'] else [])):
        print('\n%s:' % title)
        for k, n in sorted(collections.Counter(x for r in found for x in keys(r)).items()):
            print('  %3d  %s' % (n, '  '.join(k)))
    print('\ncards with a changed verdict: %d' % len(cl))
    for row in cl:
        print('  ' + ' | '.join(str(x) for x in row))
    return 0


if __name__ == '__main__':
    sys.exit(main())
