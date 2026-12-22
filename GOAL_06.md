# NOESIS — GOAL 06
## Predictive Theory of Knowledge Activation and Interference in Frozen Reasoning Systems

**Baseline:** `feat/phase05r-01`, commit `cb873119b9e9212f1cb60be9ba86a4cf5a6f62ac` (verify before branching).
**Proposed branch:** `feat/phase06`.
**Status:** Proposed research contract; not executed.

## 1. Mission

Discover whether the effect of activating knowledge in a frozen reasoning system admits a transferable, experimentally identifiable predictive theory, and whether that theory enables autonomous knowledge selection on unseen tasks.

The scientific target is not a better retrieval heuristic, a larger memory, a fitted inverted-U curve, or a monetary efficiency claim. It is a measurable relationship between knowledge state, intervention, and reasoning capability that predicts previously unobserved outcomes and supports better decisions.

Phase 06 isolates activation. Autonomous knowledge acquisition, permanent deletion, continual learning, composition and drift adaptation are subsequent research questions, except where needed as controls. Do not claim that selective activation establishes permanent forgetting or self-evolution.

## 2. Starting evidence and limitations

Read `PHASE05R_01_REPORT.md`, the committed Block D artifacts, previous protocols, AGENTS.md and the roadmap. Reproduce the relevant summaries before designing new experiments.

- Block D observed a primary saturation plateau and a nonmonotonic cross-condition curve in two development worlds with one model. At cross activation z=3 and z=8, observed accuracy was 98.4375% and 48.4375%, respectively; recorded necessary-knowledge recall was 100% at both.
- These observations do not establish a causal interference mechanism: routing, prompt layout, knowledge identity, task design and length may confound the result. The previous predictor must be audited for what information it consumes and when that information becomes available.
- R1 did not establish independent composition benefit; R2 and B4-R are development replay studies, not online scientific confirmation. Preserve all failures and blocked historical gates.
- Previous worlds, tasks and labels are development evidence only. They cannot serve as Phase 06 confirmation.

## 3. Scientific questions

Q1. Can adding valid knowledge causally reduce reasoning success even when all necessary knowledge remains available?

Q2. Which observable properties of a task, knowledge set and reasoning system explain the sign and magnitude of that effect? Can a predictive law distinguish beneficial, neutral and harmful additions without observing the target answer?

Q3. Can a theory learned from limited intervention measurements predict unseen knowledge combinations, activation curves and optimal activation decisions across independent task families and models?

Q4. Can NOESIS use the theory to improve reasoning on fresh tasks without evaluator metadata, target answers, or exhaustive target-task evaluation?

Null effects, model dependence and failures of transfer are legitimate scientific outcomes. No particular curve, exponent, interaction order or physical analogy is mandated.

## 4. Mathematical object and information boundary

For frozen model configuration theta, task x, library K, activated subset S, and presentation policy pi, define

`U_theta(x,S,pi) = E[Y | do(activate S, present with pi), x, theta]`,

where Y is a preregistered bounded task score (primary endpoint: exact task success). Expectation is over declared inference randomness; for deterministic inference, use task/world populations rather than pretending repeated identical calls are independent.

Define a marginal effect `Delta_i(S,x) = U(x,S union {i}) - U(x,S)` and a pair interaction `J_ij(S,x) = Delta_i(S union {j},x) - Delta_i(S,x)` with matched presentation interventions. These are definitions, not a proposed law. A low-order expansion, information-theoretic model, mechanistic model or alternative theory may be explored. Quantify approximation error and identifiability. Distinguish descriptive decompositions from predictive restrictions; an unrestricted expansion is not a scientific discovery.

Keep three interfaces separate:

- Evaluator: answers, sufficient/required sets, hidden world state, exhaustive outcomes; never exposed to deployment policy.
- Development/calibration: explicitly permitted prior tasks and intervention outcomes; no target confirmation outcomes.
- Deployment: public task, public knowledge, frozen model identity and permitted observable features only. No hidden labels, oracle routing, answer-derived features, or target-task outcome feedback.

If necessary knowledge is not unique, define sufficiency using independently validated alternative sufficient sets; do not confuse evaluator-labelled recall with actual model comprehension. Use oracle conditions only as labelled diagnostic interventions or ceilings, never as deployable baselines.

## 5. Research programme (route is delegated)

### A. Establish a clean experimental system

