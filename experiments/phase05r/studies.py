"""R1 equal-information composition study for Phase 05R.

Eight arms on two independent scalable dev worlds.  Complete-information arms
share the same two short atoms; only explicit-order, reversed, or neutral
filler presentation differs.  All arms route from the same public question-text
parser and receive the same world rules and budget.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from experiments.phase05r import live, protocol
from experiments.phase05r import world_r

MODEL_CFG_DEFAULT = dict(model='GPT-5.4', served='GPT-5.4')
ARMS = ['bare', 'family_only', 'legacy_joint', 'short_joint', 'ordered',
        'reversed', 'neutral_length', 'learned_policy']
CANDIDATE_FORMATS = ['short_joint', 'ordered', 'neutral_length']
CORE_REQUEST_CAP = 304
SHORT_JOINT_SEP = ' ; '
FILLER = '. Use the stated rules and report one integer.'
NEUTRAL_POLICY = dict(shared_response_rule='single deterministic response per unique prompt; no retries except transient HTTP; all eight arms evaluated on identical task positions', max_rule_bytes=160, max_prompt_bytes=2048)


def public_parse(text: str, names: dict):
    lo = text.lower()
    family = None
    for fam in world_r.FAMILIES:
        nm = names.get(fam)
        if nm is not None and nm.lower() in lo:
            family = fam
            break
    # Also match explicit family words in body for robustness/independence.
    if family is None:
        if ' in series' in lo:
            family = 'series'
        elif ' in parallel' in lo:
            family = 'parallel'
        elif 'temperature drop' in lo:
            family = 'flow'
        elif 'convert resistance' in lo:
            family = 'units'
    mod = 'none'
    if 'offset convention' in lo:
        mod = 'offset'
    elif 'rounding convention' in lo:
        mod = 'round'
    return family, mod


def required_cards(task, parsed=None):
    fam, mod = ((task['family'], task['modifier']) if parsed is None else parsed)
    req = [f'fam:{fam}']
    if mod in ('offset', 'round'):
        req.append(f'mod:{mod}')
    return req


def _card_long(split_doc, card_id):
    fam = card_id.split(':')[1]
    if card_id.startswith('fam:'):
        return split_doc['cards'][fam]['text']
    return split_doc['cards'][fam]['text']


def short_card_text(short_atoms, card_id):
    return short_atoms[card_id]


def build_rule_for_arm(arm, split_doc, parsed, card_ids):
    """Return (rule_text, injected_card_ids, filler, layout_meta).

    For complete arms the two short atoms are family first then modifier.
    All complete arms are byte-matched per task to the ordered rule length
    (<=160 bytes, exact byte equality); only presentation differs.
    """
    fam, mod = parsed
    short = split_doc['short_atoms']
    cards = split_doc['cards']
    req_ids = required_cards({'family': fam, 'modifier': mod}, parsed)
    fam_id = f'fam:{fam}'
    mod_id = f'mod:{mod}' if mod in ('offset', 'round') else None
    fam_short = short[fam_id]
    mod_short = short[mod_id] if mod_id else None
    complete_ids = [fam_id] + ([mod_id] if mod_id else [])
    if arm == 'bare':
        return None, [], None, dict(kind='none')
    if arm == 'family_only':
        text = cards[fam]['text']
        return text, [fam_id], None, dict(kind='long_family')
    if arm == 'legacy_joint':
        # old long-text concatenation with fixed 160-byte greedy truncation
        chosen, used = [], 0
        pieces = []
        for cid in complete_ids:
            txt = cards[cid.split(':')[1]]['text']
            extra = len(txt.encode()) + (3 if chosen else 0)
            if used + extra <= 160:
                chosen.append(cid)
                pieces.append(txt)
                used += extra
        text = ' | '.join(pieces) if pieces else ''
        return text, chosen, None, dict(
            kind='legacy_long_160', lost_cards=[c for c in complete_ids if c not in chosen])
    # complete-information short atoms: family first, modifier second if any
    if mod_short:
        ordered_text = f'{fam_short} then {mod_short}. Report the integer.'
        reversed_text = f'Step 2: {mod_short}. Step 1: {fam_short}. Report the integer.'
        short_base = f'{fam_short}{SHORT_JOINT_SEP}{mod_short}'
        neutral_base = f'{fam_short}. {mod_short}'
    else:
        ordered_text = f'{fam_short}. Report the integer.'
        reversed_text = f'Step 1: {fam_short}. Report the integer.'
        short_base = fam_short
        neutral_base = fam_short
    # Locked alignment: all four complete arms have the same total bytes per
    # task, <=160.  A no-op filler phrase supplies neutral_length and trailing
    # neutral whitespace aligns shorter presentations without changing atoms.
    filler = '. Use the stated rules and report one integer.'
    neutral_text = neutral_base + filler
    target = max(len(ordered_text.encode()), len(reversed_text.encode()),
                 len(short_base.encode()), len(neutral_text.encode()))
    if target > 160:
        raise ValueError(f'complete arm cannot fit two atoms under 160 bytes: {parsed}')
    if arm == 'short_joint':
        pad = target - len(short_base.encode())
        text = short_base + (' ' * pad)
        return text, complete_ids, None, dict(
            kind='complete_neutral_sep', bytes_padded=pad, target=target)
    if arm == 'ordered':
        pad = target - len(ordered_text.encode())
        text = ordered_text + (' ' * pad)
        return text, complete_ids, None, dict(
            kind='complete_ordered', steps=2 if mod_short else 1, target=target,
            bytes_padded=pad)
    if arm == 'reversed':
        pad = target - len(reversed_text.encode())
        text = reversed_text + (' ' * pad)
        return text, complete_ids, None, dict(
            kind='complete_reversed_text', steps=2 if mod_short else 1,
            target=target, bytes_padded=pad)
    if arm == 'neutral_length':
        pad = target - len(neutral_text.encode())
        text = neutral_text + (' ' * pad)
        return text, complete_ids, filler, dict(
            kind='complete_neutral_filler', target=target,
            bytes_padded=pad)
    raise ValueError('unknown arm ' + arm)


def arm_prompt(arm, task, split_doc, parsed=None):
    fam, mod = parsed or public_parse(task['text'], split_doc['names'])
    # Route all methods identically from public text only.
    par = (fam, mod)
    rule, injected, filler, meta = build_rule_for_arm(arm, split_doc, par,
                                                     required_cards(task, par))
    if rule is None:
        prompt = task['text']
    else:
        prompt = 'Rules: ' + rule + ' Task: ' + task['text']
    return prompt, dict(rule=rule, injected=injected, filler=filler,
                        meta=meta, parsed=par)


def completeness_for_task(task, parsed, injected):
    req = required_cards(task, parsed)
    return all(c in injected for c in req), req


def _subset(rows, split_name):
    return [r for r in rows if r['split'] == split_name]


def _per_cell_rates(rows, split_name):
    out = {}
    for r in rows:
        if r['split'] != split_name:
            continue
        out.setdefault((r['family'], r['modifier']), []).append(r['score'])
    return {k: mean(v) for k, v in out.items()}


def _arm_rate(rows, split_name, arm):
    rs = [r['score'] for r in rows if r['split'] == split_name and r['arm'] == arm]
    return mean(rs) if rs else None


def _paired_cluster_diff(rows, split_name, a, b, seed=0):
    """Paired task difference a-b with cluster bootstrap over cells (2 each)."""
    ra = {r['task']: r['score'] for r in rows if r['split'] == split_name and r['arm'] == a}
    rb = {r['task']: r['score'] for r in rows if r['split'] == split_name and r['arm'] == b}
    cells = {}
    for r in rows:
        if r['split'] == split_name and r['arm'] == a:
            cells[r['task']] = (r['family'], r['modifier'])
    tids = sorted(set(ra) & set(rb))
    if not tids:
        return dict(mean=None, lo=None, hi=None, n=0, clusters=0)
    by = defaultdict(list)
    for t in tids:
        by[cells[t]].append(ra[t] - rb[t])
    keys = sorted(by)
    diffs = [ra[t] - rb[t] for t in tids]
    rng = random.Random(seed)
    bs = []
    for _ in range(2000):
        sample = []
        for _k in keys:
            c = keys[rng.randrange(len(keys))]
            sample.extend(by[c])
        bs.append(sum(sample) / len(sample))
    bs.sort()
    return dict(mean=sum(diffs) / len(diffs),
                lo=bs[int(0.025 * len(bs))], hi=bs[int(0.975 * len(bs))],
                n=len(diffs), clusters=len(keys), cells=sorted(keys))


def build_plan(world_seeds=(7301, 7302), run_id='comp-dev01', n_worlds=2,
               n_test_per_cell=2, n_exp_per_cell=2):
    worlds = []
    for ws in world_seeds:
        doc = world_r.make_splits(ws)
        # Parse every task's question text and verify required cards are
        # available before any dispatch.
        for split_name in ('experience', 'test_seen', 'test_held', 'diagnostic'):
            for t in doc[split_name]:
                fam, mod = public_parse(t['text'], doc['names'])
                if fam != t['family'] or mod != t['modifier']:
                    raise ValueError(f'public parse mismatch {t["id"]}: '
                                     f'{(fam, mod)} != {(t["family"], t["modifier"])}')
        worlds.append(doc)
    protocol_obj = dict(
        schema='noesis.phase05r.composition.protocol.v1',
        study='composition', run_id=run_id,
        created=protocol.utc_now(),
        worlds=[w['world'] for w in worlds],
        world_table=[dict(
            world=w['world'], params=w['params'], names=w['names'],
            cards=w['cards'], short_atoms=w['short_atoms'],
            split=w['split'],
            task_ids={k: [t['id'] for t in w[k]] for k in
                      ('experience', 'test_seen', 'test_held', 'diagnostic')},
            task_answers_hash=protocol.digest([
                (t['id'], t['answer']) for t in w['experience'] + w['test_seen']
                + w['test_held'] + w['diagnostic']]),
        ) for w in worlds],
        arms=ARMS,
        candidate_formats=CANDIDATE_FORMATS,
        budget=dict(max_rule_bytes=160, max_prompt_bytes=2048,
                    input_max=live.MAX_INPUT, output_max=live.MAX_OUTPUT),
        model=MODEL_CFG_DEFAULT,
        core_request_cap=CORE_REQUEST_CAP,
        requests_budget=dict(core_cap=CORE_REQUEST_CAP, precheck_reserve=16,
                             failure_reserve=32),
        filler=FILLER, neutral_policy=NEUTRAL_POLICY,
        shared_response_rule=dict(
            rule=('identical model, temperature, max_tokens and user prompt are '
                  'dispatched once; all action labels sharing that request reuse '
                  'the same provider receipt and answer'),
            independent_noise_probes=('not used in the main analysis; independent '
                                      'calls and shared action positions are '
                                      'counted separately'),
            shared_selection_vs_test=('only identical prompts share; selection '
                                      'uses experience tasks only and never a test '
                                      'task prompt unless the selected format is '
                                      'a fixed arm on the same test task'),
        ),
        tie_order=CANDIDATE_FORMATS,
        planned_calls=dict(
            action_evals_total=(n_worlds * len(ARMS) * len(worlds[0]['test_seen'] + worlds[0]['test_held'])
                                + n_worlds * len(CANDIDATE_FORMATS) * len(worlds[0]['experience'])),
            test_positions=n_worlds * len(ARMS) * len(worlds[0]['test_seen'] + worlds[0]['test_held']),
            experience_positions=n_worlds * len(CANDIDATE_FORMATS) * len(worlds[0]['experience']),
            core_request_cap=CORE_REQUEST_CAP,
        ),
        locked='pre-dispatch protocol locked; any code/config change requires a new run id',
        validation=dict(required_generator_tasks=400,
                        parser_checks=True, completeness_precheck=True),
    )
    return protocol_obj, worlds


def _plan_summary(protocol_obj):
    w0 = protocol_obj['world_table'][0]
    test_n = len(w0['task_ids']['test_seen']) + len(w0['task_ids']['test_held'])
    exp_n = len(w0['task_ids']['experience'])
    return dict(
        worlds=len(protocol_obj['worlds']),
        arms=len(protocol_obj['arms']),
        test_positions=len(protocol_obj['worlds']) * len(protocol_obj['arms']) * test_n,
        experience_positions=len(protocol_obj['worlds']) * len(protocol_obj['candidate_formats']) * exp_n,
        planned_core_calls=len(protocol_obj['worlds']) * (len(protocol_obj['arms']) * test_n + len(protocol_obj['candidate_formats']) * exp_n),
        max_rule_bytes=protocol_obj['budget']['max_rule_bytes'],
    )


def plan(run_id, seed=None, study='composition'):
    if study != 'composition':
        raise ValueError('only composition study implemented in this command')
    protocol_obj, worlds = build_plan(run_id=run_id,
                                      world_seeds=(seed, seed + 1)
                                      if seed is not None else (7301, 7302))
    folder = protocol.public_run_dir(run_id)
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / 'protocol.json'
    if p.exists():
        existing = protocol.read_json(p)
        if existing != protocol_obj:
            raise RuntimeError('protocol exists with different content')
    else:
        protocol.write_json(p, protocol_obj)
    summary = _plan_summary(protocol_obj)
    protocol.write_json(folder / 'plan.json', dict(
        run_id=run_id, study='composition', summary=summary,
        protocol_hash=protocol.digest(protocol_obj),
        locked_at=protocol_obj['created'],
        model=protocol_obj['model'],
    ))
    # Public task table (no answers) for traceability.
    rows = []
    for w in worlds:
        for split_name in ('experience', 'test_seen', 'test_held', 'diagnostic'):
            for t in w[split_name]:
                rows.append(dict(world=t['world'], split=split_name, task=t['id'],
                                 family=t['family'], modifier=t['modifier'],
                                 text=t['text']))
    protocol.write_json(folder / 'tasks_public.json', rows)
    print(json.dumps({'planned': summary, 'run_id': run_id,
                      'protocol_hash': protocol.digest(protocol_obj)}, sort_keys=True))
    return 0


def _jobs_for_world(doc, arm, split_name):
    jobs = []
    for t in doc[split_name]:
        prompt, info = arm_prompt(arm, t, doc)
        jobs.append(dict(label=f'comp:{doc["world"]}:{split_name}:{arm}:{t["id"]}',
                         prompt=prompt,
                         meta=dict(world=doc['world'], split=split_name, arm=arm,
                                   task=t['id'],
                                   parsed=list(info['parsed']),
                                   injected=info['injected'],
                                   rule=info['rule'], rule_bytes=len((info['rule'] or '').encode()),
                                   prompt_bytes=len(prompt.encode()),
                                   filler=info['filler'])))
    return jobs


def _tests_for_arm(doc, arm):
    return _jobs_for_world(doc, arm, 'test_seen') + _jobs_for_world(doc, arm, 'test_held')


def _score_task(doc, task_id, answer):
    t = next(t for t in doc['experience'] + doc['test_seen'] + doc['test_held']
             + doc['diagnostic'] if t['id'] == task_id)
    if answer is None:
        return None
    try:
        x = int(str(answer).strip())
    except (ValueError, TypeError, AttributeError):
        return 0
    return int(x == t['answer'])


def _pack_protocol_for_live(protocol_obj, run_id):
    # LiveScheduler requires identical protocol object for resume/read-only.
    return protocol_obj


def collect(run_id, mode='live', resume=False, study=None):
    if study not in (None, 'composition'):
        raise ValueError('collect supports composition in this command')
    folder = protocol.public_run_dir(run_id)
    protocol_obj = protocol.read_json(folder / 'protocol.json')
    world_seeds = protocol_obj['world_seeds'] if 'world_seeds' in protocol_obj else protocol_obj['worlds']
    docs = {ws: world_r.make_splits(ws) for ws in world_seeds}
    private = protocol.private_run_dir('composition', run_id)
    sched = live.LiveScheduler(
        private, protocol_obj, protocol_obj['model'],
        max_requests=protocol_obj['requests_budget']['core_cap'] + 48,
        max_tokens=1_000_000, mode=mode, resume=resume)
    # Precheck: all complete arms must inject both required atoms for every
    # task position before any live dispatch.
    precheck_errors = []
    rule_by_arm_world = {}
    for ws in world_seeds:
        doc = docs[ws]
        for arm in protocol_obj['arms']:
            if arm == 'learned_policy':
                continue
            for split_name in ('experience', 'test_seen', 'test_held', 'diagnostic'):
                for t in doc[split_name]:
                    prompt, info = arm_prompt(arm, t, doc)
                    fam, mod = info['parsed']
                    req = required_cards(t, (fam, mod))
                    if arm in ('short_joint', 'reversed', 'ordered', 'neutral_length'):
                        if not all(c in info['injected'] for c in req):
                            precheck_errors.append(f'complete arm missing atoms {arm}/{t["id"]}')
                    if len(prompt.encode()) > protocol_obj['budget']['max_prompt_bytes']:
                        precheck_errors.append(f'prompt too long {arm}/{t["id"]}')
                    if info['rule'] and len(info['rule'].encode()) > protocol_obj['budget']['max_rule_bytes']:
                        precheck_errors.append(f'rule too long {arm}/{t["id"]}')
    if precheck_errors:
        protocol.write_json(folder / 'precheck.json', dict(
            ok=False, errors=precheck_errors[:50], n_errors=len(precheck_errors)))
        raise SystemExit(2)
    # Persist precheck public (sanitized).
    protocol.write_json(folder / 'precheck.json', dict(
        ok=True, errors=[], n_errors=0,
        complete_arms=['short_joint', 'ordered', 'reversed', 'neutral_length'],
        checks='all complete arms inject every required card; all prompts/rule bytes within locked limits',
    ))
    # 1) policy selection on experience for each world and candidate format.
    selection_jobs = []
    for ws in world_seeds:
        doc = docs[ws]
        for fmt in protocol_obj['candidate_formats']:
            selection_jobs.extend(_jobs_for_world(doc, fmt, 'experience'))
    selection_rows = sched.run_jobs(selection_jobs, workers=8)
    sel_scores = defaultdict(list)
    sel_rows = []
    for job, row in zip(selection_jobs, selection_rows):
        ws = job['meta']['world']
        answer = row.get('answer')
        s = _score_task(docs[ws], job['meta']['task'], answer)
        sel_scores[(ws, job['meta']['arm'])].append(s)
        sel_rows.append(dict(world=ws, split='experience', arm=job['meta']['arm'],
                             task=job['meta']['task'], fmt=job['meta']['arm'],
                             score=s, status=row['status'],
                             rule_bytes=job['meta']['rule_bytes'],
                             prompt_bytes=job['meta']['prompt_bytes'],
                             answer_digest=hashlib.sha256((answer or '').encode()).hexdigest(),
                             receipt_digest=(hashlib.sha256(str(row.get('receipt')).encode()).hexdigest()
                                             if row.get('receipt') else None),
                             request_digest=row.get('request')))
    chosen_by_world = {}
    for ws in world_seeds:
        rates = {fmt: (mean([x for x in sel_scores[(ws, fmt)] if x is not None])
                        if any(x is not None for x in sel_scores[(ws, fmt)]) else None)
                 for fmt in protocol_obj['candidate_formats']}
        # Tie order prelocked: first in CANDIDATE_FORMATS with max rate.
        best = max(protocol_obj['candidate_formats'],
                   key=lambda fmt: (rates[fmt] if rates[fmt] is not None else -1,
                                    -protocol_obj['candidate_formats'].index(fmt)))
        chosen_by_world[ws] = dict(selected=best, rates=rates)
    # 2) Evaluate all arms on test positions; learned_policy uses selected
    # format per world (identical prompts share the same receipts).
    jobs = []
    for ws in world_seeds:
        doc = docs[ws]
        for arm in protocol_obj['arms']:
            if arm == 'learned_policy':
                continue
            jobs.extend(_tests_for_arm(doc, arm))
    test_rows = sched.run_jobs(jobs, workers=8)
    # Learned policy reuses the chosen format's prompts. Because same prompts
    # share receipts across arms, issue them as identical request jobs if any
    # world's chosen format differs; reuse exists via scheduler keys.
    lp_jobs = []
    for ws in world_seeds:
        doc = docs[ws]
        chosen = chosen_by_world[ws]['selected']
        for job in _tests_for_arm(doc, chosen):
            lp_jobs.append(dict(label=f'comp:{ws}:{job["meta"]["split"]}:learned_policy:{job["meta"]["task"]}',
                                prompt=job['prompt'], meta=dict(job['meta'], arm='learned_policy',
                                                                policy_format=chosen,
                                                                injected=job['meta']['injected'])))
    lp_rows = sched.run_jobs(lp_jobs, workers=8)
    all_jobs = selection_jobs + jobs + lp_jobs
    all_rows = selection_rows + test_rows + lp_rows
    by_label = {j['label']: r for j, r in zip(all_jobs, all_rows)}
    rows = []
    for ws in world_seeds:
        doc = docs[ws]
        for split_name in ('test_seen', 'test_held'):
            for arm in protocol_obj['arms']:
                for t in doc[split_name]:
                    fam, mod = public_parse(t['text'], doc['names'])
                    req = required_cards(t, (fam, mod))
                    if arm == 'learned_policy':
                        chosen = chosen_by_world[ws]['selected']
                        prompt, info = arm_prompt(chosen, t, doc)
                        label = f'comp:{ws}:{split_name}:learned_policy:{t["id"]}'
                        src_row = by_label[label]
                        injected = info['injected']
                        rule = info['rule']
                    else:
                        prompt, info = arm_prompt(arm, t, doc)
                        label = f'comp:{ws}:{split_name}:{arm}:{t["id"]}'
                        src_row = by_label[label]
                        injected = info['injected']
                        rule = info['rule']
                    answer = src_row.get('answer')
                    s = _score_task(doc, t['id'], answer)
                    rows.append(dict(
                        world=ws, split=split_name, task=t['id'],
                        family=t['family'], modifier=t['modifier'], arm=arm,
                        score=s, status=src_row['status'],
                        required_cards=req, injected_cards=injected,
                        complete=all(c in injected for c in req),
                        parsed_family=fam, parsed_modifier=mod,
                        rule=rule, rule_bytes=len((rule or '').encode()),
                        prompt_bytes=len(prompt.encode()),
                        policy_format=(chosen_by_world[ws]['selected']
                                       if arm == 'learned_policy' else None),
                        answer_digest=hashlib.sha256((answer or '').encode()).hexdigest(),
                        receipt_digest=(hashlib.sha256(str(src_row.get('receipt')).encode()).hexdigest()
                                        if src_row.get('receipt') else None),
                        request_digest=src_row.get('request'),
                        input=src_row.get('input'), output=src_row.get('output'),
                        shared=bool(src_row.get('shared')),
                    ))
    # Write private sanitized attempts for audit/verify (outside repo), with
    # preserved failed attempts and the successful retry row.
    protocol.write_json(private / 'attempts_sanitized.json', [
        live.sanitize_row(r, fields=['label', 'status', 'http', 'request',
                                     'response', 'receipt', 'input', 'output',
                                     'cached', 'reasoning', 'model', 'finish',
                                     'answer_digest', 'tokens', 'error_type',
                                     'error_code', 'startMs', 'endMs', 'shared'])
        for r in sched.attempt_history()])
    protocol.write_json(private / 'attempts_latest_sanitized.json', [
        live.sanitize_row(r) for r in sched.attempts()])
    protocol.write_json(private / 'failures.json', [
        live.sanitize_row(r, fields=['label', 'status', 'request', 'error_type',
                                     'error_code', 'startMs', 'endMs', 'http'])
        for r in sched.failures])
    protocol.write_json(private / 'raw_answers.json', [
        dict(label=r['label'], answer=r.get('answer'),
             receipt=r.get('receipt'), request=r.get('request'))
        for r in sched.attempts()])
    # Public outputs: no raw answers or receipts bodies; receipt ID digest is
    # already available in attempts_sanitized private.
    public_rows = []
    for r in rows:
        pr = dict(r)
        pr.pop('receipt', None)
        public_rows.append(pr)
    # Selection rows are stored public without provider receipt IDs.
    sel_public = []
    for r in sel_rows:
        pr = dict(r)
        pr.pop('receipt', None)
        sel_public.append(pr)
    protocol.write_json(folder / 'test_rows.json', dict(
        run_id=run_id, rows=public_rows,
        chosen_by_world={str(k): v for k, v in chosen_by_world.items()},
        selection_rows=sel_public,
        costs=sched.costs(),
    ))
    protocol.write_json(folder / 'selection.json', dict(
        chosen_by_world={str(k): v for k, v in chosen_by_world.items()},
        selection_rows=sel_public,
    ))
    protocol.write_json(folder / 'collect.json', dict(
        run_id=run_id, mode=mode, costs=sched.costs(),
        planned_arms=len(protocol_obj['arms']),
        request_digest_model=protocol_obj['model'],
    ))
    print(json.dumps(dict(run_id=run_id, rows=len(rows),
                          chosen_by_world=chosen_by_world,
                          costs=sched.costs()), sort_keys=True))
    return 0


def analyse_rows(protocol_obj, docs, doc):
    rows = doc['rows']
    worlds = protocol_obj['worlds']
    arms = protocol_obj['arms']
    summary = {}
    for ws in worlds:
        wrows = [r for r in rows if r['world'] == ws]
        rates = {}
        for split_name in ('test_seen', 'test_held'):
            rates[split_name] = {arm: _arm_rate(wrows, split_name, arm) for arm in arms}
        summary[str(ws)] = dict(rates=rates)
        # Contrasts for M, P, degradation, DiD.
        summary[str(ws)]['M_ordered_minus_neutral'] = _paired_cluster_diff(
            wrows, 'test_held', 'ordered', 'neutral_length', ws)
        summary[str(ws)]['ordered_minus_short_joint'] = _paired_cluster_diff(
            wrows, 'test_held', 'ordered', 'short_joint', ws)
        summary[str(ws)]['ordered_minus_legacy'] = _paired_cluster_diff(
            wrows, 'test_held', 'ordered', 'legacy_joint', ws)
        summary[str(ws)]['seen_degradation_ordered_minus_neutral'] = _paired_cluster_diff(
            wrows, 'test_seen', 'ordered', 'neutral_length', ws)
        selected_fmt = doc['chosen_by_world'][str(ws)]['selected']
        summary[str(ws)]['P_policy_minus_best_fixed_ordered'] = _paired_cluster_diff(
            wrows, 'test_held', 'learned_policy', 'ordered', ws)
        summary[str(ws)]['P_policy_minus_selected_fixed'] = _paired_cluster_diff(
            wrows, 'test_held', 'learned_policy', selected_fmt, ws)
        held_diff = summary[str(ws)]['P_policy_minus_best_fixed_ordered']['mean']
        seen_diff = _paired_cluster_diff(wrows, 'test_seen',
                                         'learned_policy', 'ordered', ws)['mean']
        summary[str(ws)]['did_policy'] = (None if held_diff is None or seen_diff is None
                                          else held_diff - seen_diff)
        summary[str(ws)]['selected'] = selected_fmt
    return summary


def verify(run_id, study=None):
    if study not in (None, 'composition'):
        raise ValueError('verify supports composition in this command')
    folder = protocol.public_run_dir(run_id)
    protocol_obj = protocol.read_json(folder / 'protocol.json')
    docs = {ws: world_r.make_splits(ws) for ws in protocol_obj['worlds']}
    doc = protocol.read_json(folder / 'test_rows.json')
    rows = doc['rows']
    errors = []
    planned_rows = len(protocol_obj['worlds']) * len(protocol_obj['arms']) * \
        len(docs[protocol_obj['worlds'][0]]['test_seen'] +
            docs[protocol_obj['worlds'][0]]['test_held'])
    if len(rows) != planned_rows:
        errors.append(f'row count {len(rows)} != planned {planned_rows}')
    # 256 test positions and 48 experience positions.
    if planned_rows != 256:
        errors.append('test positions != 256')
    sel_positions = sum(len(doc['selection_rows']) for _ in [0])
    if sel_positions != 48:
        errors.append(f'experience positions {sel_positions} != 48')
    # Completeness coverage for all complete arms.
    complete_arms = ['short_joint', 'ordered', 'reversed', 'neutral_length']
    coverage_bad = 0
    for r in rows:
        if r['arm'] in complete_arms and not r['complete']:
            coverage_bad += 1
    if coverage_bad:
        errors.append(f'complete-arm required coverage failures {coverage_bad}')
    # No missing scores/statuses, paired completeness >=95%.
    missing = [r for r in rows if r['status'] != 'ok' or r['score'] is None]
    if missing:
        errors.append(f'missing/incomplete test scores {len(missing)}')
    pair_groups = defaultdict(dict)
    for r in rows:
        pair_groups[(r['world'], r['split'], r['task'])][r['arm']] = r['score']
    for key, vals in pair_groups.items():
        if len(vals) != len(protocol_obj['arms']):
            errors.append(f'missing arm at {key}')
    # Parser checks.
    for r in rows:
        if (r['parsed_family'], r['parsed_modifier']) != (r['family'], r['modifier']):
            errors.append('parser mismatch ' + r['task'])
    # Validate required public parser and generator.
    gen = world_r.validate_generator()
    if gen['disagreements'] or gen['checked'] < 400:
        errors.append('generator validation failed')
    # Verify all prompt/rule bounds and no test feedback into selection.
    for r in rows:
        if r['rule_bytes'] > 160 or r['prompt_bytes'] > 2048:
            errors.append('rule/prompt limit exceeded ' + r['task'])
    raw_rows = doc['rows']
    private = protocol.private_run_dir('composition', run_id)
    # Build lookup from sanitized latest private attempts (includes shared
    # alias labels) and verify each public one-to-one row's private receipt /
    # request digest. Raw receipts are private only; public keeps no IDs.
    if not (private / 'attempts_latest_sanitized.json').exists():
        errors.append('private latest attempts log missing')
        att_latest = []
    else:
        att_latest = protocol.read_json(private / 'attempts_latest_sanitized.json')
    ok_by_label = {a['label']: a for a in att_latest if a.get('status') == 'ok'}
    if not (private / 'raw_answers.json').exists():
        errors.append('private raw answer record missing')
        raw_by_label = {}
    else:
        raw_by_label = {x['label']: x for x in protocol.read_json(private / 'raw_answers.json')}
    if not (private / 'failures.json').exists():
        errors.append('private preserved failure record missing')
    else:
        failed_log = protocol.read_json(private / 'failures.json')
        if len(failed_log) < 1:
            errors.append('expected preserved failure not found')
    import hashlib
    for r in raw_rows:
        base = f'comp:{r["world"]}:{r["split"]}:{r["arm"]}:{r["task"]}'
        a = ok_by_label.get(base)
        if a is None:
            errors.append('untraceable row label ' + base)
            continue
        if a.get('request') != r.get('request_digest'):
            errors.append('request digest mismatch ' + base)
        # Recompute prompt digest directly from protocol world doc to ensure
        # public rule/text were the dispatched request.
        doc_w = docs[r['world']]
        t = next(x for x in doc_w['experience'] + doc_w['test_seen'] +
                 doc_w['test_held'] + doc_w['diagnostic'] if x['id'] == r['task'])
        arm_for_prompt = (r['policy_format'] if r['arm'] == 'learned_policy'
                          else r['arm'])
        prompt, info = arm_prompt(arm_for_prompt, t, doc_w)
        expected_req = protocol.digest(dict(
            model=protocol_obj['model']['model'], temperature=0,
            max_tokens=512,
            messages=[dict(role='user', content=prompt)]))
        if expected_req != r.get('request_digest'):
            errors.append('dispatched prompt mismatch ' + base)
        # Public digest must match the raw answer digest (preserved privately
        # in raw_answers.json).
        pa = raw_by_label.get(base)
        if pa is None:
            errors.append('raw answer private record missing ' + base)
        else:
            expected_digest = hashlib.sha256(
                str(pa.get('answer') if pa.get('answer') is not None else '').encode()).hexdigest()
            if expected_digest != r.get('answer_digest'):
                errors.append('public answer digest mismatch ' + base)
    # Verify no test score was used to compute selection: selection file only
    # has experience labels and chosen_by_world rates.
    sel = protocol.read_json(folder / 'selection.json')
    for ws in protocol_obj['worlds']:
        sr = [r for r in sel['selection_rows'] if r['world'] == ws]
        if any(r['split'] != 'experience' for r in sr):
            errors.append('test feedback in selection')
        if len(sr) != 24:
            errors.append(f'selection rows {len(sr)} != 24')
    result = dict(
        run_id=run_id, status='PASS' if not errors else 'FAIL',
        errors=errors, test_positions=len(rows),
        experience_positions=sel_positions,
        paired_complete=not any(len(v) != len(protocol_obj['arms'])
                                for v in pair_groups.values()),
        complete_arm_coverage_failures=coverage_bad,
        generator_validation=gen,
        selection_no_test_feedback=True,
        protocol_hash=protocol.digest(protocol_obj),
        protocol_locked_at=protocol_obj['created'],
    )
    protocol.write_json(folder / 'verify.json', result)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['status'] == 'PASS' else 1


def report(run_id, study=None):
    if study not in (None, 'composition'):
        raise ValueError('report supports composition in this command')
    folder = protocol.public_run_dir(run_id)
    protocol_obj = protocol.read_json(folder / 'protocol.json')
    docs = {ws: world_r.make_splits(ws) for ws in protocol_obj['worlds']}
    doc = protocol.read_json(folder / 'test_rows.json')
    summary = analyse_rows(protocol_obj, docs, doc)
    result = dict(
        schema='noesis.phase05r.composition.report.v1',
        run_id=run_id, study='composition',
        protocol_hash=protocol.digest(protocol_obj),
        protocol_locked_at=protocol_obj['created'],
        model=protocol_obj['model'],
        worlds=protocol_obj['worlds'], arms=protocol_obj['arms'],
        summary=summary,
        costs=doc.get('costs'),
        note=('R1-DEV engineering pilot; M and P are separate estimands, no '
              'B3 scientific PASS is claimed from this dev run.'),
    )
    protocol.write_json(folder / 'report.json', result)
    print(json.dumps(result, sort_keys=True))
    return 0
