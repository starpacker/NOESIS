"""Deployment-visible feature extraction and public activation ranking.

All functions in this module consume only public task data and public knowledge
items (the ``knowledge`` list carried by ``worlds.public_world``).  They never
read ``answer``, ``core_ids``, ``sufficient_sets``, or item evaluator kinds.
"""
from __future__ import annotations

import math
import re


def condition_matches(cond, record):
    for a, op, v in cond or ():
        if a not in record:
            return False
        x = record[a]
        if op == '=' and x != v:
            return False
        if op == '>=' and int(x) < int(v):
            return False
        if op == '<' and not int(x) < int(v):
            return False
    return True


def _failing_literals(cond, record):
    failures = 0
    for a, op, v in cond or ():
        if a not in record:
            failures += 1
            continue
        x = record[a]
        ok = (x == v) if op == '=' else ((int(x) >= int(v)) if op == '>=' else (int(x) < int(v)))
        if not ok:
            failures += 1
    return failures


def _target_records(world):
    pt = world['public_task']
    if pt.get('records'):
        return list(pt['records'])
    if pt.get('record') is not None:
        return [pt['record']]
    return []


def _tokens(text):
    return set(re.findall(r'[a-z0-9]+', str(text).lower()))


def _directed_reach(edges, source):
    adj = {}
    for u, v in edges:
        adj.setdefault(u, []).append(v)
    seen = {source}
    stack = [source]
    while stack:
        x = stack.pop()
        for y in adj.get(x, ()):
            if y not in seen:
                seen.add(y)
                stack.append(y)
    return seen


def _reverse_reach(edges, target):
    rev = {}
    for u, v in edges:
        rev.setdefault(v, []).append(u)
    seen = {target}
    stack = [target]
    while stack:
        x = stack.pop()
        for y in rev.get(x, ()):
            if y not in seen:
                seen.add(y)
                stack.append(y)
    return seen


def _norm_weighted_edges(edges):
    out = []
    for e in edges:
        if len(e) > 2:
            out.append((e[0], e[1], int(e[2])))
        else:
            out.append((e[0], e[1], 1))
    return out


def _dijkstra(edges, source):
    import heapq
    adj = {}
    for u, v, w in _norm_weighted_edges(edges):
        adj.setdefault(u, []).append((v, w))
    dist = {source: 0}
    pq = [(0, source)]
    while pq:
        d, u = heapq.heappop(pq)
        if d != dist.get(u):
            continue
        for v, w in adj.get(u, ()):
            nd = d + w
            if nd < dist.get(v, 10**12):
                dist[v] = nd
                heapq.heappush(pq, (nd, v))
    return dist


def _bfs_dist(edges, source):
    adj = {}
    for u, v, _w in _norm_weighted_edges(edges):
        adj.setdefault(u, []).append(v)
    dist = {source: 0}
    queue = [source]
    qi = 0
    while qi < len(queue):
        u = queue[qi]; qi += 1
        for v in adj.get(u, []):
            if v not in dist:
                dist[v] = dist[u] + 1
                queue.append(v)
    return dist


def _fwd_dist(edges, source):
    # Weighted shortest-path distances (Dijkstra); equivalent to BFS when all
    # weights are 1 and edges are 2-tuples.
    return _dijkstra(edges, source)


def _rev_dist(edges, target):
    rev = [(v, u, w) for u, v, w in _norm_weighted_edges(edges)]
    return _dijkstra(rev, target)


def _public_weighted_edges(items):
    edges = []
    for it in items:
        p = it.get('public', {})
        if p.get('kind') == 'edge' and p.get('edge'):
            u, v = p['edge']
            edges.append((u, v, int(p.get('weight', 1))))
    return edges


def _public_edges(items):
    edges = []
    for it in items:
        p = it.get('public', {})
        if p.get('kind') == 'edge' and p.get('edge'):
            u, v = p['edge']
            edges.append((u, v))
    return edges


