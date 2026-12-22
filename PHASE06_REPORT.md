# NOESIS — Phase 06 Report
## Predictive Theory of Knowledge Activation and Interference in Frozen Reasoning Systems

Confirmation run: `conf-01`; dev run: `dev-02`; frozen baseline commit: `cb873119b9e9212f1cb60be9ba86a4cf5a6f62ac`.
Models: Claude-5-opus, GPT-5.4; confirmation worlds: 48 (48 planned); families: routing, arithmetic, graph.

USD costs are out of scope for Phase 06 and remain `null` in all artifacts. Token and request counts are reported as integrity/fairness provenance.

## Gate summary

| Gate | Status | Primary evidence |
|---|---|---|
| G0 Integrity | **PASS** | 9/9 checks true; 7624 rows; 7624 raw receipts verified |
| G1 Causal identification | **FAIL** | significant families: ['arithmetic']; threshold 0.05 |
| G2 Predictive theory | **FAIL** | vs flexible: +0.088 [+0.037, +0.148], p=0.0001, p_holm=0.0005; threshold 0.1 |
| G3 Mechanism discrimination | **FAIL** | significant families: []; threshold 0.02 |
| G4 Autonomous utility | **PASS** | vs baseline_learned_reranker: +0.599 [+0.448, +0.745], p=0.0001, p_holm=0.0008; threshold 0.03 pp |
| G5 Transfer | **FAIL** | graph positive both models: True; noninferiority ok: False; models=2 |
| G6 Shape and boundary | **FAIL** | regret +0.078 [+0.042, +0.120], p=0.0002; shapes {'nonmonotone': 32, 'plateau': 64}; threshold 0.02 pp |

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
  "n_expected": 7624,
  "n_failed": 0,
  "n_ok": 7624,
  "n_parse_failures": 46,
  "n_rows": 7624,
  "parsed_mismatch": 0,
  "raw_digest_mismatch": 0,
  "raw_invalid": 0,
  "raw_missing": 0,
  "raw_verified": 7624,
  "score_mismatch": 0
}
```

Verification problems: none.

## Confirmation results by gate

### G1 — Causal identification

Status: **FAIL**. Primary contrast: far_16 - neutral_16 (negative = harmful interference). Threshold: 0.05. requires negative effect <= -meaningful_effect, 95% CI upper bound < 0, Holm-adjusted p <= 0.05 in >=2 independent families.

| Family | far16 − neutral16 | 95% CI | n worlds | p | p_holm |
|---|---|---|---|---|---|
| arithmetic | -0.062 | [-0.109, -0.016] | 16 | 0.0099 | 0.0297 |
| graph | 0.000 | [0.000, 0.000] | 16 | 1 | 1 |
| routing | 0.047 | [-0.062, 0.156] | 16 | 0.845 | 1 |

All matched counts (exploratory, Holm over six counts):

| Contrast | mean | 95% CI | p | p_holm |
|---|---|---|---|---|
| far_16_minus_neutral_16 | -0.005 | [-0.047, 0.036] | 0.433 | 1 |
| far_24_minus_neutral_24 | 0.006 | [-0.033, 0.044] | 0.657 | 1 |
| far_32_minus_neutral_32 | -0.023 | [-0.055, 0.008] | 0.126 | 0.56 |
| far_48_minus_neutral_48 | -0.023 | [-0.055, 0.008] | 0.112 | 0.56 |
| far_4_minus_neutral_4 | -0.005 | [-0.036, 0.026] | 0.417 | 1 |
| far_8_minus_neutral_8 | -0.031 | [-0.068, 0.005] | 0.0572 | 0.343 |

### G2 — Predictive theory

Status: **FAIL**. Preregistered strongest comparator: `flexible`. Threshold: 0.1 relative Brier improvement. worlds with comparator Brier == 0 excluded from relative improvement and reported; absolute paired Brier reported as sensitivity.

| Predictor | confirmation mean Brier |
|---|---|
| additive | 0.2461 |
| constant | 0.2441 |
| flexible | 0.0621 |
| length_count | 0.2474 |
| saturation | 0.0669 |
| theory | 0.0612 |

| Comparator | relative improvement | 95% CI | n worlds | zero-denom worlds | p | p_holm |
|---|---|---|---|---|---|---|
| additive | 0.678 | [0.608, 0.747] | 48 | 0 | 0.0001 | 0.0005 |
| constant | 0.762 | [0.714, 0.811] | 48 | 0 | 0.0001 | 0.0005 |
| flexible | 0.088 | [0.037, 0.148] | 48 | 0 | 0.0001 | 0.0005 |
| length_count | 0.681 | [0.611, 0.750] | 48 | 0 | 0.0001 | 0.0005 |
| saturation | 0.218 | [0.080, 0.355] | 48 | 0 | 0.0011 | 0.0011 |

### G3 — Mechanism discrimination

Status: **FAIL**. near_16 - far_16 (positive under applicability-sensitive terms; pure length/count predicts zero). Threshold 0.02. near/far features overlap in mean tokens and count; only public applicability structure distinguishes them; API-only data cannot identify an internal neural mechanism.

| Family | near16 − far16 | 95% CI | n worlds | p | p_holm |
|---|---|---|---|---|---|
| arithmetic | -0.031 | [-0.109, 0.047] | 16 | 0.852 | 1 |
| graph | 0.000 | [0.000, 0.000] | 16 | 1 | 1 |
| routing | -0.047 | [-0.156, 0.047] | 16 | 0.84 | 1 |

Pooled contrasts:
- `compete4_minus_neutral16`: -0.009 [-0.083, +0.074], p=0.914
- `near16_minus_far16`: -0.026 [-0.073, +0.016], p=0.905

Observational indistinguishability: near/far features overlap in mean tokens and count; only public applicability structure distinguishes them; API-only data cannot identify an internal neural mechanism.

### G4 — Autonomous utility

Status: **PASS**. Preregistered primary baseline: `baseline_learned_reranker`. Threshold: 0.03 accuracy points. primary comparator baseline is frozen in the lock before confirmation (no post-hoc winner selection); all baseline contrasts reported with Holm adjustment.

Policy mean exact success: 0.911. All frozen baseline contrasts (Holm-adjusted over baselines):

| Baseline condition | mean diff | 95% CI | baseline acc | p | p_holm |
|---|---|---|---|---|---|
| baseline_first_k | 0.891 | [0.823, 0.948] | 0.021 | 0.0001 | 0.0008 |
| baseline_full | 0.089 | [0.026, 0.151] | 0.823 | 0.0022 | 0.0044 |
| baseline_full_raw | 0.089 | [0.010, 0.172] | 0.823 | 0.0191 | 0.0191 |
| baseline_learned_reranker | 0.599 | [0.448, 0.745] | 0.312 | 0.0001 | 0.0008 |
| baseline_mmr | 0.870 | [0.792, 0.938] | 0.042 | 0.0001 | 0.0008 |
| baseline_none | 0.911 | [0.854, 0.958] | 0.000 | 0.0001 | 0.0008 |
| baseline_random | 0.911 | [0.854, 0.958] | 0.000 | 0.0001 | 0.0008 |
| baseline_semantic | 0.891 | [0.823, 0.948] | 0.021 | 0.0001 | 0.0008 |
| matched_first_k | 0.870 | [0.792, 0.938] | 0.042 | 0.0001 | n/a |
| matched_learned_reranker | 0.307 | [0.167, 0.453] | 0.604 | 0.0001 | n/a |
| matched_mmr | 0.891 | [0.828, 0.943] | 0.021 | 0.0001 | n/a |
| matched_random | 0.906 | [0.849, 0.953] | 0.005 | 0.0001 | n/a |
| matched_semantic | 0.833 | [0.750, 0.906] | 0.078 | 0.0001 | n/a |

### G5 — Transfer

Status: **FAIL**. requires positive adjusted G2 and G4 evidence in withheld graph family for each frozen model identity and no cell below -2pp. Noninferiority margin: 0.02.

| Cell | G2 relative Brier | G2 CI | G2 p_holm | G4 policy diff | G4 CI | G4 p_holm |
|---|---|---|---|---|---|---|
| arithmetic:Claude-5-opus | 0.067 | [0.051, 0.082] | 0.0002 | 0.938 | [0.812, 1.000] | 0.0002 |
| arithmetic:GPT-5.4 | -0.047 | [-0.105, 0.006] | 0.957 | 0.906 | [0.750, 1.000] | 0.0002 |
| graph:Claude-5-opus | 0.428 | [0.293, 0.541] | 0.0002 | 0.938 | [0.812, 1.000] | 0.0002 |
| graph:GPT-5.4 | 0.352 | [0.210, 0.495] | 0.0002 | 0.938 | [0.812, 1.000] | 0.0002 |
| routing:Claude-5-opus | 0.065 | [0.015, 0.120] | 0.0094 | -0.156 | [-0.344, 0.031] | 0.966 |
| routing:GPT-5.4 | 0.025 | [-0.008, 0.056] | 0.133 | 0.031 | [-0.156, 0.250] | 0.455 |

### G6 — Shape and boundary prediction

Status: **FAIL**. regret is policy_chosen minus diagnostic best tested activation size in the same public-prefix policy class; no global oracle. Regret threshold: 0.02.

Curve MAE comparison (theory vs curve comparators, positive = comparator worse):
- `length_count`: +0.222 [+0.180, +0.266], p=0.0001, p_holm=0.0002 (n cells 96)
- `saturation`: +0.032 [+0.018, +0.047], p=0.0001, p_holm=0.0002 (n cells 96)

Regret: +0.078 [+0.042, +0.120], p=0.0002 (n cells 96).
Observed shape counts: {'nonmonotone': 32, 'plateau': 64}.

| Cell (world|model) | shape | observed curve |
|---|---|---|
| confa7201|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7201|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7202|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7202|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7203|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7203|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 0.5} |
| confa7204|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7204|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 0.5, '48': 1.0} |
| confa7205|Claude-5-opus | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 0.5, '48': 1.0} |
| confa7205|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7206|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7206|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 0.5, '48': 1.0} |
| confa7207|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7207|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 0.5, '32': 1.0, '48': 1.0} |
| confa7208|Claude-5-opus | nonmonotone | {'0': 0.0, '2': 1.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7208|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 1.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7209|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7209|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 0.0, '24': 0.5, '32': 1.0, '48': 0.5} |
| confa7210|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7210|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.5, '16': 0.5, '24': 0.5, '32': 1.0, '48': 0.5} |
| confa7211|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7211|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 0.5, '32': 1.0, '48': 0.5} |
| confa7212|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7212|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 0.5, '24': 0.0, '32': 0.5, '48': 0.0} |
| confa7213|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7213|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 0.5, '48': 0.5} |
| confa7214|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7214|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 0.0, '48': 0.5} |
| confa7215|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7215|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.5, '16': 0.5, '24': 0.5, '32': 1.0, '48': 0.5} |
| confa7216|Claude-5-opus | nonmonotone | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confa7216|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.5, '8': 0.0, '12': 1.0, '16': 1.0, '24': 0.5, '32': 1.0, '48': 0.5} |
| confg7301|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7301|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7302|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7302|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7303|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7303|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7304|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7304|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7305|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7305|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7306|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7306|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7307|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7307|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7308|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7308|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7309|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7309|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7310|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7310|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7311|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7311|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7312|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7312|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7313|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7313|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7314|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7314|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7315|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7315|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 1.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7316|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confg7316|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7101|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.5, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7101|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 0.0, '24': 0.5, '32': 0.0, '48': 0.0} |
| confr7102|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7102|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 0.5, '16': 0.5, '24': 1.0, '32': 0.5, '48': 0.5} |
| confr7103|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7103|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 0.0} |
| confr7104|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7104|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.5, '12': 1.0, '16': 0.5, '24': 0.5, '32': 0.5, '48': 1.0} |
| confr7105|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7105|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.5, '12': 1.0, '16': 1.0, '24': 0.5, '32': 0.5, '48': 1.0} |
| confr7106|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.5, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7106|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.5, '12': 0.5, '16': 0.5, '24': 0.5, '32': 0.5, '48': 0.5} |
| confr7107|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7107|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 0.5, '16': 0.5, '24': 0.5, '32': 0.5, '48': 0.5} |
| confr7108|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7108|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.5, '16': 1.0, '24': 0.5, '32': 0.5, '48': 0.5} |
| confr7109|Claude-5-opus | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 0.5, '48': 1.0} |
| confr7109|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 0.5, '48': 1.0} |
| confr7110|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7110|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7111|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7111|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 0.5, '24': 1.0, '32': 0.5, '48': 0.5} |
| confr7112|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7112|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.5, '12': 1.0, '16': 1.0, '24': 1.0, '32': 0.5, '48': 0.5} |
| confr7113|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.5, '12': 0.5, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7113|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 0.5, '32': 0.5, '48': 1.0} |
| confr7114|Claude-5-opus | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7114|GPT-5.4 | plateau | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.5, '12': 0.5, '16': 0.5, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7115|Claude-5-opus | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 0.5, '16': 1.0, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7115|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 0.0, '12': 0.0, '16': 0.0, '24': 0.5, '32': 0.5, '48': 0.0} |
| confr7116|Claude-5-opus | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 0.5, '24': 1.0, '32': 1.0, '48': 1.0} |
| confr7116|GPT-5.4 | nonmonotone | {'0': 0.0, '2': 0.0, '4': 0.0, '8': 1.0, '12': 1.0, '16': 0.5, '24': 1.0, '32': 1.0, '48': 0.5} |

## Models and families

| Model | rows | unique requests | failed | input tokens | output tokens | total tokens | USD |
|---|---|---|---|---|---|---|---|
| Claude-5-opus | 3812 | 3603 | 0 | 2980571 | 2549395 | 5529966 | null |
| GPT-5.4 | 3812 | 3685 | 0 | 2231448 | 644089 | 2875537 | null |

Model/family disaggregation is reported under G1/G3/G5 above; all intervals are paired world-level bootstrap intervals with Holm correction where preregistered.

## Development evidence (dev-02, non-confirmation)

Fit families: ['routing', 'arithmetic']; withheld family: `graph`; observations: 1340 (fit family rows 864).

| Predictor | all Brier | fit-family Brier | withheld-graph Brier |
|---|---|---|---|
| constant | 0.1484 | 0.1773 | 0.0961 |
| additive | 0.2313 | 0.1115 | 0.4487 |
| length_count | 0.2323 | 0.1115 | 0.4517 |
| saturation | 0.0682 | 0.0928 | 0.0234 |
| flexible | 0.0578 | 0.0873 | 0.0043 |
| theory | 0.0576 | 0.0870 | 0.0042 |

Paired relative Brier improvement (development worlds; positive = theory better):
- `theory_vs_additive`: +0.551 [+0.373, +0.743], p=0.0001 (n=12)
- `theory_vs_constant`: +0.717 [+0.595, +0.835], p=0.0001 (n=12)
- `theory_vs_flexible`: +0.073 [-0.004, +0.177], p=0.0411 (n=12)
- `theory_vs_length_count`: +0.549 [+0.371, +0.741], p=0.0001 (n=12)
- `theory_vs_saturation`: +0.363 [+0.164, +0.580], p=0.0001 (n=12)

Policy calibration (fit families only): chosen `near_tolerance=0.05`, mean chosen size 14.125, semantic validity 16/16, choices histogram {'10': 7, '16': 2, '20': 1, '24': 1, '48': 1, '8': 4}. This is development evidence only; it was frozen before confirmation.

## Reproducible demonstration on genuinely unseen tasks

Fresh seeds 8101–8103 (never used in development or confirmation) were evaluated with the frozen lock, the frozen policy, and both frozen models. This is a descriptive demonstration and is excluded from G0–G6.

| Model\|World | condition accuracies |
|---|---|
| demoa8102|Claude-5-opus | {'act_16': 1, 'act_24': 1, 'act_8': 0, 'baseline_full': 1, 'core': 1, 'policy_chosen': 1} |
| demoa8102|GPT-5.4 | {'act_16': 1, 'act_24': 1, 'act_8': 0, 'baseline_full': 1, 'core': 1, 'policy_chosen': 1} |
| demog8103|Claude-5-opus | {'act_16': 1, 'act_24': 1, 'act_8': 1, 'baseline_full': 1, 'core': 1, 'policy_chosen': 1} |
| demog8103|GPT-5.4 | {'act_16': 1, 'act_24': 1, 'act_8': 1, 'baseline_full': 1, 'core': 1, 'policy_chosen': 1} |
| demor8101|Claude-5-opus | {'act_16': 1, 'act_24': 1, 'act_8': 1, 'baseline_full': 1, 'core': 1, 'policy_chosen': 1} |
| demor8101|GPT-5.4 | {'act_16': 1, 'act_24': 1, 'act_8': 1, 'baseline_full': 0, 'core': 1, 'policy_chosen': 0} |

## Figures

All figures are generated by `experiments/phase06/figures.py` from the verified confirmation rows and gates:

- `results/phase06/conf-01/figures/fig1_primary_contrasts.png|pdf`
- `results/phase06/conf-01/figures/fig2_predictor_brier.png|pdf`
- `results/phase06/conf-01/figures/fig3_activation_curves.png|pdf`
- `results/phase06/conf-01/figures/fig4_interventions.png|pdf`
- `results/phase06/conf-01/figures/fig5_policy_vs_baselines.png|pdf`
- `results/phase06/conf-01/figures/fig6_transfer_cells.png|pdf`
- `results/phase06/conf-01/figures/fig7_curve_shapes.png|pdf`

## Claim-to-evidence matrix

| Claim | Gate | Status | Evidence path |
|---|---|---|---|
| Independently verifiable raw inference and frozen lock | G0 | **PASS** | `results/phase06/conf-01/verification.json`, `results/phase06/conf-01/lock.json` |
| Adding valid knowledge causally harms reasoning under matched controls | G1 | **FAIL** | `results/phase06/conf-01/gates.json` (`G1`) |
| Compact theory predicts unseen combinations better than frozen comparators | G2 | **FAIL** | `results/phase06/conf-01/gates.json` (`G2`) |
| Applicability confusion is distinguished from a pure load rival | G3 | **FAIL** | `results/phase06/conf-01/gates.json` (`G3`) |
| Frozen policy improves autonomous reasoning success | G4 | **PASS** | `results/phase06/conf-01/gates.json` (`G4`) |
| Transfer to withheld family and both models | G5 | **FAIL** | `results/phase06/conf-01/gates.json` (`G5`) |
| Activation curve shape and bounded regret predicted | G6 | **FAIL** | `results/phase06/conf-01/gates.json` (`G6`) |

## Limitations and negative results

- API-only behavior cannot identify an internal neural mechanism; G3 is a behavioral contrast only.
- Graph is the single withheld family; transfer claims are scoped to the families and frozen model identities tested.
- The compact theory contains no explicit near/far term, so G3 tests a mechanism hypothesis rather than a theory claim.
- Any gate not at PASS is a negative/inconclusive result for that claim and is preserved as such; thresholds were not weakened after confirmation.
- Dollar costs are out of scope and remain null; no monetary efficiency claim is made.

## Reproduction

```bash
# verify the frozen lock
PYTHONPATH=. python3 -c "from experiments.phase06 import confirmation; print(confirmation.verify_lock('conf-01'))"
# reconstruct all scores from private raw receipts and recompute gates
PYTHONPATH=. python3 -m experiments.phase06.finalize conf-01
# regenerate figures (requires numpy+matplotlib)
PYTHONPATH=. /data/yjh/venv-04r/bin/python -m experiments.phase06.figures conf-01
# rerun the unseen-task demonstration (live, small diagnostic grid)
PYTHONPATH=. python3 -m experiments.phase06.demo demo-01 --mode live
```

## Recommendation for the next phase

The following gates did not meet the preregistered criteria: ['G1', 'G2', 'G3', 'G5', 'G6']. The next phase should address these specific failures with a new preregistered protocol and a fresh independent world pool; no Phase 07 work is started automatically.
