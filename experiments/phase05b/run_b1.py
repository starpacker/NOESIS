"""B1 confirmatory: pre-locked forgetting-benefit curve and independent check."""
import json
import math
import random
from pathlib import Path

from . import core, shards, world
from .provider import load

DESIGN = load(Path(__file__).parent / 'design.json')
FILES = ['experiments/phase05b/world.py', 'experiments/phase05b/core.py',
         'experiments/phase05b/provider.py', 'experiments/phase05b/shards.py',
         'experiments/phase05b/design.json', 'experiments/phase05b/run_b1.py']


def predictor_features(k, task, chosen):
    req = task['required']
    nr = len(req)
    present = sum(1 for u in req if u in chosen)
    allreq = int(present == nr)
    family_units = sum(1 for u in chosen if u in 'ABCD')
    wrong_mod = sum(1 for u in chosen if u in ('E', 'F') and u not in req)
    right_mod = sum(1 for u in chosen if u in ('E', 'F') and u in req)
    other = sum(1 for u in chosen if u in ('G', 'H'))
    return [1.0, float(k), float(allreq), float(nr - present),
            float(family_units - 1), float(wrong_mod), float(right_mod),
            float(other)]


def predict_task_probs(coef, library, tasks, k_grid):
    out = {}
    for k in k_grid:
        ps = []
        for t in tasks:
            chosen = world.ranked_units(t, library)[:k]
            z = sum(w * x for w, x in zip(coef, predictor_features(k, t, chosen)))
            ps.append(1.0 / (1.0 + math.exp(-z)))
        out[k] = ps
    return out


def predict_curve(coef, library, tasks, k_grid, reps=5000, seed=0, tol=0.02):
    probs = predict_task_probs(coef, library, tasks, k_grid)
    cells = sorted({(t['family'], t['modifier']) for t in tasks})
    by_cell = {c: [t for t in tasks if (t['family'], t['modifier']) == c]
               for c in cells}
    rng = random.Random(seed)
    boots = {k: [] for k in k_grid}
    for _ in range(reps):
        sample_tasks = []
        for _c in cells:
            c = cells[rng.randrange(len(cells))]
            sample_tasks.extend(by_cell[c])
        idx = {t['id']: i for i, t in enumerate(tasks)}
        pick = [idx[t['id']] for t in sample_tasks]
        for k in k_grid:
            ps = probs[k]
            boots[k].append(sum(ps[i] for i in pick) / len(pick))
    out = []
    for k in k_grid:
        vals = sorted(boots[k])
        out.append(dict(k=k, pred=sum(probs[k]) / len(probs[k]),
                        lo=vals[int(0.025 * reps)], hi=vals[int(0.975 * reps)]))
    peak = max(out, key=lambda r: (r['pred'], -r['k']))
    return out, peak, tol


def naive_curve(curve):
    g0 = curve[0]['pred'] - curve[-1]['pred']
    gn = 0.0
    out = []
    for row in curve:
        k, N = row['k'], curve[-1]['k']
        g = g0 + (gn - g0) * k / N
        out.append(dict(k=k, naive=curve[-1]['pred'] + g))
    return out


def _mean(values):
    return sum(values) / len(values) if values else None


