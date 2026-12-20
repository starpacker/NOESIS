"""Independent read-only replay of a sealed 05A-01 live run.

Recomputes scores, paired tables, extraction admission, decisions, costs and
gates directly from raw receipts, attempt log, protocol and task pools. It does
not read gate.json or summary.json as evidence.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from src.evolution import controller as ctl
from . import pilot, service, stats, tasks


def read_json(path):
    return json.loads(Path(path).read_text())


def replay(folder, seed, config_path):
    folder = Path(folder)
    cfg = read_json(config_path)
    protocol = read_json(folder / 'protocol.json')
    if protocol['seed'] != seed or protocol['config'] != cfg:
        raise ValueError('protocol/config mismatch')
    rows = [json.loads(line) for line in (folder / 'attempts.jsonl').read_text().splitlines()]
    if len(rows) != len(list(folder.glob('receipt-*.json'))):
        raise ValueError('attempt/receipt count mismatch')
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
        if (row['http'] != 200 or row['receipt'] in seen or row['endMs'] < row['startMs']
                or row['model'] != cfg['served']):
            raise ValueError(f'invalid attempt {index}')
        if index and row['startMs'] < rows[index - 1]['endMs']:
            raise ValueError('non-monotonic attempts')
        seen.add(row['receipt'])
        answers[row['id']] = row['answer']
        total_in += row['input']
        total_out += row['output']
    pools = tasks.pools(seed)
    # E experience scores
    experience = []
    for seg in range(3):
        for t in pools['E' + str(seg)]:
            ans = answers['E:' + t['id']]
            experience.append(dict(id=t['id'], family=pilot.public_family(t), score=tasks.score(t, ans)))
    sealed_exp = read_json(folder / 'experience.json')
    if ([(e['id'], e['family'], e['score']) for e in experience]
            != [(e['id'], e['family'], e['score']) for e in sealed_exp]):
        raise ValueError('experience mismatch')
    # X extraction admission: recompute from attempt answer and sealed unit bank
    units = read_json(folder / 'units.json')
    extractions = []
    for row in rows:
        if not row['id'].startswith('X:'):
            continue
        source_id = row['id'][2:]
        task = next(t for seg in range(3) for t in pools['E' + str(seg)] if t['id'] == source_id)
        text = (row['answer'] or '').strip()
        if text.lower().startswith('rule:'):
            text = text[5:].strip()
        unit = pilot.candidate(task, text, row['id'])
        admitted = bool(unit and any(u['id'] == unit['id'] and u['text'] == text for u in units))
        extractions.append(dict(uid=row['id'], admitted=admitted))
    # P probe pairs: derive from attempt labels and sealed decision-selected units
    probe_rows = []
    for row in rows:
        if not row['id'].startswith('P:'):
            continue
        _, task_id, arm = row['id'].split(':')
        probe_rows.append((task_id, arm, row['answer']))
    by_task = {}
    for task_id, arm, ans in probe_rows:
        by_task.setdefault(task_id, {})[arm] = ans
    task_lookup = {t['id']: t for seg in range(3) for t in pools['P' + str(seg)]}
    probes = []
    for task_id, arms in sorted(by_task.items()):
        t = task_lookup[task_id]
        scores = [tasks.score(t, arms['before']), tasks.score(t, arms['after'])]
        probes.append(dict(task=task_id, scores=scores))
    sealed_probes = read_json(folder / 'pairs.json')['probes']
    # Compare as multisets keyed by task+unit; arm order is shuffled per call.
    sealed_by_task = {}
    for p in sealed_probes:
        sealed_by_task.setdefault(p['task'], []).append(sorted(p['scores']))
    derived_by_task = {}
    for p in probes:
        derived_by_task.setdefault(p['task'], []).append(sorted(p['scores']))
    if sealed_by_task != derived_by_task:
        raise ValueError('probe pairs mismatch')
    # H held-out scores through isolated process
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
    # Decisions: verify posterior/action recomputation against sealed decisions
    decisions = read_json(folder / 'decisions.json')
    active = []
    for d in decisions:
        a = d['posterior']
        if len(d['options']) and d['selected'] not in [o['id'] for o in d['options']]:
            raise ValueError('selected not among options')
        unit = next(u for u in units if u['id'] == d['selected'])
        if len(d['delta']) == 2:
            expected = ctl.transition(active, unit, a)
            if d['action'] != expected:
                raise ValueError('invalid action ' + d['action'] + ' expected ' + expected)
    # Costs: recompute via node ledger.mjs and compare sealed costs
    events = [dict(id=r['id'], method='05A-01', task=r['id'], model=r['model'],
                   seed=str(seed), stage='extraction' if r['id'].startswith('X') else 'rollout',
                   status='failed' if r['answer'] is None else 'ok', cpuMs=0, gpuMs=0,
                   input=r['input'], output=r['output'], cached=r['cached'] or 0,
                   startMs=r['startMs'], endMs=r['endMs']) for r in rows]
    script = """import {account} from './ledger.mjs';
    import {readFileSync} from 'node:fs';
    console.log(JSON.stringify(account(JSON.parse(readFileSync(0,'utf8')))));"""
    ledger = json.loads(subprocess.check_output(['node', '--input-type=module', '-e', script],
                        input=service.encode(events), text=True, env={}))
    sealed_costs = read_json(folder / 'costs.json')
    for key in ('input', 'output', 'tokens', 'rollouts', 'failed'):
        if ledger[key] != sealed_costs[key]:
            raise ValueError('cost ledger mismatch ' + key)
    # Summary gates recomputed
    p = stats.paired([r['scores'] for r in probes])
    h = stats.paired(hrows)
    changed = any(s['before'] != s['after'] for s in read_json(folder / 'predictions.json'))
    used = any(e['injected'] for e in read_json(folder / 'experience.json'))
    choice = any(len(d['options']) > 1 for d in decisions)
    reeval = any(not next(o['fresh'] for o in d['options'] if o['id'] == d['selected']) and d['delta']
                 for d in decisions)
    audit = dict(complete_e=sum(e['score'] is not None for e in experience), n_e=len(experience),
                 used=used, choice=choice, reeval=reeval, p=p, h=h, changed=changed)
    software_ok = tasks.validate(seed)['checked'] >= 400
    gates = stats.gates(dict(audit, verified=False), software_ok)
    return dict(folder=str(folder), attempts=len(rows), input=total_in, output=total_out,
                tokens=total_in + total_out, receipts_unique=len(seen),
                experience_scores=[e['score'] for e in experience],
                probes=probes, heldout=hrows, p=p, h=h,
                gates_without_external_review=gates,
                replay_digest=service.digest([rows, p, h, extractions]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--folder', required=True)
    ap.add_argument('--seed', type=int, default=5101)
    ap.add_argument('--config', default='experiments/phase05a/pilot.gpt.json')
    args = ap.parse_args()
    print(json.dumps(replay(args.folder, args.seed, args.config), indent=2))


if __name__ == '__main__':
    main()
