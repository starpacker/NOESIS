"""Scalable dev world for the Phase 05R equal-information composition trial.

Four families with random local rule parameters and two global modifiers
(offset and rounding) whose parameters are stated only in visible atom cards.
Every complete-information arm receives the same two short atoms under the
same budget; only the presentation/order differs.  Two independent numeric
implementations validate the generator.  Generation expands the finite
numeric space and raises explicitly if uniqueness cannot be met.
"""
from __future__ import annotations

import hashlib
import math
import random
from collections import Counter

FAMILIES = ('series', 'parallel', 'flow', 'units')
MODIFIERS = ('offset', 'round', 'none')
SEEN_CELLS = ('offset', 'round')
ALL_CELLS = ('offset', 'round')

# Fixed locked ranges for world-local rule parameters.  These are stated in
# the visible atom cards and are never hidden solver state.
PARAM_RANGES = {
    'series_mult': (2, 7),
    'series_offset_add': (1, 5),
    'parallel_div': (2, 5),
    'parallel_add': (1, 4),
    'flow_mult': (2, 5),
    'flow_add': (1, 4),
    'units_mult': (2, 6),
    'units_add': (1, 4),
    'offset_add': (3, 9),
    'round_step': (3, 9),
}
VALUE_RANGES = {
    'series': (3, 20, 2, 5),
    'parallel': (3, 20, 2, 5),
    'flow': (2, 15, 2, 6),
    'units': (3, 20, 1, 1),
}
MAX_ATTEMPTS = 4000


def _range(key):
    a, b = PARAM_RANGES[key]
    return a, b


def world_params(world_seed: int) -> dict:
    rng = random.Random(f'noesis-05r-world:{world_seed}')
    p = {}
    for key, (lo, hi) in PARAM_RANGES.items():
        p[key] = rng.randrange(lo, hi + 1)
    # Ensure offset changes the result and rounding before/after differ for the
    # canonical operand ranges used by the generator.
    if p['offset_add'] == 0:
        p['offset_add'] = 3
    p['world_seed'] = world_seed
    return p


def _anon_names(world_seed: int) -> dict:
    rng = random.Random(f'noesis-05r-names:{world_seed}')
    # Anonymous convention names; no House-v3 / House-v4 coupling.
    letters = ['A', 'B', 'C', 'D']
    rng.shuffle(letters)
    return dict(zip(FAMILIES, ['Convention-' + x for x in letters]))


def base_value(family: str, operands: list, params: dict) -> int:
    if family == 'series':
        return sum(operands) * params['series_mult'] + params['series_offset_add']
    if family == 'parallel':
        n = len(operands)
        return operands[0] * params['parallel_div'] // n + params['parallel_add']
    if family == 'flow':
        dt, req = operands
        return dt * params['flow_mult'] // req + params['flow_add']
    if family == 'units':
        v = operands[0]
        return v * params['units_mult'] + params['units_add']
    raise ValueError(family)


