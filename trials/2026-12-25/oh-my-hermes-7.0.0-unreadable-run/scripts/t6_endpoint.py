"""Fake lead and children for test 6. The script of the existing /dag-ulw adapter, with two changes:
 - first chat turn: the lead stops once A and B are settled (before it hands out C), so the run stays open;
 - a turn whose message starts with RESUME: status of run `toy`, status with no run id (the only listing the lead has),
   ready; if OMH then says the run does not exist, the lead defines it again under the same id, as that reply says."""
import importlib.util
import json
import os
import sys
import time
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    'base', os.path.join(HERE, '..', '..', 'adapters', 'hermes_dag', 'fake_endpoint.py'))
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
ORIGINAL = base.lead_reply
RUN = os.environ['FAKE_RUN_DIR']


def note(name, **kw):
    with open(os.path.join(RUN, name), 'a') as f:
        f.write(json.dumps(dict(kw, ts=time.time())) + '\n')


def omh(cid, **args):
    return base.tool_call('tool_call', {'calls': [{'name': 'omh_dag', 'arguments': args}]}, cid), 'resume'


def lead_reply(body):
    msgs = body.get('messages', [])
    users = [m['content'] for m in msgs if m.get('role') == 'user' and isinstance(m.get('content'), str)]
    lines = sorted({x.strip()[:300] for m in msgs for x in str(m.get('content')).split('\n') if '[OMH dag]' in x})
    resumed = any(u.startswith('RESUME') for u in users)
    note('lead_context.jsonl', resumed=resumed, omh_dag_lines=lines, last_role=msgs[-1].get('role'),
         last_user=users[-1][:400] if users else None)
    if not resumed:
        r, tag = ORIGINAL(body)
        if r['tool_calls'] and r['tool_calls'][0]['id'].startswith('lead_dispatch') and \
                'c' in base.wave_of(r['tool_calls'][0]['id'].split('_', 3)[3]):
            return base.text('I stop here for today; the run toy stays open.'), 'stop'
        return r, tag
    ids = [i for i in base.issued_ids(msgs) if i.startswith('lead_')]
    res = base.results_of(msgs)
    if 'lead_r1' not in ids:
        return omh('lead_r1', action='status', run='toy')
    if 'lead_r2' not in ids:
        return omh('lead_r2', action='status')
    if 'lead_r3' not in ids:
        return omh('lead_r3', action='ready', run='toy')
    if ids[-1] == 'lead_r3':
        for name, cid in (('status_toy', 'lead_r1'), ('status_no_run', 'lead_r2'), ('ready_toy', 'lead_r3')):
            note('resume_replies.jsonl', call=name, reply=res.get(cid, '')[:1500])
        payload = base.unwrap(res.get('lead_r3', ''))
        base.dump_payload(payload)
        if payload and payload.get('reason') == 'run_not_found':
            return base.tool_call('tool_call', {'calls': [{'name': 'omh_dag', 'arguments': base.define_args()}]},
                                  'lead_define2'), 'define2'
        return base.after_result(msgs, ids, 'resume', payload, [res.get('lead_r3', '')])
    if ids[-1] == 'lead_define2':
        note('resume_replies.jsonl', call='define_again',
             reply=next((m.get('content') for m in reversed(msgs) if m.get('role') == 'tool'), '')[:1500])
    r, tag = ORIGINAL(body)
    if not r['tool_calls']:
        note('lead_final.jsonl', text=r['content'])
    return r, tag


base.lead_reply = lead_reply
ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1])), base.H).serve_forever()
