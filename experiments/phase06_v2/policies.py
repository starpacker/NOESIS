"""Autonomous activation policies and strong frozen baselines for Phase 06.

All policies consume only deployment-visible information: public task text,
public knowledge items (``world['knowledge']``) and public-derived features.
Evaluator labels, core ids, and answers are never passed in.
"""
from __future__ import annotations

import hashlib
import math
import random
import re

from experiments.phase06_v2 import worlds, experiments

from experiments.phase06_v2 import features, theory


def _token_set(text):
    return set(re.findall(r'[a-z0-9]+', str(text).lower()))


def _task_query(world):
    pt = world['public_task']
    return ' '.join([str(pt.get('text', '')), str(pt.get('family', '')),
                     str(pt.get('record', '')), str(pt.get('records', '')),
                     str(pt.get('start', '')), str(pt.get('goal', ''))])


def _clean_ids(world):
    """All public knowledge ids except explicitly marked known-incorrect items."""
    out = []
    for k in world['knowledge']:
        p = k.get('public', {})
        if p.get('kind') == 'incorrect':
            continue
        if 'known incorrect' in str(k.get('text', '')).lower():
            continue
        out.append(k['id'])
    return out


def policy_none(world):
    return []


def policy_full(world):
    return _clean_ids(world)


def policy_full_raw(world):
    return [k['id'] for k in world['knowledge']]


def policy_random(world, size):
    rng = random.Random(int(hashlib.sha256(world['world_id'].encode()).hexdigest()[:12], 16))
    ids = _clean_ids(world)
    return rng.sample(ids, min(size, len(ids)))


def policy_first_k(world, size):
    return _clean_ids(world)[:size]


def policy_semantic(world, size, reverse=False):
    q = _token_set(_task_query(world))
    scored = []
    for i, k in enumerate(world['knowledge']):
        p = k.get('public', {})
        if p.get('kind') == 'incorrect' or 'known incorrect' in str(k.get('text', '')).lower():
            continue
        t = _token_set(k['text'])
        sim = len(t & q) / (len(t | q) or 1)
        scored.append((-sim, i, k['id']))
    return [x[2] for x in sorted(scored)[:size]]


def policy_mmr(world, size, lam=0.7):
    q = _token_set(_task_query(world))
    remaining = []
    for i, k in enumerate(world['knowledge']):
        p = k.get('public', {})
        if p.get('kind') == 'incorrect' or 'known incorrect' in str(k.get('text', '')).lower():
            continue
        remaining.append((i, k))
    selected = []
    while remaining and len(selected) < size:
        best = None
        for idx, k in remaining:
            t = _token_set(k['text'])
            sim_q = len(t & q) / (len(t | q) or 1)
            if selected:
                sim_s = max(
                    len(t & _token_set(s['text'])) / (len(t | _token_set(s['text'])) or 1)
                    for s in selected
                )
            else:
                sim_s = 0.0
            score = lam * sim_q - (1 - lam) * sim_s
            cand = (-score, idx, k)
            if best is None or cand[:2] < best[:2]:
                best = cand
        remaining = [x for x in remaining if x[0] != best[1]]
        selected.append(best[2])
    return [k['id'] for k in selected]


ITEM_FEATURES = [
    'is_rule', 'is_edge', 'is_note', 'is_priority1', 'applicable',
    'near_false', 'far_false', 'public_onpath', 'token_overlap',
    'text_len_norm', 'is_incorrect_public', 'family_routing',
    'family_arithmetic', 'family_conversion', 'family_chain_conversion',
    'family_graph',
]


