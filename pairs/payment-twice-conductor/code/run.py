#!/usr/bin/env python3
"""One run = one life of the containers.  python3 <round2>/run-lock/one_run.py python3 run.py ARM OUTDIR [DAMAGE]
ARM: doc-kill, stable-kill, ref-kill, doc-nokill, stable-nokill. DAMAGE: a name in damage.py (a copy of the code changed at one place). Label trials in OUTDIR."""
import difflib, hashlib, json, os, pathlib, shutil, subprocess, sys, time
import damage, verdict

HERE = pathlib.Path(__file__).resolve().parent
SERVER, BANK, WORKER, WORKER2 = ('faultlab-conductor-' + n for n in ('server', 'bank', 'worker', 'worker2'))
NET = 'faultlab-conductor-net'
CODE = ['bank.py', 'payment_gateway.py', 'charge_worker.py', 'worker_main.py', 'selfcheck.py', 'workflow.json', 'taskdef.json']
IMAGE, SERVER_IMAGE = 'faultlab-conductor-worker', 'conductoross/conductor:3.34.12'
END = ('COMPLETED', 'FAILED', 'TIMED_OUT', 'TERMINATED')


def sh(*a, check=True, timeout=60):
    p = subprocess.run(a, capture_output=True, text=True, timeout=timeout)
    if check and p.returncode:
        raise RuntimeError('%s: %s' % (' '.join(a[:4]), p.stderr[-400:]))
    return p.stdout


def wait(what, f, seconds):
    end = time.time() + seconds
    while time.time() < end:
        try:
            r = f()
        except (RuntimeError, ValueError):
            r = None
        if r:
            return r
        time.sleep(0.5)
    raise TimeoutError(what)


def http(path, post=None):
    a = ['docker', 'exec', SERVER, 'wget', '-q', '-T', '10', '-O', '-']
    if post is not None:
        a += ['--header', 'Content-Type: application/json', '--post-data', post]
    return sh(*a, 'http://localhost:8080/api' + path)


def bank_records():
    return json.loads(sh('docker', 'exec', BANK, 'python3', '-c',
                         'import urllib.request;print(urllib.request.urlopen("http://localhost:8000/records").read().decode())'))


def start_app(name, app, cpus, memory, env, args):
    sh('docker', 'create', '--init', '--name', name, '--network', NET, '--cpus', cpus, '--memory', memory,
       *[x for k, v in env.items() for x in ('-e', k + '=' + v)], IMAGE, *args)
    sh('docker', 'cp', str(app) + '/.', name + ':/app/code')
    sh('docker', 'start', name)


def selfcheck(*key):
    """In the bank's container, with our own key and account. No key: the first check. With its key: the check at the end of the run."""
    return json.loads(sh('docker', 'exec', '-e', 'BANK_URL=http://localhost:8000', '-e', 'ORDER_ACCOUNT=selfcheck',
                         '-w', '/app/code', BANK, 'python3', 'selfcheck.py', *key))


def stage(arm, damage_name, out):
    """Copy the code, apply the arm's change and the damage; keep the diff."""
    app = out / 'app'
    app.mkdir()
    for f in CODE:
        shutil.copy(HERE / f, app / f)
    changes = [damage.STABLE] if arm.startswith('stable') else [damage.REF] if arm.startswith('ref-') else []
    changes += [damage.DAMAGE[damage_name]] if damage_name else []
    diff = []
    for f, old, new in changes:
        text = (app / f).read_text()
        assert text.count(old) == 1, (f, old)
        (app / f).write_text(text.replace(old, new))
        diff += difflib.unified_diff(text.splitlines(1), text.replace(old, new).splitlines(1), f, f)
    (out / 'changes.diff').write_text(''.join(diff))
    return app


