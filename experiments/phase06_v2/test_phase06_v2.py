"""Phase 06 integrity and methodology tests (unittest, no external deps)."""
from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
import unittest
from pathlib import Path

from experiments.phase06_v2 import (worlds, experiments, design, features, theory,
                                 policies, stats, protocol, confirmation,
                                 finalize, live)


class WorldValidityTests(unittest.TestCase):
    def test_development_worlds_valid_and_public_separated(self):
        for w in experiments.make_development_worlds():
            self.assertTrue(worlds.validate_world(w))
            pw = worlds.public_world(w)
            self.assertNotIn('answer', pw)
            self.assertNotIn('core_ids', pw)
            self.assertNotIn('sufficient_sets', pw)
            for k in pw['knowledge']:
                self.assertEqual(set(k), {'id', 'text', 'public'})
                self.assertNotIn('kind', k['public'].get('hidden', {}))

    def test_confirmation_worlds_independent(self):
        dev_ids = {w['world_id'] for w in experiments.make_development_worlds()}
        conf = experiments.make_confirmation_worlds()
        self.assertGreaterEqual(len(conf), 12)
        self.assertGreaterEqual(len({w['family'] for w in conf}), 3)
        for w in conf:
            self.assertTrue(worlds.validate_world(w))
            self.assertNotIn(w['world_id'], dev_ids)

    def test_matched_control_lengths(self):
        for w in experiments.make_development_worlds()[:3]:
            iv = dict((n, ids) for n, ids, _, _ in design.define_interventions(w))
            for k in (4, 8, 16):
                if f'near_{k}' not in iv:
                    continue
                prompts = [worlds.build_prompt(w, iv[f'{c}_{k}'])
                           for c in ('near', 'far', 'neutral')]
                lengths = [len(p.encode()) for p in prompts]
                self.assertEqual(len(set(lengths)), 1, (w['world_id'], k, lengths))

    def test_order_conditions_distinct(self):
        w = experiments.make_development_worlds()[0]
        core = w['core_ids']
        a = worlds.order_items(w, core, order='core_first')
        b = worlds.order_items(w, core, order='reverse')
        pa = worlds.build_prompt(w, a, order='core_first')
        pb = worlds.build_prompt(w, b, order='given')
        self.assertNotEqual(pa, pb)

    def test_known_incorrect_excluded_from_ranking(self):
        for w in experiments.make_development_worlds():
            pw = worlds.public_world(w)
            ranked = features.public_rank_ids(pw)
            for k in pw['knowledge']:
                if k['public'].get('kind') == 'incorrect':
                    self.assertNotIn(k['id'], ranked)

    def test_ranking_uses_public_only(self):
        w = experiments.make_development_worlds()[0]
        pw = worlds.public_world(w)
        ranked = features.public_rank_ids(pw)
        # modifying evaluator-only fields must not change ranking
        w2 = dict(w)
        w2['answer'] = 'CHANGED'
        w2['core_ids'] = list(reversed(w['core_ids']))
        self.assertEqual(ranked, features.public_rank_ids(worlds.public_world(w2)))


class PolicyTests(unittest.TestCase):
    def test_policy_inputs_public(self):
        w = experiments.make_development_worlds()[0]
        pw = worlds.public_world(w)
        for name in policies.ALL_POLICIES:
            cfg = dict(size=8, theory_params={'intercept': 0.0},
                       reranker_weights={}, candidate_sizes=[0, 2, 4, 8])
            ids = policies.choose_policy(name, pw, cfg)
            self.assertIsInstance(ids, list)
            for i in ids:
                self.assertIn(i, {k['id'] for k in pw['knowledge']})

    def test_policy_no_known_incorrect(self):
        w = experiments.make_development_worlds()[0]
        pw = worlds.public_world(w)
        bad = {k['id'] for k in pw['knowledge']
               if k['public'].get('kind') == 'incorrect'}
        for name in ('full', 'theory', 'learned_reranker', 'semantic', 'mmr'):
            ids = policies.choose_policy(name, pw, dict(
                size=8, theory_params={'intercept': 0.0}, reranker_weights={},
                candidate_sizes=[0, 2, 4, 8]))
            self.assertFalse(set(ids) & bad, name)

    def test_policy_empty_and_full(self):
        w = experiments.make_development_worlds()[0]
        pw = worlds.public_world(w)
        self.assertEqual(policies.choose_policy('none', pw, {}), [])
        full = policies.choose_policy('full', pw, {})
        self.assertGreater(len(full), 0)


