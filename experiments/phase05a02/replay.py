"""Independent read-only replay of a sealed 05A-02 live stream.

Recomputes experience scores, extraction admission, probe/held-out pairs,
decision posteriors/actions, knowledge-bank hashes, prediction snapshots and
costs directly from raw receipts, attempts, protocol and task pools. It never
reads gate.json or summary.json as evidence and never dispatches requests.
"""
import argparse
import json
import subprocess
from pathlib import Path

from src.evolution import controller as ctl
from experiments.phase05a import service, stats
from . import pilot, tasks

ENV = pilot.ENV


def read_json(path):
    return json.loads(Path(path).read_text())


def replay(folder, seed, config_path):
    folder = Path(folder)
    cfg = read_json(config_path)
    protocol = read_json(folder / 'protocol.json')
    if protocol['seed'] != seed or protocol['config'] != cfg:
        raise ValueError('protocol/config mismatch')
    expected_manifest = {k: [service.digest(t) for t in v]
                         for k, v in tasks.pools(seed).items()}
    if protocol['manifest'] != expected_manifest:
        raise ValueError('manifest mismatch')
    rows = [json.loads(line) for line in
            (folder / 'attempts.jsonl').read_text().splitlines()]
    receipt_files = sorted(folder.glob('receipt-*.json'))
    if len(rows) != len(receipt_files):
        raise ValueError('attempt/receipt count mismatch')
    if list(folder.glob('pending')) or list(folder.glob('interrupted.json')):
        raise ValueError('unresolved pending or interrupted request')
    seen = set()
    answers = {}
    total_in = total_out = 0
    for index, row in enumerate(rows):
        receipt = read_json(folder / f'receipt-{index:03}.json')
        if service.digest(receipt) != row['response']:
            raise ValueError(f'response digest mismatch {index}')
        parsed = service.parse(receipt, cfg)
        if any(row.get(k) != v for k, v in parsed.items()):
            raise ValueError(f'parsed receipt mismatch {index}')
        if (row['http'] != 200 or row['receipt'] in seen or
                row['endMs'] < row['startMs'] or row['model'] != cfg['served']):
            raise ValueError(f'invalid attempt {index}')
        if index and row['startMs'] < rows[index - 1]['endMs']:
            raise ValueError('non-monotonic attempts')
        seen.add(row['receipt'])
        answers[row['id']] = row['answer']
        total_in += row['input']
        total_out += row['output']

    pools = tasks.pools(seed)
    # Experience: recompute scores and injected routes from reconstructed KB.
    sealed_exp = read_json(folder / 'experience.json')
    snapshots = read_json(folder / 'predictions.json')
    decisions = read_json(folder / 'decisions.json')
    units = read_json(folder / 'units.json')
    unit_by_id = {u['id']: u for u in units}
    if len(unit_by_id) != len(units):
        raise ValueError('duplicate unit id')

    # Validate unit bank legality and recomposition from base units.
    base = {u['id']: u for u in units if not u.get('parents')}
    for u in units:
        if not ctl.admissible(u['text']) or u['env'] != ENV:
            raise ValueError('illegal unit ' + u['id'])
        if u.get('parents'):
            if len(u['parents']) != 2 or any(p not in base for p in u['parents']):
                raise ValueError('invalid parents ' + u['id'])
            left, right = (unit_by_id[p] for p in u['parents'])
            rebuilt = ctl.compose(left, right, ENV)
            if rebuilt is None or rebuilt['id'] != u['id'] or rebuilt['text'] != u['text']:
                raise ValueError('invalid composition ' + u['id'])
        if not u.get('source'):
            raise ValueError('missing source ' + u['id'])

    # Extraction admission recomputed from X attempts.
    extractions = []
    for row in rows:
        if not row['id'].startswith('X:'):
            continue
        source_id = row['id'][2:]
        task = next(t for seg in range(tasks.SEGMENTS)
                    for t in pools['E' + str(seg)] if t['id'] == source_id)
        text = (row['answer'] or '').strip()
        if text.lower().startswith('rule:'):
            text = text[5:].strip()
        unit = pilot.candidate(task, text, row['id'])
        admitted = bool(unit and any(u['id'] == unit['id'] and u['text'] == text
                                     and u['source'] == unit['source'] for u in units))
        extractions.append(dict(uid=row['id'], source=source_id, text=text,
                                admitted=admitted, length=len(text)))
    sealed_ext = read_json(folder / 'extractions.json')
    sealed_admitted = {e['uid']: (e['source'], e.get('admitted'), e.get('length'))
                       for e in sealed_ext if e.get('uid')}
    for e in extractions:
        key = (e['source'], e['admitted'], e['length'])
        if sealed_admitted.get(e['uid']) != key:
            raise ValueError('extraction mismatch ' + e['uid'])
    admitted_ids = {e['uid'] for e in extractions if e['admitted']}
    base_ids = {u['id'] for u in units if not u.get('parents')}
    if admitted_ids != base_ids:
        raise ValueError('base unit set differs from admitted extractions')

    # Probe attempt grouping: 4 calls per decision (2 tasks x 2 shuffled arms).
    probe_rows = [r for r in rows if r['id'].startswith('P:')]
    if len(probe_rows) != 4 * len(decisions):
        raise ValueError('probe attempt count mismatch')
    task_lookup = {t['id']: t for seg in range(tasks.SEGMENTS)
                   for t in pools['P' + str(seg)]}
    probes = []
    ptr = 0
    for d in decisions:
        unit = unit_by_id.get(d['selected'])
        if unit is None:
            raise ValueError('selected unit missing')
        for _ in range(2):
            task_id, arm_a = probe_rows[ptr]['id'].split(':')[1:]
            ans_a = probe_rows[ptr]['answer']
            task_id_b, arm_b = probe_rows[ptr + 1]['id'].split(':')[1:]
            ans_b = probe_rows[ptr + 1]['answer']
            if task_id != task_id_b or {arm_a, arm_b} != {'before', 'after'}:
                raise ValueError('unpaired probe attempts')
            ptr += 2
            t = task_lookup[task_id]
            if pilot.public_family(t) != unit['family']:
                raise ValueError('probe family mismatch')
            arms = {arm_a: ans_a, arm_b: ans_b}
            probes.append(dict(task=task_id, unit=unit['id'],
                               scores=[tasks.score(t, arms['before']),
                                       tasks.score(t, arms['after'])]))
    sealed_probes = read_json(folder / 'pairs.json')['probes']
    if sorted((p['task'], p['unit'], tuple(p['scores'])) for p in probes) != \
       sorted((p['task'], p['unit'], tuple(p['scores'])) for p in sealed_probes):
        raise ValueError('probe pairs mismatch')

    # Decision replay: posterior counts, action and KB hash.
    kb = []
    counts = {}
    decision_log = []
    for i, d in enumerate(decisions):
        unit = unit_by_id[d['selected']]
        if d['selected'] not in [o['id'] for o in d['options']]:
            raise ValueError('selected not among options')
        base_expected = [v for v in ctl.route(kb, unit['family'], ENV)
                         if v['id'] != unit['id']]
        if unit.get('parents'):
            base_expected = [v for v in base_expected if v['id'] not in unit['parents']]
        if d['background'] != base_expected:
            raise ValueError('background mismatch at ' + str(i))
        key = service.digest([unit, base_expected])
        a = counts.setdefault(key, [1, 1, 1])
        option = next((o for o in d['options'] if o['id'] == d['selected']), None)
        if option is None or option['key'] != key or option['prior'] != list(a):
            raise ValueError('option prior mismatch at ' + str(i))
        # Recompute delta from the corresponding probe pairs for this decision.
        pair_rows = probes[2 * i:2 * i + 2]
        if any(p['unit'] != unit['id'] for p in pair_rows):
            raise ValueError('probe/decision alignment mismatch')
        delta = [p['scores'][1] - p['scores'][0] for p in pair_rows
                 if None not in p['scores']]
        for value in delta:
            a[value + 1] += 1
        expected_action = ctl.transition(kb, unit, a) if len(delta) == 2 else 'incomplete'
        if d['delta'] != delta or d['posterior'] != a or d['action'] != expected_action:
            raise ValueError('decision mismatch at ' + str(i))
        if service.digest(kb) != d['kb_hash']:
            raise ValueError('kb hash mismatch at ' + str(i))
        if d['segment'] < 0 or d['segment'] >= tasks.SEGMENTS:
            raise ValueError('bad decision segment')
        if abs(d['estimate'] - ctl.mean(a)) > 1e-12:
            raise ValueError('estimate mismatch')
        decision_log.append(dict(segment=d['segment'], selected=d['selected'],
                                 action=d['action'], posterior=list(a),
                                 delta=delta, background=d['background']))

    # Snapshot replay: segment boundaries, effects and prediction.
    if len(snapshots) != tasks.SEGMENTS:
        raise ValueError('snapshot count mismatch')
    kb = []
    experience = []
    for seg, snap in enumerate(snapshots):
        before = kb.copy()
        for t in pools['E' + str(seg)]:
            used = ctl.route(before, pilot.public_family(t), ENV)
            ans = answers['E:' + t['id']]
            experience.append(dict(id=t['id'], family=pilot.public_family(t),
                                   injected=[u['id'] for u in used],
                                   score=tasks.score(t, ans)))
        seg_decisions = [d for d in decision_log if d['segment'] == seg]
        for d in seg_decisions:
            # Reapply the already validated transition to rebuild kb.
            unit = unit_by_id[d['selected']]
            a = d['posterior']
            ctl.transition(kb, unit, a)
        if snap['before'] != before or snap['after'] != kb:
            raise ValueError('snapshot bank mismatch at ' + str(seg))
        effects = {}
        for f in tasks.FAMILIES:
            old, new = ctl.route(before, f, ENV), ctl.route(kb, f, ENV)
            if old == new:
                effects[f] = 0.0
            else:
                change = next((d for d in reversed(decisions)
                               if d['segment'] == seg and
                               any(u['id'] == d['selected'] for u in old + new)), None)
                if change is not None:
                    effects[f] = change['estimate'] * (
                        1 if change['action'] == 'activate' else -1)
        if snap['effects'] != effects:
            raise ValueError('effects mismatch at ' + str(seg))
        if abs(snap['prediction'] - sum(effects.values()) / 4) > 1e-12:
            raise ValueError('prediction mismatch at ' + str(seg))
    if [(e['id'], e['family'], e['injected'], e['score']) for e in experience] != \
       [(e['id'], e['family'], e['injected'], e['score']) for e in sealed_exp]:
        raise ValueError('experience mismatch')

    # Held-out pairs via isolated subprocess.
    h_by_task = {}
    h_order = []
    for row in rows:
        if row['id'].startswith('H:'):
            _, task_id, arm = row['id'].split(':')
            if task_id not in h_by_task:
                h_order.append(task_id)
            h_by_task.setdefault(task_id, {})[arm] = row['answer']
    h_answers = []
    for task_id in h_order:
        arms = h_by_task[task_id]
        h_answers.extend([(task_id, arms['before']), (task_id, arms['after'])])
    h_scores = tasks.heldout(seed, h_answers)
    hrows = list(zip(h_scores[::2], h_scores[1::2]))
    sealed_h = [tuple(p['scores']) for p in read_json(folder / 'pairs.json')['heldout']]
    if hrows != sealed_h:
        raise ValueError('heldout pairs mismatch')

    # Costs recomputed independently via node ledger.mjs.
    events = [dict(id=r['id'], method='05A-02', task=r['id'], model=r['model'],
                   seed=str(seed),
                   stage='extraction' if r['id'].startswith('X') else 'rollout',
                   status='failed' if r['answer'] is None else 'ok', cpuMs=0, gpuMs=0,
                   input=r['input'], output=r['output'], cached=r['cached'] or 0,
                   startMs=r['startMs'], endMs=r['endMs']) for r in rows]
    script = """import {account} from './ledger.mjs';
    import {readFileSync} from 'node:fs';
    console.log(JSON.stringify(account(JSON.parse(readFileSync(0,'utf8')))));"""
    ledger = json.loads(subprocess.check_output(
        ['node', '--input-type=module', '-e', script],
        input=service.encode(events), text=True, env={}))
    sealed_costs = read_json(folder / 'costs.json')
    for key in ('input', 'output', 'tokens', 'rollouts', 'failed', 'wallMs', 'workMs'):
        if ledger[key] != sealed_costs[key]:
            raise ValueError('cost ledger mismatch ' + key)
    held = service.carry(cfg) + len(list(folder.glob('failed-*.json')))
    if (sealed_costs['requests'] != len(rows) + held or
            sealed_costs['unknown_usage_requests'] != held or
            sealed_costs['reserved_tokens'] != held * (service.MAX_INPUT + service.MAX_OUTPUT) or
            sealed_costs['usd_upper_bound'] is not None):
        raise ValueError('cost reservation mismatch')
    if (len(rows) + held > cfg['requests'] or
            sealed_costs['tokens'] + held * (service.MAX_INPUT + service.MAX_OUTPUT) > cfg['tokens'] or
            ledger['wallMs'] > cfg['seconds'] * 1000):
        raise ValueError('budget cap exceeded')

    # Summary statistics recomputed.
    p = stats.paired([r['scores'] for r in probes])
    h = stats.paired(hrows)
    used = any(e['injected'] for e in experience)
    choice = any(len(d['options']) > 1 for d in decisions)
    reeval = any(not next(o['fresh'] for o in d['options'] if o['id'] == d['selected'])
                 and d['delta'] for d in decisions)
    changed = any(s['before'] != s['after'] for s in snapshots)
    composed = [u for u in units if u.get('parents')]
    composed_ids = {u['id'] for u in composed}
    composed_decisions = [d for d in decisions if d['selected'] in composed_ids]
    composition = dict(candidates=len(composed), decisions=len(composed_decisions),
                       activated=sum(d['action'] == 'activate' for d in composed_decisions),
                       probes=sum(1 for p in probes if p['unit'] in composed_ids),
                       legal=all(ctl.admissible(u['text']) for u in composed))
    injected_ids = {uid for e in experience for uid in e['injected']}
    probed_ids = {p['unit'] for p in probes}
    traced = bool(injected_ids & probed_ids) and injected_ids <= set(unit_by_id)
    bank_ok = (all(ctl.admissible(u['text']) and u['env'] == ENV and
                   len(u['text'].encode()) <= 480 for u in units)
               and len({u['id'] for u in units}) == len(units)
               and len({u['text'] for u in units}) == len(units)
               and all(u.get('source') for u in units))
    checkpoints_ok = all(
        stats.paired(hrows[4 * i:4 * i + 4])['complete'] == 4
        for i in range(tasks.SEGMENTS))
    audit = dict(seed=seed, run=folder.name,
                 complete_e=sum(e['score'] is not None for e in experience),
                 n_e=len(experience), used=used, traced=traced,
                 choice=choice, reeval=reeval, p=p, h=h, changed=changed,
                 checkpoints=[dict(size=len(s['after']), predicted=s['prediction'],
                                   observed=stats.paired(hrows[4 * i:4 * i + 4]))
                              for i, s in enumerate(snapshots)],
                 decisions=len(decisions), composed=len(composed),
                 composition=composition, checkpoints_ok=checkpoints_ok,
                 a4=bank_ok, costs=sealed_costs,
                 injected=sorted(injected_ids), probed=sorted(probed_ids))
    # A5 local checks: every attempt billed, receipts unique, budgets satisfied.
    a5_local = (len(seen) == len(rows) and
                len(rows) + held <= cfg['requests'] and
                sealed_costs['tokens'] + held * (service.MAX_INPUT + service.MAX_OUTPUT) <= cfg['tokens'] and
                ledger['wallMs'] <= cfg['seconds'] * 1000)
    return dict(folder=str(folder), attempts=len(rows), input=total_in,
                output=total_out, tokens=total_in + total_out,
                receipts_unique=len(seen), experience_scores=[e['score'] for e in experience],
                probes=probes, heldout=hrows, p=p, h=h,
                complete_e=audit['complete_e'], n_e=audit['n_e'],
                used=used, traced=traced, choice=choice, reeval=reeval,
                changed=changed, decisions=len(decision_log),
                decisions_detail=decision_log, composed=len(composed),
                composition=composition, checkpoints_ok=checkpoints_ok,
                injected=sorted(injected_ids), probed=sorted(probed_ids),
                a4=bank_ok, a5_local=a5_local,
                gates_without_external_review=dict(
                    A1=audit['complete_e'] >= 114 and audit['n_e'] == 120 and
                       audit['used'] and audit['traced'],
                    A2=audit['choice'] and audit['reeval'] and audit['decisions'] >= 6 and
                       composition['legal'] and composition['probes'] >= 1,
                    A3=audit['checkpoints_ok'] and audit['h']['planned'] == 24 and
                       audit['h']['complete'] >= 23,
                    A4=audit['a4'], A5=a5_local),
                replay_digest=service.digest([rows, p, h, extractions, decision_log,
                                              snapshots]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--folder', required=True)
    ap.add_argument('--seed', type=int, required=True)
    ap.add_argument('--config', default='experiments/phase05a02/pilot.gpt.json')
    args = ap.parse_args()
    print(json.dumps(replay(args.folder, args.seed, args.config), indent=2))


if __name__ == '__main__':
    main()
