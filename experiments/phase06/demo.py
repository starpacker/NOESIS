"""Reproducible demonstration on genuinely unseen Phase 06 tasks.

Builds three fresh task worlds with seeds disjoint from development and
confirmation pools, applies the frozen locked theory and policy without seeing
answers, and runs the frozen models live on a small diagnostic grid.  The
demonstration is descriptive: it is not a confirmation test and never feeds
back into the locked theory, policy, or gates.

Usage:
    PYTHONPATH=. python3 -m experiments.phase06.demo demo-01 [--live] [--replay]
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from experiments.phase06 import (protocol, worlds, features, theory, policies,
                                 design, live, confirmation)

DEMO_SEEDS = [('routing', 8101, 'demor'), ('arithmetic', 8102, 'demoa'),
              ('graph', 8103, 'demog')]
CONDITIONS = ['core', 'policy_chosen', 'act_8', 'act_16', 'act_24',
              'baseline_full']


def build_demo_worlds():
    gens = dict(routing=worlds.make_routing_world,
                arithmetic=worlds.make_arithmetic_world,
                graph=worlds.make_graph_world)
    return [gens[fam](seed, f'{pref}{seed}') for fam, seed, pref in DEMO_SEEDS]


def demo_configs(lock):
    cfg = dict(lock['policy']['cfg'])
    return cfg


def chosen_sets(world, lock, model_name):
    pw = worlds.public_world(world)
    cfg = dict(lock['policy']['cfg'], model_name=model_name)
    policy_ids = policies.policy_theory(pw, cfg)
    ranked = features.public_rank_ids(pw)
    sets = {
        'core': list(world['core_ids']),
        'policy_chosen': list(policy_ids),
        'act_8': ranked[:8],
        'act_16': ranked[:16],
        'act_24': ranked[:24],
        'baseline_full': [k['id'] for k in pw['knowledge']
                          if k['public'].get('kind') != 'incorrect'
                          and 'known incorrect' not in k.get('text', '').lower()],
    }
    return sets


def run_demo(run_id='demo-01', mode='live', workers=4):
    lock = confirmation.load_lock('conf-01')
    if not confirmation.verify_lock('conf-01'):
        raise RuntimeError('confirmation lock invalid')
    pub = protocol.public_run_dir(run_id)
    priv = protocol.private_run_dir(run_id)
    proto = dict(study='phase06-unseen-demo', contract='GOAL_06.md',
                 frozen_lock_run='conf-01',
                 frozen_lock_digest=protocol.digest(lock),
                 models=lock['models'], demo_seeds=DEMO_SEEDS,
                 conditions=CONDITIONS,
                 note='descriptive unseen-task demonstration; not a '
                      'confirmation test and excluded from G0-G6')
    protocol.write_json(pub / 'protocol.json', proto)
    demo_worlds = build_demo_worlds()
    rows = []
    summary = {}
    for model_name, model_cfg in lock['models'].items():
        jobs = []
        for w in demo_worlds:
            sets = chosen_sets(w, lock, model_name)
            for cond in CONDITIONS:
                ids = sets[cond]
                prompt = worlds.build_prompt(w, ids, order='core_first')
                jobs.append(dict(
                    label=f'{model_name}:demo:{w["world_id"]}:{cond}',
                    prompt=prompt,
                    meta=dict(world_id=w['world_id'], family=w['family'],
                              condition=cond, active_ids=list(ids),
                              active_count=len(ids),
                              prompt_bytes=len(prompt.encode())),
                ))
        model_dir = priv / model_name.replace('/', '_')
        sched = live.LiveScheduler(model_dir, proto, model_cfg,
                                   max_requests=200, max_tokens=4000000,
                                   mode=mode, resume=True)
        results = sched.run_jobs(jobs, workers=workers)
        for row in results:
            meta = row['meta']
            w = next(x for x in demo_worlds if x['world_id'] == meta['world_id'])
            parsed = worlds.parse_answer(w['family'], row.get('answer'))
            rows.append(dict(
                label=row['label'], status=row['status'],
                request=row['request'], response=row.get('response'),
                receipt=row.get('receipt'), model=row.get('model', model_name),
                input=row.get('input'), output=row.get('output'),
                finish=row.get('finish'), world_id=meta['world_id'],
                family=w['family'], condition=meta['condition'],
                active_ids=meta['active_ids'], active_count=meta['active_count'],
                prompt_bytes=meta['prompt_bytes'],
                parsed=(str(parsed) if isinstance(parsed, str) else parsed),
                correct=int(worlds.is_correct(w['family'], parsed, w['answer'])),
                parse_failure=int(parsed is None),
            ))
        # pre-answer predictions from the frozen theory for each condition
        preds = {}
        for w in demo_worlds:
            pw = worlds.public_world(w)
            sets = chosen_sets(w, lock, model_name)
            for cond, ids in sets.items():
                f = features.public_features(pw, ids)
                preds[f'{w["world_id"]}:{cond}'] = theory.predict_named(
                    'theory', lock['theory_params'], f, model_name)
        summary[model_name] = dict(costs=sched.costs(), predictions=preds,
                                   rows=len([r for r in rows
                                             if r['model'] == model_name]))
    protocol.write_json(pub / 'rows.json', rows)
    protocol.write_json(pub / 'summary.json', summary)
    # concise public table
    table = defaultdict(dict)
    for r in rows:
        if r['status'] == 'ok':
            table[f'{r["world_id"]}|{r["model"]}'][r['condition']] = r['correct']
    protocol.write_json(pub / 'accuracy_table.json',
                        {k: dict(v) for k, v in sorted(table.items())})
    return rows, summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('run_id', nargs='?', default='demo-01')
    ap.add_argument('--mode', choices=['live', 'replay'], default='live')
    ap.add_argument('--workers', type=int, default=4)
    args = ap.parse_args()
    rows, summary = run_demo(args.run_id, mode=args.mode, workers=args.workers)
    ok = sum(1 for r in rows if r['status'] == 'ok')
    print('rows', len(rows), 'ok', ok)
    table = defaultdict(dict)
    for r in rows:
        if r['status'] == 'ok':
            table[f'{r["model"]}:{r["world_id"]}'][r['condition']] = r['correct']
    for k in sorted(table):
        print(k, table[k])
    for model, s in summary.items():
        print(model, 'calls', s['costs']['provider_calls'],
              'tokens', s['costs']['tokens'])
