# NOESIS — Phase 06 Round-2 Report
## Predictive Theory of Knowledge Activation and Interference in Frozen Reasoning Systems

Confirmation run: `conf-02`; dev run: `dev-03`; frozen baseline commit: `cb873119b9e9212f1cb60be9ba86a4cf5a6f62ac`.
Models: Claude-5-opus, GPT-5.4; confirmation worlds: 48 (48 planned); families: arithmetic, chain_conversion, conversion, graph, routing.
Fit families (primary G1-G4/G6): routing, arithmetic, conversion; withheld family (G5 transfer): `chain_conversion`; diagnostic families: graph.

USD costs are out of scope for Phase 06 and remain `null` in all artifacts. Token and request counts are reported as integrity/fairness provenance.

## Gate summary

| Gate | Status | Primary evidence |
|---|---|---|
| G0 Integrity | **PASS** | 9/9 checks true; 7584 rows; 7584 raw receipts verified |
| G1 Causal identification | **FAIL** | significant families: []; threshold 0.05 |
| G2 Predictive theory | **FAIL** | vs flexible: -0.027 [-0.059, +0.003], p=0.959, p_holm=0.959; threshold 0.1 |
| G3 Mechanism discrimination | **FAIL** | significant families: []; threshold 0.02 |
| G4 Autonomous utility | **PASS** | vs baseline_learned_reranker: +0.403 [+0.299, +0.507], p=0.0001, p_holm=0.0008; threshold 0.03 pp |
| G5 Transfer | **FAIL** | withheld family positive both models: False; noninferiority ok: False; models=2 |
| G6 Shape and boundary | **FAIL** | regret +0.076 [+0.028, +0.132], p=0.0002; shapes {'ambiguous': 8, 'monotone': 4, 'nonmonotone': 18, 'plateau': 42}; threshold 0.02 pp |

Primary scientific success requires G0–G6 all PASS. Any FAIL/INCONCLUSIVE/BLOCKED/NOT_RUN status is reported honestly and does not count as PASS.

## Verification (G0)

| Check | Result |
|---|---|
| all_rows_status_ok | True |
| expected_rows_complete | True |
| lock_verified | True |
| no_duplicate_labels | True |
| no_evaluator_leakage | True |
| no_unaccounted_missing_rows | True |
| raw_receipts_verified | True |
| score_reconstruction_zero_mismatch | True |
| worlds_match_lock | True |

Reconstruction audit:

```json
{
  "duplicate_labels": 0,
  "extra_labels": 0,
  "missing_expected": 0,
  "n_expected": 7584,
  "n_failed": 0,
  "n_ok": 7584,
  "n_parse_failures": 325,
  "n_rows": 7584,
  "parsed_mismatch": 0,
  "raw_digest_mismatch": 0,
  "raw_invalid": 0,
  "raw_missing": 0,
  "raw_verified": 7584,
  "score_mismatch": 0
}
```

Verification problems: none.

## Confirmation results by gate

### G1 — Causal identification

Status: **FAIL**. Primary contrast: far_16 - neutral_16 (negative = harmful interference). Threshold: 0.05. requires negative effect <= -meaningful_effect, 95% CI upper bound < 0, Holm-adjusted p <= 0.05 in >=2 independent families.

| Family | far16 − neutral16 | 95% CI | n worlds | p | p_holm |
|---|---|---|---|---|---|
| arithmetic | -0.042 | [-0.146, 0.042] | 12 | 0.283 | 0.85 |
| conversion | 0.000 | [0.000, 0.000] | 12 | 1 | 1 |
| routing | -0.042 | [-0.167, 0.062] | 12 | 0.307 | 0.85 |

All matched counts (exploratory, Holm over six counts):

| Contrast | mean | 95% CI | p | p_holm |
|---|---|---|---|---|
| far_16_minus_neutral_16 | -0.028 | [-0.083, 0.021] | 0.171 | 0.684 |
| far_24_minus_neutral_24 | 0.028 | [-0.035, 0.090] | 0.832 | 1 |
| far_32_minus_neutral_32 | 0.014 | [-0.042, 0.069] | 0.736 | 1 |
| far_4_minus_neutral_4 | 0.000 | [-0.069, 0.069] | 0.531 | 1 |
| far_8_minus_neutral_8 | -0.056 | [-0.125, 0.014] | 0.0759 | 0.379 |

