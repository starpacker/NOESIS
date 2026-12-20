# Part I · Phase 00 — historical replication, not a held-out test

Run `node audit.mjs [path-to-AutoSkill_work]` from NOESIS with Node 22 and Git. Defaults to the sibling checkout. The script reads seven Git blobs at `ccfe166`, not the working tree. `phase00.json` records the full commit and blob IDs. No models or original runners are invoked.

## What replicated

Following `rebuttal_experiments/A5_arm_comparison.py`, average non-null repetitions within pair, then weight pairs equally. Unlike available-case aggregation, require identical keys and check each of 148 scores against the archived alignment. Full scored 0.843514; shortened 0.861892; verified pruning with generalization 0.851622; raw pruning 0.854054. Shortening beat full on 15 pairs, lost on 9 and tied on 13. These transformations change content too; this does not isolate a length effect.

37 pairs share 16 sources and 26 targets; three IDs occur in both roles. This is a split risk, not proof of leakage. Reserve these results for development. Group connected source–target IDs and shared task families before splitting new data. Exclude test-derived examples, judge feedback and reference solutions from formation and tuning. Freeze split hashes and primary contrast before evaluation. Do not treat pairs as independent replicates.

For the 2×2 pruning experiment, reconcile task counts, completion, failures, timeouts and evaluation totals with the summary CSV:

| Arm | Completed / 50 | Baseline failures | Timeouts | Evals/task, all | Evals/task, 16 common completions |
|---|---:|---:|---:|---:|---:|
| E1 random LOO |23|27|0|5.36|10.50|
| E2 priority LOO |42|8|0|8.86|10.50|
| E3 random block |36|12|2|5.66|6.75|
| E4 priority block |29|19|2|3.90|6.125|

The apparent LOO cost difference disappears on common completions. Conditioning on completion can itself bias the comparison. Neither column estimates cost at matched quality. Audit baseline identity, seeds and retries before attributing differences to priority. Final rewards were not independently reconstructed.

## Gate 00 decision — controlled benchmark only

Use the new synthetic benchmark for controlled research. **Exclude all historical and public tasks from confirmatory claims.** This is not clearance of the old corpus or a full historical bill. No Phase 01 tests have been performed.

### Historical audit and exclusions

`node history.mjs` reads sibling metadata; see `history.json` for scope and digest. The index and both self-selection summaries are inventories, not extra trials. The 23/20 self-selection task counts cannot justify subtracting a 37-pair aggregate as a routing effect. The scanner covers direct run summaries in seven named directories and linked runs from 49 legacy and 196 factorial summaries, not every raw trajectory. The factorial archive lists 200 rows and 1,189 evaluations; local summaries contain 1,168 records, 27 without usable summary paths. Do not assign the discrepancy to timeouts without a run join.

Of 2,425 records, 2,383 have matching start/finish IDs and timestamps (3,456,606,409 ms summed, not campaign wall time). 2,385 report dirty Git state. Five legacy records have nonempty pollution findings; flags are not proof of verifier access. A sampled full-transfer raw log contained 55 usage-bearing messages but only 37 distinct IDs and no positive output counts. No trustworthy end-to-end token total was established. Missing costs exclude these runs from efficiency claims; do not estimate them from configured budgets.

At `ccfe166`, `rebuttal_results/new_ablations/equation_code_mapping.md` distinguishes Eq. 4 full marks from the ordinary judge pass and paper non-inferiority rule. Legacy records include 168 accepted rewards below one versus zero in the factorial summaries. Do not pool them. Eq. 5 was replayed offline, Eq. 8 gate switches likewise; neither is a fresh intervention. `research/V10_Selector_Report.md` documents threshold revision after V9. Treat all historical gates, thresholds and arm contrasts as exploratory; no retrospective significance claims.

`research/BENCH_CLEANING_REPORT.md` uses lifecycle smoke tests, not contamination checks. Imaging-101's `EVALUATION_METHODOLOGY.md` references host ground truth and sandbox copying. Require scorer-only access verified for each deployment before admitting it. Public availability and unknown training cutoffs preclude claims of unseen data. No benchmark here certifies absence of pretraining exposure.

