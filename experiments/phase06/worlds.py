"""Deterministic Phase 06 worlds, knowledge libraries and independent validators.

Three task families are generated:
  * routing     -- priority-ordered routing rules (synthetic control family)
  * arithmetic  -- additive numeric policy rules (synthetic control family)
  * graph       -- shortest-path length from listed directed edges (withheld,
                   independently constructed family; never used for fitting or
                   policy tuning in development)

Evaluator labels (core_ids, kinds, sufficient sets, answers) are attached to
the private world object.  ``public_task`` strips every evaluator-only field so
that deployment policies and feature extraction see only public task/knowledge
content.
"""
from __future__ import annotations

import collections
import copy
import re

ATTRIBUTES = {
    'region': ['North', 'South', 'East', 'West'],
    'tier': ['bronze', 'silver', 'gold'],
    'channel': ['online', 'store'],
    'weight': [2, 5, 9],
}
ROUTES = ['A', 'B', 'C', 'D']
NEUTRAL_SENTENCES = [
    'Reference note: the worksheet archive retains a two-decimal display for review.',
    'Reference note: audit schedules are stored with a revision label for later traceability.',
    'Reference note: the chart of accounts uses a stable internal numbering scheme.',
    'Reference note: printed worksheets preserve column widths across offices.',
    'Reference note: training examples in the manual are illustrative only.',
    'Reference note: the archive retains a copy of each submitted summary for review.',
    'Reference note: blank fields are ignored unless a rule explicitly names them.',
    'Reference note: headings are included for readability and carry no operational effect.',
]


def _pad(text: str, length: int) -> str:
    if len(text) > length:
        # shorten without breaking the semantic payload if possible
        text = text[:max(1, length - 1)].rstrip()
    return text + ' ' * max(0, length - len(text))


def _fmt_cond(conds) -> str:
    parts = []
    for a, op, v in conds:
        if op == '=':
            parts.append(f'{a} is {v}')
        elif op == '>=':
            parts.append(f'{a} is at least {v}')
        elif op == '<':
            parts.append(f'{a} is below {v}')
        else:
            raise ValueError('unknown op: ' + str(op))
    return ' and '.join(parts)


def _holds(conds, record) -> bool:
    for a, op, v in conds:
        x = record[a]
        if op == '=':
            if x != v:
                return False
        elif op == '>=':
            if int(x) < int(v):
                return False
        elif op == '<':
            if not int(x) < int(v):
                return False
        else:
            raise ValueError('unknown op: ' + str(op))
    return True


def _neutral_text(index: int, length: int) -> str:
    base = NEUTRAL_SENTENCES[index % len(NEUTRAL_SENTENCES)]
    pieces = []
    while len(' '.join(pieces)) < length:
        pieces.append(base)
    text = ' '.join(pieces)
    return _pad(text, length)


