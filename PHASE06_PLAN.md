# NOESIS — Phase 06 Research Plan and Literature/Novelty Review

Contract: `GOAL_06.md`. Baseline commit: `cb873119b9e9212f1cb60be9ba86a4cf5a6f62ac`.
Branch: `feat/phase06`. This document records the research plan and the
literature/novelty boundary before confirmation results; it does not claim that
any hypothesis was supported.

## 1. Research questions and claim scope

Q1 (causal identification). Can adding valid knowledge causally reduce exact
reasoning success while necessary knowledge stays fixed and added counts,
per-item token length, and presentation order are matched?

Q2 (predictive law). Can a compact, deployment-observable predictor distinguish
beneficial, neutral, and harmful additions on unseen combinations without
answers, oracle routing, or target-task outcomes?

Q3 (autonomous activation). Does the frozen policy beat frozen frozen-identity
baselines on fresh tasks using only deployment information?

Q4 (transfer and shape). Does predictive and policy evidence transfer to a
family withheld from theory fitting and policy tuning and to two distinct frozen
model identities, and does the theory predict activation curve shape and regret?

Scope limits recorded before confirmation:

- API-only behavior cannot identify an internal neural mechanism. G3 is a
  behavioral contrast between applicability confusion and a pure load rival.
- The compact theory has no explicit near/far term and predicts near ~= far;
  near/far matched interventions remain preregistered mechanism hypotheses.
- Phase 06 isolates activation. It does not claim permanent forgetting,
  continual learning, self-evolution, or monetary efficiency.

## 2. Design and information boundary

Three interfaces are kept separate:

- Evaluator: answers, hidden state, sufficient sets, exhaustive outcomes.
- Development/calibration: 12 development worlds (seeds 6101–6104,
  6201–6204, 6301–6304) used to fit theory and comparators and tune the policy.
- Deployment: public task, public knowledge, frozen model identity, and public
  features only.

Fresh confirmation worlds: 48 worlds, 16 per family, seeds 7101–7116 (routing),
7201–7216 (arithmetic), 7301–7316 (graph), disjoint from development and demo
pools. Frozen model identities: `GPT-5.4`, `Claude-5-opus`. For each world and
model the frozen 45-condition schedule includes a fixed necessary core, matched
`near/far/neutral` additions at 4, 8, 16, 24, 32, 48, competing/applicability
items at 4 and 8, `incorrect_1`, empty and full-library activation, activation
curve prefixes `0, 2, 4, 8, 12, 16, 24, 32, 48`, frozen baselines (none, full,
full_raw, random, first_k, semantic, mmr, learned_reranker), and
matched-cardinality versions of the latter five. Prompt bytes are bounded at
16,000; max output 4,096.

The `graph` family is entirely withheld from theory fitting and policy
calibration. Development fitting uses routing and arithmetic only.

## 3. Frozen theory, comparators, and policy

Frozen compact feature set (six terms):

`coverage`, `family_routing`, `family_arithmetic`, `model_claude`,
`mean_tokens`, `notes_fraction`.

Predictor: logistic model trained by standardized gradient descent (800 steps,
learning rate 0.25, L2 = 1.0) on development intervention outcomes from fit
families only. Frozen comparators: additive, length/count, saturation, flexible
(L2 = 0.5), and constant, tuned on the same permitted development information.

Frozen policy `theory`: rank public candidates by the frozen model, evaluate
candidate prefix sizes from the curve grid plus canonical extras, choose the
smallest prefix within `near_tolerance = 0.05` of the best predicted success,
exclude known-incorrect knowledge, `size = 8`, `abstain_below = null`.
Calibration was fit-family-only; chosen sizes across 16 calibration pairs had
mean 14.125 and histogram `{8:4, 10:7, 16:2, 20:1, 24:1, 48:1}`; all 16
chosen sets passed semantic validity. This calibration is frozen in the lock.

## 4. Preregistered gates, thresholds, and power

Frozen thresholds (in `results/phase06/conf-01/lock.json`):

| Gate | Threshold / rule |
|---|---|
| G0 | Independent raw-receipt reconstruction, provenance, lock hash, world digests, complete expected labels, no leakage |
| G1 | far16 − neutral16 ≤ −0.05, CI upper bound < 0, Holm p ≤ 0.05 in ≥ 2 families |
| G2 | Theory relative Brier improvement ≥ 0.10 over preregistered strongest comparator `flexible`, CI lower bound > 0, Holm p ≤ 0.05 |
| G3 | near16 − far16 ≥ +0.02 in ≥ 1 family and pooled near16 − far16 ≥ +0.02 with CI excluding zero and p ≤ 0.05 |
| G4 | Policy_chosen − preregistered strongest baseline `learned_reranker` ≥ +0.03, CI lower bound > 0, Holm p ≤ 0.05 |
| G5 | Positive adjusted G2/G4 in withheld `graph` family for each frozen model; no cell below −0.02 noninferiority margin |
| G6 | Curve MAE theory < cycle comparators (`saturation`, `length_count`) with positive adjusted lower bound; regret upper bound ≤ 0.02 pp versus diagnostic best tested activation size |