### Prior work boundary (2026-12-19)

| Source | Already covered; not a novelty claim |
|---|---|
| [CASCADE artifact](https://doi.org/10.5281/zenodo.23485028) | Autonomous cumulative skill creation; artifact alone does not verify journal status. |
| [SkillOS](https://arxiv.org/abs/2605.06614) | Learning long-horizon skill curation. |
| [MemSkill](https://arxiv.org/abs/2602.02474v3) | Evolving memory operations and their controller. |
| [MemRL](https://arxiv.org/abs/2601.03192v2) | Feedback-based utility and two-phase episodic retrieval. |
| [SkillsBench](https://arxiv.org/abs/2602.12670v4) | Paired deterministic evaluation and bundle-size effects; no raw score comparison across versions. |
| AutoSkills archive | Verified deletion, gating and transfer. |

Candidate contribution: prospective prediction of unseen subset utility and retention regret under fixed budgets and biased observation. Not a priority claim. Other roadmap citations, venue labels and percentages remain unverified and are excluded from evidence.

### Frozen verification spectrum

`node freeze.mjs` checks the source and split commitments in `benchmark.lock.json`. Preserve `.evaluation/seed` privately; do not mount it or evaluator state in a solver. The local file is not isolation from same-user code. Use a separate evaluator account before running agents. Only send `prompt(task)` to solvers, never task objects. No candidate has been run on the private test set. `node --test phase00.test.mjs` uses independent public fixtures (Node 22, awk).

96 train / 32 validation / 64 test cases have disjoint multiplier groups and unique prompts, not distinct mathematical templates. Fresh random coefficients reduce exact reuse; arithmetic is intentionally familiar. The analytic six-unit landscape (64 masks) is a separate simulator, not a measured arithmetic reward. The external awk scorer checks final integer answers. The proxy flips labels with specified false-positive and false-negative probabilities plus a style offset, sharing randomness within task/trial. It simulates biased feedback, not real open-domain judgment.

### Prospective protocol

Freeze model revisions, hardware, concurrency, seeds, stage manifest, shared caps and candidate hashes before any test access. Tune only on validation. Primary simulator contrast: paired difference in mean absolute error (pairwise minus additive), train on masks of size 0–2 per case, predict sizes 3–6, average within multiplier then across groups. Report family-level paired bootstrap intervals; secondary comparisons use Holm adjustment at 0.05. No tuning or retries based on test scores. Report timeouts as failures and coverage alongside quality.

`ledger.mjs` requires one event per attempt per standalone method, including retries. Reconcile against scheduler IDs before use; the ledger cannot detect unsubmitted events. Include cached reads once in input, all generated tokens in output, additive device times and campaign elapsed span separately. Charge shared preprocessing once to each standalone comparison and report marginal costs separately. Apply identical token, CPU, GPU, wall and rollout ceilings using `withinBudget`; reserve worst-case remaining cost before dispatch. Reject incomplete accounting or cap overruns rather than dropping failed attempts.

### Follow-up research constraints

- Join run metadata by unique attempt ID, task, arm, model, seed and stage. Count failures and retries. Track input/output tokens, cached subset, compute time and elapsed time separately across generation, extraction, judging, training, probes, rollouts and recalibration. Report missing coverage; null is not zero. Count shared work once per standalone method and report marginal cost separately.
- Audit verifier access, temporal contamination and prior selection decisions. Reconcile equation/code differences before reusing gates. Check references independently; roadmap novelty claims are hypotheses.
- Next controlled test: use synthetic numeric tasks with exhaustive subsets, fixed routing and matched padding. Hide a subset of combinations during fitting. Compare additive vs pairwise held-out error and regret at predicted retention size. LOO alone cannot identify pair effects. For example, adding a term `(1-x1)(1-x2)` changes neither full nor single-deletion outcomes.
- Roadmap correction for Phase 02: maximization over **at most** a shrinking capacity is non-increasing in forgetting. Use **exactly** k retained units for the response curve and finite differences for discrete k. Keep the budget envelope as a separate decision objective.