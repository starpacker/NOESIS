"""Generate Phase 05B figures from the sanitized public evidence bundle."""
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / 'results/phase05b/evidence'
FIG = EV / 'figures'


def load(rel):
    with open(EV / rel, 'r', encoding='utf-8') as f:
        return json.load(f)


def style():
    plt.rcParams.update({
        'font.size': 9,
        'axes.titlesize': 10,
        'axes.labelsize': 9,
        'legend.fontsize': 8,
        'xtick.labelsize': 8,
        'ytick.labelsize': 8,
        'axes.grid': True,
        'grid.alpha': 0.25,
        'axes.spines.top': False,
        'axes.spines.right': False,
        'figure.dpi': 160,
    })


def save(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / f'{name}.png', bbox_inches='tight')
    fig.savefig(FIG / f'{name}.pdf', bbox_inches='tight')
    plt.close(fig)


def b1():
    pred = load('b1/prediction.json')
    analysis = load('b1/analysis.json')['analysis']
    curve = pred['curve']
    k = np.array([r['k'] for r in curve])
    p = np.array([r['pred'] for r in curve])
    lo = np.array([r['lo'] for r in curve])
    hi = np.array([r['hi'] for r in curve])
    naive = {r['k']: r['naive'] for r in pred['naive']}
    nv = np.array([naive[x] for x in k])
    meas = analysis['measured']
    all_m = np.array([meas[str(x)]['all'] for x in k])
    ver_m = np.array([meas[str(x)]['ver'] for x in k])
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.fill_between(k, lo, hi, color='#4c78a8', alpha=0.18,
                    label='predicted 95% cluster-bootstrap interval')
    ax.plot(k, p, '-o', color='#4c78a8', lw=2, ms=4,
            label='pre-locked predicted curve')
    ax.plot(k, nv, '--s', color='#9e9e9e', lw=1.4, ms=3.5,
            label='naive linear baseline')
    ax.plot(k, all_m, '-^', color='#f58518', lw=1.6, ms=4.5,
            label='measured (all confirmatory tasks)')
    ax.plot(k, ver_m, ':v', color='#54a24b', lw=1.2, ms=4,
            label='measured (verification split)')
    ax.axvline(3, color='#54a24b', ls=':', lw=1, alpha=0.8)
    ax.set_xlabel('retained units k (library size)')
    ax.set_ylabel('pass rate')
    ax.set_title('B1: pre-locked forgetting-benefit curve vs live measurements')
    ax.set_xticks(k)
    ax.set_ylim(-0.02, 1.05)
    ax.legend(loc='upper right', frameon=True, framealpha=0.9)
    mae = analysis['mae']
    ax.text(0.02, 0.97,
            f"MAE pred={mae['pred']:.3f} vs naive={mae['naive']:.3f}\n"
            f"improvement={mae['improvement']:.3f} "
            f"[{mae['improvement_lo']:.3f}, {mae['improvement_hi']:.3f}]\n"
            f"peak k={analysis['regret']['pred_peak']} / "
            f"verification peak k={analysis['regret']['ver_peak']}; "
            f"regret={analysis['regret']['pred_peak_vs_ver_peak']['point']:.3f}",
            transform=ax.transAxes, va='top', ha='left', fontsize=7.5,
            bbox=dict(boxstyle='round', fc='white', ec='0.8', alpha=0.9))
    save(fig, 'b1_forgetting_curve')