Multiplicity: Holm within each primary family. Bootstrap: 10,000 resamples
(world-level pairing). Zero-denominator Brier worlds are excluded and reported.
The lock records `n_worlds_plan = 48` and the development-only power analysis:
G2 vs `flexible` mean 0.0734, sd 0.1673, power 0.852; policy best-size potential
power 0.9995; G1 and G3 development power are low (0.146 and 0.191), reflecting
the preregistered risk that causal and mechanism gates may be INCONCLUSIVE/FAIL
if the confirmation effect is small.

Before confirmation exposure, two preregistration issues were caught and fixed:
(1) G4 baseline is frozen as `learned_reranker` in the lock so the finalizer does
not select a winner from confirmation outcomes; (2) `theory_predicted_contrasts`
are recorded in the lock and notes clarify that the compact theory predicts
near ~= far and slightly positive far − neutral, while G1/G3 remain hypotheses.
The lock was rebuilt and hash-verified before any confirmation inference.

## 5. Literature/novelty review (repository record, 2026-12-19 boundary)

This review follows the verified Phase 00 boundary record; external citations
below are repository-recorded references and are not independently re-verified
here. Novelty claims remain hypotheses, not priority claims.

| Prior source | What it already covers |
|---|---|
| CASCADE artifact (Zenodo 23485028) | Autonomous cumulative skill creation; artifact alone does not verify journal status |
| SkillOS (arXiv 2605.0614) | Long-horizon skill curation |
| MemSkill (arXiv 2602.02474v3) | Evolving memory operations and their controller |
| MemRL (arXiv 2601.03192v2) | Feedback-based utility and two-phase episodic retrieval |
| SkillsBench (arXiv 2602.12670v4) | Paired deterministic evaluation and bundle-size effects |
| AutoSkills archive | Verified deletion, gating, and transfer |

Candidate contribution under test in Phase 06: a compact, frozen predictive
account of knowledge activation/interference selected only from limited
development interventions, tested prospectively on fresh worlds, unseen
combinations, a withheld family, and distinct frozen model identities, together
with an autonomous activation policy whose utility is evaluated against frozen
strong baselines. This is not a claim of first discovery of memory-length or
skill-bundle effects; those effects and related curation/retrieval methods are
covered by prior work above. Audit limits from Phase 00 remain: historical and
public corpora are development only, and no benchmark certifies absence of
pretraining exposure.

## 6. Claim-to-evidence matrix (artifact paths)

| Claim | Gate | Evidence path |
|---|---|---|
| Frozen lock, raw provenance, reconstructed scores | G0 | `results/phase06/conf-01/lock.json`, `verification.json` |
| Causal harm from valid knowledge under matched controls | G1 | `gates.json` (`G1`) |
| Compact theory beats frozen comparators on unseen combinations | G2 | `gates.json` (`G2`) |
| Applicability confusion distinguished from load rival | G3 | `gates.json` (`G3`) |
| Frozen policy beats frozen baselines | G4 | `gates.json` (`G4`) |
| Transfer to withheld family and both models | G5 | `gates.json` (`G5`) |
| Curve shape and bounded regret predicted | G6 | `gates.json` (`G6`) |
| Publication-quality plots | Engineering | `results/phase06/conf-01/figures/` |
| Unseen-task demonstration (excluded from gates) | Demographic only | `results/phase06/demo-01/` |

## 7. Reproduction commands

```bash
# verify the frozen lock hash
PYTHONPATH=. python3 -c "from experiments.phase06 import confirmation; print(confirmation.verify_lock('conf-01'))"
# merge per-model confirmation shards
PYTHONPATH=. python3 -m experiments.phase06.confirmation conf-01 --merge
# independently reconstruct rows from private raw receipts and compute G0-G6
PYTHONPATH=. python3 -m experiments.phase06.finalize conf-01
# generate figures
PYTHONPATH=. /data/yjh/venv-04r/bin/python -m experiments.phase06.figures conf-01
# run unseen-task demonstration (fresh seeds 8101-8103; excluded from gates)
PYTHONPATH=. python3 -m experiments.phase06.demo demo-01 --mode live
# unit and integrity tests
PYTHONPATH=. python3 -m unittest experiments.phase06.test_phase06 -v
```

## 8. Monetary policy note

Per `GOAL_06.md` section 7 and `AGENTS.md`, monetary costs, tariffs, invoices,
and external billing reconciliation are out of scope for Phase 06. `usd` remains
`null` in all artifacts. Request counts, input/output token counts, failure
records, model/config identities, and operational budgets are retained as
integrity and fairness provenance. Historical cost-dependent gates are not
retrospectively marked PASS.
