"""Generate PHASE06_RETRY_REPORT.md from verified Phase 06 Round-2 artifacts.

Reads only public artifacts: lock.json, verification.json, gates.json,
summary.json, predictor_metrics.json (development), demo results, and the
figure index.  Every number in the report is copied from those files; the
generator performs no refitting and no threshold changes.  Round-1 artifacts
are referenced only for provenance.
"""
from __future__ import annotations

import json
from pathlib import Path

from experiments.phase06_v2 import protocol

ROOT = Path(__file__).resolve().parents[2]


def _f(value, fmt='.3f'):
    if value is None:
        return 'n/a'
    if isinstance(value, float):
        return format(value, fmt)
    return str(value)


def _ci(res):
    if not res or res.get('mean') is None:
        return 'n/a'
    return (f"{res['mean']:+.3f} [{res.get('low', float('nan')):+.3f}, "
            f"{res.get('high', float('nan')):+.3f}], p={res.get('p', float('nan')):.3g}"
            + (f", p_holm={res['p_holm']:.3g}" if res.get('p_holm') is not None else ''))


def _gate_table(gates):
    lines = ['| Gate | Status | Primary evidence |', '|---|---|---|']
    g0 = gates.get('G0', {})
    checks = g0.get('checks', {})
    ok = sum(1 for v in checks.values() if v)
    lines.append(f"| G0 Integrity | **{g0.get('status', 'n/a')}** | "
                 f"{ok}/{len(checks)} checks true; "
                 f"{g0.get('audit', {}).get('n_rows', 'n/a')} rows; "
                 f"{g0.get('audit', {}).get('raw_verified', 'n/a')} raw receipts verified |")
    g1 = gates.get('G1', {})
    lines.append(f"| G1 Causal identification | **{g1.get('status', 'n/a')}** | "
                 f"significant families: {g1.get('significant_families', [])}; "
                 f"threshold {g1.get('meaningful_effect', 'n/a')} |")
    g2 = gates.get('G2', {})
    p2 = g2.get('primary', {})
    lines.append(f"| G2 Predictive theory | **{g2.get('status', 'n/a')}** | "
                 f"vs {g2.get('strongest_comparator', 'n/a')}: {_ci(p2)}; "
                 f"threshold {g2.get('threshold', 'n/a')} |")
    g3 = gates.get('G3', {})
    lines.append(f"| G3 Mechanism discrimination | **{g3.get('status', 'n/a')}** | "
                 f"significant families: {g3.get('significant_families', [])}; "
                 f"threshold {g3.get('meaningful_effect', 'n/a')} |")
    g4 = gates.get('G4', {})
    lines.append(f"| G4 Autonomous utility | **{g4.get('status', 'n/a')}** | "
                 f"vs {g4.get('strongest_baseline', 'n/a')}: {_ci(g4.get('primary', {}))}; "
                 f"threshold {g4.get('threshold_pp', 'n/a')} pp |")
    g5 = gates.get('G5', {})
    lines.append(f"| G5 Transfer | **{g5.get('status', 'n/a')}** | "
                 f"withheld family positive both models: {g5.get('withheld_positive_both_models', 'n/a')}; "
                 f"noninferiority ok: {g5.get('noninferiority_ok', 'n/a')}; "
                 f"models={g5.get('n_models', 'n/a')} |")
    g6 = gates.get('G6', {})
    lines.append(f"| G6 Shape and boundary | **{g6.get('status', 'n/a')}** | "
                 f"regret {_ci(g6.get('regret', {}))}; "
                 f"shapes {g6.get('shapes', {}).get('counts', {})}; "
                 f"threshold {g6.get('regret_threshold_pp', 'n/a')} pp |")
    return '\n'.join(lines)


def _g1_section(g):
    lines = ['', '### G1 — Causal identification', '']
    lines.append(f"Status: **{g.get('status')}**. Primary contrast: "
                 f"{g.get('primary_contrast')}. Threshold: "
                 f"{g.get('meaningful_effect')}. {g.get('note')}.")
    lines.append('')
    lines.append('| Family | far16 − neutral16 | 95% CI | n worlds | p | p_holm |')
    lines.append('|---|---|---|---|---|---|')
    for fam, r in sorted(g.get('by_family', {}).items()):
        lines.append(f"| {fam} | {_f(r.get('mean'))} | "
                     f"[{_f(r.get('low'))}, {_f(r.get('high'))}] | "
                     f"{r.get('n_worlds', r.get('n'))} | {_f(r.get('p'), '.3g')} | "
                     f"{_f(r.get('p_holm'), '.3g')} |")
    lines.append('')
    lines.append('All matched counts (exploratory, Holm over six counts):')
    lines.append('')
    lines.append('| Contrast | mean | 95% CI | p | p_holm |')
    lines.append('|---|---|---|---|---|')
    for k, r in sorted(g.get('all_matched_counts', {}).items()):
        lines.append(f"| {k} | {_f(r.get('mean'))} | "
                     f"[{_f(r.get('low'))}, {_f(r.get('high'))}] | "
                     f"{_f(r.get('p'), '.3g')} | {_f(r.get('p_holm'), '.3g')} |")
    return '\n'.join(lines)