Construct independent task-generating mechanisms with verifiable answers and meaningful, valid knowledge units. Include at least three distinct task families, at least one not derived from House-v3, and at least one family entirely withheld from theory fitting and policy tuning. Include both controlled synthetic environments and an independently sourced or independently constructed task family with less engineered structure. Verify task semantics, alternative solution paths, and knowledge correctness independently of the tested model.

Separate library size, activated count, necessary-knowledge availability, semantic similarity, relevance, conflict, ordering, and token length. Use randomized paired interventions, counterbalanced order, length-matched controls, neutral fillers of multiple types, and matched knowledge identities. Hold necessary content fixed when testing interference. Include valid irrelevant, valid competing/applicability-sensitive, and explicitly incorrect knowledge as separate conditions. Never mix these categories in the primary estimand. Avoid truncation, parser artifacts, task leakage and generators designed to force a desired curve.

### B. Discover and challenge a predictive theory

Explore competing mechanisms on development worlds only. Examples include attention competition, applicability confusion, composition burden, position effects and higher-order interactions; these are hypotheses, not facts. API-only behavior cannot establish an internal neural mechanism without additional evidence.

Measure interventions on small subsets where exhaustive enumeration is feasible. Test additive and interaction-based approximations, uncertainty, residual structure, and transfer. Determine which quantities are actually identifiable from allowed measurements. Include explicit counterexamples and regimes where the theory fails. Seek a compact law or conditional bound with testable predictions, not merely a flexible regression. If no such law is supported, report that result.

Freeze the selected theory, feature definitions, fitting procedure, calibration data, hyperparameters, predictions and uncertainty procedure before confirmation. Compare against strong empirical predictors including constant/additive, length/count, monotone saturation and flexible learned predictors with comparable calibration information. Do not use the naive endpoint interpolation as the sole comparator. Evaluate held-out subsets and full activation curves, not only the best point.

### C. Turn prediction into autonomous activation

Implement a policy selecting S (including empty and full activation) using only deployment-available information. It may choose variable cardinality and abstain from activating knowledge; task-answer abstention, if allowed, must be scored consistently for every method. Freeze selection and inference rules before confirmation.

Compare against no memory, full memory, random subsets, fixed top-k, semantic retrieval, MMR/diversity selection and a strong learned reranker. Tune baselines on the same permitted development information; include a matched-cardinality analysis and a matched-information analysis. Report oracle best subset only as a diagnostic ceiling. Compare under common model, task, scoring and context limits. Any additional target-time inference available to one policy must be declared and fairly controlled; no target answer feedback or exhaustive outcome search.

### D. Independent confirmation

Run fresh actual inference on sealed independent worlds. Use at least 12 independent confirmation worlds, at least three task families and at least two distinct frozen model identities (not merely different temperatures or aliases). These are floors, not a power calculation. Determine sample size from development effect/variance estimates and a preregistered smallest effect of scientific interest; target at least 80% power for primary superiority tests. Increase the sample size before locking if required. A missing second model or insufficient sample is BLOCKED/INCONCLUSIVE for the relevant generalization claim, not PASS.

Use paired world-level inference, accounting for nested tasks and repeated conditions. Freeze the primary estimands, weighting, thresholds, exclusion rules, multiplicity correction (Holm or justified alternative), bootstrap/randomization procedure and stopping rules. Use at least 10,000 resamples if bootstrap is selected. Report effect sizes and simultaneous or multiplicity-adjusted intervals as appropriate. Do not tune on confirmation results; a redesigned theory requires a new protocol and independent confirmation pool.

## 6. Acceptance gates

These are proposed minimum scientific requirements. Codex may strengthen them or propose a justified revision BEFORE any confirmation exposure, recording the rationale and obtaining approval for material weakening. All gates are claim-specific; engineering completion is separate from scientific success.

