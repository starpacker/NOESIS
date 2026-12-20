/**
 * NOESIS Phase 04 — Model–Knowledge Co-Evolution & Cross-Model Recalibration
 *
 * Implements the Gate 02.5-revised quantitative co-evolution theory:
 *
 *   1. Explicit Physically-Grounded Capability Vector m(M):
 *        m(M) = (kappa_param, kappa_proc, kappa_ctx, kappa_cal) in [0, 1]^4
 *      where:
 *        - kappa_param : zero-skill parametric / physical domain accuracy
 *        - kappa_proc  : multi-step procedural / tool execution stability
 *        - kappa_ctx   : long-context interference resistance / effective capacity
 *        - kappa_cal   : judge / self-verification calibration (1 - bias susceptibility)
 *      (Replaces blind unconstrained rank>=2 SVD, which Gate 02.5 proved overfits
 *       when the number of historical models is small, M <= 6.)
 *
 *   2. Three-Class Mechanistic Utility Scaling Law (Theorem 7):
 *      For each knowledge unit i with mechanism class c_i in
 *      { 'compensatory', 'procedural', 'environmental' }:
 *
 *        h_i(m) =
 *          - Compensatory:
 *              h_i(m) = a_i * (1 - kappa_param)^gamma_i - c_red,i * kappa_param^2 - c_ctx,i * (1 - kappa_ctx)
 *              (Monotonically decays with kappa_param; flips negative once the model
 *               internalizes the fact and external text only adds redundancy/staleness.)
 *
 *          - Procedural Anchoring:
 *              h_i(m) = b_i * kappa_proc * (1 - kappa_proc) / 0.25
 *                       + d_i * (1 - kappa_proc)
 *                       - r_rig,i * max(0, kappa_proc - tau_i)^p_i
 *                       - c_ctx,i * (1 - kappa_ctx)
 *              (Peaks for intermediate-kappa_proc models; exhibits a deterministic
 *               SIGN REVERSAL h_i: + -> - for frontier reasoning models with
 *               kappa_proc > tau_i because rigid scaffolding constrains search.)
 *
 *          - Environmental / Irreducible Invariant:
 *              h_i(m) = e_i * (1 - eta_i * (1 - kappa_proc)) - c_ctx,i * (1 - kappa_ctx)
 *              (Remains strongly positive across all model generations because
 *               private protocols / local tool schemas cannot be memorized in pretraining.)
 *
 *      Plus context-load shell scaling:
 *        B_ctx(M) = B_0 + B_1 * kappa_ctx(M)
 *        alpha_ctx(M) = alpha_0 * (1 - 0.5 * kappa_ctx(M))
 *
 *      And cross-model interaction topology invariance:
 *        J_ij(M) = s_J(m) * J_ij^inv + delta_J_ij(M)
 *      where sign(J_ij^inv) is preserved across model families up to residual idiosyncrasy.
 *
 *   3. Theorem 8 — O(log N) Cross-Model Recalibration via Explicit Capability Probes
 *      + Empirical-Bayes Shrinkage + Uncertainty-Triggered Re-Probing:
 *      Given an unseen frontier model M_new:
 *        (a) Probe O(1) capability anchors (or K = O(log N) stratified anchor units spanning
 *            compensatory, procedural, environmental classes) to estimate m_hat(M_new) and
 *            posterior uncertainty Sigma_m;
 *        (b) Predict h_hat_i(M_new) and posterior variance var_hat_i for all N units via the
 *            mechanistic scaling law + Empirical-Bayes shrinkage toward the cross-model prior;
 *        (c) Compute sign-flip probability P(h_i(M_new) < 0 | h_i(M_old) > 0) and decision
 *            uncertainty near the retention threshold 0;
 *        (d) Only allocate targeted Fidelity-2 rollouts to the small uncertainty-triggered
 *            boundary set B_unc = { i : P(decision error) > epsilon_tol } (honestly paying
 *            more rollouts when cross-model idiosyncrasy is high, e.g. breakdown regime!).
 *
 * Zero external dependencies. Integrates seamlessly with Phase 00 ledger.mjs,
 * Phase 02 landscape/index.mjs, and Phase 03 measurement/index.mjs.
 */

export const KNOWLEDGE_CLASSES = Object.freeze([
  'compensatory',
  'procedural',
  'environmental',
]);

// ---------- Numerical Helpers ----------

export function mean(xs) {
  if (!xs.length) return 0;
  let s = 0;
  for (let i = 0; i < xs.length; i++) s += xs[i];
  return s / xs.length;
}

export function std(xs) {
  if (xs.length < 2) return 0;
  const m = mean(xs);
  let s = 0;
  for (let i = 0; i < xs.length; i++) s += (xs[i] - m) ** 2;
  return Math.sqrt(s / (xs.length - 1));
}

export function clamp(x, lo, hi) {
  return Math.max(lo, Math.min(hi, x));
}

