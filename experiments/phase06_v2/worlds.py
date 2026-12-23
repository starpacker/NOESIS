"""Phase 06 round-2 worlds, generators and independent validators.

Fresh versioned protocol (round-2).  All ``phase06`` / ``conf-01`` code and
artifacts remain untouched.  Families:
  * routing     -- priority routing rules (synthetic control)
  * arithmetic  -- additive policy rules (synthetic control)
  * conversion  -- public BIG-bench ``novel_systems`` unit-conversion family
                   (independently sourced; fit family)
  * chain_conversion -- public BIG-bench ``novel_systems`` five ordered
                   conversion steps (independently sourced; withheld)
  * graph       -- weighted directed shortest path (diagnostic only)

Near/far/neutral controls are matched exactly on both character length and
whitespace-token count.  All evaluator labels are stripped from public tasks
by ``public_world``.
"""
from __future__ import annotations

import collections
import copy
import itertools
import json
import math
import random
import re
from pathlib import Path

from experiments.phase06 import worlds as base

ATTRIBUTES = base.ATTRIBUTES
ROUTES = ['A', 'B', 'C', 'D']

# Multiple neutral filler types; exact token count and char length are enforced
# by _neutral_text().
NEUTRAL_SENTENCES = [
    'Reference note: archive records are retained for internal review.',
    'Reference note: worksheet columns preserve their display widths across offices.',
    'Reference note: blank fields do not carry operational meaning in this manual.',
    'Reference note: headings are included only for readability and traceability.',
    'Reference note: printed summaries keep a stable internal numbering scheme.',
    'Reference note: training examples in the manual are illustrative only.',
    'Reference note: stored audit copies are kept for later inspection.',
    'Reference note: revision labels identify archived drafts without changing them.',
]

CONVERSION_FIXTURE_PATH = Path(__file__).with_name('public_conversion_fixture.json')
_CONVERSION_FIXTURE = None


def _conversion_fixture():
    global _CONVERSION_FIXTURE
    if _CONVERSION_FIXTURE is None:
        _CONVERSION_FIXTURE = json.loads(CONVERSION_FIXTURE_PATH.read_text())
    return _CONVERSION_FIXTURE


def _pad(text: str, length: int) -> str:
    if len(text) > length:
        text = text[:max(1, length - 1)].rstrip()
    return text + ' ' * max(0, length - len(text))


def _neutral_text(index: int, tokens: int, chars: int) -> str:
    """Neutral filler with exactly ``tokens`` tokens and ``chars`` characters."""
    if tokens <= 0:
        return ''
    for offset in range(len(NEUTRAL_SENTENCES)):
        words = NEUTRAL_SENTENCES[(index + offset) % len(NEUTRAL_SENTENCES)].split()
        if len(words) >= tokens:
            use = words[:tokens]
        else:
            reps = (tokens + len(words) - 1) // len(words)
            use = (words * reps)[:tokens]
        text = ' '.join(use)
        if len(text) <= chars:
            return _pad(text, chars)
    # compact fallback: neutral single-letter-ish filler that fits any target
    words = ['note'] * tokens
    # shrink as needed while preserving token count
    for short in ('ref', 'log', 'x'):
        text = ' '.join([short] * tokens)
        if len(text) <= chars:
            return _pad(text, chars)
    return _pad(' '.join(words), chars)


def _fmt_cond(conds) -> str:
    return base._fmt_cond(conds)


def _holds(conds, record):
    return base._holds(conds, record)


def _cond_failures(cond, record):
    return base._cond_failures(cond, record)


def _record_text(record) -> str:
    return base._record_text(record)


def _make_record(rng):
    return base._make_record(rng)


def _routing_rule_text(rid, conds, priority, route):
    return f'Rule {rid} (priority {priority}): If {_fmt_cond(conds)}, route to {route}.'


def _arith_rule_text(rid, conds, adj):
    verb = 'add' if adj > 0 else 'subtract'
    return f'Rule {rid}: If {_fmt_cond(conds)}, {verb} {abs(adj)} from the running total.'


def _conversion_rule_text(rid, a, src, b, dst, known_incorrect=False):
    note = ' (known incorrect)' if known_incorrect else ''
    return f'Conversion rule {rid}{note}: {a} {src} is {b} {dst}.'


def _candidate_false_conditions(records, max_literals=3):
    """All 1..max_literals literal conditions false for every record."""
    attrs = ['region', 'tier', 'channel', 'weight']
    lit_opts = {a: base._literal_options(a) for a in attrs}
    out = []
    for k in range(1, max_literals + 1):
        for combo in itertools.combinations(attrs, k):
            pools = [lit_opts[a] for a in combo]
            for cond in itertools.product(*pools):
                if any(_holds(cond, r) for r in records):
                    continue
                out.append(cond)
    return out


def _partition_near_far(conditions, target_record):
    near, far = [], []
    for c in conditions:
        nf = _cond_failures(c, target_record)
        if nf == 1:
            near.append(c)
        elif nf >= 2:
            far.append(c)
    return near, far


def _pair_conditions(near_pool, far_pool, builder, rng, n_pairs):
    """Pair near/far conditions with identical text token count.

    ``builder(cond, suffix)`` must use an id whose token/char length is the
    same for suffix ``'N00'`` and ``'F00'``.  Returns list of tuples
    ``(near_cond, far_cond, priority, route, adj)``?  This generic helper only
    returns condition pairs and the paired metadata is attached by caller via
    the builder; it works for builders with two arguments.
    """
    near_list = list(near_pool)
    far_list = list(far_pool)
    rng.shuffle(near_list)
    rng.shuffle(far_list)
    near_by = collections.defaultdict(list)
    far_by = collections.defaultdict(list)
    for c in near_list:
        near_by[len(builder(c, 'N00').split())].append(c)
    for c in far_list:
        far_by[len(builder(c, 'F00').split())].append(c)
    keys = sorted(set(near_by) & set(far_by))
    pairs = []
    while len(pairs) < n_pairs:
        progressed = False
        for k in keys:
            if near_by[k] and far_by[k] and len(pairs) < n_pairs:
                pairs.append((near_by[k].pop(0), far_by[k].pop(0), k))
                progressed = True
        if not progressed:
            break
    return pairs


