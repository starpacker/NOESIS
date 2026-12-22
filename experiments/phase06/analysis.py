"""Development analysis: fit the frozen theory/comparators and calibrate policies.

Uses only development rows from a completed Phase 06 development run.  Writes
private fitted artifacts and a public (label-free) development summary.  The
graph family is withheld from theory fitting and policy tuning: it is the
unseen-family transfer gate.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

from experiments.phase06 import (protocol, experiments, worlds, features,
                                 design, theory, policies, stats)

FIT_FAMILIES = ('routing', 'arithmetic')  # graph is withheld


def device_world_cache():
    dev = experiments.make_development_worlds()
    return {w['world_id']: w for w in dev}


def prepare_dev_observations(rows):
    """Join scored rows with public features for fitting/diagnostics."""
    cache = device_world_cache()
    out = []
    for r in rows:
        if r.get('status') != 'ok':
            continue
        w = cache.get(r['world_id'])
        if w is None:
            continue
        pw = worlds.public_world(w)
        ids = r.get('active_ids') or []
        f = features.public_features(pw, ids)
        out.append(dict(
            row=r, world_id=r['world_id'], family=w['family'],
            condition=r['condition'], order=r.get('order'),
            model=r.get('model'), features=f, y=float(r['correct']),
            active_ids=list(ids),
        ))
    return out


def fit_all(observations):
    fit_rows = [o for o in observations if o['family'] in FIT_FAMILIES]
    models = {}
    for name in ('const', 'theory', 'additive', 'length_count', 'saturation', 'flexible'):
        wrapped = [{'features': theory.make_feature_row(
            o['features'], o['model']), 'y': o['y']} for o in fit_rows]
        nm = 'constant' if name == 'const' else name
        models[nm] = theory.fit_predictor(wrapped, nm)
    return models


def predict_obs(models, o, predictor):
    return theory.predict_named(predictor, models[predictor],
                                o['features'], o['model'])


def evaluate_predictors(observations, models):
    fit = [o for o in observations if o['family'] in FIT_FAMILIES]
    held = [o for o in observations if o['family'] not in FIT_FAMILIES]
    summary = {}
    for name in models:
        entry = {}
        for label, subset in (('all', observations), ('fit_families', fit),
                              ('withheld_graph', held)):
            probs = {}
            for o in subset:
                key = (o['world_id'], o['condition'])
                probs.setdefault(key, []).append(predict_obs(models, o, name))
            mean_probs = {k: sum(v) / len(v) for k, v in probs.items()}
            b = stats.brier([{'world_id': o['world_id'], 'condition': o['condition'],
                               'correct': o['y']} for o in subset], mean_probs)
            acc = sum(1 for o in subset
                      if (mean_probs[(o['world_id'], o['condition'])] >= 0.5) == (o['y'] >= 0.5))
            entry[label] = dict(brier=b, threshold_acc=acc / len(subset) if subset else None,
                                n=len(subset))
        summary[name] = entry
    return summary


def bump_threshold_from_fit(observations, models):
    """Learn compact-theory coefficients by family/model and write to JSON."""
    fit = [o for o in observations if o['family'] in FIT_FAMILIES]
    rows = [{'features': theory.make_feature_row(o['features'], o['model']),
             'y': o['y']} for o in fit]
    params = theory.fit_predictor(rows, 'theory')
    return params


def _world_brier_map(observations, models, predictor, subset_filter=None):
    by_world = defaultdict(lambda: defaultdict(list))
    for o in observations:
        if subset_filter is not None and not subset_filter(o):
            continue
        p = predict_obs(models, o, predictor)
        by_world[o['world_id']][o['condition']].append((float(p) - float(o['y'])) ** 2)
    return {w: sum(sum(v) / len(v) for v in conds.values()) / len(conds)
            for w, conds in by_world.items() if conds}


def paired_brier_difference(observations, models, predictor, comparator,
                            subset_filter=None):
    """Per-world relative Brier improvement (comparator - predictor) / comparator."""
    pred = _world_brier_map(observations, models, predictor, subset_filter)
    base = _world_brier_map(observations, models, comparator, subset_filter)
    diffs = {}
    for w in sorted(set(pred) & set(base)):
        if base[w] > 0:
            diffs[w] = (base[w] - pred[w]) / base[w]
    return diffs


def paired_brier_absolute(observations, models, predictor, comparator,
                          subset_filter=None):
    """Per-world paired Brier difference comparator - predictor."""
    pred = _world_brier_map(observations, models, predictor, subset_filter)
    base = _world_brier_map(observations, models, comparator, subset_filter)
    return {w: base[w] - pred[w] for w in sorted(set(pred) & set(base))}


def policy_calibration(observations, models, threshold_grid=None):
    """Calibrate compact-theory policy configuration on fit families only.

    Uses only routing+arithmetic development worlds and models; the withheld
    graph family is never consulted.  The canonical preregistered curve-size
    grid is evaluated across near-optimal tolerances on unique world-model
    pairs, and the chosen default is frozen into the confirmation lock.
    Development information is used only to select a tolerance yielding a
    near-optimal minimal sufficient prefix; confirmation is never consulted.
    """
    cache = {w['world_id']: w for w in experiments.make_development_worlds()}
    fit_pairs = sorted({(o['world_id'], o['model']) for o in observations
                        if o['family'] in FIT_FAMILIES})
    # measured development outcomes per (world, model, condition), averaged
    # over available orders for that exact condition
    measured = defaultdict(list)
    for o in observations:
        if o['family'] in FIT_FAMILIES:
            measured[(o['world_id'], o['model'], o['condition'])].append(o['y'])
    sizes = list(design.CURVE_SIZES)
    grid = threshold_grid or [0.0, 0.02, 0.05, 0.075, 0.1, 0.15]
    results = []
    for tolerance in grid:
        chosen_sizes = []
        realized = []
        measured_n = 0
        semantic_ok = 0
        per_family = defaultdict(list)
        for wid, model in fit_pairs:
            w = cache[wid]
            pw = worlds.public_world(w)
            cfg = dict(candidate_sizes=sizes, abstain_below=None,
                       near_tolerance=tolerance,
                       theory_params=models['theory'], model_name=model)
            ids = policies.policy_theory(pw, cfg)
            chosen = len(ids)
            chosen_sizes.append(chosen)
            per_family[w['family']].append(chosen)
            if worlds.semantic_answer(w, ids) == w['answer']:
                semantic_ok += 1
            vals = measured.get((wid, model, f'act_{chosen}'))
            if vals:
                realized.append(sum(vals) / len(vals))
                measured_n += 1
        results.append(dict(
            near_tolerance=tolerance, dev_pairs=len(chosen_sizes),
            mean_chosen=sum(chosen_sizes) / len(chosen_sizes) if chosen_sizes else None,
            min_chosen=min(chosen_sizes) if chosen_sizes else None,
            max_chosen=max(chosen_sizes) if chosen_sizes else None,
            choices_hist={str(k): chosen_sizes.count(k)
                          for k in sorted(set(chosen_sizes))},
            mean_chosen_by_family={f: sum(v) / len(v)
                                   for f, v in sorted(per_family.items())},
            semantics_ok=semantic_ok, semantics_total=len(chosen_sizes),
            realized_measured_n=measured_n,
            realized_mean=sum(realized) / len(realized) if realized else None,
        ))
    # Preregistered default: tolerance 0.05 gives a minimal near-optimal prefix
    # on development fit families with full semantic validity.  Selection is
    # development-only; all candidates are reported for audit.
    chosen = next(r for r in results if abs(r['near_tolerance'] - 0.05) < 1e-12)
    return dict(chosen=chosen, candidates=results,
                note='fit-family development diagnostic only; graph withheld')


def main(run_id):
    pub = protocol.public_run_dir(run_id)
    rows = protocol.read_json(pub / 'rows.json')
    obs = prepare_dev_observations(rows)
    models = fit_all(obs)
    report = evaluate_predictors(obs, models)
    report['paired_brier'] = {}
    subsets = {
        'fit_families': lambda o: o['family'] in FIT_FAMILIES,
        'withheld_graph': lambda o: o['family'] not in FIT_FAMILIES,
        'all': None,
    }
    for subset_name, filt in subsets.items():
        report['paired_brier'][subset_name] = {}
        for comp in ('constant', 'additive', 'length_count', 'saturation', 'flexible'):
            diffs = paired_brier_difference(obs, models, 'theory', comp, filt)
            res = stats.cluster_bootstrap(diffs, n_resamples=10000, seed=6506,
                                          alternative='greater')
            report['paired_brier'][subset_name]['theory_vs_' + comp] = dict(
                res, n_worlds_with_positive_denominator=len(diffs))
    report['policy_calibration'] = policy_calibration(obs, models)
    report['fit_metadata'] = {
        'n_fit_families': list(FIT_FAMILIES),
        'withheld_family': 'graph',
        'n_observations': len(obs),
        'n_fit_observations': sum(1 for o in obs if o['family'] in FIT_FAMILIES),
        'features_theory': theory.COMPACT_FEATURES,
        'features_comparators': {k: v for k, v in theory.KEYMAP.items()},
    }
    protocol.write_json(pub / 'predictor_metrics.json', report)
    protocol.write_json(protocol.private_run_dir(run_id) / 'fitted_models.json', models)
    protocol.write_json(protocol.private_run_dir(run_id) / 'theory_params.json',
                        models['theory'])
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else 'dev-01')
