import json
import math
import random
import unittest
from pathlib import Path

from src.evolution import controller
from experiments.phase05r import measurement, policy


class LegacyExtraction(unittest.TestCase):
    def test_old_decision_value_renamed_and_old_files_untouched(self):
        src = Path('results/phase05b/evidence/b2/decisions.json')
        before = src.read_bytes()
        out = measurement.load_legacy_b2()
        self.assertEqual(src.read_bytes(), before)
        self.assertIn('fixed_prior_early_stop', out)
        self.assertNotIn('decision_value', out['fixed_prior_early_stop'])
        old = json.loads(before)['decision_value']
        self.assertEqual(out['fixed_prior_early_stop']['decisions'], old['decisions'])
        self.assertEqual(out['fixed_prior_early_stop']['costs'], old['costs'])
        self.assertEqual(out['legacy_prior_only'],
                         {c: (c in ('E', 'F')) for c in
                          ('E', 'F', 'G', 'H', 'V1', 'V2', 'V5', 'V6')})
        self.assertEqual(out['source_sha256'], measurement.sha256_file(src))


class ControllerMath(unittest.TestCase):
    def test_dirichlet_posterior_and_nine_paths(self):
        a = [1, 1, 2]
        self.assertAlmostEqual(controller.mean(a), (a[2] - a[0]) / sum(a))
        est = controller.estimate(a, 1200)
        # Explicit enumeration of the nine two-draw posterior predictive paths.
        total = sum(a)
        explicit = 0.0
        for i, ni in enumerate(a):
            for j, nj in enumerate(a):
                w = ni / total * ((nj + int(i == j)) / (total + 1))
                b = [v + int(k == i) + int(k == j) for k, v in enumerate(a)]
                explicit += w * abs(controller.mean(b))
        self.assertAlmostEqual(controller.lookahead(a, 2), explicit, places=12)
        expected = max(0.0, (explicit - abs(controller.mean(a))) / 2)
        self.assertAlmostEqual(est['value'], expected, places=12)
        self.assertAlmostEqual(est['voi_per_cost'], expected / 1200, places=12)
        self.assertAlmostEqual(controller.estimate([1, 2, 3], 1)['loss'],
                               controller.estimate([3, 2, 1], 1)['loss'])

    def test_history_plus_dirichlet_counts(self):
        c = dict(id='a', tie_key=0.5, history=dict(neg=0, zero=0, pos=1),
                 revealed=[-1])
        counts = policy.observed_counts(c)
        self.assertEqual(counts, [2, 1, 2])
        self.assertAlmostEqual(policy.posterior_mean(counts), 0.0)