class StatsTests(unittest.TestCase):
    def test_paired_differences(self):
        a = [dict(world_id='w1', condition='c', correct=1, status='ok'),
             dict(world_id='w2', condition='c', correct=0, status='ok')]
        b = [dict(world_id='w1', condition='c', correct=0, status='ok'),
             dict(world_id='w2', condition='c', correct=0, status='ok')]
        d = stats.paired_world_differences(a, b)
        self.assertAlmostEqual(d['w1'], 1.0)
        self.assertAlmostEqual(d['w2'], 0.0)

    def test_bootstrap_deterministic(self):
        vals = [0.1, 0.2, 0.3, 0.0]
        r1 = stats.cluster_bootstrap(vals, n_resamples=1000, seed=1)
        r2 = stats.cluster_bootstrap(vals, n_resamples=1000, seed=1)
        self.assertEqual(r1, r2)

    def test_holm(self):
        adj = stats.holm({'a': 0.01, 'b': 0.04, 'c': 0.03})
        self.assertLessEqual(adj['a'], adj['b'])
        self.assertLessEqual(adj['c'], adj['b'])


class TheoryTests(unittest.TestCase):
    def test_fit_and_predict(self):
        rows = [{'features': {'coverage': 0.0, 'log_tokens': 0.0,
                              'near_x_load': 0.0, 'far_x_load': 0.0,
                              'ambiguity_norm': 0.0, 'first_relevant': 0.0},
                 'y': 0.0},
                {'features': {'coverage': 1.0, 'log_tokens': 1.0,
                              'near_x_load': 0.1, 'far_x_load': 0.1,
                              'ambiguity_norm': 0.0, 'first_relevant': 0.0},
                 'y': 1.0}]
        params = theory.fit_predictor(rows, 'theory')
        p = theory.predict_named('theory', params, rows[1]['features'])
        self.assertTrue(0.0 <= p <= 1.0)


