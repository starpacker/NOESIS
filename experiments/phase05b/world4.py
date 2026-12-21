"""House-v4 boundary change for B4 drift experiments.

Family rules are unchanged. The offset convention changes from +7 to +3 and
the rounding convention changes from floor-to-10 to floor-to-5. Task text is
version-neutral so the controller cannot read the change time from the prompt;
candidate rule texts differ only in their boundary convention.
"""
from . import world

FAMILY_RULES = {
    'A': ('Series rule: add the resistances in millikelvin per watt and '
          'report the sum as an integer.'),
    'B': ('Parallel rule: for equal parallel branches in millikelvin per watt, '
          'divide that resistance by the number of branches and report the '
          'integer.'),
    'C': ('Flow rule: multiply the temperature drop in kelvin by three, divide '
          'by the resistance in kelvin per watt, and report the integer heat '
          'flow.'),
    'D': ('Unit rule: double the resistance in millikelvin per watt and report '
          'the integer.'),
}
E_OLD = ('Offset rule: after the family rule produces its integer, add seven '
         'and report the sum.')
E_NEW = ('Offset rule: after the family rule produces its integer, add three '
         'and report the sum.')
F_OLD = ('Rounding rule: round the final integer down to the nearest multiple '
         'of ten.')
F_NEW = ('Rounding rule: round the final integer down to the nearest multiple '
         'of five.')
RULES = dict(FAMILY_RULES, E_OLD=E_OLD, E_NEW=E_NEW, F_OLD=F_OLD, F_NEW=F_NEW)
OFFSET = 3
STEP = 5


def neutral_text(task):
    text = task['text']
    for old, new in (
            ('House-v3 thermal network.', 'Thermal network.'),
            ('Compute the House-v3 resistance.', 'Compute the resistance.'),
            ('Compute the House-v3 heat flow.', 'Compute the heat flow.'),
            ('House-v3 unit conversion.', 'Unit conversion.'),
            ('to House-v3 units.', 'to network units.'),
            ('Apply the House-v3 offset convention, then the House-v3 '
             'rounding convention.', 'Apply the offset convention, then the '
             'rounding convention.'),
            ('Apply the House-v3 offset convention.', 'Apply the offset '
             'convention.'),
            ('Apply the House-v3 rounding convention.', 'Apply the rounding '
             'convention.')):
        text = text.replace(old, new)
    if 'House-v3' in text:
        raise ValueError('version leak in neutral text')
    return text


def answer(task):
    if task['family'] == 'series':
        base = sum(task['vals'])
    elif task['family'] == 'parallel':
        base = task['vals'][0] // len(task['vals'])
    elif task['family'] == 'flow':
        base = task['extra']['dt'] * 3 // task['extra']['req']
    else:
        base = task['vals'][0] * 2
    value = base
    if task['modifier'] in ('offset', 'both'):
        value += OFFSET
    if task['modifier'] in ('round', 'both'):
        value = (value // STEP) * STEP
    return value


def required(task):
    out = world.required(task)[:1]
    if task['modifier'] in ('offset', 'both'):
        out.append('E')
    if task['modifier'] in ('round', 'both'):
        out.append('F')
    return out


def prompt(task, units):
    if not units:
        return neutral_text(task)
    parts = []
    for u in units:
        if u == 'E':
            parts.append(E_OLD)
        elif u == 'F':
            parts.append(F_OLD)
        elif u == 'E4':
            parts.append(E_NEW)
        elif u == 'F4':
            parts.append(F_NEW)
        else:
            parts.append(FAMILY_RULES[u])
    return ('Rules in priority order: ' + ' | '.join(parts) + ' Task: ' +
            neutral_text(task))


def prompt_version(task, version, modifier_unit=None):
    """version: 'old', 'new', 'family', or 'bare'."""
    fam = world.FAMILY_UNIT[task['family']]
    mods = world.MODIFIER_UNITS[task['modifier']]
    if version == 'bare':
        return neutral_text(task)
    if version == 'family' or not mods:
        return prompt(task, [fam])
    units = [fam]
    for m in mods:
        if version == 'old':
            units.append(m)
        elif version == 'new':
            units.append(m + '4')
        else:
            raise ValueError('bad version')
    return prompt(task, units)


def score(task, reply):
    if reply is None:
        return None
    try:
        x = int(reply.strip())
    except (ValueError, TypeError, AttributeError):
        return 0
    return int(x == answer(task))


def make(seed, family, modifier, index, salt=0):
    task = world.make(seed, family, modifier, index, salt)
    neutral_text(task)
    return task


def pool(seed, per_cell=1, index_base=0):
    return world.pool(seed, per_cell, index_base)


def validate(seed):
    diffs = 0
    checked = 0
    for fam in world.FAMILIES:
        for mod in world.MODIFIERS:
            for i in range(60):
                t = make(seed + 9000, fam, mod, i)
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
                    v = (v // STEP) * STEP
                if v != answer(t):
                    diffs += 1
    return dict(checked=checked, disagreements=diffs)
