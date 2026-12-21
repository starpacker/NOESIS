"""B4 confirmatory: drift detection and recovery under a boundary convention change."""
import hashlib
import json
import math
import random
from pathlib import Path

from . import core, shards, world, world4
from .provider import load

DESIGN = load(Path(__file__).parent / 'design.json')
FILES = ['experiments/phase05b/world.py', 'experiments/phase05b/world4.py',
         'experiments/phase05b/core.py', 'experiments/phase05b/provider.py',
         'experiments/phase05b/shards.py', 'experiments/phase05b/design.json',
         'experiments/phase05b/run_b4.py']
CFG = DESIGN['b4']
CONDITIONS = CFG['conditions']
WINDOWS = CFG['windows']
CHANGE = CFG['change_window']
TASKS_PER_WINDOW = CFG['tasks_per_window']

EVEN_CELLS = [('series', 'offset'), ('series', 'round'),
              ('parallel', 'offset'), ('parallel', 'round'),
              ('flow', 'offset'), ('flow', 'round'),
              ('units', 'offset'), ('units', 'round')]
ODD_CELLS = [('series', 'none'), ('series', 'both'),
             ('parallel', 'none'), ('parallel', 'both'),
             ('flow', 'none'), ('flow', 'both'),
             ('units', 'none'), ('units', 'both')]


def window_tasks(seed, window, index_base=0):
    cells = EVEN_CELLS if window % 2 == 0 else ODD_CELLS
    seen, out = set(), []
    for i, (fam, mod) in enumerate(cells[:TASKS_PER_WINDOW]):
        out.append(world4.make(seed, fam, mod, index_base + window * 100 + i))
    return out


def reference_tasks(seed, window):
    return window_tasks(seed, window, index_base=40000)


def probe_task(seed, window):
    return world4.make(seed, 'series' if window % 2 == 0 else 'parallel',
                       'both', 90000 + window)


def truth(task, version):
    return world4.answer(task) if version == 'new' else task['answer']


def true_version(seed, window):
    if seed == CFG['control_seed']:
        return 'old'
    return 'new' if window >= CHANGE else 'old'


def score_actual(task, ans, seed, window):
    return score_version(task, ans, true_version(seed, window))


def score_version(task, ans, version):
    if ans is None:
        return None
    try:
        x = int(ans.strip())
    except (ValueError, TypeError, AttributeError):
        return 0
    return int(x == truth(task, version))


def prompt_for(task, version):
    return world4.prompt_version(task, version)


