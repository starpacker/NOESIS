"""B3 confirmatory: compositional generalization and ablations under a rule budget."""
import hashlib
import json
import math
import random
from pathlib import Path

from . import autoskill_adapter, bank, core, shards, world
from .provider import load

DESIGN = load(Path(__file__).parent / 'design.json')
FILES = ['experiments/phase05b/world.py', 'experiments/phase05b/bank.py',
         'experiments/phase05b/autoskill_adapter.py', 'experiments/phase05b/core.py',
         'experiments/phase05b/provider.py', 'experiments/phase05b/shards.py',
         'experiments/phase05b/design.json', 'experiments/phase05b/run_b3.py']
CFG = DESIGN['b3']
BUDGET = CFG['rule_budget_bytes']
CONDITIONS = CFG['conditions']


def make_tasks(seed):
    design = world.heldout_design()
    seen = set()
    exp = []
    for i, (fam, mod) in enumerate(design['seen_all']):
        for j in range(CFG['experience_per_cell']):
            exp.append(world.unique(seed, fam, mod, 800 + i * 10 + j, seen))
    held = []
    for i, (fam, mod) in enumerate(design['heldout']):
        for j in range(CFG['test_per_cell']):
            held.append(world.unique(seed, fam, mod, 1000 + i * 10 + j, seen))
    seen_matched = []
    for i, (fam, mod) in enumerate(design['seen_matched']):
        for j in range(CFG['test_per_cell']):
            seen_matched.append(world.unique(seed, fam, mod, 1200 + i * 10 + j, seen))
    return exp, held, seen_matched


def fit(units):
    chosen, used = [], 0
    for u in units:
        tx = world.UNIT_TEXT[u]
        extra = len(tx.encode()) + (3 if chosen else 0)
        if used + extra <= BUDGET:
            chosen.append(u); used += extra
    return chosen


def retrieval_units(task):
    words = set(task['text'].lower().replace('.', '').replace(',', '').split())
    def score(u):
        uw = set(world.UNIT_TEXT[u].lower().replace('.', '').replace(',', '').split())
        return len(words & uw)
    order = sorted(world.UNITS, key=lambda u: (-score(u), u))
    return fit(order)


def time_frequency_order(exp_tasks):
    freq = {u: 0 for u in world.UNITS}
    last = {u: -1 for u in world.UNITS}
    for i, t in enumerate(exp_tasks):
        for u in t['required']:
            freq[u] += 1; last[u] = i
    return sorted(world.UNITS, key=lambda u: (-freq[u], -last[u], world.UNITS.index(u)))


def condition_prompt(task, name, ctx):
    if name == 'bare':
        return task['text'], ''
    if name == 'composite':
        text = bank.compose_text(task)
        return bank.prompt_text(task, text), text
    if name == 'equal_length':
        comp = bank.compose_text(task)
        L = len(comp.encode())
        filler = ('Use the stated conventions carefully and return only one integer. ' * 5).encode()[:L].decode(errors='ignore')
        return bank.prompt_text(task, filler), filler
    if name == 'parent_family':
        units = [world.FAMILY_UNIT[task['family']]]
        return world.prompt(task, units), ' | '.join(world.UNIT_TEXT[u] for u in units)
    if name == 'parent_mod':
        units = fit(['E', 'F'])
        return world.prompt(task, units), ' | '.join(world.UNIT_TEXT[u] for u in units)
    if name in ('joint', 'no_composition', 'no_interaction', 'no_active_measurement'):
        units = fit([world.FAMILY_UNIT[task['family']]] + list(world.MODIFIER_UNITS[task['modifier']]))
        return world.prompt(task, units), ' | '.join(world.UNIT_TEXT[u] for u in units)
    if name in ('full_memory', 'no_forgetting'):
        units = fit(list(world.UNITS))
        return world.prompt(task, units), ' | '.join(world.UNIT_TEXT[u] for u in units)
    if name == 'retrieval':
        units = retrieval_units(task)
        return world.prompt(task, units), ' | '.join(world.UNIT_TEXT[u] for u in units)
    if name == 'time_frequency':
        units = fit(ctx['time_frequency_order'])
        return world.prompt(task, units), ' | '.join(world.UNIT_TEXT[u] for u in units)
    if name == 'autoskill':
        atoms = {u: world.UNIT_TEXT[u] for u in world.UNITS}
        rule, dropped, prov = autoskill_adapter.autoskill_rules(atoms, BUDGET, list(world.UNITS))
        return bank.prompt_text(task, rule), rule
    if name == 'noesis':
        sel = ctx['selected']
        if sel == 'composite':
            text = bank.compose_text(task)
            return bank.prompt_text(task, text), text
        if sel == 'parent_family':
            units = [world.FAMILY_UNIT[task['family']]]
            return world.prompt(task, units), ' | '.join(world.UNIT_TEXT[u] for u in units)
        units = fit([world.FAMILY_UNIT[task['family']]] + list(world.MODIFIER_UNITS[task['modifier']]))
        return world.prompt(task, units), ' | '.join(world.UNIT_TEXT[u] for u in units)
    raise ValueError(name)


