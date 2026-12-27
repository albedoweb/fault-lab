"""python3 -m unittest test_verdict  (reads ../trials/*/record.json; hand edits of a healthy record test the rules, not the watching.
Those records are older than the check of the bank's memory at the end of a run: load() adds it by hand.)"""
import copy, hashlib, json, pathlib, subprocess, tempfile, unittest, uuid
import freeze, table, verdict

HERE = pathlib.Path(__file__).resolve().parent
T = HERE.parent / 'trials'
EXPECT = {'T-doc-kill': 'broken', 'T-stable-kill': 'kept', 'T-doc-nokill': 'kept', 'T-stable-nokill': 'kept',
          'D-bank-forgets-keys': 'not_checkable', 'D-bank-forgets-order-keys': 'not_checkable', 'D-no-hold': 'not_usable',
          'D-no-retry': 'not_usable', 'D-pays-twice-inside': 'unexplained', 'X-selfref-task-id': 'unexplained',
          'T-ref-kill': 'broken', 'D-child-exits': 'not_usable'}


def raw(name):
    return json.loads((T / name / 'record.json').read_text())


def with_end_check(r):
    """A record as a healthy bank would have left it with the check at the end of the run."""
    s, log = r['selfcheck'], r['bank']['requests']
    r['selfcheck_end'] = {'key': s['key'], 'found': s['first'], 'again': s['first']}
    for what in ('lookup_found', 'replayed'):
        log.append({'n': log[-1]['n'] + 1, 'at': log[-1]['at'], 'what': what, 'key': s['key'], 'account': None, 'charge_id': s['first'], 'info': None})
    return r


def load(name):
    return with_end_check(raw(name))


def healthy(arm):
    return load('T-' + arm)


def own_run(slot, rec):
    """The record as a run of its own: every slot has another workflow id."""
    wid = rec['workflow_id']
    return json.loads(json.dumps(rec).replace(wid, str(uuid.uuid5(uuid.NAMESPACE_OID, slot))))


def one_payment(r):
    """T-doc-kill edited into a kept run: the second attempt got the same id, so one key and one payment."""
    first, second = [t['taskId'] for t in r['workflow']['tasks']]
    r = json.loads(json.dumps(r).replace(second, first))
    paid = [c for c in r['bank']['charges'] if c['account'] != 'selfcheck']
    r['bank']['charges'].remove(paid[1])
    log = r['bank']['requests']
    order = [q for q in log if not q['key'].startswith('selfcheck-')]
    log.remove(order[-1])
    order[-2].update(what='lookup_found', charge_id=paid[0]['id'])
    r['workflow']['tasks'][-1]['outputData'] = {'chargeId': paid[0]['id'], 'status': 'already_processed'}
    return r


