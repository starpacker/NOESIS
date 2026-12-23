"""Generate Phase 06 publication-quality figures from verified confirmation data.

Figures are derived only from the locked protocol, the independently
reconstructed confirmation rows (raw receipts re-hashed and re-parsed by
``finalize.reconstruct_scores``), and the gate results.  Sanitized plotting
data are written alongside the figures for reproducibility.

Usage (requires numpy+matplotlib):
    PYTHONPATH=. /data/yjh/venv-04r/bin/python -m experiments.phase06_v2.figures conf-02
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from experiments.phase06_v2 import (protocol, experiments, worlds, features,
                                 design, theory, finalize)

COLORS = {
    'theory': '#4c78a8',
    'saturation': '#f58518',
    'length_count': '#54a24b',
    'flexible': '#b279a2',
    'additive': '#9d755d',
    'constant': '#9e9e9e',
    'near': '#e45756',
    'far': '#4c78a8',
    'neutral': '#72b7b2',
    'policy': '#54a24b',
}
FAMILY_ORDER = ['routing', 'arithmetic', 'conversion', 'chain_conversion']
SIZES = [4, 8, 16, 24, 32, 48]


def _style():
    plt.rcParams.update({
        'font.size': 9,
        'axes.titlesize': 10,
        'axes.labelsize': 9,
        'legend.fontsize': 7.5,
        'xtick.labelsize': 8,
        'ytick.labelsize': 8,
        'axes.grid': True,
        'grid.alpha': 0.22,
        'axes.spines.top': False,
        'axes.spines.right': False,
        'figure.dpi': 160,
        'savefig.dpi': 300,
    })


def _save(fig, folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    fig.savefig(folder / f'{name}.png', bbox_inches='tight')
    fig.savefig(folder / f'{name}.pdf', bbox_inches='tight')
    plt.close(fig)


def _load_rows(run_id, lock):
    pub = protocol.public_run_dir(run_id)
    rows = protocol.read_json(pub / 'rows.json')
    by_id = {w['world_id']: w for w in experiments.make_confirmation_worlds()}
    rec, problems, audit = finalize.reconstruct_scores(
        rows, by_id, run_id, lock.get('models'))
    if problems:
        raise RuntimeError('refusing to plot unverified rows: %s'
                           % (problems[:3],))
    return rec, by_id, audit


def _world_mean(rows, model=None, family=None):
    acc = defaultdict(list)
    for r in rows:
        if r.get('status') != 'ok':
            continue
        if model and r.get('model') != model:
            continue
        if family and r.get('family') != family:
            continue
        acc[r['world_id']].append(float(r.get('reconstructed_correct', 0)))
    return {w: sum(v) / len(v) for w, v in acc.items()}


def _bootstrap_ci(vals, n_boot=2000, seed=7):
    vals = list(vals)
    if not vals:
        return (float('nan'), float('nan'), float('nan'))
    rng = np.random.default_rng(seed)
    arr = np.asarray(vals, dtype=float)
    means = arr[rng.integers(0, len(arr), size=(n_boot, len(arr)))].mean(axis=1)
    return (float(arr.mean()), float(np.percentile(means, 2.5)),
            float(np.percentile(means, 97.5)))


def fig_gates(gates, folder):
    specs = []
    g1 = gates['G1']
    for fam in FAMILY_ORDER:
        if fam in g1.get('by_family', {}):
            r = g1['by_family'][fam]
            specs.append((f'G1 {fam}\nfar16 - neutral16', r, -0.05,
                          'G1 threshold -0.05'))
    g2 = gates['G2']
    r2 = g2.get('primary', {})
    if r2.get('mean') is not None:
        specs.append(('G2 theory vs\nstrongest comparator\n(relative Brier)',
                      r2, 0.10, 'G2 threshold +0.10'))
    g3 = gates['G3']
    for fam in FAMILY_ORDER:
        if fam in g3.get('by_family', {}):
            r = g3['by_family'][fam]
            specs.append((f'G3 {fam}\nnear16 - far16', r, 0.02,
                          'G3 threshold +0.02'))
    g4 = gates['G4']
    r4 = g4.get('primary', {})
    if r4.get('mean') is not None:
        specs.append(('G4 policy vs\nfrozen strongest baseline',
                      r4, 0.03, 'G4 threshold +0.03'))
    if not specs:
        return None
    fig, ax = plt.subplots(figsize=(8.2, 0.55 * len(specs) + 1.8))
    y = np.arange(len(specs))[::-1]
    for yi, (label, r, thresh, tlabel) in zip(y, specs):
        mean = r.get('mean')
        lo, hi = r.get('low'), r.get('high')
        if mean is None or lo is None or hi is None:
            continue
        color = COLORS['theory']
        ax.plot([lo, hi], [yi, yi], '-', color=color, lw=2)
        ax.plot([mean], [yi], 'o', color=color, ms=6)
        ax.plot([thresh, thresh], [yi - 0.3, yi + 0.3], '--',
                color='#e45756', lw=1.4)
        ax.text(hi, yi, f'  [{lo:+.3f}, {hi:+.3f}]', va='center',
                fontsize=7)
    ax.set_yticks(y)
    ax.set_yticklabels([s[0] for s in specs], fontsize=7.5)
    ax.axvline(0, color='0.3', lw=1)
    ax.set_xlabel('paired world-level effect (95% bootstrap interval)')
    ax.set_title('Phase 06 confirmation: primary contrast estimates and '
                 'preregistered thresholds (dashed red)')
    _save(fig, folder, 'fig1_primary_contrasts')
    return specs


def fig_predictor_metrics(rows, lock, folder):
    """Brier score by predictor and family/model cells (verified rows)."""
    by_id = {w['world_id']: w for w in experiments.make_confirmation_worlds()}
    fcache = {}
    for r in rows:
        if r.get('status') != 'ok':
            continue
        key = (r['world_id'], tuple(r.get('active_ids') or []))
        if key not in fcache:
            w = by_id[r['world_id']]
            fcache[key] = features.public_features(worlds.public_world(w),
                                                   list(key[1]))
    predictors = ['constant', 'additive', 'length_count', 'saturation',
                  'flexible', 'theory']
    cells = []
    for fam in FAMILY_ORDER:
        for model in sorted(lock.get('models', {})):
            for p in predictors:
                sq = []
                for r in rows:
                    if r.get('status') != 'ok':
                        continue
                    if r.get('family') != fam or r.get('model') != model:
                        continue
                    f = fcache[(r['world_id'],
                                tuple(r.get('active_ids') or []))]
                    prob = theory.predict_named(
                        p, lock['predictor_params'][p], f, model)
                    sq.append((prob - float(r.get('reconstructed_correct', 0)))
                              ** 2)
                cells.append(dict(family=fam, model=model, predictor=p,
                                  brier=float(np.mean(sq)) if sq else None,
                                  n=len(sq)))
    stats_out = {}
    for fam in FAMILY_ORDER:
        for model in sorted(lock.get('models', {})):
            for p in predictors:
                vals = [c['brier'] for c in cells
                        if c['family'] == fam and c['model'] == model
                        and c['predictor'] == p and c['brier'] is not None]
                if vals:
                    stats_out[f'{fam}|{model}|{p}'] = float(np.mean(vals))
    fig, axes = plt.subplots(2, 2, figsize=(9.2, 6.0), sharey=True)
    withheld = set(f for f, role in lock.get('family_roles', {}).items()
                   if role == 'withheld')
    for ax, fam in zip(axes.ravel(), FAMILY_ORDER):
        width = 0.38
        models = sorted(lock.get('models', {}))
        x = np.arange(len(predictors))
        for mi, model in enumerate(models):
            vals = [stats_out.get(f'{fam}|{model}|{p}', 0.0)
                    for p in predictors]
            ax.bar(x + (mi - 0.5) * width, vals, width=width,
                   color=['#4c78a8', '#f58518'][mi], label=model)
        ax.set_xticks(x)
        ax.set_xticklabels(['const', 'add', 'len/cnt', 'sat', 'flex',
                            'theory'], rotation=35, ha='right')
        ax.set_title(f'{fam} (withheld; G5 only)' if fam in withheld
                     else fam)
        if fam == FAMILY_ORDER[0]:
            ax.set_ylabel('Brier score (lower is better)')
        ax.legend(frameon=False)
    # overall Brier by predictor as a footnote panel
    lines = []
    for p in predictors:
        vals = [stats_out.get(f'{fam}|{m}|{p}', 0.0)
                for fam in FAMILY_ORDER for m in lock.get('models', {})]
        lines.append(f'{p:13s} mean Brier = {np.mean(vals):.4f}')
    fig.text(0.01, -0.02, 'Overall (all families/models): ' + '; '.join(lines),
             va='top', family='monospace', fontsize=7)
    fig.suptitle('Frozen predictor Brier by family and model (confirmation)',
                 y=1.0)
    fig.tight_layout()
    _save(fig, folder, 'fig2_predictor_brier')
    return dict(cells=cells, aggregated=stats_out)


def fig_curves(rows, lock, folder):
    """Observed activation curves vs frozen predictions by family/model."""
    by_id = {w['world_id']: w for w in experiments.make_confirmation_worlds()}
    sizes = list(design.CURVE_SIZES)
    curves = {}
    for fam in FAMILY_ORDER:
        for model in sorted(lock.get('models', {})):
            obs = {}
            for k in sizes:
                vals = [float(r.get('reconstructed_correct', 0))
                        for r in rows
                        if r.get('status') == 'ok'
                        and r.get('family') == fam
                        and r.get('model') == model
                        and r.get('condition') == f'act_{k}']
                if vals:
                    obs[k] = (float(np.mean(vals)), float(np.std(vals)),
                              len(vals))
            curves[(fam, model)] = obs
    fig, axes = plt.subplots(2, len(FAMILY_ORDER), figsize=(16.0, 6.4),
                             sharey=True)
    withheld = set(f for f, role in lock.get('family_roles', {}).items()
                   if role == 'withheld')
    for ci, fam in enumerate(FAMILY_ORDER):
        models = sorted(lock.get('models', {}))
        ax = axes[0, ci]
        for model in models:
            obs = curves[(fam, model)]
            ks = [k for k in sizes if k in obs]
            means = [obs[k][0] for k in ks]
            sems = [obs[k][1] / math.sqrt(obs[k][2]) for k in ks]
            ax.errorbar(ks, means, yerr=1.96 * np.array(sems), fmt='o-',
                        ms=4, lw=1.5, capsize=2,
                        label=f'{model} observed')
        ax.set_title(f'{fam} (withheld; G5 only): observed activation curves'
                     if fam in withheld else
                     f'{fam}: observed activation curves')
        ax.set_xlabel('activated prefix size k')
        if ci == 0:
            ax.set_ylabel('exact success')
        ax.legend(frameon=False)
        ax.set_ylim(-0.05, 1.08)
        # predictions panel: pooled over models per family for clarity
        axp = axes[1, ci]
        # average frozen predictions across worlds/models at each k
        for p, color in (('theory', COLORS['theory']),
                         ('saturation', COLORS['saturation']),
                         ('length_count', COLORS['length_count'])):
            preds = []
            for k in sizes:
                vals = []
                for w in experiments.make_confirmation_worlds():
                    if w['family'] != fam:
                        continue
                    pw = worlds.public_world(w)
                    ids = features.activation_prefix(pw, k)
                    f = features.public_features(pw, ids)
                    for model in sorted(lock.get('models', {})):
                        vals.append(theory.predict_named(
                            p, lock['predictor_params'][p], f, model))
                preds.append(float(np.mean(vals)) if vals else float('nan'))
            axp.plot(sizes, preds, '-o', ms=3.5, lw=1.5, color=color,
                     label=f'{p} prediction')
        # pooled observed mean
        pooled = []
        for k in sizes:
            vals = [float(r.get('reconstructed_correct', 0))
                    for r in rows
                    if r.get('status') == 'ok'
                    and r.get('family') == fam
                    and r.get('condition') == f'act_{k}']
            pooled.append(float(np.mean(vals)) if vals else float('nan'))
        axp.plot(sizes, pooled, 'k--s', ms=3.5, lw=1.2,
                 label='observed (pooled models)')
        axp.set_ylim(-0.05, 1.08)
        axp.set_xlabel('activated prefix size k')
        axp.set_title(f'{fam} (withheld; G5 only): frozen predictions vs observation'
                      if fam in withheld else
                      f'{fam}: frozen predictions vs observation')
        if ci == 0:
            axp.set_ylabel('exact success')
        axp.legend(frameon=False, fontsize=7)
    fig.suptitle('Activation curves: frozen theory/comparators and '
                 'confirmation observation', y=1.0)
    fig.tight_layout()
    _save(fig, folder, 'fig3_activation_curves')
    return {f'{fam}|{model}': {str(k): v for k, v in curves[(fam, model)].items()}
            for fam in FAMILY_ORDER for model in sorted(lock.get('models', {}))}


def fig_interventions(rows, lock, folder):
    """Matched-count near/far/neutral and core/competing interventions."""
    data = {}
    for fam in FAMILY_ORDER:
        for cond_kind in ('near', 'far', 'neutral'):
            for k in SIZES:
                vals = [float(r.get('reconstructed_correct', 0))
                        for r in rows if r.get('status') == 'ok'
                        and r.get('family') == fam
                        and r.get('condition') == f'{cond_kind}_{k}']
                if vals:
                    data[(fam, cond_kind, k)] = (float(np.mean(vals)), len(vals))
    fig, axes = plt.subplots(1, 4, figsize=(13.2, 3.6), sharey=True)
    withheld = set(f for f, role in lock.get('family_roles', {}).items()
                   if role == 'withheld')
    for ax, fam in zip(axes, FAMILY_ORDER):
        for kind in ('near', 'far', 'neutral'):
            ks = [k for k in SIZES if (fam, kind, k) in data]
            vals = [data[(fam, kind, k)][0] for k in ks]
            ax.plot(ks, vals, '-o', ms=4, lw=1.4, color=COLORS[kind],
                    label=kind)
        # diagnostic core and incorrect means
        core = [float(r.get('reconstructed_correct', 0)) for r in rows
                if r.get('status') == 'ok' and r.get('family') == fam
                and r.get('condition') == 'core']
        bad = [float(r.get('reconstructed_correct', 0)) for r in rows
               if r.get('status') == 'ok' and r.get('family') == fam
               and r.get('condition') == 'incorrect_1']
        if core:
            ax.axhline(float(np.mean(core)), color='#9e9e9e', ls=':',
                       lw=1, label=f'core ({np.mean(core):.2f})')
        if bad:
            ax.axhline(float(np.mean(bad)), color='#b279a2', ls='-.',
                       lw=1, label=f'incorrect_1 ({np.mean(bad):.2f})')
        ax.set_title(f'{fam} (withheld; G5 only)' if fam in withheld
                     else f'{fam}')
        ax.set_xlabel('added items k (same fixed core)')
        if fam == FAMILY_ORDER[0]:
            ax.set_ylabel('exact success')
        ax.legend(frameon=False, fontsize=7)
        ax.set_ylim(0.3, 1.03)
    fig.suptitle('Matched-count interventions: valid near/far rules and '
                 'length-matched neutral fillers', y=1.02)
    fig.tight_layout()
    _save(fig, folder, 'fig4_interventions')
    return {f'{f}|{kind}|{k}': v[0] for (f, kind, k), v in data.items()}


def fig_policy(rows, lock, folder):
    """Policy vs frozen baselines and matched-cardinality baselines."""
    conditions = ['baseline_none', 'baseline_full', 'baseline_full_raw',
                  'baseline_random', 'baseline_first_k', 'baseline_semantic',
                  'baseline_mmr', 'baseline_learned_reranker',
                  'matched_random', 'matched_first_k', 'matched_semantic',
                  'matched_mmr', 'matched_learned_reranker']
    def wmean(cond, fam=None, model=None):
        acc = defaultdict(list)
        for r in rows:
            if r.get('status') != 'ok' or r.get('condition') != cond:
                continue
            if fam and r.get('family') != fam:
                continue
            if model and r.get('model') != model:
                continue
            acc[r['world_id']].append(float(r.get('reconstructed_correct', 0)))
        return {w: float(np.mean(v)) for w, v in acc.items()}
    pol = wmean('policy_chosen')
    labels, means, lows, highs = [], [], [], []
    for cond in conditions:
        base = wmean(cond)
        diffs = {w: pol[w] - base[w] for w in set(pol) & set(base)}
        if not diffs:
            continue
        m, lo, hi = _bootstrap_ci(list(diffs.values()), seed=11)
        labels.append(cond.replace('baseline_', '').replace('matched_', 'm:'))
        means.append(m); lows.append(lo); highs.append(hi)
    fig, ax = plt.subplots(figsize=(7.6, 4.6))
    y = np.arange(len(labels))[::-1]
    ax.errorbar(means, y, xerr=[np.array(means) - np.array(lows),
                                np.array(highs) - np.array(means)],
                fmt='o', color=COLORS['policy'], capsize=3)
    ax.axvline(0, color='0.3', lw=1)
    ax.axvline(0.03, color='#e45756', ls='--', lw=1.2,
               label='preregistered G4 threshold +0.03')
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8)
    ax.set_xlabel('policy_chosen - baseline exact success (paired worlds)')
    ax.set_title('Autonomous policy vs frozen baselines (confirmation)')
    ax.legend(frameon=False)
    _save(fig, folder, 'fig5_policy_vs_baselines')
    return {lab: dict(mean=m, low=lo, high=hi)
            for lab, m, lo, hi in zip(labels, means, lows, highs)}


def fig_transfer(gates, folder):
    """G5 transfer cells: G2 relative Brier and G4 policy accuracy diff."""
    g5 = gates['G5']
    cells = g5.get('cells', {})
    if not cells:
        return None
    fams = FAMILY_ORDER
    models = sorted({k.split(':', 1)[1] for k in cells})
    mat2 = np.full((len(fams), len(models)), np.nan)
    mat4 = np.full((len(fams), len(models)), np.nan)
    for fi, fam in enumerate(fams):
        for mi, model in enumerate(models):
            c = cells.get(f'{fam}:{model}')
            if not c:
                continue
            if c['g2'].get('mean') is not None:
                mat2[fi, mi] = c['g2']['mean']
            if c['g4'].get('mean') is not None:
                mat4[fi, mi] = c['g4']['mean']
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.6))
    for ax, mat, title in ((axes[0], mat2, 'G2 relative Brier improvement'),
                           (axes[1], mat4, 'G4 policy accuracy difference')):
        im = ax.imshow(mat, cmap='RdYlGn', vmin=-0.3, vmax=0.3)
        ax.set_xticks(range(len(models)))
        ax.set_xticklabels(models)
        ax.set_yticks(range(len(fams)))
        ax.set_yticklabels(fams)
        ax.set_title(title)
        for i in range(len(fams)):
            for j in range(len(models)):
                if not math.isnan(mat[i, j]):
                    ax.text(j, i, f'{mat[i, j]:+.3f}', ha='center',
                            va='center', fontsize=8)
        fig.colorbar(im, ax=ax, fraction=0.046)
    fig.suptitle('Held-out transfer by family and frozen model identity',
                 y=1.02)
    fig.tight_layout()
    _save(fig, folder, 'fig6_transfer_cells')
    return dict(g2=mat2.tolist(), g4=mat4.tolist(),
                families=fams, models=models)


def fig_curve_shapes(gates, folder):
    g6 = gates['G6']
    shapes = g6.get('shapes', {}).get('cells', {})
    counts = g6.get('shapes', {}).get('counts', {})
    if not shapes:
        return None
    order = {'monotone': 0, 'plateau': 1, 'nonmonotone': 2, 'ambiguous': 3}
    items = sorted(shapes.items(),
                   key=lambda kv: (order.get(kv[1]['shape'], 9), kv[0]))
    fig, ax = plt.subplots(figsize=(8.8, 3.8))
    for idx, (key, cell) in enumerate(items):
        curve = {int(k): v for k, v in cell['curve'].items()}
        ks = sorted(curve)
        ax.plot([k + idx * 0.08 for k in ks], [curve[k] for k in ks],
                '-', lw=0.8, alpha=0.65)
    ax.set_xlabel('activated prefix size k (cells horizontally jittered)')
    ax.set_ylabel('observed exact success')
    ax.set_title('Observed activation curve shapes across world x model cells '
                 f'(counts: {counts})')
    _save(fig, folder, 'fig7_curve_shapes')
    return counts


def main(run_id='conf-02'):
    _style()
    pub = protocol.public_run_dir(run_id)
    lock = protocol.read_json(pub / 'lock.json')
    gates = protocol.read_json(pub / 'gates.json')
    rows, by_id, audit = _load_rows(run_id, lock)
    folder = pub / 'figures'
    summary = dict(run_id=run_id, audit=audit, figures=[])
    fig_gates(gates, folder)
    summary['figures'].append('fig1_primary_contrasts')
    fig_predictor_metrics(rows, lock, folder)
    summary['figures'].append('fig2_predictor_brier')
    fig_curves(rows, lock, folder)
    summary['figures'].append('fig3_activation_curves')
    fig_interventions(rows, lock, folder)
    summary['figures'].append('fig4_interventions')
    fig_policy(rows, lock, folder)
    summary['figures'].append('fig5_policy_vs_baselines')
    fig_transfer(gates, folder)
    summary['figures'].append('fig6_transfer_cells')
    fig_curve_shapes(gates, folder)
    summary['figures'].append('fig7_curve_shapes')
    protocol.write_json(folder / 'figure_index.json', summary)
    print('figures written to', folder)
    print(json.dumps(summary, indent=2)[:2000])


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'conf-02')
