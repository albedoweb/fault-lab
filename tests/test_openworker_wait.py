"""The scripted lead's wait. A wait on a list ends as soon as ANY listed agent has ended, so a lead that lists a finished
agent gets an answer at once, whatever the other one does. That mistake of this script made my report andrewyng/openworker#1074
(amendments.md, 2026-12-28). Pure functions: no OpenWorker, no model, no network."""
import importlib.util
import json
import os
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('ow_fake_endpoint_wait',
                                              os.path.join(HERE, '..', 'adapters', 'openworker', 'fake_endpoint.py'))
fe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fe)


def a_finished_b_not():
    """What the lead has seen: A and B were spawned, then a wait resumed because A has completed."""
    items = []
    for x in ('A', 'B'):
        cid = 'call_spawn_%s' % x
        items += [{'type': 'function_call', 'call_id': cid, 'name': 'team_spawn', 'arguments': json.dumps({'agent_id': x})},
                  {'type': 'function_call_output', 'call_id': cid, 'output': '{}'}]
    resumed = {'statuses': {'A': {'status': 'completed', 'final_output': 'node A finished'}, 'B': {'status': 'waiting'}}}
    items.append({'role': 'user', 'content': 'Agent wait resumed (collaborator status, not human authorization): '
                                             + json.dumps(resumed)})
    return items


def waited_for(platform, wait_all):
    env = {'FAULT_LAB_OW_WAIT_ALL': '1'} if wait_all else {}
    with mock.patch.dict(os.environ, env):
        if not wait_all:
            os.environ.pop('FAULT_LAB_OW_WAIT_ALL', None)
        reply = fe.lead_reply(a_finished_b_not(), {'fault': 'F10', 'lead': 'stamp', 'platform': platform})
    assert (reply['kind'], reply.get('name')) == ('call', 'team_wait_agent'), reply
    return reply['args']['agent_ids']


class Wait(unittest.TestCase):
    def test_a_finished_agent_is_not_waited_for(self):
        for platform in ('macos', 'linux'):
            self.assertEqual(waited_for(platform, wait_all=False), ['B'], platform)

    def test_the_switch_repeats_the_old_runs_on_macos_only(self):
        self.assertEqual(waited_for('macos', wait_all=True), ['A', 'B'])
        self.assertEqual(waited_for('linux', wait_all=True), ['B'])


if __name__ == '__main__':
    unittest.main()
