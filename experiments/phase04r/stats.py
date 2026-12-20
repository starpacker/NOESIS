"""Exploratory paired estimates and planning scenarios for Phase 04R."""

import csv
from collections import Counter, defaultdict
from itertools import combinations
from math import ceil
from pathlib import Path

import numpy as np
from matplotlib.figure import Figure
from scipy.stats import norm


REPS = 5000
ARMS = ('B', 'S', 'L', 'Bp')
TRANSITIONS = ('00', '01', '10', '11')


def _score(x):
    if x in (None, ''):
        return None
    if x not in (0, 1, '0', '1'):
        raise ValueError('expected binary score or missing value')
    return int(x)


def paired(b, s):
    """Complete-pair statistics and sharp bounds over all planned pairs."""
    counts = Counter()
    lower = upper = planned = 0
    for x, y in zip(b, s, strict=True):
        x, y = _score(x), _score(y)
        planned += 1
        lower += (y or 0) - (1 if x is None else x)
        upper += (1 if y is None else y) - (x or 0)
        if x is not None and y is not None:
            counts[f'{x}{y}'] += 1
    a, gain, loss, both = (counts[t] for t in TRANSITIONS)
    n = sum(counts.values())
    result = {'n'+t: counts[t] for t in TRANSITIONS}
    result.update(planned=planned, n=n, missing=planned-n,
                  missing_rate=(planned-n)/planned if planned else None,
                  lower=lower/planned if planned else None,
                  upper=upper/planned if planned else None,
                  status='ok' if n else 'unavailable')
    for name, num, den in [('p', loss+both, n), ('R', gain, n), ('D', loss, n),
                           ('h', gain-loss, n), ('non_tie', gain+loss, n),
                           ('r', gain, a+gain), ('d', loss, loss+both)]:
        result[name] = num/den if den else None
        reason = {'r': 'no complete B=0', 'd': 'no complete B=1'}
        result[name+'_reason'] = None if den else reason.get(name, 'no complete pairs')
        if name != 'h':
            result[name+'_zero_upper95'] = 1-.05**(1/den) if den and not num else None
    h, p = result['h'], result['p']
    result['variance'] = result['non_tie']-h*h if n else None
    if n:
        errors = [abs(h-(result['R']-result['D']))]
        if 0 < p < 1:
            errors.append(abs(h-((1-p)*result['r']-p*result['d'])))
        if max(errors) > 1e-12:
            raise ArithmeticError('inconsistent paired effect')
    return result


def _groups(rows, *keys):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in keys)].append(row)
    return groups


def _prepare(pairs):
    rows = []
    for pair in pairs:
        row = dict(pair)
        for arm in ARMS:
            row[arm] = _score(row.get(arm))
        for flag in ('private', 'matched'):
            row[flag] = row.get(flag) in (True, 'True', 'true', '1')
        row.setdefault('domain', row['generator'][0])
        rows.append(row)
    if len(_groups(rows, 'run_id')) > 1:
        raise ValueError('mixed runs')
    key = ('run_id', 'model_version', 'task_id', 'seed')
    if len(_groups(rows, *key, 'skill_id')) != len(rows):
        raise ValueError('duplicate pair')
    for block in _groups(rows, *key).values():
        if len(_groups(block, 'block_id')) != 1:
            raise ValueError('split shared block')
    for block in _groups(rows, 'block_id').values():
        fields = (*key, 'B', 'Bp', 'B_status', 'Bp_status', 'private')
        if len({tuple(r.get(k) for k in fields) for r in block}) != 1:
            raise ValueError('inconsistent shared control')
        if sum(r['matched'] for r in block) > 1:
            raise ValueError('multiple matches for load arm')
    for task in _groups(rows, 'task_id').values():
        if len(_groups(task, 'generator', 'difficulty')) != 1:
            raise ValueError('inconsistent task stratum')
    return sorted(rows, key=lambda r: tuple(str(r[k]) for k in (*key, 'skill_id')))


def _weights(rows, seed):
    """One multinomial multiplicity vector per task, reused in every contrast."""
    rng = np.random.default_rng(seed)
    weights = {}
    for group in _groups(rows, 'generator', 'difficulty').values():
        tasks = sorted({r['task_id'] for r in group})
        n = len(tasks)
        draws = rng.multinomial(n, np.full(n, 1/n), size=REPS)
        weights.update(zip(tasks, draws.T.astype(np.int32, order='C')))
    return weights