| Gate | Acceptance criterion |
|---|---|
| G0 Integrity | Independent reconstruction of all primary outcomes; complete provenance; zero known evaluator leakage or unaccounted missing primary rows; frozen protocol and prediction hashes; verified actual inference. |
| G1 Causal identification | At least one preregistered valid-knowledge intervention with necessary content fixed and matched length/order controls has a multiplicity-adjusted interval excluding zero in the predicted direction and meets the preregistered meaningful effect threshold. For a harmful-interference claim, the effect must be negative. Replicate in at least two independent task families; otherwise restrict the claim. |
| G2 Predictive theory | On sealed unseen combinations, the theory improves the primary predictive error over the strongest eligible frozen comparator by at least 10% relative at the point estimate, with adjusted lower confidence bound on improvement above zero. Use preregistered proper scoring (e.g. Brier for binary outcomes), plus curve MAE and calibration as diagnostics. Define zero-denominator handling before lock. |
| G3 Mechanism discrimination | At least one preregistered intervention distinguishes the proposed explanation from a credible rival explanation, with predicted direction and meaningful magnitude supported by adjusted inference. Explicitly identify what remains observationally indistinguishable. |
| G4 Autonomous utility | On unseen tasks, the frozen non-oracle policy exceeds the strongest eligible frozen baseline by at least 3 percentage points in mean exact success, with adjusted lower bound above zero. Report paired differences for all strong baselines; avoid post-hoc winner selection. No target-task feedback. |
| G5 Transfer | Evaluate G2 and G4 separately on the withheld family and each model. For a transferable claim, positive adjusted evidence must hold in the withheld family and both model identities, with no material degradation under the preregistered noninferiority margin (default 2 percentage points for accuracy). Otherwise report scope-limited results. |
| G6 Shape and boundary prediction | Predict activation curves and peak/near-optimal sets before observation; beat strong curve comparators on held-out curve MAE and achieve an upper confidence bound of at most 2 percentage points on regret against the diagnostic best tested activation size under the same policy class. Report monotone, plateau, nonmonotone and ambiguous cases wherever present; never require manufacturing every shape. |

Primary scientific success requires G0–G6. If the data reject the hypothesis, preserve the negative result and identify which claims survive. A gate may be FAIL, INCONCLUSIVE, BLOCKED or NOT_RUN; none is equivalent to PASS. G6 concerns the best tested activation size, not the globally optimal subset.

## 7. Monetary-cost policy (supersedes prior requirements prospectively)

Monetary costs, tariffs, invoices and external billing reconciliation are out of scope for Phase 06. Missing USD values remain null. Do not estimate prices, seek invoices, or block scientific experiments on monetary accounting. Do not retrospectively mark historical cost-dependent gates PASS. Document the new policy and its scope in AGENTS.md and roadmap. Keep call/response provenance, token counts when returned, failure records, model/config identity and operational safety limits; these are experimental integrity and fairness measures, not monetary optimization objectives. Do not bypass provider authorization, credential protection, or owner-imposed usage limits. Do not recharge or purchase services without authorization.

## 8. Execution and deliverables

Verify the baseline commit and create an independent branch/worktree. Preserve Phase 05R artifacts and historical reports. Read existing code and reuse verified components where appropriate. Update AGENTS.md and roadmap to reflect this contract without erasing historical status.

Deliver:

1. `GOAL_06.md`, research plan, literature/novelty review, and a claim-to-evidence matrix.
2. Reproducible world generators, independent validators, intervention engine, frozen model adapters, theory implementation, baseline policies and autonomous activation policy.
3. Development results, failed hypotheses, identifiability analysis and theoretical derivations with explicit assumptions and counterexamples.
4. Locked confirmation protocol, power analysis, split manifest, predictions and hashes, actual inference receipts, sanitized outcomes, independent verifier and statistical analysis.
5. `PHASE06_REPORT.md` with per-gate status, effect sizes, intervals, denominators, evidence paths, limitations, model/family-specific results and a recommendation for the next phase. Include publication-quality plots and a reproducible demonstration on genuinely unseen tasks.
6. Tests covering leakage, randomization, pairing, missing rows, resumption, score reconstruction, and evaluator/deployment separation. Commit and push the branch; verify remote SHA and report any failure honestly.

Use staged development and confirmation; preserve every failed run with a unique ID. Do not silently repair sealed results. If a material blocker prevents a valid experiment, finish the feasible work and report the blocker instead of substituting simulated evidence. Do not automatically start Phase 07.

## 9. Definition of done

Phase 06 is scientifically successful only if NOESIS has a falsifiable, transferable predictive account of knowledge activation effects, validated by independent interventions, and the account improves autonomous reasoning on unseen tasks. It is operationally complete when the research contract has been executed or explicitly terminated with reproducible evidence and honest gate statuses, including negative results.

The final question is not whether NOESIS can reproduce the old curve. It is whether NOESIS can predict the consequences of knowledge it has not yet activated, and use that prediction to reason better without knowing the answer.
