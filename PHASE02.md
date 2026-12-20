# Phase 02 — Decomposed Knowledge Interaction Landscape & Predictive Forgetting Theory

## Gate 02 Status: PASSED (with explicit identifiability & breakdown boundaries)

Phase 02 implements and verifies the decomposed utility landscape $U_M(\mathbf{x}; \mathcal{D}, B)$, the "Peel-the-Shell" sparsity mechanism (Roadmap Key Point 1), exact-cardinality forgetting–generalization forecasting (Key Point 3), and an exploratory audit of real BioMniBench skill-library crowding:

- **Unified Landscape Module**: `src/landscape/index.mjs`
- **Experiment A (Shell-Peeling Sparsity, Unseen-Subset Prediction & Peak $f^*$ Forecasting, $N=12$)**: `experiments/phase02/run_shell_peeling_forgetting.mjs` → `results/phase02/shell_peeling_forgetting.json`
- **Experiment B (Phase 00 Validation Split Prospective Contrast & Shell Identifiability, $N=6$)**: `experiments/phase02/run_phase00_validation.mjs` → `results/phase02/phase00_validation_landscape.json`
- **Experiment C (Exploratory Real BioMniBench Library Crowding & Overlap Audit, $N=23$)**: `experiments/phase02/run_real_library_audit.mjs` → `results/phase02/real_library_crowding_audit.json`
- **Verification Suite**: `node --test phase00.test.mjs experiments/phase01/phase01_strict.test.mjs experiments/phase02/phase02.test.mjs`

The frozen Phase 00 test split (`benchmark.lock.json`) remains completely untouched.

---

## 1. Unified Mathematical Decomposition (`src/landscape/index.mjs`)

For a library configuration $\mathbf{x} \in \{0,1\}^N$, Phase 02 decouples global crowding/capacity envelopes from local structural interactions:
$$U_M(\mathbf{x}; \mathcal{D}, B) = u_0 + \underbrace{\frac{1}{1 + \gamma_{\text{crowd}}\max(0, \sum_i c_i x_i - C_{\text{budget}})}}_{\text{Stage 1: Retrieval/Routing Dilution }\mathcal{R}_M} \cdot \underbrace{\left(\sum_i h_i x_i + \sum_{(i,j)\in E_{\mathcal{H}}} J_{ij} x_i x_j + \dots\right)}_{\text{Stage 3: Residual Structural Hypergraph}} - \underbrace{\alpha_{\text{ctx}}\max\!\left(0, \sum_i \ell_i x_i - B_{\text{ctx}}\right)^2}_{\text{Stage 2: Context Saturation }\Psi_M} - \lambda_{\text{cost}}\sum_i \ell_i x_i.$$

### Exact-Cardinality Forgetting–Generalization Curve (Phase 00 Correction Applied)
Because $\max_{|\mathbf{x}| \le k} U_M(\mathbf{x})$ is trivially non-increasing in forgetting, Phase 02 defines the response curve over **exact** retention cardinality $k \in \{0, \dots, N\}$ ($f = (N-k)/N$):
$$G(k) = \max_{\|\mathbf{x}\|_0 = k} U_M(\mathbf{x}) - U_M(\mathbf{1}), \qquad \mathrm{MEV}_i(\mathbf{1}) = U_M(\mathbf{1}_{-i}) - U_M(\mathbf{1}).$$
At the full library, beneficial forgetting occurs if and only if $G(N-1) = \max_i \mathrm{MEV}_i(\mathbf{1}) > 0$.

---

## 2. Experiment A — Shell-Peeling Sparsity & Pre-Run Peak $f^*$ Forecasting ($N = 12$, 4,096 subsets, 20 seeds)

Training uses **only** noisy low-cardinality masks ($|\mathbf{x}| \le 2$: 79 / 4,096 = **1.93%** of the subset space, $\sigma_{\text{obs}} = 0.08$), and prospectively predicts all **4,017 unseen high-cardinality combinations** ($|\mathbf{x}| \ge 3$) plus the optimal forgetting ratio $f^*$ before evaluating any subset of size $\ge 3$:

### 2.1 "Peel-the-Shell" Exact Möbius Spectrum Audit
| Regime | Raw $U_M(\mathbf{x})$ Order $\le 2$ Energy | Shell-Peeled Order $\le 2$ Energy | Raw Top-20 Energy | Peeled Top-20 Energy |
| :--- | :---: | :---: | :---: | :---: |
| **S1 (Sparse Structural + Crowding/Saturation)** | **0.033%** (`0.00033`) | **99.92%** (`0.99916`) | 7.48% | **99.94%** |
| **S2 (Breakdown: Dense 3rd-Order Non-Local)** | 0.033% | **50.06%** (`0.50056`) | 7.48% | 93.15% |

Retrieval crowding $\mathcal{R}_M$ and context saturation $\Psi_M$ smear a 99.92% low-order structural core across all 12 Boolean interaction orders, collapsing raw low-order energy to 0.033%. Peeling the shell restores exact sparsity.