def _g2_section(g):
    lines = ['', '### G2 — Predictive theory', '']
    lines.append(f"Status: **{g.get('status')}**. Preregistered strongest "
                 f"comparator: `{g.get('strongest_comparator')}`. Threshold: "
                 f"{g.get('threshold')} relative Brier improvement. "
                 f"{g.get('zero_denominator_rule')}.")
    lines.append('')
    lines.append('| Predictor | confirmation mean Brier |')
    lines.append('|---|---|')
    for p, b in sorted(g.get('brier_by_predictor', {}).items()):
        lines.append(f"| {p} | {_f(b, '.4f')} |")
    lines.append('')
    if g.get('brier_by_predictor_all_families'):
        lines.append('All-families Brier (disclosed sensitivity; includes the '
                     'withheld family and is not a primary estimand): ' +
                     '; '.join(f"`{p}` {_f(b, '.4f')}" for p, b in
                               sorted(g['brier_by_predictor_all_families'].items())) + '.')
        lines.append('')
    lines.append('| Comparator | relative improvement | 95% CI | n worlds | '
                 'zero-denom worlds | p | p_holm |')
    lines.append('|---|---|---|---|---|---|---|')
    for c, r in sorted(g.get('comparators', {}).items()):
        lines.append(f"| {c} | {_f(r.get('mean'))} | "
                     f"[{_f(r.get('low'))}, {_f(r.get('high'))}] | "
                     f"{r.get('n_worlds')} | {len(r.get('zero_denominator_worlds', []))} | "
                     f"{_f(r.get('p'), '.3g')} | {_f(r.get('p_holm'), '.3g')} |")
    return '\n'.join(lines)


def _g3_section(g):
    note = g.get('note') or g.get('observational_indistinguishability')
    lines = ['', '### G3 — Mechanism discrimination', '']
    lines.append(f"Status: **{g.get('status')}**. {g.get('primary_contrast')}. "
                 f"Threshold {g.get('meaningful_effect')}. {note}.")
    lines.append('')
    lines.append('| Family | near16 − far16 | 95% CI | n worlds | p | p_holm |')
    lines.append('|---|---|---|---|---|---|')
    for fam, r in sorted(g.get('by_family', {}).items()):
        lines.append(f"| {fam} | {_f(r.get('mean'))} | "
                     f"[{_f(r.get('low'))}, {_f(r.get('high'))}] | "
                     f"{r.get('n_worlds', r.get('n'))} | {_f(r.get('p'), '.3g')} | "
                     f"{_f(r.get('p_holm'), '.3g')} |")
    lines.append('')
    lines.append('Pooled contrasts:')
    for k, r in g.get('pooled', {}).items():
        lines.append(f"- `{k}`: {_ci(r)}")
    lines.append('')
    lines.append(f"Observational indistinguishability: "
                 f"{g.get('observational_indistinguishability')}.")
    return '\n'.join(lines)


def _g4_section(g):
    lines = ['', '### G4 — Autonomous utility', '']
    lines.append(f"Status: **{g.get('status')}**. Preregistered primary baseline: "
                 f"`{g.get('strongest_baseline')}`. Threshold: "
                 f"{g.get('threshold_pp')} accuracy points. {g.get('note')}.")
    lines.append('')
    lines.append(f"Policy mean exact success: {_f(g.get('policy_accuracy'))}. "
                 "All frozen baseline contrasts (Holm-adjusted over baselines):")
    lines.append('')
    lines.append('| Baseline condition | mean diff | 95% CI | baseline acc | p | p_holm |')
    lines.append('|---|---|---|---|---|---|')
    for cond, r in sorted(g.get('all_contrasts', {}).items()):
        lines.append(f"| {cond} | {_f(r.get('mean'))} | "
                     f"[{_f(r.get('low'))}, {_f(r.get('high'))}] | "
                     f"{_f(r.get('baseline_accuracy'))} | "
                     f"{_f(r.get('p'), '.3g')} | {_f(r.get('p_holm'), '.3g')} |")
    return '\n'.join(lines)


