"""Build the preregistered Phase 06 confirmation lock from development evidence.

Only development rows/worlds are read.  No confirmation inference is run here.
The lock freezes theory parameters, comparator parameters, policy configuration,
thresholds, primary estimands, multiplicity, bootstrap procedure, power analysis,
and world digests.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from experiments.phase06_v2 import (protocol, experiments, worlds, features,
                                 design, theory, policies, stats, analysis,
                                 confirmation)


def dev_power_analysis(observations, models, n_worlds_plan):
    """Estimate power from development world-level paired differences.

    Uses development worlds only; confirmation is never consulted.  Effects
    are pooled across models per world (the confirmation analysis is also
    world-level paired, with model identity as a feature and both models run
    on each world).
    """
    fit = [o for o in observations if o['family'] in analysis.FIT_FAMILIES]
    # world-level condition means pooled over models/orders
    by = {}
    for o in fit:
        by.setdefault(o['world_id'], {}).setdefault(o['condition'], []).append(o['y'])
    cond_mean = {w: {c: sum(v) / len(v) for c, v in conds.items()}
                 for w, conds in by.items()}
    causal = [c['far_16'] - c['neutral_16']
              for c in cond_mean.values()
              if 'far_16' in c and 'neutral_16' in c]
    near_far = [c['near_16'] - c['far_16']
                for c in cond_mean.values()
                if 'near_16' in c and 'far_16' in c]
    # G2 relative Brier theory vs strongest eligible development comparator
    dev_report = analysis.evaluate_predictors(observations, models)
    eligible = ['constant', 'additive', 'length_count', 'saturation', 'flexible']
    strongest = min(
        eligible,
        key=lambda p: dev_report[p]['fit_families']['brier']
        if not math.isnan(dev_report[p]['fit_families']['brier']) else 9e9)
    rel_diffs = analysis.paired_brier_difference(
        observations, models, 'theory', strongest,
        subset_filter=lambda o: o['family'] in analysis.FIT_FAMILIES)
    # G4 policy vs fixed-size-8 baseline on development semantic curves
    size_acc = {}
    for k in design.CURVE_SIZES:
        vals = [o['y'] for o in fit if o['condition'] == f'act_{k}']
        if vals:
            size_acc[k] = sum(vals) / len(vals)
    best_k = max(size_acc, key=size_acc.get) if size_acc else 8
    pol = [c[f'act_{best_k}'] - c['act_8']
           for c in cond_mean.values()
           if f'act_{best_k}' in c and 'act_8' in c]
    def summarize(vals):
        if not vals:
            return dict(n=0, mean=None, sd=None, power=None)
        m = sum(vals) / len(vals)
        var = sum((v - m) ** 2 for v in vals) / max(1, len(vals) - 1)
        sd = math.sqrt(var)
        power = stats.power_two_sided(m, sd, max(1, n_worlds_plan))
        return dict(n=len(vals), mean=m, sd=sd, power=power)
    return dict(
        causal_far16_minus_neutral16=summarize(causal),
        mechanism_near16_minus_far16=summarize(near_far),
        g2_relative_brier_vs_strongest=summarize(list(rel_diffs.values())),
        g2_strongest_development_comparator=strongest,
        policy_best_size_vs_8=summarize(pol),
        dev_size_accuracy={str(k): v for k, v in sorted(size_acc.items())},
        n_worlds_plan=n_worlds_plan,
        note='development-only power approximation; confirmation worlds '
             'independent. Policy contrast is diagnostic activation-curve '
             'potential, not the confirmation policy observation.',
    )


def build_lock(dev_run_id, conf_run_id, thresholds=None):
    pub = protocol.public_run_dir(dev_run_id)
    rows = protocol.read_json(pub / 'rows.json')
    obs = analysis.prepare_dev_observations(rows)
    models = analysis.fit_all(obs)
    theory_params = models['theory']
    dev_worlds = experiments.make_development_worlds()
    reranker = policies.fit_reranker(dev_worlds)
    power = dev_power_analysis(obs, models, n_worlds_plan=48)
    thresholds = thresholds or dict(
        g1_meaningful_effect=0.05,
        g2_relative_brier_improvement=0.10,
        g3_meaningful_effect=0.02,
        g4_exact_success_pp=0.03,
        g5_noninferiority_pp=0.02,
        g6_regret_pp=0.02,
    )
    calibration = analysis.policy_calibration(obs, models)
    chosen_tolerance = calibration['chosen'].get('near_tolerance')
    if chosen_tolerance is None:
        chosen_tolerance = 0.05
    policy_cfg = dict(
        name='theory',
        candidate_sizes=list(design.CURVE_SIZES),
        size=8,
        abstain_below=None,
        near_tolerance=chosen_tolerance,
        max_prompt_bytes=confirmation.MAX_PROMPT_BYTES,
    )
    manifest = confirmation.build_lock(
        dev_run_id=dev_run_id,
        policy_cfg=policy_cfg,
        theory_params=theory_params,
        predictor_params={k: v for k, v in models.items()},
        thresholds=thresholds,
        candidate_sizes=list(design.CURVE_SIZES),
        abstain_below=None,
        n_worlds_plan=48,
        power_report=power,
    )
    manifest['reranker_weights'] = reranker
    manifest['policy']['cfg']['theory_params'] = theory_params
    manifest['policy']['cfg']['near_tolerance'] = chosen_tolerance
    manifest['confirmation_run_id'] = conf_run_id
    # Freeze the strongest eligible comparator before confirmation using only
    # fit-family development data (withheld family diagnostic is never used for
    # selection).  This prevents post-hoc winner selection.
    dev_report = analysis.evaluate_predictors(obs, models)
    eligible = ['constant', 'additive', 'length_count', 'saturation', 'flexible']
    strongest_dev = min(
        eligible,
        key=lambda p: dev_report[p]['fit_families']['brier']
        if not math.isnan(dev_report[p]['fit_families']['brier']) else 9e9)
    manifest['g2_strongest_comparator'] = strongest_dev
    manifest['g2_development_brier'] = {
        p: dev_report[p]['fit_families']['brier'] for p in eligible + ['theory']}
    manifest['g2_development_brier_withheld'] = {
        p: dev_report[p]['withheld_family']['brier'] for p in eligible + ['theory']}
    manifest['g6_curve_comparators'] = ['saturation', 'length_count']
    # Freeze the strongest eligible baseline before confirmation.  No baseline
    # outcomes exist in development data (development evaluated interventions
    # and activation curves only), so the learned reranker -- the strongest
    # baseline by construction and calibration information -- is declared the
    # primary comparator a priori.  All other frozen baselines are still
    # reported with Holm adjustment; no confirmation-based winner selection.
    manifest['g4_strongest_baseline'] = 'learned_reranker'
    manifest['g4_baseline_conditions'] = [
        'baseline_none', 'baseline_full', 'baseline_full_raw',
        'baseline_random', 'baseline_first_k', 'baseline_semantic',
        'baseline_mmr', 'baseline_learned_reranker',
    ]
    # Theory-predicted G1/G3 contrasts on development worlds (labels not used),
    # recorded so confirmation tests a genuine out-of-sample prediction.
    dev_worlds_list = experiments.make_development_worlds()
    pred_nf, pred_fn = [], []
    for w in dev_worlds_list:
        pw = worlds.public_world(w)
        iv = {n: ids for n, ids, _, _ in design.define_interventions(w)}
        for model_name in ('GPT-5.4', 'Claude-5-opus'):
            def _p(cond):
                return theory.predict_named(
                    'theory', theory_params,
                    features.public_features(pw, iv[cond]), model_name)
            if 'near_16' in iv and 'far_16' in iv:
                pred_nf.append(_p('near_16') - _p('far_16'))
            if 'far_16' in iv and 'neutral_16' in iv:
                pred_fn.append(_p('far_16') - _p('neutral_16'))
    manifest['theory_predicted_contrasts'] = dict(
        near16_minus_far16_mean=(sum(pred_nf) / len(pred_nf)) if pred_nf else None,
        far16_minus_neutral16_mean=(sum(pred_fn) / len(pred_fn)) if pred_fn else None,
        note='development-world theory predictions without labels; frozen model '
             'predicts near ~= far and slightly positive far-neutral because '
             'neutral filler carries notes_fraction penalty. G1/G3 remain '
             'preregistered causal/mechanism hypotheses tested against data; '
             'the frozen model does not itself claim a large near-far gap.'
    )
    manifest['feature_definitions'] = {
        'theory': list(theory.COMPACT_FEATURES),
        'comparators': {k: list(v) for k, v in theory.KEYMAP.items()},
        'fit_families': list(analysis.FIT_FAMILIES),
        'withheld_family': analysis.WITHHELD_FAMILY,
        'family_roles': dict(experiments.FAMILY_ROLES),
        'target_definition': 'exact answer equality on explicit OUTPUT line',
    }
    manifest['calibration'] = dict(
        dev_run_id=dev_run_id,
        n_development_worlds=12,
        objective='fit routing+arithmetic+conversion development intervention '
                  'outcomes; withheld chain_conversion never consulted; '
                  'policy near_tolerance selected on fit families only',
        l2_regularization={'theory': 1.0, 'constant': 1.0, 'additive': 1.0,
                           'length_count': 1.0, 'saturation': 1.0,
                           'flexible': 0.5},
        policy_calibration=calibration['chosen'],
        no_confirmation_usage=True,
    )
    manifest['seed_manifest'] = dict(
        dev=[dict(world_id=w['world_id'], family=w['family'])
             for w in dev_worlds],
        conf=[dict(world_id=w['world_id'], family=w['family'])
              for w in experiments.make_confirmation_worlds()],
        withheld_family=experiments.WITHHELD_FAMILY,
        fit_families=list(experiments.FIT_FAMILIES),
        fresh=True,
    )
    manifest['primary_contrasts'] = dict(
        g1='far_16 minus neutral_16 (harmful interference, negative direction) '
           'averaged across orders and models, Holm-adjusted over the six '
           'matched-count families, replicated in >=2 families for PASS',
        g2='theory relative Brier improvement vs the strongest eligible frozen '
           'comparator (flexible, saturation, length_count, additive, constant) '
           'selected by fit-family development Brier before lock, on fit-family '
           'confirmation rows (withheld chain_conversion reported separately)',
        g3='near_16 minus far_16 mechanism-discrimination contrast: positive '
           'direction is the applicability-confusion hypothesis (errors fail '
           'only one literal) and is tested against the pure length/count '
           'rival; the frozen compact theory predicts near ~= far and is not '
           'itself a mechanism claim. Also report compete_4 vs neutral_16 and '
           'matched-count contrasts; requires adjusted interval excluding zero '
           'and >=0.02',
        g4='policy_chosen exact success vs the preregistered frozen baseline '
           'learned_reranker (strongest by construction and calibration '
           'information); all other frozen baselines (none, full, full_raw, '
           'random, first_k, semantic, mmr at size 8) and matched-cardinality '
           'baselines reported with Holm adjustment',
        g5='G2/G4 separately in withheld chain_conversion family and each frozen '
           'model identity; noninferiority margin 0.02 for accuracy',
        g6='theory activation curve MAE vs saturation and length/count curve '
           'comparators; regret upper bound <=0.02 vs diagnostic best tested '
           'activation size in the same matched-cardinality policy class',
    )
    manifest['multiplicity_detail'] = dict(
        g1='Holm over 6 matched-count contrasts (4,8,16,24,32,48) within the '
           'preregistered far-minus-neutral family',
        g2='Holm over 5 eligible frozen comparators',
        g4='Holm over strongest-baseline-selection contrasts (all 8 frozen '
           'baselines; strong matched-cardinality baselines also reported)',
        g5='Holm within each transfer cell over the preregistered G2 and G4 tests',
        g6='Holm over curve comparator MAE contrasts; regret compared to '
           'preregistered 0.02 upper-bound threshold',
    )
    manifest['exclusion_rules'] = dict(
        primary_rows='only status==ok and valid reconstructed strict OUTPUT parse; '
                     'parse failures count as 0 success and are audited separately',
        zero_denominator_brier='worlds with comparator Brier == 0 are excluded '
                               'from relative improvement and reported; absolute '
                               'paired Brier is reported as sensitivity',
        missing_rows='never imputed; any missing primary row fails G0 and the '
                     'affected gate is BLOCKED/INCONCLUSIVE',
        known_incorrect='never included in primary policy contrast; incorrect_1 '
                        'is diagnostic only',
        no_posthoc_exclusions=True,
    )
    path = confirmation.write_lock(conf_run_id, manifest)
    return path, manifest


if __name__ == '__main__':
    import sys
    dev_id = sys.argv[1] if len(sys.argv) > 1 else 'dev-03'
    conf_id = sys.argv[2] if len(sys.argv) > 2 else 'conf-02'
    p, m = build_lock(dev_id, conf_id)
    print('wrote lock', p)
    print(json.dumps({k: m[k] for k in ('dev_run_id', 'n_worlds_plan', 'thresholds',
                                        'power')}, indent=2)[:4000])