### G2 — Predictive theory

Status: **FAIL**. Preregistered strongest comparator: `flexible`. Threshold: 0.1 relative Brier improvement. worlds with comparator Brier == 0 excluded from relative improvement and reported; absolute paired Brier reported as sensitivity.

| Predictor | confirmation mean Brier |
|---|---|
| additive | 0.2359 |
| constant | 0.2611 |
| flexible | 0.0515 |
| length_count | 0.2362 |
| saturation | 0.0783 |
| theory | 0.0512 |

All-families Brier (disclosed sensitivity; includes the withheld family and is not a primary estimand): `additive` 0.2398; `constant` 0.2464; `flexible` 0.0532; `length_count` 0.2398; `saturation` 0.0847; `theory` 0.0618.

| Comparator | relative improvement | 95% CI | n worlds | zero-denom worlds | p | p_holm |
|---|---|---|---|---|---|---|
| additive | 0.802 | [0.753, 0.850] | 36 | 0 | 0.0001 | 0.0005 |
| constant | 0.827 | [0.783, 0.870] | 36 | 0 | 0.0001 | 0.0005 |
| flexible | -0.027 | [-0.059, 0.003] | 36 | 0 | 0.959 | 0.959 |
| length_count | 0.803 | [0.754, 0.851] | 36 | 0 | 0.0001 | 0.0005 |
| saturation | 0.411 | [0.278, 0.548] | 36 | 0 | 0.0001 | 0.0005 |

### G3 — Mechanism discrimination

Status: **FAIL**. near_16 - far_16 (positive under applicability-sensitive terms; pure length/count predicts zero). Threshold 0.02. near/far features overlap in mean tokens and count; only public applicability structure distinguishes them; API-only data cannot identify an internal neural mechanism.

| Family | near16 − far16 | 95% CI | n worlds | p | p_holm |
|---|---|---|---|---|---|
| arithmetic | 0.042 | [-0.042, 0.125] | 12 | 0.217 | 0.652 |
| conversion | -0.021 | [-0.062, 0.000] | 12 | 1 | 1 |
| routing | 0.042 | [-0.062, 0.146] | 12 | 0.263 | 0.652 |

Pooled contrasts:
- `compete4_minus_neutral16`: -0.031 [-0.083, +0.021], p=0.324
- `near16_minus_far16`: +0.021 [-0.021, +0.069], p=0.225

Observational indistinguishability: near/far features overlap in mean tokens and count; only public applicability structure distinguishes them; API-only data cannot identify an internal neural mechanism.

### G4 — Autonomous utility

Status: **PASS**. Preregistered primary baseline: `baseline_learned_reranker`. Threshold: 0.03 accuracy points. primary comparator baseline is frozen in the lock before confirmation (no post-hoc winner selection); all baseline contrasts reported with Holm adjustment.

Policy mean exact success: 0.736. All frozen baseline contrasts (Holm-adjusted over baselines):

| Baseline condition | mean diff | 95% CI | baseline acc | p | p_holm |
|---|---|---|---|---|---|
| baseline_first_k | 0.569 | [0.458, 0.674] | 0.167 | 0.0001 | 0.0008 |
| baseline_full | 0.083 | [-0.007, 0.181] | 0.653 | 0.0456 | 0.0588 |
| baseline_full_raw | 0.083 | [0.000, 0.174] | 0.653 | 0.0294 | 0.0588 |
| baseline_learned_reranker | 0.403 | [0.299, 0.507] | 0.333 | 0.0001 | 0.0008 |
| baseline_mmr | 0.403 | [0.299, 0.507] | 0.333 | 0.0001 | 0.0008 |
| baseline_none | 0.722 | [0.646, 0.799] | 0.014 | 0.0001 | 0.0008 |
| baseline_random | 0.653 | [0.556, 0.750] | 0.083 | 0.0001 | 0.0008 |
| baseline_semantic | 0.403 | [0.299, 0.507] | 0.333 | 0.0001 | 0.0008 |
| matched_first_k | 0.722 | [0.646, 0.799] | 0.014 | 0.0001 | n/a |
| matched_learned_reranker | -0.028 | [-0.083, 0.028] | 0.764 | 0.857 | n/a |
| matched_mmr | 0.542 | [0.431, 0.653] | 0.194 | 0.0001 | n/a |
| matched_random | 0.736 | [0.660, 0.812] | 0.000 | 0.0001 | n/a |
| matched_semantic | 0.521 | [0.403, 0.632] | 0.215 | 0.0001 | n/a |