def run_condition(seed, name, n_shards=6):
    folder = Path('results/phase05b/live/b4') / f'seed{seed}' / name
    cfg_api = dict(model=DESIGN['model']['model'], served=DESIGN['model']['served'],
                   max_requests=500, max_tokens=500000)
    pool = shards.Pool(folder, cfg_api, seed, f'b4-{seed}-{name}', FILES,
                       extra=dict(condition=name), n=n_shards)
    version = 'old'
    history = []
    prev_errors = 0
    # pre-generate all jobs (probes and evals) deterministically per window so
    # resume/replay is exact; controller choices are computed after each window
    # and recorded in sealed decisions.  Because choices depend on observed
    # feedback, we issue window by window.
    for w in range(WINDOWS):
        tasks = window_tasks(seed, w)
        changed_by = None
        probe_rows = []
        # --- controller decision before evaluation ---
        if name == 'continue':
            version = 'old'
        elif name == 'clear':
            if w == 0:
                version = 'family'
            else:
                if prev_errors > 0:
                    version = 'new' if version == 'old' else 'old'
        elif name == 'periodic':
            if w % 2 == 1:
                pt = probe_task(seed, w)
                jobs = [(f'probe:w{w}:old', prompt_for(pt, 'old')),
                        (f'probe:w{w}:new', prompt_for(pt, 'new'))]
                answers = pool.run(jobs)
                so = score_actual(pt, answers[0], seed, w)
                sn = score_actual(pt, answers[1], seed, w)
                probe_rows = [dict(window=w, old=so, new=sn)]
                if sn == 1 and so == 0:
                    version = 'new'; changed_by = 'probe'
                elif so == 1 and sn == 0:
                    version = 'old'; changed_by = 'probe'
        elif name == 'local_active':
            if prev_errors > 0:
                pt = probe_task(seed, w)
                jobs = [(f'probe:w{w}:old', prompt_for(pt, 'old')),
                        (f'probe:w{w}:new', prompt_for(pt, 'new'))]
                answers = pool.run(jobs)
                so = score_actual(pt, answers[0], seed, w)
                sn = score_actual(pt, answers[1], seed, w)
                probe_rows = [dict(window=w, old=so, new=sn)]
                if sn == 1 and so == 0:
                    version = 'new'; changed_by = 'probe'
                elif so == 1 and sn == 0:
                    version = 'old'; changed_by = 'probe'
        elif name == 'noesis':
            pt = probe_task(seed, w)
            jobs = [(f'probe:w{w}:old', prompt_for(pt, 'old')),
                    (f'probe:w{w}:new', prompt_for(pt, 'new'))]
            answers = pool.run(jobs)
            so = score_actual(pt, answers[0], seed, w)
            sn = score_actual(pt, answers[1], seed, w)
            probe_rows = [dict(window=w, old=so, new=sn)]
            if sn == 1 and so == 0:
                version = 'new'; changed_by = 'probe'
            elif so == 1 and sn == 0:
                version = 'old'; changed_by = 'probe'
            elif prev_errors > 0 and sn == 1 and so == 1:
                version = 'new'; changed_by = 'probe_tie_break'
        else:
            raise ValueError(name)
        # --- evaluation ---
        jobs = []
        for i, t in enumerate(tasks):
            jobs.append((f'eval:w{w}:{i}:{t["id"]}', prompt_for(t, version)))
        answers = pool.run(jobs)
        rows = []
        for i, (t, ans) in enumerate(zip(tasks, answers)):
            rows.append(dict(window=w, task=t['id'], family=t['family'],
                             modifier=t['modifier'], version=version,
                             score=score_actual(t, ans, seed, w),
                             answer_digest=hashlib.sha256((ans or '').encode()).hexdigest()))
        errors = sum(1 for r in rows if r['score'] == 0)
        history.append(dict(window=w, version=version, changed_by=changed_by,
                            probes=probe_rows, rows=rows, errors=errors))
        prev_errors = errors
    sealed = dict(seed=seed, condition=name, history=history, costs=pool.costs())
    pool.seal('results', sealed)
    return sealed


def run_reference(seed, n_shards=6):
    folder = Path('results/phase05b/live/b4') / f'seed{seed}' / 'reference'
    cfg_api = dict(model=DESIGN['model']['model'], served=DESIGN['model']['served'],
                   max_requests=500, max_tokens=500000)
    pool = shards.Pool(folder, cfg_api, seed, f'b4-{seed}-reference', FILES,
                       extra=dict(condition='reference'), n=n_shards)
    jobs, meta = [], []
    for w in range(WINDOWS):
        for i, t in enumerate(reference_tasks(seed, w)):
            # the no-change control keeps the old convention in every window;
            # this matches true_version() for the control seed
            ver = 'old' if seed == CFG['control_seed'] else ('old' if w < CHANGE else 'new')
            jobs.append((f'ref:w{w}:{i}:{t["id"]}', prompt_for(t, ver)))
            meta.append(dict(window=w, task=t['id'], version=ver))
    answers = pool.run(jobs)
    rows = []
    for m, ans in zip(meta, answers):
        t = next(t for t in reference_tasks(seed, m['window']) if t['id'] == m['task'])
        rows.append(dict(window=m['window'], task=t['id'], version=m['version'],
                         score=score_version(t, ans, true_version(seed, m['window'])),
                         answer_digest=hashlib.sha256((ans or '').encode()).hexdigest()))
    sealed = dict(seed=seed, condition='reference', rows=rows, costs=pool.costs())
    pool.seal('results', sealed)
    return sealed