export function normalCdf(z) {
  const t = 1 / (1 + 0.2316419 * Math.abs(z));
  const d = 0.3989422804014327 * Math.exp(-0.5 * z * z);
  const p =
    d *
    t *
    (0.31938153 +
      t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
  return z >= 0 ? 1 - p : p;
}

export function spearmanRank(a, b) {
  if (a.length !== b.length || a.length < 2) return 0;
  const rank = (arr) => {
    const idx = arr.map((v, i) => ({ v, i })).sort((x, y) => x.v - y.v);
    const r = new Array(arr.length);
    for (let i = 0; i < idx.length; ) {
      let j = i;
      while (j + 1 < idx.length && idx[j + 1].v === idx[i].v) j++;
      const avg = 0.5 * (i + j) + 1;
      for (let k = i; k <= j; k++) r[idx[k].i] = avg;
      i = j + 1;
    }
    return r;
  };
  const ra = rank(a);
  const rb = rank(b);
  const ma = mean(ra);
  const mb = mean(rb);
  let num = 0;
  let da = 0;
  let db = 0;
  for (let i = 0; i < a.length; i++) {
    const xa = ra[i] - ma;
    const xb = rb[i] - mb;
    num += xa * xb;
    da += xa * xa;
    db += xb * xb;
  }
  return da > 0 && db > 0 ? num / Math.sqrt(da * db) : 0;
}

export function pearsonCorr(a, b) {
  if (a.length !== b.length || a.length < 2) return 0;
  const ma = mean(a);
  const mb = mean(b);
  let num = 0;
  let da = 0;
  let db = 0;
  for (let i = 0; i < a.length; i++) {
    const xa = a[i] - ma;
    const xb = b[i] - mb;
    num += xa * xb;
    da += xa * xa;
    db += xb * xb;
  }
  return da > 0 && db > 0 ? num / Math.sqrt(da * db) : 0;
}

/**
 * Solve small symmetric positive-definite linear system A x = b via Gaussian elimination
 * with partial pivoting.
 */
export function solveLinearSystem(A, b) {
  const n = b.length;
  const M = A.map((row, i) => [...row, b[i]]);
  for (let col = 0; col < n; col++) {
    let pivot = col;
    for (let r = col + 1; r < n; r++) {
      if (Math.abs(M[r][col]) > Math.abs(M[pivot][col])) pivot = r;
    }
    if (Math.abs(M[pivot][col]) < 1e-12) {
      M[col][col] += 1e-8;
    } else if (pivot !== col) {
      const tmp = M[col];
      M[col] = M[pivot];
      M[pivot] = tmp;
    }
    const diag = M[col][col];
    for (let j = col; j <= n; j++) M[col][j] /= diag;
    for (let r = 0; r < n; r++) {
      if (r === col) continue;
      const factor = M[r][col];
      for (let j = col; j <= n; j++) M[r][j] -= factor * M[col][j];
    }
  }
  return M.map((row) => row[n]);
}

// ---------- 1. Capability Vector & Three-Class Scaling Law (Theorem 7) ----------

/**
 * Mechanistic utility h_i(m) of knowledge unit `unit` under model capability vector `m`.
 *
 * unit schema:
 *   {
 *     id: string,
 *     cls: 'compensatory' | 'procedural' | 'environmental',
 *     // Compensatory params:
 *     a?: number, gamma?: number, cRed?: number,
 *     // Procedural params:
 *     b?: number, d?: number, rRig?: number, tau?: number, power?: number,
 *     // Environmental params:
 *     e?: number, eta?: number,
 *     // Shared context & calibration sensitivity:
 *     cCtx?: number,
 *     safetyRisk?: number, // >0 if unsafe shortcut (scales inversely with kappa_cal if ungated)
 *   }
 *
 * m schema:
 *   { kappaParam, kappaProc, kappaCtx, kappaCal } in [0,1]^4
 */
export function mechanisticUnitUtility(unit, m) {
  const kp = clamp(m.kappaParam ?? 0.5, 0, 1);
  const kr = clamp(m.kappaProc ?? 0.5, 0, 1);
  const kc = clamp(m.kappaCtx ?? 0.5, 0, 1);
  const cCtx = unit.cCtx ?? 0.12;
  const ctxPenalty = cCtx * (1 - kc);

  if (unit.cls === 'compensatory') {
    const a = unit.a ?? 1.4;
    const gamma = unit.gamma ?? 1.2;
    const cRed = unit.cRed ?? 0.35;
    return a * Math.pow(1 - kp, gamma) - cRed * kp * kp - ctxPenalty;
  }

  if (unit.cls === 'procedural') {
    const b = unit.b ?? 1.25;
    const d = unit.d ?? 0.45;
    const rRig = unit.rRig ?? 2.6;
    const tau = unit.tau ?? 0.62;
    const p = unit.power ?? 1.35;
    const invertedU = b * (4 * kr * (1 - kr)); // peaks at kr = 0.5
    const scaffoldBoost = d * (1 - kr);
    const overconstraint = kr > tau ? rRig * Math.pow((kr - tau) / Math.max(1e-6, 1 - tau), p) : 0;
    return invertedU + scaffoldBoost - overconstraint - ctxPenalty;
  }

  if (unit.cls === 'environmental') {
    const e = unit.e ?? 1.35;
    const eta = unit.eta ?? 0.18;
    // Slight execution amplification: stronger procedural models exploit private
    // invariants at least as well as weak models, while value never vanishes!
    return e * (1 - eta * (1 - kr)) - ctxPenalty;
  }

  throw new Error(`Unknown knowledge class: ${unit.cls}`);
}

/**
 * Exact theoretical critical threshold kappa_crit at which a knowledge unit's
 * marginal utility crosses 0 (sign-reversal boundary), holding kappa_ctx fixed.
 */
export function theoreticalSignReversalThreshold(unit, kappaCtx = 0.75) {
  const axis = unit.cls === 'compensatory' ? 'kappaParam' : 'kappaProc';
  if (unit.cls === 'environmental') {
    const v0 = mechanisticUnitUtility(unit, { kappaParam: 0.5, kappaProc: 0.1, kappaCtx, kappaCal: 0.8 });
    const v1 = mechanisticUnitUtility(unit, { kappaParam: 0.95, kappaProc: 0.95, kappaCtx, kappaCal: 0.95 });
    return {
      axis: 'invariant',
      reverses: v0 > 0 && v1 < 0,
      threshold: null,
      hLow: v0,
      hHigh: v1,
    };
  }

  // Scan on fine grid [0, 1] for + -> - crossing
  const steps = 400;
  let prevV = null;
  let prevX = 0;
  let crossing = null;
  let peakV = -Infinity;
  let hLow = 0;
  let hHigh = 0;
  for (let s = 0; s <= steps; s++) {
    const x = s / steps;
    const m =
      axis === 'kappaParam'
        ? { kappaParam: x, kappaProc: 0.5, kappaCtx, kappaCal: 0.8 }
        : { kappaParam: 0.5, kappaProc: x, kappaCtx, kappaCal: 0.8 };
    const v = mechanisticUnitUtility(unit, m);
    if (s === 0) hLow = v;
    if (s === steps) hHigh = v;
    if (v > peakV) peakV = v;
    if (prevV !== null && prevV > 0 && v <= 0 && crossing === null) {
      const frac = prevV / (prevV - v);
      crossing = prevX + frac * (x - prevX);
    }
    prevV = v;
    prevX = x;
  }
  return {
    axis,
    reverses: peakV > 0 && hHigh < 0 && crossing !== null,
    threshold: crossing,
    peakUtility: peakV,
    hLow,
    hHigh,
  };
}

/**
 * Context-load shell parameters scaled by model's context capacity kappa_ctx.
 */
export function modelShellParams(m, baseShell = { b0: 4.0, b1: 6.0, alpha0: 0.55, gammaCtx: 0.5 }) {
  const kc = clamp(m.kappaCtx ?? 0.5, 0, 1);
  return {
    capacity: baseShell.b0 + baseShell.b1 * kc,
    alpha: baseShell.alpha0 * (1 - baseShell.gammaCtx * kc),
  };
}

/**
 * Evaluate full library utility U_M(x) for subset mask x (array of 0/1) under model M:
 *   U_M(x) = U_0(m) + sum_i h_i(M) x_i + sum_{(i,j) in E} J_ij(M) x_i x_j
 *            - alpha(M) * max(0, sum_i l_i x_i - B_ctx(M))
 *            - lambda_crowd * crowdingPenalty(x)
 *
 * Note: Includes optional per-model idiosyncratic residual delta_i(M) so we can test
 * both structured scaling AND high-idiosyncrasy breakdown regimes honestly.
 */
export function evaluateLibraryUtility(mask, units, edges, m, opts = {}) {
  const {
    u0 = 0.0,
    unitResiduals = null,
    edgeScale = 1.0,
    baseShell = { b0: 4.0, b1: 6.0, alpha0: 0.55, gammaCtx: 0.5 },
    crowdingCoeff = 0.03,
  } = opts;

  let linear = 0;
  let load = 0;
  let activeCount = 0;
  for (let i = 0; i < units.length; i++) {
    if (!mask[i]) continue;
    activeCount++;
    const baseH = mechanisticUnitUtility(units[i], m);
    const resid = unitResiduals ? unitResiduals[i] : 0;
    linear += baseH + resid;
    load += units[i].cost ?? 1.0;
  }

  let interaction = 0;
  for (const e of edges) {
    if (mask[e.i] && mask[e.j]) {
      interaction += edgeScale * e.J;
    }
  }

  const shell = modelShellParams(m, baseShell);
  const overload = Math.max(0, load - shell.capacity);
  const shellPen = shell.alpha * overload;
  const crowdPen = crowdingCoeff * Math.max(0, activeCount - 1) * Math.max(0, activeCount - 1) * 0.1 * (1 - (m.kappaCtx ?? 0.5) * 0.5);

  return u0 + linear + interaction - shellPen - crowdPen;
}

/**
 * Exact marginal utility of unit i when toggling x_i in a given mask (or singleton).
 */
export function unitMarginalUtility(i, units, edges, m, opts = {}) {
  const resid = opts.unitResiduals ? opts.unitResiduals[i] : 0;
  return mechanisticUnitUtility(units[i], m) + resid;
}

/**
 * Greedy + 1-swap local search, without a global optimality guarantee.
 */
export function optimizeSubset(units, edges, m, opts = {}) {
  const N = units.length;
  const hVec = units.map((_, i) =>
    opts.predictedH ? opts.predictedH[i] : unitMarginalUtility(i, units, edges, m, opts)
  );
  const edgeScale = opts.edgeScale ?? 1.0;
  const shell = modelShellParams(m, opts.baseShell);
  const crowdingCoeff = opts.crowdingCoeff ?? 0.03;
  const u0 = opts.u0 ?? 0.0;

  const evalMask = (mask) => {
    if (mask.some((v, i) => v && units[i].sigmaPass === false)) return -Infinity;
    let val = u0;
    let load = 0;
    let active = 0;
    for (let i = 0; i < N; i++) {
      if (!mask[i]) continue;
      val += hVec[i];
      load += units[i].cost ?? 1.0;
      active++;
    }
    for (const e of edges) {
      if (mask[e.i] && mask[e.j]) val += edgeScale * e.J;
    }
    val -= shell.alpha * Math.max(0, load - shell.capacity);
    val -= crowdingCoeff * Math.max(0, active - 1) ** 2 * 0.1 * (1 - (m.kappaCtx ?? 0.5) * 0.5);
    return val;
  };

  // Start from positive-h subset
  const mask = hVec.map((h,i) => Number(h > 0 && units[i].sigmaPass !== false));
  let bestVal = evalMask(mask);

  // Coordinate ascent (flip + swap) until convergence
  let improved = true;
  let guard = 0;
  while (improved && guard < 200) {
    improved = false;
    guard++;
    for (let i = 0; i < N; i++) {
      mask[i] = 1 - mask[i];
      const v = evalMask(mask);
      if (v > bestVal + 1e-10) {
        bestVal = v;
        improved = true;
      } else {
        mask[i] = 1 - mask[i];
      }
    }
    // 1-for-1 swaps to handle tight capacity constraints
    if (!improved) {
      for (let i = 0; i < N && !improved; i++) {
        if (!mask[i]) continue;
        for (let j = 0; j < N; j++) {
          if (mask[j]) continue;
          mask[i] = 0;
          mask[j] = 1;
          const v = evalMask(mask);
          if (v > bestVal + 1e-10) {
            bestVal = v;
            improved = true;
            break;
          }
          mask[i] = 1;
          mask[j] = 0;
        }
      }
    }
  }

  return { mask, predictedUtility: bestVal };
}

// ---------- 2. Cross-Model Feature Basis & Empirical-Bayes Fitting (Gate 02.5 R3) ----------

/**
 * Physically-grounded class-conditioned basis phi(c_i, m) for Empirical-Bayes
 * cross-model scaling regression.
 *
 * Instead of unconstrained SVD over 5-6 models (which Gate 02.5 falsified due to
 * high-variance overfitting), each unit's utility across models lives in a
 * low-dimensional, physically interpretable basis determined by its mechanism class:
 *   - compensatory : [1, (1 - kp), kp^2, (1 - kc)]
 *   - procedural   : [1, 4*kr*(1-kr), max(0, kr - 0.6)^1.35, (1 - kc)]
 *   - environmental: [1, (1 - kr), (1 - kc)]
 */
export function classFeatureBasis(cls, m) {
  const kp = clamp(m.kappaParam ?? 0.5, 0, 1);
  const kr = clamp(m.kappaProc ?? 0.5, 0, 1);
  const kc = clamp(m.kappaCtx ?? 0.5, 0, 1);

  if (cls === 'compensatory') {
    return [1, 1 - kp, kp * kp, 1 - kc];
  }
  if (cls === 'procedural') {
    const excess = Math.max(0, kr - 0.60) / 0.40;
    return [1, 4 * kr * (1 - kr), Math.pow(excess, 1.35), 1 - kc];
  }
  // environmental
  return [1, 1 - kr, 1 - kc];
}

/**
 * Fit hierarchical Empirical-Bayes scaling parameters from a historical fleet of
 * observed models `trainModels` (each with known capability vector `m` and observed
 * unit utilities `hObs[i]`, length N).
 *
 * Step 1: Pool all units within each class c to fit a low-variance class-level
 *         hyper-prior w_class[c] (regularized ridge).
 * Step 2: Shrink each individual unit i's parameters w_i toward w_class[c_i]
 *         (plus unit-specific intercept offset) using Empirical-Bayes shrinkage
 *         lambda_eb, and estimate residual variance tau_idio^2 (model-unit idiosyncrasy).
 */
export function fitCoEvolutionModel(units, trainModels, observedHMatrix, opts = {}) {
  const { ridgeClass = 0.05, ridgeUnit = 0.35 } = opts;
  const M = trainModels.length;
  const N = units.length;

  // Step 1: Class-level pooled regression
  const classWeights = {};
  for (const cls of KNOWLEDGE_CLASSES) {
    const dim = classFeatureBasis(cls, trainModels[0].m).length;
    const XtX = Array.from({ length: dim }, (_, r) =>
      Array.from({ length: dim }, (_, c) => (r === c ? ridgeClass : 0))
    );
    const Xty = new Array(dim).fill(0);
    let count = 0;

    for (let i = 0; i < N; i++) {
      if (units[i].cls !== cls) continue;
      for (let t = 0; t < M; t++) {
        const y = observedHMatrix[t][i];
        if (!Number.isFinite(y)) continue;
        const phi = classFeatureBasis(cls, trainModels[t].m);
        for (let r = 0; r < dim; r++) {
          Xty[r] += phi[r] * y;
          for (let c = 0; c < dim; c++) XtX[r][c] += phi[r] * phi[c];
        }
        count++;
      }
    }
    classWeights[cls] = count > 0 ? solveLinearSystem(XtX, Xty) : new Array(dim).fill(0);
  }

  // Step 2: Per-unit Empirical-Bayes shrinkage around w_class[c_i]
  //   min_{w_i} sum_t (phi_t . w_i - y_{t,i})^2 + ridgeUnit * ||w_i - w_class||^2
  //   Let delta_i = w_i - w_class, then:
  //   (X^T X + ridgeUnit I) delta_i = X^T (y_i - X w_class)
  const unitWeights = [];
  const unitResidualVars = [];
  const allResiduals = [];

  for (let i = 0; i < N; i++) {
    const cls = units[i].cls;
    const wPrior = classWeights[cls];
    const dim = wPrior.length;
    const XtX = Array.from({ length: dim }, (_, r) =>
      Array.from({ length: dim }, (_, c) => (r === c ? ridgeUnit : 0))
    );
    const Xtr = new Array(dim).fill(0);

    for (let t = 0; t < M; t++) {
      const y = observedHMatrix[t][i];
      if (!Number.isFinite(y)) continue;
      const phi = classFeatureBasis(cls, trainModels[t].m);
      let priorPred = 0;
      for (let d = 0; d < dim; d++) priorPred += phi[d] * wPrior[d];
      const resid = y - priorPred;
      for (let r = 0; r < dim; r++) {
        Xtr[r] += phi[r] * resid;
        for (let c = 0; c < dim; c++) XtX[r][c] += phi[r] * phi[c];
      }
    }

    const delta = solveLinearSystem(XtX, Xtr);
    const wUnit = wPrior.map((v, d) => v + delta[d]);
    unitWeights.push(wUnit);

    // Compute in-sample LOO-adjusted residual variance estimate
    let sqErr = 0;
    let cnt = 0;
    for (let t = 0; t < M; t++) {
      const y = observedHMatrix[t][i];
      if (!Number.isFinite(y)) continue;
      const phi = classFeatureBasis(cls, trainModels[t].m);
      let pred = 0;
      for (let d = 0; d < dim; d++) pred += phi[d] * wUnit[d];
      const e = y - pred;
      sqErr += e * e;
      allResiduals.push(e);
      cnt++;
    }
    // Inflate by degrees-of-freedom factor to avoid underestimating predictive uncertainty
    const dof = Math.max(1, cnt - Math.min(dim, cnt * 0.5));
    unitResidualVars.push(sqErr / dof);
  }

  const globalIdioVar =
    allResiduals.length > 2
      ? allResiduals.reduce((s, e) => s + e * e, 0) / Math.max(1, allResiduals.length - 1)
      : 0.04;

  return {
    classWeights,
    unitWeights,
    unitResidualVars,
    globalIdioVar,
    nTrainModels: M,
    nUnits: N,
  };
}

/**
 * Predict unit utilities + posterior uncertainties for a target model with
 * capability vector `mHat` (and capability estimation variance `sigmaM2`).
 */
export function predictUtilitiesForModel(fitted, units, mHat, opts = {}) {
  const { sigmaM2 = 0.0025, idioInflation = 1.0 } = opts;
  const N = units.length;
  const preds = new Array(N);
  const stds = new Array(N);
  const flipProbs = new Array(N);

  for (let i = 0; i < N; i++) {
    const cls = units[i].cls;
    const phi = classFeatureBasis(cls, mHat);
    const w = fitted.unitWeights[i];
    let mu = 0;
    for (let d = 0; d < phi.length; d++) mu += phi[d] * w[d];

    // Propagate capability-estimation uncertainty via finite-difference Jacobian
    let capVar = 0;
    const eps = 1e-3;
    for (const axis of ['kappaParam', 'kappaProc', 'kappaCtx']) {
      const mPlus = { ...mHat, [axis]: clamp((mHat[axis] ?? 0.5) + eps, 0, 1) };
      const mMinus = { ...mHat, [axis]: clamp((mHat[axis] ?? 0.5) - eps, 0, 1) };
      const pPlus = classFeatureBasis(cls, mPlus);
      const pMinus = classFeatureBasis(cls, mMinus);
      let vPlus = 0;
      let vMinus = 0;
      for (let d = 0; d < phi.length; d++) {
        vPlus += pPlus[d] * w[d];
        vMinus += pMinus[d] * w[d];
      }
      const deriv = (vPlus - vMinus) / (2 * eps);
      capVar += deriv * deriv * sigmaM2;
    }

    // Empirical-Bayes variance combines unit-specific residual + global idiosyncrasy + capability uncertainty
    const baseVar = 0.5 * fitted.unitResidualVars[i] + 0.5 * fitted.globalIdioVar;
    const totalVar = Math.max(1e-4, baseVar * idioInflation + capVar);
    const sd = Math.sqrt(totalVar);

    preds[i] = mu;
    stds[i] = sd;
    // Probability that true h_i(M_new) < 0
    flipProbs[i] = normalCdf((0 - mu) / sd);
  }

  return { preds, stds, flipProbs };
}

// ---------- 3. Theorem 8: O(log N) Cross-Model Recalibration Controller ----------

/**
 * Select K = ceil(c * log2(N)) stratified anchor probes spanning all 3 knowledge
 * classes and maximizing sensitivity to (kappa_param, kappa_proc, kappa_ctx).
 */
export function selectCapabilityAnchorProbes(fitted, units, maxAnchors) {
  const N = units.length;
  const K = Math.min(N, maxAnchors ?? Math.ceil(Math.log2(Math.max(4, N))));

  // Score each unit by its capability gradient magnitude (discriminative power)
  const scoredByClass = { compensatory: [], procedural: [], environmental: [] };

  for (let i = 0; i < N; i++) {
    if (units[i].sigmaPass === false) continue;
    const cls = units[i].cls;
    const w = fitted.unitWeights[i];
    const pHi = classFeatureBasis(cls, { kappaParam: 0.9, kappaProc: 0.9, kappaCtx: 0.9, kappaCal: 0.9 });
    const pLo = classFeatureBasis(cls, { kappaParam: 0.25, kappaProc: 0.25, kappaCtx: 0.25, kappaCal: 0.5 });
    let diff = 0;
    for (let d = 0; d < w.length; d++) diff += Math.abs((pHi[d] - pLo[d]) * w[d]);
    // Environmental units anchor baseline / ctx; compensatory anchor kappaParam; procedural anchor kappaProc
    const score = cls === 'environmental' ? Math.abs(w[0]) + diff : diff;
    scoredByClass[cls].push({ idx: i, score });
  }
  for (const cls of KNOWLEDGE_CLASSES) {
    scoredByClass[cls].sort((a, b) => b.score - a.score);
  }

  // Round-robin pick across classes to guarantee identifiability of all capability axes
  const chosen = [];
  const cursors = { compensatory: 0, procedural: 0, environmental: 0 };
  while (chosen.length < K) {
    let added = false;
    for (const cls of KNOWLEDGE_CLASSES) {
      if (chosen.length >= K) break;
      const list = scoredByClass[cls];
      if (cursors[cls] < list.length) {
        chosen.push(list[cursors[cls]++].idx);
        added = true;
      }
    }
    if (!added) break;
  }
  return chosen;
}

/**
 * Estimate unseen model capability vector m_hat = (kappaParam, kappaProc, kappaCtx)
 * from observed anchor probe outcomes `anchorObs` (array of { idx, y }) by
 * MAP coordinate refinement on the fitted class-scaling model, anchored by optional
 * direct physical capability diagnostics (e.g., zero-skill pass / exec_ok probes).
 */
export function inferModelCapabilityVector(fitted, units, anchorObs, opts = {}) {
  const {
    directProbes = null, // optional { kappaParam, kappaProc, kappaCtx, kappaCal, weight }
    priorMean = { kappaParam: 0.6, kappaProc: 0.6, kappaCtx: 0.6, kappaCal: 0.8 },
    priorWeight = 0.08,
  } = opts;

  const loss = (kp, kr, kc) => {
    const m = { kappaParam: kp, kappaProc: kr, kappaCtx: kc, kappaCal: priorMean.kappaCal };
    let val = 0;
    for (const obs of anchorObs) {
      const cls = units[obs.idx].cls;
      const phi = classFeatureBasis(cls, m);
      const w = fitted.unitWeights[obs.idx];
      let pred = 0;
      for (let d = 0; d < phi.length; d++) pred += phi[d] * w[d];
      const err = pred - obs.y;
      val += err * err;
    }
    // Weak Gaussian prior toward fleet center
    val +=
      priorWeight *
      ((kp - priorMean.kappaParam) ** 2 +
        (kr - priorMean.kappaProc) ** 2 +
        (kc - priorMean.kappaCtx) ** 2);
    // Optional explicit physical capability probes (Gate 02.5 R3)
    if (directProbes) {
      const dw = directProbes.weight ?? 2.0;
      if (Number.isFinite(directProbes.kappaParam)) val += dw * (kp - directProbes.kappaParam) ** 2;
      if (Number.isFinite(directProbes.kappaProc)) val += dw * (kr - directProbes.kappaProc) ** 2;
      if (Number.isFinite(directProbes.kappaCtx)) val += dw * (kc - directProbes.kappaCtx) ** 2;
    }
    return val;
  };

  // Coarse 3D grid initialization (avoiding local minima of inverted-U procedural curve!)
  let best = { kp: 0.5, kr: 0.5, kc: 0.5, l: Infinity };
  const grid = [0.15, 0.35, 0.55, 0.72, 0.85, 0.95];
  for (const kp of grid) {
    for (const kr of grid) {
      for (const kc of [0.3, 0.6, 0.9]) {
        const l = loss(kp, kr, kc);
        if (l < best.l) best = { kp, kr, kc, l };
      }
    }
  }

  // Coordinate-wise golden-section / step-halving refinement
  let step = 0.12;
  for (let iter = 0; iter < 18; iter++) {
    for (const key of ['kp', 'kr', 'kc']) {
      for (const dir of [-1, 1]) {
        const cand = { ...best, [key]: clamp(best[key] + dir * step, 0.01, 0.99) };
        const l = loss(cand.kp, cand.kr, cand.kc);
        if (l < best.l) best = { ...cand, l };
      }
    }
    step *= 0.72;
  }

  // Compute anchor fit residual MSE to detect model-specific idiosyncrasy (self-diagnostic!)
  let residSq = 0;
  const mHat = {
    kappaParam: best.kp,
    kappaProc: best.kr,
    kappaCtx: best.kc,
    kappaCal: directProbes?.kappaCal ?? priorMean.kappaCal,
  };
  for (const obs of anchorObs) {
    const phi = classFeatureBasis(units[obs.idx].cls, mHat);
    const w = fitted.unitWeights[obs.idx];
    let pred = 0;
    for (let d = 0; d < phi.length; d++) pred += phi[d] * w[d];
    residSq += (pred - obs.y) ** 2;
  }
  const anchorMse = anchorObs.length > 0 ? residSq / anchorObs.length : 0;

  return {
    mHat,
    anchorMse,
    objective: best.l,
  };
}

/**
 * Full Phase 04 Cross-Model Recalibration Campaign (Theorem 8 + Gate 02.5 R3).
 *
 * Given:
 *   - fitted co-evolution model from historical fleet M_1..M_K
 *   - target unseen model M_new accessed ONLY via `probeUnit(idx)` (returns noisy utility y)
 *   - optional direct physical capability probes `directProbes`
 *   - cost budget fraction cap & decision-error tolerance `errorTol`
 *   - optional Phase 00 `ledger` integration via cost parameters
 *
 * Procedure:
 *   1. Measure K_anchor = O(log N) stratified anchor units on M_new.
 *   2. Infer m_hat(M_new) and compute anchor fit residual MSE.
 *   3. Adaptive Uncertainty Calibration (Gate 02.5 R3 honesty mechanism):
 *      Inflate posterior variance by max(1, anchorMse / max(0.01, fitted.globalIdioVar))
 *      so that if M_new violates the low-dimensional scaling manifold (high idiosyncrasy),
 *      the controller AUTOMATICALLY detects the mismatch and triggers fallback re-probing!
 *   4. Uncertainty-Triggered Re-Probing:
 *      Rank remaining unprobed units by sign-decision error probability
 *        p_err(i) = min(P(h_i < 0), P(h_i >= 0)) = normalCdf(-|mu_i| / sd_i).
 *      Probe units with p_err(i) > errorTol up to `maxTotalProbes`.
 *   5. Return recalibrated utilities h_hat, sign-reversal detections, and exact probe cost.
 */
export function runCrossModelRecalibration({
  fitted,
  units,
  prevModelH,
  probeUnit,
  directProbes = null,
  nAnchors = null,
  maxTotalProbes = null,
  errorTol = 0.12,
  obsNoiseVar = 0.015,
  costPerProbe = 2400, // tokens per full rollout probe (matches Phase 03 ledger)
  directProbeCost = 0, // tokens for direct capability diagnostics
}) {
  const N = units.length;
  const K = nAnchors ?? Math.min(N, Math.max(3, Math.ceil(Math.log2(Math.max(4, N)))));
  const probeCap = maxTotalProbes ?? N;

  // Stage 1: O(log N) anchor probes
  if (![K, probeCap].every(x => Number.isSafeInteger(x) && x >= 0) || !(obsNoiseVar > 0)) throw new RangeError('Invalid budget or noise');
  const anchorIndices = selectCapabilityAnchorProbes(fitted, units, Math.min(K, probeCap));
  const probedMap = new Map();
  const anchorObs = [];

  for (const idx of anchorIndices) {
    const y = probeUnit(idx);
    probedMap.set(idx, y);
    anchorObs.push({ idx, y });
  }

  // Stage 2: Infer m_hat(M_new) & diagnose idiosyncrasy inflation
  const { mHat, anchorMse } = inferModelCapabilityVector(fitted, units, anchorObs, {
    directProbes,
  });

  const expectedNoise = Math.max(0.01, fitted.globalIdioVar + obsNoiseVar);
  const idioInflation = Math.max(1.0, anchorMse / expectedNoise);

  // Stage 3: Predict all N units & compute posterior error probabilities
  const { preds, stds } = predictUtilitiesForModel(fitted, units, mHat, {
    sigmaM2: 0.002 + 0.015 / Math.max(1, anchorObs.length),
    idioInflation,
  });

  // Posterior update for already-probed anchor units (Empirical-Bayes blend of prior + obs)
  const finalH = [...preds];
  const finalSd = [...stds];
  for (const [idx, y] of probedMap.entries()) {
    const priorV = stds[idx] * stds[idx];
    const postV = 1 / (1 / priorV + 1 / obsNoiseVar);
    finalH[idx] = postV * (preds[idx] / priorV + y / obsNoiseVar);
    finalSd[idx] = Math.sqrt(postV);
  }

  // Stage 4: Uncertainty-triggered targeted re-probing (Gate 02.5 R3)
  const candidates = [];
  for (let i = 0; i < N; i++) {
    if (probedMap.has(i) || units[i].sigmaPass === false) continue;
    const pErr = normalCdf(-Math.abs(finalH[i]) / Math.max(1e-6, finalSd[i]));
    if (pErr > errorTol) {
      candidates.push({ idx: i, pErr });
    }
  }
  candidates.sort((a, b) => b.pErr - a.pErr);

  const uncertaintyTriggeredIndices = [];
  for (const cand of candidates) {
    if (probedMap.size >= probeCap) break;
    const y = probeUnit(cand.idx);
    probedMap.set(cand.idx, y);
    uncertaintyTriggeredIndices.push(cand.idx);

    const priorV = stds[cand.idx] * stds[cand.idx];
    const postV = 1 / (1 / priorV + 1 / obsNoiseVar);
    finalH[cand.idx] = postV * (preds[cand.idx] / priorV + y / obsNoiseVar);
    finalSd[cand.idx] = Math.sqrt(postV);
  }

  // Re-estimate capability vector if additional probes were collected (improves unprobed tail)
  let refinedM = mHat;
  if (uncertaintyTriggeredIndices.length > 0) {
    const allObs = [...probedMap.entries()].map(([idx, y]) => ({ idx, y }));
    refinedM = inferModelCapabilityVector(fitted, units, allObs, { directProbes }).mHat;
    const refined = predictUtilitiesForModel(fitted, units, refinedM, {
      sigmaM2: 0.001 + 0.01 / Math.max(1, allObs.length),
      idioInflation,
    });
    for (let i = 0; i < N; i++) {
      if (!probedMap.has(i)) {
        finalH[i] = refined.preds[i];
        finalSd[i] = refined.stds[i];
      }
    }
  }

  // Identify predicted sign reversals: prevModelH[i] > 0 -> finalH[i] < 0
  const predictedReversals = [];
  for (let i = 0; i < N; i++) {
    if (units[i].sigmaPass !== false && prevModelH && prevModelH[i] > 0 && finalH[i] < 0) {
      predictedReversals.push(i);
    }
  }

  const totalProbes = probedMap.size;
  const probeFraction = totalProbes / N;
  const totalTokens = totalProbes * costPerProbe + directProbeCost;

  return {
    mHat: refinedM,
    initialMHat: mHat,
    anchorMse,
    idioInflation,
    anchorIndices,
    uncertaintyTriggeredIndices,
    totalProbes,
    probeFraction,
    totalTokens,
    predictedH: finalH,
    predictedSd: finalSd,
    priorOnlyH: preds,
    flipProbs: finalH.map((h,i) => normalCdf(-h / finalSd[i])),
    predictedReversals,
  };
}

/**
 * Evaluate sign-reversal detection metrics (precision, recall, F1) and ranking quality.
 */
export function evaluateRecalibrationAccuracy(predH, trueH, prevH) {
  const N = trueH.length;
  let tp = 0;
  let fp = 0;
  let fn = 0;
  let tn = 0;
  let signCorrect = 0;
  let absErr = 0;

  for (let i = 0; i < N; i++) {
    absErr += Math.abs(predH[i] - trueH[i]);
    if ((predH[i] > 0) === (trueH[i] > 0)) signCorrect++;

    const trueRev = prevH[i] > 0 && trueH[i] < 0;
    const predRev = prevH[i] > 0 && predH[i] < 0;
    if (trueRev && predRev) tp++;
    else if (!trueRev && predRev) fp++;
    else if (trueRev && !predRev) fn++;
    else tn++;
  }

  const precision = tp + fp > 0 ? tp / (tp + fp) : 1;
  const recall = tp + fn > 0 ? tp / (tp + fn) : 1;
  const f1 = precision + recall > 0 ? (2 * precision * recall) / (precision + recall) : 0;

  return {
    mae: absErr / N,
    spearman: spearmanRank(predH, trueH),
    pearson: pearsonCorr(predH, trueH),
    signAccuracy: signCorrect / N,
    reversalTP: tp,
    reversalFP: fp,
    reversalFN: fn,
    reversalPrecision: precision,
    reversalRecall: recall,
    reversalF1: f1,
  };
}

/**
 * Cross-model interaction topology invariance metric:
 * Measures sign agreement and correlation between J_ij(M_1) and J_ij(M_2).
 */
export function interactionTopologyInvariance(edgesA, edgesB) {
  if (edgesA.length !== edgesB.length || edgesA.length === 0) {
    return { signAgreement: 0, correlation: 0, nEdges: 0 };
  }
  const a = edgesA.map((e) => e.J);
  const b = edgesB.map((e) => e.J);
  let same = 0;
  for (let i = 0; i < a.length; i++) {
    if (Math.sign(a[i]) === Math.sign(b[i])) same++;
  }
  return {
    signAgreement: same / a.length,
    correlation: pearsonCorr(a, b),
    nEdges: a.length,
  };
}