def item_features(world, item):
    pt = world['public_task']
    fam = world['family']
    p = item.get('public', {})
    text = item.get('text', '')
    q = _token_set(_task_query(world))
    t = _token_set(text)
    records = features._target_records(world)
    f = {k: 0.0 for k in ITEM_FEATURES}
    f['token_overlap'] = len(t & q)
    f['text_len_norm'] = len(text) / 100.0
    f['is_incorrect_public'] = 1.0 if (p.get('kind') == 'incorrect'
                                       or 'known incorrect' in text.lower()) else 0.0
    f['is_note'] = 1.0 if p.get('kind') == 'note' else 0.0
    f['is_rule'] = 1.0 if p.get('kind') == 'rule' else 0.0
    f['is_edge'] = 1.0 if p.get('kind') == 'edge' else 0.0
    f['family_routing'] = 1.0 if fam == 'routing' else 0.0
    f['family_arithmetic'] = 1.0 if fam == 'arithmetic' else 0.0
    f['family_conversion'] = 1.0 if fam == 'conversion' else 0.0
    f['family_chain_conversion'] = 1.0 if fam == 'chain_conversion' else 0.0
    f['family_graph'] = 1.0 if fam == 'graph' else 0.0
    if p.get('kind') == 'rule':
        cond = p.get('condition', ())
        if fam == 'routing':
            f['applicable'] = 1.0 if any(features.condition_matches(cond, r) for r in records) else 0.0
            f['is_priority1'] = 1.0 if p.get('priority') == 1 else 0.0
            if not f['applicable'] and records:
                fail = features._failing_literals(cond, records[0])
                f['near_false'] = 1.0 if fail == 1 else 0.0
                f['far_false'] = 1.0 if fail >= 2 else 0.0
        elif fam == 'arithmetic':
            rec = records[0] if records else {}
            f['applicable'] = 1.0 if features.condition_matches(cond, rec) else 0.0
            if not f['applicable'] and rec:
                fail = features._failing_literals(cond, rec)
                f['near_false'] = 1.0 if fail == 1 else 0.0
                f['far_false'] = 1.0 if fail >= 2 else 0.0
        elif fam in ('conversion', 'chain_conversion'):
            if fam == 'conversion':
                pairs = [(pt.get('src_unit'), pt.get('dst_unit'))]
            else:
                pairs = [(st.get('src_unit'), st.get('dst_unit'))
                         for st in pt.get('steps', [])]
            pair_set = set(pairs)
            key = (p.get('src_unit'), p.get('dst_unit'))
            if key in pair_set:
                f['applicable'] = 1.0
                f['is_priority1'] = 1.0 if p.get('priority') == 1 else 0.0
            else:
                shared = max([int(key[0] == s) + int(key[1] == t)
                              for s, t in pair_set] or [0])
                f['near_false'] = 1.0 if shared == 1 else 0.0
                f['far_false'] = 1.0 if shared == 0 else 0.0
    elif p.get('kind') == 'edge' or p.get('kind') == 'incorrect':
        # public on-shortest-path membership computed from public library only
        edge = p.get('edge')
        if edge and len(edge) == 2:
            usable = []
            for k2 in world['knowledge']:
                pp = k2.get('public', {})
                if (pp.get('kind') == 'edge' and len(pp.get('edge', [])) == 2
                        and 'known incorrect' not in str(k2.get('text', '')).lower()):
                    usable.append((pp['edge'][0], pp['edge'][1],
                                   int(pp.get('weight', 1))))
            start, goal = pt.get('start'), pt.get('goal')
            d_from = features._fwd_dist(usable, start)
            d_to = features._rev_dist(usable, goal)
            inf = 10**12
            D = d_from.get(goal, inf)
            w = int(p.get('weight', 1))
            if D < inf and d_from.get(edge[0], inf) + w + d_to.get(edge[1], inf) == D:
                f['public_onpath'] = 1.0
                f['applicable'] = 1.0
    return f


def fit_reranker(dev_worlds):
    """Fit an item-level logistic reranker on development-world core labels.

    This is a development-time fitting routine only.  At deployment the
    learned reranker baseline receives only public item features; it never sees
    development labels or evaluator fields.
    """
    keys = ITEM_FEATURES
    rows = []
    fit_families = experiments.FIT_FAMILIES
    for w in dev_worlds:
        if w['family'] not in fit_families:
            continue
        pw = worlds.public_world(w)
        core = set(w['core_ids'])
        for it in pw['knowledge']:
            rows.append({'x': item_features(pw, it), 'y': 1.0 if it['id'] in core else 0.0})
    if not rows:
        return {'intercept': 0.0, **{k: 0.0 for k in keys}}
    # standardize then fit logistic
    stats = {}
    for k in keys:
        vals = [r['x'][k] for r in rows]
        m = sum(vals) / len(vals)
        var = sum((v - m) ** 2 for v in vals) / len(vals)
        stats[k] = (m, math.sqrt(var) if var > 0 else 1.0)
    X = [[(r['x'][k] - stats[k][0]) / stats[k][1] for k in keys] for r in rows]
    y = [r['y'] for r in rows]
    w = [0.0] * len(keys)
    b = 0.0
    lr = 0.3
    l2 = 0.5
    n = len(rows)
    for _ in range(600):
        gb = 0.0
        gw = [0.0] * len(keys)
        for xi, yi in zip(X, y):
            z = b + sum(a * c for a, c in zip(w, xi))
            p = theory.sigmoid(max(-40, min(40, z)))
            err = p - yi
            gb += err
            for j in range(len(keys)):
                gw[j] += err * xi[j]
        b -= lr * gb / n
        for j in range(len(keys)):
            gw[j] = gw[j] / n + l2 * w[j] / n
            w[j] -= lr * gw[j]
    params = {'intercept': b}
    for k, wj in zip(keys, w):
        m, sd = stats[k]
        params[k] = wj / sd
        params['intercept'] -= wj * m / sd
    return params