def run_stage(folder, seed, name, jobs, n_shards=8, extra=None):
    cfg_api = dict(model=DESIGN['model']['model'], served=DESIGN['model']['served'],
                   max_requests=1200, max_tokens=1200000)
    ex = dict(stage=name)
    if extra:
        ex.update(extra)
    pool = shards.Pool(folder, cfg_api, seed, f'b3-{seed}-{name}', FILES, extra=ex, n=n_shards)
    answers = pool.run(jobs)
    return pool, answers


def experience(seed, exp_tasks):
    folder = Path('results/phase05b/live/b3') / f'seed{seed}' / 'experience'
    jobs, meta = [], []
    for rep in ['joint', 'parent_family', 'composite']:
        for t in exp_tasks:
            p, rule = condition_prompt(t, rep, {})
            jobs.append((f'exp:{rep}:{t["id"]}', p))
            meta.append(dict(rep=rep, task=t['id'], rule_bytes=len(rule.encode()),
                             prompt_bytes=len(p.encode())))
    pool, answers = run_stage(folder, seed, 'experience', jobs)
    scores = {rep: [] for rep in ['joint', 'parent_family', 'composite']}
    rows = []
    for m, ans in zip(meta, answers):
        t = next(t for t in exp_tasks if t['id'] == m['task'])
        s = world.score(t, ans)
        scores[m['rep']].append(s)
        rows.append(dict(rep=m['rep'], task=m['task'], score=s,
                         rule_bytes=m['rule_bytes'], prompt_bytes=m['prompt_bytes'],
                         answer_digest=hashlib.sha256((ans or '').encode()).hexdigest()))
    rates = {r: sum(v) / len(v) for r, v in scores.items()}
    # pre-locked tie preference: composite > parent_family > joint
    order = ['composite', 'parent_family', 'joint']
    selected = max(order, key=lambda r: (rates[r], -order.index(r)))
    sealed = dict(seed=seed, rates=rates, selected=selected, rows=rows,
                  costs=pool.costs(), tie_order=order)
    pool.seal('selection', sealed)
    return sealed


