"""Independent verification, statistical analysis, and gate evaluation for Phase 06.

Reads sanitized public confirmation rows, independently reconstructs every
primary outcome from private raw provider receipts, computes preregistered
primary estimands with world-level paired bootstrap and Holm multiplicity
correction, and writes honest G0-G6 statuses.  No public parsed/correct field is
trusted without raw-receipt reconstruction.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

from experiments.phase06_v2 import (protocol, worlds, experiments, features,
                                 design, theory, policies, stats, live,
                                 confirmation)

PREDICTORS = ['constant', 'additive', 'length_count', 'saturation', 'flexible', 'theory']
ELIGIBLE_COMPARATORS = ['constant', 'additive', 'length_count', 'saturation', 'flexible']
BASE_CONDITIONS = ['baseline_none', 'baseline_full', 'baseline_full_raw',
                   'baseline_random', 'baseline_first_k', 'baseline_semantic',
                   'baseline_mmr', 'baseline_learned_reranker']
MATCHED_CONDITIONS = ['matched_random', 'matched_first_k', 'matched_semantic',
                      'matched_mmr', 'matched_learned_reranker']
CURVE_SIZES = list(design.CURVE_SIZES)


def _norm_parsed(value):
    if value in (None, 'None'):
        return None
    return value


def _raw_path(private_dir, model_name, response_digest):
    return Path(private_dir) / str(model_name).replace('/', '_') / 'raw' / (
        str(response_digest) + '.json')


def reconstruct_scores(rows, world_by_id, run_id, model_cfgs=None):
    """Reconstruct parsed answers and exact success from private raw receipts.

    Returns (rows_with_reconstruction, problems, audit).  Every status==ok row
    must have a matching private raw receipt whose SHA-256 equals the public
    ``response`` digest and whose provider payload passes the frozen live
    adapter validation (served model, usage bounds, finish reason, receipt id).
    """
    model_cfgs = model_cfgs or confirmation.CONF_MODELS
    private_dir = protocol.private_run_dir(run_id)
    out = []
    problems = []
    audit = dict(
        n_rows=len(rows), n_ok=0, n_failed=0, n_parse_failures=0,
        raw_verified=0, raw_missing=0, raw_digest_mismatch=0,
        raw_invalid=0, score_mismatch=0, parsed_mismatch=0,
        missing_expected=0, duplicate_labels=0,
    )
    for r in rows:
        label = r.get('label')
        w = world_by_id.get(r.get('world_id'))
        if w is None:
            problems.append(('unknown_world', label, r.get('world_id')))
            out.append(dict(r, reconstructed_parsed=None,
                            reconstructed_correct=0,
                            reconstruction_note='unknown_world'))
            continue
        if r.get('status') != 'ok':
            audit['n_failed'] += 1
            out.append(dict(r, reconstructed_parsed=None,
                            reconstructed_correct=0,
                            reconstruction_note='status_' + str(r.get('status'))))
            continue
        audit['n_ok'] += 1
        model_name = r.get('model')
        mcfg = model_cfgs.get(model_name)
        if mcfg is None:
            problems.append(('unknown_model', label, model_name))
            audit['raw_invalid'] += 1
            out.append(dict(r, reconstructed_parsed=None,
                            reconstructed_correct=0,
                            reconstruction_note='unknown_model'))
            continue
        resp_digest = r.get('response')
        path = _raw_path(private_dir, model_name, resp_digest)
        if not path.is_file():
            audit['raw_missing'] += 1
            problems.append(('raw_missing', label, str(path)))
            out.append(dict(r, reconstructed_parsed=None,
                            reconstructed_correct=0,
                            reconstruction_note='raw_missing'))
            continue
        raw_bytes = path.read_bytes()
        if hashlib.sha256(raw_bytes).hexdigest() != resp_digest:
            audit['raw_digest_mismatch'] += 1
            problems.append(('raw_digest_mismatch', label))
        try:
            raw_obj = json.loads(raw_bytes.decode())
            parsed_raw = live.parse_response(raw_obj, mcfg)
        except Exception as exc:  # noqa: BLE001
            audit['raw_invalid'] += 1
            problems.append(('raw_invalid', label, type(exc).__name__, str(exc)))
            out.append(dict(r, reconstructed_parsed=None,
                            reconstructed_correct=0,
                            reconstruction_note='raw_invalid'))
            continue
        # provenance fields must match the public row
        for key, pub_key in (('receipt', 'receipt'), ('model', 'model'),
                             ('input', 'input'), ('output', 'output'),
                             ('finish', 'finish')):
            if parsed_raw.get(key) != r.get(pub_key):
                problems.append(('provenance_mismatch', label, key,
                                 parsed_raw.get(key), r.get(pub_key)))
                audit['raw_invalid'] += 1
        audit['raw_verified'] += 1
        answer_text = parsed_raw.get('answer')
        reconstructed_parsed = worlds.parse_answer(w['family'], answer_text)
        reconstructed_correct = int(worlds.is_correct(
            w['family'], reconstructed_parsed, w['answer']))
        pub_parsed = _norm_parsed(r.get('parsed'))
        if reconstructed_parsed != pub_parsed:
            audit['parsed_mismatch'] += 1
            problems.append(('parsed_mismatch', label, reconstructed_parsed,
                             pub_parsed))
        if reconstructed_correct != int(r.get('correct', -1)):
            audit['score_mismatch'] += 1
            problems.append(('score_mismatch', label, reconstructed_correct,
                             r.get('correct')))
        if reconstructed_parsed is None:
            audit['n_parse_failures'] += 1
        out.append(dict(r, reconstructed_parsed=reconstructed_parsed,
                        reconstructed_correct=reconstructed_correct,
                        raw_verified=True))
    # duplicate labels
    labels = [r.get('label') for r in rows]
    seen = set()
    dups = set()
    for lab in labels:
        if lab in seen:
            dups.add(lab)
        seen.add(lab)
    if dups:
        audit['duplicate_labels'] = len(dups)
        for lab in sorted(dups):
            problems.append(('duplicate_label', lab))
    return out, problems, audit


def _expected_labels(lock, worlds_list, model_names):
    expected = set()
    for model_name in model_names:
        jobs = confirmation.confirmation_jobs(
            worlds_list, lock['policy']['cfg'], lock.get('reranker_weights', {}),
            model_name=model_name)
        for j in jobs:
            expected.add(f'{model_name}:' + j['label'])
    return expected


def _check_expected(rows, lock, worlds_list, model_names):
    expected = _expected_labels(lock, worlds_list, model_names)
    got = [r.get('label') for r in rows]
    got_set = set(got)
    missing = sorted(expected - got_set)
    extra = sorted(got_set - expected)
    return expected, missing, extra


def _feature_cache(rows, world_by_id):
    cache = {}
    for r in rows:
        w = world_by_id.get(r.get('world_id'))
        if w is None:
            continue
        pw = worlds.public_world(w)
        ids = tuple(r.get('active_ids') or [])
        key = (r['world_id'], ids)
        if key not in cache:
            cache[key] = features.public_features(pw, list(ids))
    return cache


def _predictions(rows, lock, world_by_id):
    """Frozen predictor probabilities per row label from public features."""
    fcache = _feature_cache(rows, world_by_id)
    probs = {p: {} for p in PREDICTORS}
    for r in rows:
        if r.get('status') != 'ok' or r.get('reconstructed_correct') is None:
            continue
        w = world_by_id.get(r.get('world_id'))
        if w is None:
            continue
        key = (r['world_id'], tuple(r.get('active_ids') or []))
        f = fcache[key]
        for p in PREDICTORS:
            params = lock['predictor_params'][p]
            probs[p][r['label']] = float(theory.predict_named(
                p, params, f, r.get('model')))
    return probs


def _row_correct(r):
    return float(r.get('reconstructed_correct', r.get('correct', 0)))


def _world_metric(rows, condition=None, family=None, model=None):
    """Per-world mean accuracy over rows matching filters."""
    by_world = defaultdict(list)
    for r in rows:
        if r.get('status') != 'ok':
            continue
        if condition is not None and r.get('condition') != condition:
            continue
        if family is not None and r.get('family') != family:
            continue
        if model is not None and r.get('model') != model:
            continue
        by_world[r['world_id']].append(_row_correct(r))
    return {w: sum(v) / len(v) for w, v in by_world.items() if v}


def _world_brier(rows, probs):
    """Per-world mean Brier over rows with predictions."""
    by_world = defaultdict(list)
    for r in rows:
        if r.get('status') != 'ok':
            continue
        p = probs.get(r['label'])
        if p is None:
            continue
        by_world[r['world_id']].append((p - _row_correct(r)) ** 2)
    return {w: sum(v) / len(v) for w, v in by_world.items() if v}


def _bootstrap(diffs, n_boot=10000, seed=6606, alternative='two-sided'):
    return stats.cluster_bootstrap(diffs, n_resamples=n_boot, seed=seed,
                                   alternative=alternative)


def _contrast(rows, cond_a, cond_b, family=None, model=None):
    """World-level paired accuracy difference cond_a - cond_b."""
    a = _world_metric(rows, condition=cond_a, family=family, model=model)
    b = _world_metric(rows, condition=cond_b, family=family, model=model)
    return {w: a[w] - b[w] for w in sorted(set(a) & set(b))}


def _relative_brier(rows, probs_theory, probs_base, family=None, model=None):
    sub = [r for r in rows if r.get('status') == 'ok'
           and (family is None or r.get('family') == family)
           and (model is None or r.get('model') == model)]
    wt = _world_brier(sub, probs_theory)
    wb = _world_brier(sub, probs_base)
    rel = {}
    zero_denom = []
    for w in sorted(set(wt) & set(wb)):
        if wb[w] > 0:
            rel[w] = (wb[w] - wt[w]) / wb[w]
        else:
            zero_denom.append(w)
    return rel, zero_denom, wt, wb


def _holm_map(pvals):
    return stats.holm(pvals)


def _gate_status(ok, has_data=True, blocked=False):
    if blocked:
        return 'BLOCKED'
    if not has_data:
        return 'NOT_RUN'
    return 'PASS' if ok else 'FAIL'


def compute_gates(rows, lock, world_by_id, probs, n_boot=10000, g0_ok=True):
    ok = [r for r in rows if r.get('status') == 'ok'
          and r.get('reconstructed_correct') is not None]
    models = sorted({r.get('model') for r in ok if r.get('model')})
    families = sorted({r['family'] for r in ok})
    fit_families = list(lock.get('fit_families', experiments.FIT_FAMILIES))
    primary_ok = [r for r in ok if r['family'] in fit_families]
    primary_families = sorted({r['family'] for r in primary_ok})
    gates = {}

    # ---------- G1 causal identification ----------
    meaningful = float(lock['thresholds']['g1_meaningful_effect'])
    g1_by_family = {}
    for fam in primary_families:
        diffs = _contrast(primary_ok, 'far_16', 'neutral_16', family=fam)
        if diffs:
            res = _bootstrap(diffs, n_boot=n_boot, seed=6610,
                             alternative='less')
            res['n_worlds'] = len(diffs)
            g1_by_family[fam] = res
    g1_p = {f: r['p'] for f, r in g1_by_family.items() if r.get('p') is not None}
    if g1_p:
        for fam, adjp in _holm_map(g1_p).items():
            g1_by_family[fam]['p_holm'] = adjp
    g1_sig = [f for f, r in g1_by_family.items()
              if r.get('mean') is not None and r['mean'] <= -meaningful
              and r.get('high') is not None and r['high'] < 0
              and r.get('p_holm') is not None and r['p_holm'] <= 0.05]
    g1_all = {}
    for k in (4, 8, 16, 24, 32, 48):
        diffs = _contrast(primary_ok, f'far_{k}', f'neutral_{k}')
        if diffs:
            g1_all[f'far_{k}_minus_neutral_{k}'] = _bootstrap(
                diffs, n_boot=n_boot, seed=6620 + k, alternative='less')
    if g1_all:
        hp = _holm_map({k: v['p'] for k, v in g1_all.items()
                        if v.get('p') is not None})
        for k, adjp in hp.items():
            g1_all[k]['p_holm'] = adjp
    gates['G1'] = dict(
        gate='G1',
        status=_gate_status(len(g1_sig) >= 2, has_data=bool(g1_by_family),
                            blocked=not g0_ok),
        meaningful_effect=meaningful,
        primary_contrast='far_16 - neutral_16 (negative = harmful interference)',
        by_family=g1_by_family, significant_families=g1_sig,
        all_matched_counts=g1_all,
        note='requires negative effect <= -meaningful_effect, 95% CI upper bound '
             '< 0, Holm-adjusted p <= 0.05 in >=2 independent families',
    )

    # ---------- G2 predictive theory ----------
    brier_point = {}
    for p in PREDICTORS:
        wb = _world_brier(primary_ok, probs[p])
        brier_point[p] = sum(wb.values()) / len(wb) if wb else float('nan')
    brier_point_all = {}
    for p in PREDICTORS:
        wb = _world_brier(ok, probs[p])
        brier_point_all[p] = sum(wb.values()) / len(wb) if wb else float('nan')
    # Freeze strongest comparator from development in lock; fallback to
    # confirmation point estimate only for an unlocked/development diagnostic.
    strongest = lock.get('g2_strongest_comparator')
    if strongest not in ELIGIBLE_COMPARATORS:
        strongest = min(
            ELIGIBLE_COMPARATORS,
            key=lambda p: brier_point[p] if not math.isnan(brier_point[p]) else 9e9)
    comparator_results = {}
    for comp in ELIGIBLE_COMPARATORS:
        rel, zero, wt, wb = _relative_brier(primary_ok, probs['theory'], probs[comp])
        res = _bootstrap(rel, n_boot=n_boot, seed=6630,
                         alternative='greater') if rel else {}
        res['n_worlds'] = len(rel)
        res['zero_denominator_worlds'] = zero
        res['mean_theory_brier'] = sum(wt.values()) / len(wt) if wt else None
        res['mean_comparator_brier'] = sum(wb.values()) / len(wb) if wb else None
        abs_diffs = {w: wb[w] - wt[w] for w in sorted(set(wt) & set(wb))}
        res['absolute_paired'] = (
            _bootstrap(abs_diffs, n_boot=n_boot, seed=6631,
                       alternative='greater') if abs_diffs else {})
        comparator_results[comp] = res
    cp = {c: r['p'] for c, r in comparator_results.items()
          if r.get('p') is not None}
    if cp:
        for c, adjp in _holm_map(cp).items():
            comparator_results[c]['p_holm'] = adjp
    primary = comparator_results.get(strongest, {})
    g2_thresh = float(lock['thresholds']['g2_relative_brier_improvement'])
    g2_pass = (primary.get('mean') is not None and primary['mean'] >= g2_thresh
               and primary.get('low') is not None and primary['low'] > 0
               and primary.get('p_holm') is not None
               and primary['p_holm'] <= 0.05)
    gates['G2'] = dict(
        gate='G2',
        status=_gate_status(g2_pass, has_data=bool(primary_ok), blocked=not g0_ok),
        brier_by_predictor=brier_point,
        brier_by_predictor_all_families=brier_point_all,
        strongest_comparator=strongest,
        primary=primary, comparators=comparator_results, threshold=g2_thresh,
        zero_denominator_rule='worlds with comparator Brier == 0 excluded from '
                              'relative improvement and reported; absolute paired '
                              'Brier reported as sensitivity',
        note='primary estimation on fit families only; withheld family '
             'reserved for G5 transfer and disclosed diagnostics',
    )

    # ---------- G3 mechanism discrimination ----------
    g3_thresh = float(lock['thresholds'].get('g3_meaningful_effect', 0.02))
    g3_primary = {}
    for fam in primary_families:
        diffs = _contrast(primary_ok, 'near_16', 'far_16', family=fam)
        if diffs:
            res = _bootstrap(diffs, n_boot=n_boot, seed=6690,
                             alternative='greater')
            res['n_worlds'] = len(diffs)
            g3_primary[fam] = res
    g3_p = {f: r['p'] for f, r in g3_primary.items() if r.get('p') is not None}
    if g3_p:
        for f, adjp in _holm_map(g3_p).items():
            g3_primary[f]['p_holm'] = adjp
    pooled_nf = _contrast(primary_ok, 'near_16', 'far_16')
    pooled_comp = _contrast(primary_ok, 'compete_4', 'neutral_16')
    g3_pooled = {
        'near16_minus_far16': (_bootstrap(pooled_nf, n_boot=n_boot, seed=6692,
                                          alternative='greater') if pooled_nf else {}),
        'compete4_minus_neutral16': (_bootstrap(pooled_comp, n_boot=n_boot, seed=6693,
                                                alternative='two-sided')
                                     if pooled_comp else {}),
    }
    g3_sig = [f for f, r in g3_primary.items()
              if r.get('mean') is not None and r['mean'] >= g3_thresh
              and r.get('low') is not None and r['low'] > 0
              and r.get('p_holm') is not None and r['p_holm'] <= 0.05]
    gp = g3_pooled.get('near16_minus_far16', {})
    g3_pass = bool(g3_sig and gp.get('mean') is not None
                   and gp['mean'] >= g3_thresh
                   and gp.get('low') is not None and gp['low'] > 0
                   and gp.get('p') is not None and gp['p'] <= 0.05)
    gates['G3'] = dict(
        gate='G3',
        status=_gate_status(g3_pass, has_data=bool(g3_primary),
                            blocked=not g0_ok),
        meaningful_effect=g3_thresh,
        primary_contrast='near_16 - far_16 (positive under applicability-'
                         'sensitive terms; pure length/count predicts zero)',
        by_family=g3_primary, pooled=g3_pooled, significant_families=g3_sig,
        observational_indistinguishability='near/far features overlap in mean '
        'tokens and count; only public applicability structure distinguishes '
        'them; API-only data cannot identify an internal neural mechanism',
    )

    # ---------- G4 autonomous utility ----------
    pol_acc = _world_metric(primary_ok, condition='policy_chosen')
    baseline_contrasts = {}
    for cond in BASE_CONDITIONS + MATCHED_CONDITIONS:
        diffs = _contrast(primary_ok, 'policy_chosen', cond)
        if diffs:
            res = _bootstrap(diffs, n_boot=n_boot, seed=6640,
                             alternative='greater')
            res['n_worlds'] = len(diffs)
            bacc = _world_metric(primary_ok, condition=cond)
            res['baseline_accuracy'] = (sum(bacc.values()) / len(bacc)
                                        if bacc else None)
            baseline_contrasts[cond] = res
    eligible_base = {c: r for c, r in baseline_contrasts.items()
                     if c in BASE_CONDITIONS}
    bp = {c: r['p'] for c, r in eligible_base.items() if r.get('p') is not None}
    if bp:
        for c, adjp in _holm_map(bp).items():
            eligible_base[c]['p_holm'] = adjp
    # Primary baseline frozen in the lock before confirmation; never selected
    # from confirmation outcomes (avoids post-hoc winner selection).
    frozen_base = lock.get('g4_strongest_baseline')
    if frozen_base is not None:
        strongest_base = ('baseline_' + frozen_base
                          if ('baseline_' + frozen_base) in eligible_base
                          else frozen_base if frozen_base in eligible_base else None)
    else:
        strongest_base = None
    if strongest_base is None and eligible_base:
        raise RuntimeError('preregistered G4 baseline missing from confirmation rows')
    g4_thresh = float(lock['thresholds']['g4_exact_success_pp'])
    primary4 = eligible_base.get(strongest_base, {}) if strongest_base else {}
    g4_pass = (primary4.get('mean') is not None and primary4['mean'] >= g4_thresh
               and primary4.get('low') is not None and primary4['low'] > 0
               and primary4.get('p_holm') is not None
               and primary4['p_holm'] <= 0.05)
    gates['G4'] = dict(
        gate='G4',
        status=_gate_status(g4_pass, has_data=bool(baseline_contrasts),
                            blocked=not g0_ok),
        strongest_baseline=strongest_base, threshold_pp=g4_thresh,
        policy_accuracy=sum(pol_acc.values()) / len(pol_acc) if pol_acc else None,
        primary=primary4, all_contrasts=baseline_contrasts,
        note='primary comparator baseline is frozen in the lock before '
             'confirmation (no post-hoc winner selection); all baseline '
             'contrasts reported with Holm adjustment',
    )

    # ---------- G5 transfer (lock-designated withheld family + models) ----------
    withheld_family = lock.get('withheld_family', experiments.WITHHELD_FAMILY)
    noninf = float(lock['thresholds']['g5_noninferiority_pp'])
    cells = {}
    for fam in families:
        for model in models:
            sub = [r for r in ok if r['family'] == fam and r.get('model') == model]
            if not sub:
                continue
            rel, zero, wt, wb = _relative_brier(
                sub, probs['theory'], probs[strongest])
            res2 = _bootstrap(rel, n_boot=n_boot, seed=6650,
                              alternative='greater') if rel else {}
            res2['n_worlds'] = len(rel)
            res2['zero_denominator_worlds'] = zero
            pol = _world_metric(sub, condition='policy_chosen')
            if strongest_base:
                base = _world_metric(sub, condition=strongest_base)
                diffs = {w: pol[w] - base[w] for w in sorted(set(pol) & set(base))}
                res4 = _bootstrap(diffs, n_boot=n_boot, seed=6660,
                                  alternative='greater') if diffs else {}
                res4['n_worlds'] = len(diffs)
                res4['baseline_condition'] = strongest_base
            else:
                res4 = {}
            pv = {}
            if res2.get('p') is not None:
                pv['g2'] = res2['p']
            if res4.get('p') is not None:
                pv['g4'] = res4['p']
            if pv:
                adj = _holm_map(pv)
                if 'g2' in adj:
                    res2['p_holm'] = adj['g2']
                if 'g4' in adj:
                    res4['p_holm'] = adj['g4']
            cells[f'{fam}:{model}'] = dict(g2=res2, g4=res4)
    graph_cells = [cells[k] for k in cells if k.startswith(withheld_family + ':')]
    g5_graph_ok = bool(graph_cells) and all(
        c['g2'].get('low') is not None and c['g2']['low'] > 0
        and c['g2'].get('p_holm') is not None and c['g2']['p_holm'] <= 0.05
        and c['g4'].get('low') is not None and c['g4']['low'] > 0
        and c['g4'].get('p_holm') is not None and c['g4']['p_holm'] <= 0.05
        for c in graph_cells)
    g5_noninf_ok = all(
        c['g4'].get('mean') is not None and c['g4']['mean'] >= -noninf
        for c in cells.values())
    g5_pass = g5_graph_ok and g5_noninf_ok and len(models) >= 2
    gates['G5'] = dict(
        gate='G5',
        status=_gate_status(g5_pass, has_data=bool(cells), blocked=not g0_ok),
        noninferiority_pp=noninf, n_models=len(models), withheld_family=withheld_family,
        cells=cells,
        withheld_positive_both_models=g5_graph_ok,
        noninferiority_ok=g5_noninf_ok,
        note='requires positive adjusted G2 and G4 evidence in lock-designated '
             'withheld family ' + withheld_family + ' for each frozen model '
             'identity and no cell below -2pp',
    )

    # ---------- G6 shape and boundary prediction ----------
    obs_curve = {}
    for r in primary_ok:
        cond = r.get('condition', '')
        if cond.startswith('act_'):
            try:
                k = int(cond.split('_', 1)[1])
            except ValueError:
                continue
            if k in CURVE_SIZES:
                obs_curve.setdefault((r['world_id'], r.get('model')), {}).setdefault(
                    k, []).append(_row_correct(r))
    obs_curve = {key: {k: sum(v) / len(v) for k, v in conds.items()}
                 for key, conds in obs_curve.items()}
    pred_curve = {}
    for w_id, w in world_by_id.items():
        pw = worlds.public_world(w)
        for model in models:
            for k in CURVE_SIZES:
                ids = features.activation_prefix(pw, k)
                f = features.public_features(pw, ids)
                pred_curve[(w_id, model, k)] = float(theory.predict_named(
                    'theory', lock['theory_params'], f, model))

    def comparator_curve(name, w_id, model, k):
        w = world_by_id[w_id]
        pw = worlds.public_world(w)
        ids = features.activation_prefix(pw, k)
        f = features.public_features(pw, ids)
        return float(theory.predict_named(name, lock['predictor_params'][name],
                                          f, model))
    curve_mae = {}
    for key, obs in obs_curve.items():
        w_id, model = key
        if not obs:
            continue
        ks = sorted(obs)
        t_pred = {k: pred_curve[(w_id, model, k)] for k in ks}
        entry = {'theory': stats.curve_mae(t_pred, obs)}
        for cname in ('saturation', 'length_count'):
            cp = {k: comparator_curve(cname, w_id, model, k) for k in ks}
            entry[cname] = stats.curve_mae(cp, obs)
        curve_mae[key] = entry
    curve_comp = {}
    for cname in ('saturation', 'length_count'):
        diffs = {f'{w}|{m}': curve_mae[(w, m)][cname] - curve_mae[(w, m)]['theory']
                 for (w, m) in curve_mae}
        res = _bootstrap(diffs, n_boot=n_boot, seed=6670,
                         alternative='greater') if diffs else {}
        res['n_cells'] = len(diffs)
        curve_comp[cname] = res
    mp = {c: r['p'] for c, r in curve_comp.items() if r.get('p') is not None}
    if mp:
        for c, adjp in _holm_map(mp).items():
            curve_comp[c]['p_holm'] = adjp
    regret = {}
    for (w_id, model), obs in obs_curve.items():
        if not obs:
            continue
        best_k = max(obs, key=lambda k: obs[k])
        best_acc = obs[best_k]
        pol_rows = [r for r in primary_ok if r['world_id'] == w_id
                    and r.get('model') == model
                    and r.get('condition') == 'policy_chosen']
        if not pol_rows:
            continue
        pol_acc = sum(_row_correct(r) for r in pol_rows) / len(pol_rows)
        regret[f'{w_id}|{model}'] = best_acc - pol_acc
    regret_res = _bootstrap(regret, n_boot=n_boot, seed=6680,
                            alternative='two-sided') if regret else {}
    regret_res['n_cells'] = len(regret)
    regret_pp = float(lock['thresholds']['g6_regret_pp'])
    shapes = defaultdict(int)
    shape_cells = {}
    for (w_id, model), obs in obs_curve.items():
        ks = sorted(obs)
        vals = [obs[k] for k in ks]
        if not vals or max(vals) < 0.05:
            shape = 'ambiguous'
        else:
            peak_i = max(range(len(vals)), key=lambda i: vals[i])
            peak = vals[peak_i]
            drop_after = peak - min(vals[peak_i:]) if peak_i < len(vals) - 1 else 0.0
            decreases = sum(1 for i in range(1, len(vals))
                            if vals[i] < vals[i - 1] - 1e-9)
            if drop_after >= 0.10:
                shape = 'nonmonotone'
            elif decreases == 0:
                plateau = sum(1 for v in vals if abs(v - peak) <= 0.05) >= 2
                shape = 'plateau' if plateau else 'monotone'
            else:
                shape = 'ambiguous'
        shapes[shape] += 1
        shape_cells[f'{w_id}|{model}'] = dict(shape=shape, curve=obs)
    mae_ok = all(
        r.get('mean') is not None and r['mean'] > 0
        and r.get('low') is not None and r['low'] > 0
        and r.get('p_holm') is not None and r['p_holm'] <= 0.05
        for r in curve_comp.values()) and len(curve_comp) == 2
    regret_ok = (regret_res.get('high') is not None
                 and regret_res['high'] <= regret_pp)
    g6_pass = mae_ok and regret_ok
    gates['G6'] = dict(
        gate='G6',
        status=_gate_status(g6_pass, has_data=bool(obs_curve),
                            blocked=not g0_ok),
        curve_mae_by_cell={f'{w}|{m}': v for (w, m), v in curve_mae.items()},
        curve_mae_comparators=curve_comp, regret_by_cell=regret,
        regret=regret_res, regret_threshold_pp=regret_pp,
        shapes=dict(counts=dict(shapes), cells=shape_cells),
        note='regret is policy_chosen minus diagnostic best tested activation '
             'size in the same public-prefix policy class; no global oracle',
    )
    return gates


def main(run_id, lock_run_id=None, n_boot=10000):
    lock_id = lock_run_id or run_id
    lock_path = protocol.public_run_dir(lock_id) / 'lock.json'
    lock = protocol.read_json(lock_path)
    pub = protocol.public_run_dir(run_id)
    rows = protocol.read_json(pub / 'rows.json')
    conf_worlds = experiments.make_confirmation_worlds()
    by_id = {w['world_id']: w for w in conf_worlds}
    lock_world_ids = {it['world_id'] for it in lock['worlds']}
    model_names = sorted(lock.get('models', confirmation.CONF_MODELS))
    rows, problems, audit = reconstruct_scores(rows, by_id, run_id,
                                               lock.get('models'))
    expected, missing, extra = _check_expected(rows, lock, conf_worlds,
                                               model_names)
    audit['n_expected'] = len(expected)
    audit['missing_expected'] = len(missing)
    audit['extra_labels'] = len(extra)
    if missing:
        problems.append(('missing_expected', missing[:20]))
    if extra:
        problems.append(('extra_labels', extra[:20]))
    worlds_match = (set(by_id) >= lock_world_ids) and all(
        confirmation.world_public_digest(by_id[it['world_id']]) == it['public_digest']
        for it in lock['worlds'] if it['world_id'] in by_id)
    forbidden_keys = {'answer', 'core_ids', 'sufficient_sets'}
    leakage = []
    for r in rows:
        bad = forbidden_keys & set(r)
        if bad:
            leakage.append((r.get('label'), sorted(bad)))
    lock_verified = protocol.verify_lock(lock_path)
    all_ok_rows = len(rows) == len(expected) and all(
        r.get('status') == 'ok' for r in rows)
    checks = dict(
        lock_verified=bool(lock_verified),
        worlds_match_lock=bool(worlds_match),
        expected_rows_complete=not missing and not extra,
        all_rows_status_ok=bool(all_ok_rows),
        raw_receipts_verified=(audit['raw_missing'] == 0
                               and audit['raw_digest_mismatch'] == 0
                               and audit['raw_invalid'] == 0),
        score_reconstruction_zero_mismatch=(audit['score_mismatch'] == 0
                                            and audit['parsed_mismatch'] == 0),
        no_duplicate_labels=(audit['duplicate_labels'] == 0),
        no_evaluator_leakage=not leakage,
        no_unaccounted_missing_rows=(len(missing) == 0),
    )
    verification = dict(
        checks=checks, problems=problems[:100], audit=audit,
        leakage=leakage[:20], n_rows=len(rows), n_expected=len(expected),
        n_missing_expected=len(missing), n_extra=len(extra),
        n_worlds=len(set(r['world_id'] for r in rows)),
        models=sorted(set(r.get('model') for r in rows)),
        lock_path=str(lock_path), lock_verified=bool(lock_verified),
        run_id=run_id, lock_run_id=lock_id,
    )
    g0_ok = all(checks.values())
    gates = compute_gates(rows, lock, by_id, _predictions(rows, lock, by_id),
                          n_boot=n_boot, g0_ok=g0_ok)
    gates['G0'] = dict(
        gate='G0', status='PASS' if g0_ok else 'FAIL',
        checks=checks, audit=audit,
        note='independent raw-receipt reconstruction, provenance, lock hash, '
             'world digests, complete expected rows, no evaluator leakage',
    )
    protocol.write_json(pub / 'verification.json', verification)
    protocol.write_json(pub / 'gates.json', gates)
    print(json.dumps({k: v.get('status') for k, v in gates.items()}, indent=2))
    return gates


if __name__ == '__main__':
    import sys
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