def policy_learned_reranker(world, size, weights):
    scored = []
    for i, k in enumerate(world['knowledge']):
        p = k.get('public', {})
        if p.get('kind') == 'incorrect' or 'known incorrect' in str(k.get('text', '')).lower():
            continue
        f = item_features(world, k)
        z = float(weights.get('intercept', 0.0))
        for kk in ITEM_FEATURES:
            z += float(weights.get(kk, 0.0)) * f[kk]
        prob = theory.sigmoid(max(-40, min(40, z)))
        scored.append((-prob, i, k['id']))
    return [x[2] for x in sorted(scored)[:size]]


def policy_theory(world, cfg):
    """Choose an activation subset using the frozen compact predictive theory.

    Candidate subsets are deterministic public-ranking prefixes over every
    cardinality 0..n.  The policy scores each candidate with the frozen theory
    and selects the smallest prefix whose predicted success is within the
    preregistered near-optimal tolerance of the best predicted prefix (ties
    toward smaller).  With no tolerance it chooses the argmax.  An optional
    abstention threshold returns the empty subset when predicted success is
    low.  It never sees answers, core ids, or evaluator labels.
    """
    params = cfg['theory_params']
    model_name = cfg.get('model_name')
    ranked = features.public_rank_ids(world)
    clean = [i for i in ranked if i in set(_clean_ids(world))]
    n = len(clean)
    sizes = cfg.get('candidate_sizes')
    if sizes is None:
        sizes = list(range(n + 1))
    else:
        sizes = set(sizes)
        sizes.update([0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 32,
                      min(48, n), n])
        sizes = sorted(s for s in sizes if 0 <= s <= n)
    preds = {}
    for s in sizes:
        subset = clean[:s]
        f = features.public_features(world, subset)
        preds[s] = theory.predict_named('theory', params, f, model_name)
    if not preds:
        return []
    best_s = max(preds, key=lambda s: (preds[s], -s))
    tolerance = cfg.get('near_tolerance')
    if tolerance is None:
        chosen_s = best_s
    else:
        cutoff = preds[best_s] - float(tolerance)
        chosen_s = min(s for s in preds if preds[s] >= cutoff)
    chosen = list(clean[:chosen_s])
    # hard safety: never include a publicly marked known-incorrect item
    chosen = [i for i in chosen if i in set(_clean_ids(world))]
    abstain = cfg.get('abstain_below')
    if abstain is not None and chosen:
        p_chosen = preds.get(chosen_s)
        if p_chosen is None:
            p_chosen = theory.predict_named(
                'theory', params, features.public_features(world, chosen), model_name)
        if p_chosen < abstain:
            return []
    return chosen


def choose_policy(name, world, cfg=None):
    cfg = cfg or {}
    size = cfg.get('size', 8)
    if name == 'none':
        return policy_none(world)
    if name == 'full':
        return policy_full(world)
    if name == 'full_raw':
        return policy_full_raw(world)
    if name == 'random':
        return policy_random(world, size)
    if name == 'first_k':
        return policy_first_k(world, size)
    if name == 'semantic':
        return policy_semantic(world, size)
    if name == 'mmr':
        return policy_mmr(world, size)
    if name == 'learned_reranker':
        return policy_learned_reranker(world, size, cfg.get('reranker_weights', {}))
    if name == 'theory':
        return policy_theory(world, cfg)
    raise ValueError('unknown policy: ' + name)


BASE_POLICIES = ['none', 'full', 'full_raw', 'random', 'first_k', 'semantic', 'mmr',
                 'learned_reranker']
ALL_POLICIES = BASE_POLICIES + ['theory']
