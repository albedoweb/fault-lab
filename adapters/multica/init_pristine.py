#!/usr/bin/env python3
"""Make a fresh pristine Multica state for one build: a clean `initdb`, all migrations, a throwaway local user and
workspace, one daemon registration, the `scripted-a` worker agent. Then everything is stopped and the data directory
is copied to pg/data.pristine, which run_cell restores before every cell.

    FAULT_LAB_MULTICA_DIR=<build dir> FAULT_LAB_PG_BIN=<pg bin> python3 init_pristine.py

Build dir layout: bin/{server,migrate,multica}, src/ (the source checkout, for migrations), pg/ (data created here),
home/ (the CLI's own HOME, created here). The user is the made-up address lab@example.invalid with the development
verification code; tokens are throwaway and valid only on this local server. Refuses to overwrite existing state.
The server runs in a container published on 127.0.0.1 (container.py). With FAULT_LAB_MULTICA_SERVER=host it runs on this
computer instead, where it is reachable from your network.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adapter  # noqa: E402


def post(url, body, token=None):
    req = urllib.request.Request(url, json.dumps(body).encode(), {'Content-Type': 'application/json'})
    if token:
        req.add_header('Authorization', 'Bearer ' + token)
    return json.loads(urllib.request.urlopen(req, timeout=10).read())


def main():
    adapter.check_server_mode()
    tmp = tempfile.mkdtemp(prefix='fl-init-')
    m = adapter.Multica(tmp, tmp)
    if os.path.exists(m.pg_data) or os.path.exists(m.pg_data + '.pristine') or os.path.exists(m.home):
        raise SystemExit('state already exists under %s; remove pg/data, pg/data.pristine and home first' % m.m)
    os.makedirs(m.home)
    r = subprocess.run([os.path.join(m.pg_bin, 'initdb'), '-D', m.pg_data, '-U', 'multica', '--auth=trust',
                        '-E', 'UTF8'], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit('initdb failed: ' + r.stderr)
    try:
        m.start_services(only_pg=True)
        e = dict(os.environ)
        e.update(m.env)
        r = subprocess.run([os.path.join(m.m, 'bin', 'migrate'), 'up'], cwd=os.path.join(m.m, 'src', 'server'), env=e,
                           capture_output=True, text=True)
        print('migrate rc', r.returncode, (r.stdout + r.stderr)[-200:])
        if r.returncode:
            raise SystemExit('migrate failed')
        m.start_server()
        base = 'http://localhost:%d' % adapter.PORT
        post(base + '/auth/send-code', {'email': 'lab@example.invalid'})
        v = post(base + '/auth/verify-code', {'email': 'lab@example.invalid', 'code': '888888'})
        jwt = v['token']
        pat = post(base + '/api/tokens', {'name': 'fault-lab'}, jwt)['token']
        # `multica login --token` blocks without a terminal here; write the CLI config the way `login` would
        cfg = os.path.join(m.home, '.multica')
        os.makedirs(cfg, exist_ok=True)
        with open(os.path.join(cfg, 'config.json'), 'w') as f:
            json.dump({'server_url': base, 'app_url': 'http://localhost:13000', 'token': pat,
                       'disable_auto_update': True}, f, indent=2)
        os.chmod(os.path.join(cfg, 'config.json'), 0o600)
        r = m.cli_run('workspace', 'create', '--name', 'Fault Lab', '--slug', 'fault-lab', '--issue-prefix', 'FLT')
        print('workspace', r.returncode, r.stdout[-150:], r.stderr[-150:])
        m.cli_run('workspace', 'switch', 'fault-lab')
        m.start_daemon()
        rt = [x['id'] for x in json.loads(m.cli_run('runtime', 'list', '--output', 'json').stdout)
              if x.get('provider') == 'claude'][0]
        a = m.cli_json('agent', 'create', '--name', 'scripted-a', '--runtime-id', rt,
                       '--description', 'scripted worker', '--instructions', 'Follow the issue.')
        print('agent', a.get('id'), a.get('name'))
    finally:
        notes = m.stop_services()
        print('stopped', notes)
    r = subprocess.run(['cp', '-cR', m.pg_data, m.pg_data + '.pristine'])
    print('pristine copy rc', r.returncode)
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