def analyse(result):
    """Compute gates and descriptive quantities from sealed measurement."""
    rows = result['rows']
    k_grid = result['k_grid']
    task_by_id = {t['id']: t for t in result['tasks']}
    pred = {r['k']: r for r in result['prediction']['curve']}
    naive = {r['k']: r['naive'] for r in result['prediction']['naive']}
    tasks = {t['id']: t for t in result['tasks']}
    sel_ids = set(result['selection_ids'])
    ver_ids = set(result['verification_ids'])
    # measured absolute and relative pass rates
    measured = {}
    for k in k_grid:
        rs = [r for r in rows if r['k'] == k]
        measured[k] = dict(all=_mean([r['score'] for r in rs]),
                           sel=_mean([r['score'] for r in rs if r['task'] in sel_ids]),
                           ver=_mean([r['score'] for r in rs if r['task'] in ver_ids]),
                           n=len(rs))
    base = measured[k_grid[-1]]['all']
    # errors on full confirmatory scan
    p_err, n_err, diffs = [], [], []
    cluster = {}
    for r in rows:
        t = task_by_id[r['task']]; k = r['k']
        g_obs = r['score'] - base
        g_pred = pred[k]['pred'] - pred[k_grid[-1]]['pred']
        g_naive = naive[k] - naive[k_grid[-1]]
        pe = abs(g_pred - g_obs); ne = abs(g_naive - g_obs)
        p_err.append(pe); n_err.append(ne); diffs.append(ne - pe)
        cluster.setdefault((t['family'], t['modifier']), []).append(ne - pe)
    keys = sorted(cluster)
    rng = random.Random(8501)
    bw = []
    for _ in range(5000):
        vals = []
        for _j in keys:
            vals.extend(cluster[keys[rng.randrange(len(keys))]])
        bw.append(sum(vals) / len(vals))
    bw.sort()
    mae = dict(pred=_mean(p_err), naive=_mean(n_err), improvement=_mean(diffs),
               improvement_lo=bw[int(0.025 * 5000)], improvement_hi=bw[int(0.975 * 5000)],
               reps=5000, clusters=len(keys))
    # selection peak, verification regret
    sel_meas = {k: measured[k]['sel'] for k in k_grid}
    ver_meas = {k: measured[k]['ver'] for k in k_grid}
    pred_peak = max(k_grid, key=lambda k: (pred[k]['pred'], -k))
    sel_peak = max(k_grid, key=lambda k: (sel_meas[k], -k))
    ver_peak = max(k_grid, key=lambda k: (ver_meas[k], -k))
    ver_rows = {k: {r['task']: r['score'] for r in rows if r['k'] == k and r['task'] in ver_ids}
                for k in k_grid}
    cells = sorted({(task_by_id[t]['family'], task_by_id[t]['modifier']) for t in ver_ids})
    task_cell = {t: (task_by_id[t]['family'], task_by_id[t]['modifier']) for t in ver_ids}
    by_c = {}
    for t in ver_ids:
        by_c.setdefault(task_cell[t], []).append(t)

    def fixed_gap(reference, candidate, reps=5000):
        point = ver_meas[reference] - ver_meas[candidate]
        diffs_by_cell = {c: [ver_rows[reference][tid] - ver_rows[candidate][tid] for tid in by_c[c]]
                         for c in cells}
        rng2 = random.Random(8501)
        bs = []
        for _ in range(reps):
            vals = []
            for _j in cells:
                c = cells[rng2.randrange(len(cells))]
                vals.extend(diffs_by_cell[c])
            bs.append(sum(vals) / len(vals))
        bs.sort()
        return dict(point=point, low=bs[int(0.025 * reps)], high=bs[int(0.975 * reps)],
                    denom=len(ver_ids), reps=reps, clusters=len(cells))

    regret = dict(pred_peak=pred_peak, sel_peak=sel_peak, ver_peak=ver_peak,
                  pred_peak_vs_ver_peak=fixed_gap(ver_peak, pred_peak),
                  sel_peak_vs_ver_peak=fixed_gap(ver_peak, sel_peak),
                  pred_peak_vs_sel_peak=fixed_gap(sel_peak, pred_peak))
    # flat region
    tol = result.get('flat_tolerance', 0.02)
    pred_near = [k for k in k_grid if pred[pred_peak]['pred'] - pred[k]['pred'] <= tol]
    ver_near = [k for k in k_grid if ver_meas[ver_peak] - ver_meas[k] <= tol]
    pred_f = {1 - k / k_grid[-1] for k in pred_near}
    ver_f = {1 - k / k_grid[-1] for k in ver_near}
    flat = dict(tol=tol, pred_near=pred_near, ver_near=ver_near,
                pred_f=sorted(pred_f, reverse=True), ver_f=sorted(ver_f, reverse=True),
                set_distance_f=min((abs(a - b) for a in pred_f for b in ver_f),
                                   default=None),
                symmetric_difference=sorted(pred_f ^ ver_f),
                jaccard=(len(pred_f & ver_f) / len(pred_f | ver_f)) if (pred_f | ver_f) else None)
    # inverted-U support: peak vs endpoints paired on verification
    def paired_vs(k_a, k_b):
        pairs = [(ver_rows[k_a][t], ver_rows[k_b][t]) for t in sorted(ver_ids)]
        d = [a - b for a, b in pairs]
        cl = {}
        for t, (a, b) in zip(sorted(ver_ids), pairs):
            cl.setdefault(task_cell[t], []).append(a - b)
        bs = []
        for _ in range(5000):
            vals = []
            for _j in cells:
                c = cells[rng.randrange(len(cells))]
                vals.extend(cl[c])
            bs.append(sum(vals) / len(vals))
        bs.sort()
        return dict(mean=_mean(d), lo=bs[int(0.025 * 5000)], hi=bs[int(0.975 * 5000)],
                    denom=len(d))
    inv = dict(peak_vs_k0=paired_vs(ver_peak, k_grid[0]),
               peak_vs_kN=paired_vs(ver_peak, k_grid[-1]))
    # boundaries
    boundaries = dict(pred_peak_interior=pred_peak not in (k_grid[0], k_grid[-1]),
                      empirical_peak_interior=ver_peak not in (k_grid[0], k_grid[-1]))
    gates = dict(
        mae_lb_gt_0=mae['improvement_lo'] > 0,
        regret_ub_le_0_02=regret['pred_peak_vs_ver_peak']['high'] <= 0.02,
        interior_peak_both_ends=all(inv[x]['lo'] > 0 for x in inv))
    return dict(mae=mae, regret=regret, flat=flat, inverted_u=inv,
                boundaries=boundaries, measured={str(k): v for k, v in measured.items()},
                gates=gates)