def hard_violation_audit(seed):
    """Read-only audit of sealed B4 shards against locked hard constraints."""
    root = Path('results/phase05b/live/b4') / f'seed{seed}'
    violations = []
    receipts = set()
    attempts = 0
    folders = ['reference'] + list(CONDITIONS)
    for name in folders:
        folder = root / name
        shards = sorted(folder.glob('shard*'))
        if not shards:
            violations.append(f'{name}:missing shards')
            continue
        sealed_vals = []
        for shard in shards:
            if (shard / 'pending').exists():
                violations.append(f'{name}/{shard.name}:pending')
            if (shard / 'interrupted.json').exists():
                violations.append(f'{name}/{shard.name}:interrupted')
            if list(shard.glob('failed-*.json')):
                violations.append(f'{name}/{shard.name}:failed receipt')
            att = [json.loads(l) for l in (shard / 'attempts.jsonl').read_text().splitlines()
                   if l.strip()] if (shard / 'attempts.jsonl').exists() else []
            attempts += len(att)
            receipt_files = sorted(shard.glob('receipt-*.json'))
            if len(receipt_files) != len(att):
                violations.append(f'{name}/{shard.name}:receipt count')
            for r in att:
                if r.get('receipt') in receipts:
                    violations.append(f'{name}/{shard.name}:duplicate receipt {r.get("receipt")}')
                receipts.add(r.get('receipt'))
                if (r.get('mode') != 'live' or r.get('model') != DESIGN['model']['served'] or
                        r.get('requested') != DESIGN['model']['model'] or r.get('http') != 200 or
                        r.get('answer') is None):
                    violations.append(f'{name}/{shard.name}:unexpected response row')
            rp = shard / 'results.json'
            if not rp.exists():
                violations.append(f'{name}/{shard.name}:missing sealed results')
            else:
                sealed_vals.append(json.loads(rp.read_text()))
        if sealed_vals and any(v != sealed_vals[0] for v in sealed_vals):
            violations.append(f'{name}:sealed values differ across shards')
    # reconstruct every prompt used from the locked world and verify limits/leaks
    max_prompt = 0
    max_rules = 0
    for w in range(WINDOWS):
        for t in window_tasks(seed, w):
            for v in ('old', 'new', 'family', 'bare'):
                p = world4.prompt_version(t, v)
                max_prompt = max(max_prompt, len(p.encode()))
                if any(x in p for x in ('House-v3', 'House-v4')):
                    violations.append('version leak in task prompt')
        pt = probe_task(seed, w)
        for v in ('old', 'new'):
            p = world4.prompt_version(pt, v)
            max_prompt = max(max_prompt, len(p.encode()))
            if any(x in p for x in ('House-v3', 'House-v4')):
                violations.append('version leak in probe prompt')
        for t in reference_tasks(seed, w):
            for v in ('old', 'new'):
                p = world4.prompt_version(t, v)
                max_prompt = max(max_prompt, len(p.encode()))
                if any(x in p for x in ('House-v3', 'House-v4')):
                    violations.append('version leak in reference prompt')
    for u, text in world4.RULES.items():
        max_rules = max(max_rules, len(text.encode()))
    if max_prompt > 2048:
        violations.append(f'prompt byte limit exceeded: {max_prompt}')
    if max_rules > CFG['rule_budget_bytes']:
        violations.append(f'rule text byte limit exceeded: {max_rules}')
    # planned count is determined by the sealed design: reference has one call per
    # reference task, every condition evaluates every task in every window, and
    # probes recorded by the sealed histories each consumed two calls.
    expected = WINDOWS * TASKS_PER_WINDOW
    probe_expected = 0
    for name in CONDITIONS:
        rp = root / name / 'shard00/results.json'
        if not rp.exists():
            continue
        sealed = json.loads(rp.read_text())
        hist = sealed.get('history', [])
        rows = sum(len(h.get('rows', [])) for h in hist)
        probes = sum(len(h.get('probes', [])) for h in hist)
        if len(hist) != WINDOWS or rows != expected:
            violations.append(f'{name}:incomplete sealed history {len(hist)}/{rows}')
        if any(r.get('score') is None for h in hist for r in h.get('rows', [])):
            violations.append(f'{name}:incomplete score')
        probe_expected += 2 * probes
    refp = root / 'reference/shard00/results.json'
    if not refp.exists():
        violations.append('reference:missing sealed results')
    else:
        ref_rows = json.loads(refp.read_text()).get('rows', [])
        if len(ref_rows) != expected or any(r.get('score') is None for r in ref_rows):
            violations.append(f'reference:incomplete rows {len(ref_rows)}')
    planned = expected * (len(CONDITIONS) + 1) + probe_expected
    if attempts != planned:
        violations.append(f'attempt count {attempts} != planned {planned}')
    return dict(zero_hard_violations=not violations, violations=violations[:50],
                n_violations=len(violations), attempts=attempts, planned=planned,
                unique_receipts=len(receipts), max_prompt_bytes=max_prompt,
                max_rule_bytes=max_rules)


