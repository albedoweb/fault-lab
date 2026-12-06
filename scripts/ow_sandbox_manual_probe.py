#!/usr/bin/env python3
"""Manual probe for the OpenWorker sandbox-on result (amendment A3, "OpenWorker with its sandbox on").

Written 2026-12-06 by a Claude agent. It does not use OpenWorker's runtime: it creates ONE OpenShell sandbox with the policy and
the mounts that OpenWorker's runtime builds (`policy()` and `policy_and_mounts()` in harness/runtime/src/sandbox.rs at commit
83dc779 of andrewyng/openworker, the non-Linux host branch: user `sandbox`, Landlock `hard_requirement`, no network), then asks
what the confined sandbox user can do with the two kinds of path the runtime depends on: the bind-mounted runner and workspace
(host directories) and the container's own file system. The policy is OpenWorker's, not weakened. It is a diagnostic, not a cell.

Usage (OpenShell 0.0.116 gateway running, `openshell` and `docker` on PATH, XDG_CONFIG_HOME pointing at the CLI config):
    FAULT_LAB_OW_RUNNER=<path of the linux runtime binary> python3 scripts/ow_sandbox_manual_probe.py <scratch dir>
Prints one JSON object. Deletes the sandbox it created.
"""
import json
import os
import shutil
import subprocess
import sys

IMAGE = ('ghcr.io/nvidia/openshell-community/sandboxes/base@sha256:'
         'aeef1c63f00e2913ea002ccb3aaf925f338b5c5d70e63576f0d95c16a138044e')
NAME = 'owr-manualprobe'


def sh(*a, timeout=60):
    try:
        r = subprocess.run(a, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, 'timed out'


def run_in(cmd, timeout=20):
    return sh('openshell', 'sandbox', 'exec', '-n', NAME, '--no-tty', '--timeout', str(timeout), '--', 'sh', '-c', cmd,
              timeout=timeout + 15)


def main():
    scratch = os.path.abspath(sys.argv[1])
    runner = os.environ['FAULT_LAB_OW_RUNNER']
    files, partner, ws = (os.path.join(scratch, x) for x in ('files', 'partner', 'ws'))
    for d in (files, partner, ws):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
    os.chmod(ws, 0o777)
    shutil.copy(runner, os.path.join(files, 'openworker'))
    os.chmod(os.path.join(files, 'openworker'), 0o755)
    policy = {'version': 1, 'filesystem_policy': {'include_workdir': False,
              'read_only': ['/usr', '/lib', '/etc', '/proc', '/dev/urandom', '/var/log', '/sandbox', '/opt/openworker', '/opt/partner'],
              'read_write': ['/tmp', '/dev/null', '/dev/pts', ws]}, 'landlock': {'compatibility': 'hard_requirement'},
              'process': {'run_as_user': 'sandbox', 'run_as_group': 'sandbox'}, 'network_policies': {}}
    with open(os.path.join(files, 'policy.json'), 'w') as f:
        json.dump(policy, f)
    mounts = {'docker': {'mounts': [{'type': 'bind', 'source': ws, 'target': ws, 'read_only': False},
                                    {'type': 'bind', 'source': files, 'target': '/opt/openworker', 'read_only': True},
                                    {'type': 'bind', 'source': partner, 'target': '/opt/partner', 'read_only': True}]}}
    out = {}
    sh('openshell', 'sandbox', 'delete', NAME)
    out['create'] = sh('openshell', 'sandbox', 'create', '--name', NAME, '--from', IMAGE, '--no-tty', '--detach', '--no-auto-providers',
                       '--policy', os.path.join(files, 'policy.json'), '--driver-config-json', json.dumps(mounts),
                       '--label', 'openworker-native=1', '--env', 'HOME=/tmp', '--cpu', '1', '--memory', '1Gi',
                       '--', '/bin/sleep', 'infinity', timeout=180)[0]
    try:
        sh('openshell', 'sandbox', 'exec', '-n', NAME, '--no-tty', '--timeout', '5', '--', 'true', timeout=20)   # the first exec can hang
        out['runner_on_bind_mount'] = run_in('/opt/openworker/openworker --version')
        out['ls_runner_dir'] = run_in('ls /opt/openworker')
        out['write_workspace'] = run_in('echo x > %s/probe.txt && echo written' % ws)
        out['ls_workspace'] = run_in('ls %s' % ws)
        out['write_tmp'] = run_in('echo x > /tmp/probe.txt && echo written')
        # the same file for an unconfined process (docker exec, uid 998): is it a permissions problem?
        rc, cid = sh('docker', 'ps', '-aq', '--filter', 'name=--%s-' % NAME)
        cid = cid.split()[0] if cid.split() else ''
        out['unconfined_uid998_reads_runner_dir'] = sh('docker', 'exec', '-u', '998', cid, 'ls', '/opt/openworker')
        out['unconfined_uid998_ids'] = sh('docker', 'exec', '-u', '998', cid, 'sh', '-c', 'id; stat -c "%U %a" /opt/openworker')
        # the runner copied onto the container's own file system (root, docker exec), then run by the confined user
        sh('docker', 'exec', cid, 'sh', '-c', 'cp /opt/openworker/openworker /tmp/rn && chmod 755 /tmp/rn && chown 998:998 /tmp/rn')
        out['runner_on_container_fs'] = run_in('/tmp/rn --version')
        out['kernel'] = run_in('uname -r')
        out['sandbox_log_landlock'] = [l for l in sh('docker', 'logs', cid)[1].splitlines() if 'Landlock' in l][:4]
    finally:
        out['delete'] = sh('openshell', 'sandbox', 'delete', NAME)[0]
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