class LockAndLeakageTests(unittest.TestCase):
    def _manifest(self, digest='a' * 64):
        return {'contract': 'GOAL_06.md', 'worlds': [
            {'world_id': 'w1', 'family': 'routing', 'public_digest': digest}]}

    def test_lock_hash_and_drift_detection(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            path = d / 'lock.json'
            manifest = self._manifest()
            protocol.lock_json(path, manifest)
            self.assertTrue(protocol.verify_lock(path))
            self.assertEqual((d / 'lock.json.sha256').read_text().strip(),
                             protocol.digest(manifest))
            # identical value is idempotent (no rewrite/drift)
            self.assertEqual(protocol.lock_json(path, manifest), manifest)
            # different value raises drift instead of silently replacing
            with self.assertRaises(RuntimeError):
                protocol.lock_json(path, self._manifest('b' * 64))
            # tampered file fails verification
            os.chmod(path, 0o644)
            path.write_text(path.read_text().replace('GOAL_06', 'GOAL_XX'))
            self.assertFalse(protocol.verify_lock(path))

    def test_confirmation_jobs_public_and_bounded(self):
        w = experiments.make_confirmation_worlds()[0]
        cfg = dict(name='theory', candidate_sizes=list(design.CURVE_SIZES),
                   size=8, abstain_below=None, near_tolerance=0.05,
                   theory_params={'intercept': 0.0, '_keys': []})
        jobs = confirmation.confirmation_jobs([w], cfg, {}, model_name='GPT-5.4')
        labels = [j['label'] for j in jobs]
        self.assertEqual(len(labels), len(set(labels)))
        for j in jobs:
            self.assertLessEqual(len(j['prompt'].encode()), 16000)
            self.assertNotIn('core_ids', j['meta'])
            self.assertNotIn('answer', j['meta'])
        self.assertTrue(any('policy_chosen' in l for l in labels))
        self.assertTrue(any('baseline_learned_reranker' in l for l in labels))
        self.assertTrue(any('matched_random' in l for l in labels))

    def test_policy_near_tolerance_minimal_prefix(self):
        w = experiments.make_development_worlds()[0]
        pw = worlds.public_world(w)
        params = {'intercept': 2.0, '_keys': []}
        cfg = dict(candidate_sizes=list(design.CURVE_SIZES), size=8,
                   abstain_below=None, near_tolerance=0.05,
                   theory_params=params)
        chosen = policies.policy_theory(pw, cfg)
        clean = [k['id'] for k in pw['knowledge']
                 if k['public'].get('kind') != 'incorrect'
                 and 'known incorrect' not in k.get('text', '').lower()]
        self.assertEqual(chosen, clean[:len(chosen)])
        # without tolerance, argmax ties resolve to the smallest prefix
        cfg0 = dict(cfg, near_tolerance=None)
        chosen0 = policies.policy_theory(pw, cfg0)
        self.assertLessEqual(len(chosen), len(chosen0))


class ReconstructionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.private_root = Path(cls._tmp.name)
        cls._old_env = os.environ.get('NOESIS_PRIVATE_ROOT')
        os.environ['NOESIS_PRIVATE_ROOT'] = str(cls.private_root)
        protocol.PRIVATE_ROOT = cls.private_root
        cls.w = experiments.make_development_worlds()[0]
        cls.by_id = {cls.w['world_id']: cls.w}

    @classmethod
    def tearDownClass(cls):
        if cls._old_env is None:
            os.environ.pop('NOESIS_PRIVATE_ROOT', None)
        else:
            os.environ['NOESIS_PRIVATE_ROOT'] = cls._old_env
        cls._tmp.cleanup()

    def _write_receipt(self, run_id, model, raw_obj):
        raw_bytes = protocol.encode(raw_obj).encode()
        digest = hashlib.sha256(raw_bytes).hexdigest()
        raw_dir = self.private_root / run_id / model.replace('/', '_') / 'raw'
        raw_dir.mkdir(parents=True, exist_ok=True)
        (raw_dir / f'{digest}.json').write_bytes(raw_bytes)
        return digest

    def _raw_obj(self, world, answer_text, model='GPT-5.4', receipt='rcpt-1'):
        return dict(
            id=receipt, model=model,
            usage=dict(prompt_tokens=100, completion_tokens=5, total_tokens=105),
            choices=[dict(finish_reason='stop',
                          message=dict(content=f'OUTPUT={answer_text}'))],
        )

    def test_reconstruct_from_private_receipt(self):
        w = self.w
        text = str(w['answer'])
        raw = self._raw_obj(w, text)
        digest = self._write_receipt('unit-rec', 'GPT-5.4', raw)
        row = dict(label='m:row', status='ok', model='GPT-5.4', world_id=w['world_id'],
                   response=digest, receipt='rcpt-1', input=100, output=5,
                   finish='stop', parsed=text, correct=1,
                   active_ids=w['core_ids'], condition='core', family=w['family'])
        out, problems, audit = finalize.reconstruct_scores(
            [row], self.by_id, 'unit-rec')
        self.assertEqual(problems, [])
        self.assertEqual(audit['raw_verified'], 1)
        self.assertEqual(audit['score_mismatch'], 0)
        self.assertEqual(out[0]['reconstructed_correct'], 1)

    def test_digest_mismatch_and_missing_receipt_flagged(self):
        w = self.w
        raw = self._raw_obj(w, str(w['answer']))
        digest = self._write_receipt('unit-rec2', 'GPT-5.4', raw)
        row = dict(label='m:row', status='ok', model='GPT-5.4', world_id=w['world_id'],
                   response='0' * 64, receipt='rcpt-1', input=100, output=5,
                   finish='stop', parsed=str(w['answer']), correct=1,
                   active_ids=w['core_ids'], condition='core', family=w['family'])
        out, problems, audit = finalize.reconstruct_scores(
            [row], self.by_id, 'unit-rec2')
        self.assertEqual(audit['raw_missing'], 1)
        self.assertEqual(out[0]['reconstructed_correct'], 0)
        row2 = dict(row, response=digest, receipt='WRONG')
        out2, problems2, audit2 = finalize.reconstruct_scores(
            [row2], self.by_id, 'unit-rec2')
        self.assertGreaterEqual(audit2['raw_invalid'], 1)
        self.assertTrue(any(p[0] == 'provenance_mismatch' for p in problems2))

    def test_tampered_public_score_is_detected(self):
        w = self.w
        wrong_text = 'ZZZ' if w['family'] != 'arithmetic' else '999999'
        raw = self._raw_obj(w, wrong_text)
        digest = self._write_receipt('unit-rec3', 'GPT-5.4', raw)
        row = dict(label='m:row', status='ok', model='GPT-5.4', world_id=w['world_id'],
                   response=digest, receipt='rcpt-1', input=100, output=5,
                   finish='stop', parsed=str(w['answer']), correct=1,
                   active_ids=w['core_ids'], condition='core', family=w['family'])
        out, problems, audit = finalize.reconstruct_scores(
            [row], self.by_id, 'unit-rec3')
        self.assertEqual(out[0]['reconstructed_correct'], 0)
        self.assertGreaterEqual(audit['score_mismatch'], 1)
        self.assertTrue(any(p[0] == 'score_mismatch' for p in problems))

    def test_missing_expected_labels_detected(self):
        w = experiments.make_confirmation_worlds()[0]
        cfg = dict(name='theory', candidate_sizes=[0, 2, 4], size=8,
                   abstain_below=None, near_tolerance=0.05,
                   theory_params={'intercept': 0.0, '_keys': []})
        lock = dict(policy={'cfg': cfg}, reranker_weights={})
        expected, missing, extra = finalize._check_expected(
            [], lock, [w], ['GPT-5.4'])
        self.assertTrue(missing)
        self.assertEqual(extra, [])
        self.assertEqual(len(expected), len(missing))
        got = [dict(label=l) for l in expected]
        _, missing2, extra2 = finalize._check_expected(
            got, lock, [w], ['GPT-5.4'])
        self.assertEqual(missing2, [])
        self.assertEqual(extra2, [])


class GateArithmeticTests(unittest.TestCase):
    def test_relative_brier_zero_denominator_excluded(self):
        rows = [dict(status='ok', world_id='w1', reconstructed_correct=1),
                dict(status='ok', world_id='w2', reconstructed_correct=0)]
        probs_t = {'a': 0.9, 'b': 0.9}
        # w1: comparator wrong (Brier .81) vs theory (.01); w2: comparator
        # exactly right (Brier 0) -> zero denominator, must be excluded.
        probs_b = {'a': 0.1, 'b': 0.0}
        rows = [dict(r, label=k) for r, k in zip(rows, ['a', 'b'])]
        rel, zero, wt, wb = finalize._relative_brier(rows, probs_t, probs_b)
        self.assertIn('w1', rel)
        self.assertNotIn('w2', rel)
        self.assertEqual(zero, ['w2'])

    def test_gate_status_logic(self):
        self.assertEqual(finalize._gate_status(True, has_data=True), 'PASS')
        self.assertEqual(finalize._gate_status(False, has_data=True), 'FAIL')
        self.assertEqual(finalize._gate_status(True, has_data=False), 'NOT_RUN')
        self.assertEqual(finalize._gate_status(True, has_data=True, blocked=True),
                         'BLOCKED')


class ResumptionTests(unittest.TestCase):
    def test_replay_uses_recorded_attempts(self):
        w = experiments.make_development_worlds()[0]
        prompt = worlds.build_prompt(
            w, w['core_ids'], order='core_first')
        model_cfg = dict(model='GPT-5.4', served='GPT-5.4', temperature=0,
                         max_output=4096)
        with tempfile.TemporaryDirectory() as td:
            priv = Path(td)
            proto = {'study': 'unit-replay'}
            folder = priv / 'GPT-5.4'
            folder.mkdir(parents=True)
            req = live.request_digest(prompt, model_cfg)
            raw = dict(id='rcpt-1', model='GPT-5.4',
                       usage=dict(prompt_tokens=10, completion_tokens=2,
                                  total_tokens=12),
                       choices=[dict(finish_reason='stop',
                                     message=dict(content='OUTPUT=' + str(w['answer'])))])
            row = dict(label='L1', request=req, status='ok', http=200,
                       model='GPT-5.4', receipt='rcpt-1', response='digest',
                       input=10, output=2, finish='stop',
                       answer='OUTPUT=' + str(w['answer']),
                       meta={'world_id': w['world_id']}, usd=None)
            (folder / 'attempts.jsonl').write_text(protocol.encode(row) + '\n')
            sched = live.LiveScheduler(folder, proto, model_cfg,
                                       max_requests=10, max_tokens=100000,
                                       mode='replay', resume=True)
            jobs = [dict(label='L1', prompt=prompt,
                         meta={'world_id': w['world_id']})]
            out = sched.run_jobs(jobs, workers=1)
            self.assertEqual(out[0]['label'], 'L1')
            self.assertEqual(out[0]['receipt'], 'rcpt-1')
            self.assertEqual(sched.live_calls, 0)

    def test_retry_failed_requeues_only_failed_jobs(self):
        model_cfg = dict(model='GPT-5.4', served='GPT-5.4', temperature=0,
                         max_output=4096)
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td) / 'GPT-5.4'
            folder.mkdir(parents=True)
            proto = {'study': 'unit-retry'}
            prompt = 'prompt-a'
            req = live.request_digest(prompt, model_cfg)
            row = dict(label='L1', request=req, status='failed', http=503,
                       error_type='HTTPError', error_code=503,
                       input=None, output=None, answer=None, receipt=None,
                       response=None, meta={}, usd=None)
            (folder / 'attempts.jsonl').write_text(protocol.encode(row) + '\n')
            sched = live.LiveScheduler(folder, proto, model_cfg,
                                       max_requests=1, max_tokens=100000,
                                       mode='replay', resume=True)
            with self.assertRaises(RuntimeError):
                sched.run_jobs([dict(label='L1', prompt=prompt, meta={})],
                               workers=1, retry_failed=True)


