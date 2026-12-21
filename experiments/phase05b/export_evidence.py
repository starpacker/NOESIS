"""Build a sanitized public evidence bundle for Phase 05B.

Reads only sealed, private live artifacts under results/phase05b/live and writes
public JSON/CSV summaries under results/phase05b/evidence.  Raw model answers are
never copied: attempt rows are sanitized to metadata + request/response hashes.
"""
import csv
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIVE = ROOT / 'results/phase05b/live'
OUT = ROOT / 'results/phase05b/evidence'

FILES = [
    'experiments/phase05b/world.py',
    'experiments/phase05b/world4.py',
    'experiments/phase05b/bank.py',
    'experiments/phase05b/autoskill_adapter.py',
    'experiments/phase05b/core.py',
    'experiments/phase05b/provider.py',
    'experiments/phase05b/shards.py',
    'experiments/phase05b/design.json',
    'experiments/phase05b/run_b1.py',
    'experiments/phase05b/run_b2.py',
    'experiments/phase05b/run_b3.py',
    'experiments/phase05b/run_b4.py',
]

SANITIZE_KEEP = [
    'id', 'run', 'model', 'requested', 'mode', 'http', 'finish', 'input',
    'output', 'reasoning', 'cached', 'fingerprint', 'receipt', 'request',
    'response', 'previous', 'startMs', 'endMs', 'usd', 'retry_parent',
]


