"""Scratch homes, environment, the macOS sandbox profile and the sanitizer for records."""
import getpass
import json
import os
import re
import socket
import subprocess
import tempfile

PYTHON = '/Library/Developer/CommandLineTools/usr/bin/python3'
VERSIONS = {'claude': '2.1.358', 'codex': '0.180.0', 'pi': '1.11.0', 'opencode': '2.6.7', 'gemini': '0.74.1'}


def binary(lab, harness):
    if harness == 'claude':
        return os.path.join(lab, 'dl/claude/x/package/claude')
    if harness in ('pi', 'gemini'):
        return os.path.join(lab, 'dl/node/bin/node')
    if harness == 'opencode':
        return os.path.join(lab, 'dl/opencode/x/package/bin/opencode')
    return os.path.join(lab, 'dl/codex/x/package/vendor/aarch64-apple-darwin/bin/codex')


def pi_cli(lab):
    return os.path.join(lab, 'dl/pi/node_modules/@earendil-works/pi-coding-agent/dist/cli.js')


def node_script(lab, harness):
    """Harnesses that are a script run by the lab's copy of node: the script."""
    if harness == 'pi':
        return [pi_cli(lab)]
    if harness == 'gemini':
        return [os.path.join(lab, 'dl/gemini/node_modules/@google/gemini-cli/bundle/gemini.js')]
    return []


def short_dir():
    return tempfile.mkdtemp(prefix='hp-', dir='/private/tmp')


def package_dir(lab, harness):
    """The folder of the downloaded package that the harness may read."""
    if harness in ('pi', 'gemini'):  # node and the installed packages both lie under dl/
        return os.path.join(lab, 'dl')
    d = os.path.dirname(binary(lab, harness))
    return d if harness == 'claude' else os.path.dirname(d)


def real_home():
    import pwd
    return pwd.getpwuid(os.getuid()).pw_dir


def q(path):
    return '"%s"' % path.replace('\\', '\\\\').replace('"', '\\"')


def profile(run, bin_dir, tag, ports, extra_dirs=(), ps=True):
    """Second wall behind env -i: the harness and all it starts cannot read the real home (only the scratch run folder
    and the folder of the binary), write anywhere else, talk to the keychain or preference services, connect to
    anything but `ports` on localhost (the fake model and the sink), or signal a process outside the sandbox. `tag` marks each refusal in the system log, so the refusals of this run can be listed."""
    run, bin_dir = os.path.realpath(run), os.path.realpath(bin_dir)
    scratch = [os.path.join(run, d) for d in ('home', 'cfg', 'tmp', 'work', 'bin')] + list(extra_dirs)
    parents, p = set(), run
    for start in (run, bin_dir):
        p = start
        while p != '/':
            parents.add(p)
            p = os.path.dirname(p)
    note = '(with message %s)' % q(tag)
    rules = ['(version 1)', '(allow default)',
             '(deny network* %s)' % note,
             '(allow network-outbound %s)' % ' '.join('(remote ip "localhost:%d")' % p for p in ports),
             '(deny signal %s)' % note,
             '(allow signal (target same-sandbox))',
             '(allow network-bind (local ip "localhost:*"))',
             '(allow network-inbound (local ip "localhost:*"))',
             '(allow network* (subpath %s))' % q(run),
             *['(allow network* (subpath %s))' % q(d) for d in extra_dirs],
             '(deny file-write* %s)' % note,
             '(allow file-write* %s (subpath "/dev"))' % ' '.join('(subpath %s)' % q(s) for s in scratch),
             '(deny file-read* (subpath "/Users") (subpath "/private/tmp") (subpath "/Library/Keychains") %s)' % note,
             '(allow file-read* %s (subpath %s))' % (' '.join('(subpath %s)' % q(s) for s in scratch), q(bin_dir)),
             '(allow file-read-metadata %s (subpath %s))' % (' '.join('(literal %s)' % q(x) for x in sorted(parents)),
                                                            q(os.path.join(run, 'records'))),
             '(deny mach-lookup %s %s)' % (' '.join('(global-name "%s")' % n for n in (
                 'com.apple.SecurityServer', 'com.apple.securityd.xpc', 'com.apple.secd',
                 'com.apple.cfprefsd.agent', 'com.apple.cfprefsd.daemon', 'com.apple.pasteboard.1')), note),
             '(deny user-preference-read %s)' % note,
             *(['(allow process-exec (with no-sandbox) (literal "/bin/ps"))'] if ps else [])]
    return '\n'.join(rules) + '\n'