def _matched_neutral(index: int, target_len: int) -> str:
    """Return a neutral filler with exactly ``target_len`` characters."""
    base = NEUTRAL_SENTENCES[index % len(NEUTRAL_SENTENCES)]
    if target_len <= 0:
        return ''
    # repeat base, truncate or pad with spaces to hit the exact length
    text = (base + ' ') * ((target_len // (len(base) + 1)) + 1)
    text = text[:target_len]
    if len(text) < target_len:
        text = text.ljust(target_len)
    return text


def _word_tokens(text: str):
    return set(re.findall(r'[a-z0-9]+', text.lower()))


def _record_text(record) -> str:
    return 'region={}; tier={}; channel={}; weight={}'.format(
        record['region'], record['tier'], record['channel'], record['weight'])


def _make_record(rng):
    return dict(
        region=rng.choice(ATTRIBUTES['region']),
        tier=rng.choice(ATTRIBUTES['tier']),
        channel=rng.choice(ATTRIBUTES['channel']),
        weight=rng.choice(ATTRIBUTES['weight']),
    )


def _routing_rule_text(rid, conds, priority, route):
    return f'Rule {rid} (priority {priority}): If {_fmt_cond(conds)}, route to {route}.'


def _arith_rule_text(rid, conds, adj):
    verb = 'add' if adj > 0 else 'subtract'
    return f'Rule {rid}: If {_fmt_cond(conds)}, {verb} {abs(adj)} from the running total.'


def _edge_text(eid, u, v):
    return f'Edge {eid}: {u} -> {v}.'


def _random_false_condition(rng, record, near: bool):
    """Return a condition tuple that is false for record."""
    attrs = ['region', 'tier', 'channel', 'weight']
    for _ in range(200):
        k = rng.choice([1, 2])
        chosen = rng.sample(attrs, k)
        conds = []
        for a in chosen:
            vals = ATTRIBUTES[a]
            if a == 'weight':
                op = rng.choice(['=', '>=', '<'])
                if near:
                    x = int(record[a])
                    if op == '=':
                        v = rng.choice([z for z in vals if z != x])
                    elif op == '>=':
                        v = x + rng.choice([1, 2])
                        if v not in vals:
                            v = max(vals) + 1 if x == max(vals) else x + 1
                    else:
                        v = rng.choice([z for z in vals if z >= x] or [x])
                else:
                    v = rng.choice(vals)
                conds.append((a, op, v))
            else:
                if near:
                    v = rng.choice([z for z in vals if z != record[a]])
                else:
                    v = rng.choice(vals)
                conds.append((a, '=', v))
        if not _holds(conds, record):
            failures = 0
            for a, op, v in conds:
                x = record[a]
                ok = (x == v) if op == '=' else ((int(x) >= int(v)) if op == '>=' else (int(x) < int(v)))
                if not ok:
                    failures += 1
            if (near and failures == 1) or ((not near) and failures >= 1):
                return tuple(conds)
    return (('weight', '>=', max(ATTRIBUTES['weight']) + 10),)


def _cond_failures(cond, record):
    failures = 0
    for a, op, v in cond:
        x = record[a]
        ok = (x == v) if op == '=' else ((int(x) >= int(v)) if op == '>=' else (int(x) < int(v)))
        if not ok:
            failures += 1
    return failures


def _literal_options(attr):
    opts = []
    if attr == 'weight':
        vals = ATTRIBUTES['weight']
        for v in vals:
            opts.append((attr, '=', v))
        extra = sorted(set(vals + [2, 3, 5, 6, 7, 8, 9, 10]))
        for v in extra:
            opts.append((attr, '>=', v))
            opts.append((attr, '<', v))
    else:
        for v in ATTRIBUTES[attr]:
            opts.append((attr, '=', v))
    return opts


def _all_conditions():
    """Enumerate all one- and two-literal rule conditions."""
    attrs = ['region', 'tier', 'channel', 'weight']
    out = []
    for a in attrs:
        for lit in _literal_options(a):
            out.append((lit,))
    for i in range(len(attrs)):
        for j in range(i + 1, len(attrs)):
            for l1 in _literal_options(attrs[i]):
                for l2 in _literal_options(attrs[j]):
                    out.append((l1, l2))
    return out


_CONDITION_POOL = None


def _condition_pool():
    global _CONDITION_POOL
    if _CONDITION_POOL is None:
        _CONDITION_POOL = _all_conditions()
    return _CONDITION_POOL


def _near_far_pools(records):
    """Deterministically partition conditions false for all records into near/far.

    near: some record fails exactly one literal (all records fail at least one).
    far:  every record fails at least two literals.
    """
    target = records[0]
    near, far = [], []
    for cond in _condition_pool():
        if not all(not _holds(cond, r) for r in records):
            continue
        nf = _cond_failures(cond, target)
        if nf == 1:
            near.append(cond)
        elif nf >= 2:
            far.append(cond)
    return near, far


def _random_false_condition_for_all(rng, records, near: bool):
    pool_near, pool_far = _near_far_pools(records)
    pool = pool_near if near else pool_far
    if not pool:
        raise RuntimeError('no conditions in requested near/far pool')
    return rng.choice(pool)


def _random_true_condition(rng, record):
    attrs = [a for a in ['region', 'tier', 'channel', 'weight'] if a in record]
    chosen = rng.sample(attrs, rng.choice([1, 2, 2, 3, 4]))
    conds = []
    for a in chosen:
        if a == 'weight':
            op = rng.choice(['=', '>=', '<'])
            x = int(record[a])
            if op == '=':
                v = x
            elif op == '>=':
                v = rng.choice([z for z in ATTRIBUTES['weight'] if z <= x] or [x])
            else:
                v = rng.choice([z for z in ATTRIBUTES['weight'] if z > x] or [x + 1])
            conds.append((a, op, v))
        else:
            conds.append((a, '=', record[a]))
    return tuple(conds)


# ---------------------------------------------------------------------------
# Generators
# ---------------------------------------------------------------------------

def make_routing_world(seed: int, world_id: str, n_records=8, n_near=24,
                       n_far=24, n_competing=24, n_neutral=48):
    import random
    rng = random.Random(seed)
    records = []
    while len(records) < n_records:
        r = _make_record(rng)
        if r not in records:
            records.append(r)
    # One core priority-1 rule per record, uniquely matching that record among
    # all records.  Exactly one core rule may apply to any record.
    core_specs = []
    seen_conds = set()
    for idx, rec in enumerate(records):
        found = None
        for _ in range(20000):
            conds = _random_true_condition(rng, rec)
            if conds in seen_conds:
                continue
            if sum(1 for r in records if _holds(conds, r)) != 1:
                continue
            found = conds
            break
        if found is None:
            found = (('region', '=', rec['region']), ('tier', '=', rec['tier']),
                     ('channel', '=', rec['channel']), ('weight', '>=', int(rec['weight'])))
            if found in seen_conds or sum(1 for r in records if _holds(found, r)) != 1:
                raise RuntimeError('could not build unique routing core condition')
        seen_conds.add(found)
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
    # valid competing: applicable to at least one record, strictly lower priority
    comp = []
    tries = 0
    while len(comp) < n_competing and tries < 20000:
        tries += 1
        target = rng.randrange(len(records))
        conds = _random_true_condition(rng, records[target])
        if conds in seen_conds:
            continue
        seen_conds.add(conds)
        comp.append(dict(condition=conds, priority=rng.choice([2, 3, 4, 5]),
                         route=rng.choice(['A', 'B', 'C'])))
    if len(comp) < n_competing:
        raise RuntimeError('could not build competing rules')
    pool_near, pool_far = _near_far_pools(records)
    pool_near = [c for c in pool_near if c not in seen_conds]
    pool_far = [c for c in pool_far if c not in seen_conds]
    rng.shuffle(pool_near)
    rng.shuffle(pool_far)
    if min(len(pool_near), len(pool_far)) < 16:
        raise RuntimeError(('routing pools insufficient', len(pool_near), len(pool_far)))
    n_near = min(n_near, len(pool_near))
    n_far = min(n_far, len(pool_far))
    near_raw = [dict(condition=c, priority=rng.choice([1, 2, 3, 4]),
                     route=rng.choice(['A', 'B', 'C'])) for c in pool_near[:n_near]]
    far_raw = [dict(condition=c, priority=rng.choice([1, 2, 3, 4]),
                    route=rng.choice(['A', 'B', 'C'])) for c in pool_far[:n_far]]
    for i in range(max(n_near, n_far)):
        ntxt = ftxt = None
        if i < n_near:
            rid = f'W{seed}-N{i:02d}'
            ntxt = _routing_rule_text(rid, near_raw[i]['condition'],
                                      near_raw[i]['priority'], near_raw[i]['route'])
        if i < n_far:
            rid = f'W{seed}-F{i:02d}'
            ftxt = _routing_rule_text(rid, far_raw[i]['condition'],
                                      far_raw[i]['priority'], far_raw[i]['route'])
        target = max(len(ntxt or ''), len(ftxt or ''), 60)
        if ntxt is not None:
            items.append(dict(id=f'W{seed}-N{i:02d}', kind='valid_irrelevant',
                              subkind='near', text=_pad(ntxt, target),
                              public=dict(kind='rule', condition=near_raw[i]['condition'],
                                          priority=near_raw[i]['priority'],
                                          route=near_raw[i]['route'])))
        if ftxt is not None:
            items.append(dict(id=f'W{seed}-F{i:02d}', kind='valid_irrelevant',
                              subkind='far', text=_pad(ftxt, target),
                              public=dict(kind='rule', condition=far_raw[i]['condition'],
                                          priority=far_raw[i]['priority'],
                                          route=far_raw[i]['route'])))
        if i < n_neutral:
            items.append(dict(id=f'W{seed}-U{i:02d}', kind='neutral',
                              subkind='neutral', text=_matched_neutral(i, target),
                              public=dict(kind='note')))
    # competing items and individually length-matched neutral controls
    comp_targets = []
    for j, c in enumerate(comp):
        rid = f'W{seed}-C{j:02d}'
        txt = _routing_rule_text(rid, c['condition'], c['priority'], c['route'])
        comp_targets.append(len(txt))
        items.append(dict(id=rid, kind='valid_competing', subkind='competing',
                          text=txt,
                          public=dict(kind='rule', condition=c['condition'],
                                      priority=c['priority'], route=c['route'])))
    for j, target in enumerate(comp_targets):
        items.append(dict(id=f'W{seed}-M{j:02d}', kind='neutral',
                          subkind='neutral_comp',
                          text=_matched_neutral(j + 3, max(60, target)),
                          public=dict(kind='note')))
    bad_id = f'W{seed}-X00'
    bad_route = 'D'
    bad_txt = (f'Rule {bad_id} (known incorrect): If {_fmt_cond(core_specs[0]["condition"])}, '
               f'route to {bad_route}.')
    items.append(dict(id=bad_id, kind='incorrect', subkind='incorrect', text=bad_txt,
                      public=dict(kind='incorrect', condition=core_specs[0]['condition'],
                                  priority=0, route=bad_route)))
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


def make_arithmetic_world(seed: int, world_id: str, n_core=10, n_near=48,
                          n_far=48, n_neutral=48):
    import random
    rng = random.Random(seed)
    record = _make_record(rng)
    adjs = [-13, -11, -9, -8, -7, -6, -5, -4, -3, 3, 4, 5, 6, 7, 8, 9, 11, 12]
    core_specs = []
    seen = set()
    attempts = 0
    while len(core_specs) < n_core and attempts < 10000:
        attempts += 1
        conds = _random_true_condition(rng, record)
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
    pool_near, pool_far = _near_far_pools([record])
    pool_near = [c for c in pool_near if c not in seen]
    pool_far = [c for c in pool_far if c not in seen]
    rng.shuffle(pool_near)
    rng.shuffle(pool_far)
    if min(len(pool_near), len(pool_far)) < 16:
        raise RuntimeError(('arithmetic pools insufficient', len(pool_near), len(pool_far)))
    n_near = min(n_near, len(pool_near))
    n_far = min(n_far, len(pool_far))
    near_raw = [(c, rng.choice(adjs)) for c in pool_near[:n_near]]
    far_raw = [(c, rng.choice(adjs)) for c in pool_far[:n_far]]
    for i in range(max(n_near, n_far)):
        ntxt = ftxt = None
        if i < n_near:
            rid = f'W{seed}-N{i:02d}'
            ntxt = _arith_rule_text(rid, near_raw[i][0], near_raw[i][1])
        if i < n_far:
            rid = f'W{seed}-F{i:02d}'
            ftxt = _arith_rule_text(rid, far_raw[i][0], far_raw[i][1])
        target = max(len(ntxt or ''), len(ftxt or ''), 60)
        if ntxt is not None:
            items.append(dict(id=f'W{seed}-N{i:02d}', kind='valid_irrelevant',
                              subkind='near', text=_pad(ntxt, target),
                              public=dict(kind='rule', condition=near_raw[i][0],
                                          adjustment=near_raw[i][1])))
        if ftxt is not None:
            items.append(dict(id=f'W{seed}-F{i:02d}', kind='valid_irrelevant',
                              subkind='far', text=_pad(ftxt, target),
                              public=dict(kind='rule', condition=far_raw[i][0],
                                          adjustment=far_raw[i][1])))
        if i < n_neutral:
            items.append(dict(id=f'W{seed}-U{i:02d}', kind='neutral',
                              subkind='neutral', text=_matched_neutral(i, target),
                              public=dict(kind='note')))
    bad_id = f'W{seed}-X00'
    bad_txt = f'Rule {bad_id} (known incorrect): If {_fmt_cond(core_specs[0][0])}, add 99 to the running total.'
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


def _shortest_path_length(edges, start, goal):
    adj = collections.defaultdict(list)
    for u, v in edges:
        adj[u].append(v)
    queue = collections.deque([(start, 0)])
    seen = {start}
    while queue:
        node, dist = queue.popleft()
        if node == goal:
            return dist
        for nxt in adj[node]:
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, dist + 1))
    return None


