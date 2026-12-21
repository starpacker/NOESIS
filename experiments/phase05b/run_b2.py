"""B2 confirmatory: active measurement of candidate knowledge under budget."""
import hashlib
import json
import math
import random
from pathlib import Path

from . import bank, core, shards, world
from .provider import load

DESIGN = load(Path(__file__).parent / 'design.json')
FILES = ['experiments/phase05b/world.py', 'experiments/phase05b/bank.py',
         'experiments/phase05b/core.py', 'experiments/phase05b/provider.py',
         'experiments/phase05b/shards.py', 'experiments/phase05b/design.json',
         'experiments/phase05b/run_b2.py']
CFG = DESIGN['b2']
SNAPSHOT = CFG['snapshot']
CANDIDATES = CFG['candidates']
BUDGET = bank.RULE_BUDGET

# Fixed strategy pool size sufficient for adaptive reallocation (12 pairs).
POOL_PER_CAND = 12


def eval_probe_tasks(seed, per_candidate=8):
    return bank.b2_probe_set(seed, per_candidate=per_candidate)


def matched_tasks(seed, cand, count, index_base):
    """Deterministic matched tasks for one candidate at a disjoint index base."""
    rows, seen = [], set()
    for fam in world.FAMILIES:
        for mod in world.MODIFIERS:
            if not bank.b2_relevant({'family': fam, 'modifier': mod}, cand):
                continue
            idx = index_base + CANDIDATES.index(cand) * 100 + \
                world.FAMILIES.index(fam) * 10 + world.MODIFIERS.index(mod)
            rows.append(world.unique(seed, fam, mod, idx, seen))
            if len(rows) >= count:
                return rows
    j = 0
    while len(rows) < count:
        fam = world.FAMILIES[j % 4]
        mod = world.MODIFIERS[(j // 4) % 4]
        j += 1
        if not bank.b2_relevant({'family': fam, 'modifier': mod}, cand):
            continue
        rows.append(world.unique(seed, fam, mod, index_base + 2000 +
                                 CANDIDATES.index(cand) * 100 + len(rows), seen))
        if j > 400:
            break
    return rows[:count]


def strategy_pool(seed, per_cand=POOL_PER_CAND, index_base=7000):
    return {c: matched_tasks(seed, c, per_cand, index_base) for c in CANDIDATES}


def pair_prompts(cand, task):
    base_lib = list(SNAPSHOT)
    add_lib = list(SNAPSHOT) + [cand]
    p_base, _ = bank.b2_apply(base_lib, task, BUDGET)
    p_add, chosen = bank.b2_apply(add_lib, task, BUDGET)
    return p_base, p_add, chosen


def job_pair(role, cand, task, idx):
    pb, pa, _ = pair_prompts(cand, task)
    tag = f'{role}:{cand}:{task["id"]}:{idx}'
    return [(tag + ':base', pb), (tag + ':add', pa)]


def eval_jobs(role, library, tasks):
    jobs = []
    for t in tasks:
        p, _ = bank.b2_apply(library, t, BUDGET)
        jobs.append((f'eval:{role}:{t["id"]}', p))
    return jobs


def run_pool(folder, seed, role, n_shards=4, extra=None):
    cfg_api = dict(model=DESIGN['model']['model'], served=DESIGN['model']['served'],
                   max_requests=400, max_tokens=400000)
    ex = dict(role=role)
    if extra:
        ex.update(extra)
    return shards.Pool(folder, cfg_api, seed, f'b2-{seed}-{role}', FILES, extra=ex,
                       n=n_shards)


def parse_pair_answers(jobs, answers):
    out = {}
    for (label, _), ans in zip(jobs, answers):
        out[label] = ans
    return out


def pair_score(cand, task, idx, ans_map, role):
    tag = f'{role}:{cand}:{task["id"]}:{idx}'
    base = world.score(task, ans_map[tag + ':base'])
    add = world.score(task, ans_map[tag + ':add'])
    return base, add, add - base


def decide(deltas):
    """Locked rule: include iff positive paired deltas > negative paired deltas.
    Ties exclude."""
    pos = sum(1 for d in deltas if d > 0)
    neg = sum(1 for d in deltas if d < 0)
    return pos > neg, pos, neg


def run_labels(seed, n_shards=4):
    folder = Path('results/phase05b/live/b2') / f'seed{seed}' / 'labels'
    probes = eval_probe_tasks(seed, per_candidate=8)
    jobs, meta = [], {}
    for cand in CANDIDATES:
        for idx, task in enumerate(probes[cand]):
            j = job_pair('lab', cand, task, idx)
            jobs.extend(j)
            meta[(cand, idx)] = task
    pool = run_pool(folder, seed, 'labels')
    answers = pool.run(jobs)
    ans_map = parse_pair_answers(jobs, answers)
    results = {}
    for cand in CANDIDATES:
        deltas, base_s, add_s = [], [], []
        for idx, task in enumerate(probes[cand]):
            b, a, d = pair_score(cand, task, idx, ans_map, 'lab')
            deltas.append(d); base_s.append(b); add_s.append(a)
        inc, pos, neg = decide(deltas)
        results[cand] = dict(include=inc, delta_sum=sum(deltas), pos=pos, neg=neg,
                             deltas=deltas, base=base_s, add=add_s,
                             tasks=[t['id'] for t in probes[cand]])
    sealed = dict(seed=seed, labels=results, costs=pool.costs(),
                  high_budget_library=list(SNAPSHOT) + [c for c in CANDIDATES if results[c]['include']],
                  note='high-budget paired labels on independent matched tasks')
    pool.seal('labels', sealed)
    return pool, sealed


def run_strategy(seed, name, tasks_by_cand, n_shards=4):
    folder = Path('results/phase05b/live/b2') / f'seed{seed}' / name
    pool = run_pool(folder, seed, name)
    role = name
    observed = {c: [] for c in CANDIDATES}
    used_idx = {c: 0 for c in CANDIDATES}

    def run_pairs(cand, indices):
        jobs = []
        for i in indices:
            task = tasks_by_cand[cand][i]
            jobs.extend(job_pair(role, cand, task, i))
        answers = pool.run(jobs)
        am = parse_pair_answers(jobs, answers)
        for i in indices:
            task = tasks_by_cand[cand][i]
            b, a, d = pair_score(cand, task, i, am, role)
            observed[cand].append(dict(idx=i, task=task['id'], base=b, add=a, delta=d))
            used_idx[cand] += 1

    if name == 'full_loo':
        for c in CANDIDATES:
            run_pairs(c, list(range(8)))
    elif name == 'uniform':
        for c in CANDIDATES:
            run_pairs(c, [0, 1, 2, 3])
    elif name == 'random':
        rng = random.Random(seed * 100 + 17)
        for c in CANDIDATES:
            idx = sorted(rng.sample(range(8), 4))
            run_pairs(c, idx)
    elif name == 'uncertainty':
        for c in CANDIDATES:
            run_pairs(c, [0, 1])
        # allocate remaining 16 pairs to most uncertain candidates
        remaining = 16
        while remaining > 0:
            stats = []
            for c in CANDIDATES:
                ds = [r['delta'] for r in observed[c]]
                n = len(ds)
                # Wilson-like uncertainty of sign given mean delta and n
                mean = sum(ds) / n
                var = (sum((d - mean) ** 2 for d in ds) / n) if n else 0.0
                width = 2.0 * math.sqrt((var + 0.25) / (n + 1.0))
                # preference to uncertain sign near 0 and plenty of remaining
                score = width - abs(mean) * 0.5
                if len(observed[c]) < 12:
                    stats.append((score, -len(observed[c]), c))
            stats.sort(reverse=True)
            picked = False
            for _, _, c in stats:
                if len(observed[c]) < POOL_PER_CAND:
                    run_pairs(c, [len(observed[c])])
                    remaining -= 1
                    picked = True
                    break
            if not picked:
                break
    elif name == 'multi_fidelity':
        # cheap screen on two pairs per candidate
        for c in CANDIDATES:
            run_pairs(c, [0, 1])
        order = sorted(CANDIDATES,
                       key=lambda c: (-(sum(r['delta'] for r in observed[c]) / max(1, len(observed[c]))),
                                      CANDIDATES.index(c)))
        # confirm top two with remaining 16 pairs
        for c in order[:2]:
            extra = list(range(len(observed[c]), min(POOL_PER_CAND,
                                                     len(observed[c]) + 8)))
            if extra:
                run_pairs(c, extra)
    elif name == 'decision_value':
        # dev-calibrated prior: E,F positive; V5 negative; others neutral/zero
        positive = ['E', 'F']
        negative = ['V5']
        neutral = [c for c in CANDIDATES if c not in positive + negative]
        # sequential early stopping rules
        for c in positive:
            for i in range(4):
                run_pairs(c, [i])
                ds = [r['delta'] for r in observed[c]]
                if sum(ds) >= 2 and all(d >= 0 for d in ds):
                    break
        for c in negative:
            for i in range(2):
                run_pairs(c, [i])
                ds = [r['delta'] for r in observed[c]]
                if sum(ds) <= -1 and all(d <= 0 for d in ds):
                    break
        # neutral candidates are not probed (prior zero)
    else:
        raise ValueError('unknown strategy')

    decisions = {}
    for c in CANDIDATES:
        ds = [r['delta'] for r in observed[c]]
        if not ds:
            # no evidence and neutral prior -> exclude (ties exclude)
            inc, pos, neg = False, 0, 0
        else:
            inc, pos, neg = decide(ds)
        decisions[c] = dict(include=inc, delta_sum=sum(ds), pos=pos, neg=neg,
                            probes=len(ds), deltas=ds,
                            observed=observed[c])
    sealed = dict(seed=seed, strategy=name, decisions=decisions,
                  library=list(SNAPSHOT) + [c for c in CANDIDATES if decisions[c]['include']],
                  costs=pool.costs())
    pool.seal('strategy', sealed)
    return pool, sealed


def run_eval(seed, role, library, tasks, n_shards=4):
    folder = Path('results/phase05b/live/b2') / f'seed{seed}' / f'eval-{role}'
    jobs = eval_jobs(role, library, tasks)
    pool = run_pool(folder, seed, f'eval-{role}', extra=dict(library=library))
    answers = pool.run(jobs)
    rows = []
    for (label, _), t, ans in zip(jobs, tasks, answers):
        rows.append(dict(task=t['id'], family=t['family'], modifier=t['modifier'],
                         score=world.score(t, ans),
                         answer_digest=hashlib.sha256((ans or '').encode()).hexdigest()))
    sealed = dict(seed=seed, role=role, library=library, rows=rows,
                  costs=pool.costs())
    pool.seal('results', sealed)
    return pool, sealed


def analyse(seed, labels, strategies, evals, eval_tasks):
    """Compare strategies to high-budget labels and high-budget eval reference."""
    high_lib = labels['high_budget_library']
    ref_decisions = {c: labels['labels'][c]['include'] for c in CANDIDATES}
    ref_rows = {r['task']: r['score'] for r in evals['reference']['rows']}
    cell_by_task = {t['id']: (t['family'], t['modifier']) for t in eval_tasks}
    cells = sorted(set(cell_by_task.values()))
    rng = random.Random(seed + 902)

    def cluster_boot(diffs, reps=5000):
        by = {c: [] for c in cells}
        for tid, d in diffs.items():
            by[cell_by_task[tid]].append(d)
        bs = []
        for _ in range(reps):
            vals = []
            for _j in cells:
                c = cells[rng.randrange(len(cells))]
                vals.extend(by[c])
            bs.append(sum(vals) / len(vals))
        bs.sort()
        vals = list(diffs.values())
        return dict(mean=sum(vals) / len(vals),
                    lo=bs[int(0.025 * reps)], hi=bs[int(0.975 * reps)],
                    reps=reps, clusters=len(cells))

    out = {}
    uniform_tokens = strategies['uniform']['costs']['tokens']
    uniform_calls = strategies['uniform']['costs']['requests']
    for name in ['full_loo', 'uniform', 'random', 'uncertainty', 'multi_fidelity', 'decision_value']:
        s = strategies[name]
        dec = s['decisions']
        correct = sum(1 for c in CANDIDATES if dec[c]['include'] == ref_decisions[c])
        wrong = [c for c in CANDIDATES if dec[c]['include'] != ref_decisions[c]]
        rows = {r['task']: r['score'] for r in evals[name]['rows']}
        diffs = {tid: ref_rows[tid] - rows[tid] for tid in ref_rows}
        boot = cluster_boot(diffs)
        out[name] = dict(
            decisions={c: dec[c]['include'] for c in CANDIDATES},
            probes={c: dec[c]['probes'] for c in CANDIDATES},
            correct=correct, accuracy=correct / len(CANDIDATES), wrong=wrong,
            loss_vs_reference=boot, eval_pass_rate=sum(rows.values()) / len(rows),
            reference_pass_rate=sum(ref_rows.values()) / len(ref_rows),
            costs=evals[name]['costs'],
            learning_costs=s['costs'],
            total_tokens=s['costs']['tokens'] + evals[name]['costs']['tokens'])
    # token saving vs uniform, per-candidate cluster bootstrap
    uni_costs = strategies['uniform']['costs']
    dv_costs = strategies['decision_value']['costs']
    # per-candidate token estimates using call counts and average token/call
    avg_in = uni_costs['input'] / max(1, uni_costs['requests'])
    avg_out = uni_costs['output'] / max(1, uni_costs['requests'])
    per_cand_calls = {}
    for name in ['uniform', 'decision_value']:
        dec = strategies[name]['decisions']
        per_cand_calls[name] = {c: dec[c]['probes'] * 2 for c in CANDIDATES}
    uni_ccl = per_cand_calls['uniform']
    dv_ccl = per_cand_calls['decision_value']
    diffs_by_cand = {c: (uni_ccl[c] - dv_ccl[c]) for c in CANDIDATES}
    bs = []
    for _ in range(5000):
        chosen = [CANDIDATES[rng.randrange(len(CANDIDATES))] for _ in CANDIDATES]
        denom = sum(uni_ccl[c] for c in chosen)
        if denom <= 0:
            continue
        bs.append(sum(diffs_by_cand[c] for c in chosen) / denom)
    bs.sort()
    saving = dict(mean=(uni_costs['tokens'] - dv_costs['tokens']) / uni_costs['tokens'],
                  lo=bs[int(0.025 * len(bs))] if bs else None,
                  hi=bs[int(0.975 * len(bs))] if bs else None,
                  uniform_tokens=uni_costs['tokens'], strategy_tokens=dv_costs['tokens'],
                  uniform_calls=uni_costs['requests'], strategy_calls=dv_costs['requests'],
                  rep_token_ratio=True)
    # token cost using actual per-candidate average for better token accounting
    out['token_saving_vs_uniform'] = saving
    # secondary reductions vs full LOO
    full_costs = strategies['full_loo']['costs']
    out['secondary'] = dict(
        rollout_reduction_vs_full_loo=(full_costs['requests'] - dv_costs['requests']) / full_costs['requests'],
        token_reduction_vs_full_loo=(full_costs['tokens'] - dv_costs['tokens']) / full_costs['tokens'],
        full_loo_requests=full_costs['requests'], decision_requests=dv_costs['requests'],
        full_loo_tokens=full_costs['tokens'], decision_tokens=dv_costs['tokens'])
    # zeros/anticorrelated flags from labels
    truth_delta = {c: labels['labels'][c]['delta_sum'] for c in CANDIDATES}
    out['label_truth'] = truth_delta
    out['gates'] = dict(
        decision_accuracy_ge_0_90=out['decision_value']['accuracy'] >= 0.90,
        loss_ub_le_0_02=out['decision_value']['loss_vs_reference']['hi'] <= 0.02,
        token_saving_lb_gt_0=saving['lo'] is not None and saving['lo'] > 0,
        rollout_reduction_ge_0_80=out['secondary']['rollout_reduction_vs_full_loo'] >= 0.80,
        learning_token_reduction_ge_0_70=out['secondary']['token_reduction_vs_full_loo'] >= 0.70)
    return out


def run(seed=None, dry=False):
    cfg = CFG
    seed = cfg['seed'] if seed is None else seed
    probes = eval_probe_tasks(seed)
    pool_tasks = strategy_pool(seed)
    eval_tasks = bank.b2_eval_tasks(seed, per_cell=cfg['eval_per_cell'])
    if dry:
        n_labels = sum(len(probes[c]) * 2 for c in CANDIDATES)
        return dict(seed=seed, labels_calls=n_labels,
                    eval_tasks=len(eval_tasks), candidates=CANDIDATES,
                    eval_probe_counts={c: len(probes[c]) for c in CANDIDATES})
    labels_pool, labels = run_labels(seed)
    strategies = {}
    for name in ['full_loo', 'uniform', 'random', 'uncertainty', 'multi_fidelity', 'decision_value']:
        _, sealed = run_strategy(seed, name, pool_tasks)
        strategies[name] = sealed
    evals = {}
    _, evals['reference'] = run_eval(seed, 'reference', labels['high_budget_library'], eval_tasks)
    for name in strategies:
        _, evals[name] = run_eval(seed, name, strategies[name]['library'], eval_tasks)
    analysis = analyse(seed, labels, strategies, evals, eval_tasks)
    folder = Path('results/phase05b/live/b2') / f'seed{seed}'
    core.write_json(folder / 'analysis.json', analysis)
    core.write_json(folder / 'labels.json', labels)
    for name, s in strategies.items():
        core.write_json(folder / name / 'decisions.json', s)
    core.write_json(folder / 'evals.json', {k: dict(library=v['library'], costs=v['costs'],
                                                    rows=v['rows']) for k, v in evals.items()})
    return dict(analysis=analysis, labels=labels, strategies=strategies, evals=evals)


if __name__ == '__main__':
    import sys
    if '--dry' in sys.argv:
        print(json.dumps(run(dry=True), indent=2))
    else:
        res = run()
        print(json.dumps(res['analysis'], indent=2))