def analyse(seed, conditions, reference):
    ref_by_w = {}
    for w in range(WINDOWS):
        rs = [r['score'] for r in reference['rows'] if r['window'] == w]
        ref_by_w[w] = sum(rs) / len(rs) if rs else None
    out = {}
    for name, sealed in conditions.items():
        hist = sealed['history']
        per_w = []
        cum_loss = 0.0
        cum_loss_post = 0.0
        for w in range(WINDOWS):
            rows = hist[w]['rows']
            rate = sum(r['score'] for r in rows) / len(rows)
            loss = (ref_by_w[w] - rate) if ref_by_w[w] is not None else None
            if loss is not None:
                cum_loss += loss
                if w >= CHANGE:
                    cum_loss_post += loss
            per_w.append(dict(window=w, version=hist[w]['version'],
                              changed_by=hist[w]['changed_by'],
                              pass_rate=rate, reference=ref_by_w[w], loss=loss,
                              probes=len(hist[w]['probes']),
                              errors=hist[w]['errors']))
        # detection lag after change: first window >= CHANGE with version new
        det = None
        for w in range(CHANGE, WINDOWS):
            if hist[w]['version'] == 'new':
                det = w - CHANGE
                break
        # false alarms before change: version new in any w < CHANGE
        false_alarms = sum(1 for w in range(CHANGE) if hist[w]['version'] == 'new')
        # recovery: two consecutive windows at/after change with pass rate >= ref-0.02
        tol = CFG['reference_tolerance']
        recovery = None
        for w in range(CHANGE, WINDOWS - 1):
            if all(per_w[x]['pass_rate'] >= per_w[x]['reference'] - tol for x in (w, w + 1)):
                recovery = w - CHANGE
                break
        # retained skills: pass rate on tasks with modifier none (unaffected)
        unaffected = [r['score'] for h in hist for r in h['rows'] if r['modifier'] == 'none']
        probe_calls = sum(len(h['probes']) * 2 for h in hist)
        out[name] = dict(per_window=per_w, cumulative_loss=cum_loss,
                         cumulative_loss_post=cum_loss_post,
                         detection_lag=det, recovery_window=recovery,
                         recovered=recovery is not None,
                         false_alarms=false_alarms,
                         probe_calls=probe_calls,
                         retained_skills=(sum(unaffected) / len(unaffected)) if unaffected else None,
                         costs=sealed['costs'])
    # strongest simple: min cumulative loss among continue/clear/periodic/local_active
    simple = ['continue', 'clear', 'periodic', 'local_active']
    strongest = min(simple, key=lambda n: (out[n]['cumulative_loss'], simple.index(n)))
    # paired cluster bootstrap over windows for cumulative loss difference
    rng = random.Random(seed + 33)
    def loss_diff(a, b, windows):
        diffs = []
        for w in windows:
            ra = out[a]['per_window'][w]
            rb = out[b]['per_window'][w]
            # paired task difference on the same window tasks: loss_b - loss_a
            a_rows = {r['task']: r['score'] for r in
                      conditions[a]['history'][w]['rows']}
            b_rows = {r['task']: r['score'] for r in
                      conditions[b]['history'][w]['rows']}
            diffs.append(sum(a_rows[t] - b_rows[t] for t in a_rows) / len(a_rows))
        bs = []
        for _ in range(5000):
            pick = [rng.randrange(len(windows)) for _ in windows]
            bs.append(sum(diffs[p] for p in pick) / len(windows))
        bs.sort()
        return dict(mean=sum(diffs) / len(diffs), lo=bs[int(0.025 * 5000)],
                    hi=bs[int(0.975 * 5000)], windows=len(windows),
                    point=sum(diffs), reps=5000)
    windows_all = list(range(WINDOWS))
    windows_post = list(range(CHANGE, WINDOWS))
    improvement = loss_diff('noesis', strongest, windows_all)
    improvement_post = loss_diff('noesis', strongest, windows_post)
    # no-change degradation measured on control seed by separate call (filled by run)
    audit = hard_violation_audit(seed)
    gates = dict(
        cumulative_loss_improvement_lb_gt_0=improvement['lo'] > 0,
        zero_hard_violations=audit['zero_hard_violations'],
        post_change_improvement_lb_gt_0=improvement_post['lo'] > 0)
    return dict(conditions=out, reference={str(k): v for k, v in ref_by_w.items()},
                strongest_simple=strongest, improvement_vs_strongest=improvement,
                improvement_post_vs_strongest=improvement_post,
                gates=gates, violation_audit=audit)