def _g5_section(g):
    lines = ['', '### G5 — Transfer', '']
    lines.append(f"Status: **{g.get('status')}**. {g.get('note')}. "
                 f"Noninferiority margin: {g.get('noninferiority_pp')}.")
    lines.append('')
    lines.append('| Cell | G2 relative Brier | G2 CI | G2 p_holm | '
                 'G4 policy diff | G4 CI | G4 p_holm |')
    lines.append('|---|---|---|---|---|---|---|')
    for cell, obj in sorted(g.get('cells', {}).items()):
        g2 = obj.get('g2', {})
        g4 = obj.get('g4', {})
        lines.append(f"| {cell} | {_f(g2.get('mean'))} | "
                     f"[{_f(g2.get('low'))}, {_f(g2.get('high'))}] | "
                     f"{_f(g2.get('p_holm'), '.3g')} | {_f(g4.get('mean'))} | "
                     f"[{_f(g4.get('low'))}, {_f(g4.get('high'))}] | "
                     f"{_f(g4.get('p_holm'), '.3g')} |")
    return '\n'.join(lines)


def _g6_section(g):
    lines = ['', '### G6 — Shape and boundary prediction', '']
    lines.append(f"Status: **{g.get('status')}**. {g.get('note')}. "
                 f"Regret threshold: {g.get('regret_threshold_pp')}.")
    lines.append('')
    lines.append('Curve MAE comparison (theory vs curve comparators, '
                 'positive = comparator worse):')
    for c, r in sorted(g.get('curve_mae_comparators', {}).items()):
        lines.append(f"- `{c}`: {_ci(r)} (n cells {r.get('n_cells')})")
    lines.append('')
    lines.append(f"Regret: {_ci(g.get('regret', {}))} "
                 f"(n cells {g.get('regret', {}).get('n_cells')}).")
    shapes = g.get('shapes', {}).get('counts', {})
    lines.append(f"Observed shape counts: {shapes}.")
    lines.append('')
    lines.append('| Cell (world|model) | shape | observed curve |')
    lines.append('|---|---|---|')
    for cell, obj in sorted(g.get('shapes', {}).get('cells', {}).items()):
        curve = {str(k): round(float(v), 3)
                 for k, v in sorted(obj['curve'].items(),
                                    key=lambda kv: int(kv[0]))}
        lines.append(f"| {cell} | {obj['shape']} | {curve} |")
    return '\n'.join(lines)


def _dev_section(lock=None):
    path = protocol.public_run_dir('dev-03') / 'predictor_metrics.json'
    if not path.exists():
        return ''
    rep = protocol.read_json(path)
    lines = ['', '## Development evidence (dev-03, non-confirmation)', '']
    fit = rep.get('fit_metadata', {})
    lines.append(f"Fit families: {fit.get('n_fit_families')}; withheld family: "
                 f"`{fit.get('withheld_family')}`; observations: "
                 f"{fit.get('n_observations')} (fit family rows "
                 f"{fit.get('n_fit_observations')}).")
    lock = lock or {}
    strongest = lock.get('g2_strongest_comparator')
    dev_fit = lock.get('g2_development_brier', {})
    dev_withheld = lock.get('g2_development_brier_withheld', {})
    if strongest and strongest in dev_fit:
        lines.append('')
        lines.append(f"Preregistered G2 comparator frozen in the lock: "
                     f"`{strongest}` (selected as the lowest fit-family Brier on "
                     f"dev-03 before confirmation). Development fit-family Brier: "
                     f"theory {_f(dev_fit.get('theory'), '.4f')} vs "
                     f"{strongest} {_f(dev_fit.get(strongest), '.4f')}; "
                     f"development withheld-family Brier: theory "
                     f"{_f(dev_withheld.get('theory'), '.4f')} vs {strongest} "
                     f"{_f(dev_withheld.get(strongest), '.4f')}. These are "
                     f"development-only values, not confirmation evidence.")
    lines.append('')
    lines.append('| Predictor | all Brier | fit-family Brier | withheld-family Brier |')
    lines.append('|---|---|---|---|')
    predictor_names = ('constant', 'additive', 'length_count', 'saturation',
                       'flexible', 'theory')
    for name in predictor_names:
        entry = rep.get(name)
        if not isinstance(entry, dict) or 'brier' not in entry.get('all', {}):
            continue
        lines.append(f"| {name} | {_f(entry['all']['brier'], '.4f')} | "
                     f"{_f(entry['fit_families']['brier'], '.4f')} | "
                     f"{_f(entry['withheld_family']['brier'], '.4f')} |")
    paired = rep.get('paired_brier', {})
    for scope, label in (('fit_families', 'fit families (primary development scope)'),
                         ('withheld_family', 'withheld family (disclosed)'),
                         ('all', 'all families (disclosed)')):
        block = paired.get(scope, {})
        if not block:
            continue
        lines.append('')
        lines.append(f'Paired relative Brier improvement on {label}; '
                     'positive = theory better:')
        for key, r in sorted(block.items()):
            lines.append(f"- `{key}`: {_ci(r)} (n={r.get('n')})")
    cal = rep.get('policy_calibration', {}).get('chosen', {})
    lines.append('')
    lines.append(f"Policy calibration (fit families only): chosen "
                 f"`near_tolerance={cal.get('near_tolerance')}`, "
                 f"mean chosen size {_f(cal.get('mean_chosen'))}, "
                 f"semantic validity {cal.get('semantics_ok')}/"
                 f"{cal.get('semantics_total')}, "
                 f"choices histogram {cal.get('choices_hist')}. "
                 "This is development evidence only; it was frozen before "
                 "confirmation.")
    return '\n'.join(lines)