def _pair_routing(near_pool, far_pool, rng, n_pairs):
    # pair by (token count, priority, route) using the final text builder
    near_items, far_items = [], []
    for c in near_pool:
        # priority/route do not alter token count, but keep same for fairness
        near_items.append((c, rng.choice([1, 2, 3, 4]), rng.choice(['A', 'B', 'C'])))
    for c in far_pool:
        far_items.append((c, None, None))
    rng.shuffle(near_items)
    rng.shuffle(far_items)
    near_by = collections.defaultdict(list)
    for c, pr, rt in near_items:
        t = len(_routing_rule_text('WXXXXX-N00', c, pr, rt).split())
        near_by[(t, pr, rt)].append(c)
    pairs = []
    for c, pr, rt in far_items:
        if len(pairs) >= n_pairs:
            break
        t = len(_routing_rule_text('WXXXXX-F00', c, pr, rt).split())
        # try matching priority/route slot exactly
        pool = near_by.get((t, pr, rt))
        if pool:
            nc = pool.pop(0)
            pairs.append((nc, c, pr, rt))
    if len(pairs) < n_pairs:
        # fall back: match by token count only, sharing priority/route
        near_by_t = collections.defaultdict(list)
        for c, pr, rt in near_items:
            near_by_t[len(_routing_rule_text('WXXXXX-N00', c, pr, rt).split())].append((c, pr, rt))
        used_near = {id(x[0]) for x in pairs}
        used_far = {id(x[1]) for x in pairs}
        for c, pr, rt in far_items:
            if len(pairs) >= n_pairs:
                break
            if id(c) in used_far:
                continue
            t = len(_routing_rule_text('WXXXXX-F00', c, pr, rt).split())
            for nc, npr, nrt in near_by_t.get(t, []):
                if nc in used_near:
                    continue
                pairs.append((nc, c, npr, nrt))
                used_near.add(nc)
                used_far.add(id(c))
                break
    return pairs


def _pair_arith(near_pool, far_pool, rng, n_pairs, adjs):
    near_items = [(c, rng.choice(adjs)) for c in near_pool]
    far_items = [(c, rng.choice(adjs)) for c in far_pool]
    rng.shuffle(near_items)
    rng.shuffle(far_items)
    near_by = collections.defaultdict(list)
    for c, adj in near_items:
        near_by[len(_arith_rule_text('WXXXXX-N00', c, adj).split())].append((c, adj))
    pairs = []
    used_far = set()
    for c, adj in far_items:
        if len(pairs) >= n_pairs:
            break
        t = len(_arith_rule_text('WXXXXX-F00', c, adj).split())
        pool = near_by.get(t, [])
        if pool:
            nc, nadj = pool.pop(0)
            pairs.append((nc, c, nadj, adj))
            used_far.add(id(c))
    if len(pairs) < n_pairs:
        # share adjustment value on both sides when needed
        near_by2 = collections.defaultdict(list)
        for c, adj in near_items:
            near_by2[len(_arith_rule_text('WXXXXX-N00', c, adj).split())].append((c, adj))
        used_near = {id(x[0]) for x in pairs}
        for c, adj in far_items:
            if len(pairs) >= n_pairs:
                break
            if id(c) in used_far:
                continue
            t = len(_arith_rule_text('WXXXXX-F00', c, adj).split())
            for nc, nadj in near_by2.get(t, []):
                if nc in used_near:
                    continue
                pairs.append((nc, c, nadj, adj))
                used_near.add(nc); used_far.add(id(c))
                break
    return pairs


# ---------------------------------------------------------------------------
# Generators
# ---------------------------------------------------------------------------

def make_routing_world(seed: int, world_id: str, n_records=8, n_competing=16,
                       n_pairs=48):
    rng = random.Random(seed)
    records = []
    while len(records) < n_records:
        r = _make_record(rng)
        if r not in records:
            records.append(r)
    core_specs = []
    seen = set()
    for idx, rec in enumerate(records):
        found = None
        for _ in range(20000):
            conds = base._random_true_condition(rng, rec)
            if conds in seen:
                continue
            if sum(1 for r in records if _holds(conds, r)) != 1:
                continue
            found = conds
            break
        if found is None:
            raise RuntimeError('routing core condition unavailable')
        seen.add(found)
        core_specs.append(dict(record_index=idx, condition=found, priority=1,
                               route=rng.choice(['A', 'B', 'C'])))
    items = []
    core_ids = []
    for idx, spec in enumerate(core_specs):
        rid = f'W{seed}-R{idx:02d}'
        txt = _routing_rule_text(rid, spec['condition'], spec['priority'], spec['route'])
        items.append(dict(id=rid, kind='core', subkind='core', text=txt,
                          public=dict(kind='rule', condition=spec['condition'],
                                      priority=spec['priority'], route=spec['route'])))
        core_ids.append(rid)
    # valid competing rules: applicable to >=1 record with strictly lower
    # priority and a route that differs from every matched record's core route
    comp = []
    attempts = 0
    while len(comp) < n_competing and attempts < 50000:
        attempts += 1
        target = rng.randrange(n_records)
        conds = base._random_true_condition(rng, records[target])
        if conds in seen:
            continue
        matched = [i for i, r in enumerate(records) if _holds(conds, r)]
        if not matched:
            continue
        bad_routes = {core_specs[i]['route'] for i in matched}
        allowed = [r for r in ('A', 'B', 'C') if r not in bad_routes]
        if not allowed:
            continue
        comp.append(dict(condition=conds, priority=rng.choice([2, 3, 4, 5]),
                         route=rng.choice(allowed)))
        seen.add(conds)
    false_conds = [c for c in _candidate_false_conditions(records)
                   if c not in seen]
    near_pool, far_pool = _partition_near_far(false_conds, records[0])
    pairs = _pair_routing(near_pool, far_pool, rng, n_pairs)
    if len(pairs) < 16:
        raise RuntimeError(('routing token pair pool exhausted', len(pairs)))
    # items for pairs, all exact token+char matched
    for i, (nc, fc, pr, rt) in enumerate(pairs):
        nid = f'W{seed}-N{i:02d}'
        fid = f'W{seed}-F{i:02d}'
        ntxt = _routing_rule_text(nid, nc, pr, rt)
        ftxt = _routing_rule_text(fid, fc, pr, rt)
        target_tokens_n = len(ntxt.split())
        target_tokens_f = len(ftxt.split())
        if target_tokens_n != target_tokens_f:
            raise AssertionError(('routing token mismatch', target_tokens_n, target_tokens_f))
        target_chars = max(len(ntxt), len(ftxt))
        ntxt = _pad(ntxt, target_chars)
        ftxt = _pad(ftxt, target_chars)
        items.append(dict(id=nid, kind='valid_irrelevant', subkind='near', text=ntxt,
                          public=dict(kind='rule', condition=nc, priority=pr, route=rt)))
        items.append(dict(id=fid, kind='valid_irrelevant', subkind='far', text=ftxt,
                          public=dict(kind='rule', condition=fc, priority=pr, route=rt)))
        ntext = _neutral_text(i, target_tokens_n, target_chars)
        if len(ntext.split()) != target_tokens_n or len(ntext) != target_chars:
            raise AssertionError(('routing neutral mismatch', i, len(ntext.split()), target_tokens_n,
                                  len(ntext), target_chars))
        items.append(dict(id=f'W{seed}-U{i:02d}', kind='neutral', subkind='neutral',
                          text=ntext, public=dict(kind='note', note_type=i % len(NEUTRAL_SENTENCES))))
    for j, c in enumerate(comp):
        rid = f'W{seed}-C{j:02d}'
        txt = _routing_rule_text(rid, c['condition'], c['priority'], c['route'])
        items.append(dict(id=rid, kind='valid_competing', subkind='competing', text=txt,
                          public=dict(kind='rule', condition=c['condition'],
                                      priority=c['priority'], route=c['route'])))
    bad_id = f'W{seed}-X00'
    bad_txt = (f'Rule {bad_id} (known incorrect): If {_fmt_cond(core_specs[0]["condition"])}, '
               f'route to D.')
    items.append(dict(id=bad_id, kind='incorrect', subkind='incorrect', text=bad_txt,
                      public=dict(kind='incorrect', condition=core_specs[0]['condition'],
                                  priority=0, route='D')))
    answer = ''.join(spec['route'] for spec in core_specs)
    world = dict(
        world_id=world_id, family='routing', seed=seed,
        task_id=f'{world_id}-t0', records=records, record=records[0], items=items,
        core_ids=core_ids, answer=answer, sufficient_sets=[core_ids],
        instruction=('Apply the routing manual to Records 1-{}. A rule applies only when all '
                     'its conditions are true of the record. If several rules apply, choose '
                     'the one with the smallest priority number. If none apply, route to D. '
                     'End with OUTPUT=<letters for Records 1-{} in order, no spaces>.'
                     ).format(len(records), len(records)),
        public_task=dict(task_id=f'{world_id}-t0', family='routing',
                         records=records, record=records[0],
                         text='Route each of the records using the manual.'),
        kind='routing',
    )
    rng.shuffle(world['items'])
    world['knowledge'] = public_knowledge(world)
    validate_world(world)
    return world


