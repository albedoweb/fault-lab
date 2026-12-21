"""Round-2 rules: I12 needs a second delivery, I13 counts starts against a configured retry count, I4 may use the
system's own end time. Pure functions on small ledgers."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
for d in ('oracle', 'fw'):
    sys.path.insert(0, os.path.join(HERE, '..', d))
import invariants  # noqa: E402
import oracle  # noqa: E402


def ev(event, ts, node='B', attempt=1, **kw):
    return dict(event=event, ts=ts, node=node, attempt=attempt, **kw)


def starts(n):
    return [ev('start', i, attempt=i, pid=-1) for i in range(1, n + 1)] + [ev('fault_fired', 1.5)]


def verdict(fault, ledger, cfg, effects='effect:B key=-\n', done=False):
    inv = {'I12': invariants.i12_effect_once(ledger, effects)} if fault == 'F18' else {}
    if cfg:
        inv['I13'] = invariants.i13_retry_count(ledger, cfg)
    return oracle.verdict_of(fault, ledger, inv, done, {})[0]


class RetryRules(unittest.TestCase):
    def test_one_start_leaves_i12_not_exercised(self):
        ledger = starts(1) + [ev('effect', 1.2)]
        self.assertIsNone(invariants.i12_effect_once(ledger, 'effect:B key=-\n')['held'])
        self.assertEqual(verdict('F18', ledger, {}), 'INCONCLUSIVE')

    def test_second_delivery_is_judged(self):
        ledger = starts(2) + [ev('effect', 1.2), ev('effect', 2.2, attempt=2)]
        self.assertFalse(invariants.i12_effect_once(ledger, 'effect:B a\neffect:B b\n')['held'])

    def test_i13_exact_count(self):
        cfg = {'retry_count': 2}
        for n, held in ((1, False), (2, False), (3, True), (4, False)):
            self.assertIs(invariants.i13_retry_count(starts(n), cfg)['held'], held, n)
        self.assertIsNone(invariants.i13_retry_count(starts(1), {})['held'])

    def test_i13_in_the_verdict(self):
        cfg = {'retry_count': 2}
        self.assertEqual(verdict('F19', starts(1), cfg), 'FAIL')
        self.assertEqual(verdict('F19', starts(3), cfg), 'PASS')
        self.assertEqual(verdict('F19', starts(1), {}), 'PASS')
        self.assertEqual(verdict('F18', starts(1) + [ev('effect', 1.2)], cfg), 'FAIL')


class SystemEnd(unittest.TestCase):
    def test_system_record_replaces_the_next_start(self):
        ledger = [ev('start', 0, pid=-1), ev('start', 36, attempt=2, pid=-1), ev('end', 37, attempt=2, exit=0)]
        cfg = {'limit_s': 20, 'grace_s': 15}
        self.assertFalse(invariants.i4_bounded(ledger, cfg)['held'])
        self.assertTrue(invariants.i4_bounded(ledger + [ev('system_end', 21)], cfg)['held'])
        self.assertFalse(invariants.i4_bounded(ledger + [ev('system_end', 40)], cfg)['held'])


if __name__ == '__main__':
    unittest.main()