### G5 — Transfer

Status: **FAIL**. requires positive adjusted G2 and G4 evidence in lock-designated withheld family chain_conversion for each frozen model identity and no cell below -2pp. Noninferiority margin: 0.02.

| Cell | G2 relative Brier | G2 CI | G2 p_holm | G4 policy diff | G4 CI | G4 p_holm |
|---|---|---|---|---|---|---|
| arithmetic:Claude-5-opus | 0.226 | [0.163, 0.284] | 0.0002 | 1.000 | [1.000, 1.000] | 0.0002 |
| arithmetic:GPT-5.4 | 0.011 | [-0.009, 0.029] | 0.223 | 0.083 | [0.000, 0.208] | 0.223 |
| chain_conversion:Claude-5-opus | -0.568 | [-0.637, -0.505] | 1 | -1.000 | [-1.000, -1.000] | 1 |
| chain_conversion:GPT-5.4 | -0.785 | [-0.920, -0.641] | 1 | 0.000 | [0.000, 0.000] | 1 |
| conversion:Claude-5-opus | -0.043 | [-0.210, 0.105] | 1 | 0.000 | [0.000, 0.000] | 1 |
| conversion:GPT-5.4 | -0.170 | [-0.232, -0.105] | 1 | 0.000 | [0.000, 0.000] | 1 |
| routing:Claude-5-opus | 0.061 | [-0.075, 0.200] | 0.194 | 0.958 | [0.875, 1.000] | 0.0002 |
| routing:GPT-5.4 | -0.012 | [-0.040, 0.016] | 0.8 | 0.375 | [0.167, 0.625] | 0.0008 |

### G6 — Shape and boundary prediction

Status: **FAIL**. regret is policy_chosen minus diagnostic best tested activation size in the same public-prefix policy class; no global oracle. Regret threshold: 0.02.

Curve MAE comparison (theory vs curve comparators, positive = comparator worse):
- `length_count`: +0.393 [+0.359, +0.426], p=0.0001, p_holm=0.0002 (n cells 72)
- `saturation`: +0.057 [+0.036, +0.079], p=0.0001, p_holm=0.0002 (n cells 72)

Regret: +0.076 [+0.028, +0.132], p=0.0002 (n cells 72).
Observed shape counts: {'ambiguous': 8, 'monotone': 4, 'nonmonotone': 18, 'plateau': 42}.