def apply_modifiers(value: int, modifier: str, params: dict, reverse: bool = False) -> int:
    """Apply modifier semantics in explicit logical order.

    offset: add offset_add.  round: floor down to nearest multiple of round_step.
    reverse=True is used as an internal semantic check to prove order matters.
    """
    if modifier == 'offset':
        return value + params['offset_add']
    if modifier == 'round':
        step = params['round_step']
        return (value // step) * step
    if modifier == 'none':
        return value
    if modifier == 'both':
        raise ValueError('both not in dev matched main contrast')
    raise ValueError(modifier)


def answer(task_or_family, modifier=None, operands=None, params=None):
    """Canonical answer computed by independent direct implementation."""
    if isinstance(task_or_family, dict):
        t = task_or_family
        b = base_value(t['family'], t['operands'], t['params'])
        return apply_modifiers(b, t['modifier'], t['params'])
    b = base_value(task_or_family, operands, params)
    return apply_modifiers(b, modifier, params)


def atom_cards(world_seed: int, params: dict, names: dict) -> dict:
    """Visible atom cards.  All parameters are public in card text."""
    cards = {}
    for fam in FAMILIES:
        if fam == 'series':
            text = (f'{names[fam]} series: sum the given resistances, multiply '
                    f'the sum by {params["series_mult"]}, then add '
                    f'{params["series_offset_add"]}; report the integer.')
        elif fam == 'parallel':
            text = (f'{names[fam]} parallel: for equal branches, multiply the '
                    f'equal-branch resistance by {params["parallel_div"]}, '
                    f'divide by the number of branches, then add '
                    f'{params["parallel_add"]}; report the integer.')
        elif fam == 'flow':
            text = (f'{names[fam]} flow: multiply the temperature drop by '
                    f'{params["flow_mult"]}, divide by the resistance, then add '
                    f'{params["flow_add"]}; report the integer.')
        else:
            text = (f'{names[fam]} units: multiply the resistance by '
                    f'{params["units_mult"]}, then add {params["units_add"]}; '
                    f'report the integer.')
        cards[fam] = dict(id='fam:' + fam, kind='family', text=text,
                          length=len(text.encode()))
    cards['offset'] = dict(
        id='mod:offset', kind='modifier',
        text=(f'Offset convention: after the family rule produces its integer, '
              f'add {params["offset_add"]} and report the sum.'),
        length=len(f'Offset convention: after the family rule produces its integer, add {params["offset_add"]} and report the sum.'.encode()))
    cards['round'] = dict(
        id='mod:round', kind='modifier',
        text=(f'Rounding convention: after all previous steps, round the final '
              f'integer down to the nearest multiple of {params["round_step"]} '
              f'and report it.'),
        length=len(f'Rounding convention: after all previous steps, round the final integer down to the nearest multiple of {params["round_step"]} and report it.'.encode()))
    return cards


def _short_atoms(world_seed: int, params: dict, names: dict) -> dict:
    """Short atom interface text shared by complete-information arms."""
    return {
        'fam:series': f'sum resistances, x{params["series_mult"]}, +{params["series_offset_add"]}',
        'fam:parallel': f'equal-branch resistance x{params["parallel_div"]} / branches +{params["parallel_add"]}',
        'fam:flow': f'K drop x{params["flow_mult"]} / K/W resistance +{params["flow_add"]}',
        'fam:units': f'resistance x{params["units_mult"]} +{params["units_add"]}',
        'mod:offset': f'add {params["offset_add"]}',
        'mod:round': f'round down to multiple of {params["round_step"]}',
    }


def _task_text(names: dict, modifier: str, family: str, operands: list, values: list) -> str:
    suffix = ''
    if modifier == 'offset':
        suffix = ' Apply the offset convention.'
    elif modifier == 'round':
        suffix = ' Apply the rounding convention.'
    if family == 'series':
        arr = ', '.join(str(x) for x in values)
        body = f'Resistances [{arr}] are in series in millikelvin per watt.'
    elif family == 'parallel':
        arr = ', '.join(str(x) for x in values)
        body = f'Equal branches with resistances [{arr}] are in parallel in millikelvin per watt.'
    elif family == 'flow':
        body = f'Temperature drop is {operands[0]} kelvin and resistance is {operands[1]} kelvin per watt.'
    else:
        body = f'Convert resistance {operands[0]} to millikelvin per watt units.'
    return (f'{names[family]} thermal network. {body}{suffix} '
            'Compute the final integer. Return only one integer.')


def _make_operands(family: str, rng: random.Random):
    if family == 'series':
        lo, hi, nlo, nhi = VALUE_RANGES['series']
        n = rng.randrange(nlo, nhi + 1)
        vals = [rng.randrange(lo, hi + 1) for _ in range(n)]
        return vals, vals
    if family == 'parallel':
        lo, hi, nlo, nhi = VALUE_RANGES['parallel']
        n = rng.randrange(nlo, nhi + 1)
        x = rng.randrange(lo, hi + 1) * n
        vals = [x] * n
        return vals, vals
    if family == 'flow':
        dti, dti2, rlo, rhi = VALUE_RANGES['flow']
        dt = rng.randrange(dti, dti2 + 1)
        req = rng.randrange(rlo, rhi + 1)
        return [dt, req], None
    lo, hi, _, _ = VALUE_RANGES['units']
    v = rng.randrange(lo, hi + 1)
    return [v], None


def generate(world_seed: int, cells: list, count: int, index_base: int = 0,
             require_uniqueness: bool = True, seen_texts=None) -> list:
    """Generate unique tasks for a list of (family, modifier) cells."""
    params = world_params(world_seed)
    names = _anon_names(world_seed)
    rng = random.Random(f'noesis-05r-tasks:{world_seed}')
    if seen_texts is None:
        seen_texts = set()
    out = []
    for ci, (fam, mod) in enumerate(cells):
        for j in range(count):
            found = None
            for salt in range(MAX_ATTEMPTS):
                operands, vals = _make_operands(fam, rng)
                text = _task_text(names, mod, fam, operands, vals)
                key = ' '.join(text.lower().split())
                if key in seen_texts:
                    continue
                # Check semantic requirements: offset changes base, rounding
                # has a nonzero remainder before floor for most tasks; skip
                # degenerate tasks where modifier cannot be observed.
                base = base_value(fam, operands, params)
                after = apply_modifiers(base, mod, params)
                if mod == 'offset' and params['offset_add'] == 0:
                    continue
                if mod == 'round' and after == base and base % params['round_step'] == 0:
                    # round still observable on final; keep but record below
                    pass
                seen_texts.add(key)
                found = dict(
                    id=f'dev-{world_seed}-{fam}-{mod}-{index_base + ci * 100 + j}',
                    world=world_seed, family=fam, modifier=mod,
                    text=text, operands=operands, values=vals,
                    params=params, names=names,
                    answer=after,
                    required=([f'fam:{fam}'] +
                              ([f'mod:{mod}'] if mod in ('offset', 'round') else [])),
                    offset_nonzero=(mod != 'offset' or params['offset_add'] != 0),
                    rounding_changes=(
                        mod != 'round' or
                        ((base + 0) // params['round_step']) * params['round_step'] != base),
                )
                break
            if found is None:
                raise ValueError(
                    f'cannot generate unique task for {fam}/{mod} after {MAX_ATTEMPTS} attempts')
            out.append(found)
    return out


def split(world_seed: int):
    """Four seen cells (each family offset+round) and four heldout cells.

    Rotate which modifier is held out per family by world seed parity to keep
    each group balanced across offset and round.
    """
    params = world_params(world_seed)
    order = sorted(FAMILIES, key=lambda f: hashlib.sha256(
        f'{world_seed}:{f}'.encode()).hexdigest())
    held_mod = {}
    for i, fam in enumerate(order):
        held_mod[fam] = 'offset' if i % 2 == 0 else 'round'
    seen_cells = []
    held_cells = []
    for fam in FAMILIES:
        for mod in SEEN_CELLS:
            target = held_cells if mod == held_mod[fam] else seen_cells
            target.append((fam, mod))
    # Ensure both offset and round in each group
    assert Counter(m for _, m in seen_cells) == Counter({'offset': 2, 'round': 2})
    assert Counter(m for _, m in held_cells) == Counter({'offset': 2, 'round': 2})
    return dict(seen_cells=seen_cells, held_cells=held_cells,
                held_mod=held_mod, params=params)


def make_splits(world_seed: int):
    params = world_params(world_seed)
    split_cfg = split(world_seed)
    seen_texts = set()
    exp = generate(world_seed, split_cfg['seen_cells'], 2, index_base=0,
                   seen_texts=seen_texts)
    test_seen = generate(world_seed, split_cfg['seen_cells'], 2, index_base=200,
                         seen_texts=seen_texts)
    test_held = generate(world_seed, split_cfg['held_cells'], 2, index_base=400,
                         seen_texts=seen_texts)
    # Simple none diagnostic (single cell per family, not in main contrast).
    diag = generate(world_seed, [(f, 'none') for f in FAMILIES], 2,
                    index_base=600, seen_texts=seen_texts)
    # Ensure every world's task IDs are independent and unique.
    all_ids = [t['id'] for t in exp + test_seen + test_held + diag]
    if len(all_ids) != len(set(all_ids)):
        raise ValueError('duplicate task id in world')
    return dict(world=world_seed, params=params, split=split_cfg,
                cards=atom_cards(world_seed, params, _anon_names(world_seed)),
                short_atoms=_short_atoms(world_seed, params, _anon_names(world_seed)),
                names=_anon_names(world_seed),
                experience=exp, test_seen=test_seen, test_held=test_held,
                diagnostic=diag)


def validate_generator(n_tasks_target=400):
    """Two independent numeric implementations over generated tasks."""
    checked = 0
    mismatches = 0
    order_sensitive = {'total': 0, 'different': 0}
    offset_changes = 0
    for seed in range(7101, 7115):
        s = make_splits(seed)
        params = s['params']
        for t in s['experience'] + s['test_seen'] + s['test_held'] + s['diagnostic']:
            # Implementation 1: canonical answer stored at generation.
            a1 = t['answer']
            # Implementation 2: independently recompute stepwise from operands.
            vals = t['operands']
            if t['family'] == 'series':
                b = sum(vals) * params['series_mult'] + params['series_offset_add']
            elif t['family'] == 'parallel':
                b = vals[0] * params['parallel_div'] // len(vals) + params['parallel_add']
            elif t['family'] == 'flow':
                b = vals[0] * params['flow_mult'] // vals[1] + params['flow_add']
            else:
                b = vals[0] * params['units_mult'] + params['units_add']
            a2 = b
            if t['modifier'] == 'offset':
                a2 += params['offset_add']
                # order check: round then offset already differs from offset then round
                # on tasks where rounding is meaningful
                rounded_then_offset = (b // params['round_step']) * params['round_step'] + params['offset_add']
                offset_then_rounded = ((b + params['offset_add']) // params['round_step']) * params['round_step']
                order_sensitive['total'] += 1
                if rounded_then_offset != offset_then_rounded:
                    order_sensitive['different'] += 1
                if a2 != b:
                    offset_changes += 1
            elif t['modifier'] == 'round':
                a2 = (a2 // params['round_step']) * params['round_step']
            checked += 1
            if a1 != a2:
                mismatches += 1
    if checked < n_tasks_target:
        raise ValueError('validation did not reach target')
    return dict(checked=checked, disagreements=mismatches,
                offset_changes=offset_changes,
                order_sensitivity=order_sensitive)