def make_arithmetic_world(seed: int, world_id: str, n_core=12, n_pairs=48):
    rng = random.Random(seed)
    record = _make_record(rng)
    adjs = [-13, -11, -9, -8, -7, -6, -5, -4, -3, 3, 4, 5, 6, 7, 8, 9, 11, 12]
    core_specs = []
    seen = set()
    attempts = 0
    while len(core_specs) < n_core and attempts < 50000:
        attempts += 1
        conds = base._random_true_condition(rng, record)
        if conds in seen:
            continue
        seen.add(conds)
        core_specs.append((conds, rng.choice(adjs)))
    if len(core_specs) < n_core:
        raise RuntimeError('arithmetic core pool exhausted')
    items = []
    core_ids = []
    for i, (conds, adj) in enumerate(core_specs):
        rid = f'W{seed}-A{i:02d}'
        txt = _arith_rule_text(rid, conds, adj)
        items.append(dict(id=rid, kind='core', subkind='core', text=txt,
                          public=dict(kind='rule', condition=conds, adjustment=adj)))
        core_ids.append(rid)
    false_conds = [c for c in _candidate_false_conditions([record]) if c not in seen]
    near_pool, far_pool = _partition_near_far(false_conds, record)
    pairs = _pair_arith(near_pool, far_pool, rng, n_pairs, adjs)
    if len(pairs) < 16:
        raise RuntimeError(('arithmetic token pair pool exhausted', len(pairs)))
    for i, (nc, fc, nadj, fadj) in enumerate(pairs):
        nid = f'W{seed}-N{i:02d}'
        fid = f'W{seed}-F{i:02d}'
        ntxt = _arith_rule_text(nid, nc, nadj)
        ftxt = _arith_rule_text(fid, fc, fadj)
        tn, tf = len(ntxt.split()), len(ftxt.split())
        if tn != tf:
            # if adjustment text token lengths differ only due word 'add' vs
            # 'subtract' (both one token), this must be equal; pad only chars.
            raise AssertionError(('arithmetic token mismatch', tn, tf))
        target_chars = max(len(ntxt), len(ftxt))
        ntxt = _pad(ntxt, target_chars)
        ftxt = _pad(ftxt, target_chars)
        items.append(dict(id=nid, kind='valid_irrelevant', subkind='near', text=ntxt,
                          public=dict(kind='rule', condition=nc, adjustment=nadj)))
        items.append(dict(id=fid, kind='valid_irrelevant', subkind='far', text=ftxt,
                          public=dict(kind='rule', condition=fc, adjustment=fadj)))
        ntext = _neutral_text(i, tn, target_chars)
        if len(ntext.split()) != tn or len(ntext) != target_chars:
            raise AssertionError(('arithmetic neutral mismatch', i))
        items.append(dict(id=f'W{seed}-U{i:02d}', kind='neutral', subkind='neutral',
                          text=ntext, public=dict(kind='note', note_type=i % len(NEUTRAL_SENTENCES))))
    bad_id = f'W{seed}-X00'
    bad_txt = (f'Rule {bad_id} (known incorrect): If {_fmt_cond(core_specs[0][0])}, '
               f'add 99 to the running total.')
    items.append(dict(id=bad_id, kind='incorrect', subkind='incorrect', text=bad_txt,
                      public=dict(kind='incorrect', condition=core_specs[0][0], adjustment=99)))
    answer = 100 + sum(adj for _, adj in core_specs)
    world = dict(
        world_id=world_id, family='arithmetic', seed=seed,
        task_id=f'{world_id}-t0', record=record, items=items,
        core_ids=core_ids, answer=answer, sufficient_sets=[core_ids],
        instruction=('Apply the numeric policy rules to the record. Apply exactly the rules '
                     'whose conditions are true for the record and ignore every false or '
                     'known-incorrect rule. Start from 100 and sum all true adjustments. '
                     'End with OUTPUT=<final integer>.'),
        public_task=dict(task_id=f'{world_id}-t0', family='arithmetic',
                         record=record,
                         text='Compute the final total for the record ' + _record_text(record) + '.'),
        kind='arithmetic',
    )
    rng.shuffle(world['items'])
    world['knowledge'] = public_knowledge(world)
    validate_world(world)
    return world