def build_tasks(seed, per_cell, sel_per_cell=2):
    tasks = world.pool(seed, per_cell=per_cell)
    sel, ver = [], []
    for cell in sorted({(t['family'], t['modifier']) for t in tasks}):
        rs = [t for t in tasks if (t['family'], t['modifier']) == cell]
        sel.extend(rs[:sel_per_cell]); ver.extend(rs[sel_per_cell:])
    return tasks, sel, ver


def run(seed=None, per_cell=None, n_shards=12, dry=False):
    cfg = DESIGN['b1']
    seed = cfg['seed'] if seed is None else seed
    per_cell = cfg['per_cell'] if per_cell is None else per_cell
    k_grid = cfg['k_grid']; library = cfg['library']; coef = cfg['predictor']['coef']
    cfg_api = dict(model=DESIGN['model']['model'], served=DESIGN['model']['served'],
                   max_requests=1000, max_tokens=1200000)
    folder = Path('results/phase05b/live/b1') / f'seed{seed}'
    tasks, sel, ver = build_tasks(seed, per_cell, cfg.get('selection_per_cell', 2))
    pred, peak, tol = predict_curve(coef, library, tasks, k_grid, seed=seed, tol=cfg.get('flat_tolerance', 0.02))
    jobs, meta = [], []
    for k in k_grid:
        for t in tasks:
            p, chosen = world.policy_prompt(t, library, k)
            jobs.append((f'k{k}:{t["id"]}', p))
            meta.append(dict(k=k, task=t['id'], chosen=chosen))
    if dry:
        return dict(jobs=len(jobs), pred=pred, peak=peak['k'],
                    sel=[t['id'] for t in sel], ver=[t['id'] for t in ver])
    pool = shards.Pool(folder, cfg_api, seed, f'b1-{seed}', FILES, n=n_shards)
    pool.seal('prediction', dict(seed=seed, per_cell=per_cell, curve=pred,
                                 naive=naive_curve(pred), peak=peak['k'],
                                 k_grid=k_grid, library=library, predictor=cfg['predictor'],
                                 tie_rule=cfg['tie_rule'], flat_tolerance=tol))
    answers = pool.run(jobs)
    rows = []
    for m, ans in zip(meta, answers):
        t = next(t for t in tasks if t['id'] == m['task'])
        rows.append(dict(k=m['k'], task=m['task'], chosen=m['chosen'],
                         answer_digest=__import__('hashlib').sha256((ans or '').encode()).hexdigest(),
                         score=world.score(t, ans)))
    result = dict(seed=seed, per_cell=per_cell, rows=rows, costs=pool.costs(),
                  pred=pred, prediction=json.loads((pool.shards[0].path / 'prediction.json').read_text()),
                  tasks=[dict(id=t['id'], family=t['family'], modifier=t['modifier']) for t in tasks],
                  selection_ids=[t['id'] for t in sel], verification_ids=[t['id'] for t in ver],
                  k_grid=k_grid, flat_tolerance=tol)
    result['analysis'] = analyse(result)
    pool.seal('results', result)
    core.write_json(folder / 'analysis.json', result['analysis'])
    return result


if __name__ == '__main__':
    import sys
    out = run(dry='--dry' in sys.argv)
    print(json.dumps({k: v for k, v in out.items() if k not in ('rows', 'analysis')}, indent=2)[:4000])
    if 'analysis' in out:
        print(json.dumps(out['analysis'], indent=2)[:4000])
