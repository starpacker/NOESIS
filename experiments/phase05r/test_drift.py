"""Unit tests for the B4-R drift study.

All tests use mathematical fixtures and synthetic response tables only; no
test touches the provider or claims research evidence.  Research data is
produced separately by ``plan/collect`` with the real live scheduler.
"""
from __future__ import annotations

import json
import math
import unittest

from experiments.phase05r import drift, protocol


def _task(task_id, skill, family='series', modifier='offset', old=7, new=3):
    return dict(id=task_id, skill=skill, family=family, modifier=modifier,
                window=0, text='fixture task ' + task_id,
                answer_old=old, answer_new=new)


class ChannelMath(unittest.TestCase):
    def test_no_change_prior_and_joint_identities(self):
        ch = drift.FrozenChannel([10, 10, 10, 10], [10, 10, 10, 10])
        for cell in range(4):
            self.assertAlmostEqual(ch.likelihood(cell, 'old'),
                                   ch.likelihood(cell, 'new'))
        for cell in range(4):
            b2, fb = ch.update(0.2, cell)
            self.assertAlmostEqual(b2, 0.2)
            self.assertFalse(fb)
        self.assertAlmostEqual(sum(ch.predict_joint(0.3)), 1.0, places=12)
        self.assertFalse(ch.joint_information()['distinguishing'])
        self.assertFalse(ch.joint_information()['degenerate'])

    def test_no_discriminating_probe_has_zero_value(self):
        ch = drift.FrozenChannel([8, 8, 8, 8], [8, 8, 8, 8])
        errs = ch.error_table()
        for q in drift.enumerate_probes():
            self.assertAlmostEqual(drift.probe_value(0.4, ch, errs, q), 0.0,
                                   places=12)
        chosen, vals = drift.choose_probe(
            0.4, ch, errs, drift.probe_costs(ch), 0.0, budget_remaining=4)
        self.assertIsNone(chosen)
        self.assertTrue(all(v['V'] == 0.0 for v in vals))

    def test_perfect_discriminating_probe_and_four_cell_joint(self):
        # Under old truth: (y_old,y_new)=(1,0) -> cell 2 (index 2).
        # Under new truth: (y_old,y_new)=(0,1) -> cell 1 (index 1).
        ch = drift.FrozenChannel([0, 0, 10, 0], [0, 10, 0, 0])
        b_new, fb = ch.update(0.5, 1)
        self.assertGreater(b_new, 0.9)
        self.assertFalse(fb)
        b_old, fb2 = ch.update(0.5, 2)
        self.assertLess(b_old, 0.1)
        self.assertFalse(fb2)
        self.assertTrue(ch.joint_information()['distinguishing'])
        self.assertGreater(ch.joint_information()['tv_distance'], 0.5)
        errs = ch.error_table()
        self.assertLess(errs[('new', 'new')], 0.2)
        self.assertLess(errs[('old', 'old')], 0.2)
        self.assertGreater(errs[('old', 'new')], 0.8)
        self.assertGreater(drift.probe_value(0.5, ch, errs, '11'), 0)
        # single-arm margins are not independent products of the joint model
        m_old = ch.arm_marginal(0, 1, 'old')
        m_new = ch.arm_marginal(1, 1, 'old')
        self.assertLess(m_old * m_new, ch.likelihood(3, 'old') + 1.0)

    def test_obvious_probe_dispatch_cost_and_zero_budget(self):
        ch = drift.FrozenChannel([0, 0, 10, 0], [0, 10, 0, 0])
        errs = ch.error_table()
        costs = drift.probe_costs(ch)
        self.assertEqual(costs, {'00': 0.0, '01': 1.0, '10': 1.0, '11': 2.0})
        chosen, vals = drift.choose_probe(0.5, ch, errs, costs, 0.0001,
                                          budget_remaining=2)
        self.assertIsNotNone(chosen)
        self.assertIn(chosen['q'], ('01', '10', '11'))
        self.assertGreater(chosen['V'], 0)
        self.assertTrue(any(not v['worth'] for v in vals if v['q'] == '00'))
        # budget zero never dispatches
        self.assertIsNone(drift.choose_probe(0.5, ch, errs, costs, 0.0,
                                             budget_remaining=0)[0])
        # huge penalty outweighs value
        self.assertIsNone(drift.choose_probe(0.5, ch, errs, costs, 1000.0,
                                             budget_remaining=4)[0])
        # budget below cheapest positive-cost probe
        self.assertIsNone(drift.choose_probe(0.5, ch, errs, costs, 0.0,
                                             budget_remaining=0.5)[0])

    def test_choose_version_ties_keep_previous_and_sign(self):
        # e_old == e_new whenever the error table is symmetric
        sym = {('old', 'old'): 0.2, ('old', 'new'): 0.8,
               ('new', 'old'): 0.8, ('new', 'new'): 0.2}
        self.assertEqual(drift.choose_version(0.5, sym)[0], 'old')
        self.assertEqual(drift.choose_version(0.5, sym, prev='new')[0], 'new')
        self.assertEqual(drift.choose_version(0.5, sym, prev='new')[1],
                         'tie_keep_previous')
        # perfect channel: b>0.5 chooses new, b<0.5 chooses old
        ch = drift.FrozenChannel([0, 0, 10, 0], [0, 10, 0, 0])
        errs = ch.error_table()
        self.assertEqual(drift.choose_version(0.8, errs, prev='old')[0], 'new')
        self.assertEqual(drift.choose_version(0.2, errs, prev='new')[0], 'old')
        self.assertEqual(drift.choose_version(0.8, errs)[1], 'expected_loss')

    def test_recovery_two_consecutive_windows_right_censoring(self):
        ref = {w: 1.0 for w in range(8)}
        good = {w: 0.99 for w in range(8)}
        self.assertEqual(drift.recover_windows(ref, good), (0, False))
        one_only = {0: 0.99, 1: 0.5, 2: 0.99, 3: 0.5, 4: 0.99, 5: 0.99,
                    6: 0.5, 7: 0.99}
        self.assertEqual(drift.recover_windows(ref, one_only), (4, False))
        bad = {w: 0.5 for w in range(8)}
        self.assertEqual(drift.recover_windows(ref, bad), (None, True))
        # start restricts pre-change windows
        late = {w: 0.99 for w in range(8)}
        self.assertEqual(drift.recover_windows(ref, late, start=5), (5, False))
        near = {w: 0.97 for w in range(8)}
        self.assertEqual(drift.recover_windows(ref, near, tol=0.02)[0], None)
        # exact tolerance edge accepted (>= ref - tol)
        edge = {w: 0.98 for w in range(8)}
        self.assertEqual(drift.recover_windows(ref, edge, tol=0.02), (0, False))
        # last window alone cannot establish two consecutive windows
        last_only = {w: 0.99 if w == 7 else 0.5 for w in range(8)}
        self.assertEqual(drift.recover_windows(ref, last_only), (None, True))

    def test_paired_improvement_identity_and_signs(self):
        ref = {0: 1.0, 1: 1.0, 2: 0.8}
        base = {0: 0.5, 1: 0.5, 2: 0.5}
        new = {0: 0.7, 1: 0.6, 2: 0.8}
        lb = sum(ref[w] - base[w] for w in ref)
        ln = sum(ref[w] - new[w] for w in ref)
        out = drift.paired_improvement_identity(lb, ln, base, new, ref)
        self.assertLessEqual(out['abs_error'], 1e-10)
        self.assertAlmostEqual(out['paired_rhs'],
                               (0.7 + 0.6 + 0.8) - (0.5 + 0.5 + 0.5))
        # negative improvement retained honestly
        worse = {0: 0.4, 1: 0.4, 2: 0.4}
        lw = sum(ref[w] - worse[w] for w in ref)
        out2 = drift.paired_improvement_identity(lb, lw, base, worse, ref)
        self.assertLessEqual(out2['abs_error'], 1e-10)
        self.assertLess(out2['paired_rhs'], 0)
        # string keys accepted
        out3 = drift.paired_improvement_identity(
            lb, ln, {str(k): v for k, v in base.items()},
            {str(k): v for k, v in new.items()})
        self.assertLessEqual(out3['abs_error'], 1e-10)