def _demo_section():
    path = protocol.public_run_dir('demo-02') / 'accuracy_table.json'
    if not path.exists():
        return ''
    table = protocol.read_json(path)
    lines = ['', '## Reproducible demonstration on genuinely unseen tasks', '']
    lines.append('Fresh seeds 9401, 9402, 1930, 9403 (never used in development or '
                 'confirmation) were evaluated with the frozen lock, the frozen '
                 'policy, and both frozen models. This is a descriptive '
                 'demonstration and is excluded from G0–G6.')
    lines.append('')
    lines.append('| Model\\|World | condition accuracies |')
    lines.append('|---|---|')
    for key, vals in sorted(table.items()):
        lines.append(f"| {key} | {vals} |")
    return '\n'.join(lines)


def main(run_id='conf-02'):
    pub = protocol.public_run_dir(run_id)
    lock = protocol.read_json(pub / 'lock.json')
    gates = protocol.read_json(pub / 'gates.json')
    ver = protocol.read_json(pub / 'verification.json')
    summary = protocol.read_json(pub / 'summary.json')
    lines = []
    lines.append('# NOESIS — Phase 06 Round-2 Report')
    lines.append('## Predictive Theory of Knowledge Activation and Interference '
                 'in Frozen Reasoning Systems')
    lines.append('')
    lines.append(f"Confirmation run: `{run_id}`; dev run: `{lock.get('dev_run_id')}`; "
                 f"frozen baseline commit: `{lock.get('baseline_commit')}`.")
    lines.append(f"Models: {', '.join(sorted(lock.get('models', {})))}; "
                 f"confirmation worlds: {len(lock.get('worlds', []))} "
                 f"({lock.get('n_worlds_plan')} planned); families: "
                 + ', '.join(sorted(lock.get('family_roles', {}))) + '.')
    lines.append(f"Fit families (primary G1-G4/G6): "
                 f"{', '.join(lock.get('fit_families', []))}; withheld family "
                 f"(G5 transfer): `{lock.get('withheld_family')}`; diagnostic "
                 f"families: "
                 f"{', '.join(f for f, r in sorted(lock.get('family_roles', {}).items()) if r == 'diagnostic') or 'none'}.")
    lines.append('')
    lines.append('USD costs are out of scope for Phase 06 and remain `null` in '
                 'all artifacts. Token and request counts are reported as '
                 'integrity/fairness provenance.')
    lines.append('')
    lines.append('## Gate summary')
    lines.append('')
    lines.append(_gate_table(gates))
    lines.append('')
    lines.append('Primary scientific success requires G0–G6 all PASS. Any '
                 'FAIL/INCONCLUSIVE/BLOCKED/NOT_RUN status is reported honestly '
                 'and does not count as PASS.')
    lines.append('')
    lines.append('## Verification (G0)')
    lines.append('')
    lines.append('| Check | Result |')
    lines.append('|---|---|')
    for k, v in sorted(gates.get('G0', {}).get('checks', {}).items()):
        lines.append(f"| {k} | {v} |")
    lines.append('')
    lines.append('Reconstruction audit:')
    lines.append('')
    lines.append('```json')
    lines.append(json.dumps(gates.get('G0', {}).get('audit', {}),
                            indent=2, sort_keys=True))
    lines.append('```')
    lines.append('')
    if ver.get('problems'):
        lines.append(f"Verification problems (first entries): `{ver['problems'][:5]}`")
    else:
        lines.append('Verification problems: none.')
    lines.append('')
    lines.append('## Confirmation results by gate')
    lines.append(_g1_section(gates.get('G1', {})))
    lines.append(_g2_section(gates.get('G2', {})))
    lines.append(_g3_section(gates.get('G3', {})))
    lines.append(_g4_section(gates.get('G4', {})))
    lines.append(_g5_section(gates.get('G5', {})))
    lines.append(_g6_section(gates.get('G6', {})))
    lines.append('')
    lines.append('## Models and families')
    lines.append('')
    lines.append('| Model | rows | unique requests | failed | input tokens | '
                 'output tokens | total tokens | USD |')
    lines.append('|---|---|---|---|---|---|---|---|')
    for model, s in sorted(summary.items()):
        c = s.get('costs', {})
        usd = c.get('usd')
        lines.append(f"| {model} | {s.get('rows')} | {c.get('requests')} | "
                     f"{s.get('failed', c.get('failed'))} | {c.get('input')} | "
                     f"{c.get('output')} | {c.get('tokens')} | "
                     f"{'null' if usd is None else usd} |")
    lines.append('')
    lines.append('Model/family disaggregation is reported under G1/G3/G5 '
                 'above; all intervals are paired world-level bootstrap '
                 'intervals with Holm correction where preregistered.')
    lines.append('')
    lines.append('## Round-2 provenance and disclosed exploratory pilots')
    lines.append('')
    lines.append('- Round-1 artifacts (`experiments/phase06`, '
                 '`results/phase06/conf-01`, `dev-02`, `demo-01`, '
                 '`PHASE06_PLAN.md`, `PHASE06_REPORT.md`) are preserved '
                 'untouched; round-2 is a separate preregistered protocol.')
    lines.append('- Round-2 families `conversion` (fit) and '
                 '`chain_conversion` (withheld) are derived from the public '
                 'BIG-bench `novel_systems` task, checked in as '
                 '`experiments/phase06_v2/public_conversion_fixture.json` with '
                 'source URL and SHA-256 recorded in the fixture and world '
                 'provenance.')
    lines.append('- Exploratory development pilots `pilot-v2-01` through '
                 '`pilot-v2-19` were run privately under '
                 '`/data/yjh/noesis_private/phase06/` while selecting the '
                 'round-2 design. They were not preregistered, are not '
                 'confirmation evidence, and are disclosed in '
                 '`PHASE06_RETRY_PLAN.md`. Their raw receipts remain outside '
                 'the repository.')
    lines.append('- The fit-family restriction for primary G1-G4/G6 and the '
                 'lock-designated withheld family for G5 are recorded in '
                 '`lock.json`; thresholds were retained from round 1 and were '
                 'not weakened after confirmation exposure.')
    lines.append(_dev_section(lock))
    lines.append(_demo_section())
    lines.append('')
    lines.append('## Figures')
    lines.append('')
    lines.append('All figures are generated by `experiments/phase06_v2/figures.py` '
                 'from the verified confirmation rows and gates:')
    lines.append('')
    lines.append('- `results/phase06_v2/conf-02/figures/fig1_primary_contrasts.png|pdf`')
    lines.append('- `results/phase06_v2/conf-02/figures/fig2_predictor_brier.png|pdf`')
    lines.append('- `results/phase06_v2/conf-02/figures/fig3_activation_curves.png|pdf`')
    lines.append('- `results/phase06_v2/conf-02/figures/fig4_interventions.png|pdf`')
    lines.append('- `results/phase06_v2/conf-02/figures/fig5_policy_vs_baselines.png|pdf`')
    lines.append('- `results/phase06_v2/conf-02/figures/fig6_transfer_cells.png|pdf`')
    lines.append('- `results/phase06_v2/conf-02/figures/fig7_curve_shapes.png|pdf`')
    lines.append('')
    lines.append('## Claim-to-evidence matrix')
    lines.append('')
    lines.append('| Claim | Gate | Status | Evidence path |')
    lines.append('|---|---|---|---|')
    lines.append('| Independently verifiable raw inference and frozen lock | G0 | '
                 f"**{gates.get('G0', {}).get('status')}** | "
                 f"`results/phase06_v2/{run_id}/verification.json`, "
                 f"`results/phase06_v2/{run_id}/lock.json` |")
    lines.append('| Adding valid knowledge causally harms reasoning under matched '
                 'controls | G1 | '
                 f"**{gates.get('G1', {}).get('status')}** | "
                 f"`results/phase06_v2/{run_id}/gates.json` (`G1`) |")
    lines.append('| Compact theory predicts unseen combinations better than '
                 'frozen comparators | G2 | '
                 f"**{gates.get('G2', {}).get('status')}** | "
                 f"`results/phase06_v2/{run_id}/gates.json` (`G2`) |")
    lines.append('| Applicability confusion is distinguished from a pure load '
                 'rival | G3 | '
                 f"**{gates.get('G3', {}).get('status')}** | "
                 f"`results/phase06_v2/{run_id}/gates.json` (`G3`) |")
    lines.append('| Frozen policy improves autonomous reasoning success | G4 | '
                 f"**{gates.get('G4', {}).get('status')}** | "
                 f"`results/phase06_v2/{run_id}/gates.json` (`G4`) |")
    lines.append('| Transfer to withheld family and both models | G5 | '
                 f"**{gates.get('G5', {}).get('status')}** | "
                 f"`results/phase06_v2/{run_id}/gates.json` (`G5`) |")
    lines.append('| Activation curve shape and bounded regret predicted | G6 | '
                 f"**{gates.get('G6', {}).get('status')}** | "
                 f"`results/phase06_v2/{run_id}/gates.json` (`G6`) |")
    lines.append('')
    lines.append('## Limitations and negative results')
    lines.append('')
    lines.append('- API-only behavior cannot identify an internal neural '
                 'mechanism; G3 is a behavioral contrast only.')
    lines.append('- `chain_conversion` is the single withheld family; primary '
                 'G1-G4/G6 estimation uses the fit families only and transfer '
                 'claims are scoped to the families and frozen model '
                 'identities tested.')
    lines.append('- G5 transfer is ceiling-limited on the withheld public '
                 'family if the frozen models solve the core at feasible '
                 'loads; any non-significant or noninferiority-limited G5 '
                 'status is reported as observed, not relabeled.')
    lines.append('- The compact theory contains no explicit near/far term, so '
                 'G3 tests a mechanism hypothesis rather than a theory claim.')
    lines.append('- Any gate not at PASS is a negative/inconclusive result for '
                 'that claim and is preserved as such; thresholds were not '
                 'weakened after confirmation.')
    lines.append('- Dollar costs are out of scope and remain null; no monetary '
                 'efficiency claim is made.')
    lines.append('')
    lines.append('## Reproduction')
    lines.append('')
    lines.append('```bash')
    lines.append('# verify the frozen lock')
    lines.append('PYTHONPATH=. python3 -c "from experiments.phase06_v2 import confirmation; '
                 'print(confirmation.verify_lock(\'conf-02\'))"')
    lines.append('# reconstruct all scores from private raw receipts and recompute gates')
    lines.append('PYTHONPATH=. python3 -m experiments.phase06_v2.finalize conf-02')
    lines.append('# regenerate figures (requires numpy+matplotlib)')
    lines.append('PYTHONPATH=. /data/yjh/venv-04r/bin/python -m experiments.phase06_v2.figures conf-02')
    lines.append('# rerun the unseen-task demonstration (live, small diagnostic grid)')
    lines.append('PYTHONPATH=. python3 -m experiments.phase06_v2.demo demo-02 --mode live')
    lines.append('```')
    lines.append('')
    lines.append('## Recommendation for the next phase')
    lines.append('')
    failed = [g for g in ('G0', 'G1', 'G2', 'G3', 'G4', 'G5', 'G6')
              if gates.get(g, {}).get('status') != 'PASS']
    if not failed:
        lines.append('All gates passed. A subsequent phase may build on the '
                     'validated theory, but must use a new independent '
                     'confirmation pool and must not reuse these worlds.')
    else:
        lines.append('The following gates did not meet the preregistered '
                     f'criteria: {failed}. The next phase should address these '
                     'specific failures with a new preregistered protocol and a '
                     'fresh independent world pool; no Phase 07 work is started '
                     'automatically.')
    lines.append('')
    text = '\n'.join(lines)
    path = ROOT / 'PHASE06_RETRY_REPORT.md'
    path.write_text(text)
    print('wrote', path, 'bytes', len(text.encode()))
    return path


if __name__ == '__main__':
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else 'conf-02')