def _ratio(num, den):
    return np.divide(num, den, out=np.full(REPS, np.nan), where=den > 0)


def _interval(row, name, draws):
    valid = draws[np.isfinite(draws)]
    lo = hi = None
    status = 'unavailable'
    if valid.size:
        status = 'degenerate'
        if np.ptp(valid) > 1e-12:
            lo, hi = map(float, np.quantile(valid, [.025, .975]))
            status = 'ok'
    row.update({name+'_lo': lo, name+'_hi': hi, name+'_reps': len(valid),
                name+'_ci_status': status})


def _contrast(rows, x, y, weights):
    stats = paired((r[x] for r in rows), (r[y] for r in rows))
    counts = np.zeros((4, REPS), dtype=np.int32)
    for r in rows:
        if r[x] is not None and r[y] is not None:
            counts[2*r[x]+r[y]] += weights[r['task_id']]
    a, gain, loss, both = counts
    n = a+gain+loss+both
    for name, num, den in [('h', gain-loss, n), ('non_tie', gain+loss, n),
                           ('p', loss+both, n), ('R', gain, n), ('D', loss, n),
                           ('r', gain, a+gain), ('d', loss, loss+both)]:
        _interval(stats, name, _ratio(num, den))
    return stats


def _controls(rows):
    return [block[0] for block in _groups(rows, 'block_id').values()]


def _effect(rows, weights):
    result = _contrast(rows, 'B', 'S', weights)
    controls = _controls(rows)
    repeats = [r for r in controls if r['Bp'] is not None or r.get('Bp_status')]
    matched = [r for r in rows if r['matched']]
    for arm, sample in [('B', controls), ('S', rows), ('Bp', repeats), ('L', matched)]:
        result[arm+'_planned'] = len(sample)
        result[arm+'_n'] = sum(r[arm] is not None for r in sample)
        for status in ('format', 'unknown'):
            result[arm+'_'+status] = sum(r.get(arm+'_status') == status for r in sample)
    result['private_n'] = sum(r['private'] for r in rows)
    result['triggered_n'] = sum(r.get('triggered') in (True, 'True', 'true', '1') for r in rows)
    result['trigger_known'] = sum(r.get('triggered') not in (None, '') for r in rows)
    for sample, x, y in [(repeats, 'B', 'Bp'), (matched, 'L', 'S'), (matched, 'B', 'L')]:
        contrast = _contrast(sample, x, y, weights)
        prefix = f'{y}_{x}'
        result[prefix] = contrast['h']
        for k in ('n', 'h_lo', 'h_hi', 'h_reps', 'h_ci_status', 'non_tie',
                  'non_tie_zero_upper95', 'n00', 'n01', 'n10', 'n11'):
            result[prefix+'_'+k] = contrast[k]
    return result


def _scopes(rows):
    yield {'scope': 'overall'}, rows
    for scope, keys in [('model_skill', ('model_version', 'skill_id')),
                        ('skill', ('skill_id',)), ('generator', ('generator',)),
                        ('difficulty', ('difficulty',)), ('domain', ('domain',)),
                        ('category', ('category',)), ('environment', ('private',)),
                        ('skill_environment', ('skill_id', 'private'))]:
        for values, group in _groups(rows, *keys).items():
            yield dict(zip(keys, values), scope=scope), group
    for g in sorted({r['generator'] for r in rows}):
        yield dict(scope='leave_one_out', omitted=g), [r for r in rows if r['generator'] != g]


def _mean(sample, weights):
    num, den = np.zeros((2, REPS))
    for task, value in sample:
        w = weights[task]
        num += value*w
        den += w
    return (sum(v for _, v in sample)/len(sample) if sample else None), _ratio(num, den)


