#!/usr/bin/env python3
"""The judging part of run.py, moved here after the runs so that it can be run on the saved files. The rules are unchanged.
BAD = the reported fault is there, GOOD = it is not, MIXED or INVALID = neither, as this script reads it.
usage: python3 verdict.py ; reads every folder in runs/ again and compares with what record.json holds."""
import glob, json, os, re, sys


def judge(finding, text, status, why):
    """text: out.txt; status: status.json (#332 only); why: the reason the runner stopped the run, or empty."""
    def get(label):
        m = re.findall('^%s: (.*)$' % label, text, re.M)
        return m[-1].strip() if m else None

    verdict = 'INVALID'
    try:
        if finding == '331':
            seen = dict(starts=get('starts'), exit=get('exit of run'))
            if seen['exit'] == '2':
                verdict = {'1': 'BAD', '3': 'GOOD'}.get(seen['starts'], 'INVALID')
        elif finding == '332':
            task = json.JSONDecoder().raw_decode(status[status.index('{'):])[0]['tasks'][0]['status']
            seen = dict(killed=get('worker killed'), at38=get('command at 38 s'), task=task, exit=get('exit of run'),
                        after_recover=get('command after recover'))
            if seen['killed'] == 'yes':
                if seen['at38'] == 'alive' and task == 'running':
                    verdict = 'BAD'
                elif seen['at38'] == 'gone' and seen['after_recover'] == 'gone' and task != 'running' and seen['exit'] == '2':
                    verdict = 'GOOD'
                else:
                    verdict = 'MIXED'
        else:
            before = text.split('--- before the job is continued:')[1].split('exit of run:')[0]
            last = text.split('--- at the end:')[1]
            seen = dict(exit=get('exit of run'), starts=len(re.findall('^start ', last, re.M)), ends=len(re.findall('^end,', last, re.M)),
                        ended_in_pause='end, exit 0' in before)
            if seen['ended_in_pause'] and seen['exit'] == '0':
                verdict = {1: 'GOOD', 2: 'BAD'}.get(seen['starts'], 'INVALID')
    except Exception as e:
        seen = dict(unreadable=repr(e))
    if why:
        verdict = 'INVALID'
    return verdict, seen


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    bad = 0
    for folder in sorted(glob.glob(here + '/runs/*')):
        def read(name):
            path = os.path.join(folder, name)
            if not os.path.exists(path):
                return ''
            with open(path, encoding='utf-8', errors='replace') as f:
                return f.read()
        rec = json.loads(read('record.json'))
        got = judge(rec['finding'], read('out.txt'), read('status.json'), rec['stopped_because'])
        same = got == (rec['verdict'], rec['seen'])
        bad += not same
        print(os.path.basename(folder), got[0], 'as recorded' if same else 'NOT AS RECORDED')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