def main(arm, out, damage_name=None):
    kill, out = arm.endswith('-kill'), pathlib.Path(out).resolve()
    out.mkdir(parents=True)
    if sh('docker', 'ps', '-aq', '--filter', 'name=faultlab-').strip():
        sys.exit('a faultlab container exists')
    app, t0 = stage(arm, damage_name, out), time.time()
    rec = {'arm': arm, 'damage': damage_name, 'label': out.name, 'steps': [],
           'sha256': {f: hashlib.sha256((app / f).read_bytes()).hexdigest() for f in CODE},
           'images': {i: sh('docker', 'image', 'inspect', '-f', '{{.Id}}', i).strip() for i in (IMAGE, SERVER_IMAGE)}}
    step = lambda s: rec['steps'].append([round(time.time() - t0, 1), s])
    try:
        sh('docker', 'network', 'create', '--internal', NET)
        start_app(BANK, app, '0.25', '256m', {}, ['sh', '-c', 'mkdir -p /data && exec python3 -u /app/code/bank.py'])
        sh('docker', 'run', '-d', '--init', '--name', SERVER, '--network', NET, '--cpus', '1.25', '--memory', '3g', SERVER_IMAGE)
        wait('server', lambda: 'true' in sh('docker', 'exec', SERVER, 'wget', '-q', '-T', '5', '-O', '-', 'http://localhost:8080/health'), 150)
        step('server healthy')
        http('/metadata/taskdefs', (app / 'taskdef.json').read_text())
        http('/metadata/workflow', (app / 'workflow.json').read_text())
        wait('bank', bank_records, 30)
        rec['selfcheck'] = selfcheck()
        env = {'CONDUCTOR_SERVER_URL': 'http://%s:8080/api' % SERVER, 'ORDER_ACCOUNT': 'order-1'}
        cmd = ['/app/venv/bin/python', '-u', '/app/code/worker_main.py']
        start_app(WORKER, app, '0.5', '512m', {**env, 'PAY_HOLD': '1' if kill else '0'}, cmd)
        rec['workflow_id'] = wid = http('/workflow/payment_wf', '{"amount": 49.99, "currency": "EUR"}').strip()
        workflow = lambda: json.loads(http('/workflow/%s?includeTasks=true' % wid))
        step('workflow started')
        if kill:
            seen = wait('the payment answer', lambda: [r for r in bank_records()['requests'] if r['what'] == 'seen'], 60)
            step('bank answered and the worker has the answer')
            k = rec['kill'] = {'seen': json.loads(seen[0]['info']), 'server_before': workflow(), 'bank_before': bank_records(),
                               'processes': sh('docker', 'exec', WORKER, 'ps', '-eo', 'pid,ppid,stat,args', check=False)}  # empty if the worker program has ended
            sh('docker', 'kill', '-s', 'KILL', WORKER, check=False)  # the verdict reads the exit code
            step('SIGKILL to the worker container')
            sh('docker', 'wait', WORKER)
            k['state'] = json.loads(sh('docker', 'inspect', '-f', '{{json .State}}', WORKER))
            k['server_after'] = workflow()
            (out / 'worker1.log').write_text(sh('docker', 'logs', WORKER) + sh_err(WORKER))
            sh('docker', 'rm', WORKER)
            start_app(WORKER2, app, '0.5', '512m', {**env, 'PAY_HOLD': '0'}, cmd)
            step('new worker program started')
        wait('end state', lambda: workflow()['status'] in END, 200)
        step('workflow in an end state')
        time.sleep(15)  # anything late still reaches the bank
    except Exception as e:  # kept in the record; the verdict reads what is missing
        rec['error'] = '%s: %s' % (type(e).__name__, e)
        step('error')
    finally:
        if 'selfcheck' in rec:  # after the settle time, before the last reading: does the bank still remember our key?
            try:
                rec['selfcheck_end'] = selfcheck(rec['selfcheck']['key'])
                step('bank memory checked again')
            except Exception as e:
                rec['selfcheck_end_missing'] = str(e)[-300:]
        for key, f in (('workflow', lambda: json.loads(http('/workflow/%s?includeTasks=true' % rec['workflow_id']))), ('bank', bank_records)):
            try:
                rec[key] = f()
            except Exception as e:
                rec[key + '_missing'] = str(e)[-300:]
        for name, f in ((BANK, 'bank.log'), (SERVER, 'server.log'), (WORKER, 'worker1.log'), (WORKER2, 'worker2.log')):
            if sh('docker', 'ps', '-aq', '--filter', 'name=^%s$' % name).strip():
                (out / f).write_text(sh('docker', 'logs', name, check=False) + sh_err(name))
                if name == BANK:
                    sh('docker', 'cp', BANK + ':/data/bank.db', str(out / 'bank.db'), check=False)
                    sh('docker', 'cp', BANK + ':/app/freeze.txt', str(out / 'freeze.txt'), check=False)
                sh('docker', 'rm', '-f', name)
        sh('docker', 'network', 'rm', NET, check=False)
        rec['seconds'] = round(time.time() - t0)
        rec['verdict'], rec['money'] = verdict.judge(rec), verdict.money(rec)
        (out / 'record.json').write_text(json.dumps(rec, indent=1))
        print(arm, damage_name or '', rec['verdict'], rec['money'], '%d s' % rec['seconds'], rec.get('error', ''))


def sh_err(name):
    return subprocess.run(['docker', 'logs', name], capture_output=True, text=True).stderr


if __name__ == '__main__':
    main(*sys.argv[1:])