| Cell (world|model) | shape | observed curve |
|---|---|---|
| confa13201|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 1.0, '48': 1.0} |
| confa13201|GPT-5.4 | monotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.0, '48': 0.5} |
| confa13202|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 1.0, '48': 1.0} |
| confa13202|GPT-5.4 | monotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.0, '48': 0.5} |
| confa13203|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 1.0, '48': 1.0} |
| confa13203|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.5, '48': 0.5} |
| confa13204|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 1.0, '48': 1.0} |
| confa13204|GPT-5.4 | ambiguous | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.0, '48': 0.0} |
| confa13205|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 1.0, '48': 1.0} |
| confa13205|GPT-5.4 | ambiguous | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.0, '48': 0.0} |
| confa13206|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 1.0, '48': 1.0} |
| confa13206|GPT-5.4 | monotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.0, '48': 1.0} |
| confa13207|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 1.0, '48': 1.0} |
| confa13207|GPT-5.4 | ambiguous | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.0, '48': 0.0} |
| confa13208|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 1.0, '48': 1.0} |
| confa13208|GPT-5.4 | ambiguous | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.0, '48': 0.0} |
| confa13209|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 1.0, '48': 1.0} |
| confa13209|GPT-5.4 | ambiguous | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.0, '48': 0.0} |
| confa13210|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 1.0, '48': 1.0} |
| confa13210|GPT-5.4 | ambiguous | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.0, '48': 0.0} |
| confa13211|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 1.0, '48': 1.0} |
| confa13211|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.5, '48': 0.0} |
| confa13212|Claude-5-opus | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 1.0, '24': 0.0, '32': 1.0, '48': 1.0} |
| confa13212|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 1.0, '24': 0.0, '32': 0.0, '48': 0.5} |
| confc1100|Claude-5-opus | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1100|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 0.5, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1101|Claude-5-opus | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1101|GPT-5.4 | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1102|Claude-5-opus | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1102|GPT-5.4 | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1103|Claude-5-opus | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1103|GPT-5.4 | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1104|Claude-5-opus | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1104|GPT-5.4 | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1105|Claude-5-opus | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1105|GPT-5.4 | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1106|Claude-5-opus | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1106|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 0.5, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1107|Claude-5-opus | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1107|GPT-5.4 | plateau | {'0': 1.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1108|Claude-5-opus | nonmonotone | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 0.5, '48': 1.0} |
| confc1108|GPT-5.4 | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1109|Claude-5-opus | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1109|GPT-5.4 | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1110|Claude-5-opus | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1110|GPT-5.4 | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1111|Claude-5-opus | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confc1111|GPT-5.4 | plateau | {'0': 0.0, '2': 1.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr13001|Claude-5-opus | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 0.5, '48': 0.5} |
| confr13001|GPT-5.4 | ambiguous | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.0, '48': 0.0} |
| confr13002|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr13002|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 0.0, '32': 0.0, '48': 0.0} |
| confr13003|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr13003|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.5, '16': 0.0, '24': 0.0, '32': 0.0, '48': 0.5} |
| confr13004|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr13004|GPT-5.4 | monotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.0, '48': 0.5} |
| confr13005|Claude-5-opus | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 0.5, '32': 1.0, '48': 1.0} |
| confr13005|GPT-5.4 | ambiguous | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.0, '32': 0.0, '48': 0.0} |
| confr13006|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr13006|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.5, '16': 0.5, '24': 0.5, '32': 0.5, '48': 0.0} |
| confr13007|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr13007|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.5, '16': 1.0, '24': 0.5, '32': 0.5, '48': 0.5} |
| confr13008|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr13008|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.5, '16': 0.5, '24': 0.0, '32': 0.5, '48': 0.0} |
| confr13009|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.5, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr13009|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.5, '24': 0.0, '32': 0.0, '48': 0.0} |
| confr13010|Claude-5-opus | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 0.5, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr13010|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 0.5, '32': 0.0, '48': 0.5} |
| confr13011|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr13011|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.5, '16': 0.0, '24': 0.5, '32': 0.0, '48': 0.0} |
| confr13012|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr13012|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.5, '16': 0.0, '24': 0.5, '32': 0.0, '48': 0.5} |

## Models and families

| Model | rows | unique requests | failed | input tokens | output tokens | total tokens | USD |
|---|---|---|---|---|---|---|---|
| Claude-5-opus | 3792 | 3569 | 0 | 3734565 | 4692040 | 8426605 | null |
| GPT-5.4 | 3792 | 3567 | 0 | 2609790 | 678510 | 3288300 | null |

Model/family disaggregation is reported under G1/G3/G5 above; all intervals are paired world-level bootstrap intervals with Holm correction where preregistered.

## Round-2 provenance and disclosed exploratory pilots

- Round-1 artifacts (`experiments/phase06`, `results/phase06/conf-01`, `dev-02`, `demo-01`, `PHASE06_PLAN.md`, `PHASE06_REPORT.md`) are preserved untouched; round-2 is a separate preregistered protocol.
- Round-2 families `conversion` (fit) and `chain_conversion` (withheld) are derived from the public BIG-bench `novel_systems` task, checked in as `experiments/phase06_v2/public_conversion_fixture.json` with source URL and SHA-256 recorded in the fixture and world provenance.
- Exploratory development pilots `pilot-v2-01` through `pilot-v2-19` were run privately under `/data/yjh/noesis_private/phase06/` while selecting the round-2 design. They were not preregistered, are not confirmation evidence, and are disclosed in `PHASE06_RETRY_PLAN.md`. Their raw receipts remain outside the repository.
- The fit-family restriction for primary G1-G4/G6 and the lock-designated withheld family for G5 are recorded in `lock.json`; thresholds were retained from round 1 and were not weakened after confirmation exposure.

