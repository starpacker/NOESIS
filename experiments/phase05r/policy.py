"""Policy functions for the Phase 05R R2 zero-probe challenge.

The policy is deliberately blind to candidate provenance: it only sees each
candidate's anonymous id, independent tie key, and visible historical counts
(neg/zero/pos) plus the observations already revealed to it.  It never reads
old candidate names, kinds, answers, hidden required fields, generation order,
or preset signs.  The legacy fixed-prior control is the only strategy that may
receive an explicit prior category map.
"""
from __future__ import annotations

import math
import random

from src.evolution import controller

STRATEGIES = ['prior_only', 'uniform', 'random', 'uncertainty',
              'fixed_prior_early_stop', 'two_step_voi']
BUDGETS = [0, 4, 8, 16, 32]
MAX_PROBES_PER_CANDIDATE = 4


def observed_counts(candidate):
    """Dirichlet(1,1,1) counts from visible history and revealed deltas.

    Order is [negative, tie/zero, positive], matching controller.mean's
    (a[2]-a[0])/sum(a) convention.
    """
    hist = candidate.get('history') or {}
    neg = int(hist.get('neg', 0))
    zero = int(hist.get('zero', 0))
    pos = int(hist.get('pos', 0))
    for d in candidate.get('revealed') or []:
        if d == 1:
            pos += 1
        elif d == -1:
            neg += 1
        elif d == 0:
            zero += 1
        else:
            raise ValueError('delta outside {-1,0,1}')
    return [neg + 1, zero + 1, pos + 1]


def posterior_mean(counts):
    return controller.mean(counts)


def posterior_variance(counts):
    return controller.estimate(counts, 1.0)['variance']


def _sort_key(candidate):
    # Tie keys are independent stable random numbers assigned per entity.  If
    # two keys coincide, the id is a deterministic final key only for that
    # degenerate case; real worlds use unique keys.
    return (candidate.get('tie_key', 0.0), candidate['id'])


def _remaining(candidate):
    return max(0, MAX_PROBES_PER_CANDIDATE - len(candidate.get('revealed') or []))


def _base_option(candidate, **extra):
    out = dict(candidate_id=candidate['id'], tie_key=candidate.get('tie_key', 0.0),
               revealed=len(candidate.get('revealed') or []),
               remaining=_remaining(candidate))
    out.update(extra)
    return out


def _sign_decision_from_counts(counts):
    # Legacy sign rule on observed deltas: include iff positive > negative.
    return 'include' if counts[2] > counts[0] else 'exclude'


def _fixed_stopped(candidate, category):
    ds = list(candidate.get('revealed') or [])
    if category == 'positive':
        return bool(ds) and sum(ds) >= 2 and all(d >= 0 for d in ds)
    if category == 'negative':
        return bool(ds) and sum(ds) <= -1 and all(d <= 0 for d in ds)
    return True


def _fixed_max_probes(category):
    if category == 'positive':
        return 4
    if category == 'negative':
        return 2
    return 0