class PermutationInvariance(unittest.TestCase):
    def make_state(self, strategy, ids, tie_keys, history, revealed, legacy=None):
        cands = []
        for cid in ids:
            cands.append(dict(id=cid, tie_key=tie_keys[cid],
                              history=history[cid], revealed=list(revealed[cid])))
        st = dict(strategy=strategy, world='w0', budget_total=32,
                  remaining_budget=16, step=sum(len(v) for v in revealed.values()),
                  candidates=cands, predicted_paired_tokens=1200,
                  seed=991, abstain_band=[0.25, 0.75],
                  tie_rule='tie_key_low')
        if legacy is not None:
            st['legacy_prior'] = legacy
        return st

    def test_all_strategies_map_under_id_dict_alias_permutation(self):
        ids = ['a', 'b', 'c', 'd']
        tie = {'a': 0.11, 'b': 0.22, 'c': 0.33, 'd': 0.44}
        hist = {i: dict(neg=0, zero=0, pos=1) for i in ids}
        hist['c'] = dict(neg=1, zero=0, pos=0)
        rev = {'a': [], 'b': [], 'c': [], 'd': []}
        legacy = {'a': 'positive', 'b': 'positive', 'c': 'negative', 'd': 'neutral'}
        strategies = ['prior_only', 'uniform', 'random', 'uncertainty',
                      'fixed_prior_early_stop', 'two_step_voi']
        for strat in strategies:
            base = policy.choose_action(self.make_state(
                strat, ids, tie, hist, rev, legacy if strat == 'fixed_prior_early_stop' else None))
            # Reverse dict order, rename ids, permute text aliases and tie keys with entities.
            mapping = {'a': 'z9', 'b': 'y8', 'c': 'x7', 'd': 'w6'}
            ids2 = list(reversed([mapping[i] for i in ids]))
            tie2 = {mapping[k]: v for k, v in tie.items()}
            hist2 = {mapping[k]: v for k, v in hist.items()}
            rev2 = {mapping[k]: v for k, v in rev.items()}
            legacy2 = {mapping[k]: v for k, v in legacy.items()} if legacy else None
            st2 = self.make_state(strat, ids2, tie2, hist2, rev2, legacy2)
            other = policy.choose_action(st2)
            a1 = base['action']
            a2 = other['action']
            if a1 in mapping:
                self.assertEqual(mapping[a1], a2, strat)
            else:
                self.assertEqual(a1, a2, strat)
            # Option lists map too.
            o1 = [mapping.get(o['candidate_id'], o['candidate_id']) for o in base['options']]
            o2 = [o['candidate_id'] for o in other['options']]
            self.assertEqual(o1, o2, strat)

    def test_hidden_fields_are_ignored_and_not_required(self):
        ids = ['a', 'b', 'c', 'd']
        tie = {'a': 0.11, 'b': 0.22, 'c': 0.33, 'd': 0.44}
        hist = {i: dict(neg=0, zero=0, pos=1) for i in ids}
        rev = {i: [] for i in ids}
        for strat in ['prior_only', 'uniform', 'random', 'uncertainty', 'two_step_voi']:
            st = self.make_state(strat, ids, tie, hist, rev)
            base = policy.choose_action(st)
            st2 = json.loads(json.dumps(st))
            for c in st2['candidates']:
                c.update(id_alias='alias-' + c['id'], kind='variant',
                         answer=123, required=['A'], family='series',
                         modifier='offset', old_id='E', preset_sign=1,
                         generation_order=7, text_alias='renamed text')
            other = policy.choose_action(st2)
            self.assertEqual(base['action'], other['action'], strat)
            self.assertEqual([o['candidate_id'] for o in base['options']],
                             [o['candidate_id'] for o in other['options']], strat)

    def test_tie_randomization_stable_and_independent(self):
        ids = ['a', 'b', 'c', 'd']
        tie = {'a': 0.5, 'b': 0.5, 'c': 0.5, 'd': 0.5}
        hist = {i: dict(neg=0, zero=0, pos=0) for i in ids}
        rev = {i: [] for i in ids}
        st = self.make_state('two_step_voi', ids, tie, hist, rev)
        r1 = policy.choose_action(st)
        r2 = policy.choose_action(st)
        self.assertEqual(r1, r2)
        # Different independent seed changes a tie only when options tie; stable otherwise.
        st2 = dict(st, seed=992)
        self.assertEqual(policy.choose_action(st2)['action'], r1['action'])


class ReferenceAndWorld(unittest.TestCase):
    def test_reference_label_sign_and_interval(self):
        lab = measurement.reference_label([1, 1, 0, 0, 0, 0, 0, 0], seed=3)
        self.assertEqual(lab['sign_decision'], 'include')
        self.assertAlmostEqual(lab['mean'], 0.25)
        # Percentile bootstrap interval includes zero for two positives out of
        # eight, so the mean rule labels this undetermined while the legacy
        # net-sum rule still includes it.
        self.assertEqual(lab['lo'], 0.0)
        self.assertEqual(lab['mean_decision'], 'undetermined')
        labp = measurement.reference_label([1, 1, 1, 1], seed=3)
        self.assertEqual(labp['mean_decision'], 'include')
        self.assertGreater(labp['lo'], 0)
        lab2 = measurement.reference_label([1, -1, 0, 0, 0, 0, 0, 0], seed=3)
        self.assertEqual(lab2['sign_decision'], 'exclude')
        self.assertEqual(lab2['mean_decision'], 'undetermined')
        lab3 = measurement.reference_label([0] * 8, seed=3)
        self.assertEqual(lab3['sign_decision'], 'exclude')

    def test_build_protocol_isolation_counts_and_public_sanitization(self):
        proto, private = measurement.build_protocol('meas-unit-test')
        self.assertEqual(len(proto['worlds']), 2)
        self.assertEqual(proto['planned_core_calls'], 608)
        for w in proto['worlds']:
            wid = w['world_id']
            self.assertEqual(len(w['candidates']), 8)
            # Public protocol contains no old candidate ids, kind, answers,
            # current versions, or reference labels.
            blob = json.dumps(w, sort_keys=True)
            for bad in ['"kind"', '"answer"', '"current_version"', '"required"',
                        '"old_id"', '"reference_deltas"']:
                self.assertNotIn(bad, blob)
            for c in w['candidates']:
                self.assertEqual(set(c), {'id', 'tie_key', 'history'})
            # Table sizes and task isolation.
            self.assertEqual(w['planned_table_calls'], 192)
            self.assertEqual(w['planned_full_eval_calls'], 96)
            self.assertEqual(w['planned_reference_eval_calls'], 16)
        # Private evaluator holds truth/current versions and old mapping.
        self.assertIn('worlds', private)
        for wid, w in private['worlds'].items():
            self.assertEqual(len(w['candidates']), 8)
            for c in w['candidates'].values():
                self.assertIn('old_id', c)
                self.assertIn('current_version', c)
                self.assertIn('probe_tasks', c)
                self.assertEqual(len(c['probe_tasks']), 4)
                self.assertEqual(len(c['reference_tasks']), 8)
                self.assertEqual(len(c['full_tasks']), 2)
                texts = [t['text'] for split in ('probe_tasks', 'reference_tasks', 'full_tasks')
                         for t in c[split]]
                self.assertEqual(len(texts), len(set(texts)))
        # Public tasks file has no answers.
        public_tasks = measurement.public_tasks(proto, private)
        pblob = json.dumps(public_tasks, sort_keys=True)
        self.assertNotIn('"answer"', pblob)
        self.assertNotIn('current_version', pblob)

    def test_public_artifacts_have_no_raw_answer_or_receipt(self):
        # Sanitizer drops answer and receipt identifiers.
        row = dict(label='l', status='ok', answer='42', receipt='cds_secret',
                   input=10, output=2, request='r', response='s',
                   meta=dict(old_id='E'))
        out = measurement.sanitize_public_row(row)
        self.assertNotIn('answer', out)
        self.assertNotIn('receipt', out)
        self.assertNotIn('cds_', json.dumps(out))
        self.assertNotIn('old_id', json.dumps(out))