## Development evidence (dev-03, non-confirmation)

Fit families: ['routing', 'arithmetic', 'conversion']; withheld family: `chain_conversion`; observations: 1296 (fit family rows 966).

Preregistered G2 comparator frozen in the lock: `flexible` (selected as the lowest fit-family Brier on dev-03 before confirmation). Development fit-family Brier: theory 0.1279 vs flexible 0.1266; development withheld-family Brier: theory 0.0329 vs flexible 0.0220. These are development-only values, not confirmation evidence.

| Predictor | all Brier | fit-family Brier | withheld-family Brier |
|---|---|---|---|
| constant | 0.2020 | 0.2226 | 0.1419 |
| additive | 0.1999 | 0.2196 | 0.1420 |
| length_count | 0.1994 | 0.2194 | 0.1410 |
| saturation | 0.1249 | 0.1443 | 0.0678 |
| flexible | 0.1000 | 0.1266 | 0.0220 |
| theory | 0.1037 | 0.1279 | 0.0329 |

Paired relative Brier improvement on fit families (primary development scope); positive = theory better:
- `theory_vs_additive`: +0.702 [+0.536, +0.860], p=0.0001 (n=9)
- `theory_vs_constant`: +0.749 [+0.598, +0.883], p=0.0001 (n=9)
- `theory_vs_flexible`: -0.121 [-0.316, -0.009], p=0.994 (n=9)
- `theory_vs_length_count`: +0.703 [+0.538, +0.859], p=0.0001 (n=9)
- `theory_vs_saturation`: +0.403 [+0.141, +0.672], p=0.0012 (n=9)

Paired relative Brier improvement on withheld family (disclosed); positive = theory better:
- `theory_vs_additive`: +0.806 [+0.806, +0.806], p=0.0001 (n=3)
- `theory_vs_constant`: +0.758 [+0.758, +0.758], p=0.0001 (n=3)
- `theory_vs_flexible`: -0.259 [-0.259, -0.258], p=1 (n=3)
- `theory_vs_length_count`: +0.804 [+0.804, +0.804], p=0.0001 (n=3)
- `theory_vs_saturation`: +0.648 [+0.648, +0.648], p=0.0001 (n=3)

Paired relative Brier improvement on all families (disclosed); positive = theory better:
- `theory_vs_additive`: +0.728 [+0.599, +0.843], p=0.0001 (n=12)
- `theory_vs_constant`: +0.752 [+0.635, +0.851], p=0.0001 (n=12)
- `theory_vs_flexible`: -0.156 [-0.306, -0.047], p=1 (n=12)
- `theory_vs_length_count`: +0.728 [+0.601, +0.842], p=0.0001 (n=12)
- `theory_vs_saturation`: +0.464 [+0.253, +0.668], p=0.0001 (n=12)

Policy calibration (fit families only): chosen `near_tolerance=0.1`, mean chosen size 15.000, semantic validity 18/18, choices histogram {'1': 6, '12': 6, '32': 6}. This is development evidence only; it was frozen before confirmation.

## Reproducible demonstration on genuinely unseen tasks

Fresh seeds 9401, 9402, 1930, 9403 (never used in development or confirmation) were evaluated with the frozen lock, the frozen policy, and both frozen models. This is a descriptive demonstration and is excluded from G0–G6.

| Model\|World | condition accuracies |
|---|---|
| demoa9402|Claude-5-opus | {'act_16': 1, 'act_24': 1, 'act_8': 0, 'baseline_full': 0, 'core': 1, 'policy_chosen': 1} |
| demoa9402|GPT-5.4 | {'act_16': 1, 'act_24': 1, 'act_8': 0, 'baseline_full': 0, 'core': 1, 'policy_chosen': 1} |
| democ1930|Claude-5-opus | {'act_16': 1, 'act_24': 1, 'act_8': 1, 'baseline_full': 1, 'core': 1, 'policy_chosen': 1} |
| democ1930|GPT-5.4 | {'act_16': 1, 'act_24': 1, 'act_8': 1, 'baseline_full': 1, 'core': 1, 'policy_chosen': 1} |
| demok9403|Claude-5-opus | {'act_16': 1, 'act_24': 1, 'act_8': 1, 'baseline_full': 1, 'core': 1, 'policy_chosen': 0} |
| demok9403|GPT-5.4 | {'act_16': 1, 'act_24': 1, 'act_8': 1, 'baseline_full': 1, 'core': 1, 'policy_chosen': 1} |
| demor9401|Claude-5-opus | {'act_16': 0, 'act_24': 1, 'act_8': 1, 'baseline_full': 1, 'core': 1, 'policy_chosen': 1} |
| demor9401|GPT-5.4 | {'act_16': 1, 'act_24': 1, 'act_8': 1, 'baseline_full': 0, 'core': 1, 'policy_chosen': 1} |