def environment(harness, run, fake_port, sink_port, extra=None):
    """The whole environment of the harness (env -i)."""
    home, tmp = os.path.join(run, 'home'), os.path.join(run, 'tmp')
    proxy = 'http://127.0.0.1:%d' % sink_port
    env = {'HOME': home, 'TMPDIR': tmp, 'SHELL': '/bin/bash', 'LANG': 'en_US.UTF-8',
           'PATH': '%s:/usr/bin:/bin:/usr/sbin:/sbin' % os.path.join(run, 'bin'),
           'HTTP_PROXY': proxy, 'HTTPS_PROXY': proxy, 'http_proxy': proxy, 'https_proxy': proxy,
           'NO_PROXY': '127.0.0.1,localhost', 'no_proxy': '127.0.0.1,localhost',
           'PYTHONDONTWRITEBYTECODE': '1',
           # else CoreFoundation looks for .CFUserTextEncoding in the account's home, whatever HOME says
           '__CF_USER_TEXT_ENCODING': '0x%X:0x0:0x0' % os.getuid(), 'GIT_CEILING_DIRECTORIES': run}
    if harness == 'claude':
        env.update({'CLAUDE_CONFIG_DIR': os.path.join(run, 'cfg'), 'CLAUDE_CODE_TMPDIR': tmp,
                    'ANTHROPIC_BASE_URL': 'http://127.0.0.1:%d' % fake_port,
                    'ANTHROPIC_API_KEY': 'dummy-not-a-key',
                    'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1', 'DISABLE_AUTOUPDATER': '1',
                    'DISABLE_TELEMETRY': '1', 'DISABLE_ERROR_REPORTING': '1',
                    'CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL': '1',
                    'CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY': '1', 'ENABLE_CLAUDEAI_MCP_SERVERS': 'false',
                    'CLAUDE_CODE_DISABLE_CLAUDE_MDS': '1'})
    elif harness == 'codex':
        env['CODEX_HOME'] = os.path.join(run, 'cfg')
    elif harness == 'gemini':
        env.update({'GEMINI_CLI_HOME': home, 'GEMINI_API_KEY': 'dummy-not-a-key',
                    'GOOGLE_GEMINI_BASE_URL': 'http://127.0.0.1:%d' % fake_port, 'GEMINI_CLI_NO_RELAUNCH': 'true',
                    'GEMINI_FORCE_FILE_STORAGE': 'true', 'GEMINI_CLI_TRUST_WORKSPACE': 'true',
                    'GEMINI_TELEMETRY_ENABLED': 'false',
                    'GEMINI_CLI_SYSTEM_SETTINGS_PATH': os.path.join(run, 'cfg', 'system.json'),
                    'GEMINI_CLI_SYSTEM_DEFAULTS_PATH': os.path.join(run, 'cfg', 'system-defaults.json')})
    elif harness == 'pi':
        env.update({'PI_CODING_AGENT_DIR': os.path.join(run, 'cfg'), 'PI_OFFLINE': '1', 'PI_SKIP_VERSION_CHECK': '1'})
    else:
        env.update({'XDG_CONFIG_HOME': os.path.join(run, 'cfg'), 'XDG_DATA_HOME': os.path.join(home, 'data'),
                    'XDG_CACHE_HOME': os.path.join(home, 'cache'), 'XDG_STATE_HOME': os.path.join(home, 'state'),
                    'OPENCODE_DISABLE_MODELS_FETCH': '1', 'OPENCODE_DISABLE_AUTOUPDATE': '1',
                    'OPENCODE_DISABLE_DEFAULT_PLUGINS': '1'})
    env.update(extra or {})
    return env


CODEX_CONFIG = '''%smodel_provider = "fake"
approval_policy = "never"
sandbox_mode = "danger-full-access"
check_for_update_on_startup = false
cli_auth_credentials_store = "file"
mcp_oauth_credentials_store = "file"
project_doc_max_bytes = 0
[analytics]
enabled = false
[feedback]
enabled = false
[otel]
metrics_exporter = "none"
[features]
plugins = false
remote_plugin = false
apps = false
shell_snapshot = false
[model_providers.fake]
name = "fake"
base_url = "http://127.0.0.1:%d/v1"
wire_api = "responses"
request_max_retries = 0
stream_max_retries = 0
'''