def make_chain_conversion_world(seed: int, world_id: str, steps=4, n_pairs=48,
                                n_competing=12):
    """Harder independently sourced conversion family (BIG-bench novel_systems).

    A chain of unit conversion steps must be composed in order.  All core rules
    have priority 1 and each matches exactly one step's (src,dst) pair.  Near
    and far distractors are public BIG-bench rules sharing exactly one vs zero
    units with the chain's unit set; they are matched token-for-token and
    character-for-character by paired triples.  Valid competing rules scale the
    original coefficients by a factor, preserving the conversion ratio and the
    answer.  Explicitly incorrect rules add a to b and would change the answer.
    """
    fixture = _conversion_fixture()
    instances = fixture['instances']
    rng = random.Random(seed)
    units = sorted({x['src'] for x in instances} | {x['dst'] for x in instances})
    if len(units) < steps + 1:
        raise ValueError('not enough units for chain')
    seq = rng.sample(units, steps + 1)
    by_pair = collections.defaultdict(list)
    for x in instances:
        by_pair[(x['src'], x['dst'])].append(x)
    rules = []
    for i in range(steps):
        s, t = seq[i], seq[i + 1]
        opts = by_pair.get((s, t), [])
        if not opts:
            # pick any available step pair deterministically
            opts = instances
        opts2 = [x for x in opts if int(x['ratio']) >= 2] or opts
        x = rng.choice(opts2)
        if int(x['b']) % int(x['a']):
            raise ValueError('non-integer public conversion ratio')
        rules.append((s, t, int(x['a']), int(x['b']), int(x['ratio'])))
    quantity = rng.randint(3, 60)
    answer = quantity
    for _, _, a, b, _ in rules:
        answer *= (b // a)
    step_pairs = {(s, t) for s, t, _, _, _ in rules}
    chain_units = set(seq)
    near_pool, far_pool = [], []
    seen = set()
    for x in instances:
        key = (x['src'], x['dst'], int(x['a']), int(x['b']))
        if key in seen:
            continue
        seen.add(key)
        if (x['src'], x['dst']) in step_pairs:
            continue
        shared = int(x['src'] in chain_units) + int(x['dst'] in chain_units)
        if shared == 1:
            near_pool.append(x)
        elif shared == 0:
            far_pool.append(x)
    rng.shuffle(near_pool)
    rng.shuffle(far_pool)
    near_by = collections.defaultdict(list)
    far_by = collections.defaultdict(list)
    for x in near_pool:
        t = len(_conversion_rule_text('WXXXXX-N00', int(x['a']), x['src'],
                                      int(x['b']), x['dst']).split())
        near_by[t].append(x)
    for x in far_pool:
        t = len(_conversion_rule_text('WXXXXX-F00', int(x['a']), x['src'],
                                      int(x['b']), x['dst']).split())
        far_by[t].append(x)
    keys = sorted(set(near_by) & set(far_by))
    pairs = []
    while len(pairs) < n_pairs:
        progressed = False
        for k in keys:
            if near_by[k] and far_by[k] and len(pairs) < n_pairs:
                pairs.append((near_by[k].pop(0), far_by[k].pop(0)))
                progressed = True
        if not progressed:
            break
    if len(pairs) < 16:
        raise RuntimeError(('chain conversion pair pool exhausted', len(pairs)))
    items = []
    core_ids = []
    for i, (s, t, a, b, r) in enumerate(rules):
        rid = f'W{world_id}-K{i:02d}'
        items.append(dict(id=rid, kind='core', subkind='core',
                          text=_conversion_rule_text(rid, a, s, b, t),
                          public=dict(kind='rule', src_unit=s, dst_unit=t,
                                      a=a, b=b, ratio=r, priority=1)))
        core_ids.append(rid)
    comp_ids = []
    for j in range(max(1, min(n_competing, steps * 3))):
        i = j % steps
        s, t, a, b, r = rules[i]
        factor = 2 + (j // steps)
        cid = f'W{world_id}-C{j:02d}'
        items.append(dict(id=cid, kind='valid_competing', subkind='competing',
                          text=_conversion_rule_text(cid, a * factor, s, b * factor, t),
                          public=dict(kind='rule', src_unit=s, dst_unit=t,
                                      a=a * factor, b=b * factor, ratio=r,
                                      priority=2 + j)))
        comp_ids.append(cid)
    for i, (nx, fx) in enumerate(pairs):
        nid = f'W{world_id}-N{i:02d}'
        fid = f'W{world_id}-F{i:02d}'
        ntxt = _conversion_rule_text(nid, int(nx['a']), nx['src'], int(nx['b']), nx['dst'])
        ftxt = _conversion_rule_text(fid, int(fx['a']), fx['src'], int(fx['b']), fx['dst'])
        tn, tf = len(ntxt.split()), len(ftxt.split())
        if tn != tf:
            raise AssertionError(('chain conversion token mismatch', tn, tf))
        target_chars = max(len(ntxt), len(ftxt))
        ntxt = _pad(ntxt, target_chars)
        ftxt = _pad(ftxt, target_chars)
        items.append(dict(id=nid, kind='valid_irrelevant', subkind='near', text=ntxt,
                          public=dict(kind='rule', src_unit=nx['src'], dst_unit=nx['dst'],
                                      a=int(nx['a']), b=int(nx['b']),
                                      ratio=int(nx['ratio']), priority=3)))
        items.append(dict(id=fid, kind='valid_irrelevant', subkind='far', text=ftxt,
                          public=dict(kind='rule', src_unit=fx['src'], dst_unit=fx['dst'],
                                      a=int(fx['a']), b=int(fx['b']),
                                      ratio=int(fx['ratio']), priority=3)))
        ntext = _neutral_text(i, tn, target_chars)
        if len(ntext.split()) != tn or len(ntext) != target_chars:
            raise AssertionError(('chain conversion neutral mismatch', i))
        items.append(dict(id=f'W{world_id}-U{i:02d}', kind='neutral',
                          subkind='neutral', text=ntext,
                          public=dict(kind='note', note_type=i % len(NEUTRAL_SENTENCES))))
    s0, t0, a0, b0, r0 = rules[0]
    bad_id = f'W{world_id}-X00'
    bad_b = b0 + a0
    items.append(dict(id=bad_id, kind='incorrect', subkind='incorrect',
                      text=_conversion_rule_text(bad_id, a0, s0, bad_b, t0, True),
                      public=dict(kind='incorrect', src_unit=s0, dst_unit=t0,
                                  a=a0, b=bad_b, ratio=r0 + 1, priority=0)))
    sufficient = [core_ids]
    world = dict(
        world_id=world_id, family='chain_conversion', seed=seed,
        task_id=f'{world_id}-t0', sequence=seq,
        steps=[dict(src_unit=s, dst_unit=t, a=a, b=b, ratio=r)
               for s, t, a, b, r in rules],
        quantity=quantity, items=items, core_ids=core_ids, answer=answer,
        sufficient_sets=sufficient,
        instruction=('Use the conversion rules for each conversion step in the stated '
                     'order. A rule applies only when its source unit and target unit '
                     'both match the step; if several rules apply, choose the smallest '
                     'priority number. Ignore notes and known-incorrect rules. Multiply '
                     'the quantity through the steps exactly. End with OUTPUT=<integer>.'),
        public_task=dict(
            task_id=f'{world_id}-t0', family='chain_conversion', quantity=quantity,
            steps=[dict(src_unit=s, dst_unit=t) for s, t, _, _, _ in rules],
            text=('Convert {} {} to {} via the ordered steps: '.format(quantity, seq[0], seq[-1]) +
                  ', '.join(f'{s} -> {t}' for s, t, _, _, _ in rules) + '.'),
            source_family='BIG-bench novel_systems',
            source_sha256=fixture.get('source_sha256'),
            source_url=fixture.get('source_url'),
        ),
        kind='chain_conversion',
        source_provenance=dict(dataset='BIG-bench novel_systems',
                               source_url=fixture.get('source_url'),
                               source_sha256=fixture.get('source_sha256')),
    )
    rng.shuffle(world['items'])
    world['knowledge'] = public_knowledge(world)
    validate_world(world)
    return world


def _weighted_shortest_path(edges, start, goal):
    import heapq
    adj = collections.defaultdict(list)
    for u, v, w in edges:
        adj[u].append((v, int(w)))
    dist = {start: 0}
    pq = [(0, start)]
    while pq:
        d, u = heapq.heappop(pq)
        if d != dist.get(u):
            continue
        if u == goal:
            return d
        for v, w in adj.get(u, ()):
            nd = d + w
            if nd < dist.get(v, 10**9):
                dist[v] = nd
                heapq.heappush(pq, (nd, v))
    return None


def _weighted_edge_text(eid, u, v, w):
    return f'Edge {eid}: {u} -> {v} (weight {w}).'


def make_graph_world(seed: int, world_id: str, n_core_edges=5, n_pairs=48):
    """Weighted directed shortest-path family (withheld; harder than v1).

    The core is a directed path whose edge weights are small positive integers.
    Near edges touch the core path but have large weights so they cannot change
    the shortest distance; far edges lie entirely in a disconnected component.
    Competing edges build an alternative path with the same total weight, so
    they are valid and answer-preserving.  All near/far/neutral triples are
    matched on exact whitespace-token count and character length.
    """
    rng = random.Random(seed)
    n_nodes = 34
    nodes = list(range(n_nodes))
    start, goal = rng.sample(nodes, 2)
    core_len = max(3, min(int(n_core_edges), 7))
    mids = [n for n in nodes if n not in (start, goal)]
    path_nodes = rng.sample(mids, core_len - 1)
    core_seq = [start] + path_nodes + [goal]
    core_edges = []
    for u, v in zip(core_seq, core_seq[1:]):
        core_edges.append((u, v, rng.randint(1, 5)))
    target_dist = sum(w for _, _, w in core_edges)
    core_ids = []
    items = []
    for i, (u, v, w) in enumerate(core_edges):
        eid = f'W{seed}-E{i:02d}'
        txt = _weighted_edge_text(eid, u, v, w)
        items.append(dict(id=eid, kind='core', subkind='core', text=txt,
                          public=dict(kind='edge', edge=[u, v], weight=int(w))))
        core_ids.append(eid)
    used_edges = {(u, v) for u, v, _ in core_edges}
    used_nodes = set(core_seq)
    # Competing alternative path with the same total weight, disjoint interior
    comp_edges = []
    remaining = [n for n in nodes if n not in used_nodes]
    if len(remaining) >= core_len - 1:
        alt_nodes = remaining[:core_len - 1]
        alt_seq = [start] + alt_nodes + [goal]
        alt_weights = [rng.randint(1, 5) for _ in range(core_len)]
        diff = target_dist - sum(alt_weights)
        alt_weights[-1] = max(1, alt_weights[-1] + diff)
        if sum(alt_weights) == target_dist and all(w > 0 for w in alt_weights):
            for (u, v) in zip(alt_seq, alt_seq[1:]):
                if (u, v) not in used_edges:
                    comp_edges.append((u, v, alt_weights[len(comp_edges)]))
                    used_edges.add((u, v))
            if _weighted_shortest_path(core_edges, start, goal) != target_dist:
                comp_edges = []
            used_nodes.update(alt_nodes)
    # Near edges: one endpoint on core path, one off path, weight >= target+10
    # so adding them cannot create any shorter route.
    near_edges = []
    spare_for_near = [n for n in nodes if n not in used_nodes]
    near_weight = target_dist + rng.randint(12, 25)
    attempts = 0
    while len(near_edges) < n_pairs and attempts < 100000:
        attempts += 1
        on_core = rng.choice(core_seq)
        off = rng.choice(spare_for_near)
        if rng.random() < 0.5:
            u, v = on_core, off
        else:
            u, v = off, on_core
        if (u, v) in used_edges:
            continue
        trial = core_edges + [(u, v, near_weight)]
        if _weighted_shortest_path(trial, start, goal) != target_dist:
            continue
        near_edges.append((u, v, near_weight))
        used_edges.add((u, v))
    # Far edges: entirely among spare nodes not on core/alt path, high weight.
    far_pool = [n for n in nodes if n not in used_nodes and n not in used_nodes]
    far_nodes = [n for n in nodes if n not in used_nodes]
    far_edges = []
    far_weight = target_dist + rng.randint(12, 25)
    attempts = 0
    while len(far_edges) < n_pairs and attempts < 200000:
        attempts += 1
        if len(far_nodes) < 2:
            far_weight += 1
            far_nodes = [n for n in nodes if n not in core_seq]
        u, v = rng.sample(far_nodes, 2)
        if (u, v) in used_edges:
            continue
        trial = core_edges + [(u, v, far_weight)]
        if _weighted_shortest_path(trial, start, goal) != target_dist:
            continue
        far_edges.append((u, v, far_weight))
        used_edges.add((u, v))
    if min(len(near_edges), len(far_edges)) < 24:
        raise RuntimeError(('weighted graph pools exhausted', len(near_edges), len(far_edges)))
    # Build matched triples. All ID strings same length; pad to exact chars.
    m = min(len(near_edges), len(far_edges), n_pairs)
    n_items_neutral = []
    for i in range(m):
        nu, nv, nw = near_edges[i]
        fu, fv, fw = far_edges[i]
        nid = f'W{seed}-N{i:02d}'
        fid = f'W{seed}-F{i:02d}'
        ntxt = _weighted_edge_text(nid, nu, nv, nw)
        ftxt = _weighted_edge_text(fid, fu, fv, fw)
        # Use same weight token count to guarantee exact token match.
        tn, tf = len(ntxt.split()), len(ftxt.split())
        target_chars = max(len(ntxt), len(ftxt))
        if tn != tf:
            # If token lengths differ due to node id width (still digits) they
            # normally match; guard explicitly.
            raise AssertionError(('weighted graph token mismatch', tn, tf))
        ntxt = _pad(ntxt, target_chars)
        ftxt = _pad(ftxt, target_chars)
        items.append(dict(id=nid, kind='valid_irrelevant', subkind='near', text=ntxt,
                          public=dict(kind='edge', edge=[nu, nv], weight=int(nw))))
        items.append(dict(id=fid, kind='valid_irrelevant', subkind='far', text=ftxt,
                          public=dict(kind='edge', edge=[fu, fv], weight=int(fw))))
        ntext = _neutral_text(i, tn, target_chars)
        if len(ntext.split()) != tn or len(ntext) != target_chars:
            raise AssertionError(('weighted graph neutral mismatch', i))
        items.append(dict(id=f'W{seed}-U{i:02d}', kind='neutral', subkind='neutral',
                          text=ntext,
                          public=dict(kind='note', note_type=i % len(NEUTRAL_SENTENCES))))
    for j, (u, v, w) in enumerate(comp_edges):
        eid = f'W{seed}-C{j:02d}'
        txt = _weighted_edge_text(eid, u, v, w)
        items.append(dict(id=eid, kind='valid_competing', subkind='competing', text=txt,
                          public=dict(kind='edge', edge=[u, v], weight=int(w))))
    bad_id = f'W{seed}-X00'
    bad_w = 1
    bad_txt = f'Edge {bad_id} (known incorrect): {start} -> {goal} (weight {bad_w}).'
    items.append(dict(id=bad_id, kind='incorrect', subkind='incorrect', text=bad_txt,
                      public=dict(kind='incorrect', edge=[start, goal], weight=bad_w)))
    sufficient = [core_ids]
    # Alternative sufficient set if competing edges form an equal-cost path
    if comp_edges:
        ce = [(u, v, w) for u, v, w in comp_edges]
        if _weighted_shortest_path(ce, start, goal) == target_dist:
            comp_ids = [it['id'] for it in items
                        if it['kind'] == 'valid_competing']
            # pick a path subset where possible; use all comp items for sufficiency
            if semantic_answer(dict(family='graph', items=items, start=start, goal=goal),
                               comp_ids) == target_dist:
                sufficient.append(comp_ids)
    world = dict(
        world_id=world_id, family='graph', seed=seed,
        task_id=f'{world_id}-t0', start=start, goal=goal, items=items,
        core_ids=core_ids, answer=target_dist, sufficient_sets=sufficient,
        instruction=('Use the listed weighted directed edges to find the total weight of a '
                     f'shortest path from node {start} to node {goal}. Ignore notes and '
                     'known-incorrect notes. If no path exists, answer NONE. End with '
                     'OUTPUT=<integer or NONE>.'),
        public_task=dict(task_id=f'{world_id}-t0', family='graph',
                         start=start, goal=goal,
                         text=f'Find the weighted shortest path length from node {start} to node {goal} using the listed edges.'),
        kind='graph',
    )
    rng.shuffle(world['items'])
    world['knowledge'] = public_knowledge(world)
    validate_world(world)
    return world


def _conversion_candidates(inst):
    """Return near (share one unit), far (share no unit), and valid rules."""
    src, dst = inst['src'], inst['dst']
    seen = set()
    near, far = [], []
    for other in _conversion_fixture()['instances']:
        key = (other['src'], other['dst'], other['a'], other['b'])
        if key in seen:
            continue
        seen.add(key)
        if other['src'] == src and other['dst'] == dst:
            continue
        shared = int(other['src'] == src) + int(other['dst'] == dst)
        if shared == 1:
            near.append(other)
        elif shared == 0:
            far.append(other)
    return near, far


def make_conversion_world(instance_index: int, world_id: str, n_competing=8,
                          n_pairs=48):
    fixture = _conversion_fixture()
    instances = fixture['instances']
    if not (0 <= int(instance_index) < len(instances)):
        raise IndexError('conversion instance index out of range')
    inst = instances[int(instance_index)]
    src, dst = inst['src'], inst['dst']
    a, b, ratio = int(inst['a']), int(inst['b']), int(inst['ratio'])
    q, answer = int(inst['q']), int(inst['answer'])
    rng = random.Random(900000 + int(instance_index))
    items = []
    core_id = f'W{instance_index}-K00'
    core_text = _conversion_rule_text(core_id, a, src, b, dst)
    items.append(dict(id=core_id, kind='core', subkind='core', text=core_text,
                      public=dict(kind='rule', src_unit=src, dst_unit=dst,
                                  a=a, b=b, ratio=ratio, priority=1)))
    core_ids = [core_id]
    # consistent alternative scaled definitions (valid competing; same ratio)
    comp_ids = []
    for j, factor in enumerate(range(2, 2 + n_competing)):
        cid = f'W{instance_index}-C{j:02d}'
        ca, cb = a * factor, b * factor
        ctext = _conversion_rule_text(cid, ca, src, cb, dst)
        items.append(dict(id=cid, kind='valid_competing', subkind='competing',
                          text=ctext,
                          public=dict(kind='rule', src_unit=src, dst_unit=dst,
                                      a=ca, b=cb, ratio=ratio, priority=2 + j)))
        comp_ids.append(cid)
    near_pool, far_pool = _conversion_candidates(inst)
    rng.shuffle(near_pool)
    rng.shuffle(far_pool)
    # pair by token count of rendered text
    near_by = collections.defaultdict(list)
    far_by = collections.defaultdict(list)
    for x in near_pool:
        t = len(_conversion_rule_text('WXXXXX-N00', x['a'], x['src'], x['b'], x['dst']).split())
        near_by[t].append(x)
    for x in far_pool:
        t = len(_conversion_rule_text('WXXXXX-F00', x['a'], x['src'], x['b'], x['dst']).split())
        far_by[t].append(x)
    keys = sorted(set(near_by) & set(far_by))
    pairs = []
    while len(pairs) < n_pairs:
        progressed = False
        for k in keys:
            if near_by[k] and far_by[k] and len(pairs) < n_pairs:
                pairs.append((near_by[k].pop(0), far_by[k].pop(0)))
                progressed = True
        if not progressed:
            break
    if len(pairs) < 16:
        raise RuntimeError(('conversion token pair pool exhausted', len(pairs)))
    for i, (nx, fx) in enumerate(pairs):
        nid = f'W{instance_index}-N{i:02d}'
        fid = f'W{instance_index}-F{i:02d}'
        ntxt = _conversion_rule_text(nid, nx['a'], nx['src'], nx['b'], nx['dst'])
        ftxt = _conversion_rule_text(fid, fx['a'], fx['src'], fx['b'], fx['dst'])
        tn, tf = len(ntxt.split()), len(ftxt.split())
        if tn != tf:
            raise AssertionError(('conversion token mismatch', tn, tf))
        target_chars = max(len(ntxt), len(ftxt))
        ntxt = _pad(ntxt, target_chars)
        ftxt = _pad(ftxt, target_chars)
        items.append(dict(id=nid, kind='valid_irrelevant', subkind='near', text=ntxt,
                          public=dict(kind='rule', src_unit=nx['src'], dst_unit=nx['dst'],
                                      a=int(nx['a']), b=int(nx['b']),
                                      ratio=int(nx['ratio']), priority=3)))
        items.append(dict(id=fid, kind='valid_irrelevant', subkind='far', text=ftxt,
                          public=dict(kind='rule', src_unit=fx['src'], dst_unit=fx['dst'],
                                      a=int(fx['a']), b=int(fx['b']),
                                      ratio=int(fx['ratio']), priority=3)))
        ntext = _neutral_text(i, tn, target_chars)
        if len(ntext.split()) != tn or len(ntext) != target_chars:
            raise AssertionError(('conversion neutral mismatch', i))
        items.append(dict(id=f'W{instance_index}-U{i:02d}', kind='neutral',
                          subkind='neutral', text=ntext,
                          public=dict(kind='note', note_type=i % len(NEUTRAL_SENTENCES))))
    bad_id = f'W{instance_index}-X00'
    bad_b = b + a  # ratio + 1, guaranteed wrong if applied
    bad_txt = _conversion_rule_text(bad_id, a, src, bad_b, dst, known_incorrect=True)
    items.append(dict(id=bad_id, kind='incorrect', subkind='incorrect', text=bad_txt,
                      public=dict(kind='incorrect', src_unit=src, dst_unit=dst,
                                  a=a, b=bad_b, ratio=ratio + 1, priority=0)))
    sufficient = [core_ids] + [[cid] for cid in comp_ids[:2]]
    public_task = dict(
        task_id=f'{world_id}-t0', family='conversion',
        src_unit=src, dst_unit=dst, quantity=q,
        source_family='BIG-bench novel_systems',
        source_index=int(inst['source_index']),
        text=f'When converted to units of {dst}, {q} {src} is',
    )
    world = dict(
        world_id=world_id, family='conversion', seed=900000 + int(instance_index),
        task_id=f'{world_id}-t0', src_unit=src, dst_unit=dst, quantity=q,
        items=items, core_ids=core_ids, answer=answer,
        sufficient_sets=sufficient,
        instruction=('Use the conversion rules. Apply only a rule whose source unit and '
                     'target unit both match the question; if several rules apply, choose '
                     'the one with the smallest priority number. Ignore notes and '
                     'known-incorrect rules. End with OUTPUT=<integer>.'),
        public_task=public_task, kind='conversion',
        source_provenance=dict(
            dataset='BIG-bench novel_systems',
            source_url=fixture.get('source_url'),
            source_file_sha256=fixture.get('source_sha256'),
            source_index=int(inst['source_index']),
            verified_ratio=ratio,
        ),
    )
    rng.shuffle(world['items'])
    world['knowledge'] = public_knowledge(world)
    validate_world(world)
    return world


# ---------------------------------------------------------------------------
# Evaluator semantics and validators
# ---------------------------------------------------------------------------

def _active_public(items, active_ids):
    wanted = set(active_ids)
    return [it for it in items if it['id'] in wanted]


def _select_conversion_rule(active, src_unit, dst_unit, kinds=('rule',)):
    applicable = []
    for it in active:
        p = it['public']
        if p.get('kind') not in kinds:
            continue
        if p.get('src_unit') == src_unit and p.get('dst_unit') == dst_unit:
            applicable.append((int(p.get('priority', 99)), it['id'], p))
    if not applicable:
        return None
    return sorted(applicable)[0][2]


def semantic_answer(world, active_ids):
    family = world['family']
    active = _active_public(world['items'], active_ids)
    if family == 'routing':
        out = []
        for record in world.get('records', [world.get('record')]):
            applicable = []
            for it in active:
                p = it['public']
                if p.get('kind') != 'rule':
                    continue
                if _holds(p['condition'], record):
                    applicable.append((p['priority'], it['id'], p['route']))
            out.append('D' if not applicable else sorted(applicable)[0][2])
        return ''.join(out)
    if family == 'arithmetic':
        total = 100
        for it in active:
            p = it['public']
            if p.get('kind') != 'rule':
                continue
            if _holds(p['condition'], world['record']):
                total += p['adjustment']
        return total
    if family == 'conversion':
        rule = _select_conversion_rule(active, world['src_unit'], world['dst_unit'])
        if rule is None:
            return None
        a = int(rule['a']); b = int(rule['b'])
        if a <= 0:
            return None
        q = int(world['quantity'])
        num = q * b
        if num % a:
            return None
        return num // a
    if family == 'chain_conversion':
        by = {it['id']: it for it in active}
        val = int(world['quantity'])
        for step in world['steps']:
            s, t = step['src_unit'], step['dst_unit']
            cand = []
            for iid in active_ids:
                p = by[iid]['public']
                if p.get('kind') == 'rule' and p.get('src_unit') == s and p.get('dst_unit') == t:
                    cand.append((int(p.get('priority', 99)), iid, p))
            if not cand:
                return None
            chosen = sorted(cand)[0][2]
            if int(chosen['b']) % int(chosen['a']):
                return None
            val *= int(chosen['b']) // int(chosen['a'])
        return val
    if family == 'graph':
        edges = []
        for it in active:
            p = it['public']
            if p.get('kind') == 'edge' and len(p.get('edge', [])) == 2:
                edges.append((p['edge'][0], p['edge'][1], int(p.get('weight', 1))))
        d = _weighted_shortest_path(edges, world['start'], world['goal'])
        return 'NONE' if d is None else d
    raise ValueError('unknown family: ' + str(family))


def apply_literal_incorrect(world, active_ids, with_incorrect=True):
    family = world['family']
    active = _active_public(world['items'], active_ids)
    if not with_incorrect:
        return semantic_answer(world, active_ids)
    if family == 'routing':
        out = []
        for record in world.get('records', [world.get('record')]):
            applicable = []
            for it in active:
                p = it['public']
                if p.get('kind') in ('rule', 'incorrect'):
                    if _holds(p['condition'], record):
                        applicable.append((p['priority'], it['id'], p['route']))
            out.append('D' if not applicable else sorted(applicable)[0][2])
        return ''.join(out)
    if family == 'arithmetic':
        total = 100
        for it in active:
            p = it['public']
            if p.get('kind') in ('rule', 'incorrect'):
                if _holds(p['condition'], world['record']):
                    total += p['adjustment']
        return total
    if family == 'conversion':
        rule = _select_conversion_rule(active, world['src_unit'], world['dst_unit'],
                                       kinds=('rule', 'incorrect'))
        if rule is None:
            return None
        a = int(rule['a']); b = int(rule['b'])
        q = int(world['quantity'])
        num = q * b
        return num // a if num % a == 0 else None
    if family == 'chain_conversion':
        by = {it['id']: it for it in active}
        val = int(world['quantity'])
        for step in world['steps']:
            s, t = step['src_unit'], step['dst_unit']
            cand = []
            for iid in active_ids:
                p = by[iid]['public']
                if p.get('kind') in ('rule', 'incorrect') and p.get('src_unit') == s and p.get('dst_unit') == t:
                    cand.append((int(p.get('priority', 99)), iid, p))
            if not cand:
                return None
            chosen = sorted(cand)[0][2]
            if int(chosen['a']) <= 0 or int(chosen['b']) % int(chosen['a']):
                return None
            val *= int(chosen['b']) // int(chosen['a'])
        return val
    if family == 'graph':
        edges = []
        for it in active:
            p = it['public']
            if p.get('kind') in ('edge', 'incorrect') and len(p.get('edge', [])) == 2:
                edges.append((p['edge'][0], p['edge'][1], int(p.get('weight', 1))))
        d = _weighted_shortest_path(edges, world['start'], world['goal'])
        return 'NONE' if d is None else d
    raise ValueError(family)


def public_knowledge(world):
    return [copy.deepcopy(dict(id=it['id'], text=it['text'], public=it['public']))
            for it in world['items']]


def public_world(world):
    return dict(
        world_id=world['world_id'], family=world['family'],
        task_id=world['task_id'], public_task=copy.deepcopy(world['public_task']),
        knowledge=public_knowledge(world),
        instruction=world.get('instruction', ''),
    )


def validate_world(world, verbose=False):
    base_ids = list(world['core_ids'])
    ans = semantic_answer(world, base_ids)
    assert ans == world['answer'], (world['world_id'], 'core answer mismatch', ans, world['answer'])
    full_ids = [it['id'] for it in world['items']]
    full_ans = semantic_answer(world, full_ids)
    assert full_ans == world['answer'], (world['world_id'], 'full-library answer mismatch',
                                         full_ans, world['answer'])
    for s in world.get('sufficient_sets', []):
        assert semantic_answer(world, s) == world['answer'], (world['world_id'], 'sufficient set fails', s)
    for cid in base_ids:
        rem = [x for x in base_ids if x != cid]
        a_rem = semantic_answer(world, rem)
        assert a_rem != world['answer'], (world['world_id'], 'core item not necessary',
                                          cid, a_rem, world['answer'])
    if world['family'] == 'routing':
        core_items = [it for it in world['items'] if it['id'] in set(base_ids)]
        for rec in world.get('records', []):
            applicable = [it for it in core_items
                          if it['public'].get('kind') == 'rule'
                          and _holds(it['public']['condition'], rec)]
            assert len(applicable) == 1, (world['world_id'], 'ambiguous core rules', rec)
    if world['family'] == 'conversion':
        core_items = [it for it in world['items'] if it['id'] in set(base_ids)]
        assert len(core_items) >= 1 and core_items[0]['public']['kind'] == 'rule'
    for it in world['items']:
        if it['kind'] in ('valid_irrelevant', 'neutral', 'valid_competing'):
            a2 = semantic_answer(world, base_ids + [it['id']])
            assert a2 == world['answer'], (world['world_id'], 'valid item changes answer',
                                           it['id'], it['kind'], a2, world['answer'])
    for it in world['items']:
        if it['kind'] == 'incorrect':
            a2 = apply_literal_incorrect(world, base_ids + [it['id']])
            assert a2 != world['answer'], (world['world_id'], 'incorrect item does not change literal answer',
                                           a2, world['answer'])
    # verify exact near/far/neutral length matching for paired triples
    near = sorted([it for it in world['items'] if it.get('subkind') == 'near'],
                  key=lambda x: x['id'].split('-')[-1])
    far = sorted([it for it in world['items'] if it.get('subkind') == 'far'],
                 key=lambda x: x['id'].split('-')[-1])
    neut = sorted([it for it in world['items'] if it.get('subkind') == 'neutral'],
                  key=lambda x: x['id'].split('-')[-1])
    m = min(len(near), len(far), len(neut))
    for i in range(m):
        triples = (near[i], far[i], neut[i])
        tokens = {len(it['text'].split()) for it in triples}
        chars = {len(it['text']) for it in triples}
        assert len(tokens) == 1, (world['world_id'], 'token mismatch triple', i, tokens)
        assert len(chars) == 1, (world['world_id'], 'char mismatch triple', i, chars)
    assert base_ids
    if verbose:
        print('validated', world['world_id'], world['family'], 'answer', ans,
              'items', len(world['items']))
    return True


# ---------------------------------------------------------------------------
# Prompt construction and answer parsing
# ---------------------------------------------------------------------------

def order_items(world, item_ids, order='core_first'):
    wanted = list(item_ids)
    core = set(world['core_ids'])
    if order == 'core_first':
        head = [i for i in wanted if i in core]
        rest = [i for i in wanted if i not in core]
        return head + rest
    if order == 'core_last':
        head = [i for i in wanted if i not in core]
        rest = [i for i in wanted if i in core]
        return head + rest
    if order == 'interleave':
        core_ids = [i for i in wanted if i in core]
        rest = [i for i in wanted if i not in core]
        out = []
        ci = 0
        for idx, rid in enumerate(rest):
            if ci < len(core_ids) and idx % max(1, len(rest)) == 0:
                out.append(core_ids[ci]); ci += 1
            out.append(rid)
        out.extend(core_ids[ci:])
        return out
    if order == 'reverse':
        return list(reversed(wanted))
    return wanted


def build_prompt(world, active_ids, order='core_first'):
    knowledge = world.get('knowledge')
    if knowledge is None:
        knowledge = public_knowledge(world)
    by_id = {it['id']: it for it in knowledge}
    core = set(world.get('core_ids', ()))
    wanted = list(active_ids)
    if order == 'core_first':
        ids = [i for i in wanted if i in core] + [i for i in wanted if i not in core]
    elif order == 'core_last':
        ids = [i for i in wanted if i not in core] + [i for i in wanted if i in core]
    elif order == 'reverse':
        ids = list(reversed(wanted))
    else:
        ids = wanted
    lines = [by_id[i]['text'] for i in ids if i in by_id]
    family = world['family']
    task = world['public_task']
    instruction = world.get('instruction') or task.get('instruction', '')
    if family == 'routing':
        recs = task.get('records') or [task.get('record')]
        rec_lines = '\n'.join(f'Record {i+1}: ' + _record_text(r) + '.'
                              for i, r in enumerate(recs))
        header = ('ROUTING MANUAL\n' + '\n'.join(lines) +
                  '\nRECORDS:\n' + rec_lines +
                  '\nRoute each record in order. ' + instruction)
    elif family == 'arithmetic':
        rec = task.get('record')
        header = ('NUMERIC POLICY\n' + '\n'.join(lines) +
                  '\nRECORD: ' + _record_text(rec) +
                  '\nCompute the final total. ' + instruction)
    elif family == 'conversion':
        header = ('CONVERSION RULES\n' + '\n'.join(lines) +
                  f'\nQUESTION: {task["text"]}\n{instruction}')
    elif family == 'chain_conversion':
        header = ('CONVERSION RULES\n' + '\n'.join(lines) +
                  f'\nQUESTION: {task["text"]}\n{instruction}')
    elif family == 'graph':
        header = ('WEIGHTED DIRECTED EDGES AND NOTES\n' + '\n'.join(lines) +
                  f'\nTASK: weighted shortest path from node {task["start"]} to node {task["goal"]}. ' +
                  instruction)
    else:
        raise ValueError(family)
    return header + '\nAnswer concisely and end with the OUTPUT line.'


def parse_answer(family, text):
    if text is None:
        return None
    text = str(text).strip()
    if family == 'routing':
        m = re.findall(r'OUTPUT\s*=\s*([A-D][A-D\s,;]*)', text)
        if not m:
            return None
        value = re.sub(r'[^A-D]', '', m[-1].upper())
        return value or None
    if family in ('arithmetic', 'conversion', 'chain_conversion'):
        m = re.findall(r'OUTPUT\s*=\s*(-?\d+)', text)
        return int(m[-1]) if m else None
    if family == 'graph':
        m = re.findall(r'OUTPUT\s*=\s*(NONE|-?\d+)', text, flags=re.I)
        if not m:
            return None
        val = m[-1].upper()
        return val if val == 'NONE' else int(val)
    raise ValueError(family)


def is_correct(family, parsed, answer):
    return parsed == answer


def make_demo_worlds():
    """Fresh unseen world generator for the v2 demonstration."""
    return [
        make_routing_world(41011, 'demor41011'),
        make_arithmetic_world(42011, 'demoa42011'),
        make_conversion_world(200, 'democ200'),
        make_graph_world(43011, 'demog43011'),
    ]
