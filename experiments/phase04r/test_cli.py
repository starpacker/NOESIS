import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from experiments.phase04r import cli, pilot as p, stats


def live_summary():
    return {
        'bootstrap_reps': stats.REPS,
        'range_ok': True,
        'range_observed': {'max_gap': 0.15, 'qualified': {}},
        'overall': {
            'status': 'ok',
            'h': 0.1, 'lower': 0.05, 'upper': 0.15,
            'R': 0.2, 'D': 0.1, 'p': 0.5, 'r': 0.2, 'd': 0.1,
        },
    }


def live_observed():
    return {
        'scheduled': 360,
        'pair_rows': 720,
        'valid_pairs': 720,
        'attempts': 1512,
        'planned_attempts': 1512,
        'by_cell': {f'cell{i}': 20 for i in range(36)},
    }


def live_cost():
    return {'requests': 1512, 'unknown': [], 'withinAll': True}


class CliGates(unittest.TestCase):
    def test_live_gates_require_complete_analysis_and_replay(self):
        c = p.example()
        pr = {'mode': 'live'}
        observed = live_observed()
        summary = live_summary()
        validation = {'checked': 2400, 'disagreements': 0}
        tests = {'freeze': True, 'node': True, 'python': True}
        result = cli.gates(pr, c, observed, True, summary, live_cost(),
                           validation, tests, replay_ok=True)
        self.assertEqual({g['status'] for g in result['gates'].values()}, {'PASS'})
        self.assertTrue(result['eligible_for_review_02'])
        self.assertEqual(result['next_action'], 'REVIEW')

        no_replay = cli.gates(pr, c, observed, True, summary, live_cost(),
                              validation, tests, replay_ok=False)
        self.assertEqual(no_replay['gates']['G5']['status'], 'FAIL')
        self.assertFalse(no_replay['eligible_for_review_02'])
        self.assertEqual(no_replay['next_action'], 'BLOCKED')

        partial = dict(observed, pair_rows=144, by_cell={})
        bad_g4 = cli.gates(pr, c, partial, True, summary, live_cost(),
                           validation, tests, replay_ok=True)
        self.assertEqual(bad_g4['gates']['G4']['status'], 'FAIL')

        missing_stat = live_summary()
        missing_stat['overall']['lower'] = None
        bad_stat = cli.gates(pr, c, observed, True, missing_stat, live_cost(),
                             validation, tests, replay_ok=True)
        self.assertEqual(bad_stat['gates']['G4']['status'], 'FAIL')

        bad_cost = dict(live_cost(), requests=1500, unknown=['x'])
        bad_g5 = cli.gates(pr, c, observed, True, summary, bad_cost,
                           validation, tests, replay_ok=True)
        self.assertEqual(bad_g5['gates']['G5']['status'], 'FAIL')

    def test_offline_modes_never_claim_live_gates(self):
        c = p.example()
        for mode in ('mock', 'blocked'):
            result = cli.gates({'mode': mode}, c, live_observed(), True,
                               live_summary(), live_cost(),
                               {'checked': 2400, 'disagreements': 0},
                               {'freeze': True, 'node': True, 'python': True},
                               replay_ok=True)
            self.assertEqual(result['gates']['G0']['status'], 'PASS')
            self.assertEqual(result['software_status'], 'PASS')
            for name in ('G1', 'G2', 'G3', 'G4', 'G5'):
                self.assertEqual(result['gates'][name]['status'], 'BLOCKED')
            self.assertEqual(result['next_action'], 'BLOCKED')
            self.assertFalse(result['eligible_for_review_02'])

    def test_freeze_check_requires_trusted_seed_and_matching_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.dict(os.environ, {'NOESIS_FREEZE_ROOT': tmp}):
                self.assertFalse(cli.freeze_check())
            (root / '.evaluation').mkdir()
            (root / '.evaluation' / 'seed').write_text('0' * 64)
            for name in ('benchmark.mjs', 'benchmark.lock.json', 'freeze.mjs'):
                (root / name).write_text('not the repository file')
            with patch.dict(os.environ, {'NOESIS_FREEZE_ROOT': tmp}):
                self.assertFalse(cli.freeze_check())


if __name__ == '__main__':
    unittest.main()
