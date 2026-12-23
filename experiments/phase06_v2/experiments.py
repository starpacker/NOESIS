"""Deterministic round-2 experiment construction (families, seeds, jobs).

Fresh versioned split: round-1 ``experiments/phase06`` worlds and seeds are
never reused.  Round-2 families:
  * routing          -- synthetic priority-routing control (fit)
  * arithmetic       -- synthetic additive-policy control (fit)
  * conversion       -- public BIG-bench ``novel_systems`` single-step (fit)
  * chain_conversion -- public BIG-bench ``novel_systems`` 5-step (WITHHELD)
  * graph            -- weighted directed shortest path (diagnostic only,
                        excluded from round-2 dev/confirmation pools)
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import random
from pathlib import Path

from experiments.phase06_v2 import protocol, worlds

# Exact round-2 world specifications.  These are frozen by the preregistration
# and locked (public digests) before any confirmation inference.
DEV_SPECS = [
    ('routing', 12001, 'devr12001', dict(n_records=12, n_competing=16, n_pairs=32)),
    ('routing', 12002, 'devr12002', dict(n_records=12, n_competing=16, n_pairs=32)),
    ('routing', 12003, 'devr12003', dict(n_records=12, n_competing=16, n_pairs=32)),
    ('arithmetic', 12201, 'deva12201', dict(n_core=32, n_pairs=32)),
    ('arithmetic', 12202, 'deva12202', dict(n_core=32, n_pairs=32)),
    ('arithmetic', 12203, 'deva12203', dict(n_core=32, n_pairs=32)),
    ('conversion', 700, 'devc700', dict(n_competing=8, n_pairs=32)),
    ('conversion', 750, 'devc750', dict(n_competing=8, n_pairs=32)),
    ('conversion', 800, 'devc800', dict(n_competing=8, n_pairs=32)),
    ('chain_conversion', 12501, 'devk12501', dict(steps=5, n_pairs=32, n_competing=12)),
    ('chain_conversion', 12502, 'devk12502', dict(steps=5, n_pairs=32, n_competing=12)),
    ('chain_conversion', 12503, 'devk12503', dict(steps=5, n_pairs=32, n_competing=12)),
]

CONF_SPECS = []
for _i in range(12):
    CONF_SPECS.append(('routing', 13001 + _i, f'confr{13001 + _i}',
                       dict(n_records=12, n_competing=16, n_pairs=32)))
for _i in range(12):
    CONF_SPECS.append(('arithmetic', 13201 + _i, f'confa{13201 + _i}',
                       dict(n_core=32, n_pairs=32)))
for _i in range(12):
    CONF_SPECS.append(('conversion', 1100 + _i, f'confc{1100 + _i}',
                       dict(n_competing=8, n_pairs=32)))
for _i in range(12):
    CONF_SPECS.append(('chain_conversion', 13501 + _i, f'confk{13501 + _i}',
                       dict(steps=5, n_pairs=32, n_competing=12)))

FAMILY_ROLES = dict(
    routing='fit',
    arithmetic='fit',
    conversion='fit',
    chain_conversion='withheld',
    graph='diagnostic',
)

FIT_FAMILIES = ('routing', 'arithmetic', 'conversion')
WITHHELD_FAMILY = 'chain_conversion'


def _generate(specs):
    out = []
    for fam, seed, wid, kwargs in specs:
        if fam == 'routing':
            w = worlds.make_routing_world(seed, wid, **kwargs)
        elif fam == 'arithmetic':
            w = worlds.make_arithmetic_world(seed, wid, **kwargs)
        elif fam == 'conversion':
            w = worlds.make_conversion_world(seed, wid, **kwargs)
        elif fam == 'chain_conversion':
            w = worlds.make_chain_conversion_world(seed, wid, **kwargs)
        elif fam == 'graph':
            w = worlds.make_graph_world(seed, wid, **kwargs)
        else:
            raise ValueError('unknown family: ' + fam)
        out.append(w)
    return out


def make_development_worlds():
    """Round-2 development worlds (12 fresh worlds, disjoint from round-1)."""
    return _generate(DEV_SPECS)


def make_confirmation_worlds():
    """Round-2 independent confirmation worlds (48 fresh worlds).

    12 fresh worlds in each of 4 families (routing, arithmetic, conversion,
    chain_conversion), all seeds/instance indices disjoint from development,
    round-1, pilots, and demo.  Exceeds the GOAL_06 floor of 12 worlds,
    3 families, 2 model identities.
    """
    return _generate(CONF_SPECS)


def intervention_conditions(world):
    """Compatibility wrapper around the canonical design intervention grid.

    Returns (condition_name, active_ids) pairs.  See design.define_interventions
    for category/added-count metadata and activation_curve_sets for curves.
    """
    from experiments.phase06_v2 import design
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