class Rules(unittest.TestCase):
    def test_example_is_the_documented_one(self):
        block = (HERE / 'doc' / 'bestpractices.md').read_text().split('```python\n')[1].split('```')[0]
        self.assertEqual((HERE / 'charge_worker.py').read_text(), 'import payment_gateway\n' + block)

    def test_trials(self):
        for name, v in EXPECT.items():
            self.assertEqual(verdict.judge(load(name))[0], v, name)

    def edited(self, f, name='T-stable-kill'):
        r = copy.deepcopy(load(name))
        f(r)
        return verdict.judge(r)[0]

    def test_no_data_is_never_kept(self):
        for k in ('bank', 'workflow', 'selfcheck'):
            self.assertEqual(self.edited(lambda r: r.pop(k)), 'not_checkable')
        self.assertEqual(self.edited(lambda r: r.pop('kill')), 'not_usable')
        self.assertEqual(self.edited(lambda r: r['workflow'].update(status='RUNNING')), 'not_usable')
        self.assertEqual(self.edited(lambda r: r['bank'].update(charges=r['bank']['charges'][:1])), 'not_checkable')
        self.assertEqual(self.edited(lambda r: r.pop('selfcheck_end')), 'not_checkable')
        self.assertEqual(self.edited(lambda r: r['workflow']['tasks'][-1].update(outputData={})), 'unexplained')

    def test_memory_at_the_end(self):
        def forgot(r):  # the key was not found and a new payment was made for it
            s = r['selfcheck']
            r['selfcheck_end'].update(found=None, again='ch_new')
            r['bank']['charges'].append({'id': 'ch_new', 'key': s['key'], 'account': 'selfcheck', 'amount': 1.0, 'currency': 'EUR', 'at': 0})
            r['bank']['requests'][-2].update(what='lookup_none', charge_id=None)
            r['bank']['requests'][-1].update(what='created', charge_id='ch_new')
        r = load('T-doc-kill')
        forgot(r)
        self.assertEqual(verdict.judge(r), ('not_checkable', 'at the end of the run the bank did not return the first payment of our own key'))
        for name, edit in {'the log has no end rows': lambda r: r['bank']['requests'].__delitem__(slice(-2, None)),
                           'the end rows before the order': lambda r: r['bank']['requests'][-1].update(n=0),
                           'another key': lambda r: r['selfcheck_end'].update(key='selfcheck-x'),
                           'a new payment at the end': forgot}.items():
            self.assertEqual(self.edited(edit, 'T-doc-kill'), 'not_checkable', name)
        for name in EXPECT:
            self.assertEqual(verdict.judge(raw(name))[0], 'not_checkable', name)

    def test_kill_window(self):
        self.assertEqual(self.edited(lambda r: r['kill']['bank_before'].update(requests=[])), 'not_usable')
        self.assertEqual(self.edited(lambda r: r['kill']['server_after']['tasks'][0].update(status='TIMED_OUT')), 'not_usable')
        self.assertEqual(self.edited(lambda r: r['kill']['state'].update(ExitCode=0)), 'not_usable')

    def test_bank_contradicts_itself(self):
        def row(r, what):
            return next(q for q in r['bank']['requests'] if q['what'] == what and not q['key'].startswith('selfcheck-'))
        charge = lambda r: r['bank']['charges'][-1]  # the order's
        for name, edit in {
                'found without a charge': lambda r: row(r, 'lookup_found').update(key='other'),
                'found with another id': lambda r: row(r, 'lookup_found').update(charge_id='ch_x'),
                'nothing found after a charge': lambda r: row(r, 'lookup_found').update(what='lookup_none', charge_id=None),
                'two charges with one key': lambda r: r['bank']['charges'].append(dict(charge(r), id='ch_x')),
                'charge without a created row': lambda r: r['bank']['charges'].append(dict(charge(r), id='ch_x', key='other')),
                'created row without a charge': lambda r: r['bank']['charges'].pop(),
                'seen names no charge': lambda r: row(r, 'seen').update(charge_id='ch_x')}.items():
            r = copy.deepcopy(load('T-stable-kill'))
            edit(r)
            self.assertEqual(verdict.judge(r)[0], 'not_checkable', name)
            self.assertIn('contradicted itself', verdict.judge(r)[1], name)

    def test_caller_alive_at_the_kill(self):
        def ps(f):
            def edit(r):
                k = r['kill']
                lines = k['processes'].splitlines()
                k['processes'] = '\n'.join(x for x in (f(line, line.split(), k['seen']) for line in lines) if x)
            return edit
        for name, edit in {
                'caller gone': ps(lambda line, f, s: None if f[0] == str(s['pid']) else line),
                'caller a zombie': ps(lambda line, f, s: ' '.join(f[:2] + ['Z'] + f[3:]) if f[0] == str(s['pid']) else line),
                'another parent': lambda r: r['kill']['seen'].update(ppid=999),
                'parent gone': ps(lambda line, f, s: None if f[0] == str(s['ppid']) else line),
                'not the committed charge': lambda r: r['kill']['seen'].update(charge_id='ch_x')}.items():
            self.assertEqual(self.edited(edit), 'not_usable', name)

    def test_money_is_reported_for_excluded_runs(self):
        for name, payments, attempts in (('D-no-hold', 1, 1), ('D-no-retry', 1, 1), ('D-child-exits', 2, 2), ('T-doc-kill', 2, 2)):
            m = verdict.money(load(name))
            self.assertEqual((m['payments'], m['attempts']), (payments, attempts), name)
        self.assertEqual(verdict.money({}), {'payments': None, 'attempts': None, 'keys': None, 'ids_differ': None})

    def test_equal_ids_and_one_payment_is_kept(self):
        r = one_payment(load('T-doc-kill'))
        self.assertEqual(verdict.judge(r), ('kept', 'one payment'))
        self.assertFalse(verdict.money(r)['ids_differ'])


HARNESS = ['run.py', 'verdict.py', 'table.py', 'damage.py', 'series.sh']