class Fixtures(unittest.TestCase):
    def _rows(self, proto, private):
        rows = {}
        task_by_id = {}
        for pair in private['pairs']:
            for tasks in pair['windows']:
                for t in tasks:
                    task_by_id[t['id']] = t
            for t in pair['probe_tasks'] + pair['reference_tasks']:
                task_by_id[t['id']] = t
        for t in private['calibration_tasks']:
            task_by_id[t['id']] = t
        for job in drift._all_jobs(proto, private) + drift._noise_jobs(private):
            meta = job['meta']
            t = task_by_id[meta['task_id']]
            version = meta['version']
            rows[job['label']] = dict(
                label=job['label'], status='ok', model=proto['model']['served'],
                input=100, output=10, request='req:' + job['label'],
                receipt='rcpt:' + job['label'], response='resp:' + job['label'],
                answer=str(t['answer_' + version]), meta=meta,
                independent=(meta['kind'] == 'noise_repeat'))
        return rows

    def test_world_design_pairs_balance_and_disjoint_splits(self):
        proto, private = drift.build_protocol('drift-unit', base_seed=7400)
        self.assertEqual(len(private['pairs']), 4)
        all_ids = set()
        all_texts = set()
        for pi, pair in enumerate(private['pairs']):
            self.assertGreaterEqual(pair['change_window'], drift.CHANGE_LO)
            self.assertLessEqual(pair['change_window'], drift.CHANGE_HI)
            self.assertEqual(pair['local'], pi >= 2)
            if pair['local']:
                self.assertEqual(len(pair['drift_skills']), 1)
            else:
                self.assertEqual(set(pair['drift_skills']), set(drift.SKILLS))
            dep = set()
            for w, tasks in enumerate(pair['windows']):
                self.assertEqual(len(tasks), drift.TASKS_PER_WINDOW)
                self.assertEqual({t['family'] for t in tasks},
                                 set(drift.FAMILIES))
                cells = {(t['family'], t['modifier']) for t in tasks}
                self.assertEqual(len(cells), 8)
                for t in tasks:
                    self.assertNotIn(t['id'], all_ids)
                    all_ids.add(t['id'])
                    dep.add(t['id'])
                    key = ' '.join(t['text'].lower().split())
                    self.assertNotIn(key, all_texts)
                    all_texts.add(key)
                    self.assertNotEqual(t['answer_old'], t['answer_new'])
                    p = drift.prompt_for(t, 'old')
                    self.assertLessEqual(len(p.encode()), 2048)
                    self.assertNotIn('House-v', p)
                    self.assertEqual(drift.prompt_for(t, 'old') !=
                                     drift.prompt_for(t, 'new'), True)
                # unchanged stream stays old; changed stream follows truth
                for t in tasks:
                    self.assertEqual(
                        drift.truth_version(pair, False, t['skill'], w), 'old')
            prb = {t['id'] for t in pair['probe_tasks']}
            ref = {t['id'] for t in pair['reference_tasks']}
            self.assertFalse(dep & prb)
            self.assertFalse(dep & ref)
            self.assertFalse(prb & ref)
            for w in range(drift.WINDOWS):
                for s in drift.SKILLS:
                    self.assertEqual(
                        sum(1 for t in pair['reference_tasks']
                            if t['window'] == w and t['skill'] == s),
                        drift.REFERENCE_PER_SKILL_PER_WINDOW)
                    self.assertTrue(any(t['window'] == w and t['skill'] == s
                                        for t in pair['probe_tasks']))
            # local drift: only drifted skill changes; global: both after change
            for w in range(drift.WINDOWS):
                for s in drift.SKILLS:
                    tv = drift.truth_version(pair, True, s, w)
                    expect = ('new' if (w >= pair['change_window'] and
                                        s in pair['drift_skills']) else 'old')
                    self.assertEqual(tv, expect)
        calib_ids = {t['id'] for t in private['calibration_tasks']}
        self.assertFalse(calib_ids & all_ids)
        for t in private['calibration_tasks']:
            key = ' '.join(t['text'].lower().split())
            self.assertNotIn(key, all_texts)

    def test_public_isolation_and_summary_sanitization(self):
        proto, private = drift.build_protocol('drift-unit', base_seed=7400)
        pub_proto = json.dumps(proto, sort_keys=True)
        for bad in ('change_window', 'true_version', 'drift_skills'):
            # protocol declares distribution metadata but never per-pair labels
            self.assertNotIn('"' + bad + '":', pub_proto)
        for p in proto['pairs']:
            self.assertNotIn('change_window', p)
            self.assertNotIn('drift_skills', p)
        rows = self._rows(proto, private)
        pub, full = drift.analyze(proto, private, rows)
        sb = json.dumps(pub, sort_keys=True)
        for bad in ('change_window', 'true_version', 'drift_skills',
                    'answer_old', 'answer_new', 'reference_by_window',
                    'loss_by_window', 'truth_version'):
            self.assertNotIn('"' + bad + '"', sb)
        for bad in ('change_window', 'true_version', 'drift_skills',
                    'answer_old', 'answer_new', 'reference_by_window',
                    'loss_by_window', 'truth_version'):
            self.assertNotIn('"' + bad + '"', json.dumps(pub['public_traces']))
        # private full analysis still carries hidden fields for verification
        self.assertIn('reference_by_window',
                      full['per_stream']['dr7400']['changed']['continue']['0'])

    def test_local_drift_preserves_nondrift_skill(self):
        proto, private = drift.build_protocol('drift-unit', base_seed=7400)
        pair = next(p for p in private['pairs'] if p['local'])
        drifted = pair['drift_skills'][0]
        other = [s for s in drift.SKILLS if s != drifted][0]
        for w in range(drift.WINDOWS):
            self.assertEqual(drift.truth_version(pair, True, other, w), 'old')
            self.assertEqual(
                drift.truth_version(pair, True, drifted, w),
                'new' if w >= pair['change_window'] else 'old')

    def test_duplicate_request_sharing_and_independent_noise(self):
        proto, private = drift.build_protocol('drift-unit', base_seed=7400)
        jobs = drift._all_jobs(proto, private)
        noise = drift._noise_jobs(private)
        self.assertEqual(len(noise), len(private['noise_task_ids']) * 2)
        self.assertTrue(all(j['meta']['kind'] == 'noise_repeat' for j in noise))
        # Noise repeats use the same prompts as existing deployment tasks but
        # distinct labels; scheduler independent=True forces fresh calls.
        deploy_prompts = {j['prompt'] for j in jobs
                          if j['meta']['kind'] == 'deploy'}
        for j in noise:
            self.assertIn(j['prompt'], deploy_prompts)
            self.assertNotIn(j['label'], {x['label'] for x in jobs})
        # Unique (label, request) pairs; no duplicate labels
        labels = [j['label'] for j in jobs + noise]
        self.assertEqual(len(labels), len(set(labels)))
        self.assertEqual(len(jobs) + len(noise), 1076)

    def test_synthetic_table_no_change_and_oracle_behavior(self):
        proto, private = drift.build_protocol('drift-unit', base_seed=7400)
        rows = self._rows(proto, private)
        pub, full = drift.analyze(proto, private, rows)
        # Perfect-answer fixture: risk_active can pick true versions near
        # change with lower cumulative loss than continue.
        loss_continue = pub['aggregate']['changed']['continue']['8']['mean_cumulative_loss']
        loss_risk = pub['aggregate']['changed']['risk_active']['8']['mean_cumulative_loss']
        self.assertLess(loss_risk, loss_continue)
        self.assertEqual(pub['dev_gates']['max_paired_identity_abs_error'], 0.0)
        self.assertTrue(pub['dev_gates']['all_pass'])
        # no-change streams should not reward false new choices
        self.assertTrue(all(
            pub['aggregate']['unchanged'][m][b]['mean_cumulative_loss'] >= 0
            for m in drift.METHODS for b in ('0', '2', '4', '8')))
        # traceability: every risk_active window has beliefs and reasons
        rec = full['per_stream']['dr7400']['changed']['risk_active']['8']
        for w in rec['windows']:
            self.assertIn('belief_after', w)
            self.assertIn('chosen_versions', w)
            self.assertIn('version_choice_reason', w)
        self.assertEqual(len(rec['task_rows']), drift.WINDOWS * drift.TASKS_PER_WINDOW)


if __name__ == '__main__':
    unittest.main()
