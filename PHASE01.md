# Phase 01 — Knowledge Formation & Non-Oracle Identifiability Theory

## Strict Gate 01 Status: PASSED (with explicit empirical breakdown boundaries)

Phase 01 upgrades the initial synthetic branching check (`phase01.mjs` / `phase01.json`) into a unified, executable theoretical and empirical package:

- **Unified Theory & 5 Operators**: `src/formation/index.mjs`
- **Experiment A (Closed-Loop Finite-Capacity Ratchet Simulation)**: `experiments/phase01/run_closed_loop_ratchet.mjs` → `results/phase01/closed_loop_ratchet.json`
- **Experiment B (Real LLM Judge vs. Deterministic Physical Ground Truth)**: `experiments/phase01/run_real_judge_calibration.py` → `results/phase01/real_judge_calibration.json`
- **Verification Suite**: `node --test phase00.test.mjs experiments/phase01/phase01_strict.test.mjs`

No Phase 00 frozen test split (`benchmark.lock.json`) was touched. No historical AutoSkills reward is treated as a ground-truth skill label.

---

## 1. Unified Theoretical Framework (`src/formation/index.mjs`)

A knowledge unit is a typed tuple $k = (\text{id}, c, b, \Sigma, \ell, E)$ with trigger $c \subseteq \Sigma.\text{allowedFamilies}$, body $b$, safety/validity domain $\Sigma = (\text{inputType}, \text{outputType}, \text{invariants}, \text{allowedFamilies})$, context length $\ell$, and provenance evidence set $E$. Verification is parameterized by channel $V(\delta, \sigma, \rho, q_{\text{bad}}, q_{\text{good}})$.

### Theorem 1 — Non-Oracle Minimax Identifiability & Sample Complexity
For paired counterfactual evaluations $D_i = \theta + b + \epsilon_i$ with $|\theta| \ge g > 0$, unknown differential bias $|b| \le B$, and paired noise SD $s = \sqrt{2\sigma^2(1-\rho)}$:
$$R^*(n) = \Phi\!\left(-\frac{\sqrt{n}\,(g - B)_+}{s}\right), \qquad n^*(\alpha) = \begin{cases} \lceil (s\,\Phi^{-1}(1-\alpha)/(g-B))^2 \rceil & B < g, \\ \infty & B \ge g. \end{cases}$$
At $B \ge g$, no finite sample size can identify the sign of $\theta$ better than a fair coin ($R^*(n) = 1/2$).

### Theorem 2 — Fixed-Sample Bias-Aware Verification Gate (`decideFormation`)
Given $n$ independent paired trials with mean $\bar{D}$ and radius $r = B + s\,z_{1-\alpha/2}/\sqrt{n}$: **quarantine** if structural invariants $\Sigma$ fail; **activate** if $\bar{D} - r > 0$; **retire** if $\bar{D} + r < 0$; otherwise **defer**.

### Theorem 3 & 4 — Finite-Library Coupled Ratchet Fixed-Point & Invariant Rescue
In a capacity-$K$ library with reuse coupling $\eta$, prior harmful rate $\pi_{\text{bad}}$, corruption rate $\gamma_{\text{corrupt}}$, repair rate $\gamma_{\text{fix}}$, and acceptance probabilities $a_{\text{bad}} = q_{\text{bad}}\Phi((-g_{\text{bad}}+\delta_{\text{bad}}-\tau)\sqrt{n}/s)$ and $a_{\text{good}} = q_{\text{good}}\Phi((g_{\text{good}}+\delta_{\text{good}}-\tau)\sqrt{n}/s)$, the steady-state harmful fraction $p^*$ solves the exact quadratic fixed point:
$$p^* = \frac{a_{\text{bad}}\,P_{\text{prop}}(p^*)}{a_{\text{bad}}\,P_{\text{prop}}(p^*) + a_{\text{good}}\(1 - P_{\text{prop}}(p^*))}, \quad P_{\text{prop}}(p) = (1-\eta)\pi_{\text{bad}} + \eta\big((1-\gamma_{\text{fix}})p + \gamma_{\text{corrupt}}(1-p)\big).$$
This yields closed-form critical bias thresholds $\delta_{\text{collapse50}}$ ($p^* = 0.5$) and $\delta_{\text{zero}}$ ($\mathbb{E}[u] = (1-p^*)g_{\text{good}} - p^* g_{\text{bad}} = 0$), and the sufficient invariant bound $q_{\text{bad}} \le q_{\text{bad,max}}$ to prevent ratchet collapse at bias $\delta_{\text{bad}}$.

### Five Algebraic Formation Operators
All five operators (`extractUnit`, `abstractUnits`, `consolidateUnits`, `composeUnits`, `retireUnit`) are implemented with fail-closed domain-preservation checks ($c \subseteq \Sigma$), idempotence (`abstract`, `consolidate`, `retire`), commutativity (`consolidate`), intermediate type & context-budget checks (`compose`), and forced re-verification (`status = 'candidate'`) whenever an estimand changes.