def b2():
    a = load('b2/analysis.json')
    order = ['full_loo', 'uniform', 'random', 'uncertainty', 'multi_fidelity',
             'decision_value']
    labels = ['full LOO', 'uniform', 'random', 'uncertainty', 'multi-fidelity',
              'decision-value']
    tokens = [a[x]['total_tokens'] for x in order]
    loss = [a[x]['loss_vs_reference']['mean'] for x in order]
    lo = [a[x]['loss_vs_reference']['lo'] for x in order]
    hi = [a[x]['loss_vs_reference']['hi'] for x in order]
    acc = [a[x]['accuracy'] for x in order]
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.8))
    x = np.arange(len(order))
    axes[0].bar(x, tokens, color=['#4c78a8', '#9e9e9e', '#9e9e9e', '#9e9e9e',
                                  '#9e9e9e', '#54a24b'])
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(labels, rotation=30, ha='right')
    axes[0].set_ylabel('total tokens (learning + evaluation)')
    axes[0].set_title('B2: token cost of each measurement strategy')
    for xi, t in zip(x, tokens):
        axes[0].text(xi, t + 500, f'{t/1000:.1f}k', ha='center', fontsize=7)
    axes[1].errorbar(x, loss, yerr=[np.array(loss) - np.array(lo),
                                    np.array(hi) - np.array(loss)],
                     fmt='o', color='#4c78a8', capsize=3)
    axes[1].axhline(0, color='0.4', lw=1)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(labels, rotation=30, ha='right')
    axes[1].set_ylabel('pass-rate loss vs high-budget reference')
    axes[1].set_title('B2: decision loss (negative = better than reference)')
    for xi, (l, ac) in enumerate(zip(loss, acc)):
        axes[1].text(xi, l - 0.012, f'acc={ac:.0%}', ha='center', fontsize=7)
    save(fig, 'b2_cost_frontier')

    # probe allocation heatmap
    cands = list(load('b2/labels.json')['labels'].keys())
    mat = np.array([[a[s]['probes'][c] for c in cands] for s in order])
    fig, ax = plt.subplots(figsize=(6.8, 3.4))
    im = ax.imshow(mat, aspect='auto', cmap='Blues')
    ax.set_xticks(np.arange(len(cands)))
    ax.set_xticklabels(cands)
    ax.set_yticks(np.arange(len(order)))
    ax.set_yticklabels(labels)
    ax.set_title('B2: probes per candidate (pairs, each pair = 2 calls)')
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            ax.text(j, i, str(mat[i, j]), ha='center', va='center', fontsize=7)
    fig.colorbar(im, ax=ax, shrink=0.8)
    save(fig, 'b2_probe_allocation')


def b3():
    a = load('b3/analysis.json')
    rates = a['rates']
    order = ['bare', 'retrieval', 'time_frequency', 'full_memory', 'autoskill',
             'equal_length', 'parent_family', 'parent_mod', 'joint', 'composite',
             'no_interaction', 'no_active_measurement', 'no_composition',
             'no_forgetting', 'noesis']
    labels = [c.replace('_', '-') for c in order]
    held = [rates[c]['held'] for c in order]
    seen = [rates[c]['seen'] for c in order]
    fig, ax = plt.subplots(figsize=(9.6, 4.2))
    x = np.arange(len(order))
    w = 0.38
    colors = ['#54a24b' if c == 'noesis' else '#4c78a8' for c in order]
    ax.bar(x - w / 2, held, w, label='heldout', color=colors)
    ax.bar(x + w / 2, seen, w, label='seen matched', color='#e3a25b')
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=40, ha='right')
    ax.set_ylabel('pass rate')
    ax.set_ylim(0, 1.12)
    ax.set_title('B3: compositional generalization, controls and ablations')
    ax.legend(loc='upper left')
    prim = a['primary']
    did = a['did']
    ax.text(0.99, 0.97,
            f"strongest control: {a['strongest_control']}\n"
            f"noesis - strongest = {prim['mean']:.3f} "
            f"[{prim['lo']:.3f}, {prim['hi']:.3f}]\n"
            f"DiD = {did['point']:.3f} [{did['lo']:.3f}, {did['hi']:.3f}]",
            transform=ax.transAxes, ha='right', va='top', fontsize=7.5,
            bbox=dict(boxstyle='round', fc='white', ec='0.8', alpha=0.9))
    save(fig, 'b3_compositional_generalization')


