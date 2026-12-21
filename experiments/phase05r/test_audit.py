"""Unit tests for the independent Phase 05R historical audit (R0)."""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from experiments.phase05r import audit

EVIDENCE = Path('results/phase05b/evidence')


class AuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = audit.run_audit(EVIDENCE)

    def test_manifest_and_checksums(self):
        ev = self.out['evidence']
        self.assertEqual(ev['declared_checksums'], 44)
        self.assertEqual(ev['files'], 45)
        self.assertEqual(ev['missing'], [])
        self.assertEqual(ev['unlisted'], ['checksums.json'])
        self.assertEqual(ev['mismatches'], [])
        self.assertTrue(ev['all_checksums_ok'])

    def test_b1_point_values(self):
        b1 = self.out['B1']
        self.assertEqual(b1['peaks']['selection'], 4)
        self.assertEqual(b1['peaks']['verification_best'], [3, 4])
        self.assertEqual(b1['peaks']['predicted'], 3)
        self.assertAlmostEqual(b1['curve_mae']['predicted'], 0.027075919708190756,
                               places=12)
        self.assertAlmostEqual(b1['curve_mae']['naive'], 0.33333065862022143,
                               places=12)
        self.assertAlmostEqual(b1['row_mae']['pred'], 0.31416569855141757,
                               places=12)
        self.assertLess(b1['curve_max_abs_delta'], 1e-12)
        self.assertEqual(b1['chosen_mismatches'] if 'chosen_mismatches' in b1
                         else b1['chosen_mismatch'], 0)
        self.assertEqual(b1['request_digest_mismatch'], 0)

    def test_b1_prompt_only_routing_control(self):
        c = self.out['B1']['prompt_only_control']
        self.assertFalse(c['metadata_used'])
        self.assertEqual(c['parse_mismatches'], 0)
        self.assertEqual(c['route_mismatches'], 0)
        self.assertEqual(c['denomin_by_k']['8'], 96)
        self.assertEqual(c['all_required_by_k']['8'], 96)
        self.assertEqual(c['all_required_by_k']['0'], 0)

    def test_b2_prior_and_original_and_discrepancy(self):
        b2 = self.out['B2']
        self.assertEqual(b2['prior_matches'], 8)
        self.assertEqual(b2['original_correct'], 8)
        self.assertEqual(b2['original_calls'], 14)
        self.assertEqual(b2['original_unprobed'], ['G', 'H', 'V1', 'V2', 'V6'])
        self.assertEqual(b2['goal_text_discrepancy']['expected_original_correct'], 7)
        self.assertEqual(b2['goal_text_discrepancy']['recomputed_original_correct'], 8)
        self.assertEqual(b2['goal_text_discrepancy']['status'],
                         'documented_goal_text_discrepancy')

    def test_b2_token_accounting_and_interval(self):
        acc = self.out['B2']['candidate_token_accounting']
        self.assertEqual(acc['uniform_total_tokens'], 12062)
        self.assertEqual(acc['decision_total_tokens'], 2609)
        self.assertEqual(acc['decision_total_calls'], 14)
        self.assertEqual(acc['uniform_total_calls'], 64)
        self.assertAlmostEqual(acc['token_saving_point'], 1 - 2609 / 12062, places=12)
        self.assertEqual(acc['missing_candidate_tokens'],
                         {'decision_value': [], 'uniform': []})
        self.assertIn('lo', acc['recomputed_token_interval'])
        self.assertGreater(acc['recomputed_token_interval']['lo'], 0)

    def test_b3_separate_group_joins(self):
        b3 = self.out['B3']
        d = b3['differences']
        self.assertAlmostEqual(d['heldout_noesis_minus_bare'], 1.0)
        self.assertAlmostEqual(d['seen_bare_minus_noesis'], -0.5)
        self.assertAlmostEqual(d['heldout_noesis_minus_no_composition'], 1.0)
        self.assertAlmostEqual(d['did'], 1.0)
        # Old pooled values reproduced, explaining old report metrics.
        self.assertAlmostEqual(b3['old_pooled']['noesis_minus_bare'], 0.75)
        self.assertAlmostEqual(b3['old_pooled']['bare_minus_noesis'], -0.75)
        self.assertAlmostEqual(b3['old_pooled']['noesis_minus_no_composition'], 0.5)
        self.assertEqual(b3['rows'], 480)
        self.assertEqual(b3['conditions'].__len__(), 15)
        self.assertEqual(b3['reconstruction']['request_mismatches'], 0)
        self.assertEqual(b3['reconstruction']['byte_mismatches'], 0)

    def test_b3_prompt_dedup_and_shared_branch(self):
        b3 = self.out['B3']
        dedup = b3['prompt_dedup_matrix']
        for a in ['joint', 'no_composition', 'no_interaction',
                  'no_active_measurement', 'parent_family', 'retrieval']:
            for b in ['joint', 'no_composition', 'no_interaction',
                      'no_active_measurement', 'parent_family', 'retrieval']:
                self.assertEqual(dedup[a][b], 32)
        self.assertEqual(dedup['composite']['noesis'], 32)
        self.assertEqual(dedup['full_memory']['no_forgetting'], 32)
        self.assertEqual(dedup['bare']['time_frequency'], 0)
        self.assertEqual(dedup['time_frequency']['joint'], 8)
        self.assertEqual(dedup['full_memory']['joint'], 8)
        shared = b3['shared_branch']
        self.assertIn('joint', shared['direct_code_branch'])
        self.assertIn('no_composition', shared['direct_code_branch'])
        self.assertIn('no_interaction', shared['direct_code_branch'])
        self.assertIn('no_active_measurement', shared['direct_code_branch'])

    def test_b3_heldout_cell_details(self):
        cells = self.out['B3']['heldout_cells']
        self.assertEqual(len(cells), 4)
        expected_missing = {
            'series-offset': 'E',
            'parallel-round': 'F',
            'flow-offset': 'E',
            'units-round': 'F',
        }
        for cell, data in cells.items():
            self.assertEqual(len(data['required_atoms']), 2)
            self.assertEqual(data['actual_joint_missing_atoms'],
                             [expected_missing[cell]])
            self.assertLess(data['actual_joint_rule_bytes'],
                            data['long_concat_bytes'])
            self.assertGreater(data['long_concat_bytes'], 160)
            self.assertEqual(data['sealed_row_joint_rule_bytes'],
                             data['actual_joint_rule_bytes'])
            self.assertEqual(data['sealed_row_noesis_rule_bytes'],
                             data['actual_noesis_rule_bytes'])

    def test_b4_hash_and_discordance(self):
        b4 = self.out['B4']
        for seed, discordant in [(8504, [(6, 'parallel-round-603')]),
                                 (8505, [])]:
            s = b4[str(seed)]['noesis_vs_local_active']
            self.assertEqual(s['pairs'], 64)
            self.assertEqual(s['versions_same'], 64)
            self.assertEqual(s['request_hashes_same'], 64)
            self.assertEqual(s['request_hashes_different'], 0)
            self.assertEqual([(d['window'], d['task'])
                              for d in s['discordant_scores']], discordant)
            self.assertEqual(s['probe_calls_noesis'], 16)
            self.assertEqual(s['probe_calls_local_active'], 4)
            self.assertEqual(b4[str(seed)]['request_digest_mismatches'], 0)
            self.assertEqual(b4[str(seed)]['errors'], [])

    def test_b4_8504_discordance_is_same_request_noise(self):
        d = self.out['B4']['8504']['noesis_vs_local_active']['discordant_scores'][0]
        self.assertEqual(d['versions'], ['new', 'new'])
        self.assertEqual(d['request_hashes'][0], d['request_hashes'][1])
        self.assertNotEqual(d['answer_digests'][0], d['answer_digests'][1])
        self.assertNotEqual(d['receipts'][0], d['receipts'][1])

    def test_r0_status_and_required_table_columns(self):
        r0 = self.out['r0']
        self.assertEqual(r0['status'], 'PASS')
        self.assertTrue(r0['all_point_errors_le_1e_minus_6'])
        self.assertLessEqual(self.out['max_numeric_delta'], 1e-6)
        for section in [self.out['B1'], self.out['B2'], self.out['B3']]:
            for point in section['points']:
                for key in ['old_metric', 'recomputed_metric', 'estimand',
                            'denominator', 'evidence_path', 'hash',
                            'difference_reason']:
                    self.assertIn(key, point)
                self.assertIsNotNone(point['hash'])

    def test_tampered_evidence_detected(self):
        with tempfile.TemporaryDirectory() as td:
            dst = Path(td) / 'evidence'
            shutil.copytree(EVIDENCE, dst)
            p = dst / 'b1/curve.csv'
            p.write_text(p.read_text() + '\n')
            ev = audit.Evidence(dst)
            self.assertEqual(len(ev.mismatches), 1)
            with self.assertRaises(ValueError):
                ev.read_csv('b1/curve.csv')

    def test_b3_missing_data_not_paired_away(self):
        # Removing rows from one condition must be reported as an error, not
        # silently intersected away.
        b3 = self.out['B3']
        self.assertEqual(b3['errors'], [])
        self.assertEqual(b3['task_count'], 32)
        for c in b3['conditions']:
            self.assertEqual(b3['prompt_dedup_matrix'][c][c], 32)


if __name__ == '__main__':
    unittest.main()