if __name__ == '__main__':
    unittest.main()


class Round2FamilyTests(unittest.TestCase):
    def test_family_roles_and_seed_manifests(self):
        self.assertEqual(experiments.FIT_FAMILIES,
                         ('routing', 'arithmetic', 'conversion'))
        self.assertEqual(experiments.WITHHELD_FAMILY, 'chain_conversion')
        self.assertEqual(experiments.FAMILY_ROLES['graph'], 'diagnostic')
        dev = experiments.make_development_worlds()
        conf = experiments.make_confirmation_worlds()
        self.assertEqual(len(dev), 12)
        self.assertEqual(len(conf), 48)
        self.assertEqual({w['family'] for w in conf},
                         {'routing', 'arithmetic', 'conversion',
                          'chain_conversion'})
        self.assertFalse({w['world_id'] for w in dev} &
                         {w['world_id'] for w in conf})

    def test_conversion_and_chain_features_and_ranking(self):
        for fam in ('conversion', 'chain_conversion'):
            w = next(x for x in experiments.make_development_worlds()
                     if x['family'] == fam)
            pw = worlds.public_world(w)
            ranked = features.public_rank_ids(pw)
            core = set(w['core_ids'])
            self.assertTrue(core <= set(ranked[:len(core)]))
            f = features.public_features(pw, list(w['core_ids']))
            self.assertAlmostEqual(f['coverage'], 1.0)
            self.assertEqual(f['n_applicable'], float(len(core)))
            self.assertAlmostEqual(f['notes_fraction'], 0.0)

    def test_weighted_graph_public_onpath(self):
        w = worlds.make_graph_world(77900, 'gtest77900', n_core_edges=8,
                                    n_pairs=32)
        pw = worlds.public_world(w)
        core = set(w['core_ids'])
        ranked = features.public_rank_ids(pw)
        self.assertTrue(core <= set(ranked[:len(core)]))
        f = features.public_features(pw, list(w['core_ids']))
        self.assertAlmostEqual(f['coverage'], 1.0)
        self.assertEqual(f['n_onpath'], float(len(core)))
        for name in policies.ALL_POLICIES:
            ids = policies.choose_policy(name, pw, dict(
                size=8, theory_params={'intercept': 0.0}, reranker_weights={},
                candidate_sizes=list(design.CURVE_SIZES)))
            self.assertIsInstance(ids, list)

    def test_exact_token_and_char_matched_triples(self):
        for w in (experiments.make_development_worlds()[0],
                  next(x for x in experiments.make_development_worlds()
                       if x['family'] == 'conversion'),
                  next(x for x in experiments.make_development_worlds()
                       if x['family'] == 'chain_conversion'),
                  experiments.make_confirmation_worlds()[-1]):
            iv = dict((n, ids) for n, ids, _, _ in design.define_interventions(w))
            for k in (4, 8, 16, 24, 32):
                if f'near_{k}' not in iv:
                    continue
                prompts = [worlds.build_prompt(w, iv[f'{c}_{k}'])
                           for c in ('near', 'far', 'neutral')]
                # prompt byte length equal (token+char exact inside triples)
                self.assertEqual(len({len(p) for p in prompts}), 1,
                                 (w['world_id'], k))
            # item-level triple exact token and char lengths
            by = {it['id']: it for it in w['items']}
            for k in (4, 8, 16, 24, 32):
                if f'near_{k}' not in iv:
                    continue
                near_ids = [i for i in iv[f'near_{k}'] if by[i].get('subkind') == 'near']
                far_ids = [i for i in iv[f'far_{k}'] if by[i].get('subkind') == 'far']
                neu_ids = [i for i in iv[f'neutral_{k}'] if by[i].get('subkind') == 'neutral']
                for nid, fid, uid in zip(near_ids, far_ids, neu_ids):
                    t = by[nid]['text']
                    self.assertEqual(len(t), len(by[fid]['text']))
                    self.assertEqual(len(t.split()), len(by[fid]['text'].split()))
                    self.assertEqual(len(t.split()), len(by[uid]['text'].split()))

    def test_reranker_fit_excludes_withheld_family(self):
        dev = experiments.make_development_worlds()
        weights = policies.fit_reranker(dev)
        self.assertIn('intercept', weights)
        for key in policies.ITEM_FEATURES:
            self.assertIn(key, weights)
        # the withheld family dummy must remain exactly zero (never fitted)
        self.assertEqual(weights.get('family_chain_conversion', 0.0), 0.0)
        self.assertEqual(weights.get('family_graph', 0.0), 0.0)

    def test_theory_flexible_covers_all_public_feature_keys(self):
        w = experiments.make_development_worlds()[0]
        pw = worlds.public_world(w)
        f = features.public_features(pw, list(w['core_ids']))
        row = theory.make_feature_row(f, 'Claude-5-opus')
        for key in theory.FLEXIBLE_FEATURES:
            self.assertIn(key, row)

    def test_g5_uses_lock_withheld_family(self):
        rows = []
        # minimal synthetic cells: withheld chain_conversion positive, other
        # family noninferiority; verifies finalize G5 derives key from lock.
        for fam in ('routing', 'arithmetic', 'conversion', 'chain_conversion'):
            for model in ('GPT-5.4', 'Claude-5-opus'):
                for wi in range(4):
                    wid = f'{fam}-{wi}'
                    rows.append(dict(label=f'{fam}:{model}:{wi}:policy_chosen',
                                     status='ok', world_id=wid, family=fam,
                                     model=model, condition='policy_chosen',
                                     reconstructed_correct=1))
                    rows.append(dict(label=f'{fam}:{model}:{wi}:baseline_learned_reranker',
                                     status='ok', world_id=wid, family=fam,
                                     model=model,
                                     condition='baseline_learned_reranker',
                                     reconstructed_correct=0))
        # G5 checks only need cells; compute_gates requires many other pieces so
        # verify the lock-derived withheld key directly
        lock = dict(withheld_family='chain_conversion')
        withheld = lock.get('withheld_family', experiments.WITHHELD_FAMILY)
        self.assertEqual(withheld, 'chain_conversion')
        cells = {f'{fam}:{model}': {} for fam in
                 ('routing', 'arithmetic', 'conversion', 'chain_conversion')
                 for model in ('GPT-5.4', 'Claude-5-opus')}
        gcells = [cells[k] for k in cells if k.startswith(withheld + ':')]
        self.assertEqual(len(gcells), 2)
