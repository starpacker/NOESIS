"""Block D library-level forgetting revalidation (development study).

Fixed routing cap z, global question-independent sub-library S_k selected first,
then per-question routing from public question text only.  This separates the
old B1 per-question injection-count curve from a genuine library-retirement
study.  All prompts and predictions are pre-sealed before any live call; the
response table is collected from the real provider through the shared
LiveScheduler.  No response is fabricated; failures stay in the public table.

Design (locked in protocol.json):
  * Two independent House-v3 diagnostic worlds (new seeds 7501, 7502).
  * selection split: 16 tasks/world (one per family x modifier cell, difficulty
    parity alternates by cell and world); verification split: 32 tasks/world
    (two per cell, one easy + one hard).  Splits are text-disjoint.
  * Primary condition: fixed routing cap z=2, vary sub-library S_k = prefix
    of A..H, k=0..8, on selection and verification.
  * Cross condition: fixed S_N = all atoms, vary routing cap z=0..8, on both
    splits.
  *Controls on verification at k in {0,4,8}, z=2: equal-length load (same
    activated set as primary, neutral filler to the task's maximum prompt byte
    length over primary and cross grids), random retirement (fixed per-world
    permutation, random subset of k atoms kept), and proxy routing (lexical
    token-overlap router on the same S_k instead of the public question
    parser).
  * Predictor: frozen coefficients from old B1 development fit (seeds
    7601-7603), transferred without refitting on new data.  Features are
    computed only from the public parsed question text and the activated atom
    set; hidden ``required`` metadata and answers are never inputs.  Naive
    baseline: straight line through the predicted endpoints of the grid.
  * Gate (development): relative curve MAE improvement over naive on the
    verification split, 95% cluster-bootstrap lower bound > 0, AND the 95%
    upper loss bound <= 0.02 for the locked predicted peak vs the verification
    peak, the selection peak vs verification peak, and the predicted peak vs
    selection peak.  Flat curves, boundary peaks and missing inverted-U shapes
    are retained and reported; they are not repaired or hidden.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from experiments.phase05b import world
from experiments.phase05r import live, protocol

MODEL_CFG = dict(model='GPT-5.4', served='GPT-5.4', max_output=512)
STUDY = 'library'
WORLD_SEEDS = (7501, 7502)
UNITS = list(world.UNITS)
N_UNITS = len(UNITS)
K_GRID = list(range(N_UNITS + 1))
Z_GRID = list(range(N_UNITS + 1))
FIXED_Z = 2
CONTROL_K = (0, 4, 8)
CONTROLS = ('equal_length', 'random_retirement', 'proxy_routing')

# Frozen old B1 development predictor coefficients (never refit on new data).
PREDICTOR_COEF = [1.697527, -0.886258, 5.399306, -2.745941, -0.106438,
                  -2.637678, 0.819683, 1.038263]
PREDICTOR_FEATURES = ['1', 'chosen_count', 'allreq', 'missing_required',
                      'other_family_units', 'wrong_modifier_units',
                      'right_modifier_units', 'other_units']
PREDICTOR_SOURCE = ('old B1 development fit seeds 7601-7603 (design.json '
                    'b1.predictor.coef), transferred frozen; no new-data fit')

FLAT_TOL = 0.02
BOOT_REPS = 5000
BOOT_SEED = 95101
REG_GATE = 0.02
MAX_PROMPT_BYTES = 2048
EQUAL_FILLER = ' Neutral note: follow the stated rules and report one integer.'
STOPWORDS = {'the', 'a', 'an', 'and', 'to', 'of', 'in', 'is', 'are', 'for',
             'with', 'report', 'only', 'one', 'integer', 'compute', 'house',
             'v3', 'house-v3', 'return', 'that', 'by', 'as', 'be', 'it'}


# ---------------------------------------------------------------------------
# Task generation, public parser and routing


def retirement_order(seed: int) -> list[str]:
    order = list(UNITS)
    random.Random(f'noesis-05r-library-retire:{seed}').shuffle(order)
    return order


def _selection_parity(seed: int, family_index: int) -> int:
    return (family_index + seed) % 2


def make_world_tasks(seed: int) -> dict:
    """Generate selection 16 tasks + verification 32 tasks for one world.

    Texts are unique inside the world and disjoint between splits.  IDs are
    prefixed by the world seed so worlds never collide.
    """
    seen = set()
    selection, verification = [], []
    for fi, family in enumerate(world.FAMILIES):
        for mi, modifier in enumerate(world.MODIFIERS):
            sel_idx = 40000 + fi * 100 + mi * 10 + _selection_parity(seed, fi)
            t_sel = world.unique(seed, family, modifier, sel_idx, seen)
            t_sel = _tag_task(t_sel, seed, 'selection')
            selection.append(t_sel)
            for j in range(2):
                ver_idx = 50000 + fi * 100 + mi * 10 + j
                t_ver = world.unique(seed, family, modifier, ver_idx, seen)
                t_ver = _tag_task(t_ver, seed, 'verification')
                verification.append(t_ver)
    ids = [t['id'] for t in selection + verification]
    texts = [' '.join(t['text'].lower().split()) for t in selection + verification]
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate task id in world')
    if len(texts) != len(set(texts)):
        raise ValueError('duplicate task text in world')
    if len(selection) != 16 or len(verification) != 32:
        raise ValueError('unexpected task counts')
    return dict(world=seed, selection=selection, verification=verification)


def _tag_task(t: dict, seed: int, split: str) -> dict:
    out = dict(t)
    out['id'] = f'lib-{seed}-{split}-{t["id"]}'
    out['world'] = seed
    out['split'] = split
    out['text'] = t['text']
    return out


def _public_parse(text: str) -> dict:
    """Question-only parser.  Reads no task dict fields and no labels."""
    lo = text.lower()
    if 'series' in lo and ('in series' in lo or 'series rule' in lo):
        family = 'series'
    elif 'parallel' in lo and ('parallel branches' in lo or 'parallel rule' in lo
                               or 'are in parallel' in lo):
        family = 'parallel'
    elif 'heat flow' in lo or 'temperature drop' in lo:
        family = 'flow'
    elif 'unit conversion' in lo or ('convert' in lo and 'millikelvin per watt' in lo):
        family = 'units'
    else:
        family = None
    has_off = 'offset convention' in lo or 'offset rule' in lo
    has_round = 'rounding convention' in lo or 'rounding rule' in lo
    if has_off and has_round:
        modifier = 'both'
    elif has_off:
        modifier = 'offset'
    elif has_round:
        modifier = 'round'
    else:
        modifier = 'none'
    required = []
    if family in world.FAMILY_UNIT:
        required = [world.FAMILY_UNIT[family]] + list(
            world.MODIFIER_UNITS[modifier])
    return dict(family=family, modifier=modifier, required=required)


def public_required_atoms(text: str) -> list[str]:
    """Necessary atoms inferred only from public question wording."""
    return list(_public_parse(text)['required'])


def _relevance(parsed: dict, unit: str) -> int:
    family = parsed.get('family')
    modifier = parsed.get('modifier', 'none')
    fam_u = world.FAMILY_UNIT.get(family)
    mods = world.MODIFIER_UNITS.get(modifier, ())
    if unit == fam_u:
        return 100
    if unit in mods:
        return 90 - mods.index(unit)
    if unit in world.FAMILY_UNIT.values():
        return 40
    if unit in ('E', 'F'):
        return 30
    if unit == 'G':
        return 10
    return 0


def _tokenize(text: str) -> set[str]:
    return {w for w in re.findall(r'[a-z0-9]+', text.lower())
            if w not in STOPWORDS and len(w) > 1}


def proxy_relevance(question_text: str, unit: str) -> int:
    """Weak lexical proxy router: shared token count, no parser metadata."""
    q = _tokenize(question_text)
    a = _tokenize(world.UNIT_TEXT[unit])
    return len(q & a)


def route(question_text: str, library: list[str], z: int, *,
          rule: str = 'public') -> tuple[list[str], dict]:
    """Route up to z units from a fixed library using public text only."""
    z = int(z)
    if z < 0 or z > N_UNITS:
        raise ValueError('z out of range')
    lib = list(library)
    if any(u not in world.UNIT_TEXT for u in lib):
        raise ValueError('unknown atom in library')
    if len(lib) != len(set(lib)):
        raise ValueError('duplicate atom in library')
    parsed = _public_parse(question_text)
    if rule == 'public':
        scores = {u: _relevance(parsed, u) for u in lib}
    elif rule == 'proxy':
        scores = {u: proxy_relevance(question_text, u) for u in lib}
    else:
        raise ValueError('unknown routing rule: ' + str(rule))
    order = {u: i for i, u in enumerate(lib)}
    ranked = sorted(lib, key=lambda u: (-scores[u], order[u]))
    chosen = ranked[:max(0, z)]
    info = dict(
        parsed_family=parsed['family'],
        parsed_modifier=parsed['modifier'],
        required_atoms=list(parsed['required']),
        ranked=ranked,
        chosen=list(chosen),
        route_rule=rule,
        score_by_atom=scores,
    )
    info['missing_required'] = [u for u in parsed['required']
                                if u not in chosen]
    info['all_required_recalled'] = (not info['missing_required']
                                     and bool(parsed['required']))
    return chosen, info


def prompt_for(task_text: str, chosen: list[str], *,
               pad_to: int | None = None) -> tuple[str, int, int]:
    """Build the public prompt; optional neutral padding to exact byte size."""
    if not chosen:
        base = task_text
    else:
        base = ('Rules in priority order: ' +
                ' | '.join(world.UNIT_TEXT[u] for u in chosen) +
                ' Task: ' + task_text)
    base_bytes = len(base.encode())
    if base_bytes > MAX_PROMPT_BYTES:
        raise ValueError('prompt exceeds locked 2048 byte limit')
    if pad_to is None:
        return base, base_bytes, 0
    target = int(pad_to)
    if target < base_bytes or target > MAX_PROMPT_BYTES:
        raise ValueError('invalid padding target')
    if target == base_bytes:
        return base, base_bytes, 0
    padded = base
    while len(padded.encode()) < target:
        padded += EQUAL_FILLER
    raw = padded.encode()[:target]
    text = raw.decode('ascii', errors='strict')
    return text, base_bytes, target - base_bytes


def validate_generator() -> dict:
    # Two independent numeric implementations: world.validate recomputes via
    # direct arithmetic for 16 cells x 100 tasks per seed.
    checks = []
    for seed in WORLD_SEEDS:
        v = world.validate(seed)
        if v['disagreements'] != 0:
            raise ValueError(f'generator disagreement for seed {seed}')
        checks.append(dict(seed=seed, **v))
    checked = 0
    parse_mismatches = 0
    offset_observable = 0
    round_observable = 0
    for seed in WORLD_SEEDS:
        doc = make_world_tasks(seed)
        for t in doc['selection'] + doc['verification']:
            checked += 1
            parsed = _public_parse(t['text'])
            if (parsed['family'] != t['family'] or
                    parsed['modifier'] != t['modifier'] or
                    parsed['required'] != t['required']):
                parse_mismatches += 1
            # Check modifier observability from the task operands.
            base = world._base(t['family'], t['vals'], t['extra'])
            if t['modifier'] in ('offset', 'both') and t['answer'] != base:
                offset_observable += 1
            if t['modifier'] in ('round', 'both') and t['answer'] != base:
                round_observable += 1
    if parse_mismatches:
        raise ValueError('public parser mismatch on generated tasks')
    return dict(checked=checked, parse_mismatches=parse_mismatches,
                offset_observable=offset_observable,
                round_observable=round_observable,
                numeric_checks=checks)


# ---------------------------------------------------------------------------
# Protocol and sealed predictions


def make_private_worlds() -> dict:
    out = {}
    for seed in WORLD_SEEDS:
        doc = make_world_tasks(seed)
        out[str(seed)] = doc
    return out


def _public_task_row(t: dict) -> dict:
    # Public task cards expose question text only; family/modifier/required
    # are evaluator truth and stay private.
    return dict(id=t['id'], world=t['world'], split=t['split'], text=t['text'])


def build_protocol(run_id: str) -> tuple[dict, dict]:
    worlds = make_private_worlds()
    public_tasks = [_public_task_row(t) for seed in WORLD_SEEDS
                    for split in ('selection', 'verification')
                    for t in worlds[str(seed)][split]]
    proto = dict(
        schema='noesis.phase05r.library.protocol.v1',
        study=STUDY, run_id=run_id, created=protocol.utc_now(),
        model=dict(MODEL_CFG),
        worlds=list(WORLD_SEEDS),
        units=list(UNITS),
        k_grid=K_GRID, z_grid=Z_GRID, fixed_z=FIXED_Z,
        control_k=list(CONTROL_K), controls=list(CONTROLS),
        split_design=dict(
            selection_per_world=16, verification_per_world=32,
            selection_rule=('one task per family x modifier cell; difficulty '
                            'parity alternates by cell and world seed'),
            verification_rule='two tasks per cell, one easy and one hard',
            disjoint_by_text=True,
        ),
        prefix_rule='S_k = A..H prefix of canonical atom order',
        random_retirement=dict(
            orders={str(s): retirement_order(s) for s in WORLD_SEEDS},
            rule='fixed per-world permutation; keep first k atoms then canonical-sort',
        ),
        equal_length=dict(
            filler=EQUAL_FILLER,
            target_rule=('per task: maximum base prompt bytes over primary '
                         'k=0..8 and cross z=0..8'),
        ),
        proxy_routing=dict(
            rule=('lexical token overlap between question text and atom text; '
                  'ties canonical library order; no parser or metadata'),
        ),
        predictor=dict(
            coef=PREDICTOR_COEF, features=PREDICTOR_FEATURES,
            source=PREDICTOR_SOURCE,
            feature_rule=('computed only from public parsed question text and '
                          'activated atom set; hidden required/answer never used'),
            link='logistic sigmoid',
            tie_rule='smaller k or z',
        ),
        naive_baseline=('straight line between predicted curve endpoints of '
                        'the grid'),
        curve_gate=dict(
            metric=('verification primary curve relative MAE: equal-weight k '
                    'mean |(pred_k-pred_8)-(obs_k-obs_8)|'),
            mae_improvement_lb_gt=0.0,
            regret_ub_le=REG_GATE,
            primary_losses=['predicted_selection_peak_vs_verification_peak',
                            'selection_peak_vs_verification_peak',
                            'predicted_selection_peak_vs_selection_peak'],
            bootstrap_reps=BOOT_REPS, bootstrap_seed=BOOT_SEED,
            cluster='world x family x modifier (32 verification clusters)',
        ),
        flat_tolerance=FLAT_TOL,
        max_prompt_bytes=MAX_PROMPT_BYTES,
        tasks=public_tasks,
        retirement_orders={str(s): retirement_order(s) for s in WORLD_SEEDS},
    )
    return proto, worlds


def _equal_length_targets(proto: dict, worlds: dict) -> dict:
    """Per-task maximum base prompt size over primary k and cross z grids."""
    targets = {}
    for seed in WORLD_SEEDS:
        wid = str(seed)
        for split in ('selection', 'verification'):
            for t in worlds[wid][split]:
                max_bytes = 0
                text = t['text']
                for k in K_GRID:
                    chosen, _info = route(text, UNITS[:k], FIXED_Z, rule='public')
                    _p, base_bytes, _f = prompt_for(text, chosen)
                    max_bytes = max(max_bytes, base_bytes)
                for z in Z_GRID:
                    chosen, _info = route(text, UNITS, z, rule='public')
                    _p, base_bytes, _f = prompt_for(text, chosen)
                    max_bytes = max(max_bytes, base_bytes)
                if max_bytes > MAX_PROMPT_BYTES:
                    raise ValueError('equal length target exceeds prompt cap')
                targets[(seed, split, t['id'])] = max_bytes
    return targets


def _make_instances(proto: dict, worlds: dict) -> list[dict]:
    """Enumerate every (world, split, condition, parameter, task) label."""
    targets = _equal_length_targets(proto, worlds)
    orders = proto['retirement_orders']
    instances = []
    for seed in WORLD_SEEDS:
        wid = str(seed)
        order = orders[wid]
        for split in ('selection', 'verification'):
            for t in worlds[wid][split]:
                text = t['text']
                task_id = t['id']
                # Primary: fixed z=2 vary prefix sub-library k.
                for k in K_GRID:
                    chosen, info = route(text, UNITS[:k], FIXED_Z, rule='public')
                    prompt, base_bytes, filler = prompt_for(text, chosen)
                    instances.append(_inst(
                        proto, wid, split, 'primary', 'k', k, task_id, text,
                        library=list(UNITS[:k]), z=FIXED_Z,
                        route_rule='public', chosen=chosen, info=info,
                        prompt=prompt, base_bytes=base_bytes, filler_bytes=filler))
                # Cross: fixed full S_N vary routing cap z.
                for z in Z_GRID:
                    chosen, info = route(text, UNITS, z, rule='public')
                    prompt, base_bytes, filler = prompt_for(text, chosen)
                    instances.append(_inst(
                        proto, wid, split, 'cross', 'z', z, task_id, text,
                        library=list(UNITS), z=z,
                        route_rule='public', chosen=chosen, info=info,
                        prompt=prompt, base_bytes=base_bytes, filler_bytes=filler))
                if split != 'verification':
                    continue
                # Controls on verification at k in {0,4,8}, fixed z=2.
                target = targets[(seed, split, task_id)]
                rand_lib = list(order)
                for k in CONTROL_K:
                    # Equal-length load: same chosen set as primary, padded.
                    chosen, info = route(text, UNITS[:k], FIXED_Z, rule='public')
                    prompt, base_bytes, filler = prompt_for(text, chosen,
                                                            pad_to=target)
                    instances.append(_inst(
                        proto, wid, split, 'equal_length', 'k', k, task_id,
                        text, library=list(UNITS[:k]), z=FIXED_Z,
                        route_rule='public', chosen=chosen, info=info,
                        prompt=prompt, base_bytes=base_bytes,
                        filler_bytes=filler, target_bytes=target))
                    # Random retirement: keep a random subset of size k.
                    rlib = sorted(rand_lib[:k], key=lambda u: UNITS.index(u))
                    chosen, info = route(text, rlib, FIXED_Z, rule='public')
                    prompt, base_bytes, filler = prompt_for(text, chosen)
                    instances.append(_inst(
                        proto, wid, split, 'random_retirement', 'k', k,
                        task_id, text, library=list(rlib), z=FIXED_Z,
                        route_rule='public', chosen=chosen, info=info,
                        prompt=prompt, base_bytes=base_bytes,
                        filler_bytes=filler))
                    # Proxy routing: same prefix S_k, lexical router.
                    chosen, info = route(text, UNITS[:k], FIXED_Z, rule='proxy')
                    prompt, base_bytes, filler = prompt_for(text, chosen)
                    instances.append(_inst(
                        proto, wid, split, 'proxy_routing', 'k', k, task_id,
                        text, library=list(UNITS[:k]), z=FIXED_Z,
                        route_rule='proxy', chosen=chosen, info=info,
                        prompt=prompt, base_bytes=base_bytes,
                        filler_bytes=filler))
    # Assert unique labels.
    labels = [x['label'] for x in instances]
    if len(labels) != len(set(labels)):
        raise ValueError('duplicate instance label')
    return instances


def _inst(proto, wid, split, condition, param_name, param, task_id, text,
          *, library, z, route_rule, chosen, info, prompt, base_bytes,
          filler_bytes, target_bytes=None):
    if len(prompt.encode()) > MAX_PROMPT_BYTES:
        raise ValueError('prompt too long')
    label = (f'lib:{wid}:{split}:{condition}:{param_name}{param}:{task_id}')
    return dict(
        label=label, world=wid, split=split, condition=condition,
        param_name=param_name, param=param, task_id=task_id, text=text,
        library=list(library), z=z, route_rule=route_rule,
        chosen=list(chosen),
        parsed_family=info['parsed_family'],
        parsed_modifier=info['parsed_modifier'],
        required_atoms=list(info['required_atoms']),
        missing_required=list(info['missing_required']),
        all_required_recalled=info['all_required_recalled'],
        prompt=prompt, prompt_bytes=len(prompt.encode()),
        base_prompt_bytes=base_bytes, filler_bytes=filler_bytes,
        target_bytes=target_bytes,
    )


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def predictor_features(parse_info: dict, chosen: list[str]) -> list[float]:
    """Public-feature vector.  Never accepts hidden fields or answers."""
    req = list(parse_info.get('required') or [])
    nr = len(req)
    present = sum(1 for u in req if u in chosen)
    allreq = int(nr > 0 and present == nr)
    family_units = sum(1 for u in chosen if u in 'ABCD')
    wrong_mod = sum(1 for u in chosen
                    if u in ('E', 'F') and u not in req)
    right_mod = sum(1 for u in chosen
                    if u in ('E', 'F') and u in req)
    other = sum(1 for u in chosen if u in ('G', 'H'))
    return [1.0, float(len(chosen)), float(allreq), float(nr - present),
            float(family_units - 1), float(wrong_mod), float(right_mod),
            float(other)]


def predict_probability(text: str, chosen: list[str]) -> float:
    parsed = _public_parse(text)
    feats = predictor_features(parsed, chosen)
    z = sum(w * x for w, x in zip(PREDICTOR_COEF, feats))
    return _sigmoid(z)


def _linear_naive(curve: dict[int, float], grid: list[int]) -> dict[int, float]:
    g0, gN = grid[0], grid[-1]
    v0, vN = curve[g0], curve[gN]
    return {g: v0 + (vN - v0) * (g - g0) / (gN - g0) for g in grid}


def build_predictions(proto: dict, instances: list[dict]) -> dict:
    """Pre-seal per-task predictions and curves (no responses involved)."""
    task_pred = defaultdict(lambda: defaultdict(dict))
    per_inst = {}
    for inst in instances:
        p = predict_probability(inst['text'], inst['chosen'])
        per_inst[inst['label']] = p
        # Key by world/split/task/condition/param; controls share condition.
        task_pred[inst['world']][inst['split']].setdefault(
            inst['task_id'], defaultdict(dict))[inst['condition']][inst['param']] = p
    # Aggregate curves per world and split.
    worlds_out = {}
    agg_out = {}
    for seed in WORLD_SEEDS:
        wid = str(seed)
        worlds_out[wid] = {}
        for split in ('selection', 'verification'):
            worlds_out[wid][split] = {}
            tasks = task_pred[wid][split]
            # The conditions present in this split.
            conditions = set()
            for tmap in tasks.values():
                conditions.update(tmap)
            for cond in sorted(conditions):
                coefs = sorted({p for tmap in tasks.values()
                                for kk in tmap.get(cond, {}) for p in tmap[cond]})
                # param keys are ints by construction; recover grid.
                grid = (K_GRID if cond != 'cross' else Z_GRID)
                curve = {}
                for param in grid:
                    vals = [tmap[cond][param] for tmap in tasks.values()
                            if param in tmap.get(cond, {})]
                    if vals:
                        curve[param] = mean(vals)
                if not curve:
                    continue
                worlds_out[wid][split][cond] = {
                    str(k): v for k, v in sorted(curve.items())}
        # per-world aggregate naive/peaks for primary and cross
        for split in ('selection', 'verification'):
            for cond, grid in (('primary', K_GRID), ('cross', Z_GRID)):
                c = {int(k): v for k, v in
                     worlds_out[wid][split].get(cond, {}).items()}
                if len(c) == len(grid):
                    worlds_out[wid][split][cond + '_naive'] = {
                        str(k): v for k, v in _linear_naive(c, grid).items()}
                    peak = max(grid, key=lambda k: (c[k], -k))
                    worlds_out[wid][split][cond + '_peak'] = peak
    for split in ('selection', 'verification'):
        agg_out[split] = {}
        conds = set()
        for seed in WORLD_SEEDS:
            conds.update(worlds_out[str(seed)][split].keys())
        for cond in sorted(conds):
            if cond.endswith('_naive') or cond.endswith('_peak'):
                continue
            grid = (K_GRID if cond != 'cross' else Z_GRID)
            vals = {}
            for param in grid:
                xs = []
                for seed in WORLD_SEEDS:
                    c = worlds_out[str(seed)][split].get(cond, {})
                    if str(param) in c:
                        xs.append(c[str(param)])
                if len(xs) == len(WORLD_SEEDS):
                    vals[param] = mean(xs)
            if len(vals) == len(grid):
                agg_out[split][cond] = {str(k): v for k, v in vals.items()}
        for cond, grid in (('primary', K_GRID), ('cross', Z_GRID)):
            if cond in agg_out[split]:
                c = {int(k): v for k, v in agg_out[split][cond].items()}
                agg_out[split][cond + '_naive'] = {
                    str(k): v for k, v in _linear_naive(c, grid).items()}
                agg_out[split][cond + '_peak'] = max(
                    grid, key=lambda k: (c[k], -k))
    # Task-level predictions needed for bootstrap recomputation.
    task_level = {}
    for seed in WORLD_SEEDS:
        wid = str(seed)
        task_level[wid] = {}
        for split in ('selection', 'verification'):
            task_level[wid][split] = {}
            for tid, cmap in sorted(task_pred[wid][split].items()):
                task_level[wid][split][tid] = {
                    cond: {str(k): v for k, v in sorted(pmap.items())}
                    for cond, pmap in sorted(cmap.items())}
    return dict(
        schema='noesis.phase05r.library.predictions.v1',
        run_id=proto['run_id'], study=STUDY,
        predictor=dict(coef=PREDICTOR_COEF, features=PREDICTOR_FEATURES,
                       source=PREDICTOR_SOURCE),
        worlds=worlds_out, aggregate=agg_out,
        task_predictions=task_level,
        note=('sealed before live dispatch; deterministic function of public '
              'question text, public parsed atoms and sealed protocol only'),
    )


def plan(run_id, seed=None, study='library'):
    if study != 'library':
        raise ValueError('plan supports library')
    proto, worlds = build_protocol(run_id)
    validation = validate_generator()
    proto['validation'] = validation
    instances = _make_instances(proto, worlds)
    unique_digests = {live.request_digest(x['prompt'], proto['model'])
                      for x in instances}
    proto['planned_labels'] = len(instances)
    proto['planned_unique_prompts'] = len(unique_digests)
    proto['condition_counts'] = dict(Counter(x['condition'] for x in instances))
    proto['planned_calls_note'] = (
        'labels are counterfactual action positions sharing identical prompt '
        'receipts; unique prompts estimate provider calls before retries')
    folder = protocol.public_run_dir(run_id)
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / 'protocol.json'
    if p.exists():
        existing = protocol.read_json(p)
        if existing != proto:
            raise RuntimeError('protocol exists with different content')
    else:
        protocol.write_json(p, proto)
    predictions = build_predictions(proto, instances)
    pred_path = folder / 'predictions_public.json'
    if pred_path.exists():
        existing = protocol.read_json(pred_path)
        if existing != predictions:
            raise RuntimeError('predictions drift for existing run_id')
    else:
        protocol.write_json(pred_path, predictions)
    private_dir = protocol.private_run_dir(STUDY, run_id)
    private_path = private_dir / 'worlds_private.json'
    private_doc = dict(
        schema='noesis.phase05r.library.private.v1', run_id=run_id,
        worlds={str(s): dict(
            world=s,
            selection=worlds[str(s)]['selection'],
            verification=worlds[str(s)]['verification'],
        ) for s in WORLD_SEEDS},
    )
    if private_path.exists():
        existing = protocol.read_json(private_path)
        if existing.get('worlds') != private_doc['worlds']:
            raise RuntimeError('private worlds drift for existing run_id')
    else:
        protocol.write_json(private_path, private_doc)
        try:
            private_path.chmod(0o600)
        except OSError:
            pass
    protocol.write_json(folder / 'tasks_public.json', proto['tasks'])
    protocol.write_json(folder / 'plan.json', dict(
        run_id=run_id, study=STUDY,
        protocol_hash=protocol.digest(proto),
        locked_at=proto['created'], model=proto['model'],
        planned_labels=proto['planned_labels'],
        planned_unique_prompts=proto['planned_unique_prompts'],
        condition_counts=proto['condition_counts'],
        predictor=proto['predictor'],
        curve_gate=proto['curve_gate'],
        validation=validation,
        note=proto['planned_calls_note'],
    ))
    print(json.dumps(dict(
        run_id=run_id, study=STUDY,
        protocol_hash=protocol.digest(proto),
        locked_at=proto['created'],
        planned_labels=proto['planned_labels'],
        planned_unique_prompts=proto['planned_unique_prompts'],
        condition_counts=proto['condition_counts'],
        validation_checked=validation['checked'],
    ), sort_keys=True))
    return 0


# ---------------------------------------------------------------------------
# Collection


def _load_private(run_id):
    private_dir = protocol.private_run_dir(STUDY, run_id)
    path = private_dir / 'worlds_private.json'
    if not path.exists():
        raise RuntimeError('private worlds missing for ' + run_id)
    return protocol.read_json(path), private_dir


def _task_answer_map(worlds_private: dict) -> dict:
    out = {}
    for wid, doc in worlds_private['worlds'].items():
        for split in ('selection', 'verification'):
            for t in doc[split]:
                out[(wid, t['id'])] = t
    return out


def _parse_int(answer):
    if answer is None:
        return None
    try:
        return int(str(answer).strip())
    except (ValueError, TypeError, AttributeError):
        return None


def _score(task: dict, answer) -> int | None:
    if answer is None:
        return None
    x = _parse_int(answer)
    if x is None:
        return 0
    return int(x == task['answer'])


def _run_with_one_retry(sched, jobs):
    rows = sched.run_jobs(jobs, workers=8)
    # One safe retry per failed unique request, then alias the recovered row to
    # every label that shares that request.  Never retry the same prompt twice
    # within one collect pass.
    reps = {}
    for job, row in zip(jobs, rows):
        if row.get('status') != 'ok':
            req = live.request_digest(job['prompt'], sched.model_cfg)
            if req not in reps:
                reps[req] = job
    recovered = {}
    for req, job in reps.items():
        row = sched.call(job['label'], job['prompt'], job.get('meta'),
                         retry_failed=True)
        recovered[req] = row
    out = []
    for job, row in zip(jobs, rows):
        req = live.request_digest(job['prompt'], sched.model_cfg)
        if req in recovered and recovered[req].get('status') == 'ok':
            row = sched._register_alias(recovered[req], job['label'],
                                        job.get('meta'))
        elif req in recovered:
            row = recovered[req]
        out.append(row)
    return out


def collect(run_id, mode='live', resume=False, study=None):
    if study not in (None, 'library'):
        raise ValueError('collect supports library')
    folder = protocol.public_run_dir(run_id)
    proto = protocol.read_json(folder / 'protocol.json')
    private_doc, private_dir = _load_private(run_id)
    worlds = private_doc['worlds']
    answers = _task_answer_map(private_doc)
    instances = _make_instances(proto, worlds)
    if len(instances) != proto.get('planned_labels'):
        raise RuntimeError('label count drift')
    unique_digests = {live.request_digest(x['prompt'], proto['model'])
                      for x in instances}
    if len(unique_digests) != proto.get('planned_unique_prompts'):
        raise RuntimeError('unique prompt count drift')
    # Provide unique labels for scheduler jobs; identical prompts share receipt.
    jobs = [dict(label=x['label'], prompt=x['prompt'],
                 meta=dict(world=x['world'], split=x['split'],
                           condition=x['condition'], param=x['param'],
                           task=x['task_id'])) for x in instances]
    sched = live.LiveScheduler(
        private_dir, proto, proto['model'],
        max_requests=max(1, len(unique_digests) + 200),
        max_tokens=8_000_000, mode=mode, resume=resume)
    results = _run_with_one_retry(sched, jobs)
    rows_public = []
    raw_answers = []
    for inst, row in zip(instances, results):
        task = answers[(inst['world'], inst['task_id'])]
        status = row.get('status')
        answer = row.get('answer')
        score = _score(task, answer) if status == 'ok' else None
        answer_text = None if answer is None else str(answer)
        public = dict(
            label=inst['label'], world=inst['world'], split=inst['split'],
            condition=inst['condition'], param_name=inst['param_name'],
            param=inst['param'], k=(inst['param'] if inst['param_name'] == 'k'
                                    else None),
            z=(inst['param'] if inst['param_name'] == 'z' else inst['z']),
            task=inst['task_id'], family=task['family'],
            modifier=task['modifier'],
            parsed_family=inst['parsed_family'],
            parsed_modifier=inst['parsed_modifier'],
            required_atoms=inst['required_atoms'],
            missing_required=inst['missing_required'],
            all_required_recalled=inst['all_required_recalled'],
            library=inst['library'], library_size=len(inst['library']),
            route_rule=inst['route_rule'], chosen=inst['chosen'],
            chosen_size=len(inst['chosen']),
            prompt_bytes=inst['prompt_bytes'],
            base_prompt_bytes=inst['base_prompt_bytes'],
            filler_bytes=inst['filler_bytes'],
            target_bytes=inst['target_bytes'],
            status=status,
            model=row.get('model'),
            input=row.get('input'), output=row.get('output'),
            cached=row.get('cached'), reason=row.get('reasoning'),
            finish=row.get('finish'),
            shared=bool(row.get('shared', False)),
            request_digest=row.get('request'),
            receipt_digest=(hashlib.sha256(str(row['receipt']).encode()).hexdigest()
                            if row.get('receipt') else None),
            response_digest=row.get('response'),
            answer_digest=(hashlib.sha256(answer_text.encode()).hexdigest()
                           if answer_text is not None else None),
            score=score,
        )
        rows_public.append(public)
        if answer_text is not None:
            raw_answers.append(dict(
                label=inst['label'], world=inst['world'],
                task=inst['task_id'], split=inst['split'],
                condition=inst['condition'], param=inst['param'],
                answer=answer_text, score=score, status=status,
                receipt=row.get('receipt'), request=row.get('request'),
                response=row.get('response'), model=row.get('model'),
                shared=bool(row.get('shared', False)),
            ))
    protocol.write_json(folder / 'rows_public.json', rows_public)
    protocol.write_json(folder / 'collect.json', dict(
        run_id=run_id, study=STUDY, mode=mode,
        labels=len(instances), unique_prompts=len(unique_digests),
        ok=sum(1 for r in rows_public if r['status'] == 'ok'),
        failed=sum(1 for r in rows_public if r['status'] != 'ok'),
        costs=sched.costs(),
    ))
    # Private raw answers retained outside the repository with 0600.
    rp = private_dir / 'raw_answers.json'
    protocol.write_json(rp, raw_answers)
    try:
        rp.chmod(0o600)
    except OSError:
        pass
    # Write analysis outputs from the table (fail explicitly if incomplete).
    summary = analyze(run_id, rows_public=rows_public)
    print(json.dumps(dict(
        run_id=run_id, labels=len(instances),
        unique_prompts=len(unique_digests),
        ok=sum(1 for r in rows_public if r['status'] == 'ok'),
        failed=sum(1 for r in rows_public if r['status'] != 'ok'),
        status=summary['status'],
        costs=summary['costs'],
    ), sort_keys=True))
    return 0 if summary['status'] != 'INCOMPLETE' else 1


# ---------------------------------------------------------------------------
# Metrics and analysis


def _curve_relative_mae(pred: dict[int, float], obs: dict[int, float],
                        grid: list[int]) -> float:
    base_p = pred[grid[-1]]
    base_o = obs[grid[-1]]
    return mean(abs((pred[k] - base_p) - (obs[k] - base_o)) for k in grid)


def _curve_raw_mae(pred: dict[int, float], obs: dict[int, float],
                   grid: list[int]) -> float:
    return mean(abs(pred[k] - obs[k]) for k in grid)


def _peak(curve: dict[int, float], grid: list[int]) -> int:
    return max(grid, key=lambda k: (curve[k], -k))


def _flat_region(pred: dict[int, float], obs: dict[int, float],
                 grid: list[int], tol: float = FLAT_TOL) -> dict:
    pp = _peak(pred, grid)
    op = _peak(obs, grid)
    pred_near = [k for k in grid if pred[pp] - pred[k] <= tol]
    obs_near = [k for k in grid if obs[op] - obs[k] <= tol]
    pred_f = {1 - k / grid[-1] for k in pred_near}
    obs_f = {1 - k / grid[-1] for k in obs_near}
    return dict(
        tol=tol, pred_peak=pp, obs_peak=op,
        pred_near=pred_near, obs_near=obs_near,
        pred_f=sorted(pred_f, reverse=True),
        obs_f=sorted(obs_f, reverse=True),
        set_distance_f=min((abs(a - b) for a in pred_f for b in obs_f),
                           default=None),
        symmetric_difference=sorted(pred_f ^ obs_f),
        jaccard=(len(pred_f & obs_f) / len(pred_f | obs_f))
        if (pred_f | obs_f) else None,
    )


def _task_rows(rows: list[dict], split: str, condition: str) -> dict:
    """Map task_key -> {param: score} and metadata for one split/condition."""
    out = {}
    for r in rows:
        if r['split'] != split or r['condition'] != condition:
            continue
        key = (r['world'], r['task'])
        rec = out.setdefault(key, dict(
            world=r['world'], task=r['task'], family=r['family'],
            modifier=r['modifier'], scores={}, chosen={},
            parsed_family=r['parsed_family'],
            parsed_modifier=r['parsed_modifier'],
            required_atoms=r['required_atoms'],
            missing_required=r['missing_required'],
            all_required_recalled=r['all_required_recalled'],
            prompt_bytes=r['prompt_bytes'], base_prompt_bytes=r['base_prompt_bytes'],
            filler_bytes=r['filler_bytes'], library=r['library'],
            route_rule=r['route_rule'], status=r['status']))
        if r['status'] == 'ok' and r['score'] is not None:
            rec['scores'][r['param']] = r['score']
            rec['chosen'][r['param']] = r['chosen']
        elif r['param'] not in rec['scores']:
            rec['scores'][r['param']] = None
    return out


def _observed_curve(task_rows: dict, param: int) -> float | None:
    vals = [rec['scores'][param] for rec in task_rows.values()
            if rec['scores'].get(param) is not None]
    if not vals:
        return None
    return mean(vals)


def _predicted_task_curve(pred_doc: dict, split: str, condition: str,
                          task_rows: dict, grid: list[int]) -> tuple[dict, dict]:
    """Return (per-task pred map, mean predicted curve) from sealed predictions."""
    by_task = {}
    for key in task_rows:
        wid, tid = key
        pmap = pred_doc['task_predictions'][wid][split].get(tid, {}).get(condition)
        if pmap is None:
            pmap = {}
        by_task[key] = {int(k): float(v) for k, v in pmap.items()}
    curve = {}
    for param in grid:
        vals = [by_task[key][param] for key in task_rows
                if param in by_task[key]]
        if len(vals) != len(task_rows):
            raise ValueError('prediction missing for ' + condition)
        curve[param] = mean(vals)
    return by_task, curve


def _cluster_bootstrap_curve(task_rows: dict, pred_by_task: dict,
                             grid: list[int], *, reps=BOOT_REPS,
                             seed=BOOT_SEED, relative=True) -> dict:
    """Cluster bootstrap over world x family x modifier (32 clusters)."""
    clusters = defaultdict(list)
    for key, rec in task_rows.items():
        clusters[(rec['world'], rec['family'], rec['modifier'])].append(key)
    keys = sorted(clusters)
    rng = random.Random(seed)
    p_errs, n_errs, raw_p, raw_n, improvements = [], [], [], [], []
    for _ in range(reps):
        sample = []
        for _j in keys:
            sample.extend(clusters[keys[rng.randrange(len(keys))]])
        obs = {}
        pred = {}
        for param in grid:
            obs[param] = mean(task_rows[k]['scores'][param] for k in sample)
            pred[param] = mean(pred_by_task[k][param] for k in sample)
        naive = _linear_naive(pred, grid)
        if relative:
            pe = _curve_relative_mae(pred, obs, grid)
            ne = _curve_relative_mae(naive, obs, grid)
        else:
            pe = _curve_raw_mae(pred, obs, grid)
            ne = _curve_raw_mae(naive, obs, grid)
        p_errs.append(pe)
        n_errs.append(ne)
        raw_p.append(_curve_raw_mae(pred, obs, grid))
        raw_n.append(_curve_raw_mae(naive, obs, grid))
        improvements.append(ne - pe)
    improvements.sort()
    p_errs.sort()
    n_errs.sort()
    raw_p.sort()
    raw_n.sort()
    return dict(
        reps=reps, seed=seed, clusters=len(keys),
        naive_mae=mean(n_errs), pred_mae=mean(p_errs),
        improvement=mean(improvements),
        improvement_lo=improvements[int(0.025 * reps)],
        improvement_hi=improvements[int(0.975 * reps)],
        naive_mae_ci=[n_errs[int(0.025 * reps)], n_errs[int(0.975 * reps)]],
        pred_mae_ci=[p_errs[int(0.025 * reps)], p_errs[int(0.975 * reps)]],
        raw_naive_mae=mean(raw_n), raw_pred_mae=mean(raw_p),
        raw_improvement=mean(a - b for a, b in zip(raw_n, raw_p)),
    )


def _cluster_bootstrap_gap(task_rows: dict, ref_k: int, cand_k: int, *,
                           reps=BOOT_REPS, seed=BOOT_SEED) -> dict:
    """Paired verification pass-rate gap ref - cand; 95% percentile bounds."""
    clusters = defaultdict(list)
    for key, rec in task_rows.items():
        clusters[(rec['world'], rec['family'], rec['modifier'])].append(key)
    keys = sorted(clusters)
    point = (mean(r['scores'][ref_k] for r in task_rows.values()) -
             mean(r['scores'][cand_k] for r in task_rows.values()))
    rng = random.Random(seed)
    bs = []
    for _ in range(reps):
        diffs = []
        for _j in keys:
            for key in clusters[keys[rng.randrange(len(keys))]]:
                diffs.append(task_rows[key]['scores'][ref_k] -
                             task_rows[key]['scores'][cand_k])
        bs.append(mean(diffs))
    bs.sort()
    return dict(
        reference=ref_k, candidate=cand_k,
        point=point, denom=len(task_rows), clusters=len(keys),
        lo=bs[int(0.025 * reps)], hi=bs[int(0.975 * reps)], reps=reps,
    )


def _activation_summary(rows: list[dict], condition: str, param_name: str) -> dict:
    out = {}
    groups = defaultdict(list)
    for r in rows:
        if r['condition'] != condition or r['split'] != 'verification':
            continue
        groups[r['param']].append(r)
    for param, rs in sorted(groups.items()):
        chosen_counts = Counter()
        exact_sets = Counter()
        unrecalled = Counter()
        miss_vals = []
        all_rec = 0
        for r in rs:
            ch = sorted(r['chosen'], key=lambda u: UNITS.index(u)) if r['chosen'] else []
            for u in ch:
                chosen_counts[u] += 1
            exact_sets['|'.join(ch) if ch else '(none)'] += 1
            for u in r['missing_required']:
                unrecalled[u] += 1
            miss_vals.append(len(r['missing_required']))
            if r['all_required_recalled']:
                all_rec += 1
        out[str(param)] = dict(
            n=len(rs),
            mean_chosen_size=mean(len(r['chosen']) for r in rs),
            mean_prompt_bytes=mean(r['prompt_bytes'] for r in rs),
            mean_filler_bytes=mean(r['filler_bytes'] for r in rs),
            chosen_atom_fraction={u: chosen_counts[u] / len(rs) for u in UNITS},
            unrecalled_required_counts={u: unrecalled[u] for u in UNITS},
            all_required_recalled_rate=all_rec / len(rs),
            mean_missing_required=mean(miss_vals),
            exact_chosen_set_counts=dict(sorted(exact_sets.items(),
                                                key=lambda kv: (-kv[1], kv[0]))),
        )
    return out


def _controls(rows: list[dict]) -> dict:
    """Control summary paired against primary at the same k."""
    prim = _task_rows(rows, 'verification', 'primary')
    out = {}
    for control in CONTROLS:
        cur = _task_rows(rows, 'verification', control)
        per_k = {}
        for k in CONTROL_K:
            vals = [rec['scores'].get(k) for rec in cur.values()
                    if rec['scores'].get(k) is not None]
            pvals = [rec['scores'].get(k) for rec in prim.values()
                     if rec['scores'].get(k) is not None]
            pairs = []
            for key, rec in cur.items():
                if key in prim:
                    a = rec['scores'].get(k)
                    b = prim[key]['scores'].get(k)
                    if a is not None and b is not None:
                        pairs.append(a - b)
            # Bootstrap over clusters for paired diff control - primary.
            clusters = defaultdict(list)
            for key, rec in cur.items():
                if key in prim:
                    a = rec['scores'].get(k)
                    b = prim[key]['scores'].get(k)
                    if a is not None and b is not None:
                        clusters[(rec['world'], rec['family'],
                                  rec['modifier'])].append(a - b)
            keys = sorted(clusters)
            rng = random.Random(BOOT_SEED + 31 * k + len(control))
            bs = []
            for _ in range(1000):
                sample = []
                for _j in keys:
                    sample.extend(clusters[keys[rng.randrange(len(keys))]])
                if sample:
                    bs.append(mean(sample))
            bs.sort()
            per_k[str(k)] = dict(
                observed_mean=mean(vals) if vals else None,
                primary_mean=mean(pvals) if pvals else None,
                paired_diff_control_minus_primary=mean(pairs) if pairs else None,
                paired_diff_ci=([bs[int(0.025 * len(bs))],
                                 bs[int(0.975 * len(bs))]] if bs else None),
                n=len(vals),
            )
        out[control] = per_k
    return out


def _world_curves(rows: list[dict], condition: str, split: str,
                  param_name: str) -> dict:
    out = {}
    for wid in sorted({r['world'] for r in rows}):
        sub = [r for r in rows if r['world'] == wid and
               r['split'] == split and r['condition'] == condition]
        if not sub:
            continue
        by = {}
        for r in sub:
            if r['status'] != 'ok' or r['score'] is None:
                continue
            by.setdefault(r['param'], []).append(r['score'])
        out[wid] = {str(k): mean(v) for k, v in sorted(by.items())}
    return out


def analyze(run_id, rows_public=None, write=True):
    folder = protocol.public_run_dir(run_id)
    proto = protocol.read_json(folder / 'protocol.json')
    pred_doc = protocol.read_json(folder / 'predictions_public.json')
    if rows_public is None:
        rows_public = protocol.read_json(folder / 'rows_public.json')
    costs = protocol.read_json(folder / 'collect.json')['costs'] \
        if (folder / 'collect.json').exists() else None
    ok = [r for r in rows_public if r['status'] == 'ok' and r['score'] is not None]
    incomplete = (len(ok) != len(rows_public))
    # Primary task rows for selection and verification.
    sel_rows = _task_rows(rows_public, 'selection', 'primary')
    ver_rows = _task_rows(rows_public, 'verification', 'primary')
    # Restrict to complete grids; if any missing, mark incomplete.
    for name, tr in (('selection', sel_rows), ('verification', ver_rows)):
        for key, rec in tr.items():
            if any(rec['scores'].get(k) is None for k in K_GRID):
                incomplete = True
    # Observed primary curves.
    sel_obs = {k: _observed_curve(sel_rows, k) for k in K_GRID} if sel_rows else {}
    ver_obs = {k: _observed_curve(ver_rows, k) for k in K_GRID} if ver_rows else {}
    # Predicted curves from sealed task predictions.
    sel_pred_by_task, sel_pred = _predicted_task_curve(
        pred_doc, 'selection', 'primary', sel_rows, K_GRID) if sel_rows else ({}, {})
    ver_pred_by_task, ver_pred = _predicted_task_curve(
        pred_doc, 'verification', 'primary', ver_rows, K_GRID) if ver_rows else ({}, {})
    # Naive curves from predicted endpoints (full observed data).
    sel_naive = _linear_naive(sel_pred, K_GRID) if len(sel_pred) == len(K_GRID) else {}
    ver_naive = _linear_naive(ver_pred, K_GRID) if len(ver_pred) == len(K_GRID) else {}
    # Peaks.
    pred_peak_sel = _peak(sel_pred, K_GRID) if len(sel_pred) == len(K_GRID) else None
    pred_peak_ver = _peak(ver_pred, K_GRID) if len(ver_pred) == len(K_GRID) else None
    sel_peak = _peak({k: v for k, v in sel_obs.items() if v is not None},
                     [k for k in K_GRID if sel_obs.get(k) is not None]) \
        if sel_obs and all(v is not None for v in sel_obs.values()) else None
    ver_peak = _peak({k: v for k, v in ver_obs.items() if v is not None},
                     [k for k in K_GRID if ver_obs.get(k) is not None]) \
        if ver_obs and all(v is not None for v in ver_obs.values()) else None
    # Verification curve MAE / bootstrap (only if complete and predictions OK).
    mae = None
    gap_pred_ver = gap_sel_ver = gap_pred_sel = None
    if (not incomplete and len(ver_obs) == len(K_GRID) and
            all(v is not None for v in ver_obs.values())):
        obs_curve = {k: float(ver_obs[k]) for k in K_GRID}
        pred_curve = {k: float(ver_pred[k]) for k in K_GRID}
        naive_curve = {k: float(ver_naive[k]) for k in K_GRID}
        pe_rel = _curve_relative_mae(pred_curve, obs_curve, K_GRID)
        ne_rel = _curve_relative_mae(naive_curve, obs_curve, K_GRID)
        pe_raw = _curve_raw_mae(pred_curve, obs_curve, K_GRID)
        ne_raw = _curve_raw_mae(naive_curve, obs_curve, K_GRID)
        boot = _cluster_bootstrap_curve(
            ver_rows, ver_pred_by_task, K_GRID, relative=True)
        mae = dict(
            relative_pred=pe_rel, relative_naive=ne_rel,
            relative_improvement=ne_rel - pe_rel,
            relative_improvement_lo=boot['improvement_lo'],
            relative_improvement_hi=boot['improvement_hi'],
            relative_pred_ci=boot['pred_mae_ci'],
            relative_naive_ci=boot['naive_mae_ci'],
            raw_pred=pe_raw, raw_naive=ne_raw,
            raw_improvement=ne_raw - pe_raw,
            raw_improvement_lo=boot['raw_improvement'],
            bootstrap=boot,
        )
        # Regrets using fixed peaks.
        if ver_peak is not None:
            gap_pred_ver = _cluster_bootstrap_gap(
                ver_rows, ver_peak, pred_peak_sel, seed=BOOT_SEED + 1)
            gap_sel_ver = _cluster_bootstrap_gap(
                ver_rows, ver_peak, sel_peak, seed=BOOT_SEED + 2)
            gap_pred_sel = _cluster_bootstrap_gap(
                ver_rows, sel_peak, pred_peak_sel, seed=BOOT_SEED + 3)
    # Cross condition verification metrics.
    cross_rows = _task_rows(rows_public, 'verification', 'cross')
    cross_sel_rows = _task_rows(rows_public, 'selection', 'cross')
    cross_metrics = None
    if (cross_rows and not incomplete and
            all(rec['scores'].get(z) is not None
                for rec in cross_rows.values() for z in Z_GRID)):
        _, cross_pred = _predicted_task_curve(
            pred_doc, 'verification', 'cross', cross_rows, Z_GRID)
        _, cross_sel_pred = _predicted_task_curve(
            pred_doc, 'selection', 'cross', cross_sel_rows, Z_GRID) \
            if cross_sel_rows else ({}, {})
        cross_obs = {z: _observed_curve(cross_rows, z) for z in Z_GRID}
        cross_naive = _linear_naive(cross_pred, Z_GRID)
        cross_sel_obs = {z: _observed_curve(cross_sel_rows, z) for z in Z_GRID} \
            if cross_sel_rows else {}
        cp_peak = _peak(cross_sel_pred, Z_GRID) if cross_sel_pred else None
        cs_peak = _peak(cross_sel_obs, Z_GRID) if cross_sel_obs else None
        co_peak = _peak(cross_obs, Z_GRID)
        gap = None
        if cp_peak is not None:
            cross_boot = _cluster_bootstrap_curve(
                cross_rows,
                {key: {int(k): float(v) for k, v in
                       pred_doc['task_predictions'][key[0]]['verification']
                       [key[1]]['cross'].items()}
                 for key in cross_rows},
                Z_GRID, relative=True, seed=BOOT_SEED + 11)
            gap = _cluster_bootstrap_gap(cross_rows, co_peak, cp_peak,
                                         seed=BOOT_SEED + 12)
            cross_metrics = dict(
                observed={str(z): cross_obs[z] for z in Z_GRID},
                predicted={str(z): cross_pred[z] for z in Z_GRID},
                naive={str(z): cross_naive[z] for z in Z_GRID},
                relative_mae_pred=_curve_relative_mae(cross_pred, cross_obs, Z_GRID),
                relative_mae_naive=_curve_relative_mae(cross_naive, cross_obs, Z_GRID),
                relative_improvement=(
                    _curve_relative_mae(cross_naive, cross_obs, Z_GRID) -
                    _curve_relative_mae(cross_pred, cross_obs, Z_GRID)),
                relative_improvement_lo=cross_boot['improvement_lo'],
                relative_improvement_hi=cross_boot['improvement_hi'],
                predicted_selection_peak=cp_peak,
                selection_peak=cs_peak,
                verification_peak=co_peak,
                regret_pred_vs_ver=gap,
            )
    # Gate evaluation (development).
    gates = dict(
        verify_table_complete=not incomplete,
    )
    if mae is not None and gap_pred_ver is not None and gap_sel_ver is not None \
            and gap_pred_sel is not None:
        gates.update(
            mae_improvement_lb_gt_0=mae['relative_improvement_lo'] > 0.0,
            loss_ub_le_0_02=gap_pred_sel['hi'] <= REG_GATE,
            regret_pred_vs_ver_ub_le_0_02=gap_pred_ver['hi'] <= REG_GATE,
            regret_sel_vs_ver_ub_le_0_02=gap_sel_ver['hi'] <= REG_GATE,
        )
        gates['gate_pass'] = bool(
            gates['verify_table_complete'] and gates['mae_improvement_lb_gt_0']
            and gates['loss_ub_le_0_02'])
    else:
        gates.update(
            mae_improvement_lb_gt_0=False,
            loss_ub_le_0_02=False,
            regret_pred_vs_ver_ub_le_0_02=False,
            regret_sel_vs_ver_ub_le_0_02=False,
            gate_pass=False)
    gates['gate_pass'] = bool(not incomplete and gates.get('gate_pass'))
    status = 'INCOMPLETE' if incomplete else (
        'PASS' if gates.get('gate_pass') else 'FAIL')
    # Flat region and inverted-U diagnostics.
    flat = None
    inverted_u = None
    if mae is not None and ver_obs:
        obs_curve = {k: float(ver_obs[k]) for k in K_GRID}
        pred_curve = {k: float(ver_pred[k]) for k in K_GRID}
        flat = _flat_region(pred_curve, obs_curve, K_GRID, FLAT_TOL)
        if ver_peak is not None:
            p0 = _cluster_bootstrap_gap(ver_rows, ver_peak, K_GRID[0],
                                        reps=2000, seed=BOOT_SEED + 21)
            pN = _cluster_bootstrap_gap(ver_rows, ver_peak, K_GRID[-1],
                                        reps=2000, seed=BOOT_SEED + 22)
            inverted_u = dict(
                peak_vs_k0=p0, peak_vs_kN=pN,
                interior_peak_both_ends=(p0['lo'] > 0 and pN['lo'] > 0),
            )
    controls = _controls(rows_public)
    activation = {}
    for cond in ('primary', 'cross') + CONTROLS:
        activation[cond] = _activation_summary(rows_public, cond,
                                               'z' if cond == 'cross' else 'k')
    # Include selection activation too via primary summary? Add selection.
    activation_selection = _activation_summary_selection(rows_public)
    activation_selection_cross = _activation_summary_cross_selection(rows_public)
    summary = dict(
        schema='noesis.phase05r.library.summary.v1',
        run_id=run_id, study=STUDY,
        protocol_hash=protocol.digest(proto),
        protocol_locked_at=proto['created'],
        model=proto['model'],
        status=status,
        note=('Block D development engineering study on two House-v3 worlds '
              'with a real provider response table. No confirmatory scientific '
              'claim is made; old B1 per-question injection curves are not '
              'renamed as library-level evidence.'),
        denominators=dict(
            selection_tasks=len(sel_rows), verification_tasks=len(ver_rows),
            verification_clusters=len({
                (r['world'], r['family'], r['modifier'])
                for r in ver_rows.values()}),
            labels=len(rows_public), ok_rows=len(ok),
            unique_provider_prompts=protocol.read_json(
                folder / 'collect.json')['unique_prompts']
            if (folder / 'collect.json').exists() else None,
        ),
        primary=dict(
            condition='fixed_z_vary_k', fixed_z=FIXED_Z, k_grid=K_GRID,
            selection=dict(
                observed={str(k): sel_obs.get(k) for k in K_GRID},
                predicted={str(k): sel_pred.get(k) for k in K_GRID},
                naive={str(k): sel_naive.get(k) for k in K_GRID},
                predicted_by_world=pred_doc['worlds'],
                predicted_peak=pred_peak_sel, selection_peak=sel_peak,
                observed_by_world=_world_curves(rows_public, 'primary',
                                                 'selection', 'k'),
            ),
            verification=dict(
                observed={str(k): ver_obs.get(k) for k in K_GRID},
                predicted={str(k): ver_pred.get(k) for k in K_GRID},
                naive={str(k): ver_naive.get(k) for k in K_GRID},
                predicted_peak_verification=pred_peak_ver,
                verification_peak=ver_peak,
                observed_by_world=_world_curves(rows_public, 'primary',
                                                 'verification', 'k'),
            ),
            mae=mae,
            regret=dict(
                primary_loss_pred_vs_selection=gap_pred_sel,
                descriptive_pred_vs_ver=gap_pred_ver,
                descriptive_sel_vs_ver=gap_sel_ver),
            flat=flat,
            inverted_u=inverted_u,
            boundaries=dict(
                predicted_peak_interior=(
                    pred_peak_sel is not None and
                    pred_peak_sel not in (K_GRID[0], K_GRID[-1])),
                empirical_verification_peak_interior=(
                    ver_peak is not None and
                    ver_peak not in (K_GRID[0], K_GRID[-1])),
                selection_peak_interior=(
                    sel_peak is not None and
                    sel_peak not in (K_GRID[0], K_GRID[-1])),
            ),
        ),
        cross=cross_metrics,
        controls=controls,
        activation=activation,
        activation_selection=activation_selection,
        activation_selection_cross=activation_selection_cross,
        gates=gates,
        costs=costs,
        excluded_data=('no old 05B confirmatory rows reused as new evidence; '
                       'selection and verification splits only'),
        raw_receipts=('kept outside repository under private library run '
                      'directory; public rows carry digests only'),
    )
    if write:
        protocol.write_json(folder / 'summary.json', summary)
    return summary


def _activation_summary_selection(rows: list[dict]) -> dict:
    out = {}
    groups = defaultdict(list)
    for r in rows:
        if r['condition'] != 'primary' or r['split'] != 'selection':
            continue
        groups[r['param']].append(r)
    for param, rs in sorted(groups.items()):
        chosen_counts = Counter()
        unrecalled = Counter()
        all_rec = 0
        miss_vals = []
        for r in rs:
            for u in r['chosen']:
                chosen_counts[u] += 1
            for u in r['missing_required']:
                unrecalled[u] += 1
            miss_vals.append(len(r['missing_required']))
            if r['all_required_recalled']:
                all_rec += 1
        out[str(param)] = dict(
            n=len(rs),
            mean_chosen_size=mean(len(r['chosen']) for r in rs),
            chosen_atom_fraction={u: chosen_counts[u] / len(rs) for u in UNITS},
            unrecalled_required_counts={u: unrecalled[u] for u in UNITS},
            all_required_recalled_rate=all_rec / len(rs),
            mean_missing_required=mean(miss_vals),
        )
    return out


def _activation_summary_cross_selection(rows: list[dict]) -> dict:
    out = {}
    groups = defaultdict(list)
    for r in rows:
        if r['condition'] != 'cross' or r['split'] != 'selection':
            continue
        groups[r['param']].append(r)
    for param, rs in sorted(groups.items()):
        chosen_counts = Counter()
        unrecalled = Counter()
        all_rec = 0
        miss_vals = []
        for r in rs:
            for u in r['chosen']:
                chosen_counts[u] += 1
            for u in r['missing_required']:
                unrecalled[u] += 1
            miss_vals.append(len(r['missing_required']))
            if r['all_required_recalled']:
                all_rec += 1
        out[str(param)] = dict(
            n=len(rs),
            mean_chosen_size=mean(len(r['chosen']) for r in rs),
            chosen_atom_fraction={u: chosen_counts[u] / len(rs) for u in UNITS},
            unrecalled_required_counts={u: unrecalled[u] for u in UNITS},
            all_required_recalled_rate=all_rec / len(rs),
            mean_missing_required=mean(miss_vals),
        )
    return out


# ---------------------------------------------------------------------------
# Verification


def verify(run_id, study=None):
    if study not in (None, 'library'):
        raise ValueError('verify supports library')
    folder = protocol.public_run_dir(run_id)
    proto = protocol.read_json(folder / 'protocol.json')
    private_doc, private_dir = _load_private(run_id)
    worlds = private_doc['worlds']
    errors = []
    # 1) Task/prediction isolation and recomputation.
    rows_public = protocol.read_json(folder / 'rows_public.json')
    tasks_public = protocol.read_json(folder / 'tasks_public.json')
    pred_doc = protocol.read_json(folder / 'predictions_public.json')
    pub_blob = json.dumps(tasks_public, sort_keys=True)
    for bad in ['"answer"', '"required"', '"vals"', '"extra"', 'cds_']:
        if bad in pub_blob:
            errors.append('public tasks leak ' + bad)
    instances = _make_instances(proto, worlds)
    if len(instances) != proto.get('planned_labels'):
        errors.append('instance count drift')
    pred_re = build_predictions(proto, instances)
    if pred_re != pred_doc:
        errors.append('sealed predictions do not match recomputation')
    expected_labels = {x['label'] for x in instances}
    actual_labels = [r['label'] for r in rows_public]
    if len(actual_labels) != len(set(actual_labels)):
        errors.append('duplicate public row labels')
    if set(actual_labels) != expected_labels:
        errors.append('public row label set mismatch')
    by_label = {r['label']: r for r in rows_public}
    inst_by_label = {x['label']: x for x in instances}
    answers = _task_answer_map(private_doc)
    # 2) Private attempts and receipts.
    attempts_path = private_dir / 'attempts.jsonl'
    attempts_by_request = {}
    attempts_by_label = {}
    raw_dir = private_dir / 'raw'
    if not attempts_path.exists():
        errors.append('private attempts missing')
    else:
        for line in attempts_path.read_text().splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get('status') == 'ok':
                attempts_by_request[row['request']] = row
                attempts_by_label[row['label']] = row
                raw_path = raw_dir / f'{row["response"]}.json'
                if not raw_path.exists():
                    errors.append('missing raw receipt')
                elif protocol.sha256_file(raw_path) != row.get('response'):
                    errors.append('raw receipt digest mismatch')
    # Every public row must be traceable and correctly scored.
    for inst in instances:
        r = by_label.get(inst['label'])
        if r is None:
            continue
        task = answers[(inst['world'], inst['task_id'])]
        if r['chosen'] != inst['chosen']:
            errors.append('chosen mismatch ' + r['label'])
        if r['prompt_bytes'] > MAX_PROMPT_BYTES:
            errors.append('prompt too long ' + r['label'])
        if len(r['chosen']) > inst['z']:
            errors.append('z cap violated ' + r['label'])
        if any(u not in r['library'] for u in r['chosen']):
            errors.append('chosen outside library ' + r['label'])
        if r['base_prompt_bytes'] + r['filler_bytes'] != r['prompt_bytes']:
            errors.append('prompt byte decomposition mismatch ' + r['label'])
        if inst['condition'] == 'equal_length':
            if r['target_bytes'] != r['prompt_bytes']:
                errors.append('equal length target mismatch ' + r['label'])
        if r['status'] != 'ok':
            if r['score'] is not None:
                errors.append('failed row has score ' + r['label'])
            continue
        if r['model'] != proto['model']['served']:
            errors.append('served model mismatch ' + r['label'])
        a = attempts_by_request.get(r['request_digest'])
        if a is None:
            errors.append('no private attempt for public row ' + r['label'])
            continue
        if a.get('status') != 'ok':
            errors.append('attempt not ok ' + r['label'])
        if r['receipt_digest'] != hashlib.sha256(
                str(a.get('receipt')).encode()).hexdigest():
            errors.append('receipt digest mismatch ' + r['label'])
        if r.get('response_digest') != a.get('response'):
            errors.append('response digest mismatch ' + r['label'])
        if r.get('input') != a.get('input') or r.get('output') != a.get('output'):
            errors.append('usage mismatch ' + r['label'])
        raw_path = raw_dir / f'{a.get("response")}.json'
        if not raw_path.exists():
            errors.append('raw receipt file missing ' + r['label'])
        else:
            raw = protocol.read_json(raw_path)
            expected = a.get('answer')
            if expected is not None:
                raw_ans = ((raw.get('choices') or [{}])[0].get('message') or
                           {}).get('content')
                if raw_ans != expected:
                    errors.append('raw answer differs from attempt ' + r['label'])
                if r['answer_digest'] != hashlib.sha256(
                        str(expected).encode()).hexdigest():
                    errors.append('answer digest mismatch ' + r['label'])
                if r['score'] != _score(task, expected):
                    errors.append('score mismatch ' + r['label'])
            elif r['score'] is not None:
                errors.append('score present without answer ' + r['label'])
    # 3) Summary recomputation.
    summary = protocol.read_json(folder / 'summary.json')
    re_summary = analyze(run_id, rows_public=rows_public, write=False)
    # Compare key deterministic structures (ignore costs/note already same).
    for key in ('status', 'primary', 'cross', 'controls', 'activation',
                'activation_selection', 'activation_selection_cross',
                'gates', 'denominators'):
        if summary.get(key) != re_summary.get(key):
            errors.append('summary mismatch ' + key)
    if summary.get('protocol_hash') != protocol.digest(proto):
        errors.append('protocol hash mismatch')
    if not (private_dir / 'raw_answers.json').exists():
        errors.append('private raw answers missing')
    # Public artifact sanitization and absence of private references.
    forbidden = ['cds_', '/data/yjh/noesis_private', 'answer_text']
    for name in ['protocol.json', 'plan.json', 'tasks_public.json',
                 'predictions_public.json', 'rows_public.json',
                 'collect.json', 'summary.json']:
        p = folder / name
        if not p.exists():
            errors.append('missing public artifact ' + name)
            continue
        text = p.read_text()
        for bad in forbidden:
            if bad in text:
                errors.append(f'public artifact {name} contains {bad}')
        try:
            json.loads(text)
        except Exception as exc:  # noqa: BLE001
            errors.append(f'invalid json {name}: {exc}')
    failed_rows = sum(1 for r in rows_public if r['status'] != 'ok')
    if failed_rows:
        errors.append(f'failed rows present: {failed_rows}')
    result = dict(
        run_id=run_id, study=STUDY,
        status='PASS' if not errors else 'FAIL',
        errors=errors,
        labels=len(instances),
        ok_rows=sum(1 for r in rows_public if r['status'] == 'ok'),
        failed_rows=failed_rows,
        unique_provider_prompts=protocol.read_json(
            folder / 'collect.json')['unique_prompts']
        if (folder / 'collect.json').exists() else None,
        protocol_hash=protocol.digest(proto),
        protocol_locked_at=proto['created'],
        table_complete=all(r['status'] == 'ok' for r in rows_public),
    )
    protocol.write_json(folder / 'verify.json', result)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['status'] == 'PASS' else 1


def report(run_id, study=None):
    if study not in (None, 'library'):
        raise ValueError('report supports library')
    folder = protocol.public_run_dir(run_id)
    proto = protocol.read_json(folder / 'protocol.json')
    summary = protocol.read_json(folder / 'summary.json')
    verify_doc = protocol.read_json(folder / 'verify.json') \
        if (folder / 'verify.json').exists() else None
    compact = dict(
        schema='noesis.phase05r.library.report.v1',
        run_id=run_id, study=STUDY,
        protocol_hash=protocol.digest(proto),
        protocol_locked_at=proto['created'], model=proto['model'],
        verify_status=verify_doc['status'] if verify_doc else None,
        status=summary['status'],
        gates=summary['gates'],
        denominators=summary['denominators'],
        primary=summary['primary'],
        cross=summary['cross'],
        controls=summary['controls'],
        activation=summary['activation'],
        costs=summary['costs'],
        note=summary['note'],
    )
    protocol.write_json(folder / 'report.json', compact)
    print(json.dumps(dict(
        run_id=run_id, verify_status=compact['verify_status'],
        status=compact['status'], gates=compact['gates'],
        denominators=compact['denominators'],
        costs=compact['costs'],
        note=compact['note']), sort_keys=True))
    return 0
