"""R2 measurement study: zero-probe challenge with precollected response table.

Two new development worlds each contain eight anonymous candidates.  A frozen
common background library is shared by all candidates; each candidate is a
historical rule card whose current rule version may have drifted (change
probability locked before any response is observed).  The evaluator alone
holds current versions, reference labels and raw answers.  Policies receive
only public histories, tie keys and probe outcomes revealed one step at a
time.  All probe pairs and full-library deployments are precollected once from
the live provider; counterfactual policy billing is kept separate from the
real build cost.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from experiments.phase05r import live, policy, protocol, world_r

MODEL_CFG = dict(model='GPT-5.4', served='GPT-5.4', max_output=512)
OLD_IDS = ['E', 'F', 'G', 'H', 'V1', 'V2', 'V5', 'V6']
WORLD_SEEDS = (8201, 8202)
CHANGE_PROBABILITY = 0.5
BUDGETS = list(policy.BUDGETS)
STRATEGIES = list(policy.STRATEGIES)
MAX_PROBES = policy.MAX_PROBES_PER_CANDIDATE
BACKGROUND_TEXT = 'Follow the stated conventions and report one integer.'
PREDICTED_PAIRED_TOKENS = 1200.0
ABSTAIN_BAND = [0.25, 0.75]
ZERO_VALUE_POLICY = 'explore'
POLICY_SEED = 9901
CORE_PLANNED = 608


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def old_b2_evidence():
    base = protocol.REPO_ROOT / 'results/phase05b/evidence/b2'
    decisions_path = base / 'decisions.json'
    labels_path = base / 'labels.json'
    return decisions_path, labels_path


def load_legacy_b2():
    """Read-only extraction of old decision_value as fixed_prior_early_stop.

    The historical files are never modified.  The extracted record preserves
    per-candidate observed probe decisions and costs under the renamed
    control name, and includes the old prior-only include map.
    """
    decisions_path, labels_path = old_b2_evidence()
    raw = json.loads(decisions_path.read_text())
    if 'decision_value' not in raw:
        raise ValueError('old decision_value missing')
    old = raw['decision_value']
    fixed = dict(old)
    fixed['strategy'] = 'fixed_prior_early_stop'
    fixed['note'] = ('renamed historical prior-only control; old evidence '
                     'files remain unchanged')
    legacy_prior_only = {c: (c in ('E', 'F')) for c in OLD_IDS}
    out = dict(
        schema='noesis.phase05r.fixed_prior_early_stop.v1',
        source=str(decisions_path.relative_to(protocol.REPO_ROOT)),
        source_sha256=sha256_file(decisions_path),
        fixed_prior_early_stop=fixed,
        legacy_prior_only=legacy_prior_only,
        history_observations={},
    )
    for c in OLD_IDS:
        obs = old.get('decisions', {}).get(c, {}).get('observed', [])
        ds = [d['delta'] for d in obs if 'delta' in d]
        out['history_observations'][c] = dict(
            neg=sum(1 for d in ds if d == -1),
            zero=sum(1 for d in ds if d == 0),
            pos=sum(1 for d in ds if d == 1),
            deltas=ds,
        )
    # Also expose historical label counts for audit (not used as policy input
    # beyond the visible probe observations above).
    if labels_path.exists():
        labels = json.loads(labels_path.read_text()).get('labels', {})
        out['historical_labels'] = {
            c: dict(include=bool(labels[c]['include']),
                    pos=int(labels[c]['pos']), neg=int(labels[c]['neg']),
                    zero=8 - int(labels[c]['pos']) - int(labels[c]['neg']))
            for c in OLD_IDS if c in labels}
    return out


def _bootstrap_indices(n, reps, rng):
    return [[rng.randrange(n) for _ in range(n)] for _ in range(reps)]


def reference_label(deltas, seed=3, reps=2000):
    """Evaluator-only reference label for paired with/without deltas.

    Reports mean and percentile interval (crossing zero => undetermined) and
    the old sign rule (positive net sum => include).
    """
    vals = [d for d in deltas if d is not None]
    missing = len(deltas) - len(vals)
    n = len(vals)
    if not vals:
        return dict(planned=len(deltas), complete=0, missing=missing,
                    mean=None, lo=None, hi=None, mean_decision='undetermined',
                    sign_decision='exclude', delta_sum=None,
                    sign_rule='net sum > 0 includes; ties exclude')
    m = sum(vals) / n
    rng = random.Random(seed)
    boots = []
    for _ in range(reps):
        s = sum(vals[rng.randrange(n)] for _ in range(n))
        boots.append(s / n)
    boots.sort()
    lo = boots[int(0.025 * reps)]
    hi = boots[int(0.975 * reps)]
    if lo > 0:
        md = 'include'
    elif hi < 0:
        md = 'exclude'
    else:
        md = 'undetermined'
    return dict(
        planned=len(deltas), complete=n, missing=missing,
        mean=m, lo=lo, hi=hi, mean_decision=md,
        sign_decision='include' if sum(vals) > 0 else 'exclude',
        delta_sum=sum(vals),
        sign_rule='net sum > 0 includes; ties exclude',
        median=sorted(vals)[n // 2],
        positives=sum(1 for v in vals if v > 0),
        negatives=sum(1 for v in vals if v < 0),
        zeros=sum(1 for v in vals if v == 0),
    )


def _legacy_category(old_id):
    if old_id in ('E', 'F'):
        return 'positive'
    if old_id == 'V5':
        return 'negative'
    return 'neutral'


def _anon_tokens(rng, n):
    out = []
    while len(out) < n:
        t = 'c' + format(rng.randrange(16 ** 6), '06x')
        if t not in out:
            out.append(t)
    return out


def _drift_params(old_params, family, modifier):
    p = dict(old_params)
    if modifier == 'offset':
        p['offset_add'] = old_params['offset_add'] + 3
    elif modifier == 'round':
        p['round_step'] = old_params['round_step'] + 2
    else:
        raise ValueError('candidate cells use offset or round')
    # Ensure the drift actually changes the relevant modifier parameter.
    if p == old_params:
        raise ValueError('drift did not change parameters')
    return p


def _card_text(short_atoms, family, modifier):
    return (f"Rule: {short_atoms['fam:' + family]} then "
            f"{short_atoms['mod:' + modifier]}. Report the integer.")


def _background_prompt(task):
    return f"Rules: {BACKGROUND_TEXT} Task: {task['text']}"


def _candidate_prompt(card_text, task):
    return f"Rules: {card_text} Task: {task['text']}"


def _library_prompt(cards, task):
    joined = ' '.join(cards)
    if joined:
        return f"Rules: {BACKGROUND_TEXT} {joined} Task: {task['text']}"
    return f"Rules: {BACKGROUND_TEXT} Task: {task['text']}"


def _build_world(seed_index, world_seed, run_id, legacy):
    """Build one private world and its public view."""
    worlds_rng = random.Random(f'noesis-05r-r2-build:{world_seed}:{run_id}')
    rng = random.Random(f'noesis-05r-r2-candidates:{world_seed}')
    params = world_r.world_params(world_seed)
    names = world_r._anon_names(world_seed)
    short_atoms = world_r._short_atoms(world_seed, params, names)
    fams = list(world_r.FAMILIES)
    mods = ['offset', 'round']
    cells = [(f, m) for f in fams for m in mods]
    rng.shuffle(cells)
    ids = _anon_tokens(rng, 8)
    # Random hidden mapping from historical ids to anonymous candidates.
    old_ids = list(OLD_IDS)
    rng.shuffle(old_ids)
    tie_keys = [rng.random() for _ in range(8)]
    seen_texts = set()
    private_candidates = {}
    public_candidates = []
    legacy_control = {}
    drift_rng = random.Random(f'noesis-05r-r2-drift:{world_seed}')
    for i, cid in enumerate(ids):
        old_id = old_ids[i]
        fam, mod = cells[i]
        drifted = drift_rng.random() < CHANGE_PROBABILITY
        current_params = (_drift_params(params, fam, mod) if drifted
                          else dict(params))
        tasks = world_r.generate(
            world_seed, [(fam, mod)], 14,
            index_base=8000 + seed_index * 1000 + i * 100,
            seen_texts=seen_texts)
        task_rows = []
        for j, t in enumerate(tasks):
            tp = dict(t)
            tp['params'] = current_params
            tp['answer'] = world_r.answer(
                fam, mod, t['operands'], current_params)
            tp['cell'] = [fam, mod]
            tp['candidate_id'] = cid
            tp['role_index'] = j
            task_rows.append(tp)
        probe_tasks = task_rows[0:4]
        reference_tasks = task_rows[4:12]
        full_tasks = task_rows[12:14]
        hist = legacy['history_observations'][old_id]
        public_candidates.append(dict(
            id=cid, tie_key=tie_keys[i],
            history=dict(neg=hist['neg'], zero=hist['zero'], pos=hist['pos']),
        ))
        legacy_control[cid] = _legacy_category(old_id)
        private_candidates[cid] = dict(
            id=cid, old_id=old_id, cell=[fam, mod],
            current_version=('new' if drifted else 'old'),
            drifted=drifted,
            old_params=params, current_params=current_params,
            card_text=_card_text(short_atoms, fam, mod),
            probe_tasks=probe_tasks,
            reference_tasks=reference_tasks,
            full_tasks=full_tasks,
            reference_deltas=None,
        )
    public_world = dict(
        world_id=f'w{world_seed}',
        world_seed=world_seed,
        candidates=public_candidates,
        cards={cid: private_candidates[cid]['card_text'] for cid in ids},
        background_library=BACKGROUND_TEXT,
        change_probability=CHANGE_PROBABILITY,
        planned_table_calls=192,
        planned_full_eval_calls=96,
        planned_reference_eval_calls=16,
    )
    private_world = dict(
        world_id=f'w{world_seed}', world_seed=world_seed,
        candidates=private_candidates,
        full_tasks=[t for cid in ids
                    for t in private_candidates[cid]['full_tasks']],
        legacy_control=legacy_control,
    )
    return public_world, private_world


def build_protocol(run_id, world_seeds=WORLD_SEEDS, seed=None):
    legacy = load_legacy_b2()
    if seed is not None:
        world_seeds = (seed, seed + 1)
    public_worlds, private_worlds = [], {}
    for idx, ws in enumerate(world_seeds):
        pw, prw = _build_world(idx, ws, run_id, legacy)
        public_worlds.append(pw)
        private_worlds[pw['world_id']] = prw
    proto = dict(
        schema='noesis.phase05r.measurement.protocol.v1',
        study='measurement', run_id=run_id,
        created=protocol.utc_now(),
        model=dict(MODEL_CFG),
        worlds=public_worlds,
        strategies=STRATEGIES,
        budgets=BUDGETS,
        max_probes_per_candidate=MAX_PROBES,
        planned_core_calls=CORE_PLANNED,
        planned_table_calls=384,
        planned_full_eval_calls=192,
        planned_reference_eval_calls=32,
        predicted_paired_tokens=PREDICTED_PAIRED_TOKENS,
        abstain_band=ABSTAIN_BAND,
        zero_value_policy=ZERO_VALUE_POLICY,
        policy_seed=POLICY_SEED,
        change_probability=CHANGE_PROBABILITY,
        background_library=BACKGROUND_TEXT,
        tie_rule='ascending independent tie_key, id final fallback',
        reference_rule=('8 reference pairs/candidate; mean bootstrap interval '
                        '(cross zero=undetermined) primary, old net-sum sign '
                        'rule reported separately; reference labels evaluator-only'),
        cost_rule=('actual precollected response-table build cost reported '
                   'separately from counterfactual per-policy billing; no '
                   'online savings claimed from table replay'),
        legacy_control='renamed fixed_prior_early_stop from old B2 decision_value',
    )
    private = dict(
        schema='noesis.phase05r.measurement.private.v1',
        run_id=run_id, worlds=private_worlds,
        legacy=dict(
            fixed_prior_early_stop=legacy['fixed_prior_early_stop'],
            legacy_prior_only=legacy['legacy_prior_only'],
            source_sha256=legacy['source_sha256'],
        ),
        created=protocol.utc_now(),
    )
    return proto, private


def public_candidates(proto):
    out = {}
    for w in proto['worlds']:
        out[w['world_id']] = w['candidates']
    return out


def public_tasks(proto, private):
    rows = []
    for w in proto['worlds']:
        wid = w['world_id']
        prw = private['worlds'][wid]
        for cid, c in prw['candidates'].items():
            for role, key in (('probe', 'probe_tasks'),
                              ('reference', 'reference_tasks')):
                for t in c[key]:
                    rows.append(dict(
                        world=wid, candidate_id=cid, role=role,
                        task=t['id'], family=t['family'],
                        modifier=t['modifier'], text=t['text']))
        for t in prw['full_tasks']:
            rows.append(dict(
                world=wid, candidate_id=t.get('candidate_id'),
                role='full', task=t['id'], family=t['family'],
                modifier=t['modifier'], text=t['text']))
    return rows


def sanitize_public_row(row):
    """Strip raw answers, provider receipts and hidden mappings."""
    allowed = ['label', 'status', 'http', 'request', 'request_digest',
               'input', 'output', 'cached', 'reasoning', 'model', 'finish',
               'tokens', 'world', 'candidate_id', 'role', 'task', 'side',
               'score', 'with_score', 'without_score', 'delta', 'index',
               'strategy', 'decision', 'means', 'counts', 'library',
               'shared', 'same_library_as', 'reference_library', 'mode',
               'reason', 'step', 'budget', 'probe_task', 'request_digests',
               'token_cost', 'error_type', 'error_code']
    out = {}
    for key in allowed:
        if key in row:
            out[key] = row[key]
    if 'answer' in row:
        ans = row.get('answer')
        out['answer_digest'] = hashlib.sha256(
            str(ans if ans is not None else '').encode()).hexdigest()
    # Remove any raw answer or provider receipt strings if nested.
    blob = json.dumps(out, sort_keys=True)
    if 'cds_' in blob:
        raise ValueError('receipt identifier leaked into public row')
    return out


def paired_world_bootstrap(values, reps=5000, seed=7):
    vals = [v for v in values if v is not None]
    if not vals:
        return dict(mean=None, lo=None, hi=None, n=0, reps=reps)
    rng = random.Random(seed)
    boots = []
    for _ in range(reps):
        sample = [vals[rng.randrange(len(vals))] for _ in vals]
        boots.append(sum(sample) / len(sample))
    boots.sort()
    return dict(mean=sum(vals) / len(vals), lo=boots[int(0.025 * reps)],
                hi=boots[int(0.975 * reps)], n=len(vals), reps=reps,
                values=vals)


def savings_interval(base_tokens, method_tokens, reps=5000, seed=11):
    """Paired whole-world bootstrap on per-world token differences.

    Each input is a mapping world_id -> token total or None if the log cannot
    locate the cost.  Intervals resample worlds after summing per-world real
    token usage; worlds with unlocatable cost are reported unestimable.
    """
    per_world = {}
    unestimable = []
    for wid in sorted(set(base_tokens) | set(method_tokens)):
        b = base_tokens.get(wid)
        m = method_tokens.get(wid)
        if b is None or m is None:
            per_world[wid] = None
            unestimable.append(wid)
        else:
            per_world[wid] = b - m
    vals = [v for wid, v in per_world.items() if v is not None]
    if not vals:
        return dict(per_world=per_world, unestimable_worlds=unestimable,
                    mean=None, lo=None, hi=None, n=0, reps=reps)
    # Resample whole worlds and average their paired savings; sums per world
    # were already computed from real tokens before this resampling.
    rng = random.Random(seed)
    boots = []
    for _ in range(reps):
        sample = [vals[rng.randrange(len(vals))] for _ in vals]
        boots.append(sum(sample) / len(sample))
    boots.sort()
    return dict(
        per_world=per_world, unestimable_worlds=unestimable,
        mean=sum(vals) / len(vals), lo=boots[int(0.025 * reps)],
        hi=boots[int(0.975 * reps)], n=len(vals), reps=reps,
        estimand='mean per-world (base tokens - method tokens)',
        note=('paired whole-world bootstrap after per-world token sums; '
              'counterfactual replay billing, not online savings'),
    )


# ---------------------------------------------------------------------------
# Jobs and live collection


def _task_score(task, answer):
    if answer is None:
        return None
    try:
        x = int(str(answer).strip())
    except (ValueError, TypeError, AttributeError):
        return 0
    return int(x == task['answer'])


def _table_jobs(proto, private):
    jobs = []
    meta_by_label = {}
    for w in proto['worlds']:
        wid = w['world_id']
        prw = private['worlds'][wid]
        cards = w['cards']
        for pc in w['candidates']:
            cid = pc['id']
            c = prw['candidates'][cid]
            for role, key in (('probe', 'probe_tasks'),
                              ('reference', 'reference_tasks')):
                for idx, t in enumerate(c[key]):
                    p_without = _background_prompt(t)
                    p_with = _candidate_prompt(cards[cid], t)
                    base_label = f'meas:{wid}:{role}:{cid}:{t["id"]}'
                    for side, prompt in (('without', p_without),
                                         ('with', p_with)):
                        label = base_label + ':' + side
                        if len(prompt.encode()) > 2048:
                            raise ValueError('table prompt exceeds 2048 bytes')
                        m = dict(world=wid, candidate_id=cid, role=role,
                                 task=t['id'], index=idx, side=side,
                                 card=cid,
                                 prompt_bytes=len(prompt.encode()))
                        jobs.append(dict(label=label, prompt=prompt, meta=m))
                        meta_by_label[label] = m
    return jobs, meta_by_label


def _full_jobs(proto, private, libraries, world_full_rows):
    """Create full-library eval jobs for each strategy + reference."""
    jobs = []
    for w in proto['worlds']:
        wid = w['world_id']
        prw = private['worlds'][wid]
        cards = w['cards']
        for role, lib_map in libraries.items():
            for lib_name, lib_ids in sorted(lib_map.items()):
                lib_cards = [cards[cid] for cid in sorted(lib_ids)]
                for t in prw['full_tasks']:
                    prompt = _library_prompt(lib_cards, t)
                    if len(prompt.encode()) > 2048:
                        raise ValueError('full prompt exceeds 2048 bytes')
                    label = f'meas:{wid}:full:{lib_name}:{t["id"]}'
                    jobs.append(dict(
                        label=label, prompt=prompt,
                        meta=dict(world=wid, role='full', library=lib_name,
                                  task=t['id'], library_ids=sorted(lib_ids),
                                  prompt_bytes=len(prompt.encode()))))
    return jobs


def _prompt_replay_check(proto):
    return protocol.digest(proto)


def _run_jobs_with_one_retry(sched, jobs):
    """Run jobs and retry each failed label at most once (preserved failures).

    Returns rows aligned with jobs.  Raises if any job remains unresolved so
    analysis artifacts are never written from an incomplete table.
    """
    rows = sched.run_jobs(jobs, workers=8)
    by_label = {j['label']: j for j in jobs}
    still = []
    for i, row in enumerate(rows):
        if row.get('status') == 'ok':
            continue
        label = jobs[i]['label']
        retried = sched.call(label, by_label[label]['prompt'],
                             by_label[label].get('meta'), retry_failed=True)
        rows[i] = retried
        if retried.get('status') != 'ok':
            still.append(label)
    if still:
        raise RuntimeError('unresolved jobs after one safe retry: ' +
                           ','.join(still))
    return rows


def plan(run_id, seed=None, study='measurement'):
    if study != 'measurement':
        raise ValueError('plan supports measurement')
    proto, private = build_protocol(run_id, seed=seed)
    folder = protocol.public_run_dir(run_id)
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / 'protocol.json'
    if p.exists():
        existing = protocol.read_json(p)
        if existing != proto:
            raise RuntimeError('protocol drift for existing run_id')
    else:
        protocol.write_json(p, proto)
    private_dir = protocol.private_run_dir('measurement', run_id)
    ppath = private_dir / 'worlds_private.json'
    if ppath.exists():
        existing = protocol.read_json(ppath)
        if existing != private:
            # created timestamp may differ across replan; require same worlds
            if existing.get('worlds') != private.get('worlds'):
                raise RuntimeError('private world drift for existing run_id')
    else:
        protocol.write_json(ppath, private)
        try:
            ppath.chmod(0o600)
        except OSError:
            pass
    protocol.write_json(folder / 'plan.json', dict(
        run_id=run_id, study='measurement',
        protocol_hash=protocol.digest(proto),
        locked_at=proto['created'],
        model=proto['model'],
        planned_core_calls=CORE_PLANNED,
        worlds=[dict(world_id=w['world_id'], candidates=len(w['candidates']),
                     planned_table_calls=w['planned_table_calls'],
                     planned_full_eval_calls=w['planned_full_eval_calls'],
                     planned_reference_eval_calls=w['planned_reference_eval_calls'])
                for w in proto['worlds']],
        strategies=STRATEGIES, budgets=BUDGETS,
        reference_rule=proto['reference_rule'],
        cost_rule=proto['cost_rule'],
    ))
    protocol.write_json(folder / 'tasks_public.json', public_tasks(proto, private))
    print(json.dumps(dict(run_id=run_id, study='measurement',
                          planned_core_calls=CORE_PLANNED,
                          protocol_hash=protocol.digest(proto),
                          worlds=[w['world_id'] for w in proto['worlds']]),
                     sort_keys=True))
    return 0


def _load_private(run_id, proto):
    private_dir = protocol.private_run_dir('measurement', run_id)
    path = private_dir / 'worlds_private.json'
    if not path.exists():
        raise RuntimeError('private worlds missing for ' + run_id)
    return protocol.read_json(path), private_dir


def _simulate_world(proto, private, world, probe_table):
    """Run all strategies with prefix checkpoints using revealed evidence only.

    probe_table maps candidate id -> list of four private probe rows with
    delta, with/without tokens and request digests.  Policies never see
    reference deltas or the full table.
    """
    wid = world['world_id']
    prw = private['worlds'][wid]
    public_by_id = {c['id']: c for c in world['candidates']}
    legacy_prior = prw['legacy_control']
    traces = {}
    for strat in STRATEGIES:
        base_candidates = [dict(
            id=c['id'], tie_key=c['tie_key'],
            history=dict(c['history']), revealed=[])
            for c in sorted(world['candidates'], key=lambda x: x['id'])]
        state = dict(
            strategy=strat, world=wid, budget_total=MAX_PROBES * 8,
            remaining_budget=MAX_PROBES * 8, step=0,
            candidates=base_candidates,
            predicted_paired_tokens=proto['predicted_paired_tokens'],
            seed=proto['policy_seed'], abstain_band=proto['abstain_band'],
            zero_value_policy=proto['zero_value_policy'],
            tie_rule=proto['tie_rule'],
        )
        if strat == 'fixed_prior_early_stop':
            state['legacy_prior'] = legacy_prior
        # Clone helper: policy receives only state (no table object).
        def clone_pred(st):
            return dict(st, candidates=[dict(
                c, history=dict(c['history']), revealed=list(c['revealed']))
                for c in st['candidates']])
        raw_states = [clone_pred(state)]
        actions = []
        step_logs = []
        for step in range(MAX_PROBES * 8):
            st_for_policy = clone_pred(state)
            decision = policy.choose_action(st_for_policy)
            log = dict(
                world=wid, strategy=strat, step=step,
                remaining_budget=state['remaining_budget'],
                action=decision['action'], mode=decision['mode'],
                reason=decision['reason'],
                options=decision['options'],
                counts={c['id']: policy.observed_counts(c)
                        for c in state['candidates']},
            )
            if decision['action'] == 'stop':
                log['event'] = 'stop'
                step_logs.append(log)
                break
            cid = decision['action']
            c_state = next(c for c in state['candidates'] if c['id'] == cid)
            idx = len(c_state['revealed'])
            if idx >= MAX_PROBES:
                raise RuntimeError('policy exceeded probe cap')
            row = probe_table[wid][cid]['probes'][idx]
            if row.get('delta') is None:
                log['event'] = 'missing_probe_outcome'
                step_logs.append(log)
                break
            c_state['revealed'].append(row['delta'])
            state['remaining_budget'] -= 1
            state['step'] += 1
            log.update(event='reveal', candidate_id=cid, probe_index=idx,
                       probe_task=row['task'], delta=row['delta'],
                       request_digests=row['request_digests'],
                       token_cost=row['tokens'])
            step_logs.append(log)
            actions.append(dict(candidate_id=cid, index=idx,
                                delta=row['delta'], task=row['task'],
                                request_digests=row['request_digests'],
                                tokens=row['tokens']))
            raw_states.append(clone_pred(state))
        # Prefix states at locked pair budgets.  Use first b actions (or all
        # actions if stopped) to keep the exact trajectory prefix.
        prefix = {}
        for b in BUDGETS:
            st = state
            # Rebuild from base candidates with the first min(b, len(actions))
            # revealed observations, preserving history and tie keys.
            cands = []
            remaining_reveals = actions[:min(b, len(actions))]
            by_cid = defaultdict(list)
            for a in remaining_reveals:
                by_cid[a['candidate_id']].append(a['delta'])
            for c in sorted(world['candidates'], key=lambda x: x['id']):
                cands.append(dict(
                    id=c['id'], tie_key=c['tie_key'],
                    history=dict(c['history']),
                    revealed=list(by_cid[c['id']])))
            pst = dict(state, candidates=cands, step=len(remaining_reveals),
                       remaining_budget=MAX_PROBES * 8 - len(remaining_reveals))
            if strat == 'fixed_prior_early_stop':
                pst['legacy_prior'] = legacy_prior
            dec = policy.decide_final(pst)
            prefix[str(b)] = dict(
                step=len(remaining_reveals),
                decisions=dec,
                unique_probe_candidates=sum(
                    1 for c in cands if c['revealed']),
                zero_probe_candidates=sum(
                    1 for c in cands if not c['revealed']),
                revealed_total=len(remaining_reveals),
                actions=actions[:len(remaining_reveals)],
            )
        traces[strat] = dict(
            strategy=strat, world=wid,
            steps=step_logs,
            actions=actions,
            stopped_early=len(actions) < MAX_PROBES * 8,
            prefix=prefix,
        )
    return traces


def _reference_labels(proto, private, reference_table):
    labs = {}
    for w in proto['worlds']:
        wid = w['world_id']
        labs[wid] = {}
        for c in w['candidates']:
            cid = c['id']
            deltas = reference_table[wid][cid]['reference_deltas']
            labs[wid][cid] = reference_label(
                deltas, seed=(w.get('world_seed', 0) + 17))
            # Store evaluator-only label in private copy later.
    return labs


def _decision_metrics(proto, private, labs, traces):
    """Compute per-method/budget/world metrics from prefix decisions."""
    out = {}
    for w in proto['worlds']:
        wid = w['world_id']
        world_res = {}
        # prior_only decisions at budget 0 (zero probes)
        prior_dec = traces[wid]['prior_only']['prefix']['0']['decisions'] \
            if wid in traces else None
        for strat in STRATEGIES:
            tr = traces[wid][strat]
            for b in BUDGETS:
                pref = tr['prefix'][str(b)]
                dec = pref['decisions']
                refs = {}
                correct_interval = 0
                correct_sign = 0
                corrections = 0
                broken = 0
                abstentions = 0
                zero_probes = 0
                for cid, lab in labs[wid].items():
                    ref_state = lab['mean_decision']
                    ref_sign = lab['sign_decision'] == 'include'
                    d = dec[cid]['decision']
                    if d == 'abstain':
                        abstentions += 1
                        pred_interval = 'undetermined'
                    else:
                        pred_interval = d
                    if pred_interval == ref_state:
                        correct_interval += 1
                    pred_sign = d == 'include'
                    if pred_sign == ref_sign:
                        correct_sign += 1
                    prior_d = prior_dec[cid]['decision']
                    prior_sign = prior_d == 'include'
                    prior_correct_sign = prior_sign == ref_sign
                    method_correct_sign = pred_sign == ref_sign
                    if not prior_correct_sign and method_correct_sign:
                        corrections += 1
                    if prior_correct_sign and not method_correct_sign:
                        broken += 1
                    if dec[cid]['probes'] == 0:
                        zero_probes += 1
                    refs[cid] = dict(
                        ref_interval=ref_state, ref_sign_include=ref_sign,
                        sign_decision=lab['sign_decision'])
                n = len(labs[wid])
                include_n = sum(1 for cid in dec
                                if dec[cid]['decision'] == 'include')
                exclude_n = sum(1 for cid in dec
                                if dec[cid]['decision'] == 'exclude')
                abstain_n = abstentions
                answered = n - abstain_n
                answered_correct = sum(
                    1 for cid in dec
                    if dec[cid]['decision'] != 'abstain' and
                    dec[cid]['decision'] == labs[wid][cid]['mean_decision'])
                prior_correct_fraction = sum(
                    1 for cid, lab in labs[wid].items()
                    if (prior_dec[cid]['decision'] == 'include') ==
                    (lab['sign_decision'] == 'include')) / n
                # Probe token cost from revealed actions (counterfactual
                # billing of actual precollected rows).
                tokens_world = 0
                unest = False
                for a in pref['actions']:
                    if a.get('tokens') is None:
                        unest = True
                    else:
                        tokens_world += a['tokens']
                # Full-library reference labels and method decisions.
                world_res.setdefault(str(b), {})[strat] = dict(
                    accuracy_interval=correct_interval / n,
                    accuracy_sign=correct_sign / n,
                    decision_counts=dict(include=include_n,
                                         exclude=exclude_n,
                                         abstain=abstain_n),
                    answered_fraction=answered / n,
                    accuracy_interval_on_answered=(
                        answered_correct / answered if answered else None),
                    corrections_vs_prior_only=corrections,
                    broken_vs_prior_only=broken,
                    abstentions=abstentions,
                    zero_probe_candidates=zero_probes,
                    prior_already_correct_fraction=prior_correct_fraction,
                    probe_pairs=pref['revealed_total'],
                    probe_tokens=None if unest else tokens_world,
                    probe_cost_unestimable=unest,
                    decisions={cid: dec[cid]['decision'] for cid in dec},
                    reference_decisions=refs,
                )
        out[wid] = world_res
    return out


def collect(run_id, mode='live', resume=False, study=None):
    if study not in (None, 'measurement'):
        raise ValueError('collect supports measurement')
    folder = protocol.public_run_dir(run_id)
    proto = protocol.read_json(folder / 'protocol.json')
    private, private_dir = _load_private(run_id, proto)
    # Precheck table and full prompt bounds and task isolation before live.
    table_jobs, _ = _table_jobs(proto, private)
    if len(table_jobs) != 384:
        raise RuntimeError(f'table job count {len(table_jobs)} != 384')
    sched = live.LiveScheduler(
        private_dir, proto, proto['model'], max_requests=720,
        max_tokens=2_000_000, mode=mode, resume=resume)
    table_rows = _run_jobs_with_one_retry(sched, table_jobs)
    # Build private table from rows; use request order mapping.
    table_by_label = {j['label']: r for j, r in zip(table_jobs, table_rows)}
    probe_table = {}
    reference_table = {}
    public_probe_rows = []
    for w in proto['worlds']:
        wid = w['world_id']
        prw = private['worlds'][wid]
        probe_table[wid] = {}
        reference_table[wid] = {}
        for pc in w['candidates']:
            cid = pc['id']
            c = prw['candidates'][cid]
            probes = []
            for idx, t in enumerate(c['probe_tasks']):
                base = f'meas:{wid}:probe:{cid}:{t["id"]}'
                rw = table_by_label[base + ':without']
                rwi = table_by_label[base + ':with']
                sw = (_task_score(t, rw.get('answer'))
                      if rw.get('status') == 'ok' else None)
                swi = (_task_score(t, rwi.get('answer'))
                       if rwi.get('status') == 'ok' else None)
                delta = (swi - sw) if sw is not None and swi is not None else None
                tokens = (None if rw.get('input') is None or rwi.get('input') is None
                          else int((rw.get('input') or 0) + (rw.get('output') or 0) +
                                   (rwi.get('input') or 0) + (rwi.get('output') or 0)))
                row = dict(
                    world=wid, candidate_id=cid, task=t['id'], index=idx,
                    delta=delta, with_score=swi, without_score=sw,
                    request_digests=[rw.get('request'), rwi.get('request')],
                    tokens=tokens,
                    statuses=[rw.get('status'), rwi.get('status')],
                )
                probes.append(row)
                public_probe_rows.append(sanitize_public_row(dict(
                    label=base, world=wid, candidate_id=cid, role='probe',
                    task=t['id'], index=idx, side='pair', delta=delta,
                    with_score=swi, without_score=sw,
                    request_digests=[rw.get('request'), rwi.get('request')],
                    token_cost=tokens,
                    status='ok' if delta is not None else 'incomplete',
                    input=(rw.get('input') or 0) + (rwi.get('input') or 0),
                    output=(rw.get('output') or 0) + (rwi.get('output') or 0),
                )))
            probe_table[wid][cid] = dict(probes=probes)
            ref_deltas = []
            ref_rows = []
            for idx, t in enumerate(c['reference_tasks']):
                base = f'meas:{wid}:reference:{cid}:{t["id"]}'
                rw = table_by_label[base + ':without']
                rwi = table_by_label[base + ':with']
                sw = (_task_score(t, rw.get('answer'))
                      if rw.get('status') == 'ok' else None)
                swi = (_task_score(t, rwi.get('answer'))
                       if rwi.get('status') == 'ok' else None)
                delta = (swi - sw) if sw is not None and swi is not None else None
                ref_deltas.append(delta)
                ref_rows.append(dict(
                    task=t['id'], index=idx, delta=delta,
                    with_score=swi, without_score=sw,
                    request_digests=[rw.get('request'), rwi.get('request')],
                    statuses=[rw.get('status'), rwi.get('status')],
                ))
            reference_table[wid][cid] = dict(
                reference_deltas=ref_deltas, reference_rows=ref_rows)
    # Save private reference table before policy simulation.
    protocol.write_json(private_dir / 'response_table_private.json', dict(
        run_id=run_id, mode=mode, probe_table=probe_table,
        reference_table=reference_table,
    ))
    # Simulate policies from probe table only.
    traces = {}
    for w in proto['worlds']:
        wid = w['world_id']
        traces[wid] = _simulate_world(proto, private, w, probe_table)
    labs = _reference_labels(proto, private, reference_table)
    metrics = _decision_metrics(proto, private, labs, traces)
    # Determine final libraries at budget 32 and reference library.
    final_libraries = {}
    reference_libraries = {}
    for w in proto['worlds']:
        wid = w['world_id']
        final_libraries[wid] = {}
        for strat in STRATEGIES:
            dec = traces[wid][strat]['prefix']['32']['decisions']
            final_libraries[wid][strat] = sorted(
                cid for cid in dec if dec[cid]['decision'] == 'include')
        reference_libraries[wid] = sorted(
            cid for cid in labs[wid]
            if labs[wid][cid]['mean_decision'] == 'include')
    # Full library eval jobs: 6 strategies + reference per world.
    full_jobs = []
    for w in proto['worlds']:
        wid = w['world_id']
        prw = private['worlds'][wid]
        cards = w['cards']
        libs = dict(final_libraries[wid])
        libs['reference'] = reference_libraries[wid]
        for lib_name, lib_ids in sorted(libs.items()):
            lib_cards = [cards[cid] for cid in sorted(lib_ids)]
            libsig = hashlib.sha256(
                ','.join(sorted(lib_ids)).encode()).hexdigest()[:8]
            for t in prw['full_tasks']:
                prompt = _library_prompt(lib_cards, t)
                if len(prompt.encode()) > 2048:
                    raise ValueError('full prompt exceeds 2048 bytes')
                full_jobs.append(dict(
                    label=f'meas:{wid}:full:{lib_name}:{libsig}:{t["id"]}',
                    prompt=prompt,
                    meta=dict(world=wid, role='full', library=lib_name,
                              task=t['id'], library_ids=sorted(lib_ids),
                              library_sig=libsig,
                              prompt_bytes=len(prompt.encode()))))
    if len(full_jobs) != 224:
        raise RuntimeError(f'full job count {len(full_jobs)} != 224')
    full_results = _run_jobs_with_one_retry(sched, full_jobs)
    full_rows = []
    for job, row in zip(full_jobs, full_results):
        wid = job['meta']['world']
        prw = private['worlds'][wid]
        t = next(x for x in prw['full_tasks'] if x['id'] == job['meta']['task'])
        score = (_task_score(t, row.get('answer'))
                 if row.get('status') == 'ok' else None)
        lib_name = job['meta']['library']
        lib_ids = job['meta']['library_ids']
        same_as = None
        # Record explicit sharing: identical selected library sets.
        for other in sorted(set(STRATEGIES) - ({lib_name} if lib_name in STRATEGIES else set())):
            if final_libraries[wid].get(other) == lib_ids and lib_name != other:
                same_as = other
                break
        if lib_name != 'reference' and lib_ids == reference_libraries[wid]:
            same_as = 'reference' if same_as is None else same_as + ',reference'
        full_rows.append(dict(
            world=wid, role='full', library=lib_name, library_ids=lib_ids,
            reference_library=reference_libraries[wid],
            task=t['id'], score=score, status=row.get('status'),
            request_digest=row.get('request'),
            answer_digest=hashlib.sha256(
                str(row.get('answer') if row.get('answer') is not None else '').encode()).hexdigest(),
            input=row.get('input'), output=row.get('output'),
            shared=bool(row.get('shared')), same_library_as=same_as,
        ))
    # Full-library loss/accuracy per world/method vs reference library.
    full_summary = {}
    for w in proto['worlds']:
        wid = w['world_id']
        rows_w = [r for r in full_rows if r['world'] == wid]
        ref_rows = [r for r in rows_w if r['library'] == 'reference']
        ref_rate = (mean([r['score'] for r in ref_rows if r['score'] is not None])
                    if any(r['score'] is not None for r in ref_rows) else None)
        full_summary[wid] = {}
        for strat in STRATEGIES:
            mr = [r for r in rows_w if r['library'] == strat]
            rate = (mean([r['score'] for r in mr if r['score'] is not None])
                    if any(r['score'] is not None for r in mr) else None)
            loss = ((ref_rate - rate) if ref_rate is not None and rate is not None
                    else None)
            same_ref = final_libraries[wid][strat] == reference_libraries[wid]
            unique_mr = {}
        for r in mr:
            if r.get('score') is not None:
                unique_mr.setdefault(r.get('request_digest') or
                                     r.get('answer_digest'), r)
        full_summary[wid][strat] = dict(
                library=final_libraries[wid][strat],
                reference_library=reference_libraries[wid],
                same_as_reference_library=same_ref,
                pass_rate=rate, reference_pass_rate=ref_rate,
                loss_vs_reference=loss,
                rows=len(mr),
                unique_calls=len(unique_mr),
                shared_rows=sum(1 for r in mr if r.get('shared')),
                action_tokens=sum((r.get('input') or 0) +
                                  (r.get('output') or 0) for r in mr),
                unique_tokens=sum((r.get('input') or 0) +
                                  (r.get('output') or 0)
                                  for r in unique_mr.values()),
                input=sum((r.get('input') or 0) for r in mr),
                output=sum((r.get('output') or 0) for r in mr),
            )
        ref_mr = [r for r in ref_rows]
        ref_unique = {}
        for r in ref_mr:
            if r.get('score') is not None:
                ref_unique.setdefault(r.get('request_digest') or
                                      r.get('answer_digest'), r)
        full_summary[wid]['reference'] = dict(
            library=reference_libraries[wid], pass_rate=ref_rate,
            rows=len(ref_mr), unique_calls=len(ref_unique),
            action_tokens=sum((r.get('input') or 0) +
                              (r.get('output') or 0) for r in ref_mr),
            unique_tokens=sum((r.get('input') or 0) +
                              (r.get('output') or 0)
                              for r in ref_unique.values()),
            input=sum((r.get('input') or 0) for r in ref_mr),
            output=sum((r.get('output') or 0) for r in ref_mr),
        )
    # Private labels and auxiliary records.
    protocol.write_json(private_dir / 'reference_labels.json', labs)
    protocol.write_json(private_dir / 'traces_private.json', traces)
    protocol.write_json(private_dir / 'metrics_private.json', metrics)
    # Preserve scheduler attempt history and failures.
    protocol.write_json(private_dir / 'attempts_sanitized.json', [
        live.sanitize_row(r, fields=['label', 'status', 'http', 'request',
                                     'response', 'receipt', 'input', 'output',
                                     'cached', 'reasoning', 'model', 'finish',
                                     'answer_digest', 'tokens', 'error_type',
                                     'error_code', 'startMs', 'endMs', 'shared'])
        for r in sched.attempt_history()])
    protocol.write_json(private_dir / 'attempts_latest_sanitized.json', [
        live.sanitize_row(r) for r in sched.attempts()])
    ok_labels = {r['label'] for r in sched.attempts()
                 if r.get('status') == 'ok'}
    unresolved = [r for r in sched.failures
                  if r.get('label') not in ok_labels]
    protocol.write_json(private_dir / 'failures.json', [
        live.sanitize_row(r, fields=['label', 'status', 'request', 'error_type',
                                     'error_code', 'startMs', 'endMs', 'http'])
        for r in unresolved])
    protocol.write_json(private_dir / 'raw_answers.json', [
        dict(label=r['label'], answer=r.get('answer'),
             receipt=r.get('receipt'), request=r.get('request'))
        for r in sched.attempts()])
    # Cost accounting: actual build cost vs per-method counterfactual billing.
    actual_costs = sched.costs()
    table_unique = {}
    for r in table_rows:
        if r.get('status') == 'ok':
            key = r.get('receipt') or r.get('request')
            table_unique.setdefault(key, r)
    full_unique = {}
    for r in full_results:
        if r.get('status') == 'ok':
            key = r.get('receipt') or r.get('request')
            full_unique.setdefault(key, r)
    actual_table_costs = dict(
        provider_calls=len(table_unique),
        input=sum((r.get('input') or 0) for r in table_unique.values()),
        output=sum((r.get('output') or 0) for r in table_unique.values()),
        tokens=sum(((r.get('input') or 0) + (r.get('output') or 0))
                   for r in table_unique.values()),
        action_rows=len(table_rows),
        failed=sum(1 for r in table_rows if r.get('status') != 'ok'),
    )
    actual_full_costs = dict(
        provider_calls=len(full_unique),
        input=sum((r.get('input') or 0) for r in full_unique.values()),
        output=sum((r.get('output') or 0) for r in full_unique.values()),
        tokens=sum(((r.get('input') or 0) + (r.get('output') or 0))
                   for r in full_unique.values()),
        action_rows=len(full_results),
        failed=sum(1 for r in full_results if r.get('status') != 'ok'),
    )
    # Counterfactual token cost per strategy budget per world.
    per_world_full_table_tokens = {}
    for w in proto['worlds']:
        wid = w['world_id']
        # Full probe table cost = all four probe pair tokens *all candidates.
        tokens = 0
        for cid in probe_table[wid]:
            for row in probe_table[wid][cid]['probes']:
                if row['tokens'] is None:
                    tokens = None
                    break
                tokens += row['tokens']
            if tokens is None:
                break
        per_world_full_table_tokens[wid] = tokens
    savings = {}
    counterfactual = {}
    for strat in STRATEGIES:
        counterfactual[strat] = {}
        for b in BUDGETS:
            toks = {}
            probe_pairs = {}
            for w in proto['worlds']:
                wid = w['world_id']
                m = metrics[wid][str(b)][strat]
                toks[wid] = m['probe_tokens']
                probe_pairs[wid] = m['probe_pairs']
            sv = savings_interval(per_world_full_table_tokens, toks)
            savings[f'{strat}:{b}'] = sv
            counterfactual[strat][str(b)] = dict(
                probe_tokens=toks, probe_pairs=probe_pairs,
                savings_vs_full_probe_table=sv)
    # Public artifacts (sanitized; no raw answers or receipts).
    protocol.write_json(folder / 'probe_table_public.json', dict(
        run_id=run_id, rows=public_probe_rows,
        note='probe pair rows only; reference labels are evaluator-only'))
    public_traces = {}
    for wid, by_strat in traces.items():
        public_traces[wid] = {}
        for strat, tr in by_strat.items():
            public_traces[wid][strat] = dict(
                strategy=strat, world=wid,
                steps=tr['steps'], actions=tr['actions'],
                stopped_early=tr['stopped_early'])
    protocol.write_json(folder / 'trajectory.json', dict(
        run_id=run_id, worlds=public_traces,
        note=('full ordered options and reasons per step; no hidden versions, '
              'reference labels or raw answers')))
    public_metrics = {}
    for wid, by_b in metrics.items():
        public_metrics[wid] = {}
        for b, by_s in by_b.items():
            public_metrics[wid][b] = {}
            for strat, m in by_s.items():
                # Keep aggregate measures and decisions; reference labels are
                # retained in private only.
                pm = {k: v for k, v in m.items()
                      if k not in ('reference_decisions',)}
                public_metrics[wid][b][strat] = pm
    protocol.write_json(folder / 'metrics.json', dict(
        run_id=run_id, metrics=public_metrics,
        full_library=full_summary,
        note=('reference labels/raw deltas remain private; metrics derived '
              'from evaluator labels')))
    costs = dict(
        actual_scheduler=actual_costs,
        actual_table_build=actual_table_costs,
        actual_full_eval=actual_full_costs,
        per_world_full_probe_table_tokens=per_world_full_table_tokens,
        counterfactual_billing=counterfactual,
        savings=savings,
        online_savings=None,
        note=('actual build costs separate from counterfactual per-policy '
              'billing; replay savings are not online savings'),
    )
    protocol.write_json(folder / 'costs.json', costs)
    protocol.write_json(folder / 'deployment_rows.json', dict(
        run_id=run_id, rows=full_rows,
        libraries=dict(
            final={wid: final_libraries[wid] for wid in final_libraries},
            reference=reference_libraries),
    ))
    # Selection/correction report summary.
    summary = _summarise(proto, metrics, full_summary, savings)
    protocol.write_json(folder / 'summary.json', summary)
    protocol.write_json(folder / 'collect.json', dict(
        run_id=run_id, mode=mode, costs=costs,
        planned_table_jobs=len(table_jobs), planned_full_jobs=len(full_jobs),
        planned_core_calls=CORE_PLANNED,
        probe_rows=len(public_probe_rows),
        deployment_rows=len(full_rows),
    ))
    print(json.dumps(dict(
        run_id=run_id, mode=mode,
        table_jobs=len(table_jobs), full_jobs=len(full_jobs),
        costs=actual_costs,
        full_library=full_summary,
    ), sort_keys=True))
    return 0


def _summarise(proto, metrics, full_summary, savings):
    out = dict(
        schema='noesis.phase05r.measurement.summary.v1',
        worlds={},
        strategies=STRATEGIES, budgets=BUDGETS,
        note=('R2-DEV engineering pilot; precollected response table replay '
              'is not an online confirmatory run.'),
    )
    for w in proto['worlds']:
        wid = w['world_id']
        out['worlds'][wid] = {}
        for b in BUDGETS:
            out['worlds'][wid][str(b)] = {}
            for strat in STRATEGIES:
                m = metrics[wid][str(b)][strat]
                out['worlds'][wid][str(b)][strat] = {
                    k: m[k] for k in (
                        'accuracy_interval', 'accuracy_sign',
                        'corrections_vs_prior_only',
                        'broken_vs_prior_only', 'abstentions',
                        'zero_probe_candidates',
                        'prior_already_correct_fraction',
                        'probe_pairs', 'probe_tokens',
                        'probe_cost_unestimable')}
        out['worlds'][wid]['full_library'] = full_summary[wid]
    # Aggregate cross-world means for each method/budget and savings.
    agg = {}
    for strat in STRATEGIES:
        agg[strat] = {}
        for b in BUDGETS:
            vals = [metrics[w['world_id']][str(b)][strat] for w in proto['worlds']]
            answered_vals = [x['accuracy_interval_on_answered'] for x in vals]
            agg[strat][str(b)] = dict(
                accuracy_interval=mean(x['accuracy_interval'] for x in vals),
                accuracy_sign=mean(x['accuracy_sign'] for x in vals),
                accuracy_interval_on_answered=(
                    mean(a for a in answered_vals if a is not None)
                    if any(a is not None for a in answered_vals) else None),
                corrections_vs_prior_only=sum(x['corrections_vs_prior_only'] for x in vals),
                broken_vs_prior_only=sum(x['broken_vs_prior_only'] for x in vals),
                abstentions=sum(x['abstentions'] for x in vals),
                zero_probe_candidates=sum(x['zero_probe_candidates'] for x in vals),
                prior_already_correct_fraction=mean(
                    x['prior_already_correct_fraction'] for x in vals),
                probe_pairs=sum(x['probe_pairs'] for x in vals),
                probe_tokens=(None if any(x['probe_tokens'] is None for x in vals)
                              else sum(x['probe_tokens'] for x in vals)),
            )
    out['aggregate'] = agg
    out['savings'] = savings
    full_agg = {}
    for strat in list(STRATEGIES) + ['reference']:
        losses = []
        rates = []
        for w in proto['worlds']:
            fs = full_summary[w['world_id']].get(strat)
            if not fs:
                continue
            if fs.get('pass_rate') is not None:
                rates.append(fs['pass_rate'])
            if fs.get('loss_vs_reference') is not None:
                losses.append(fs['loss_vs_reference'])
        full_agg[strat] = dict(
            mean_pass_rate=(mean(rates) if rates else None),
            mean_loss_vs_reference=(mean(losses) if losses else None),
            worlds_with_loss=len(losses),
        )
    out['full_library_aggregate'] = full_agg
    return out



def retry_failed(run_id, study=None):
    """One safe retry per preserved failure, never duplicating successful calls."""
    if study not in (None, 'measurement'):
        raise ValueError('retry supports measurement')
    folder = protocol.public_run_dir(run_id)
    proto = protocol.read_json(folder / 'protocol.json')
    private, private_dir = _load_private(run_id, proto)
    failed_doc = protocol.read_json(private_dir / 'failures.json')
    failed = [r for r in failed_doc if r.get('status') != 'ok']
    if not failed:
        print(json.dumps(dict(run_id=run_id, retried=0, unresolved=0)))
        return 0
    jobs, _ = _table_jobs(proto, private)
    prompt_by_label = {j['label']: j['prompt'] for j in jobs}
    sched = live.LiveScheduler(
        private_dir, proto, proto['model'], max_requests=720,
        max_tokens=2_000_000, mode='live', resume=True)
    done, still = [], []
    for row in failed:
        label = row['label']
        if label not in prompt_by_label:
            raise RuntimeError('failed label not a table job: ' + label)
        res = sched.call(label, prompt_by_label[label], retry_failed=True)
        if res.get('status') == 'ok':
            done.append(label)
        else:
            still.append(label)
    # Preserve failures that remain unresolved; history stays append-only.
    ok_labels = {r['label'] for r in sched.attempts()
                 if r.get('status') == 'ok'}
    unresolved = [r for r in sched.failures
                  if r.get('label') not in ok_labels]
    protocol.write_json(private_dir / 'failures.json', [
        live.sanitize_row(r, fields=['label', 'status', 'request', 'error_type',
                                     'error_code', 'startMs', 'endMs', 'http'])
        for r in unresolved])
    result = dict(run_id=run_id, retried=len(failed), resolved=len(done),
                  unresolved=len(still), resolved_labels=done,
                  unresolved_labels=still, max_retries_per_failure=1)
    protocol.write_json(folder / 'retry.json', result)
    print(json.dumps(result, sort_keys=True))
    return 0 if not still else 1

def verify(run_id, study=None):
    if study not in (None, 'measurement'):
        raise ValueError('verify supports measurement')
    folder = protocol.public_run_dir(run_id)
    proto = protocol.read_json(folder / 'protocol.json')
    private, private_dir = _load_private(run_id, proto)
    errors = []
    # 1) Task isolation and no answer leakage in public tasks.
    tasks_public = protocol.read_json(folder / 'tasks_public.json')
    pt_blob = json.dumps(tasks_public, sort_keys=True)
    if '"answer"' in pt_blob or 'current_version' in pt_blob:
        errors.append('public tasks leak answers/current version')
    seen_task_keys = {}
    unique_texts = {}
    for w in proto['worlds']:
        wid = w['world_id']
        prw = private['worlds'][wid]
        all_tasks = []
        for cid, c in prw['candidates'].items():
            if len(c['probe_tasks']) != 4 or len(c['reference_tasks']) != 8 or \
                    len(c['full_tasks']) != 2:
                errors.append('wrong task counts ' + cid)
            ts = c['probe_tasks'] + c['reference_tasks'] + c['full_tasks']
            texts = [t['text'] for t in ts]
            if len(texts) != len(set(texts)):
                errors.append('duplicate task text in candidate ' + cid)
            for t in ts:
                if t['id'] in seen_task_keys:
                    errors.append('duplicate task id ' + t['id'])
                seen_task_keys[t['id']] = wid
            all_tasks.extend(ts)
        fids = [t['id'] for t in prw['full_tasks']]
        if len(fids) != 16 or len(set(fids)) != 16:
            errors.append('world full task isolation failed ' + wid)
        if set(fids) - set(t['id'] for t in all_tasks):
            errors.append('full task outside candidate split ' + wid)
    # 2) Table rows count and probe completeness.
    probe_pub = protocol.read_json(folder / 'probe_table_public.json')
    if len(probe_pub['rows']) != 2 * 8 * 4:
        errors.append(f'probe public rows {len(probe_pub["rows"])} != 64')
    if any(r.get('delta') is None for r in probe_pub['rows']):
        errors.append('incomplete probe table rows')
    # Public protocol candidate fields/secret checks.
    for w in proto['worlds']:
        for c in w['candidates']:
            if set(c) != {'id', 'tie_key', 'history'}:
                errors.append('public candidate fields not isolated')
        wb = json.dumps(w, sort_keys=True)
        for bad in ['"kind"', '"answer"', '"current_version"', '"required"',
                    '"old_id"', '"reference_deltas"']:
            if bad in wb:
                errors.append('public protocol leaks ' + bad)
    # 3) Private table and reference labels.
    table = protocol.read_json(private_dir / 'response_table_private.json')
    labs = protocol.read_json(private_dir / 'reference_labels.json')
    traces = protocol.read_json(private_dir / 'traces_private.json')
    metrics = protocol.read_json(private_dir / 'metrics_private.json')
    full_rows_doc = protocol.read_json(folder / 'deployment_rows.json')
    full_rows = full_rows_doc['rows']
    if len(full_rows) != 224:
        errors.append(f'deployment rows {len(full_rows)} != 224')
    # Verify full eval row counts per world: 7 libraries x 16 tasks.
    for w in proto['worlds']:
        wid = w['world_id']
        wr = [r for r in full_rows if r['world'] == wid]
        if len(wr) != 112:
            errors.append(f'full rows world {wid} {len(wr)} != 112')
        if any(r['score'] is None for r in wr):
            errors.append(f'missing full-library score {wid}')
        # Recompute reference labels from private deltas.
        for pc in w['candidates']:
            cid = pc['id']
            deltas = table['reference_table'][wid][cid]['reference_deltas']
            if len(deltas) != 8:
                errors.append('reference delta count mismatch ' + cid)
            lab = reference_label(deltas, seed=(w.get('world_seed', 0) + 17))
            stored = labs[wid][cid]
            if lab['mean'] != stored['mean'] or lab['lo'] != stored['lo'] or \
                    lab['hi'] != stored['hi'] or \
                    lab['mean_decision'] != stored['mean_decision'] or \
                    lab['sign_decision'] != stored['sign_decision']:
                errors.append('reference label mismatch ' + cid)
        # Recompute trajectory from private table with policy module only and
        # compare action/decision trace exactly.
        rerun = _simulate_world(proto, private, w, table['probe_table'])
        for strat in STRATEGIES:
            orig = traces[wid][strat]
            new = rerun[strat]
            if orig['actions'] != new['actions']:
                errors.append(f'trajectory action mismatch {wid}/{strat}')
            for b in BUDGETS:
                od = orig['prefix'][str(b)]['decisions']
                nd = new['prefix'][str(b)]['decisions']
                if od != nd:
                    errors.append(f'prefix decision mismatch {wid}/{strat}/{b}')
                # Check every action in prefix traceable to probe row.
                for a in orig['prefix'][str(b)]['actions']:
                    cid = a['candidate_id']
                    idx = a['index']
                    row = table['probe_table'][wid][cid]['probes'][idx]
                    if row['delta'] != a['delta'] or \
                            row['request_digests'] != a['request_digests']:
                        errors.append(f'untraceable action {wid}/{strat}')
    # 4) Metrics consistency with recomputation.
    labs2 = _reference_labels(proto, private, table['reference_table'])
    metrics2 = _decision_metrics(proto, private, labs2, traces)
    for w in proto['worlds']:
        wid = w['world_id']
        for b in BUDGETS:
            for strat in STRATEGIES:
                a = metrics[wid][str(b)][strat]
                b2 = metrics2[wid][str(b)][strat]
                if a != b2:
                    errors.append(f'metrics mismatch {wid}/{b}/{strat}')
                # prefix trajectories must be nested prefixes
            prev = None
            for b in BUDGETS:
                acts = traces[wid][strat]['prefix'][str(b)]['actions']
                if prev is not None and acts[:len(prev)] != prev:
                    errors.append(f'prefix not shared {wid}/{strat}/{b}')
                prev = acts
    # 5) Public sanitization: no raw answers, no cds_ receipt ids in public.
    forbidden = ['cds_', 'old_id', 'current_version', 'reference_deltas']
    for name in ['protocol.json', 'plan.json', 'tasks_public.json',
                 'probe_table_public.json', 'trajectory.json', 'metrics.json',
                 'costs.json', 'deployment_rows.json', 'summary.json',
                 'collect.json']:
        p = folder / name
        if not p.exists():
            errors.append('missing public artifact ' + name)
            continue
        text = p.read_text()
        for bad in forbidden:
            if bad in text:
                errors.append(f'public artifact {name} contains {bad}')
        try:
            json.loads(text)
        except Exception as exc:  # noqa: BLE001
            errors.append(f'invalid json {name}: {exc}')
    # 6) Costs and private attempt traceability.
    if not (private_dir / 'attempts_latest_sanitized.json').exists():
        errors.append('private attempts missing')
    if not (private_dir / 'failures.json').exists():
        errors.append('private failures record missing')
    raw_answers_doc = protocol.read_json(private_dir / 'raw_answers.json')
    # confirm public answer digests match private raw answers for probe rows
    raw_by_label = {}
    for x in raw_answers_doc:
        raw_by_label[x['label']] = x
    # Full deployment public answer digests must match private raw answers.
    for r in full_rows:
        if r.get('score') is None:
            continue
        # label format includes world/full/library/task
        found = False
        for x in raw_answers_doc:
            lab = x.get('label', '')
            if lab.startswith(f'meas:{r["world"]}:full:{r["library"]}:') and \
                    lab.endswith(':' + r['task']) and \
                    x.get('answer') is not None and \
                    hashlib.sha256(str(x['answer']).encode()).hexdigest() == \
                    r.get('answer_digest'):
                found = True
                break
        if not found:
            errors.append(f'unmatched full answer digest {r["library"]}/{r["task"]}')
    result = dict(
        run_id=run_id, study='measurement',
        status='PASS' if not errors else 'FAIL',
        errors=errors,
        table_jobs=384, full_jobs=224,
        probe_rows=len(probe_pub['rows']),
        deployment_rows=len(full_rows),
        protocol_hash=protocol.digest(proto),
        protocol_locked_at=proto['created'],
        reference_rule=proto['reference_rule'],
    )
    protocol.write_json(folder / 'verify.json', result)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['status'] == 'PASS' else 1


def report(run_id, study=None):
    if study not in (None, 'measurement'):
        raise ValueError('report supports measurement')
    folder = protocol.public_run_dir(run_id)
    proto = protocol.read_json(folder / 'protocol.json')
    summary = protocol.read_json(folder / 'summary.json')
    costs = protocol.read_json(folder / 'costs.json')
    verify_doc = protocol.read_json(folder / 'verify.json') if (folder / 'verify.json').exists() else None
    out = dict(
        schema='noesis.phase05r.measurement.report.v1',
        run_id=run_id, study='measurement',
        protocol_hash=protocol.digest(proto),
        protocol_locked_at=proto['created'],
        model=proto['model'],
        verify_status=verify_doc['status'] if verify_doc else None,
        summary=summary,
        costs=costs,
        note=('R2-DEV engineering pilot using a precollected real response '
              'table; no online confirmatory scientific claim is made and '
              'counterfactual replay savings are not online savings.'),
    )
    protocol.write_json(folder / 'report.json', out)
    print(json.dumps(dict(
        run_id=run_id, verify_status=out['verify_status'],
        aggregate=summary['aggregate'],
        full_library_aggregate=summary.get('full_library_aggregate'),
        note=out['note'],
    ), sort_keys=True))
    return 0
