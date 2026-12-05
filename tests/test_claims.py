"""Consistency of the claims files and of the recorded verification (prereg/claims_verification.json). The sources
themselves are not read here (they live outside the repository); `prereg/verify_claims.py` repeats that check."""
import json
import os
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SYSTEMS = ['multica', 'hermes-kanban', 'hermes-dag', 'openworker']


def load(rel):
    with open(os.path.join(ROOT, rel)) as f:
        return json.load(f)


class ClaimsTests(unittest.TestCase):
    def test_every_fault_has_an_entry_in_every_claims_file(self):
        for s in SYSTEMS:
            faults = {'F' + k.split('-f')[1].split('-')[0] for k in load('claims/%s.json' % s) if not k.startswith('_')}
            self.assertEqual(faults, {'F%d' % i for i in range(1, 15)}, s)

    def test_no_entry_still_has_an_empty_retrieval_date(self):
        for s in SYSTEMS:
            for k, v in load('claims/%s.json' % s).items():
                if k.startswith('_'):
                    continue
                self.assertTrue(v.get('retrieved'), '%s %s has no retrieval date' % (s, k))
                if v.get('quote') != 'NO-CLAIM':
                    self.assertTrue(v.get('url'), '%s %s has no url' % (s, k))

    def test_verification_record_has_every_claim_and_no_missing_quote(self):
        ver = load('prereg/claims_verification.json')
        for s in SYSTEMS:
            claims = {k for k in load('claims/%s.json' % s) if not k.startswith('_')}
            self.assertEqual(set(ver['systems'][s]['claims']), claims, s)
            for cid, rec in ver['systems'][s]['claims'].items():
                for it in rec['items']:
                    self.assertEqual(it['pin'], 'VERIFIED', '%s %s: %s' % (s, cid, it['quote'][:60]))
                if not rec['no_claim']:
                    self.assertTrue(any(i['role'] == 'main' for i in rec['items']), cid)

    def test_no_claim_entries_are_the_ones_without_a_quote(self):
        for s in SYSTEMS:
            for k, v in load('claims/%s.json' % s).items():
                if k.startswith('_'):
                    continue
                rec = load('prereg/claims_verification.json')['systems'][s]['claims'][k]
                self.assertEqual(rec['no_claim'], v.get('quote') == 'NO-CLAIM')

    def test_claims_md_exists_and_names_every_claim(self):
        with open(os.path.join(ROOT, 'prereg', 'claims.md')) as f:
            text = f.read()
        for s in SYSTEMS:
            for k in load('claims/%s.json' % s):
                if not k.startswith('_'):
                    self.assertIn('`%s`' % k, text)


if __name__ == '__main__':
    unittest.main()