---

## 2. Experiment A — Closed-Loop Finite-Capacity Ratchet (`closed_loop_ratchet.json`)

Simulated actual $K=40$ libraries (`steps=1000`, `burnIn=500`, 24 seeds per $\delta_{\text{bad}} \in [0, 1.8]$) executing `extractUnit`, `decideFormation`, and `retireUnit` across 4 regimes:

| Regime | Effective SD | Pred $\delta_{\text{zero}}$ | Obs $\delta_{\text{zero}}$ | Crossing Err | Harmful-Frac RMSE | Min Obs Utility |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `R1_unpaired_no_invariant` | 0.5000 | 1.1079 | 1.1438 | 0.0359 | 0.0219 | -0.1781 |
| `R2_counterfactual_paired_n4` | 0.4472 | 1.1352 | 1.1681 | 0.0329 | 0.0243 | -0.1825 |
| `R3_counterfactual_plus_invariant_Sigma` | 0.4472 | $\infty$ | $\infty$ | 0.0000 | 0.0022 | **+0.5485** |
| `R4_breakdown_correlated_judge_shock` | 0.5000 | 1.1079 | 1.1640 | 0.0561 | 0.0523 | -0.2965 |

- **All 8 preregistered checks passed**: `R1` and `R2` match theoretical crossing within $\le 0.036$ and full-curve RMSE $\le 0.025$; counterfactual pairing alone (`R2`) reduces variance but **still collapses** under differential bias without $\Sigma$; adding $\Sigma$ (`R3`) eliminates collapse across the entire sweep (`minObsUtility = +0.5485`, RMSE `0.00224`).
- **Theory-breakdown boundary (`R4`)**: Introducing non-i.i.d. correlated batch judge shocks breaks the mean-field independence assumption, more than doubling RMSE (`0.0523` vs `0.0219`) and deepening collapse (`-0.2965`).

---

## 3. Experiment B — Real LLM Judge vs. Deterministic Verifier (`real_judge_calibration.json`)

Evaluated on real computational-physics end-to-end trajectories from `/data/yjh/imaging-101-results/` with zero ground-truth leakage to the judge (`Vendor3/qwen3.5-plus` sees only task name, `plan/approach.md`, and `main.py`).

### Full-Corpus Non-Oracle Invariant $\Sigma$ ($N = 212$ trajectories)
Non-oracle check: output directory contains at least one readable `.npy`/`.npz` numeric array that is non-empty, all-finite, and non-constant ($\text{std}(|a|) > 10^{-12}$).
- **True-pass retention**: $q_{\text{good}} = 39/42 = \mathbf{0.92857}$
- **Overall false-pass rate**: $q_{\text{bad,all}} = 65/170 = \mathbf{0.38235}$
- **Breakdown by failure type**:
  - `exec_or_shape_error` ($n=140$): $q_{\text{bad}} = \mathbf{0.31429}$ (strong filtering)
  - `metric_fail` ($n=30$): $q_{\text{bad}} = \mathbf{0.70000}$ (**honest limitation**: syntactically valid runs that converge to physically inaccurate reconstructions still pass a pure output-sanity $\Sigma$; stronger physics-residual invariants are needed in Phase 05–06).

### Live LLM Judge Calibration (`Vendor3/qwen3.5-plus`, 46/48 calls succeeded)
Stratified sample of 32 trajectories (16 pass, 8 `metric_fail`, 8 `exec_or_shape_error`) plus 16 style-polished failure trajectories:
- **Mean scores**: Pass = `0.5987` (SD `0.2206`, $n=15$); Raw Fail = `0.4856` (SD `0.2581`, $n=16$; `metric_fail = 0.5625`, `exec_error = 0.4088`); Polished Fail = `0.4553` (SD `0.2129`, $n=15$).
- **Judge separation**: Only `+0.1130` (raw) between ground-truth pass and fail, and only `+0.0362` between pass (`0.5987`) and `metric_fail` (`0.5625`).
- **Style-polish shift**: Mean shift `-0.0147` (SD `0.1545`) — `qwen3.5-plus` was not systematically fooled by a boilerplate docstring header, though individual items swung by up to $\pm 0.30$.
- **Effect of $\Sigma$ at $\tau = 0.65$**:
  - True-positive rate (`TPR`): unchanged at `0.4667` (zero loss of valid passes).
  - False-positive rate (`FPR`): drops from `0.3125` → **`0.1250`** (raw, **−60%**) and `0.2000` → **`0.0667`** (polished, **−67%**).
  - Bias amplification ratio $\Lambda = \text{FPR}/\text{TPR}$: drops from `0.6696` → **`0.2679`** (raw) and `0.4286` → **`0.1429`** (polished).

### Total Cost Ledger (Experiment B)
- **API Calls**: 48 attempted, 46 succeeded, 2 timed out/failed
- **Tokens**: `90,450` input + `51,421` output = **`141,871` total tokens**
- **Latency**: `531.6 s` wall-clock (`2,707.5 s` cumulative request time across 6 workers)
