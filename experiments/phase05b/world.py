"""House-v3 convention world for Phase 05B experiments.

Tasks combine a network family (series, parallel, flow, units) with optional
offset and rounding conventions. Knowledge units encode those conventions as
general prose; the reference answer is computed canonically. Two extra units
(stale series multiplier and verbose note) create conflict/crowding for
forgetting experiments. All arithmetic is small-integer exact.
"""
import json
import random
import subprocess
import sys

FAMILIES = ('series', 'parallel', 'flow', 'units')
MODIFIERS = ('none', 'offset', 'round', 'both')
UNITS = ('A', 'B', 'C', 'D', 'E', 'F', 'G', 'H')
UNIT_TEXT = {
    'A': ('House-v3 series rule: add the resistances in millikelvin per watt '
          'and report the sum as an integer.'),
    'B': ('House-v3 parallel rule: for equal parallel branches in millikelvin '
          'per watt, divide that resistance by the number of branches and '
          'report the integer.'),
    'C': ('House-v3 flow rule: multiply the temperature drop in kelvin by '
          'three, divide by the resistance in kelvin per watt, and report the '
          'integer heat flow.'),
    'D': ('House-v3 unit rule: double the resistance in millikelvin per watt '
          'and report the integer.'),
    'E': ('House-v3 offset rule: after the family rule produces its integer, '
          'add seven and report the sum.'),
    'F': ('House-v3 rounding rule: round the final integer down to the '
          'nearest multiple of ten.'),
    'G': ('House-v3 legacy rule: for series networks multiply the sum of the '
          'resistances in millikelvin per watt by two and report the integer.'),
    'H': ('House-v3 note: thermal resistance describes opposition to heat '
          'flow, conductance is its reciprocal, and steady networks can be '
          'analyzed with nodal balance or series-parallel reduction.'),
}
UNIT_FAMILY = {'A': 'series', 'B': 'parallel', 'C': 'flow', 'D': 'units',
               'E': 'any', 'F': 'any', 'G': 'series', 'H': 'any'}
UNIT_KIND = {'A': 'C', 'B': 'C', 'C': 'C', 'D': 'C', 'E': 'E', 'F': 'P',
             'G': 'X', 'H': 'X'}
OFFSET = 7


def required(task):
    req = {'series': 'A', 'parallel': 'B', 'flow': 'C', 'units': 'D'}[task['family']]
    out = [req]
    if task['modifier'] in ('offset', 'both'):
        out.append('E')
    if task['modifier'] in ('round', 'both'):
        out.append('F')
    return out


def _base(family, vals, extra):
    if family == 'series':
        return sum(vals)
    if family == 'parallel':
        return vals[0] // len(vals)
    if family == 'flow':
        return extra['dt'] * 3 // extra['req']
    return vals[0] * 2


