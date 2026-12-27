#!/usr/bin/env python3
"""python3 table.py OUTROOT [--stop]   the counted table: all planned slots; a missing slot is shown as missing. Needs ../FROZEN.json.
python3 table.py --trial OUTROOT    every folder with a record, judged without the frozen file; says "trial", nothing is counted.
python3 table.py --ready            may a counted series start? (series.sh, before the first run)
--frozen FILE takes another frozen file (trials of the counted rules and unit tests; the table then says "trial").
A slot counts only as the planned run: arm = slot, no damage, code hashes and image ids as frozen, and in the server's own record the
planned workflow schema and task settings. Any difference is not_checkable, with the reason.
--stop (series.sh, after each run): exit 1 on any not_checkable or unexplained, on a slot that was run and left no record, on more than
4 not_usable, on a folder that is not in the plan, or on one run in two slots."""
import argparse, hashlib, json, pathlib, sys
import verdict

HERE = pathlib.Path(__file__).resolve().parent
FROZEN = HERE.parent / 'FROZEN.json'
HARNESS = ['run.py', 'verdict.py', 'table.py', 'damage.py', 'series.sh']  # ours, not copied into a run; frozen too
ARMS = ['doc-kill', 'stable-kill', 'ref-kill', 'doc-nokill', 'stable-nokill']
PLAN = ['%s-%d' % (arm, i) for i in range(1, 6) for arm in ARMS if i <= (5 if arm in ('doc-kill', 'stable-kill') else 3)]
NEEDED = {'doc-kill': 4, 'stable-kill': 4, 'doc-nokill': 2, 'stable-nokill': 2}  # usable runs without which the sentence is not supported
SCHEMA = 2
SETTINGS = {'responseTimeoutSeconds': 10, 'timeoutSeconds': 30, 'timeoutPolicy': 'RETRY', 'retryCount': 3, 'retryDelaySeconds': 60}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_frozen(path):
    """The frozen file, or exit: without it, or with our own code changed since, there is no counted table."""
    try:
        frozen = json.loads(pathlib.Path(path).read_text())
        assert set(frozen['code']) == set(ARMS) and frozen['images'] and set(frozen['harness']) == set(HARNESS)
    except (OSError, ValueError, KeyError, TypeError, AssertionError) as e:
        sys.exit('REFUSED: no usable frozen file %s (%s). Counted runs need it (freeze.py); for trials: table.py --trial' % (path, type(e).__name__))
    changed = [f for f in HARNESS if sha(HERE / f) != frozen['harness'][f]]
    if changed:
        sys.exit('REFUSED: changed since the freeze: ' + ', '.join(changed))
    return frozen


def not_planned(rec, arm, frozen):
    """'' or every way in which this record is not the planned run of this arm."""
    bad = []
    if rec.get('arm') != arm:
        bad.append('the record is of arm %s, the slot of %s' % (rec.get('arm'), arm))
    if rec.get('damage', 'not recorded') is not None:
        bad.append('damaged copy: %s' % rec.get('damage', 'not recorded'))
    have, want = rec.get('sha256') or {}, frozen['code'][arm]
    differ = sorted(f for f in set(have) | set(want) if have.get(f) != want.get(f))
    if differ:
        bad.append('code is not the frozen code: ' + ', '.join(differ))
    if rec.get('images') != frozen['images']:
        bad.append('images are not the frozen images')
    wf = rec.get('workflow') or {}
    definition, tasks = wf.get('workflowDefinition') or {}, wf.get('tasks') or []
    if definition.get('schemaVersion') != SCHEMA:
        bad.append('server record: workflow schema version %s, planned %s' % (definition.get('schemaVersion'), SCHEMA))
    # every place where the server's record states the task's settings: the workflow's definition and each attempt
    seen = [t.get('taskDefinition') or {} for t in (definition.get('tasks') or [{}]) + (tasks or [{}])]
    for name, value in SETTINGS.items():
        got = [d.get(name) for d in seen] + ([t.get(name) for t in tasks] if name == 'responseTimeoutSeconds' else [])
        other = [g for g in got if g != value]
        if other:
            bad.append('server record: %s %s, planned %s' % (name, other[0], value))
    return '; '.join(bad)


def judged(d, arm=None, frozen=None):
    """((verdict, reason), money) of one run folder. With a frozen file the run must also be the planned one."""
    try:
        rec = json.loads((d / 'record.json').read_text())
        money = verdict.money(rec)
        why = not_planned(rec, arm, frozen) if frozen else ''
        return (('not_checkable', why) if why else verdict.judge(rec)), money
    except Exception as e:  # a record that cannot be read or judged is no result
        return ('not_checkable', 'the record is damaged: %s: %s' % (type(e).__name__, str(e)[:80])), {}


