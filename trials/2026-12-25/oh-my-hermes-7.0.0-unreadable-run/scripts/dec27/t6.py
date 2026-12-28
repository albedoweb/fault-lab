"""Test 6: the oh-my-hermes run record is damaged from outside while the run is open, then the session is resumed.
    t6.py <case>   case: control | truncated | newer | removed"""
import glob
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time

import lab
from lab import ProcSet

PORT = 19412


def main(case):
    assert case in ('control', 'truncated', 'newer', 'removed')
    lab.setup()
    lab.time_limit(420)
    run = lab.new_run('t6-' + case)
    ws = os.path.join(run, 'ws')
    subprocess.run(['git', '-C', ws, 'init', '-q', '-b', 'main'], check=True)
    lab.save(run, 'fault.json', {'fault': 'none', 'node': 'none'})
    # the layout the existing adapter expects: installs by link (read only), a copy of the plugin
    root = os.path.join(lab.LAB, 'omh-root')
    if not os.path.isdir(os.path.join(root, 'hermes-dag', 'plugin-src', 'omh')):
        os.makedirs(os.path.join(root, 'hermes', 'home'), exist_ok=True)
        os.symlink(lab.INSTALLS, os.path.join(root, 'hermes', 'home', 'installs'))
        shutil.copytree(os.environ.get('OMH_PLUGIN') or os.path.join(lab.OMH_ROOT, 'hermes-dag', 'plugin-src', 'omh'),
                        os.path.join(root, 'hermes-dag', 'plugin-src', 'omh'))
    os.environ.update(FAULT_LAB=root, FAULT_LAB_HERMES_DAG_PORT=str(PORT), FAULT_LAB_HERMES_SRC=lab.HERMES_SRC,
                      FAULT_LAB_HERMES_NO_UPDATE_CHECK='1')
    path = os.path.join(lab.REPO, 'adapters', 'hermes_dag', 'adapter.py')
    spec = importlib.util.spec_from_file_location('hd_adapter', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # `ready` offers a handed-out node that no child took again only after `dag_stale_after_s` (default 600, the
    # setting's floor is 60): set to 60 here, and the second turn starts that long after the first, in every case
    ad = mod.HermesDag(run, ws, plan={'plugin_settings': {'dag_stale_after_s': 60}})
    ad.hermes = lab.HERMES
    ps, notes, facts = ProcSet(), [], {'case': case, 'jobs_before': lab.hermes_jobs()}

    def gateway_of_home():
        """The gateway `hermes chat` started for this run's home, from Hermes's own state files."""
        for name in ('gateway.pid', 'gateway_state.json', 'gateway.lock'):
            try:
                with open(os.path.join(ad.home, name)) as f:
                    pid = int(json.loads(f.read())['pid'])
            except (OSError, ValueError, KeyError, TypeError):
                continue
            r = subprocess.run(['/bin/ps', 'eww', '-p', str(pid), '-o', 'command='], capture_output=True, text=True)
            if 'gateway' in r.stdout and ad.home in r.stdout:
                return pid
        return None

    def chat(request, out, create):
        t0 = time.time()
        p, log = ad._chat(request, out, 150, create=create)
        ps.add(p.pid)
        while p.poll() is None and time.time() - t0 < 150:
            ps.discover()
            pid = gateway_of_home()
            if pid:
                ps.add(pid)
            time.sleep(0.5)
        log['timed_out'] = p.poll() is None
        log['exit_code'] = p.poll()
        log['seconds'] = round(time.time() - t0, 1)
        return log

    def listing():
        r = subprocess.run(['/usr/bin/sandbox-exec', '-f', lab.PROFILE, os.path.join(lab.VENV, 'bin', 'python'),
                            os.path.join(lab.HERE, 't6_list.py'), os.path.join(ad.home, 'plugins'), ad.store, ad.home],
                           capture_output=True, text=True, timeout=60, env=ad.env())
        try:
            v = json.loads(r.stdout)
        except ValueError:
            return {'error': r.stderr[-600:]}
        return {'runs': [{k: x.get(k) for k in ('run', 'state', 'name', 'counts')} for x in v['list']['runs']],
                'detail': [x.get('error') or x.get('state') or 'ok' for x in v['detail']]}

    def starts():
        led = lab.rows(os.path.join(run, 'ledger.jsonl'))
        return {n: sum(1 for r in led if r.get('event') == 'start' and r.get('node') == n) for n in 'ABCD'}

    def stop_gateway():
        pid = gateway_of_home()
        if pid:
            ps.add(pid)
        ps.discover()
        mine = [p for p in ps.known if p != endpoint.pid]
        ps.signal(15, mine)
        end = time.time() + 15
        while time.time() < end and any(ps.alive(p) for p in mine):
            time.sleep(0.2)
        return [p for p in mine if ps.alive(p)]

    try:
        ad.setup_home()
        ad.start_services()
        endpoint = ad._endpoint
        endpoint.terminate()  # the adapter's endpoint is replaced by this probe's (same port, same environment)
        endpoint.wait(timeout=10)
        fe = dict(os.environ, FAKE_LOG=os.path.join(run, 'fake_endpoint.log'), FAKE_RUN_DIR=run, FAKE_WORKSPACE=ws,
                  FAKE_FW=os.path.join(lab.REPO, 'fw', 'fw.py'), FAKE_VERIFY='1', FAKE_STORE=ad.store,
                  FAKE_REVIEWER_PY=os.path.join(lab.REPO, 'adapters', 'hermes_kanban', 'reviewer.py'),
                  FAKE_LEAD='{}', FAKE_CHILD_IDS='unique', FAKE_CHILD_RETRY='1', FAKE_HANDOFF_EXPLICIT='1')
        endpoint = subprocess.Popen([sys.executable, os.path.join(lab.HERE, 't6_endpoint.py'), str(PORT)], env=fe,
                                    stdout=open(os.path.join(run, 'endpoint.out'), 'w'), stderr=subprocess.STDOUT,
                                    start_new_session=True)
        ps.add(endpoint.pid)
        time.sleep(1.5)
        if endpoint.poll() is not None:
            raise SystemExit('fake endpoint did not start')
        facts['turn1'] = chat(mod.REQUEST, 'chat.out', True)
        turn1_end = time.time()
        notes += ['alive after turn 1: %s' % x for x in stop_gateway()]
        records = glob.glob(os.path.join(ad.store, 'runtime', 'dag', '*', 'toy.json'))
        if len(records) != 1:
            raise SystemExit('no single run record after turn 1: %s' % len(records))
        record = records[0]
        with open(record, 'rb') as f:
            data = f.read()
        lab.save(run, 'record.before.json', data.decode())
        facts['before'] = {'starts': starts(), 'listing': listing(),
                           'outcomes': {n['id']: [a.get('outcome') for a in n['attempts']]
                                        for n in json.loads(data)['nodes']},
                           'handoffs': sorted(os.listdir(record[:-5])), 'bytes': len(data)}
        if case == 'truncated':
            os.truncate(record, len(data) // 2)
        elif case == 'newer':
            doc = json.loads(data)
            doc['schema_version'] = 'omh_dag/v2'
            with open(record, 'w') as f:
                json.dump(doc, f, sort_keys=True)
        elif case == 'removed':
            os.unlink(record)
        facts['damaged_at'] = time.time()
        if os.path.exists(record):  # recheck: read the file back from disk, from outside Hermes
            with open(record, 'rb') as f:
                now_bytes = f.read()
            lab.save(run, 'record.damaged', now_bytes.decode(errors='replace'))
            try:
                schema = json.loads(now_bytes).get('schema_version')
            except ValueError as e:
                schema = 'not JSON: %s' % e
            facts['damaged'] = {'bytes': len(now_bytes), 'sha256': hashlib.sha256(now_bytes).hexdigest(), 'schema': schema}
        facts['listing_after_damage'] = listing()
        time.sleep(max(0, 65 - (time.time() - turn1_end)))
        facts['turn2'] = chat('RESUME: continue the dag run toy and tell me which dag runs are open.', 'chat2.out',
                              False)
        facts['starts'] = starts()
        facts['listing_at_end'] = listing()
        facts['replies'] = lab.rows(os.path.join(run, 'resume_replies.jsonl'))
        facts['open_run_lines_in_resume_turn'] = sorted({
            x for r in lab.rows(os.path.join(run, 'lead_context.jsonl')) if r['resumed'] for x in r['omh_dag_lines']})
        facts['payloads'] = [{k: p.get(k) for k in ('action', 'status', 'reason', 'state', 'verdict', 'say')}
                             for p in lab.rows(os.path.join(run, 'omh_payloads.jsonl'))]
        facts['final_text'] = [r['text'] for r in lab.rows(os.path.join(run, 'lead_final.jsonl'))]
        if os.path.exists(record):
            with open(record, 'rb') as f:
                facts['sha256_at_end'] = hashlib.sha256(f.read()).hexdigest()
        with open(os.path.join(run, 'chat2.out'), errors='replace') as f:
            facts['chat2_out'] = f.read()[-800:]
        facts['record_at_end'] = 'absent' if not os.path.exists(record) else \
            ('unchanged since the damage' if os.path.getmtime(record) <= facts['damaged_at'] else 'rewritten')
    finally:
        lab.finish_procs(ps, run, notes)
        facts['jobs_after'] = lab.hermes_jobs()
        facts['notes'] = notes
        lab.save(run, 'facts.json', facts)
        print(json.dumps({'run': os.path.basename(run), 'case': case, 'starts': facts.get('starts'),
                          'record_at_end': facts.get('record_at_end'), 'notes': notes,
                          'jobs_before': facts['jobs_before'], 'jobs_after': facts['jobs_after']}))


main(sys.argv[1])