## Figures

All figures are generated by `experiments/phase06_v2/figures.py` from the verified confirmation rows and gates:

- `results/phase06_v2/conf-02/figures/fig1_primary_contrasts.png|pdf`
- `results/phase06_v2/conf-02/figures/fig2_predictor_brier.png|pdf`
- `results/phase06_v2/conf-02/figures/fig3_activation_curves.png|pdf`
- `results/phase06_v2/conf-02/figures/fig4_interventions.png|pdf`
- `results/phase06_v2/conf-02/figures/fig5_policy_vs_baselines.png|pdf`
- `results/phase06_v2/conf-02/figures/fig6_transfer_cells.png|pdf`
- `results/phase06_v2/conf-02/figures/fig7_curve_shapes.png|pdf`

## Claim-to-evidence matrix

| Claim | Gate | Status | Evidence path |
|---|---|---|---|
| Independently verifiable raw inference and frozen lock | G0 | **PASS** | `results/phase06_v2/conf-02/verification.json`, `results/phase06_v2/conf-02/lock.json` |
| Adding valid knowledge causally harms reasoning under matched controls | G1 | **FAIL** | `results/phase06_v2/conf-02/gates.json` (`G1`) |
| Compact theory predicts unseen combinations better than frozen comparators | G2 | **FAIL** | `results/phase06_v2/conf-02/gates.json` (`G2`) |
| Applicability confusion is distinguished from a pure load rival | G3 | **FAIL** | `results/phase06_v2/conf-02/gates.json` (`G3`) |
| Frozen policy improves autonomous reasoning success | G4 | **PASS** | `results/phase06_v2/conf-02/gates.json` (`G4`) |
| Transfer to withheld family and both models | G5 | **FAIL** | `results/phase06_v2/conf-02/gates.json` (`G5`) |
| Activation curve shape and bounded regret predicted | G6 | **FAIL** | `results/phase06_v2/conf-02/gates.json` (`G6`) |

## Limitations and negative results

- API-only behavior cannot identify an internal neural mechanism; G3 is a behavioral contrast only.
- `chain_conversion` is the single withheld family; primary G1-G4/G6 estimation uses the fit families only and transfer claims are scoped to the families and frozen model identities tested.
- G5 transfer is ceiling-limited on the withheld public family if the frozen models solve the core at feasible loads; any non-significant or noninferiority-limited G5 status is reported as observed, not relabeled.
- The compact theory contains no explicit near/far term, so G3 tests a mechanism hypothesis rather than a theory claim.
- Any gate not at PASS is a negative/inconclusive result for that claim and is preserved as such; thresholds were not weakened after confirmation.
- Dollar costs are out of scope and remain null; no monetary efficiency claim is made.

## Reproduction

```bash
# verify the frozen lock
PYTHONPATH=. python3 -c "from experiments.phase06_v2 import confirmation; print(confirmation.verify_lock('conf-02'))"
# reconstruct all scores from private raw receipts and recompute gates
PYTHONPATH=. python3 -m experiments.phase06_v2.finalize conf-02
# regenerate figures (requires numpy+matplotlib)
PYTHONPATH=. /data/yjh/venv-04r/bin/python -m experiments.phase06_v2.figures conf-02
# rerun the unseen-task demonstration (live, small diagnostic grid)
PYTHONPATH=. python3 -m experiments.phase06_v2.demo demo-02 --mode live
```

## Recommendation for the next phase

The following gates did not meet the preregistered criteria: ['G1', 'G2', 'G3', 'G5', 'G6']. The next phase should address these specific failures with a new preregistered protocol and a fresh independent world pool; no Phase 07 work is started automatically.
