"""Candidate knowledge bank, generic composition, and B2/B3 helpers."""
from . import world

ATOMS = {}
_LONG = world.UNIT_TEXT
_SHORT = {
    'A': 'sum the mK/W resistances',
    'B': 'divide equal-branch mK/W resistance by branch count',
    'C': 'multiply the K temperature drop by 3 and divide by the K/W resistance',
    'D': 'double the mK/W resistance',
    'E': 'add 7',
    'F': 'round down to the nearest multiple of 10',
    'G': 'multiply the series mK/W resistance sum by 2',
    'H': 'thermal resistance opposes heat flow',
}

_META = {
    'A': ('series', None, 'family'), 'B': ('parallel', None, 'family'),
    'C': ('flow', None, 'family'), 'D': ('units', None, 'family'),
    'E': (None, 'offset', 'modifier'), 'F': (None, 'round', 'modifier'),
    'G': ('series', None, 'stale'), 'H': (None, None, 'note'),
}
for _u in world.UNITS:
    _fam, _mod, _kind = _META[_u]
    ATOMS[_u] = dict(id=_u, family=_fam, modifier=_mod, kind=_kind,
                     long=_LONG[_u], short=_SHORT[_u],
                     length=len(_LONG[_u].encode()))

# B2 harmful/neutral candidate variants used to make active measurement
# non-trivial.  They are candidate knowledge units, never ground truth.
VARIANTS = {
    'V1': ('series', 'series variant rule: add the resistances in millikelvin '
           'per watt, then add one, and report the sum.'),
    'V2': ('parallel', 'parallel variant rule: for equal parallel branches in '
           'millikelvin per watt, divide by the number of branches, then add '
           'two, and report the integer.'),
    'V3': ('flow', 'flow variant rule: multiply the temperature drop in kelvin '
           'by four, divide by the resistance in kelvin per watt, and report '
           'the integer heat flow.'),
    'V4': ('units', 'unit variant rule: triple the resistance in millikelvin '
           'per watt and report the integer.'),
    'V5': (None, 'offset variant rule: after the family rule produces its '
           'integer, add five and report the sum.'),
    'V6': (None, 'rounding variant rule: round the final integer down to the '
           'nearest multiple of twenty.'),
    'V7': ('series', 'series restatement rule: add the resistances in '
           'millikelvin per watt and report the sum as an integer.'),
    'V8': ('parallel', 'parallel restatement rule: for equal parallel branches '
           'in millikelvin per watt, divide by the number of branches and '
           'report the integer.'),
    'V9': ('flow', 'flow restatement rule: multiply the temperature drop in '
           'kelvin by three, divide by the resistance in kelvin per watt, and '
           'report the integer heat flow.'),
    'V10': ('units', 'unit restatement rule: double the resistance in '
            'millikelvin per watt and report the integer.'),
    'V11': (None, 'offset restatement rule: after the family rule produces its '
            'integer, add seven and report the sum.'),
    'V12': (None, 'rounding restatement rule: round the final integer down to '
            'the nearest multiple of ten.'),
}
for _v, (_fam, _text) in VARIANTS.items():
    ATOMS[_v] = dict(id=_v, family=_fam, modifier=None, kind='variant',
                     long=_text, short=_text, length=len(_text.encode()))

CANDIDATES_B2 = ['E', 'F', 'G', 'H'] + [f'V{i}' for i in range(1, 13)]
SNAPSHOT_B2 = ['A', 'B', 'C', 'D']
RULE_BUDGET = 700


def compose_units(units, sep=' then '):
    """Generic composition operator over ordered atomic units.

    Uses only public short interface descriptions, never task answers.  The
    result is a single consolidated rule text suitable for a tight context.
    """
    if not units:
        return ''
    parts = [ATOMS[u]['short'] for u in units]
    text = parts[0]
    for p in parts[1:]:
        text += sep + p
    return text + ', and report the integer.'


def compose_text(task, units=None):
    fam = world.FAMILY_UNIT[task['family']]
    mods = list(world.MODIFIER_UNITS[task['modifier']])
    if units is not None:
        seq = list(units)
    else:
        seq = [fam] + mods
    return compose_units(seq)