### 2.2 Prospective Prediction on 4,017 Unseen Combinations ($|\mathbf{x}| \ge 3$) & Peak $f^*$ Forecast
| Model (trained only on $\|\mathbf{x}\|\le 2$) | Unseen MAE | Unseen Sign Acc | Unseen Spearman $\rho$ | $\|f^*_{\text{pred}} - f^*_{\text{true}}\|$ | Retention Regret | Peak Gain Captured |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `M0_naive_additive` | 2.3797 | 84.98% | 0.2630 | 0.3167 | 6.5909 | 60.11% |
| `M1_naive_pairwise` | 2.9106 | 85.25% | 0.3058 | 0.3250 | 7.8042 | 52.60% |
| `M2_peeled_additive` | 0.4178 | 95.85% | 0.9432 | 0.0417 | 0.3143 | 98.06% |
| **`M3_noesis_peeled_hypergraph`** | **0.1057** | **98.59%** | **0.9973** | **0.0167** | **0.0109** | **99.94%** |
| *S2 Breakdown (`M3` under dense 3rd-order)* | *0.6175* | *92.94%* | *0.8907* | *0.0792* | *1.0752* | *94.27%* |

- **Key Result 1**: Without shell peeling, adding pairwise terms (`M1`) actually *worsens* unseen MAE (`2.9106` vs `2.3797`) because pairwise weights overfit the unmodeled crowding/saturation curvature.
- **Key Result 2**: With shell peeling + trigger hypergraph (`M3`), unseen MAE drops **22.5×** vs naive additive (`0.1057` vs `2.3797`) and **4.0×** vs peeled additive (`0.4178`), hitting **99.73%** rank correlation and forecasting $f^*$ within **1.67 pp** (`regret = 0.0109`, capturing **99.94%** of maximum forgetting gain).
- **LOO Non-Identifiability Counterexample**: Confirmed two 4-unit landscapes with `maxFullAndLooDiff = 0` yet different optima ($k^* = 3$ vs $k^* = 1$, $U^* = 2.5$ vs $4.5$), proving LOO alone cannot identify pairwise structure or optimal retention size.
- **Honest Breakdown Boundary (`S2`)**: When dense 3rd-order interactions account for ~50% of residual energy, `M3`'s unseen MAE degrades **5.8×** (`0.6175`) and retention regret jumps **98×** (`1.0752`).

---

## 3. Experiment B — Phase 00 Validation Split & Shell Identifiability (`phase00_validation_landscape.json`)

Evaluated strictly on the Phase 00 **validation split** (32 cases across 8 disjoint multiplier families; test split untouched), training on $|\mathbf{x}| \le 2$ (22 masks) and predicting unseen $|\mathbf{x}| \ge 3$ (42 masks):

| Model | Unseen MAE (95% Family Bootstrap CI) | Retention Regret |
| :--- | :---: | :---: |
| `additive_no_shell` | `1.5895` [`1.4548`, `1.7030`] | `0.4063` |
| `pairwise_no_shell` | `1.1429` [`1.1429`, `1.1429`] | `0.2188` |
| `peeled_additive` | `0.7237` [`0.5750`, `0.8525`] | `0.2500` |
| **`peeled_pairwise_known_shell`** | **`0.00003`** [`0.00002`, `0.00004`] | **`0.0000`** |
| **`peeled_pairwise_cv_estimated_shell` (+4 probes)** | **`0.00000`** [`0.00000`, `0.00000`] | **`0.0000`** |

- **Primary family-level contrast (peeled pairwise − peeled additive MAE)**: **`-0.7236`** (95% CI `[-0.8525, -0.5749]`, strictly negative).
- **Critical Identifiability Finding (guides Phase 03)**: When the context-overload shell $(B_{\text{ctx}}, \alpha_{\text{ctx}})$ is *unknown*, probes placed at a single overload cardinality ($|\mathbf{x}|=4$ only) leave $(B_{\text{ctx}}, \alpha_{\text{ctx}})$ confounded (`MAE = 0.2787`). Placing **4 probes across multiple cardinalities** ($|\mathbf{x}| \in \{3, 4, 5, 6\}$) breaks the degeneracy and recovers the exact shell and landscape (`MAE = 0.0000`, `regret = 0.0000`).

---

## 4. Experiment C — Exploratory Audit of Real BioMniBench Skill Libraries (`real_library_crowding_audit.json`)

Per Phase 00 rules, archived real runs are **exploratory** (not held-out confirmatory evidence):

- **Anonymized Self-Select Crowding ($N=23$ BioMniBench tasks)**: Even when the agent identified the right primary skill on **23/23 (100%)** tasks, removing task-ID name leaks caused the agent to over-load **3.348 skills/task** (up to all 23 skills = ~14,666 tokens; vs `0.870` under name-leak) and lowered mean reward by **`-0.1527`** compared to the single-skill V10 selector (`0.7643` vs `0.917`).
- **Critical Empirical Caveat (Falsification Warning for Phase 02.5)**:
  1. On the 23 real BioMniBench `SKILL.md` files, raw lexical Jaccard overlap is **dense** (`mean = 0.2323`; 87.0% of pairs have Jaccard $\ge 0.20$) because all 23 skills share domain boilerplate (bioinformatics/Python terms). Therefore, **naive lexical similarity cannot be used as the sparse trigger hypergraph $\mathcal{H}$**—the hypergraph must be built from structured trigger predicates / input–output signatures (from Phase 01 $\Sigma$) rather than raw bag-of-words overlap.
  2. Within the small $n=23$ anonymized sample, raw skill-load count alone does not negatively correlate with reward (`Spearman = +0.2523`) because task difficulty confounds load count. Controlled multi-skill interventions (with fixed task and matched padding) are required in Phase 02.5 / Phase 03.