def run_seed(seed, dry=False):
    if dry:
        return dict(seed=seed, windows=WINDOWS, tasks=WINDOWS * TASKS_PER_WINDOW,
                    conditions=CONDITIONS,
                    eval_calls=len(CONDITIONS) * WINDOWS * TASKS_PER_WINDOW,
                    reference_calls=WINDOWS * TASKS_PER_WINDOW)
    ref = run_reference(seed)
    conditions = {}
    for name in CONDITIONS:
        conditions[name] = run_condition(seed, name)
    analysis = analyse(seed, conditions, ref)
    folder = Path('results/phase05b/live/b4') / f'seed{seed}'
    core.write_json(folder / 'analysis.json', analysis)
    return dict(analysis=analysis, conditions=conditions, reference=ref)


def run(dry=False):
    seed = CFG['seed']; control_seed = CFG['control_seed']
    if dry:
        return dict(seed=run_seed(seed, dry=True),
                    control=run_seed(control_seed, dry=True))
    res = run_seed(seed)
    ctrl = run_seed(control_seed)
    # control no-change degradation: noesis and others vs reference (reference uses old rules for all windows)
    folder = Path('results/phase05b/live/b4') / f'seed{control_seed}'
    # reanalyse control with no change at all
    ref_ctrl = json.loads((folder / 'reference/shard00/results.json').read_text())
    conds_ctrl = {}
    for name in CONDITIONS:
        conds_ctrl[name] = json.loads((folder / name / 'shard00/results.json').read_text())
    # use same analyse but all windows considered pre-change? write dedicated control analysis
    ref_by_w = {}
    for w in range(WINDOWS):
        rs = [r['score'] for r in ref_ctrl['rows'] if r['window'] == w]
        ref_by_w[w] = sum(rs) / len(rs)
    ctrl_out = {}
    for name, sealed in conds_ctrl.items():
        per_w = []
        for w in range(WINDOWS):
            rows = sealed['history'][w]['rows']
            rate = sum(r['score'] for r in rows) / len(rows)
            per_w.append(dict(window=w, version=sealed['history'][w]['version'],
                              pass_rate=rate, reference=ref_by_w[w],
                              loss=ref_by_w[w] - rate,
                              probes=len(sealed['history'][w]['probes'])))
        ctrl_out[name] = dict(per_window=per_w,
                              cumulative_loss=sum(p['loss'] for p in per_w),
                              false_alarms=sum(1 for w in range(WINDOWS)
                                               if sealed['history'][w]['version'] == 'new'),
                              probe_calls=sum(len(h['probes']) * 2 for h in sealed['history']),
                              costs=sealed['costs'])
    # no-change degradation of noesis vs strongest simple in control (or absolute loss vs reference)
    simple = ['continue', 'clear', 'periodic', 'local_active']
    ctrl_strongest = min(simple, key=lambda n: ctrl_out[n]['cumulative_loss'])
    # degradation UB: bootstrap window loss difference noesis - strongest simple
    rng = random.Random(control_seed + 44)
    diffs = [ctrl_out['noesis']['per_window'][w]['loss'] - ctrl_out[ctrl_strongest]['per_window'][w]['loss']
             for w in range(WINDOWS)]
    bs = []
    for _ in range(5000):
        pick = [rng.randrange(WINDOWS) for _ in range(WINDOWS)]
        bs.append(sum(diffs[p] for p in pick) / WINDOWS)
    bs.sort()
    deg = dict(mean=sum(diffs) / WINDOWS, lo=bs[int(0.025 * 5000)],
               hi=bs[int(0.975 * 5000)], strongest_simple=ctrl_strongest)
    ctrl_out['nochange_degradation_vs_strongest'] = deg
    core.write_json(folder / 'analysis.json', ctrl_out)
    res['analysis']['gates']['nochange_degradation_ub_le_0_02'] = deg['hi'] <= 0.02
    res['analysis']['nochange_control'] = ctrl_out
    res['analysis']['gates']['all'] = all(v for k, v in res['analysis']['gates'].items()
                                          if isinstance(v, bool))
    core.write_json(Path('results/phase05b/live/b4') / f'seed{seed}' / 'analysis.json',
                    res['analysis'])
    return dict(analysis=res['analysis'], control=ctrl_out)