def _range(rows, weights):
    controls = _controls(rows)
    table = []
    qualified = defaultdict(list)
    for scope, keys in [('generator', ('model_version', 'generator')),
                        ('difficulty', ('model_version', 'difficulty'))]:
        for values, group in _groups(controls, *keys).items():
            sample = [(r['task_id'], r['B']) for r in group if r['B'] is not None]
            p, draws = _mean(sample, weights)
            row = dict(zip(keys, values), scope=scope, planned=len(group), n=len(sample), p=p)
            _interval(row, 'p', draws)
            table.append(row)
            if scope == 'generator' and p is not None and .15 <= p <= .85:
                qualified[values[0]].append(values[1])

    models = sorted({r['model_version'] for r in controls})
    generators = sorted({r['generator'] for r in controls})
    observed = {(r['model_version'], r['task_id']): r['B'] for r in controls}
    gaps = []
    for m, other in combinations(models, 2):
        points, draws = [], []
        n = 0
        for group in _groups(controls, 'generator').values():
            common = []
            for task in sorted({r['task_id'] for r in group}):
                a, b = observed.get((m, task)), observed.get((other, task))
                if a is not None and b is not None:
                    common.append((task, a-b))
            n += len(common)
            point, boot = _mean(common, weights)
            if point is not None:
                points.append(abs(point))
            draws.append(abs(boot))
        gap = sum(points)/len(points) if len(points) == len(generators) else None
        row = dict(scope='gap', model_version=m, other_model=other, n=n, gap=gap)
        _interval(row, 'gap', np.mean(draws, axis=0))
        table.append(row)
        if gap is not None:
            gaps.append(gap)
    maximum = max(gaps, default=None)
    ok = (len(models) == 3 and len(generators) == 6 and maximum is not None
          and maximum >= .1-1e-12 and all(len(qualified[m]) >= 3 and
          {g[0] for g in qualified[m]} == {'P', 'A'} for m in models))
    return table, dict(max_gap=maximum, qualified={m: qualified[m] for m in models}), ok


def _shared(rows):
    deltas = []
    for block in _groups(rows, 'block_id').values():
        if len(block) == 2 and all(r['S'] is not None and r['B'] is not None for r in block):
            deltas.append([r['S']-r['B'] for r in block])
    if len(deltas) < 2 or not np.all(np.ptp(deltas, axis=0)):
        return None
    return float(np.clip(np.corrcoef(np.array(deltas).T)[0, 1], -1, 1))


def _power(total, rho, seed):
    """Gaussian planning approximation; every cell has the scenario's true h.

    Simulate 18 independent two-skill blocks of estimation errors, correlated
    within block. Reuse standard errors across scenarios to reduce MC noise.
    n80 is the first tested balanced grid size, not a continuous optimum.
    """
    rng = np.random.default_rng(seed)
    corr = rho if rho is not None else .5
    errors = rng.standard_normal((REPS, 18, 2))
    errors[:, :, 1] = corr*errors[:, :, 0] + np.sqrt(1-corr**2)*errors[:, :, 1]
    errors = errors.reshape(REPS, 36)
    critical = norm.isf(.05/(2*36))
    scenarios = {q: 'hypothetical' for q in (.1, .3, .6)}
    for field in ('non_tie_lo', 'non_tie_hi', 'non_tie_zero_upper95', 'non_tie'):
        if total.get(field) is not None:
            scenarios[total[field]] = field
    for q, source in scenarios.items():
        for i in range(-4, 5):
            h = i/20
            if q < abs(h):
                continue
            variance = q-h*h
            curve = []
            for n in (20, 40, 80, 120, 160, 240, 320, 480, 640, 960, 1280,
                      1920, 2560, 3840, 5120, 7680, 10240):
                se = np.sqrt(variance/n)
                distance = np.abs(h + errors*se)-critical*se
                positives = (distance > 0).sum(axis=1)
                low, high = np.quantile(positives, [.025, .975])
                requests = 18*(4*n+ceil(n/5))
                row = dict(h=h, non_tie=q, rate_basis=source, variance=variance,
                           rho_shared=corr, rho_basis='pooled' if rho is not None else 'hypothetical',
                           n=n, models=3, skills=12, instances=6*n, requests=requests,
                           method='Gaussian Bonferroni 95% / 36', reps=REPS,
                           power_zero=positives.mean()/36, power_margin=(distance > .1).mean(),
                           positives_lo=low, positives_hi=high,
                           cost_basis='hypothetical tokens/request 500/1500/3000; USD/M 1/5/10')
                for label, tokens, price in [('low', 500, 1), ('mid', 1500, 5), ('high', 3000, 10)]:
                    row['tokens_'+label] = requests*tokens
                    row['cost_'+label] = requests*tokens*price/1e6
                curve.append(row)
            for target, threshold in [('zero', 0), ('margin', .1)]:
                minimum = next((r['n'] for r in curve if abs(h) > threshold
                                and r['power_'+target] >= .8), None)
                for r in curve:
                    r['n80_'+target] = minimum
            yield from curve