def test_stage(seed, tasks, ctx):
    folder = Path('results/phase05b/live/b3') / f'seed{seed}' / 'test'
    jobs, meta = [], []
    for cond in CONDITIONS:
        for t in tasks:
            p, rule = condition_prompt(t, cond, ctx)
            jobs.append((f'test:{cond}:{t["id"]}', p))
            meta.append(dict(cond=cond, task=t['id'], rule_bytes=len(rule.encode()),
                             prompt_bytes=len(p.encode())))
    pool, answers = run_stage(folder, seed, 'test', jobs,
                              extra=dict(selected=ctx['selected']))
    rows = []
    for m, ans in zip(meta, answers):
        t = next(t for t in tasks if t['id'] == m['task'])
        rows.append(dict(cond=m['cond'], task=m['task'], family=t['family'],
                         modifier=t['modifier'], score=world.score(t, ans),
                         rule_bytes=m['rule_bytes'], prompt_bytes=m['prompt_bytes'],
                         answer_digest=hashlib.sha256((ans or '').encode()).hexdigest()))
    sealed = dict(seed=seed, rows=rows, costs=pool.costs(), selected=ctx['selected'])
    pool.seal('results', sealed)
    return sealed


def paired_cluster(rows_a, rows_b, task_meta, seed):
    """a - b paired over tasks, cluster bootstrap over 8 cells."""
    a = {r['task']: r['score'] for r in rows_a}
    b = {r['task']: r['score'] for r in rows_b}
    tids = sorted(set(a) & set(b))
    cells = sorted({(task_meta[t]['family'], task_meta[t]['modifier']) for t in tids})
    by = {c: [] for c in cells}
    for t in tids:
        by[(task_meta[t]['family'], task_meta[t]['modifier'])].append(a[t] - b[t])
    rng = random.Random(seed)
    bs = []
    for _ in range(5000):
        vals = []
        for _j in cells:
            c = cells[rng.randrange(len(cells))]
            vals.extend(by[c])
        bs.append(sum(vals) / len(vals))
    bs.sort()
    diffs = [a[t] - b[t] for t in tids]
    return dict(mean=sum(diffs) / len(diffs), lo=bs[int(0.025 * 5000)],
                hi=bs[int(0.975 * 5000)], n=len(diffs), clusters=len(cells))