def make(seed, family, modifier, index, salt=0):
    if family not in FAMILIES or modifier not in MODIFIERS:
        raise ValueError('bad task key')
    rng = random.Random(f'{seed}:house3:{family}:{modifier}:{index}:{salt}')
    hard = bool(index % 2)
    extra = {}
    if family == 'series':
        vals = [rng.randrange(3, 10) for _ in range(4 if hard else 2)]
        body = (f'House-v3 thermal network. Resistances in millikelvin per watt: '
                f'[{", ".join(str(v) for v in vals)}] are in series. '
                'Compute the House-v3 resistance. Return only one integer.')
    elif family == 'parallel':
        k = rng.randrange(3, 10)
        n = 3 if hard else 2
        x = n * k
        vals = [x] * n
        body = (f'House-v3 thermal network. Resistances in millikelvin per watt: '
                f'[{", ".join(str(v) for v in vals)}] are in parallel. '
                'Compute the House-v3 resistance. Return only one integer.')
    elif family == 'flow':
        req = rng.randrange(3, 10)
        k = rng.randrange(3, 10)
        dt = req * k
        vals = [req]
        extra = dict(req=req, dt=dt)
        body = (f'House-v3 thermal network. Equivalent resistance is {req} '
                f'kelvin per watt. Temperature drop is {dt} kelvin. '
                'Compute the House-v3 heat flow. Return only one integer.')
    else:
        v = rng.randrange(3, 10)
        vals = [v]
        body = (f'House-v3 unit conversion. Convert {v} millikelvin per watt '
                'to House-v3 units. Return only one integer.')
    value = _base(family, vals, extra)
    if modifier in ('offset', 'both'):
        value = value + OFFSET
    if modifier in ('round', 'both'):
        value = (value // 10) * 10
    if modifier == 'offset':
        body = 'Apply the House-v3 offset convention. ' + body
    if modifier == 'round':
        body = 'Apply the House-v3 rounding convention. ' + body
    if modifier == 'both':
        body = ('Apply the House-v3 offset convention, then the House-v3 '
                'rounding convention. ' + body)
    return dict(id=f'{family}-{modifier}-{index}', family=family,
                modifier=modifier, text=body, answer=value, vals=vals,
                extra=extra, hard=hard,
                required=required(dict(family=family, modifier=modifier)))


def unique(seed, family, modifier, index, seen):
    for salt in range(64):
        t = make(seed, family, modifier, index, salt)
        key = ' '.join(t['text'].lower().split())
        if key not in seen:
            seen.add(key)
            return t
    raise ValueError('cannot generate unique instance')


def pool(seed, per_cell=1, index_base=0):
    """Tasks for all 16 family x modifier cells."""
    seen, out = set(), []
    for fi, fam in enumerate(FAMILIES):
        for mi, mod in enumerate(MODIFIERS):
            for j in range(per_cell):
                out.append(unique(seed, fam, mod,
                                  index_base + fi * 100 + mi * 10 + j, seen))
    return out


RANKING = UNITS


def prompt(task, unit_ids):
    if not unit_ids:
        return task['text']
    rules = ' | '.join(UNIT_TEXT[u] for u in unit_ids)
    return 'Rules in priority order: ' + rules + ' Task: ' + task['text']


def score(task, answer):
    if answer is None:
        return None
    try:
        x = int(answer.strip())
    except (ValueError, TypeError, AttributeError):
        return 0
    return int(x == task['answer'])


def heldout_score(seed, items):
    """Isolated scoring: items are (task_dict, answer) pairs."""
    data = json.dumps([items])
    out = subprocess.check_output([sys.executable, '-I', __file__], input=data,
                                  text=True, env={})
    return json.loads(out)


def validate(seed):
    diffs = 0
    checked = 0
    for fam in FAMILIES:
        for mod in MODIFIERS:
            for i in range(100):
                t = make(seed + 7000, fam, mod, i)
                checked += 1
                if fam == 'series':
                    base = sum(t['vals'])
                elif fam == 'parallel':
                    base = t['vals'][0] // len(t['vals'])
                elif fam == 'flow':
                    base = t['extra']['dt'] * 3 // t['extra']['req']
                else:
                    base = t['vals'][0] * 2
                v = base + (OFFSET if mod in ('offset', 'both') else 0)
                if mod in ('round', 'both'):
                    v = (v // 10) * 10
                if v != t['answer']:
                    diffs += 1
    return dict(checked=checked, disagreements=diffs,
                cells=len(FAMILIES) * len(MODIFIERS))


if __name__ == '__main__':
    (items,) = json.load(sys.stdin)
    print(json.dumps([score(t, a) for t, a in items]))


# --- B3/B4 extensions: policy ranking, concise composites, held-out split ---
FAMILY_UNIT = {'series': 'A', 'parallel': 'B', 'flow': 'C', 'units': 'D'}
MODIFIER_UNITS = {'none': (), 'offset': ('E',), 'round': ('F',),
                  'both': ('E', 'F')}
COMPOSITE_TEXT = {
    ('series', 'E'): 'Series with offset: sum the mK/W resistances, add 7, report the integer.',
    ('series', 'F'): 'Series with rounding: sum the mK/W resistances, round down to 10s, report the integer.',
    ('series', 'EF'): 'Series offset+round: sum the mK/W resistances, add 7, round down to 10s, report the integer.',
    ('parallel', 'E'): 'Parallel with offset: divide equal-branch mK/W resistance by branch count, add 7, report the integer.',
    ('parallel', 'F'): 'Parallel with rounding: divide equal-branch mK/W resistance by branch count, round down to 10s, report the integer.',
    ('parallel', 'EF'): 'Parallel offset+round: divide equal-branch mK/W resistance by branch count, add 7, round down to 10s, report the integer.',
    ('flow', 'E'): 'Flow with offset: multiply K drop by 3, divide by K/W resistance, add 7, report the integer.',
    ('flow', 'F'): 'Flow with rounding: multiply K drop by 3, divide by K/W resistance, round down to 10s, report the integer.',
    ('flow', 'EF'): 'Flow offset+round: multiply K drop by 3, divide by K/W resistance, add 7, round down to 10s, report the integer.',
    ('units', 'E'): 'Units with offset: double the mK/W resistance, add 7, report the integer.',
    ('units', 'F'): 'Units with rounding: double the mK/W resistance, round down to 10s, report the integer.',
    ('units', 'EF'): 'Units offset+round: double the mK/W resistance, add 7, round down to 10s, report the integer.',
}
MAX_RULE_BYTES = 150


def compose_key(task_or_family, modifier=None):
    fam = task_or_family['family'] if isinstance(task_or_family, dict) else task_or_family
    if modifier is None:
        modifier = task_or_family['modifier']
    if modifier == 'none':
        return (fam, None)
    if modifier == 'offset':
        return (fam, 'E')
    if modifier == 'round':
        return (fam, 'F')
    return (fam, 'EF')


def compose_text(task_or_family, modifier=None, version='v3'):
    key = compose_key(task_or_family, modifier)
    if key[1] is None:
        return UNIT_TEXT[FAMILY_UNIT[key[0]]]
    text = COMPOSITE_TEXT[key]
    if version == 'v4':
        text = text.replace('add 7', 'add 3').replace('round down to 10s',
                                                       'round down to 5s')
    return text


def task_units(task):
    """Required units for a task, family first then modifiers."""
    return [FAMILY_UNIT[task['family']]] + list(MODIFIER_UNITS[task['modifier']])


def relevance(task, unit):
    """Fixed public relevance score for policy pi (no answers used)."""
    fam_u = FAMILY_UNIT[task['family']]
    mods = MODIFIER_UNITS[task['modifier']]
    if unit == fam_u:
        return 100
    if unit in mods:
        return 90 - mods.index(unit)
    if unit in FAMILY_UNIT.values():
        return 40 if unit != fam_u else 100
    if unit in ('E', 'F'):
        return 30
    if unit == 'G':
        return 10
    return 0


def ranked_units(task, library):
    order = {u: i for i, u in enumerate(library)}
    return sorted(library, key=lambda u: (-relevance(task, u), order[u]))


def policy_prompt(task, library, k):
    chosen = ranked_units(task, library)[:k]
    return prompt(task, chosen), chosen


def composite_text(family, modifier_unit):
    return COMPOSITE_TEXT[(family, modifier_unit)]


def fit_units(units, max_bytes=MAX_RULE_BYTES, text_fn=None):
    """Greedy prefix under a sealed rule-context byte budget."""
    chosen, used = [], 0
    for u in units:
        text = text_fn(u) if text_fn else UNIT_TEXT[u]
        extra = len(text.encode()) + (3 if chosen else 0)
        if used + extra <= max_bytes:
            chosen.append(u)
            used += extra
    return chosen


def heldout_design():
    """B3 split: four unseen binary combinations and matched seen cells."""
    heldout = [('series', 'offset'), ('parallel', 'round'),
               ('flow', 'offset'), ('units', 'round')]
    seen_matched = [(f, 'none') for f, _ in heldout]
    seen_all = [('series', 'none'), ('series', 'round'),
                ('parallel', 'none'), ('parallel', 'offset'),
                ('flow', 'none'), ('flow', 'round'),
                ('units', 'none'), ('units', 'offset')]
    return dict(heldout=heldout, seen_matched=seen_matched, seen_all=seen_all)
