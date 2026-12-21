"""Unit tests for historical reconciliation (no network/private writes)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from experiments.phase05r import protocol, reconciliation


def _write_jsonl(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(json.dumps(r) for r in rows) + '\n')


class ReconciliationFixtures(unittest.TestCase):
    def _fixture(self, root: Path, ledger: Path, deleted=True):
        # 05A-01
        _write_jsonl(root / 'phase05a/live/gpt5101a/attempts.jsonl', [
            dict(receipt='r1', request='q1', model='GPT-5.4',
                 requested='GPT-5.4', input=10, output=2, http=200),
            dict(receipt='r2', request='q2', model='GPT-5.4',
                 requested='GPT-5.4', input=11, output=3, http=200),
        ])
        # 05A-02 live + dev
        _write_jsonl(root / 'phase05a02/live/gpt5301/attempts.jsonl', [
            dict(receipt='r3', request='q3', model='GPT-5.4',
                 input=20, output=4, http=200)])
        _write_jsonl(root / 'phase05a02/aborted/gpt5201/attempts.jsonl', [
            dict(receipt='r4', request='q4', model='GPT-5.4',
                 input=5, output=1, http=200)])
        _write_jsonl(root / 'phase05a02/superseded/gpt5221/attempts.jsonl', [
            dict(receipt='r5', request='q5', model='GPT-5.4',
                 input=7, output=2, http=200)])
        # 05B confirm + dev
        _write_jsonl(root / 'phase05b/evidence/attempts_sanitized.jsonl', [
            dict(receipt='r6', request='q6', model='GPT-5.4', stage_dir='b1/seed8501/shard00',
                 input=30, output=6, http=200),
            dict(receipt='r7', request='q7', model='GPT-5.4', stage_dir='dev1',
                 input=40, output=8, http=200),
        ])
        if deleted:
            (root / 'phase05b/evidence').mkdir(parents=True, exist_ok=True)
            (root / 'phase05b/evidence/discarded_old_b4.json').write_text(
                json.dumps(dict(requests=405, tokens=38405)))
            (root / 'phase05b/evidence/protocol_hashes.json').write_text(
                json.dumps(dict(caveat='sealed caveat', current_code={},
                                sealed_by_stage={})))
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.write_text('\n'.join(json.dumps(r) for r in [
            dict(id='p1', purpose='probe', model='GPT-5.4',
                 usage=dict(prompt_tokens=100, completion_tokens=20)),
            dict(id='p2', purpose='cal', model='GPT-5.4',
                 usaged=dict(prompt_tokens=50, completion_tokens=10)),
            dict(purpose='old', ok=False),
        ]) + '\n')

    def test_counts_dedup_lifecycle_and_private_ledger(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'history'
            ledger = Path(td) / 'ledger.jsonl'
            self._fixture(root, ledger)
            out, priv = reconciliation.reconcile(root, ledger)
            # canonical = 2 (05A-01) + 1 (05A-02 live) + 1 (05B confirm)
            self.assertEqual(out['canonical']['requests'], 4)
            self.assertEqual(out['canonical']['unique_receipts'], 4)
            self.assertEqual(out['canonical']['tokens'], 12 + 14 + 24 + 36)
            # development = 2 (05A-02 dev) + 1 (05B dev)
            self.assertEqual(out['development']['requests'], 3)
            self.assertEqual(out['development']['tokens'], 6 + 9 + 48)
            # lifecycle adds disclosed deleted B4 405/38,405
            self.assertEqual(out['lifecycle']['requests'], 7 + 405)
            self.assertEqual(out['lifecycle']['tokens'],
                             out['canonical']['tokens'] +
                             out['development']['tokens'] + 38405)
            self.assertEqual(out['private_ledger']['total_rows'], 3)
            self.assertEqual(out['private_ledger']['unique_ids'], 2)
            self.assertEqual(out['private_ledger']['known_tokens'], 180)
            self.assertEqual(out['private_ledger']['unknown_rows'], 1)
            self.assertEqual(out['private_ledger']['overlap_ids_with_attempts'], 0)
            self.assertFalse(out['provider_export']['available'])
            self.assertIn('p1', priv['ledger_ids'])

    def test_duplicate_receipts_and_missing_receipt_are_counted(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'history'
            ledger = Path(td) / 'ledger.jsonl'
            self._fixture(root, ledger, deleted=False)
            _write_jsonl(root / 'phase05a/live/gpt5101a/attempts.jsonl', [
                dict(receipt='r1', request='q1', model='GPT-5.4',
                     input=10, output=2, http=200),
                dict(receipt='r1', request='q1', model='GPT-5.4',
                     input=10, output=2, http=200),
                dict(request='q9', model='GPT-5.4', input=1, output=1,
                     http=200),
            ])
            out, _ = reconciliation.reconcile(root, ledger)
            self.assertEqual(out['duplicate_receipt_rows'], 1)
            self.assertEqual(out['missing_receipt_rows'], 1)
            self.assertEqual(out['conflicting_receipt_usage_rows'], 0)

    def test_run_writes_public_private_and_no_review(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'history'
            ledger = Path(td) / 'ledger.jsonl'
            self._fixture(root, ledger)
            orig_pub, orig_priv = protocol.PUBLIC_ROOT, protocol.PRIVATE_ROOT
            protocol.PUBLIC_ROOT = Path(td) / 'public'
            protocol.PRIVATE_ROOT = Path(td) / 'private'
            try:
                reconciliation.run_reconciliation(root, ledger, 'recon-test')
                folder = protocol.PUBLIC_ROOT / 'recon-test'
                self.assertTrue((folder / 'reconciliation.json').is_file())
                self.assertTrue((folder / 'ledger_canonical_lifecycle.json').is_file())
                self.assertTrue((folder / 'protocol_hash_differences.json').is_file())
                self.assertFalse((folder / 'review.json').exists())
                self.assertTrue((protocol.PRIVATE_ROOT / 'reconciliation'
                                 / 'recon-test/join_private.json').is_file())
            finally:
                protocol.PUBLIC_ROOT, protocol.PRIVATE_ROOT = orig_pub, orig_priv


if __name__ == '__main__':
    unittest.main()