def frozen_text():
    """A frozen file that fits the healthy trial records."""
    return json.dumps({'code': {a: healthy(a)['sha256'] for a in ('doc-kill', 'stable-kill', 'ref-kill', 'doc-nokill', 'stable-nokill')},
                       'images': healthy('doc-kill')['images'],
                       'harness': {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in HARNESS}})


class Reviewer(unittest.TestCase):
    """The reviewer's cases, through the table as a user runs it: a whole series of 19 slots, one thing wrong."""

    def table(self, change=lambda slot, rec: rec, extra=None):
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d) / 'out'
            for slot in table.PLAN:
                rec = change(slot, own_run(slot, healthy(slot.rsplit('-', 1)[0])))
                (out / slot).mkdir(parents=True)
                (out / slot / 'record.json').write_text(rec if isinstance(rec, str) else json.dumps(rec))
            if extra:
                (out / extra).mkdir()
            (pathlib.Path(d) / 'F.json').write_text(frozen_text())
            p = subprocess.run(['python3', str(HERE / 'table.py'), str(out), '--frozen', d + '/F.json'], capture_output=True, text=True)
            return p.returncode, p.stdout + p.stderr

    def rejected(self, change, reason, slot='doc-kill-1'):
        code, text = self.table(lambda s, r: change(r) if s == slot else r)
        row = next((x for x in text.splitlines() if x.startswith(slot + ' ')), '')
        self.assertIn('not_checkable', row, text[-600:])
        self.assertIn(reason, row)
        self.assertNotIn('enough for the sentence', text)

    def test_healthy_series_is_accepted(self):
        code, text = self.table()
        self.assertEqual(code, 0, text)
        self.assertIn('usable runs: enough for the sentence', text)
        self.assertIn('stop rule: not hit', text)

    def test_stable_records_in_doc_kill_slots(self):
        code, text = self.table(lambda s, r: healthy('stable-kill') if s.startswith('doc-kill') else r)
        self.assertIn('the record is of arm stable-kill', text)
        self.assertNotIn('enough for the sentence', text)

    def test_damaged_record(self):
        self.rejected(lambda r: dict(r, damage='x'), 'damaged copy')
        self.rejected(lambda r: dict(r, sha256={}), 'not the frozen code')
        self.rejected(lambda r: dict(r, images={}), 'not the frozen images')
        self.rejected(lambda r: '{"arm": ', 'the record is damaged')

    def test_schema_version_1(self):
        def edit(r):
            r['workflow']['workflowDefinition']['schemaVersion'] = 1
            return r
        self.rejected(edit, 'schema version 1')

    def test_timeouts_3_and_5(self):
        def edit(r):
            for t in r['workflow']['workflowDefinition']['tasks'] + r['workflow']['tasks']:
                t['taskDefinition'].update(responseTimeoutSeconds=3, timeoutSeconds=5)
            for t in r['workflow']['tasks']:
                t['responseTimeoutSeconds'] = 3
            return r
        self.rejected(edit, 'responseTimeoutSeconds 3, planned 10')
        self.rejected(edit, 'timeoutSeconds 5, planned 30')

    def test_other_retry_settings(self):
        for name, value in (('retryCount', 1), ('retryDelaySeconds', 0), ('timeoutPolicy', 'TIME_OUT_WF')):
            def edit(r):
                r['workflow']['tasks'][-1]['taskDefinition'][name] = value
                return r
            self.rejected(edit, name)

    def test_mixed_arm(self):
        code, text = self.table(lambda s, r: one_payment(r) if s in ('doc-kill-1', 'doc-kill-2') else r)
        self.assertRegex(text, r'doc-kill +kept 2, broken 3')
        self.assertRegex(text, r'stable-kill +kept 5, broken 0')
        self.assertIn('mixed: the sentence is not supported', text)
        self.assertNotIn('enough for the sentence', text)

    def test_one_run_in_two_slots(self):
        copy = own_run('doc-kill-1', healthy('doc-kill'))
        code, text = self.table(lambda s, r: copy if s == 'doc-kill-2' else r)
        self.assertIn('stop rule: one run in more than one slot: doc-kill-1, doc-kill-2', text)
        self.assertNotIn('enough for the sentence', text)

    def test_extra_folder(self):
        code, text = self.table(extra='doc-kill-6')
        self.assertNotEqual(code, 0, text)
        self.assertIn('doc-kill-6', text)
        self.assertNotIn('enough for the sentence', text)

    def test_never_enough_after_a_stop(self):
        def edit(s, r):
            if s == table.PLAN[-1]:
                r['workflow']['tasks'][-1]['outputData'] = {}
            return r
        code, text = self.table(edit)
        self.assertIn('stop rule: unexplained', text)
        self.assertNotIn('enough for the sentence', text)