def _plots(out, mode, effects, ranges, power):
    fig = Figure(figsize=(8, 5), tight_layout=True)
    ax = fig.subplots()
    for h in (.1, .15, .2):
        curve = [r for r in power if r['non_tie'] == .3 and r['h'] == h]
        for target, style in [('zero', '-'), ('margin', '--')]:
            ax.semilogx([r['cost_mid'] for r in curve], [r['power_'+target] for r in curve],
                        style, label=f'h={h}, {target}')
    ax.axhline(.8, color='gray', lw=.8)
    ax.set(title=f'{mode}: simulated power (non-tie = 0.30)',
           xlabel='Hypothetical cost (USD, mid)', ylabel='Per-cell power')
    ax.legend()
    fig.savefig(out/'power.png')

    difficulty = [r for r in ranges if r.get('scope') == 'difficulty'
                  and r['analysis'] == 'primary' and r['n']]
    if difficulty:
        fig = Figure(tight_layout=True)
        ax = fig.subplots()
        for (m,), group in _groups(difficulty, 'model_version').items():
            group.sort(key=lambda r: r['difficulty'])
            ax.plot([r['difficulty'] for r in group], [r['p'] for r in group], 'o-', label=m)
        ax.set(title=f'{mode}: shared baseline', xlabel='Difficulty', ylabel='Success', ylim=(-.05, 1.05))
        ax.legend()
        fig.savefig(out/'range.png')

    cells = [r for r in effects if r.get('scope') == 'model_skill' and r['analysis'] == 'primary']
    if not any(r['n'] for r in cells):
        return
    models = sorted({r['model_version'] for r in cells})
    skills = sorted({r['skill_id'] for r in cells})
    matrix = np.full((len(models), len(skills)), np.nan)
    for r in cells:
        matrix[models.index(r['model_version']), skills.index(r['skill_id'])] = r['h']
    fig = Figure(figsize=(10, 4), tight_layout=True)
    ax = fig.subplots()
    image = ax.imshow(matrix, cmap='RdBu', vmin=-1, vmax=1, aspect='auto')
    ax.set_xticks(range(len(skills)), skills, rotation=45)
    ax.set_yticks(range(len(models)), models)
    ax.set_title(f'{mode}: complete-pair utility h')
    fig.colorbar(image, ax=ax)
    fig.savefig(out/'heatmap.png')

    fig = Figure(figsize=(10, 5), tight_layout=True)
    ax = fig.subplots()
    pooled = [r for r in effects if r.get('scope') == 'skill' and r['analysis'] == 'primary' and r['n']]
    x = np.arange(len(pooled))
    ax.bar(x, [r['R'] for r in pooled], label='R')
    ax.bar(x, [-r['D'] for r in pooled], label='-D')
    ax.scatter(x, [r['h'] for r in pooled], color='black', label='h', zorder=3)
    for j, r in enumerate(pooled):
        if r['h_lo'] is not None:
            ax.vlines(j, r['h_lo'], r['h_hi'], color='black')
    ax.set_xticks(x, [r['skill_id'] for r in pooled], rotation=45)
    ax.set_title(f'{mode}: pooled effects (95% bootstrap where nondegenerate)')
    ax.legend()
    fig.savefig(out/'effects.png')


def _write(path, rows, mode, seed):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=['mode', 'seed', *fields])
        writer.writeheader()
        for row in rows:
            writer.writerow(dict(row, mode=mode, seed=seed))


def report(pairs, out, seed, mode):
    """Recompute from planned arm scores, never cached deltas or missing flags."""
    rows = _prepare(pairs)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    weights = _weights(rows, seed)
    effects, ranges = [], []
    observed, ok = dict(max_gap=None, qualified={}), False
    if rows:
        sensitive = [dict(r, **{a: None for a in ARMS if r.get(a+'_status') == 'format'})
                     for r in rows]
        for analysis, sample in [('primary', rows), ('format_missing', sensitive)]:
            for labels, group in _scopes(sample):
                effects.append(dict(_effect(group, weights), analysis=analysis, **labels))
            table, summary, passed = _range(sample, weights)
            ranges.extend(dict(r, analysis=analysis) for r in table)
            if analysis == 'primary':
                observed, ok = summary, passed
    else:
        effects.append(dict(status='unavailable'))
        ranges.append(dict(status='unavailable'))
    rho = _shared(rows)
    power = list(_power(effects[0], rho, seed))
    for name, table in [('effects', effects), ('range', ranges), ('power', power)]:
        _write(out/(name+'.csv'), table, mode, seed)
    _plots(out, mode, effects, ranges, power)
    return dict(range_ok=ok, range_observed=observed, overall=effects[0], rho_shared=rho,
                mode=mode, seed=seed, bootstrap_reps=REPS)