def analyse(seed, exp, test, held, seen_matched):
    rows = test['rows']
    task_meta = {t['id']: t for t in held + seen_matched}
    held_ids = {t['id'] for t in held}
    seen_ids = {t['id'] for t in seen_matched}
    rates = {}
    for cond in CONDITIONS:
        rs = [r for r in rows if r['cond'] == cond]
        h = [r['score'] for r in rs if r['task'] in held_ids]
        s = [r['score'] for r in rs if r['task'] in seen_ids]
        rates[cond] = dict(held=sum(h) / len(h), seen=sum(s) / len(s),
                           held_n=len(h), seen_n=len(s),
                           rule_bytes_max=max(r['rule_bytes'] for r in rs),
                           prompt_bytes_max=max(r['prompt_bytes'] for r in rs),
                           violations=sum(1 for r in rs if r['rule_bytes'] > BUDGET or r['prompt_bytes'] > 2048))
    noesis = [r for r in rows if r['cond'] == 'noesis']
    controls = CFG['primary_control_set']
    # strongest frozen baseline on heldout (pre-locked set, ties earlier order)
    strongest = max(controls, key=lambda c: (rates[c]['held'], -controls.index(c)))
    # primary: noesis - strongest control on heldout
    prim = paired_cluster(noesis, [r for r in rows if r['cond'] == strongest], task_meta, seed + 11)
    # seen degradation: same primary control seen rate - noesis seen rate, UB
    deg = paired_cluster([r for r in rows if r['cond'] == strongest], noesis, task_meta, seed + 12)
    # composition ablation
    comp_ab = paired_cluster(noesis, [r for r in rows if r['cond'] == 'no_composition'], task_meta, seed + 13)
    # DiD: (noesis - no_composition) on heldout minus same on seen
    def diff_on(ids, a, b):
        a_rows = {r['task']: r['score'] for r in rows if r['cond'] == a and r['task'] in ids}
        b_rows = {r['task']: r['score'] for r in rows if r['cond'] == b and r['task'] in ids}
        tids = sorted(a_rows)
        return sum(a_rows[t] - b_rows[t] for t in tids) / len(tids)
    did_point = diff_on(held_ids, 'noesis', 'no_composition') - diff_on(seen_ids, 'noesis', 'no_composition')
    # bootstrap DiD over cells
    rng = random.Random(seed + 14)
    hcells = sorted({(task_meta[t]['family'], task_meta[t]['modifier']) for t in held_ids})
    scells = sorted({(task_meta[t]['family'], task_meta[t]['modifier']) for t in seen_ids})
    def by_cell(ids, a, b, cells):
        ar = {r['task']: r['score'] for r in rows if r['cond'] == a and r['task'] in ids}
        br = {r['task']: r['score'] for r in rows if r['cond'] == b and r['task'] in ids}
        out = {c: [] for c in cells}
        for t in ids:
            out[(task_meta[t]['family'], task_meta[t]['modifier'])].append(ar[t] - br[t])
        return out
    hd = by_cell(held_ids, 'noesis', 'no_composition', hcells)
    sd = by_cell(seen_ids, 'noesis', 'no_composition', scells)
    bs = []
    for _ in range(5000):
        hv = []; sv = []
        for _j in hcells:
            c = hcells[rng.randrange(len(hcells))]
            hv.extend(hd[c])
        for _j in scells:
            c = scells[rng.randrange(len(scells))]
            sv.extend(sd[c])
        bs.append(sum(hv) / len(hv) - sum(sv) / len(sv))
    bs.sort()
    did = dict(point=did_point, lo=bs[int(0.025 * 5000)], hi=bs[int(0.975 * 5000)])
    # hard violations/capacity
    violations = sum(rates[c]['violations'] for c in CONDITIONS)
    gates = dict(
        primary_point_ge_0_03=prim['mean'] >= 0.03,
        primary_lb_gt_0=prim['lo'] > 0,
        seen_degradation_ub_le_0_02=deg['hi'] <= 0.02,
        no_violations_or_capacity=violations == 0,
        composition_beats_no_composition=comp_ab['mean'] > 0 and comp_ab['lo'] > 0)
    return dict(rates=rates, experience=dict(rates=exp['rates'], selected=exp['selected']),
                strongest_control=strongest, strongest_seen_control=strongest,
                primary=prim, seen_degradation=deg, composition_ablation=comp_ab,
                did=did, violations=violations, gates=gates,
                autoskill=autoskill_adapter.provenance())


CONTROLS_ORDER = ['bare', 'retrieval', 'time_frequency', 'full_memory', 'autoskill',
                  'no_interaction', 'no_active_measurement', 'no_composition',
                  'no_forgetting', 'parent_family', 'parent_mod', 'joint',
                  'composite', 'equal_length']


def run(seed=None, dry=False):
    seed = CFG['seed'] if seed is None else seed
    exp_tasks, held, seen_matched = make_tasks(seed)
    test_tasks = held + seen_matched
    if dry:
        return dict(seed=seed, exp=len(exp_tasks), held=len(held), seen=len(seen_matched),
                    conditions=CONDITIONS, test_calls=len(CONDITIONS) * len(test_tasks),
                    exp_calls=3 * len(exp_tasks))
    exp = experience(seed, exp_tasks)
    ctx = dict(selected=exp['selected'],
               time_frequency_order=time_frequency_order(exp_tasks))
    test = test_stage(seed, test_tasks, ctx)
    analysis = analyse(seed, exp, test, held, seen_matched)
    folder = Path('results/phase05b/live/b3') / f'seed{seed}'
    core.write_json(folder / 'analysis.json', analysis)
    core.write_json(folder / 'experience.json', exp)
    return dict(analysis=analysis, exp=exp, test=test)


if __name__ == '__main__':
    import sys
    if '--dry' in sys.argv:
        print(json.dumps(run(dry=True), indent=2))
    else:
        res = run()
        print(json.dumps(res['analysis'], indent=2))