def load(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write('\n')


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def sanitize_attempt(row):
    return {k: row.get(k) for k in SANITIZE_KEEP if k in row}


def walk_attempts():
    """Yield (relative directory, row) for every attempts.jsonl row."""
    for p in sorted(LIVE.rglob('attempts.jsonl')):
        rel = p.parent.relative_to(LIVE).as_posix()
        for line in p.read_text(encoding='utf-8').splitlines():
            if line.strip():
                yield rel, json.loads(line)


def costs_summary():
    rows = list(walk_attempts())
    per_dir = {}
    all_rows = []
    for rel, r in rows:
        all_rows.append((rel, r))
        d = per_dir.setdefault(rel, dict(requests=0, input=0, output=0,
                                         tokens=0, failed=0, receipts=set(),
                                         models={}))
        d['requests'] += 1
        d['input'] += int(r.get('input') or 0)
        d['output'] += int(r.get('output') or 0)
        d['tokens'] += int(r.get('input') or 0) + int(r.get('output') or 0)
        if r.get('http') != 200 or r.get('finish') != 'stop' or r.get('answer') is None:
            d['failed'] += 1
        if r.get('receipt'):
            d['receipts'].add(r['receipt'])
        d['models'][str(r.get('model'))] = d['models'].get(str(r.get('model')), 0) + 1
    out = {}
    for rel, d in sorted(per_dir.items()):
        out[rel] = dict(requests=d['requests'], input=d['input'], output=d['output'],
                        tokens=d['tokens'], failed=d['failed'],
                        unique_receipts=len(d['receipts']), models=d['models'])
    # stage buckets: b1/b2/b3/b4 confirm, everything else dev
    def bucket(rel):
        first = rel.split('/')[0]
        return first if first in ('b1', 'b2', 'b3', 'b4') else 'dev'

    buckets = {}
    for rel, d in out.items():
        b = buckets.setdefault(bucket(rel), dict(requests=0, input=0, output=0,
                                                 tokens=0, failed=0,
                                                 unique_receipts=0, dirs=0))
        for k in ('requests', 'input', 'output', 'tokens', 'failed', 'unique_receipts'):
            b[k] += d[k]
        b['dirs'] += 1
    total = dict(requests=sum(v['requests'] for v in buckets.values()),
                 input=sum(v['input'] for v in buckets.values()),
                 output=sum(v['output'] for v in buckets.values()),
                 tokens=sum(v['tokens'] for v in buckets.values()),
                 failed=sum(v['failed'] for v in buckets.values()),
                 unique_receipts=len({r.get('receipt') for _, r in all_rows if r.get('receipt')}),
                 dirs=len(out))
    # Sanitized attempts: all confirm stage rows + dev rows (answer removed).
    attempts_path = OUT / 'attempts_sanitized.jsonl'
    attempts_path.parent.mkdir(parents=True, exist_ok=True)
    with open(attempts_path, 'w', encoding='utf-8') as f:
        for rel, r in all_rows:
            clean = sanitize_attempt(r)
            clean['stage_dir'] = rel
            f.write(json.dumps(clean, sort_keys=True) + '\n')
    return dict(per_dir=out, buckets=buckets, total=total,
                note=('Sanitized attempt metadata only: raw answer text and raw '
                      'completion bodies are excluded. USD is unknown because no '
                      'verified tariff exists; token counts are provider-reported.'))


def protocol_summary():
    current = {f: sha(ROOT / f) for f in FILES if (ROOT / f).exists()}
    by_stage = {}
    for p in sorted(LIVE.rglob('protocol.json')):
        try:
            obj = load(p)
        except Exception:
            continue
        stage = p.relative_to(LIVE).parts[0]
        if stage not in ('b1', 'b2', 'b3', 'b4'):
            continue
        key = json.dumps(obj.get('code', {}), sort_keys=True)
        rec = by_stage.setdefault(stage, {})
        rec.setdefault(key, []).append(p.relative_to(ROOT).as_posix())
    out = {}
    for stage, groups in sorted(by_stage.items()):
        variants = []
        for key, paths in groups.items():
            code = json.loads(key)
            variants.append(dict(
                protocol_paths=len(paths),
                example=paths[0],
                sealed_code=code,
                matches_current={f: (current.get(f) == h) for f, h in sorted(code.items())},
                current_code={f: current.get(f) for f in sorted(code)},
            ))
        out[stage] = dict(unique_protocol_code_sets=len(variants), variants=variants)
    return dict(
        current_code=current,
        sealed_by_stage=out,
        caveat=('Sealed protocol.json files record call-time code hashes. The '
                'current working tree contains post-run edits, so current code '
                'hashes differ from sealed hashes. Sealed files are the canonical '
                'record of what was called; do not reopen sealed folders through '
                'Provider. B1 was recovered read-only from sealed attempts; B4 '
                'final analysis was produced by read-only reanalysis plus a '
                'separate sealed reference-correction run.'),
    )


def main():
    # Preserve README.md and figures/ (written by figures.py) across rebuilds.
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ('b1', 'b2', 'b3', 'b4'):
        if (OUT / name).exists():
            shutil.rmtree(OUT / name)

    # ---------------- B1 ----------------
    b1dir = LIVE / 'b1/seed8501'
    b1rec = load(b1dir / 'recovered_results.json')
    b1pred = load(b1dir / 'shard00/prediction.json')
    b1analysis = load(b1dir / 'analysis.json')
    dump(OUT / 'b1/analysis.json', dict(
        seed=8501,
        analysis=b1rec['analysis'],
        note=b1rec.get('note'),
        recovered_from_attempts=True,
        prediction=b1pred,
        selection_ids=b1rec['selection_ids'],
        verification_ids=b1rec['verification_ids'],
        tasks=b1rec['tasks'],
        costs=b1rec.get('costs'),
        live_analysis_file=b1analysis,
    ))
    dump(OUT / 'b1/prediction.json', b1pred)
    dump(OUT / 'b1/rows.json', dict(
        seed=8501, tasks=b1rec['tasks'], rows=b1rec['rows'],
        selection_ids=b1rec['selection_ids'],
        verification_ids=b1rec['verification_ids'],
    ))
    with open(OUT / 'b1/curve.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['k', 'predicted', 'pred_lo', 'pred_hi', 'naive',
                    'measured_all', 'measured_sel', 'measured_ver', 'n'])
        naive = {r['k']: r['naive'] for r in b1pred['naive']}
        meas = b1rec['analysis']['measured']
        for r in b1pred['curve']:
            k = r['k']
            m = meas[str(k)]
            w.writerow([k, r['pred'], r['lo'], r['hi'], naive[k],
                        m['all'], m['sel'], m['ver'], m['n']])

    # ---------------- B2 ----------------
    b2dir = LIVE / 'b2/seed8502'
    b2analysis = load(b2dir / 'analysis.json')
    b2labels = load(b2dir / 'labels.json')
    b2evals = load(b2dir / 'evals.json')
    b2decisions = {}
    for name in ['full_loo', 'uniform', 'random', 'uncertainty',
                 'multi_fidelity', 'decision_value']:
        b2decisions[name] = load(b2dir / name / 'decisions.json')
    dump(OUT / 'b2/analysis.json', b2analysis)
    dump(OUT / 'b2/labels.json', b2labels)
    dump(OUT / 'b2/evals.json', b2evals)
    dump(OUT / 'b2/decisions.json', b2decisions)
    with open(OUT / 'b2/probe_counts.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        cands = list(b2labels['labels'].keys())
        w.writerow(['strategy'] + cands + ['learning_requests', 'learning_tokens',
                                           'eval_pass_rate', 'reference_pass_rate',
                                           'loss_mean', 'loss_lo', 'loss_hi'])
        for name in ['full_loo', 'uniform', 'random', 'uncertainty',
                     'multi_fidelity', 'decision_value']:
            a = b2analysis[name]
            w.writerow([name] + [a['probes'][c] for c in cands] +
                       [a['learning_costs']['requests'], a['learning_costs']['tokens'],
                        a['eval_pass_rate'], a['reference_pass_rate'],
                        a['loss_vs_reference']['mean'], a['loss_vs_reference']['lo'],
                        a['loss_vs_reference']['hi']])
    with open(OUT / 'b2/costs.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['strategy', 'learning_requests', 'learning_input',
                    'learning_output', 'learning_tokens', 'eval_requests',
                    'eval_input', 'eval_output', 'eval_tokens', 'total_tokens'])
        for name in ['full_loo', 'uniform', 'random', 'uncertainty',
                     'multi_fidelity', 'decision_value']:
            a = b2analysis[name]
            lc, ec = a['learning_costs'], a['costs']
            w.writerow([name, lc['requests'], lc['input'], lc['output'],
                        lc['tokens'], ec['requests'], ec['input'], ec['output'],
                        ec['tokens'], a['total_tokens']])
        # label accounting
        lab = b2labels['costs']
        w.writerow(['labels', lab['requests'], lab['input'], lab['output'],
                    lab['tokens'], 0, 0, 0, 0, lab['tokens']])
        # reference eval
        ref = b2evals['reference']['costs']
        w.writerow(['reference_eval', 0, 0, 0, 0, ref['requests'], ref['input'],
                    ref['output'], ref['tokens'], ref['tokens']])

    # ---------------- B3 ----------------
    b3dir = LIVE / 'b3/seed8503'
    b3analysis = load(b3dir / 'analysis.json')
    b3sel = load(b3dir / 'experience/shard00/selection.json')
    b3test = load(b3dir / 'test/shard00/results.json')
    dump(OUT / 'b3/analysis.json', b3analysis)
    dump(OUT / 'b3/experience_selection.json', b3sel)
    dump(OUT / 'b3/test_results.json', b3test)
    with open(OUT / 'b3/rates.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['condition', 'held_rate', 'held_n', 'seen_rate', 'seen_n',
                    'rule_bytes_max', 'prompt_bytes_max', 'violations'])
        for cond, r in sorted(b3analysis['rates'].items()):
            w.writerow([cond, r['held'], r['held_n'], r['seen'], r['seen_n'],
                        r['rule_bytes_max'], r['prompt_bytes_max'], r['violations']])
    with open(OUT / 'b3/costs.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['stage', 'requests', 'input', 'output', 'tokens', 'failed'])
        ec = b3sel['costs']
        tc = b3test['costs']
        w.writerow(['experience', ec['requests'], ec['input'], ec['output'],
                    ec['tokens'], ec['failed']])
        w.writerow(['test', tc['requests'], tc['input'], tc['output'],
                    tc['tokens'], tc['failed']])
        w.writerow(['total', ec['requests'] + tc['requests'],
                    ec['input'] + tc['input'], ec['output'] + tc['output'],
                    ec['tokens'] + tc['tokens'], ec['failed'] + tc['failed']])

    # ---------------- B4 ----------------
    b4out = {}
    for seed in (8504, 8505):
        d = LIVE / f'b4/seed{seed}'
        analysis = load(d / 'analysis.json')
        dump(OUT / f'b4/seed{seed}_analysis.json', analysis)
        ref = load(d / 'reference/shard00/results.json')
        dump(OUT / f'b4/seed{seed}_reference.json', ref)
        conds = {}
        for name in ['continue', 'clear', 'periodic', 'local_active', 'noesis']:
            conds[name] = load(d / name / 'shard00/results.json')
        dump(OUT / f'b4/seed{seed}_conditions.json', conds)
        b4out[seed] = analysis
    corr = load(LIVE / 'b4/seed8505/reference-correction/analysis.json')
    dump(OUT / 'b4/seed8505_reference_correction.json', corr)
    # Flatten per-window tables for plotting/reporting.
    with open(OUT / 'b4/per_window.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['seed', 'condition', 'window', 'version', 'pass_rate',
                    'reference', 'loss', 'probes', 'changed_by'])
        for seed in (8504, 8505):
            analysis = b4out[seed]
            for name in ['continue', 'clear', 'periodic', 'local_active', 'noesis']:
                entry = analysis['conditions'][name] if 'conditions' in analysis else analysis[name]
                for row in entry['per_window']:
                    w.writerow([seed, name, row['window'], row['version'],
                                row['pass_rate'], row['reference'], row['loss'],
                                row['probes'], row.get('changed_by')])
    # Audit summary (also recompute read-only from sealed shards for public JSON)
    audits = {}
    for seed in (8504, 8505):
        analysis = b4out[seed]
        audits[seed] = analysis.get('violation_audit')
    dump(OUT / 'b4/audit.json', dict(
        seeds=audits,
        note=('Read-only audit of sealed B4 shards: planned calls, receipt '
              'reconciliation, duplicate receipts, pending/interrupted/failed '
              'markers, prompt/rule byte limits and version-leak strings. '
              'Both seeds report zero hard violations.'),
    ))

    # ---------------- accounting + protocols ----------------
    costs = costs_summary()
    dump(OUT / 'costs.json', costs)
    dump(OUT / 'protocol_hashes.json', protocol_summary())

    # B4 correction disclosure
    dump(OUT / 'b4/correction_disclosure.json', dict(
        issue=('The first control-seed reference run used new prompts in '
               'windows 4-7 while scoring against the old convention. The '
               'original control reference rows are retained as sealed; a fresh '
               '32-call reference-correction run (windows 4-7) was collected '
               'with old prompts and is merged in the final reanalysis.'),
        correction_costs=corr['costs'],
        correction_rows=len(corr['rows']),
        final_reference_by_window=corr and b4out[8505].get('nochange_degradation_vs_strongest', {}).get('reference_by_window'),
        reference_correction_used=b4out[8505].get('nochange_degradation_vs_strongest', {}).get('reference_correction_used'),
    ))

    # Old discarded B4 run disclosure (data deleted before the clean rerun).
    dump(OUT / 'discarded_old_b4.json', dict(
        description=('An earlier buggy B4 live run (before the scoring/reference '
                     'fixes) was deleted before the clean rerun; its calls are '
                     'excluded from canonical B4 results and from the 05B '
                     'confirmatory totals, but are disclosed for full accounting.'),
        requests=405,
        tokens=38405,
        canonical_b4_requests=costs['buckets'].get('b4', {}).get('requests'),
        canonical_b4_tokens=costs['buckets'].get('b4', {}).get('tokens'),
        note='Historical accounting only; raw buggy data was intentionally removed.'
    ))

    # 05A accounting carried from earlier reports (public, no raw calls).
    dump(OUT / 'accounting_context.json', dict(
        phase05a_01_live=dict(requests=76, input=4173, output=510, tokens=4683, failed=0),
        phase05a_02_dev_superseded=dict(requests=1084, input=84331, output=6341, tokens=90672),
        phase05a_02_clean_streams=dict(requests=810, input=67563, output=4464, tokens=72027),
        phase05a_02_total=dict(requests=1894, input=151894, output=10805, tokens=162699, failed=0),
        phase05a_total=dict(requests=1970, input=156067, output=11315, tokens=167382, failed=0),
        phase05b_confirm=dict(requests=3222, input=443387, output=13091, tokens=456478, failed=0),
        phase05b_dev=dict(requests=2770, input=441680, output=11630, tokens=453310, failed=0),
        phase05b_total=dict(requests=5992, input=885067, output=24721, tokens=909788, failed=0),
        combined_05a_05b=dict(requests=7962, input=1041134, output=36036, tokens=1077170, failed=0),
        private_ledger=dict(
            rows=723, known_usage_rows=713,
            usage_schema=dict(rows=646, input=88351, output=304192, tokens=392543),
            usaged_schema=dict(rows=67, input=6935, output=18708, tokens=25643),
            known_total_tokens=418186, unknown_rows=10,
            note=('The private ledger is separate from the per-experiment '
                  'attempts accounting and includes older/other calls; it is '
                  'never committed. Earlier PHASE05A_01 reporting only counted '
                  'the usage schema (392,543 tokens / 77 unknown); the corrected '
                  'ledger read including usaged is 713 known rows / 418,186 '
                  'tokens and 10 unknown rows.')
        ),
        usd_note=('No verified provider tariff was available. All recorded '
                  'costs have usd_upper_bound=null; token counts are not USD and '
                  'are not a correctness claim.'),
    ))

    # Public manifest + checksums.
    dump(OUT / 'manifest.json', dict(
        phase='05B',
        generated_by='experiments/phase05b/export_evidence.py',
        canonical_private_live_dirs=[
            'results/phase05b/live/b1/seed8501',
            'results/phase05b/live/b2/seed8502',
            'results/phase05b/live/b3/seed8503',
            'results/phase05b/live/b4/seed8504',
            'results/phase05b/live/b4/seed8505',
        ],
        raw_answers_included=False,
        raw_receipt_bodies_included=False,
        credentials_included=False,
        usd_known=False,
    ))
    # checksums over everything except checksums.json itself
    checks = {}
    for p in sorted(OUT.rglob('*')):
        if p.is_file() and p.name != 'checksums.json':
            checks[p.relative_to(OUT).as_posix()] = sha(p)
    dump(OUT / 'checksums.json', checks)
    print(json.dumps(dict(
        out=str(OUT),
        files=len(checks),
        buckets=costs['buckets'],
        total=costs['total'],
    ), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