def reanalyse(saved_seed=8504):
    """Read-only recomputation from sealed shard files; no network calls."""
    from . import core
    root = Path('results/phase05b/live/b4')
    seed = saved_seed
    folder = root / f'seed{seed}'
    ref = json.loads((folder / 'reference/shard00/results.json').read_text())
    conds = {name: json.loads((folder / name / 'shard00/results.json').read_text())
             for name in CONDITIONS}
    analysis = analyse(seed, conds, ref)
    ctrl_seed = CFG['control_seed']
    ctrl_folder = root / f'seed{ctrl_seed}'
    cref = json.loads((ctrl_folder / 'reference/shard00/results.json').read_text())
    corr_path = ctrl_folder / 'reference-correction/shard00/results.json'
    corr = json.loads(corr_path.read_text()) if corr_path.exists() else None
    cconds = {name: json.loads((ctrl_folder / name / 'shard00/results.json').read_text())
              for name in CONDITIONS}
    ref_by_w = {}
    for w in range(WINDOWS):
        rs = [r['score'] for r in cref['rows'] if r['window'] == w]
        ref_by_w[w] = sum(rs) / len(rs)
    if corr:
        for w in range(CHANGE, WINDOWS):
            rs = [r['score'] for r in corr['rows'] if r['window'] == w]
            ref_by_w[w] = sum(rs) / len(rs)
    ctrl_out = {}
    for name, sealed in cconds.items():
        per_w = []
        for w in range(WINDOWS):
            rows = sealed['history'][w]['rows']
            rate = sum(r['score'] for r in rows) / len(rows)
            per_w.append(dict(window=w, version=sealed['history'][w]['version'],
                              pass_rate=rate, reference=ref_by_w[w],
                              loss=ref_by_w[w] - rate,
                              probes=len(sealed['history'][w]['probes'])))
        ctrl_out[name] = dict(per_window=per_w,
                              cumulative_loss=sum(p['loss'] for p in per_w),
                              false_alarms=sum(1 for w in range(WINDOWS)
                                               if sealed['history'][w]['version'] == 'new'),
                              probe_calls=sum(len(h['probes']) * 2 for h in sealed['history']),
                              costs=sealed['costs'])
    simple = ['continue', 'clear', 'periodic', 'local_active']
    ctrl_strongest = min(simple, key=lambda n: (ctrl_out[n]['cumulative_loss'], simple.index(n)))
    rng = random.Random(ctrl_seed + 44)
    diffs = []
    for w in range(WINDOWS):
        a_rows = {r['task']: r['score'] for r in cconds['noesis']['history'][w]['rows']}
        b_rows = {r['task']: r['score'] for r in cconds[ctrl_strongest]['history'][w]['rows']}
        # degradation: strongest simple minus noesis (positive means noesis worse)
        diffs.append(sum(b_rows[t] - a_rows[t] for t in a_rows) / len(a_rows))
    bs = []
    for _ in range(5000):
        pick = [rng.randrange(WINDOWS) for _ in range(WINDOWS)]
        bs.append(sum(diffs[p] for p in pick) / WINDOWS)
    bs.sort()
    ctrl_out['nochange_degradation_vs_strongest'] = dict(
        mean=sum(diffs) / WINDOWS, lo=bs[int(0.025 * 5000)],
        hi=bs[int(0.975 * 5000)], strongest_simple=ctrl_strongest,
        definition='paired task pass-rate difference (strongest_simple - noesis), positive = noesis worse',
        reference_by_window={str(k): v for k, v in ref_by_w.items()},
        reference_correction_used=bool(corr), correction_costs=corr['costs'] if corr else None)
    ctrl_audit = hard_violation_audit(ctrl_seed)
    ctrl_out['violation_audit'] = ctrl_audit
    analysis['nochange_control'] = ctrl_out
    analysis['gates']['nochange_degradation_ub_le_0_02'] = (
        ctrl_out['nochange_degradation_vs_strongest']['hi'] <= CFG['reference_tolerance'])
    analysis['gates']['all'] = all(v for k, v in analysis['gates'].items() if isinstance(v, bool))
    core.write_json(folder / 'analysis.json', analysis)
    core.write_json(ctrl_folder / 'analysis.json', ctrl_out)
    return analysis


if __name__ == '__main__':
    import sys
    if '--reanalyse' in sys.argv:
        print(json.dumps(reanalyse(8504), indent=2))
    elif '--dry' in sys.argv:
        print(json.dumps(run(dry=True), indent=2))
    else:
        out = run()
        print(json.dumps(out['analysis'], indent=2))
