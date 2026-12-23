"""Shared task-design helpers and deterministic split manifest for Phase 06."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from experiments.phase06_v2 import protocol, worlds, experiments, features

# Activation sizes used for curves in the main experiment (counting core items
# plus added controls). The full library is also evaluated when it fits the
# prompt budget.
CURVE_SIZES = [0, 2, 4, 8, 12, 16, 24, 32, 48]

# Maximum prompt bytes for a single call (locked; the provider context is large
# enough for the full-library prompts of routing/arithmetic as measured).
MAX_PROMPT_BYTES = 16000


def split_manifest():
    dev = experiments.make_development_worlds()
    conf = experiments.make_confirmation_worlds()
    return dict(
        development=[dict(world_id=w['world_id'], family=w['family'],
                          answer_digest=hashlib.sha256(str(w['answer']).encode()).hexdigest(),
                          n_items=len(w['items']), core=len(w['core_ids']))
                     for w in dev],
        confirmation=[dict(world_id=w['world_id'], family=w['family'],
                           n_items=len(w['items']), core=len(w['core_ids']))
                      for w in conf],
    )


def define_interventions(world):
    """Deterministic intervention grid: necessary core fixed, add categories.

    Returns list of (condition_name, active_ids, category, added_count).
    Each near/far/neutral condition adds exactly the same count of items to the
    *same* fixed necessary core.  For graph, "near" adds edges reachable/co-
    reachable with the core (distractor paths), "far" adds disconnected edges,
    "neutral" adds padded notes of matched per-item length.  For routing/
    arithmetic, near/far/neutral are matched per-item length triples.
    """
    core = list(world['core_ids'])
    items = world['items']
    import re
    def suffix(x):
        m = re.search(r'(\d+)$', x)
        return int(m.group(1)) if m else -1
    near = sorted([it['id'] for it in items if it.get('subkind') == 'near'], key=suffix)
    far = sorted([it['id'] for it in items if it.get('subkind') == 'far'], key=suffix)
    neut = sorted([it['id'] for it in items if it.get('subkind') == 'neutral'], key=suffix)
    comp = sorted([it['id'] for it in items if it['kind'] == 'valid_competing'], key=suffix)
    bad = sorted([it['id'] for it in items if it['kind'] == 'incorrect'], key=suffix)
    out = [('core', tuple(core), 'core', 0)]
    for k in (4, 8, 16, 24, 32, 48):
        if len(near) >= k and len(far) >= k and len(neut) >= k:
            out.append((f'near_{k}', tuple(core + near[:k]), 'near', k))
            out.append((f'far_{k}', tuple(core + far[:k]), 'far', k))
            out.append((f'neutral_{k}', tuple(core + neut[:k]), 'neutral', k))
    for k in (4, 8):
        if len(comp) >= k:
            out.append((f'compete_{k}', tuple(core + comp[:k]), 'competing', k))
    if bad:
        out.append(('incorrect_1', tuple(core + bad[:1]), 'incorrect', 1))
    return out


def activation_curve_sets(world):
    """Deployment-ranked prefix activation curve plus empty library."""
    pub = worlds.public_world(world)
    out = []
    for k in CURVE_SIZES:
        ids = features.activation_prefix(pub, k)
        out.append((f'act_{k}', tuple(ids), 'curve', k))
    return out
