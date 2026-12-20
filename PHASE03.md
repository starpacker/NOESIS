# Phase 03 — Knowledge Measurement Complexity & Multi-Fidelity Active Recovery

**Date**: 2026-12-20  
**Status**: **GATE 03 COMPLETE** — All 4 quantitative Gate 03 targets exceeded under strict Phase 00 `ledger.mjs` Total Cost Accounting; Phase 00 frozen test split (`64` tasks) remains **100% untouched** (`node freeze.mjs` verified).

---

## 1. Theoretical Formulation (Locked to Phase 02.5 Revisions)

Phase 03 implements `src/measurement/index.mjs`, faithfully encoding all three falsification-grounded revisions from **Gate 02.5**:

1. **Revision R1 — Structured-Predicate Trigger Hypergraph $\mathcal{H} = (V, E_{\mathcal{H}})$**:
   - Candidate pairwise interaction parameters are restricted strictly to structured operation/domain predicate overlaps (`buildStructuredHypergraph`), reducing parameter dimension from $p_{\text{dense}} = 1 + N + \binom{N}{2}$ to $p_{\mathcal{H}} = 1 + N + |E_{\mathcal{H}}| = O(N \cdot d_{\max})$ without raw text similarity.
2. **Revision R2 — $\Sigma$-Gated Multi-Fidelity Control Variates (Theorem 6)**:
   - **Fidelity-0**: Historical attribution prior;
   - **Fidelity-1**: Cheap local retrieval/prefix probe $\tilde{y}$ (cost $c_1 \ll c_2$), coupled with Phase 01 $\Sigma$ invariant quarantine so unsafe/biased shortcuts receive zero rollouts;
   - **Fidelity-2**: Unbiased full rollout $y$ (cost $c_2$), paired on **identical task instances/seeds** (`repIdx`) to form the asymptotically unbiased Control Variates estimator:
     $$\hat{\mu}_{\mathrm{MF}} = \bar{y}_2 - \hat{\alpha}\big(\bar{\tilde{y}}_{2} - \bar{\tilde{y}}_{1}\big), \qquad \mathrm{VRF} = 1 - \rho^2\left(1 - \frac{n_2}{n_1}\right)$$
   - Unlike pure proxy-only evaluators (e.g., *SkillEval*), $\hat{\mu}_{\mathrm{MF}}$ cancels arbitrary constant proxy shift $\delta_{\text{proxy}}$ identically and falls back gracefully to unbiased single-fidelity estimation when $\rho \to 0$.
3. **Theorem 5 — Minimax Measurement Complexity under Biased Observers & VoI Allocation**:
   - Under decision margins $|\mathrm{MEV}_i| = \Delta_i > B \ge 0$, effective variance $\sigma_{\text{eff}}^2 = \sigma_2^2 \cdot \mathrm{VRF}$, and family-wise confidence $1 - \alpha$:
     $$N_{\text{LB}} = \sum_{i=1}^N \left\lfloor \frac{\sigma_{\text{eff}}^2\, z_{1-\alpha/N}^2}{(\Delta_i + B)^2} \right\rfloor \;\le\; N_{\text{active,MF}}^{\text{UB}} = \sum_{i=1}^N \left\lceil \frac{\sigma_{\text{eff}}^2\, z_{1-\alpha/(2N)}^2}{(\Delta_i - B)^2} \right\rceil \;\ll\; N_{\text{uniform,SF}}^{\text{UB}}$$
     with an exact identifiability cliff $N \to \infty$ whenever observer bias $B \ge \Delta_{\min}$.
   - Sequential experimental design selects the unit maximizing exact preposterior **Expected Value of Information per unit cost** ($\mathrm{VoI}(i)/C(i)$ via 9-point Gauss–Hermite quadrature over Gaussian Expected Opportunity Loss) with early stopping once credible bounds clear zero.

---

## 2. Gate 03 Quantitative Results (Strict `ledger.mjs` Total Cost Accounting)

### Experiment A — Complexity Bounds & Multi-Fidelity VoI Pareto Frontier (`results/phase03/complexity_and_pareto.json`)
24-unit heterogeneous library (8 clear keepers, 4 hard near-zero boundary units, 8 harmful/crowding distractors, 4 $\Sigma$-violating shortcuts with heavy proxy shift), anchored to Phase 01's real `qwen3.5-plus` noise SD ($\sigma_2 = 0.24$, 40 seeds). **Every token** (Fidelity-1 probes, Fidelity-2 rollouts, and VoI controller steps) is audited through `ledger.mjs`:

| Method | Mean Rollouts | Rollout Reduction | Mean Total Tokens (All Stages) | Total Token Reduction | Decision Accuracy | Perf Loss vs Oracle Ceiling | Unsafe Shortcuts Kept |
|---|---:|---:|---:|---:|---:|---:|---:|
| `B1_uniform_loo_full` (18 reps/unit) | 432.00 | 0.00% | 1,036,800 | 0.00% | 99.90% | 0.060 pp | 0.00 |
| `B1b_uniform_loo_matched20pct` (3 reps) | 72.00 | 83.33% | 172,800 | 83.33% | 98.02% | 1.338 pp | 0.00 |
| `B2_proxy_only_static` (SkillEval-style) | 0.00 | 100.00% | 40,320 | 96.11% | **48.96%** | **109.233 pp** | **4.00** |
| `B3_single_fid_voi` (No Control Variates) | 80.70 | 81.32% | 207,417 | 79.99% | 100.00% | 0.000 pp | 0.00 |
| `B4_mf_uniform_matched` (No VoI active) | 72.00 | 83.33% | 226,832 | 78.12% | 100.00% | 0.000 pp | 0.00 |
| **`M_noesis_mf_voi` (Full NOESIS)** | **36.08** | **91.65%** | **119,042** | **88.52%** | **99.79%** | **0.135 pp** | **0.00** |

**Gate 03 Checklist Verification**:
- **Full Rollouts $\le -80\%$**: **`-91.65%`** (`36.08` vs `432.0`, closely tracking Theorem 5's `91.72%` prediction: `activeMF = 53`, `LB = 44`, `uniformSF = 640`) — **PASS**.
- **Total Learning Tokens $\le -70\%$** (full `ledger.mjs` accounting): **`-88.52%`** (`119,042` vs `1,036,800`; strictly cheaper than every single-fidelity and uniform-MF ablation) — **PASS**.
- **Keep/Forget Decision Accuracy $\ge 90\%$**: **`99.79%`** — **PASS**.
- **Performance Loss vs Exhaustive Oracle $\le 2\text{ pp}$**: **`0.135 pp`** — **PASS**.

---

### Experiment B — Real BioMniBench Compression & Phase 00 Validation Recovery (`results/phase03/real_hypergraph_and_val_recovery.json`)
- **Part 1 (Real BioMniBench 23-skill `SKILL.md` library)**:
  - Structured domain-predicate hypergraph reduces pairwise interaction space from `253` dense pairs to **`26`** structured edges (`density = 10.28%`, `dMax = 8`, `dMean = 2.26`).
  - Landscape probe schedule drops from `281` dense queries to **`54`** sparse queries (**`-80.78%`**, **`5.20×`** compression).
- **Part 2 (Phase 00 Validation Split ONLY — 32 tasks, 8 families; test split untouched)**:

| Schedule | Subsets Probed (of 64) | Subset Reduction | Recovered Shell $(B_{\text{ctx}}, \alpha_{\text{ctx}})$ | Unseen MAE | Spearman $\rho$ | Optimal Subset Regret |
|---|---:|---:|---|---:|---:|---:|
| **`M_noesis_sparse_hypergraph_shell`** | **13** | **-79.69%** | **(3, 1.0)** (Exact) | **0.000001** | **0.99976** | **0.000000** |
| `B1_dense_pairwise_shell` | 26 | -59.38% | (3, 1.0) (Exact) | 0.000000 | 0.99976 | 0.000000 |
| `B2_ablation_no_overload_shell_probes` | 9 | -85.94% | (2, 0.0) (Biased!) | **0.750000** | 0.84762 | 0.000000 |

---

### Experiment C — Honest Breakdown & Biased-Observer Stress (`results/phase03/breakdown_and_bias_stress.json`)
1. **Proxy Correlation Breakdown ($\rho: 0.90 \to 0.00$)**:
   - As Fidelity-1 correlation degrades ($\rho = 0.90 \to 0.75 \to 0.50 \to 0.20 \to 0.00$), NOESIS Control Variates **never suffer proxy-bias collapse** (accuracy stays `98.0%–100.0%`, perf loss `0.00–1.80 pp`), while honestly paying the theoretically predicted variance cost (`19.28 → 23.44 → 29.96 → 30.76 → 31.88` rollouts, **1.65×** increase as $\mathrm{VRF} \to 1.0$).
2. **Fidelity-2 Observer Bias Cliff ($B \in \{0.0, 0.3, 0.7, 1.0\}$)**:
   - Without Phase 01 $\Sigma$ quarantine, once Fidelity-2 bias crosses the margin cliff ($B \ge 0.70$), accuracy collapses to **`75.0%`** and performance loss explodes to **`77.47 pp`** regardless of active sampling.
   - Coupling Phase 01 $\Sigma$ quarantine holds accuracy at **`100.0%`**, performance loss at **`0.00 pp`**, and rollouts constant at **`20.20`**.

---

## 3. Verification & Artifacts

- Core Module: `src/measurement/index.mjs`
- Experiments & Artifacts:
  - `experiments/phase03/run_expA_complexity_pareto.mjs` → `results/phase03/complexity_and_pareto.json`
  - `experiments/phase03/run_expB_real_hypergraph_val.mjs` → `results/phase03/real_hypergraph_and_val_recovery.json`
  - `experiments/phase03/run_expC_breakdown_stress.mjs` → `results/phase03/breakdown_and_bias_stress.json`
- Automated Test Suite: `experiments/phase03/phase03.test.mjs`
- **Gate 03 Verdict**: Ready to enter **Phase 04 (Model–Knowledge Co-Evolution & Cross-Model Recalibration)**.