def rows(out, frozen):
    for slot in PLAN:
        d = pathlib.Path(out) / slot
        if (d / 'record.json').exists():
            v, money = judged(d, slot.rsplit('-', 1)[0], frozen)
            yield slot, v, money
        else:
            yield slot, ('no_record' if d.exists() else 'missing', ''), {}


def unknown(out):
    return sorted(p.name for p in pathlib.Path(out).iterdir() if p.is_dir() and p.name not in PLAN)


def copies(out):
    """Slots whose records are of one and the same run (one workflow id of the server in two slots)."""
    seen = {}
    for slot in PLAN:
        try:
            wid = json.loads((pathlib.Path(out) / slot / 'record.json').read_text()).get('workflow_id')
        except (OSError, ValueError, AttributeError):
            continue  # no record, or a damaged one: rows() says so
        if wid:
            seen.setdefault(wid, []).append(slot)
    return [s for s in seen.values() if len(s) > 1]


def stop(out, frozen):
    if unknown(out):
        return 'folders that are not in the plan: ' + ', '.join(unknown(out))
    if copies(out):
        return 'one run in more than one slot: ' + '; '.join(', '.join(s) for s in copies(out))
    got = [v for _, (v, _), _ in rows(out, frozen)]
    bad = [v for v in got if v in ('not_checkable', 'unexplained', 'no_record')]
    return bad[0] if bad else 'more than 4 not_usable' if got.count('not_usable') > 4 else ''


HEAD = '%-24s %-13s %8s %8s %4s %10s  reason'


def line(name, v, why, m):
    print('%-24s %-13s %8s %8s %4s %10s  %s' % (name, v, *[m.get(f, '-') for f in ('payments', 'attempts', 'keys', 'ids_differ')], why))


def trial(out):
    print('TRIAL table: no frozen file, the planned settings are not checked, nothing here is counted')
    print(HEAD % ('folder', 'verdict', 'payments', 'attempts', 'keys', 'ids_differ'))
    for record in sorted(pathlib.Path(out).glob('*/record.json')):
        (v, why), m = judged(record.parent)
        line(record.parent.name, v, why, m)


def main(out, frozen, label):
    if unknown(out):
        sys.exit('REFUSED: folders that are not in the plan: ' + ', '.join(unknown(out)))
    print(label)
    print(HEAD % ('slot', 'verdict', 'payments', 'attempts', 'keys', 'ids_differ'))
    count = {a: {'kept': 0, 'broken': 0} for a in ARMS}
    got = list(rows(out, frozen))
    for slot, (v, why), m in got:
        line(slot, v, why, m)
        arm = slot.rsplit('-', 1)[0]
        if v in count[arm]:
            count[arm][v] += 1
    for arm in ARMS:
        print('%-14s kept %d, broken %d' % (arm, count[arm]['kept'], count[arm]['broken']))
    why, mixed = stop(out, frozen), [a for a in ARMS if count[a]['kept'] and count[a]['broken']]
    missing = sum(v == 'missing' for _, (v, _), _ in got)
    short = ['%s %d of %d needed' % (a, sum(count[a].values()), n) for a, n in NEEDED.items() if sum(count[a].values()) < n]
    if mixed:
        print('mixed: the sentence is not supported (%s)' % ', '.join(mixed))
    if why:
        print('usable runs: the series is stopped, the sentence is not supported')
    elif missing:
        print('usable runs: the series is not finished (%d slots missing), the sentence is not supported' % missing)
    elif short:
        print('usable runs: NOT ENOUGH, the sentence is not supported: ' + ', '.join(short))
    elif not mixed:
        print('usable runs: enough for the sentence')
    print('stop rule: ' + (why or 'not hit'))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('out', nargs='?')
    p.add_argument('--stop', action='store_true')
    p.add_argument('--trial', action='store_true')
    p.add_argument('--ready', action='store_true')
    p.add_argument('--frozen', default=str(FROZEN))
    a = p.parse_args()
    if a.trial:
        trial(a.out)
        sys.exit()
    frozen = load_frozen(a.frozen)
    if a.ready:
        sys.exit()
    if a.stop:
        why = stop(a.out, frozen)
        sys.exit('STOP: ' + why if why else 0)
    label = 'counted table' if pathlib.Path(a.frozen).resolve() == FROZEN else 'trial table (counted rules, not the frozen file of the series)'
    main(a.out, frozen, '%s, frozen file sha256 %s' % (label, sha(pathlib.Path(a.frozen))[:16]))