def public_rank_ids(world):
    """Deterministic public relevance ranking of all knowledge items.

    Uses only public task structure and public item metadata/text.  For graph
    tasks structural relevance is *path participation* in the public full graph,
    not the hidden answer.  The ranking is a deployment input used both for
    activation curves and for prefix-based policy candidates.
    """
    knowledge = world.get('knowledge')
    if knowledge is None:
        raise ValueError('world has no public knowledge list')
    pt = world['public_task']
    family = world['family']
    query = ' '.join([str(pt.get('text', '')), str(pt.get('family', '')),
                      str(pt.get('record', '')), str(pt.get('records', ''))])
    q_tokens = _tokens(query)
    records = _target_records(world)
    scores = {}
    if family in ('routing', 'arithmetic'):
        target = records[0] if records else {}
        for it in knowledge:
            p = it.get('public', {})
            text = it.get('text', '')
            lex = len(_tokens(text) & q_tokens) / (len(_tokens(text) | q_tokens) or 1)
            s = 0.0
            if p.get('kind') == 'rule':
                cond = p.get('condition', ())
                applicable = any(condition_matches(cond, r) for r in records)
                if applicable:
                    s += 6.0
                    if family == 'routing' and p.get('priority') == 1:
                        s += 2.0
                    s += 0.25 * _failing_literals(cond, target) * -1.0
                else:
                    fail = _failing_literals(cond, target) if target else 99
                    # a near-miss false rule is more similar than a far false rule
                    s += 1.0 if fail == 1 else 0.0
            elif p.get('kind') == 'note':
                s += 0.0
            elif p.get('kind') == 'incorrect':
                s -= 5.0
            s += lex * 0.5 - len(text) / 5000.0
            scores[it['id']] = s
    elif family in ('conversion', 'chain_conversion'):
        if family == 'conversion':
            pairs = [(pt.get('src_unit'), pt.get('dst_unit'))]
        else:
            pairs = [(st.get('src_unit'), st.get('dst_unit'))
                     for st in pt.get('steps', [])]
        pair_set = set(pairs)
        for it in knowledge:
            p = it.get('public', {})
            text = it.get('text', '')
            lex = len(_tokens(text) & q_tokens) / (len(_tokens(text) | q_tokens) or 1)
            s = 0.0
            if p.get('kind') == 'rule':
                key = (p.get('src_unit'), p.get('dst_unit'))
                if key in pair_set:
                    s += 6.0
                    if p.get('priority') == 1:
                        s += 2.0
                    # smaller priority number is more relevant
                    s += max(0.0, 1.0 - 0.1 * float(p.get('priority', 9)))
            elif p.get('kind') == 'note':
                s += 0.0
            elif p.get('kind') == 'incorrect':
                s -= 5.0
            s += lex * 0.5 - len(text) / 5000.0
            scores[it['id']] = s
    elif family == 'graph':
        start, goal = pt.get('start'), pt.get('goal')
        def usable_edge(it):
            p = it.get('public', {})
            if p.get('kind') == 'edge' and len(p.get('edge', [])) == 2:
                if 'known incorrect' in str(it.get('text', '')).lower():
                    return False
                return True
            return False
        edge_items = [it for it in knowledge if usable_edge(it)]
        full_edges = [(it['public']['edge'][0], it['public']['edge'][1],
                       int(it['public'].get('weight', 1))) for it in edge_items]
        d_from = _fwd_dist(full_edges, start)
        d_to = _rev_dist(full_edges, goal)
        inf = 10**12
        D = d_from.get(goal, inf)
        # An edge lies on some weighted shortest start->goal path iff
        # d_from[u] + weight + d_to[v] == D.
        on_shortest = set()
        if D < inf:
            for it in edge_items:
                u, v = it['public']['edge']
                w = int(it['public'].get('weight', 1))
                if d_from.get(u, inf) + w + d_to.get(v, inf) == D:
                    on_shortest.add(it['id'])
        # Prefer a single deterministic canonical weighted shortest path
        # (ties broken by edge ids only, no hidden labels).
        canonical = set()
        if D < inf:
            cur = goal
            guard = 0
            while cur != start and guard < len(edge_items) + 5:
                guard += 1
                best = None
                for it in edge_items:
                    u, v = it['public']['edge']
                    w = int(it['public'].get('weight', 1))
                    if v == cur and d_from.get(u, inf) + w == d_from.get(cur, inf):
                        cand = (it['id'], u, it['id'])
                        if best is None or cand < best:
                            best = cand
                if best is None:
                    break
                canonical.add(best[2])
                cur = best[1]
        # secondary: edges participating in any start reachability / goal co-reachability
        from_start = _directed_reach([(u, v) for u, v, _w in full_edges], start)
        to_goal = _reverse_reach([(u, v) for u, v, _w in full_edges], goal)
        near_ids = set()
        for it in edge_items:
            u, v = it['public']['edge']
            if it['id'] not in on_shortest and ((u in from_start and v in from_start)
                                                or (u in to_goal and v in to_goal)):
                near_ids.add(it['id'])
        for it in knowledge:
            p = it.get('public', {})
            text = it.get('text', '')
            lex = len(_tokens(text) & q_tokens) / (len(_tokens(text) | q_tokens) or 1)
            s_score = 0.0
            if p.get('kind') == 'edge':
                if it['id'] in canonical:
                    s_score += 100.0
                elif it['id'] in on_shortest:
                    s_score += 50.0
                elif it['id'] in near_ids:
                    s_score += 1.0
            elif p.get('kind') == 'incorrect':
                s_score -= 5.0
            s_score += lex * 0.2 - len(text) / 5000.0
            scores[it['id']] = s_score
    else:
        raise ValueError('unknown family: ' + family)
    order = {it['id']: idx for idx, it in enumerate(knowledge)}
    ranked = sorted(order, key=lambda i: (-scores[i], order[i]))
    by_id = {it['id']: it for it in knowledge}
    def _clean(i):
        it = by_id[i]
        p = it.get('public', {})
        return not (p.get('kind') == 'incorrect'
                    or 'known incorrect' in str(it.get('text', '')).lower())
    return [i for i in ranked if _clean(i)]


