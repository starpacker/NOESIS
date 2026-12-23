"""Phase 06 confirmation: frozen manifest, live sealed run, and gate evaluation.

Confirmation never refits the theory or retunes the policy.  It loads the
locked artifacts created from development, verifies their hashes, runs live
inference on fresh confirmation worlds, and writes public sanitized rows.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from experiments.phase06_v2 import (protocol, worlds, experiments, features,
                                 design, theory, policies, stats, live)

CONF_MODELS = {
    'GPT-5.4': dict(model='GPT-5.4', served='GPT-5.4', temperature=0, max_output=4096),
    'Claude-5-opus': dict(model='Claude-5-opus', served='Claude-5-opus', temperature=0,
                          max_output=4096),
}

LOCK_NAME = 'lock.json'
MAX_PROMPT_BYTES = 16000


def world_public_digest(w):
    pw = worlds.public_world(w)
    blob = json.dumps(pw, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(blob.encode()).hexdigest()


def build_lock(dev_run_id, policy_cfg, theory_params, predictor_params,
               thresholds, candidate_sizes, abstain_below, n_worlds_plan,
               power_report):
    conf_worlds = experiments.make_confirmation_worlds()
    # optionally extend confirmation worlds if power requires (fresh seeds > 7500)
    manifest = dict(
        contract='GOAL_06.md',
        baseline_commit='cb873119b9e9212f1cb60be9ba86a4cf5a6f62ac',
        dev_run_id=dev_run_id,
        models=CONF_MODELS,
        theory_params=theory_params,
        predictor_params=predictor_params,
        policy=dict(name='theory', cfg=policy_cfg),
        candidate_sizes=candidate_sizes,
        abstain_below=abstain_below,
        thresholds=thresholds,
        n_worlds_plan=n_worlds_plan,
        power=power_report,
        worlds=[dict(world_id=w['world_id'], family=w['family'],
                     public_digest=world_public_digest(w))
                for w in conf_worlds],
        conditions='core; near/far/neutral at 4,8,16,24,32,48; competing 4,8; incorrect_1; activation curve sizes',
        primary_estimands=[
            'G1 far_16 - neutral_16 matched valid-knowledge intervention (harmful direction negative)',
            'G2 relative Brier improvement of theory over strongest frozen comparator',
            'G3 near_16 - far_16 mechanism-discrimination contrast vs pure load rival',
            'G4 exact success difference of autonomous policy over strongest frozen baseline',
            'G5 transfer in the lock-designated withheld family (chain_conversion) and both model identities',
            'G6 activation curve MAE and regret vs diagnostic best tested size',
        ],
        withheld_family=experiments.WITHHELD_FAMILY,
        fit_families=list(experiments.FIT_FAMILIES),
        family_roles=dict(experiments.FAMILY_ROLES),
        max_prompt_bytes=MAX_PROMPT_BYTES,
        multiplicity='Holm within each primary family',
        bootstrap_resamples=10000,
        exclusions='status!=ok rows reported; missing rows audited, never imputed; '
                   'parse failures count as 0 success and are audited; worlds with '
                   'zero comparator Brier excluded from relative improvement and reported',
        no_confirmation_tuning=True,
    )
    return manifest


def write_lock(run_id, manifest):
    d = protocol.public_run_dir(run_id)
    path = protocol.lock_json(d / LOCK_NAME, manifest)
    return path


def load_lock(run_id):
    d = protocol.public_run_dir(run_id)
    manifest = protocol.read_json(d / LOCK_NAME)
    return manifest


def verify_lock(run_id):
    d = protocol.public_run_dir(run_id)
    return protocol.verify_lock(d / LOCK_NAME)


def confirmation_jobs(worlds_list, policy_cfg, reranker_weights, model_name=None):
    jobs = []
    prompt_cap = int(policy_cfg.get('max_prompt_bytes', MAX_PROMPT_BYTES))
    for w in worlds_list:
        pw = worlds.public_world(w)
        iv = design.define_interventions(w)
        cv = design.activation_curve_sets(w)
        cfg = dict(policy_cfg, reranker_weights=reranker_weights, model_name=model_name)
        p = policies.choose_policy('theory', pw, cfg)
        extra = [('policy_chosen', tuple(p), 'policy', len(p))]
        # frozen baseline subsets (fixed sizes) and matched-cardinality subsets
        size = int(policy_cfg.get('size', 8))
        bcfg = dict(cfg, size=size)
        for bname in policies.BASE_POLICIES:
            if bname in ('full', 'full_raw', 'none'):
                ids = policies.choose_policy(bname, pw, bcfg)
            else:
                ids = policies.choose_policy(bname, pw, bcfg)
            extra.append((f'baseline_{bname}', tuple(ids), 'baseline', len(ids)))
        mcfg = dict(bcfg, size=len(p))
        for bname in ('random', 'first_k', 'semantic', 'mmr', 'learned_reranker'):
            ids = policies.choose_policy(bname, pw, mcfg)
            extra.append((f'matched_{bname}', tuple(ids), 'matched_baseline', len(ids)))
        for cond_name, active_ids, category, added in list(iv) + list(cv) + extra:
            orders = ('core_first',) if cond_name in ('act_0', 'baseline_none', 'baseline_full', 'baseline_full_raw') else ('core_first', 'reverse')
            for order in orders:
                ids = worlds.order_items(w, active_ids, order=order)
                prompt = (worlds.build_prompt(w, ids, order='given')
                          if order == 'reverse'
                          else worlds.build_prompt(w, ids, order='core_first'))
                if len(prompt.encode()) > prompt_cap:
                    raise ValueError('prompt exceeds locked limit')
                jobs.append(dict(
                    label=f'conf:{w["world_id"]}:{cond_name}:{order}',
                    prompt=prompt,
                    meta=dict(world_id=w['world_id'], family=w['family'],
                              condition=cond_name, category=category,
                              order=order, active_ids=list(ids),
                              active_count=len(ids),
                              prompt_bytes=len(prompt.encode())),
                ))
    return jobs


def _protocol_for(lock):
    return dict(study='phase06-confirmation', contract='GOAL_06.md',
                baseline_commit=lock['baseline_commit'],
                models=lock['models'], lock=lock,
                max_prompt_bytes=int(lock.get('max_prompt_bytes', 16000)),
                max_output=4096,
                bootstrap_resamples=10000,
                multiplicity=lock['multiplicity'])


def write_protocol(run_id, lock):
    pub = protocol.public_run_dir(run_id)
    path = pub / 'protocol.json'
    proto = _protocol_for(lock)
    if path.exists():
        existing = protocol.read_json(path)
        if existing != proto:
            raise RuntimeError('public confirmation protocol drift: ' + str(path))
    else:
        protocol.write_json(path, proto)
    return proto


def _checked_worlds(lock):
    worlds_list = experiments.make_confirmation_worlds()
    by_id = {w['world_id']: w for w in worlds_list}
    lock_ids = {it['world_id'] for it in lock['worlds']}
    missing = sorted(lock_ids - set(by_id))
    if missing:
        raise RuntimeError('confirmation worlds missing: ' + str(missing[:5]))
    for item in lock['worlds']:
        w = by_id[item['world_id']]
        if world_public_digest(w) != item['public_digest']:
            raise RuntimeError('confirmation world digest mismatch: ' + w['world_id'])
    return worlds_list, by_id


def _safe_name(name):
    return str(name).replace('/', '_')


def _public_rows(rows, by_id, model_name):
    pub_rows = []
    for row in rows:
        meta = row.get('meta', {})
        w = by_id[meta['world_id']]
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
    return pub_rows


def run_model(run_id, lock, model_name, workers=6, max_requests=12000,
              max_tokens=160000000, resume=True, retry_failed=True):
    """Run all locked confirmation jobs for one frozen model identity.

    Writes per-model shard artifacts so the two frozen models can be executed
    concurrently in independent processes while sharing the immutable lock.
    """
    if not verify_lock(run_id):
        raise RuntimeError('confirmation lock missing or hash invalid: ' + run_id)
    pub = protocol.public_run_dir(run_id)
    priv = protocol.private_run_dir(run_id)
    proto = write_protocol(run_id, lock)
    worlds_list, by_id = _checked_worlds(lock)
    model_cfg = lock['models'].get(model_name, CONF_MODELS.get(model_name))
    if model_cfg is None:
        raise RuntimeError('unknown confirmation model: ' + str(model_name))
    model_dir = priv / _safe_name(model_name)
    sched = live.LiveScheduler(model_dir, proto, model_cfg,
                               max_requests=max_requests, max_tokens=max_tokens,
                               mode='live', resume=resume)
    jobs = confirmation_jobs(worlds_list, lock['policy']['cfg'],
                             lock.get('reranker_weights', {}),
                             model_name=model_name)
    for j in jobs:
        j['label'] = f'{model_name}:' + j['label']
    rows = sched.run_jobs(jobs, workers=workers)
    if retry_failed:
        failed_jobs = [j for j, r in zip(jobs, rows)
                       if r.get('status') != 'ok']
        if failed_jobs:
            retry_rows = sched.run_jobs(failed_jobs, workers=workers,
                                        retry_failed=True)
            by_label = {r['label']: r for r in retry_rows}
            rows = [by_label.get(r['label'], r) for r in rows]
    pub_rows = _public_rows(rows, by_id, model_name)
    safe = _safe_name(model_name)
    protocol.write_json(pub / f'rows.{safe}.json', pub_rows)
    summary = dict(costs=sched.costs(), rows=len(pub_rows),
                   failed=sum(1 for r in pub_rows if r.get('status') != 'ok'),
                   unique_requests=len({r['request'] for r in pub_rows}))
    protocol.write_json(pub / f'summary.{safe}.json', summary)
    return pub_rows, summary


def merge_model_rows(run_id, lock):
    """Combine per-model shard rows into the final public rows.json."""
    pub = protocol.public_run_dir(run_id)
    models = sorted(lock.get('models', CONF_MODELS))
    all_rows = []
    summary = {}
    for model_name in models:
        safe = _safe_name(model_name)
        rows_path = pub / f'rows.{safe}.json'
        sum_path = pub / f'summary.{safe}.json'
        if not rows_path.exists() or not sum_path.exists():
            raise RuntimeError('missing confirmation shard for ' + model_name)
        all_rows.extend(protocol.read_json(rows_path))
        summary[model_name] = protocol.read_json(sum_path)
    all_rows.sort(key=lambda r: str(r.get('label')))
    protocol.write_json(pub / 'rows.json', all_rows)
    protocol.write_json(pub / 'summary.json', summary)
    return all_rows, summary


def run_confirmation(run_id, lock, workers=6):
    """Sequential compatibility wrapper around per-model confirmation runs."""
    if not verify_lock(run_id):
        raise RuntimeError('confirmation lock missing or hash invalid: ' + run_id)
    _checked_worlds(lock)
    write_protocol(run_id, lock)
    for model_name in lock.get('models', CONF_MODELS):
        run_model(run_id, lock, model_name, workers=workers)
    return protocol.public_run_dir(run_id), merge_model_rows(run_id, lock)[1]


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('run_id', nargs='?', default='conf-02')
    ap.add_argument('--model', default=None)
    ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--merge', action='store_true')
    args = ap.parse_args()
    lock_obj = load_lock(args.run_id)
    if not verify_lock(args.run_id):
        raise SystemExit('lock verification failed')
    if args.merge:
        rows_obj, summary_obj = merge_model_rows(args.run_id, lock_obj)
        print('merged rows', len(rows_obj))
        print(json.dumps(summary_obj, indent=2, sort_keys=True))
    elif args.model:
        pub_rows, summary = run_model(args.run_id, lock_obj, args.model,
                                      workers=args.workers)
        print('model rows', len(pub_rows), 'failed', summary['failed'])
        print(json.dumps(summary, indent=2, sort_keys=True))
    else:
        pub_dir, summary = run_confirmation(args.run_id, lock_obj,
                                             workers=args.workers)
        print('confirmation written', pub_dir)
        print(json.dumps(summary, indent=2, sort_keys=True))