# `security` is the macOS keychain tool. This stand-in comes first on PATH: it notes the call and finds nothing.
SECURITY_STUB = '''#!/bin/sh
printf '%%s\\n' "$*" >> %s
exit 44
'''


def gemini_settings(run, inactivity):
    shell = {'inactivityTimeout': inactivity} if inactivity else {}
    os.makedirs(os.path.join(run, 'home', '.gemini'))
    with open(os.path.join(run, 'home', '.gemini', 'settings.json'), 'w') as f:
        json.dump({'security': {'auth': {'selectedType': 'gemini-api-key'}},
                   'privacy': {'usageStatisticsEnabled': False},
                   'general': {'enableAutoUpdate': False, 'enableAutoUpdateNotification': False},
                   'telemetry': {'enabled': False}, 'advanced': {'ignoreLocalEnv': True}, 'tools': {'shell': shell}}, f)


def prepare(run, harness, fake_port, codex_model='fake-model'):
    """codex_model None: no model line, so that Codex takes its own default from its bundled catalog."""
    for d in ('home', 'cfg', 'tmp', 'work', 'bin', 'records'):
        os.makedirs(os.path.join(run, d))
    stub = os.path.join(run, 'bin', 'security')
    with open(stub, 'w') as f:
        f.write(SECURITY_STUB % ("'%s'" % os.path.join(run, 'work', 'security-calls.log')))
    os.chmod(stub, 0o755)
    here = os.path.dirname(os.path.abspath(__file__))
    for name in ('child.py', 'procs.py'):
        with open(os.path.join(here, name)) as src, open(os.path.join(run, 'bin', name), 'w') as dst:
            dst.write(src.read())
    if harness == 'codex':
        with open(os.path.join(run, 'cfg', 'config.toml'), 'w') as f:
            f.write(CODEX_CONFIG % ('model = "%s"\n' % codex_model if codex_model else '', fake_port))
    if harness == 'pi':
        with open(os.path.join(run, 'cfg', 'models.json'), 'w') as f:
            json.dump({'providers': {'fake': {'baseUrl': 'http://127.0.0.1:%d' % fake_port, 'api': 'anthropic-messages',
                                             'apiKey': 'dummy-not-a-key', 'models': [{'id': 'fake-model'}]}}}, f)
    if harness == 'opencode':
        os.makedirs(os.path.join(run, 'cfg', 'opencode'))
        with open(os.path.join(run, 'cfg', 'opencode', 'opencode.jsonc'), 'w') as f:
            json.dump({'update': 'disable', 'model': 'fake/m1', 'providers': {'fake': {
                'package': '@opencode/ai/providers/anthropic-compatible',
                'settings': {'baseURL': 'http://127.0.0.1:%d/v1' % fake_port, 'apiKey': 'dummy-not-a-key'},
                'models': {'m1': {}}}}}, f)
    # the work folder is its own git repository, so that no harness looks further up for a project root
    subprocess.run(['/usr/bin/git', 'init', '-q', os.path.join(run, 'work')], check=True,
                   env={'HOME': os.path.join(run, 'home'), 'PATH': '/usr/bin:/bin'})


def sanitizer(lab, home=None, user=None, host=None):
    home = home or real_home()
    user = user or getpass.getuser()
    host = host or socket.gethostname()
    lab = os.path.realpath(lab)
    words = sorted({host, host.split('.')[0]}, key=len, reverse=True)

    def clean(s):
        for p in (lab, '-' + re.sub(r'[^A-Za-z0-9]', '-', lab).lstrip('-')):
            s = s.replace(p, '<LAB>')
        s = s.replace(home, '~').replace(re.sub(r'[^A-Za-z0-9]', '-', home), '-HOME')
        s = re.sub(r'(?<![A-Za-z0-9])%s(?![A-Za-z0-9])' % re.escape(user), 'USER', s)
        for w in words:
            s = re.sub(r'(?<![A-Za-z0-9-])%s(?![A-Za-z0-9-])' % re.escape(w), 'HOST', s)
        return s

    return clean
