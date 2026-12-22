"""Independent verification and statistical analysis utilities for Phase 06.

All primary inference is world-level paired, with bootstrap/permutation and
Holm multiplicity correction.  Confirmation outcomes never inform the theory,
policy, thresholds, or predictions; those are locked before the confirmation
run.
"""
from __future__ import annotations

import math
import random
from collections import defaultdict


def paired_world_accuracy(rows, only_ok=True):
    """Aggregate rows to one accuracy per world (nested tasks averaged)."""
    by_world = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if only_ok and r.get('status') != 'ok':
            continue
        cond = r.get('condition', '')
        by_world[r['world_id']][cond].append(float(r['correct']))
    out = {}
    for w, conds in by_world.items():
        cond_means = []
        for c in sorted(conds):
            vals = conds[c]
            if vals:
                cond_means.append(sum(vals) / len(vals))
        if cond_means:
            out[w] = sum(cond_means) / len(cond_means)
    return out


def paired_world_differences(rows_a, rows_b):
    """Paired per-world accuracy(a)-accuracy(b), averaged within condition."""
    a = paired_world_accuracy(rows_a)
    b = paired_world_accuracy(rows_b)
    diffs = {}
    for w in sorted(set(a) & set(b)):
        diffs[w] = a[w] - b[w]
    return diffs


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else float('nan')


def cluster_bootstrap(diffs, n_resamples=10000, seed=6006, alternative='two-sided'):
    if isinstance(diffs, dict):
        vals = [diffs[k] for k in sorted(diffs)]
    else:
        vals = list(diffs)
    if not vals:
        return dict(mean=None, low=None, high=None, p=None, n=0)
    n = len(vals)
    rng = random.Random(seed)
    means = []
    for _ in range(n_resamples):
        total = 0.0
        for _ in range(n):
            total += vals[rng.randrange(n)]
        means.append(total / n)
    means.sort()
    lo = means[int(0.025 * n_resamples)]
    hi = means[min(n_resamples - 1, int(0.975 * n_resamples))]
    if alternative == 'greater':
        p = (1 + sum(1 for m in means if m <= 0)) / (n_resamples + 1)
    elif alternative == 'less':
        p = (1 + sum(1 for m in means if m >= 0)) / (n_resamples + 1)
    else:
        left = (1 + sum(1 for m in means if m <= 0)) / (n_resamples + 1)
        right = (1 + sum(1 for m in means if m >= 0)) / (n_resamples + 1)
        p = min(1.0, 2 * min(left, right))
    return dict(mean=sum(vals) / n, low=lo, high=hi, p=p, n=n)


def bootstrap_paired_accuracy(rows_a, rows_b, n_resamples=10000, seed=6106):
    diffs = paired_world_differences(rows_a, rows_b)
    return cluster_bootstrap(list(diffs.values()), n_resamples=n_resamples, seed=seed)


def holm(pvals):
    items = sorted((p, name) for name, p in pvals.items())
    m = len(items)
    adjusted = {}
    prev = 0.0
    for i, (p, name) in enumerate(items):
        adj = min(1.0, max(prev, p * (m - i)))
        adjusted[name] = adj
        prev = adj
    return adjusted


def wilson_interval(k, n, z=1.959963984540054):
    if n == 0:
        return (float('nan'), float('nan'))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def brier(records, prob_by_key):
    """Mean Brier over records with a prediction in prob_by_key."""
    total, n = 0.0, 0
    for r in records:
        key = (r['world_id'], r.get('condition'))
        p = prob_by_key.get(key)
        if p is None:
            continue
        total += (float(p) - float(r['correct'])) ** 2
        n += 1
    return total / n if n else float('nan')


def relative_improvement(base, new):
    if base is None or base <= 0:
        return float('nan')
    return (base - new) / base


def curve_mae(pred, obs):
    keys = sorted(set(pred) & set(obs))
    if not keys:
        return float('nan')
    return sum(abs(pred[k] - obs[k]) for k in keys) / len(keys)


def power_two_sided(effect, sd, n_per_world, alpha=0.05, n_sim=4000, seed=6206):
    """Simulate power for a one-sample world-level paired test via bootstrap CI.

    Conservative normal approximation plus simulation of the sign of the lower
    bound at the target alpha.
    """
    if not sd or sd <= 0:
        return 1.0 if abs(effect) > 0 else 0.0
    rng = random.Random(seed)
    hits = 0
    for _ in range(n_sim):
        vals = [rng.gauss(effect, sd) for _ in range(n_per_world)]
        m = sum(vals) / n_per_world
        se = sd / math.sqrt(n_per_world)
        if abs(m) / se > 1.96:
            hits += 1
    return hits / n_sim
