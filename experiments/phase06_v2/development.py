"""Phase 06 development experiment: live inference, theory fitting, policy calibration.

Development uses only the 12 development worlds.  It fits the compact theory and
comparators, tunes the autonomous policy and baselines, and records private raw
receipts and sanitized public rows.  Confirmation outcomes are never used.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
from pathlib import Path

from experiments.phase06_v2 import (protocol, worlds, experiments, features,
                                 design, theory, policies, stats, live)

DEV_MODELS = {
    'GPT-5.4': dict(model='GPT-5.4', served='GPT-5.4', temperature=0, max_output=4096),
    'Claude-5-opus': dict(model='Claude-5-opus', served='Claude-5-opus', temperature=0,
                          max_output=4096),
}


def development_protocol():
    return dict(
        study='phase06-development',
        contract='GOAL_06.md',
        baseline_commit='cb873119b9e9212f1cb60be9ba86a4cf5a6f62ac',
        purpose='development theory fitting and policy calibration only',
        split='development',
        model_names=sorted(DEV_MODELS),
        models={k: {kk: vv for kk, vv in v.items()} for k, v in DEV_MODELS.items()},
        max_prompt_bytes=16000,
        max_output=4096,
        primary_endpoint='exact task success',
        intervention_grid='core; near/far/neutral at 4,8,16,24,32,48; competing at 4,8; incorrect_1',
        activation_curve_sizes=design.CURVE_SIZES,
        orders=['core_first', 'reverse'],
        bootstrap_resamples=10000,
        fitting='logistic compact law; comparators additive,length_count,saturation,flexible,constant',
    )


def _job_list(worlds_list):
    jobs = []
    for w in worlds_list:
        iv = design.define_interventions(w)
        curve = design.activation_curve_sets(w)
        seen_prompts = {}
        for cond_name, active_ids, category, added in list(iv) + list(curve):
            orders = ('core_first',) if cond_name == 'act_0' else ('core_first', 'reverse')
            for order in orders:
                ids = worlds.order_items(w, active_ids, order=order)
                # build_prompt already applies structural ordering for
                # core_first; for reverse it must preserve the supplied reversed
                # order rather than reversing a second time.
                prompt = (worlds.build_prompt(w, ids, order='given')
                          if order == 'reverse'
                          else worlds.build_prompt(w, ids, order='core_first'))
                if len(prompt.encode()) > protocol_max_bytes():
                    raise ValueError(f'prompt too large {w["world_id"]} {cond_name} {order}')
                label = f'dev:{w["world_id"]}:{cond_name}:{order}'
                jobs.append(dict(
                    label=label, prompt=prompt,
                    meta=dict(world_id=w['world_id'], family=w['family'],
                              condition=cond_name, category=category,
                              order=order, active_ids=list(ids),
                              active_count=len(ids),
                              prompt_bytes=len(prompt.encode()),
                              model_key='dev'),
                    ))
    return jobs


def protocol_max_bytes():
    return development_protocol()['max_prompt_bytes']


def run_development(run_id='dev-01', max_requests_per_model=900,
                    max_tokens_per_model=12000000, workers=6):
    pub_dir = protocol.public_run_dir(run_id)
    priv_dir = protocol.private_run_dir(run_id)
    proto = development_protocol()
    protocol.write_json(pub_dir / 'protocol.json', proto)
    worlds_list = experiments.make_development_worlds()
    world_by_id = {w['world_id']: w for w in worlds_list}
    summary = {}
    all_public = []
    for model_name, model_cfg in DEV_MODELS.items():
        model_dir = priv_dir / model_name.replace('/', '_')
        sched = live.LiveScheduler(model_dir, proto, model_cfg,
                                   max_requests=max_requests_per_model,
                                   max_tokens=max_tokens_per_model,
                                   mode='live', resume=True)
        jobs = _job_list(worlds_list)
        for job in jobs:
            job['label'] = f'{model_name}:' + job['label']
        rows = sched.run_jobs(jobs, workers=workers)
        pub_rows = []
        for row in rows:
            meta = row.get('meta', {})
            w = world_by_id[meta['world_id']]
            parsed = worlds.parse_answer(w['family'], row.get('answer'))
            pub_rows.append(dict(
                label=row['label'], status=row['status'], http=row.get('http'),
                request=row['request'], response=row.get('response'),
                receipt=row.get('receipt'), model=row.get('model', model_name),
                input=row.get('input'), output=row.get('output'),
                finish=row.get('finish'),
                world_id=meta['world_id'], family=w['family'],
                condition=meta['condition'], category=meta.get('category'),
                order=meta.get('order'), active_ids=meta.get('active_ids'),
                active_count=meta.get('active_count'),
                prompt_bytes=meta.get('prompt_bytes'),
                parsed=(str(parsed) if isinstance(parsed, str) else parsed),
                correct=int(worlds.is_correct(w['family'], parsed, w['answer'])),
                parse_failure=int(parsed is None),
            ))
        all_public.extend(pub_rows)
        summary[model_name] = dict(costs=sched.costs(), rows=len(pub_rows))
    protocol.write_json(pub_dir / 'rows.json', all_public)
    protocol.write_json(pub_dir / 'summary.json', summary)
    return pub_dir, summary


if __name__ == '__main__':
    import sys
    rid = sys.argv[1] if len(sys.argv) > 1 else 'dev-01'
    pub, summary = run_development(rid)
    print('wrote', pub)
    print(json.dumps(summary, indent=2)[:3000])