def b4():
    a4 = load('b4/seed8504_analysis.json')
    a5 = load('b4/seed8505_analysis.json')
    conds = ['continue', 'clear', 'periodic', 'local_active', 'noesis']
    labels = ['continue', 'clear', 'periodic', 'local-active', 'noesis']
    colors = {'continue': '#9e9e9e', 'clear': '#b279a2', 'periodic': '#f58518',
              'local_active': '#4c78a8', 'noesis': '#54a24b'}
    fig, axes = plt.subplots(1, 2, figsize=(10.0, 3.9), sharey=True)
    for ax, seed, analysis, title in [
            (axes[0], 8504, a4, 'drift seed 8504 (change at window 4)'),
            (axes[1], 8505, a5, 'no-change control seed 8505')]:
        w = np.arange(8)
        ref = analysis['reference'] if 'reference' in analysis else {
            str(i): analysis['nochange_degradation_vs_strongest']
            ['reference_by_window'][str(i)] for i in range(8)}
        ax.plot(w, [ref[str(i)] for i in w], 'k--', lw=1.4, label='reference')
        for c, lab in zip(conds, labels):
            entry = (analysis['conditions'][c] if 'conditions' in analysis
                     else analysis[c])
            vals = [r['pass_rate'] for r in entry['per_window']]
            ax.plot(w, vals, marker='o', ms=3.5, lw=1.3, color=colors[c],
                    label=lab)
        ax.axvline(3.5, color='0.5', ls=':', lw=1)
        ax.set_xlabel('window')
        ax.set_title(title)
        ax.set_xticks(w)
        ax.set_ylim(-0.04, 1.06)
    axes[0].set_ylabel('pass rate')
    axes[0].legend(loc='lower left', ncol=2, fontsize=7)
    save(fig, 'b4_drift_recovery')

    fig, ax = plt.subplots(figsize=(6.6, 3.4))
    x = np.arange(len(conds))
    w = 0.38
    cum4 = [(a4['conditions'][c] if 'conditions' in a4 else a4[c])['cumulative_loss']
            for c in conds]
    cum5 = [a5[c]['cumulative_loss'] for c in conds]
    ax.bar(x - w / 2, cum4, w, label='drift seed 8504', color='#4c78a8')
    ax.bar(x + w / 2, cum5, w, label='control seed 8505', color='#9e9e9e')
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=20, ha='right')
    ax.set_ylabel('cumulative pass-rate loss (lower is better)')
    ax.set_title('B4: cumulative loss vs per-window reference')
    ax.legend()
    ax.text(0.99, 0.97,
            f"seed8504 gates all={a4['gates']['all']}\n"
            f"improvement={a4['improvement_vs_strongest']['mean']:.3f} "
            f"[{a4['improvement_vs_strongest']['lo']:.3f}, "
            f"{a4['improvement_vs_strongest']['hi']:.3f}]",
            transform=ax.transAxes, ha='right', va='top', fontsize=7.5,
            bbox=dict(boxstyle='round', fc='white', ec='0.8', alpha=0.9))
    save(fig, 'b4_cumulative_loss')


def main():
    style()
    b1()
    b2()
    b3()
    b4()
    # Update checksums after figures are written.
    import hashlib
    checks = {}
    for p in sorted(EV.rglob('*')):
        if p.is_file() and p.name != 'checksums.json':
            h = hashlib.sha256()
            with open(p, 'rb') as f:
                for chunk in iter(lambda: f.read(1 << 20), b''):
                    h.update(chunk)
            checks[p.relative_to(EV).as_posix()] = h.hexdigest()
    with open(EV / 'checksums.json', 'w', encoding='utf-8') as f:
        json.dump(checks, f, indent=2, sort_keys=True)
        f.write('\n')
    print('figures written to', FIG)


if __name__ == '__main__':
    main()
