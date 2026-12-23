"""Compact predictive theories and strong frozen comparators for Phase 06.

The theory is a small logistic model over deployment-visible public features.
All fitting functions take development rows only; no confirmation labels are
ever read here.
"""
from __future__ import annotations

import math

# Compact activation law selected on routing+arithmetic+conversion development
# worlds only (withheld chain_conversion family never used for fitting or
# selection):
#   * coverage       -- fraction of required task cases/pairs covered by
#                       applicable active rules (or weighted-path connectivity
#                       for graph; single-step coverage for conversion)
#   * family dummies -- task-structure intercept (conversion is reference)
#   * model_claude   -- frozen model identity shift
#   * mean_tokens    -- per-active-item load / composition burden
#   * notes_fraction -- fraction of activated items that are non-operational
#                       filler/neutral material (dilution/context interference)
# The law is intentionally compact (six active terms) and is frozen before
# confirmation.  No answers, core labels, or target-task feedback are inputs.
COMPACT_FEATURES = [
    'coverage',
    'family_routing',
    'family_arithmetic',
    'model_claude',
    'mean_tokens',
    'notes_fraction',
]

ADDITIVE_FEATURES = ['n_active', 'log_tokens', 'model_claude']
LENGTH_COUNT_FEATURES = ['log_tokens', 'n_rules_or_edges', 'n_notes', 'model_claude']
SATURATION_FEATURES = ['sat_active', 'coverage', 'model_claude']
FLEXIBLE_FEATURES = [
    'n_active', 'n_active_norm', 'total_tokens', 'log_tokens', 'mean_tokens',
    'n_rules_or_edges', 'n_notes', 'n_relevant', 'n_applicable', 'n_near_false',
    'n_far_false', 'n_onpath', 'n_offpath', 'coverage',
    'match_fraction', 'near_fraction', 'far_fraction', 'ambiguity_norm',
    'first_relevant', 'first_relevant_pos', 'sat_active', 'notes_fraction',
    'known_incorrect_present', 'family_routing', 'family_arithmetic',
    'family_conversion', 'family_chain_conversion', 'family_graph',
    'model_claude',
]


def sigmoid(z):
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def make_feature_row(features, model_name=None):
    row = {k: float(v) for k, v in features.items()}
    row['model_claude'] = 1.0 if model_name == 'Claude-5-opus' else 0.0
    return row


def predict(params, features, keys):
    z = float(params.get('intercept', 0.0))
    for k in keys:
        z += float(params.get(k, 0.0)) * float(features.get(k, 0.0))
    return sigmoid(max(-40.0, min(40.0, z)))


def _stats(rows, keys):
    stats = {}
    for k in keys:
        vals = [float(r.get(k, 0.0)) for r in rows]
        m = sum(vals) / len(vals) if vals else 0.0
        var = sum((v - m) ** 2 for v in vals) / len(vals) if vals else 0.0
        stats[k] = (m, math.sqrt(var) if var > 0 else 1.0)
    return stats


def fit_logistic(rows, keys, l2=1.0, steps=800, lr=0.25):
    """Deterministic L2-regularized logistic fit on standardized columns.

    Returns raw-coordinate parameters so predict() uses feature coordinates.
    """
    if not rows:
        return {'intercept': 0.0, '_keys': list(keys)}
    stats = _stats([r['features'] for r in rows], keys)
    X = [[(float(r['features'].get(k, 0.0)) - stats[k][0]) / stats[k][1]
          for k in keys] for r in rows]
    y = [float(r['y']) for r in rows]
    w = [0.0] * len(keys)
    b = 0.0
    n = len(rows)
    for _ in range(steps):
        gb = 0.0
        gw = [0.0] * len(w)
        for xi, yi in zip(X, y):
            z = b + sum(wj * xj for wj, xj in zip(w, xi))
            p = sigmoid(max(-40.0, min(40.0, z)))
            err = p - yi
            gb += err
            for j in range(len(w)):
                gw[j] += err * xi[j]
        b -= lr * gb / n
        for j in range(len(w)):
            gw[j] = gw[j] / n + l2 * w[j] / n
            w[j] -= lr * gw[j]
    params = {'intercept': b}
    for k, wj in zip(keys, w):
        m, sd = stats[k]
        params[k] = wj / sd
        params['intercept'] -= wj * m / sd
    params['_keys'] = list(keys)
    return params


KEYMAP = {
    'theory': COMPACT_FEATURES,
    'additive': ADDITIVE_FEATURES,
    'length_count': LENGTH_COUNT_FEATURES,
    'saturation': SATURATION_FEATURES,
    'flexible': FLEXIBLE_FEATURES,
}


def fit_predictor(rows, name):
    if name == 'constant':
        y = [float(r['y']) for r in rows]
        return {'intercept': (sum(y) / len(y)) if y else 0.5, '_keys': []}
    keys = KEYMAP[name]
    return fit_logistic(rows, keys, l2=0.5 if name == 'flexible' else 1.0)


def predict_named(name, params, features, model_name=None):
    row = make_feature_row(features, model_name)
    if name == 'constant':
        return float(params.get('intercept', 0.5))
    keys = KEYMAP[name]
    return predict(params, row, keys)


def brier(prob, y):
    return (float(prob) - float(y)) ** 2


def curve_mae(preds, actuals):
    if not preds:
        return float('nan')
    return sum(abs(p - a) for p, a in zip(preds, actuals)) / len(preds)