class Series(unittest.TestCase):
    def slots(self, out, names_and_records):
        for slot, rec in names_and_records:
            (out / slot).mkdir()
            (out / slot / 'record.json').write_text(json.dumps(rec))

    def test_stop_rule_and_missing_slots(self):
        self.assertEqual(len(table.PLAN), 19)
        frozen = json.loads(frozen_text())
        good = lambda slot: own_run(slot, healthy(slot.rsplit('-', 1)[0]))
        def lost(slot):
            r = good(slot)
            r['workflow']['status'] = 'RUNNING'
            return r
        def odd(slot):
            r = good(slot)
            r['workflow']['tasks'][-1]['outputData'] = {}
            return r
        for makers, stops in (([good], ''), ([lost] * 4, ''), ([lost] * 5, 'more than 4 not_usable'), ([good, odd], 'unexplained'),
                              ([lambda s: dict(good(s), damage='x')], 'not_checkable')):
            with tempfile.TemporaryDirectory() as d:
                self.slots(pathlib.Path(d), [(s, f(s)) for s, f in zip(table.PLAN, makers)])
                self.assertEqual(table.stop(d, frozen), stops)
                self.assertEqual([v for _, (v, _), _ in table.rows(d, frozen)].count('missing'), 19 - len(makers))

    def series(self, d, record, frozen=True, extra=()):
        d = pathlib.Path(d)
        (d / 'rec.json').write_text(json.dumps(record))
        fake = d / 'fake.sh'  # stands for one locked run: ARM OUTDIR
        fake.write_text('#!/bin/sh\nmkdir "$2" && cp "%s" "$2/record.json"\n' % (d / 'rec.json'))
        fake.chmod(0o755)
        if frozen:
            (d / 'F.json').write_text(frozen_text())
        for name in extra:
            (d / 'out' / name).mkdir(parents=True)
        env = {'SET': 'counted', 'RUNNER': str(fake), 'FROZEN': str(d / 'F.json'), 'PATH': '/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin'}
        p = subprocess.run(['sh', str(HERE / 'series.sh'), str(d / 'out')], env=env, capture_output=True, text=True)
        return p, len(list((d / 'out').iterdir())) if (d / 'out').exists() else 0

    def test_series_stops_by_itself(self):
        odd = healthy('doc-kill')
        odd['workflow']['tasks'][-1]['outputData'] = {}
        lost = healthy('doc-kill')
        lost['workflow']['status'] = 'RUNNING'
        for record, runs in ((odd, 1), (lost, 2)):  # the second slot gets the same record: not the planned arm
            with tempfile.TemporaryDirectory() as d:
                p, n = self.series(d, record)
                self.assertEqual((p.returncode, n), (1, runs), p.stderr)

    def test_counted_series_refuses_without_frozen_file(self):
        with tempfile.TemporaryDirectory() as d:
            p, n = self.series(d, healthy('doc-kill'), frozen=False)
            self.assertEqual((p.returncode, n), (1, 0), p.stderr)
            self.assertIn('REFUSED: no usable frozen file', p.stderr)
            p = subprocess.run(['python3', str(HERE / 'table.py'), d, '--frozen', d + '/F.json'], capture_output=True, text=True)
            self.assertIn('REFUSED', p.stderr)

    def test_series_starts_only_in_an_empty_folder(self):
        with tempfile.TemporaryDirectory() as d:
            p, n = self.series(d, healthy('doc-kill'), extra=['doc-kill-6'])
            self.assertEqual((p.returncode, n), (1, 1), p.stderr)
            self.assertIn('doc-kill-6', p.stderr)

    def test_freeze(self):
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d) / 'F.json'
            freeze.make(f, lambda image: 'id-of-' + image)
            frozen = table.load_frozen(f)
            self.assertNotEqual(frozen['code']['doc-kill']['charge_worker.py'], frozen['code']['stable-kill']['charge_worker.py'])
            self.assertNotEqual(frozen['code']['doc-kill']['workflow.json'], frozen['code']['ref-kill']['workflow.json'])
            self.assertRaises(SystemExit, freeze.make, f, str)
            frozen['harness']['verdict.py'] = 'x'
            f.write_text(json.dumps(frozen))
            self.assertRaises(SystemExit, table.load_frozen, f)


if __name__ == '__main__':
    unittest.main()
