"""Deterministic experiment construction, paired interventions and feature extraction."""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import random
from pathlib import Path

from experiments.phase06 import protocol, worlds


def make_development_worlds():
    """Create development worlds across three families (never confirmation)."""
    specs = [
        # family, seed, world_id prefix, generator
        ('routing', 6101, 'devr'),
        ('routing', 6102, 'devr'),
        ('routing', 6103, 'devr'),
        ('routing', 6104, 'devr'),
        ('arithmetic', 6201, 'deva'),
        ('arithmetic', 6202, 'deva'),
        ('arithmetic', 6203, 'deva'),
        ('arithmetic', 6204, 'deva'),
        ('graph', 6301, 'devg'),
        ('graph', 6302, 'devg'),
        ('graph', 6303, 'devg'),
        ('graph', 6304, 'devg'),
    ]
    gens = dict(routing=worlds.make_routing_world,
                arithmetic=worlds.make_arithmetic_world,
                graph=worlds.make_graph_world)
    out = []
    for fam, seed, prefix in specs:
        out.append(gens[fam](seed, f'{prefix}{seed}'))
    return out


def make_confirmation_worlds():
    """Independent confirmation worlds (fresh seeds, unseen worlds).

    Sized before the lock from development variance to exceed 80% power for
    the primary predictive superiority contrast: 16 fresh worlds per family
    (48 total, 3 families, 2 frozen models).  Seeds 7101-7116, 7201-7216 and
    7301-7316 are disjoint from every development seed.
    """
    specs = []
    for i in range(16):
        specs.append(('routing', 7101 + i, 'confr'))
    for i in range(16):
        specs.append(('arithmetic', 7201 + i, 'confa'))
    for i in range(16):
        specs.append(('graph', 7301 + i, 'confg'))
    gens = dict(routing=worlds.make_routing_world,
                arithmetic=worlds.make_arithmetic_world,
                graph=worlds.make_graph_world)
    return [gens[f](s, f'{p}{s}') for f, s, p in specs]


def intervention_conditions(world):
    """Compatibility wrapper around the canonical design intervention grid.

    Returns (condition_name, active_ids) pairs.  See design.define_interventions
    for category/added-count metadata and activation_curve_sets for curves.
    """
    from experiments.phase06 import design
    return [(name, ids) for name, ids, _cat, _added in design.define_interventions(world)
            + design.activation_curve_sets(world)]


def build_jobs(scheduler_model, worlds_list, conditions_fn=intervention_conditions,
               order='core_first', tag='dev'):
    jobs = []
    for w in worlds_list:
        pub = worlds.public_world(w)
        for cond_name, active_ids in conditions_fn(w):
            ids = worlds.order_items(w, active_ids, order=order)
            prompt = worlds.build_prompt(w, ids, order=order)
            label = f'{tag}:{w["world_id"]}:{w["family"]}:{cond_name}:{order}'
            jobs.append(dict(
                label=label, prompt=prompt,
                meta=dict(world_id=w['world_id'], family=w['family'],
                          condition=cond_name, order=order,
                          active_ids=list(ids),
                          active_count=len(ids),
                          prompt_bytes=len(prompt.encode()),
                          answer=w['answer'],
                          world_kind='dev' if tag == 'dev' else 'confirmation'),
            ))
    return jobs


def prompt_digest(prompt):
    return hashlib.sha256(prompt.encode()).hexdigest()


def score_row(row, world, cond_name, active_ids):
    parsed = worlds.parse_answer(world['family'], row.get('answer'))
    return dict(
        world_id=world['world_id'], family=world['family'],
        condition=cond_name, active_ids=list(active_ids),
        prompt_bytes=len(row.get('prompt', '').encode()) if 'prompt' in row else row['meta']['prompt_bytes'],
        parsed=None if parsed is None else (str(parsed) if not isinstance(parsed, int) else int(parsed)),
        correct=int(worlds.is_correct(world['family'], parsed, world['answer'])),
        status=row.get('status'), finish=row.get('finish'),
        receipt=row.get('receipt'), response=row.get('response'),
        request=row.get('request'), input=row.get('input'), output=row.get('output'),
        label=row.get('label'), answer_digest=None,
    )


def sanitize_meta(meta):
    out = dict(meta)
    out.pop('answer', None)
    return out


def reconstruct_public_row(row):
    return dict(
        label=row['label'], status=row['status'], http=row.get('http'),
        request=row['request'], response=row.get('response'),
        receipt=row.get('receipt'), input=row.get('input'), output=row.get('output'),
        cached=row.get('cached'), reasoning=row.get('reasoning'),
        model=row.get('model'), finish=row.get('finish'),
        answer_digest=hashlib.sha256(str(row.get('answer', '')).encode()).hexdigest()
        if row.get('answer') is not None else None,
    )


def pair_signature(world, active_ids):
    """Stable signature of active knowledge for paired intervention audits."""
    items = {it['id']: it for it in world['items']}
    core = tuple(sorted(world['core_ids']))
    active_set = set(active_ids)
    core_present = tuple(i for i in core if i in active_set)
    kinds = tuple(sorted(items[i]['kind'] for i in active_ids if i in items))
    return dict(core_present=core_present, core_complete=core_present == core,
                kinds=kinds, n=len(active_ids))