def choose_action(state):
    """Choose the next probe action or stop.

    state keys: strategy, world, budget_total, remaining_budget, step,
    candidates, predicted_paired_tokens, seed, abstain_band, tie_rule, and
    optional legacy_prior (only for fixed_prior_early_stop).
    """
    strategy = state['strategy']
    if strategy not in STRATEGIES:
        raise ValueError('unknown strategy: ' + str(strategy))
    cands = sorted(list(state.get('candidates') or []), key=_sort_key)
    budget = int(state.get('remaining_budget', 0))
    predicted = float(state.get('predicted_paired_tokens', 1200.0))
    if predicted <= 0:
        raise ValueError('predicted paired tokens must be positive')
    options = []
    chosen = None
    mode = 'stop'
    reason = ''

    if strategy == 'prior_only':
        for c in cands:
            counts = observed_counts(c)
            options.append(_base_option(
                c, value=0.0, variance=posterior_variance(counts),
                reason='prior_only does not probe'))
        chosen = 'stop'
        reason = 'no probes allowed by prior_only'
    elif strategy == 'fixed_prior_early_stop':
        legacy = state.get('legacy_prior') or {}
        # Control order: positive first, then negative; neutral never probed.
        ordered = sorted(cands, key=lambda c: (
            {'positive': 0, 'negative': 1}.get(legacy.get(c['id'], 'neutral'), 2),
            c.get('tie_key', 0.0), c['id']))
        for c in ordered:
            category = legacy.get(c['id'], 'neutral')
            counts = observed_counts(c)
            max_p = _fixed_max_probes(category)
            stopped = _fixed_stopped(c, category)
            eligible = (max_p > len(c.get('revealed') or []) and not stopped)
            options.append(_base_option(
                c, value=0.0, variance=posterior_variance(counts),
                legacy_category=category, eligible=eligible,
                reason=('legacy early-stop rule' if category != 'neutral'
                        else 'legacy neutral prior: no probe')))
        if budget > 0:
            for c in ordered:
                category = legacy.get(c['id'], 'neutral')
                max_p = _fixed_max_probes(category)
                if max_p > len(c.get('revealed') or []) and not _fixed_stopped(c, category):
                    chosen = c['id']
                    mode = 'probe'
                    reason = 'legacy fixed-prior early-stop probe'
                    break
        if chosen is None:
            chosen = 'stop'
            reason = 'no eligible legacy probe or budget exhausted'
    elif strategy == 'uniform':
        for c in cands:
            counts = observed_counts(c)
            options.append(_base_option(
                c, value=0.0, variance=posterior_variance(counts),
                eligible=_remaining(c) > 0,
                reason='round-robin least-probed candidate'))
        if budget > 0:
            avail = [c for c in cands if _remaining(c) > 0]
            if avail:
                avail.sort(key=lambda c: (len(c.get('revealed') or []),
                                          c.get('tie_key', 0.0), c['id']))
                chosen = avail[0]['id']
                mode = 'probe'
                reason = 'uniform next least-probed candidate'
        if chosen is None:
            chosen = 'stop'
            reason = 'no probes remaining or budget exhausted'
    elif strategy == 'random':
        for c in cands:
            counts = observed_counts(c)
            options.append(_base_option(
                c, value=0.0, variance=posterior_variance(counts),
                eligible=_remaining(c) > 0, reason='random eligible candidate'))
        if budget > 0:
            avail = [c for c in cands if _remaining(c) > 0]
            if avail:
                # Stable entity-derived random priority so ID, dict order and
                # alias permutations map actions identically.
                keyed = []
                for c in avail:
                    r = random.Random(
                        f'{state.get("seed", 0)}:{state.get("world", "")}:'
                        f'{state.get("step", 0)}:{state.get("budget_total", 0)}:'
                        f'{c.get("tie_key", 0.0)}')
                    keyed.append((r.random(), c))
                keyed.sort(key=lambda x: (x[0], x[1].get('tie_key', 0.0), x[1]['id']))
                chosen = keyed[0][1]['id']
                mode = 'probe'
                reason = 'stable independent random draw among eligible'
        if chosen is None:
            chosen = 'stop'
            reason = 'no probes remaining or budget exhausted'
    elif strategy == 'uncertainty':
        scored = []
        for c in cands:
            counts = observed_counts(c)
            var = posterior_variance(counts)
            est = controller.estimate(counts, predicted)
            options.append(_base_option(
                c, value=est['value'], variance=var,
                eligible=_remaining(c) > 0, reason='posterior variance ranking'))
            scored.append((var, c))
        if budget > 0:
            avail = [(var, c) for var, c in scored if _remaining(c) > 0]
            if avail:
                avail.sort(key=lambda x: (-x[0], x[1].get('tie_key', 0.0), x[1]['id']))
                chosen = avail[0][1]['id']
                mode = 'probe'
                reason = 'highest posterior variance'
        if chosen is None:
            chosen = 'stop'
            reason = 'no probes remaining or budget exhausted'
    elif strategy == 'two_step_voi':
        scored = []
        for c in cands:
            counts = observed_counts(c)
            est = controller.estimate(counts, predicted)
            var = est['variance']
            value = est['value']
            options.append(_base_option(
                c, value=value, variance=var,
                voi_per_cost=est['voi_per_cost'], mu=est['mu'],
                eligible=_remaining(c) > 0,
                reason=('positive two-step VoI' if value > 0 else
                        'zero VoI; posterior uncertainty fallback')))
            scored.append((value, var, c, est))
        if budget > 0:
            avail = [x for x in scored if _remaining(x[2]) > 0]
            if avail:
                pos = [x for x in avail if x[0] > 0]
                if pos:
                    pos.sort(key=lambda x: (-x[0], -x[1],
                                            x[2].get('tie_key', 0.0), x[2]['id']))
                    chosen = pos[0][2]['id']
                    mode = 'probe'
                    reason = 'max two-step VoI per predicted paired token'
                else:
                    # Zero value: preset uncertainty exploration or stop.
                    if state.get('zero_value_policy', 'explore') == 'explore':
                        avail.sort(key=lambda x: (-x[1],
                                                  x[2].get('tie_key', 0.0),
                                                  x[2]['id']))
                        chosen = avail[0][2]['id']
                        mode = 'explore_zero_value'
                        reason = 'zero VoI; explore highest posterior uncertainty'
                    else:
                        chosen = 'stop'
                        reason = 'zero VoI and stop preset'
        if chosen is None:
            chosen = 'stop'
            reason = 'no probes remaining or budget exhausted'
    return dict(action=chosen, mode=mode, reason=reason, options=options,
                strategy=strategy, step=state.get('step', 0),
                remaining_budget=budget)


def decide_final(state):
    """Final include/exclude/abstain decision for every candidate."""
    strategy = state['strategy']
    legacy = state.get('legacy_prior') or {}
    band = state.get('abstain_band') or [0.25, 0.75]
    out = {}
    for c in sorted(list(state.get('candidates') or []), key=_sort_key):
        counts = observed_counts(c)
        if strategy == 'two_step_voi':
            mu = posterior_mean(counts)
            if abs(mu) <= band[0]:
                decision = 'abstain'
            elif mu > 0:
                decision = 'include'
            else:
                decision = 'exclude'
        elif strategy == 'fixed_prior_early_stop':
            ds = list(c.get('revealed') or [])
            if ds:
                decision = 'include' if sum(1 for d in ds if d > 0) > sum(
                    1 for d in ds if d < 0) else 'exclude'
            else:
                decision = ('include' if legacy.get(c['id']) == 'positive'
                            else 'exclude')
        else:
            decision = _sign_decision_from_counts(counts)
        out[c['id']] = dict(decision=decision, counts=counts,
                            mu=posterior_mean(counts),
                            probes=len(c.get('revealed') or []))
    return out