class TrajectoryAndCosts(unittest.TestCase):
    def test_zero_budget_all_methods_use_history_only(self):
        ids = ['a', 'b']
        cands = [dict(id=i, tie_key=0.1 if i == 'a' else 0.2,
                      history=dict(neg=0, zero=0, pos=1), revealed=[]) for i in ids]
        for strat in ['prior_only', 'uniform', 'random', 'uncertainty',
                      'fixed_prior_early_stop', 'two_step_voi']:
            st = dict(strategy=strat, world='w', budget_total=0, remaining_budget=0,
                      step=0, candidates=cands, predicted_paired_tokens=1200,
                      seed=1, abstain_band=[0.25, 0.75], tie_rule='tie_key_low')
            if strat == 'fixed_prior_early_stop':
                st['legacy_prior'] = {'a': 'positive', 'b': 'neutral'}
            act = policy.choose_action(st)
            self.assertEqual(act['action'], 'stop')

    def test_two_step_voi_prefers_informative_candidate_and_records_options(self):
        ids = ['tie', 'clear']
        cands = [
            dict(id='tie', tie_key=0.1, history=dict(neg=0, zero=1, pos=0), revealed=[]),
            dict(id='clear', tie_key=0.2, history=dict(neg=0, zero=0, pos=1), revealed=[]),
        ]
        st = dict(strategy='two_step_voi', world='w', budget_total=4,
                  remaining_budget=4, step=0, candidates=cands,
                  predicted_paired_tokens=1200, seed=1,
                  abstain_band=[0.25, 0.75], tie_rule='tie_key_low')
        out = policy.choose_action(st)
        self.assertEqual(out['action'], 'tie')
        self.assertTrue(out['options'])
        for o in out['options']:
            self.assertIn('candidate_id', o)
            self.assertIn('value', o)
            self.assertIn('reason', o)
        self.assertEqual(len({o['candidate_id'] for o in out['options']}), 2)

    def test_paired_world_bootstrap_interval(self):
        res = measurement.paired_world_bootstrap([0.1, 0.3], reps=500, seed=7)
        self.assertAlmostEqual(res['mean'], 0.2)
        self.assertLessEqual(res['lo'], res['hi'])
        self.assertGreaterEqual(res['lo'], 0.1)
        self.assertLessEqual(res['hi'], 0.3)

    def test_savings_identity_and_token_located(self):
        # Two worlds, same method and baseline token sums; savings = baseline - method.
        base = {'w1': 1000, 'w2': 1200}
        meth = {'w1': 700, 'w2': 900}
        out = measurement.savings_interval(base, meth)
        self.assertEqual(out['per_world'], {'w1': 300, 'w2': 300})
        self.assertAlmostEqual(out['mean'], 300.0)
        self.assertEqual(out['unestimable_worlds'], [])


if __name__ == '__main__':
    unittest.main()
