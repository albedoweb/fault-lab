"""The judging of repeat/pm_*.py, pc_*.py, mu_*.py, hm_*.py and omh_*.py on made-up records. Nothing is installed or started."""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'repeat'))

import hm_77862  # noqa: E402
import hm_common  # noqa: E402
import mu_12944  # noqa: E402
import mu_7615  # noqa: E402
import mu_common  # noqa: E402
import omh_3732  # noqa: E402
import pc_11978  # noqa: E402
import pc_27243  # noqa: E402
import pc_common  # noqa: E402
import pm_332  # noqa: E402
import pm_338  # noqa: E402
import pm_343  # noqa: E402
import pm_344  # noqa: E402

CASES = {
    pm_332: dict(
        good=dict(proven_worker=True, alive_before_kill=True, worker_gone=True, alive_at_look=False, task='failed', exit=2,
                  alive_after_recover=False),
        wrong=dict(alive_at_look=True, task='running', alive_after_recover=True),
        no_fault=('proven_worker', 'alive_before_kill', 'worker_gone')),
    pm_338: dict(
        good=dict(stopped=True, ended_in_pause=True, exit=0, starts=1, ends=1),
        wrong=dict(starts=2, ends=2),
        no_fault=('stopped', 'ended_in_pause')),
    pm_343: dict(
        good=dict(child_alive_in_step=True, own_session=True, exit=2, timed_out=True, alive_after=False, looked_after_s=6.0),
        wrong=dict(alive_after=True),
        no_fault=('child_alive_in_step', 'own_session', 'timed_out')),
    pm_344: dict(
        good=dict(workers=[11], stopped=True, ran_at_stop=True, ended_in_pause=True, exit=0, task='complete',
                  timeout_line=False),
        wrong=dict(exit=2, task='failed', timeout_line=True),
        no_fault=('workers', 'stopped', 'ran_at_stop', 'ended_in_pause')),
    pc_27243: dict(
        good=dict(held=True, shell_gone=True, program_alive=True, status='succeeded', limit_held=True, limit_shell_gone=True,
                  limit_status='succeeded', control_held=True, control_status='succeeded'),
        wrong=dict(status='running', limit_status='timed_out'),
        no_fault=('held', 'shell_gone', 'limit_held', 'limit_shell_gone', 'control_held')),
    pc_11978: dict(
        good=dict(child_alive_before_kill=True, server_killed=True, child_survived=True, restarted=True, looked_after_s=80.0,
                  child_alive_at_look=False, run_status='failed'),
        wrong=dict(child_alive_at_look=True, run_status='running'),
        no_fault=('child_alive_before_kill', 'server_killed', 'child_survived', 'restarted')),
    mu_7615: dict(
        good=dict(children_seen=True, agent_gone=True, agent_ran_s=21.0, second_attempt=True, children_alive_at_retry=0),
        wrong=dict(children_alive_at_retry=2),
        no_fault=('children_seen', 'agent_gone', 'second_attempt')),
    mu_12944: dict(
        good=dict(agent_alive_before_kill=True, daemon_killed=True, agent_survived_kill=True, daemon_restarted=True,
                  second_attempt=True, first_alive_at_second=False),
        wrong=dict(first_alive_at_second=True),
        no_fault=('agent_alive_before_kill', 'daemon_killed', 'agent_survived_kill', 'daemon_restarted', 'second_attempt')),
    hm_77862: dict(
        good=dict(children_started=True, own_groups=True, timed_out=True, retry_running=True, looked_after_s=10.2,
                  plain_alive=False, own_pgroup_alive=False, own_session_alive=False),
        wrong=dict(own_pgroup_alive=True, own_session_alive=True),
        no_fault=('children_started', 'own_groups', 'timed_out', 'retry_running')),
    omh_3732: dict(
        good=dict(a_finished=True, a_handoff=True, a_unsettled=True, a_once_before_kill=True, gateway_killed=True,
                  resumed_ready=True, a_starts=1, b_starts=2, a_again_by_ready=False, a_handed_again=False,
                  a_accepted=True, second_ok=True),
        wrong=dict(a_starts=2, a_again_by_ready=True, a_handed_again=True),
        no_fault=('a_finished', 'a_handoff', 'a_unsettled', 'a_once_before_kill', 'gateway_killed', 'resumed_ready')),
}