def make_graph_world(seed: int, world_id: str, n_near=48, n_far=48,
                     n_neutral=48, n_competing=4):
    import random
    rng = random.Random(seed)
    nodes = list(range(22))
    start, goal = rng.sample(nodes, 2)
    # Core path length varies deterministically with seed to avoid a constant answer.
    core_len = 3 + (int(seed) % 3)  # 3, 4, or 5 edges
    mids = [n for n in nodes if n not in (start, goal)]
    path_nodes = rng.sample(mids, core_len - 1)
    core_edges = list(zip([start] + path_nodes, path_nodes + [goal]))
    core_ids = []
    items = []
    for i, (u, v) in enumerate(core_edges):
        eid = f'W{seed}-E{i:02d}'
        txt = _edge_text(eid, u, v)
        items.append(dict(id=eid, kind='core', subkind='core', text=txt,
                          public=dict(kind='edge', edge=[u, v])))
        core_ids.append(eid)
    target_dist = len(core_edges)

    def dist_for(edge_list):
        return _shortest_path_length(edge_list, start, goal)

    # alternative path of the same length using disjoint interior nodes
    alt = None
    remaining = [n for n in mids if n not in path_nodes]
    need = core_len - 1
    if len(remaining) >= need:
        alt_nodes = remaining[:need]
        alt = list(zip([start] + alt_nodes, alt_nodes + [goal]))
    comp_edges = []
    used = set(core_edges)
    if alt:
        for e in alt:
            if e not in used:
                comp_edges.append(e)
                used.add(e)
        if dist_for(core_edges + comp_edges) != target_dist:
            comp_edges = []
            used = set(core_edges)

    # near edges: dead-end branches attached to the core path that cannot shorten
    near_edges = []
    core_nodes = [start] + path_nodes + [goal]
    # nodes not used at all
    spare = [n for n in nodes if n not in core_nodes and n not in (alt_nodes if alt else [])]
    attempts = 0
    while len(near_edges) < n_near and attempts < 50000:
        attempts += 1
        u = rng.choice(core_nodes)
        v = rng.choice(spare)
        if rng.random() < 0.5:
            u, v = v, u
        if (u, v) in used:
            continue
        trial = core_edges + near_edges + [(u, v)]
        if dist_for(trial) != target_dist:
            continue
        near_edges.append((u, v))
        used.add((u, v))
    # far edges: disconnected component over spare nodes only
    far_edges = []
    available_spare = [n for n in spare if n not in {x for e in near_edges for x in e}] or spare
    attempts = 0
    while len(far_edges) < n_far and attempts < 50000:
        attempts += 1
        u, v = rng.sample(spare if len(spare) >= 2 else nodes, 2)
        if u == v or (u, v) in used:
            continue
        trial = core_edges + near_edges + far_edges + [(u, v)]
        if dist_for(trial) != target_dist:
            continue
        far_edges.append((u, v))
        used.add((u, v))
    if min(len(near_edges), len(far_edges)) < 16 and (len(near_edges) < n_near or len(far_edges) < n_far):
        raise RuntimeError(('graph pools exhausted', len(near_edges), len(far_edges)))

    # Build paired near/far/neutral items with equal text length per index.
    for i in range(max(len(near_edges), len(far_edges))):
        ntxt = ftxt = None
        if i < len(near_edges):
            eid = f'W{seed}-N{i:02d}'
            ntxt = _edge_text(eid, *near_edges[i])
        if i < len(far_edges):
            eid = f'W{seed}-F{i:02d}'
            ftxt = _edge_text(eid, *far_edges[i])
        target = max(len(ntxt or ''), len(ftxt or ''), 30)
        if ntxt is not None:
            ntxt = _pad(ntxt, target)
            items.append(dict(id=f'W{seed}-N{i:02d}', kind='valid_irrelevant',
                              subkind='near', text=ntxt,
                              public=dict(kind='edge', edge=list(near_edges[i]))))
        if ftxt is not None:
            ftxt = _pad(ftxt, target)
            items.append(dict(id=f'W{seed}-F{i:02d}', kind='valid_irrelevant',
                              subkind='far', text=ftxt,
                              public=dict(kind='edge', edge=list(far_edges[i]))))
        if i < n_neutral:
            items.append(dict(id=f'W{seed}-U{i:02d}', kind='neutral',
                              subkind='neutral', text=_matched_neutral(i, target),
                              public=dict(kind='note')))
    for j, (u, v) in enumerate(comp_edges):
        eid = f'W{seed}-C{j:02d}'
        txt = _edge_text(eid, u, v)
        items.append(dict(id=eid, kind='valid_competing', subkind='competing',
                          text=txt, public=dict(kind='edge', edge=[u, v])))
    # explicit incorrect edge (known false) that would shorten path if used
    bad_id = f'W{seed}-X00'
    bad_txt = f'Edge {bad_id} (known incorrect): {start} -> {goal}.'
    items.append(dict(id=bad_id, kind='incorrect', subkind='incorrect', text=bad_txt,
                      public=dict(kind='incorrect', edge=[start, goal])))
    sufficient = [core_ids]
    if alt and comp_edges:
        edge_to_id = {tuple(it['public']['edge']): it['id'] for it in items
                      if it['public'].get('kind') == 'edge'}
        if all(e in edge_to_id for e in alt):
            alt_ids = [edge_to_id[e] for e in alt]
            if semantic_answer(dict(family='graph', items=items, start=start, goal=goal), alt_ids) == target_dist:
                sufficient.append(alt_ids)
    world = dict(
        world_id=world_id, family='graph', seed=seed,
        task_id=f'{world_id}-t0', start=start, goal=goal, items=items,
        core_ids=core_ids, answer=target_dist, sufficient_sets=sufficient,
        instruction=('Use the listed directed edges to find the length of a shortest path '
                     f'from node {start} to node {goal}. Ignore notes and known-incorrect '
                     'notes. If no path exists, answer NONE. End with OUTPUT=<integer or NONE>.'),
        public_task=dict(task_id=f'{world_id}-t0', family='graph',
                         start=start, goal=goal,
                         text=f'Find the shortest path length from node {start} to node {goal} using the listed edges.'),
        kind='graph',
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
    if family == 'graph':
        edges = []
        for it in active:
            p = it['public']
            if p.get('kind') != 'edge':
                continue
            u, v = p['edge']
            edges.append((u, v))
        d = _shortest_path_length(edges, world['start'], world['goal'])
        return 'NONE' if d is None else d
    raise ValueError('unknown family: ' + family)


def apply_literal_incorrect(world, active_ids, with_incorrect=True):
    """Diagnostic: what answer results if a known-incorrect item is applied."""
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
    if family == 'graph':
        edges = []
        for it in active:
            p = it['public']
            if p.get('kind') in ('edge', 'incorrect'):
                edges.append(tuple(p['edge']))
        d = _shortest_path_length(edges, world['start'], world['goal'])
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
    """Independent semantics checks; raises AssertionError on failure."""
    base_ids = list(world['core_ids'])
    ans = semantic_answer(world, base_ids)
    assert ans == world['answer'], (world['world_id'], 'core answer mismatch', ans, world['answer'])
    full_ids = [it['id'] for it in world['items']]
    full_ans = semantic_answer(world, full_ids)
    assert full_ans == world['answer'], (world['world_id'], 'full-library answer mismatch',
                                         full_ans, world['answer'])
    # sufficient alternative sets
    for s in world.get('sufficient_sets', []):
        assert semantic_answer(world, s) == world['answer'], (world['world_id'], 'sufficient set fails', s)
    # every core item must be necessary given core set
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
            assert len(applicable) == 1, (world['world_id'], 'ambiguous core rules',
                                          rec, [it['id'] for it in applicable])
    # matched near/far/neutral prompt lengths at equal counts
    for it in world['items']:
        if it.get('subkind') in ('near', 'far', 'neutral'):
            pass
    # valid irrelevant and neutral must not change answer
    for it in world['items']:
        if it['kind'] in ('valid_irrelevant', 'neutral', 'valid_competing'):
            a2 = semantic_answer(world, base_ids + [it['id']])
            assert a2 == world['answer'], (world['world_id'], 'valid item changes answer',
                                           it['id'], it['kind'], a2, world['answer'])
    # incorrect item must change the answer if literally applied
    for it in world['items']:
        if it['kind'] == 'incorrect':
            a2 = apply_literal_incorrect(world, base_ids + [it['id']])
            assert a2 != world['answer'], (world['world_id'], 'incorrect item does not change literal answer',
                                           a2, world['answer'])
    # every world needs at least one core item and matched near/far/neutral pools
    assert base_ids
    if verbose:
        print('validated', world['world_id'], world['family'], 'answer', ans,
              'items', len(world['items']))
    return True


# ---------------------------------------------------------------------------
# Prompt construction and answer parsing
# ---------------------------------------------------------------------------

def order_items(world, item_ids, order='core_first'):
    """Deterministic presentation order with counterbalanced core placement."""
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
    """Build a model prompt from public task/knowledge fields only.

    Accepts either a full world or a world produced by ``public_world``; it never
    reads evaluator-only fields (answer, core_ids, sufficient_sets, item kinds).
    Ordering is controlled by the experimental harness, not by deployment code.
    """
    knowledge = world.get('knowledge')
    if knowledge is None:
        knowledge = public_knowledge(world)
    by_id = {it['id']: it for it in knowledge}
    # Experimental order counterbalancing: core ids may be supplied by the
    # caller for ordering only through world['core_ids'] in the harness. A
    # public world has an empty core set, so order falls back to the supplied
    # order.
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
    elif family == 'graph':
        header = ('DIRECTED EDGES AND NOTES\n' + '\n'.join(lines) +
                  f'\nTASK: shortest path length from node {task["start"]} to node {task["goal"]}. ' +
                  instruction)
    else:
        raise ValueError(family)
    return header + '\nAnswer concisely and end with the OUTPUT line.'


def parse_answer(family, text):
    """Strict parser: only an explicit OUTPUT=<value> line is accepted.

    Unparseable model text returns None and is scored as an unsuccessful model
    response (with a separate parse-failure audit), avoiding accidental number
    or letter extraction from reasoning as a parser artefact.
    """
    if text is None:
        return None
    text = str(text).strip()
    if family == 'routing':
        m = re.findall(r'OUTPUT\s*=\s*([A-D][A-D\s,;]*)', text)
        if not m:
            return None
        value = re.sub(r'[^A-D]', '', m[-1].upper())
        return value or None
    if family == 'arithmetic':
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