def prompt_text(task, text):
    if not text:
        return task['text']
    return 'Rules in priority order: ' + text + ' Task: ' + task['text']


def prompt_atoms(task, units):
    if not units:
        return task['text']
    return ('Rules in priority order: ' +
            ' | '.join(ATOMS[u]['long'] for u in units) +
            ' Task: ' + task['text'])


def prompt_composite(task, units=None):
    return prompt_text(task, compose_text(task, units))


def fit_units(units, budget=RULE_BUDGET, text_of=None):
    chosen, used = [], 0
    for u in units:
        t = text_of(u) if text_of else ATOMS[u]['long']
        extra = len(t.encode()) + (3 if chosen else 0)
        if used + extra <= budget:
            chosen.append(u)
            used += extra
    return chosen


def b2_relevant(task, candidate):
    meta = ATOMS[candidate]
    if meta['family'] is not None and task['family'] != meta['family']:
        return False
    if meta['modifier'] is not None and task['modifier'] not in (
            meta['modifier'], 'both'):
        return False
    if meta['modifier'] is None and meta['family'] is None:
        return True
    if meta['kind'] == 'variant' and meta['modifier'] is None:
        return True
    return True


def b2_probe_tasks(seed, per_candidate=4, index_base=9000):
    """Deterministic disjoint probe tasks for each B2 candidate."""
    out = {}
    for ci, cand in enumerate(CANDIDATES_B2):
        cells = []
        for fam in world.FAMILIES:
            for mod in world.MODIFIERS:
                t = world.make(seed, fam, mod, index_base + ci * 100 +
                               world.FAMILIES.index(fam) * 10 +
                               world.MODIFIERS.index(mod))
                if b2_relevant(t, cand):
                    cells.append(t)
        out[cand] = cells[:per_candidate]
    return out


def b2_eval_tasks(seed, per_cell=2, index_base=5000):
    return world.pool(seed, per_cell=per_cell, index_base=index_base)


def b2_apply(library, task, budget=RULE_BUDGET):
    """Default routing under the shared rule-context budget.

    Route the public family atom when present, then modifier atoms matching
    the public task convention, then other library candidates in canonical
    order, stopping at the byte budget.  No answer or private label is used.
    """
    lib = set(library)
    order = []
    fam_u = world.FAMILY_UNIT[task['family']]
    if fam_u in lib:
        order.append(fam_u)
    for m in world.MODIFIER_UNITS[task['modifier']]:
        if m in lib:
            order.append(m)
    for u in list(world.UNITS) + list(VARIANTS):
        if u in lib and u not in order:
            order.append(u)
    chosen, used = [], 0
    for u in order:
        text = ATOMS[u]['long']
        extra = len(text.encode()) + (3 if chosen else 0)
        if used + extra <= budget:
            chosen.append(u)
            used += extra
    return prompt_atoms(task, chosen), chosen


def b2_probe_set(seed, per_candidate=8):
    """Probe tasks matched to each candidate's public relevance."""
    out = {}
    for ci, cand in enumerate(CANDIDATES_B2):
        meta = ATOMS[cand]
        rows, seen = [], set()
        for fam in world.FAMILIES:
            for mod in world.MODIFIERS:
                if not b2_relevant({'family': fam, 'modifier': mod}, cand):
                    continue
                idx = 9500 + ci * 100 + world.FAMILIES.index(fam) * 10 + \
                    world.MODIFIERS.index(mod)
                rows.append(world.unique(seed, fam, mod, idx, seen))
                if len(rows) >= per_candidate:
                    break
            if len(rows) >= per_candidate:
                break
        if len(rows) < per_candidate:
            j = 0
            while len(rows) < per_candidate:
                fam = world.FAMILIES[j % 4]
                mod = world.MODIFIERS[(j // 4) % 4]
                j += 1
                if not b2_relevant({'family': fam, 'modifier': mod}, cand):
                    continue
                rows.append(world.unique(seed, fam, mod,
                                         9700 + ci * 100 + len(rows), seen))
        out[cand] = rows
    return out