def none(script):
    """How a script begins the answer that is no answer."""
    return 'could not test: ' if script.__name__.startswith(('pc_', 'mu_', 'hm_', 'omh_')) else 'no result: '


class Judging(unittest.TestCase):
    def test_three_answers(self):
        for script, case in CASES.items():
            with self.subTest(script.__name__):
                self.assertEqual(script.judge(case['good']), 'does not go wrong')
                self.assertEqual(script.judge(dict(case['good'], **case['wrong'])), 'goes wrong')
                self.assertTrue(script.judge({}).startswith(none(script)))

    def test_every_missing_record_is_no_result(self):
        for script, case in CASES.items():
            self.assertEqual(sorted(case['good']), sorted(script.KEYS))
            for record in (case['good'], dict(case['good'], **case['wrong'])):
                for key in script.KEYS:
                    with self.subTest(script=script.__name__, key=key):
                        short = {k: v for k, v in record.items() if k != key}
                        answer = script.judge(short)
                        self.assertTrue(answer.startswith(none(script)), answer)
                        self.assertIn(key, answer)

    def test_fault_not_landed_is_no_result(self):
        for script, case in CASES.items():
            for record in (case['good'], dict(case['good'], **case['wrong'])):
                for key in case['no_fault']:
                    with self.subTest(script=script.__name__, key=key):
                        empty = [] if key == 'workers' else False
                        self.assertTrue(script.judge(dict(record, **{key: empty})).startswith(none(script)))

    def test_27243_one_half_is_enough_and_the_control_must_work(self):
        good = CASES[pc_27243]['good']
        self.assertEqual(pc_27243.judge(dict(good, status='running')), 'goes wrong')
        self.assertEqual(pc_27243.judge(dict(good, limit_status='timed_out')), 'goes wrong')
        for record in (dict(good, control_status='running'), dict(good, status='failed'),
                       dict(good, status='running', program_alive=False)):
            self.assertTrue(pc_27243.judge(record).startswith('could not test: '), record)

    def test_11978_early_or_late_look_is_no_answer(self):
        for record in (CASES[pc_11978]['good'], dict(CASES[pc_11978]['good'], **CASES[pc_11978]['wrong'])):
            for seconds in (30.0, 700.0):
                self.assertTrue(pc_11978.judge(dict(record, looked_after_s=seconds)).startswith('could not test: '))
        self.assertTrue(pc_11978.judge(dict(CASES[pc_11978]['good'], run_status='running')).startswith('could not test: '))

    def test_7615_agent_stopped_too_early_is_no_answer(self):
        for record in (CASES[mu_7615]['good'], dict(CASES[mu_7615]['good'], **CASES[mu_7615]['wrong'])):
            self.assertTrue(mu_7615.judge(dict(record, agent_ran_s=3.0)).startswith('could not test: '))

    def test_77862_control_and_one_escaped_child(self):
        good, wrong = CASES[hm_77862]['good'], CASES[hm_77862]['wrong']
        self.assertEqual(hm_77862.judge(dict(good, own_session_alive=True)), 'goes wrong')
        for record in (good, dict(good, **wrong)):
            for short in (dict(record, plain_alive=True), dict(record, looked_after_s=2.0)):
                self.assertTrue(hm_77862.judge(short).startswith('could not test: '), short)

    def test_3732_nothing_handed_out_again_is_no_answer(self):
        self.assertTrue(omh_3732.judge(dict(CASES[omh_3732]['good'], b_starts=1)).startswith('could not test: '))

    def test_3732_goes_wrong_only_if_ready_handed_a_out_again(self):
        wrong = dict(CASES[omh_3732]['good'], **CASES[omh_3732]['wrong'])
        self.assertEqual(omh_3732.judge(dict(wrong, second_ok=False, a_accepted=False)), 'goes wrong')
        answer = omh_3732.judge(dict(wrong, a_again_by_ready=False))
        self.assertTrue(answer.startswith('could not test: ') and '`ready`' in answer, answer)

    def test_3732_does_not_go_wrong_needs_all_of_it(self):
        good = CASES[omh_3732]['good']
        for short, word in ((dict(second_ok=False), 'exit code 0'), (dict(a_handed_again=True), 'not handed out'),
                            (dict(a_accepted=False), 'accepted'), (dict(b_starts=1), 'step B'),
                            (dict(a_starts=0), 'start of step A')):
            answer = omh_3732.judge(dict(good, **short))
            self.assertTrue(answer.startswith('could not test: ') and word in answer, (short, answer))

    def test_3732_what_the_lead_passed_on_after_the_restart(self):
        def passed_on(ts, reply, nodes):
            return dict(action='delegate_task', ts=ts, nodes=nodes,
                        why='tasks handed out by omh_dag (%s reply), passed unchanged' % reply)
        actors = [passed_on(1, 'define', ['a', 'b']), dict(action='ready_after_restart', ts=11),
                  passed_on(12, 'ready', ['a', 'b'])]
        passed = omh_3732.handed_out(actors, 10)
        self.assertEqual(passed, [(12, 'ready', ['a', 'b'])])
        self.assertTrue(omh_3732.again_by_ready(passed, [2, 13]))
        self.assertFalse(omh_3732.again_by_ready(passed, [2, 9]))       # started again before it was handed out
        self.assertFalse(omh_3732.again_by_ready(passed, [2]))
        for other in ([passed_on(12, 'settle', ['a'])], [passed_on(12, 'ready', ['b'])], []):
            self.assertFalse(omh_3732.again_by_ready(omh_3732.handed_out(other, 10), [2, 13]), other)

    def test_3732_accepted_in_the_run_record(self):
        def record(*outcomes):
            return dict(nodes=[dict(id='a', attempts=[dict(outcome=o) for o in outcomes])])
        self.assertTrue(omh_3732.accepted(record('blocked', 'accepted'), 'a'))
        for other in (record(), record('accepted', 'failed'), None):
            self.assertFalse(omh_3732.accepted(other, 'a'))

    def test_3732_without_a_gateway_nothing_is_killed(self):
        box = mock.MagicMock()
        box.install.return_value = None
        box.gateways.return_value = []
        box.output.return_value = (0, '')
        box.lines.return_value = [dict(event='end', node='A'), dict(event='hold', node='B'),
                                  dict(event='start', node='B', pid=1)]
        box.until.return_value = True
        box.start.return_value.poll.return_value = None
        box.dir = '/x/hm-repeat-made-up'
        record = {}
        with mock.patch.object(omh_3732, 'plugin', return_value=None), mock.patch.object(omh_3732, 'endpoint', return_value=1), \
                mock.patch.object(omh_3732, 'settings', return_value=''), mock.patch.object(omh_3732.os, 'makedirs'), \
                mock.patch.object(omh_3732.os, 'mkdir'), mock.patch.object(omh_3732.glob, 'glob', return_value=['a.md']):
            problem = omh_3732.scenario(box, mock.Mock(version='v5.0.3', hermes=None), record)
        self.assertIn('gateway', problem)
        box.signal.assert_not_called()

    def test_socket_folder_line_says_what_became_of_it(self):
        with tempfile.TemporaryDirectory() as root:
            home = os.path.join(root, 'mine')
            for make, seen, word in ((True, True, 'removed now'), (False, True, 'gone already'),
                                     (False, False, 'not seen'), (False, None, 'is not there')):
                if make:
                    os.mkdir(hm_common.socket_folder(home, root))
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    hm_common.remove_socket_folder(home, root, seen)
                self.assertEqual(len(out.getvalue().splitlines()), 1)
                self.assertIn(word, out.getvalue())

    def test_77862_only_the_first_run_of_the_card_gets_a_command(self):
        model = hm_77862.Model('a command', hold=0)
        ask = dict(tools=[dict(function=dict(name=n)) for n in ('terminal', 'kanban_complete')], messages=[])
        self.assertIn('a command', model.reply(ask)['tool_calls'][0]['function']['arguments'])
        self.assertIsNone(model.reply(ask)['tool_calls'])
        self.assertEqual(model.first_requests, 2)
        self.assertIsNone(model.reply(dict(tools=[], messages=[]))['tool_calls'])

    def test_hermes_home_outside_the_folder_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            inside = os.path.join(folder, 'h')
            hm_common.check_home(dict(HOME=inside, HERMES_HOME=inside), folder)
            os.symlink(os.path.expanduser('~'), os.path.join(folder, 'link'))
            for bad in (None, os.path.expanduser('~/.hermes'), os.path.join(folder, 'link', '.hermes'), folder + '-other'):
                for name in ('HOME', 'HERMES_HOME'):
                    env = dict(HOME=inside, HERMES_HOME=inside)
                    env[name] = bad
                    with self.assertRaises(RuntimeError):
                        hm_common.check_home(env, folder)

    def test_multica_open_address_stops(self):
        check = mu_common.check_addresses
        here = 'p11\nf5\nn127.0.0.1:5000\np22\nf9\nn127.0.0.1:6000\n'
        docker = 'faultlab-repeat-mu-x-server\t127.0.0.1:6000->6000/tcp\n'
        self.assertIn('Nothing on another address', check(here, docker, {11}, 6000))
        self.assertIn('Nothing', check(here + 'p33\nn*:7000\n', docker, {11}, 6000))      # not mine
        for lsof, ports in ((here + 'p11\nn*:8096\n', docker),                              # a process of mine
                            (here.replace('n127.0.0.1:6000', 'n*:6000'), docker),            # the port of the server
                            (here, docker.replace('127.0.0.1:6000->', '0.0.0.0:6000->')),     # the published port
                            (here, docker + 'faultlab-repeat-mu-x-b\t[::]:8096->8096/tcp\n')):
            with self.assertRaisesRegex(RuntimeError, 'beyond this computer'):
                check(lsof, ports, {11}, 6000)
        for lsof, ports in (('', docker), (here, '')):
            with self.assertRaises(RuntimeError):
                check(lsof, ports, {11}, 6000)

    def test_no_known_fix_is_said_in_the_first_lines(self):
        # a report without a fixed version: said before anything is installed
        for module, common in ((pc_27243, pc_common), (pc_11978, pc_common), (hm_77862, hm_common)):
            out = io.StringIO()
            with mock.patch.object(common.platform, 'system', return_value='Windows'), contextlib.redirect_stdout(out):
                code = (common.main('1', 't', module.PLAN, module.FOUND, None, None, []) if common is pc_common
                        else module.main([]))
            self.assertEqual(code, 2)
            self.assertIn('I know of no release with a fix', ' '.join(out.getvalue().splitlines()[:3]))
            self.assertIn('no release with a fix', ' '.join(module.__doc__.split()))

    def test_hermes_may_write_in_a_macos_temporary_folder(self):
        text = omh_3732.approvals('/private/var/folders/x', 'a: 1\n')
        self.assertEqual(text, 'approvals:\n  single_query_mode: approve\n')
        self.assertEqual(omh_3732.approvals('/srv/x/tmp', 'a: 1\n'), '')
        with self.assertRaises(RuntimeError):
            omh_3732.approvals('/private/var/folders/x', 'approvals:\n  mode: manual\n')

    def test_only_the_socket_folder_of_this_home_is_removed(self):
        with tempfile.TemporaryDirectory() as root, contextlib.redirect_stdout(io.StringIO()):
            mine, other = (hm_common.socket_folder(os.path.join(root, n), root) for n in ('mine', 'other'))
            for folder in (mine, other):
                os.mkdir(folder)
                open(os.path.join(folder, 'control.sock'), 'w').close()
            hm_common.remove_socket_folder(os.path.join(root, 'mine'), root)
            self.assertFalse(os.path.exists(mine))
            self.assertTrue(os.path.exists(os.path.join(other, 'control.sock')))
            open(os.path.join(other, 'something else'), 'w').close()
            hm_common.remove_socket_folder(os.path.join(root, 'other'), root)
            self.assertTrue(os.path.exists(os.path.join(other, 'something else')))

    def test_multica_postgres_package(self):
        self.assertEqual(mu_common.pg_package('Darwin', 'arm64'), '@embedded-postgres/darwin-arm64')
        self.assertEqual(mu_common.pg_package('Linux', 'x86_64'), '@embedded-postgres/linux-x64')
        self.assertIsNone(mu_common.pg_package('Windows', 'AMD64'))

    def test_343_late_look_is_not_good(self):
        self.assertTrue(pm_343.judge(dict(CASES[pm_343]['good'], looked_after_s=50.0)).startswith('no result: '))

    def test_344_condition(self):
        self.assertIsNone(pm_344.condition('Darwin', (3, 15)))
        self.assertIn('Python 3.15', pm_344.condition('Linux', (3, 15)))
        self.assertIn('Python 3.15', pm_344.condition('Darwin', (3, 14)))


if __name__ == '__main__':
    unittest.main()