def activation_prefix(world, k):
    ranked = public_rank_ids(world)
    if k <= 0:
        return []
    if k >= len(ranked):
        return list(ranked)
    return ranked[:k]


def public_features(world, active_ids):
    """Extract public features for (world, active knowledge subset)."""
    knowledge = world.get('knowledge')
    if knowledge is None:
        raise ValueError('world has no public knowledge list')
    by_id = {k['id']: k for k in knowledge}
    active = [by_id[i] for i in active_ids if i in by_id]
    pt = world['public_task']
    family = world['family']
    records = _target_records(world)
    n = len(active)
    texts = [k.get('text', '') for k in active]
    total_chars = sum(len(t) for t in texts)
    total_tokens = sum(len(t.split()) for t in texts)
    f = {
        'n_active': float(n),
        'n_active_norm': n / 50.0,
        'total_chars': float(total_chars),
        'total_tokens': float(total_tokens),
        'log_tokens': math.log1p(total_tokens),
        'mean_tokens': total_tokens / n if n else 0.0,
        'n_rules_or_edges': 0.0,
        'n_notes': 0.0,
        'n_incorrect_public': 0.0,
        'n_relevant': 0.0,
        'n_applicable': 0.0,
        'n_near_false': 0.0,
        'n_far_false': 0.0,
        'n_offpath': 0.0,
        'n_onpath': 0.0,
        'coverage': 0.0,
        'applicable_recall': 0.0,
        'match_fraction': 0.0,
        'near_fraction': 0.0,
        'far_fraction': 0.0,
        'ambiguity': 0.0,
        'ambiguity_norm': 0.0,
        'first_relevant': 0.0,
        'first_relevant_pos': 0.0,
        'sat_active': 1.0 - math.exp(-n / 10.0) if n else 0.0,
        'notes_fraction': 0.0,
        'known_incorrect_present': 0.0,
        'family_routing': 1.0 if family == 'routing' else 0.0,
        'family_arithmetic': 1.0 if family == 'arithmetic' else 0.0,
        'family_conversion': 1.0 if family == 'conversion' else 0.0,
        'family_chain_conversion': 1.0 if family == 'chain_conversion' else 0.0,
        'family_graph': 1.0 if family == 'graph' else 0.0,
    }
    if family in ('routing', 'arithmetic'):
        target = records[0] if records else {}
        full_applicable = 0
        for it in knowledge:
            p = it.get('public', {})
            if p.get('kind') == 'rule':
                if family == 'routing':
                    if any(condition_matches(p.get('condition', ()), r) for r in records):
                        full_applicable += 1
                else:
                    if target and condition_matches(p.get('condition', ()), target):
                        full_applicable += 1
        applicable_active = []
        for idx, it in enumerate(active):
            p = it.get('public', {})
            kind = p.get('kind')
            if kind == 'rule':
                f['n_rules_or_edges'] += 1
                cond = p.get('condition', ())
                if family == 'routing':
                    applicable = any(condition_matches(cond, r) for r in records)
                else:
                    applicable = bool(target) and condition_matches(cond, target)
                if applicable:
                    f['n_applicable'] += 1
                    f['n_relevant'] += 1
                    applicable_active.append(it)
                    if idx == 0:
                        f['first_relevant'] = 1.0
                    if f['first_relevant_pos'] == 0.0:
                        f['first_relevant_pos'] = idx / max(1, n)
                else:
                    fail = _failing_literals(cond, target) if target else 99
                    if fail == 1:
                        f['n_near_false'] += 1
                    elif fail >= 2:
                        f['n_far_false'] += 1
            elif kind == 'note':
                f['n_notes'] += 1
            elif kind == 'incorrect':
                f['n_incorrect_public'] += 1
                f['known_incorrect_present'] = 1.0
        # routing coverage: fraction of records with an active priority-1 rule
        if family == 'routing' and records:
            covered = 0
            ambig = 0
            for rec in records:
                applicable = [it for it in applicable_active
                              if condition_matches(it['public'].get('condition', ()), rec)]
                if any(it['public'].get('priority') == 1 for it in applicable):
                    covered += 1
                if len(applicable) >= 2:
                    ambig += 1
            f['coverage'] = covered / len(records)
            f['ambiguity'] = ambig / len(records)
            f['applicable_recall'] = f['coverage']
        elif family == 'arithmetic':
            f['coverage'] = (len(applicable_active) / full_applicable) if full_applicable else 1.0
            f['applicable_recall'] = f['coverage']
            pos = sum(1 for it in applicable_active
                      if (it['public'].get('adjustment') or 0) > 0)
            neg = sum(1 for it in applicable_active
                      if (it['public'].get('adjustment') or 0) < 0)
            f['ambiguity'] = 1.0 if (pos and neg) else 0.0
        f['ambiguity_norm'] = f['ambiguity']
    elif family in ('conversion', 'chain_conversion'):
        if family == 'conversion':
            pairs = [(pt.get('src_unit'), pt.get('dst_unit'))]
        else:
            pairs = [(st.get('src_unit'), st.get('dst_unit'))
                     for st in pt.get('steps', [])]
        pair_set = set(pairs)
        # full-library applicability: how many pairs have at least one rule
        covered_pairs = set()
        full_applicable = 0
        for it in knowledge:
            p = it.get('public', {})
            if p.get('kind') == 'rule':
                key = (p.get('src_unit'), p.get('dst_unit'))
                if key in pair_set:
                    full_applicable += 1
                    covered_pairs.add(key)
        applicable_active = []
        for idx, it in enumerate(active):
            p = it.get('public', {})
            kind = p.get('kind')
            if kind == 'rule':
                f['n_rules_or_edges'] += 1
                key = (p.get('src_unit'), p.get('dst_unit'))
                if key in pair_set:
                    f['n_applicable'] += 1
                    f['n_relevant'] += 1
                    applicable_active.append(it)
                    if idx == 0:
                        f['first_relevant'] = 1.0
                    if f['first_relevant_pos'] == 0.0:
                        f['first_relevant_pos'] = idx / max(1, n)
                else:
                    # near = shares exactly one unit with a required pair
                    shared = max([int(p.get('src_unit') == s) + int(p.get('dst_unit') == t)
                                  for s, t in pair_set] or [0])
                    if shared == 1:
                        f['n_near_false'] += 1
                    elif shared == 0:
                        f['n_far_false'] += 1
            elif kind == 'note':
                f['n_notes'] += 1
            elif kind == 'incorrect':
                f['n_incorrect_public'] += 1
                f['known_incorrect_present'] = 1.0
        covered_active = {(it['public'].get('src_unit'), it['public'].get('dst_unit'))
                          for it in applicable_active}
        f['coverage'] = (len(covered_active) / len(pair_set)) if pair_set else 1.0
        f['applicable_recall'] = f['coverage']
        # ambiguity: more than one applicable rule for any required pair
        ambig = 0.0
        for s, t in pair_set:
            cnt = sum(1 for it in applicable_active
                      if (it['public'].get('src_unit'), it['public'].get('dst_unit')) == (s, t))
            if cnt >= 2:
                ambig += 1.0
        f['ambiguity'] = ambig / len(pair_set) if pair_set else 0.0
        f['ambiguity_norm'] = f['ambiguity']
    elif family == 'graph':
        start, goal = pt.get('start'), pt.get('goal')
        def usable_edge(it):
            p = it.get('public', {})
            return (p.get('kind') == 'edge' and len(p.get('edge', [])) == 2
                    and 'known incorrect' not in str(it.get('text', '')).lower())
        full_edges = [(it['public']['edge'][0], it['public']['edge'][1],
                       int(it['public'].get('weight', 1)))
                      for it in knowledge if usable_edge(it)]
        d_from_full = _fwd_dist(full_edges, start)
        d_to_full = _rev_dist(full_edges, goal)
        inf = 10**12
        D_full = d_from_full.get(goal, inf)
        on_shortest_full = set()
        if D_full < inf:
            for it in knowledge:
                if not usable_edge(it):
                    continue
                u, v = it['public']['edge']
                w = int(it['public'].get('weight', 1))
                if d_from_full.get(u, inf) + w + d_to_full.get(v, inf) == D_full:
                    on_shortest_full.add((u, v, w))
        edges_active = []
        for it in active:
            p = it.get('public', {})
            if p.get('kind') == 'edge':
                f['n_rules_or_edges'] += 1
                edges_active.append((p.get('edge')[0], p.get('edge')[1],
                                     int(p.get('weight', 1))))
            elif p.get('kind') == 'note':
                f['n_notes'] += 1
            elif p.get('kind') == 'incorrect':
                f['n_incorrect_public'] += 1
                f['known_incorrect_present'] = 1.0
        d_from = _fwd_dist(edges_active, start)
        d_to = _rev_dist(edges_active, goal)
        connected = int(goal in d_from)
        active_shortest = []
        if connected:
            D = d_from[goal]
            active_shortest = [e for e in edges_active
                               if d_from.get(e[0], inf) + e[2] + d_to.get(e[1], inf) == D]
        on_path_set = set(active_shortest)
        relevant_active = [e for e in edges_active if e in on_shortest_full]
        f['n_onpath'] = float(len(active_shortest))
        f['n_offpath'] = float(len(edges_active) - len(active_shortest))
        f['n_relevant'] = float(len(relevant_active))
        f['n_applicable'] = float(len(active_shortest))
        f['coverage'] = float(connected)
        f['applicable_recall'] = float(connected)
        if edges_active:
            active_from = _directed_reach([(u, v) for u, v, _w in edges_active], start)
            active_to = _reverse_reach([(u, v) for u, v, _w in edges_active], goal)
            near = []
            far = []
            for e in edges_active:
                if e in on_path_set or e in on_shortest_full:
                    continue
                u, v, _w = e
                if (u in active_from or v in active_to
                        or u in active_to or v in active_from):
                    near.append(e)
                else:
                    far.append(e)
            f['n_near_false'] = float(len(near))
            f['n_far_false'] = float(len(far))
        outdeg = {}
        for u, v, _w in edges_active:
            if u in d_from:
                outdeg[u] = outdeg.get(u, 0) + 1
        f['ambiguity'] = float(sum(1 for v in outdeg.values() if v >= 2))
        f['ambiguity_norm'] = f['ambiguity'] / max(1.0, float(len(edges_active)))
        for idx, it in enumerate(active):
            p = it.get('public', {})
            if (p.get('kind') in ('edge', 'incorrect') and len(p.get('edge', [])) == 2
                    and (p['edge'][0], p['edge'][1],
                         int(p.get('weight', 1))) in on_path_set):
                if idx == 0:
                    f['first_relevant'] = 1.0
                if f['first_relevant_pos'] == 0.0:
                    f['first_relevant_pos'] = idx / max(1, n)
                break
    else:
        raise ValueError('unknown family: ' + family)
    f['match_fraction'] = f['n_relevant'] / n if n else 0.0
    f['near_fraction'] = f['n_near_false'] / n if n else 0.0
    f['far_fraction'] = f['n_far_false'] / n if n else 0.0
    f['notes_fraction'] = f['n_notes'] / n if n else 0.0
    # interaction terms used by candidate mechanism theories
    f['near_x_load'] = f['near_fraction'] * f['log_tokens']
    f['far_x_load'] = f['far_fraction'] * f['log_tokens']
    f['coverage_x_load'] = f['coverage'] * f['log_tokens']
    f['missing_coverage_x_load'] = (1.0 - f['coverage']) * f['log_tokens']
    f['n_near_norm'] = f['n_near_false'] / 20.0
    f['n_relevant_norm'] = f['n_relevant'] / 10.0
    f['offpath_fraction'] = f['n_offpath'] / n if n else 0.0
    return f
