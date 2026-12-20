/**
 * NOESIS Phase 02 — Decomposed Knowledge Interaction Landscape & Predictive Forgetting Theory
 *
 * Implements the unified Phase 02 mathematical framework:
 *  1. Two-stage Knowledge Utility Functional U_M(x; D, B):
 *       - Stage 1 (Retrieval & Routing Crowding): R_M(q; x) via trigger-overlap competition
 *       - Stage 2 (Context-Load Saturation Envelope): Psi_M(sum_i ell_i z_i - B_ctx)
 *       - Stage 3 (Residual Structural Interaction): U_0 + sum h_i z_i + sum_{i<j} J_{ij} z_i z_j + ...
 *  2. "Peel-the-Shell" Decomposition & Sparsity Diagnostics:
 *       - Exact Walsh-Hadamard / Mobius interaction spectrum (to quantify dense vs sparse energy)
 *       - Shell-peeled pairwise hypergraph regression (OLS / ridge) from partial subset observations
 *  3. Exact-Cardinality Forgetting-Generalization Response Curve:
 *       - G(k) = max_{||x||_0 = k} U_M(x) - U_M(1)  (fixes the <=k monotonicity bug)
 *       - Marginal Exclusion Value: MEV_i(x) = U_M(x_{-i}) - U_M(x)
 *       - Prospective prediction of unseen subset utility, sign/rank, and optimal retention k* / f*
 */
import assert from 'node:assert/strict';

// ── Bitmask & Combinatorial Helpers ──────────────────────────────────────────

export function popcount(mask) {
  let c = 0, m = mask >>> 0;
  while (m) { m &= m - 1; c++; }
  return c;
}

export function maskToBits(mask, n) {
  const bits = new Array(n);
  for (let i = 0; i < n; i++) bits[i] = (mask >>> i) & 1;
  return bits;
}

export function bitsToMask(bits) {
  let m = 0;
  for (let i = 0; i < bits.length; i++) {
    if (bits[i]) m |= (1 << i);
  }
  return m;
}

// ── Stage 1 & 2: Retrieval Crowding R_M and Context Saturation Psi_M ─────────

/**
 * Context-load saturation penalty Psi_M(load - B_ctx).
 * Convex quadratic overload beyond context budget B_ctx.
 */
export function contextSaturationPenalty(load, ctxBudget, alphaCtx = 1.0) {
  assert(Number.isFinite(load) && Number.isFinite(ctxBudget) && Number.isFinite(alphaCtx));
  const excess = Math.max(0, load - ctxBudget);
  return alphaCtx * excess * excess;
}

/**
 * Stage-1 Retrieval Crowding Factor for a query q with relevance vector r_q[i] >= 0.
 * Under softmax/Luce routing competition with background temperature/mass kappa_0 > 0:
 *   p_hit(i | x, q) = (x_i * r_q[i]) / (kappa_0 + sum_j x_j * w_crowd[j])
 * When x has many overlapping distractors, routing mass is diluted across all active units.
 */
export function routingWeights(mask, relevance, crowdingWeights, kappa0 = 1.0) {
  const n = relevance.length;
  let denom = kappa0;
  for (let i = 0; i < n; i++) {
    if ((mask >>> i) & 1) denom += crowdingWeights[i];
  }
  const w = new Array(n).fill(0);
  for (let i = 0; i < n; i++) {
    if ((mask >>> i) & 1) w[i] = relevance[i] / denom;
  }
  return { weights: w, denom };
}

/**
 * Full Decomposed Utility Functional U_M(x) for a library configuration mask in [0, 2^N).
 *
 * Model:
 *   U_M(x) = u0
 *          + routingScale(x) * ( sum_i h_i x_i + sum_{i<j} J_{ij} x_i x_j + sum_{i<j<k} J_{ijk} x_i x_j x_k )
 *          - Psi_M( sum_i ell_i x_i - B_ctx )
 *          - lambdaCost * sum_i ell_i x_i
 *
 * where routingScale(x) = 1 / (1 + gammaCrowd * max(0, sum_i c_i x_i - cBudget))
 * captures retrieval dilution / routing competition as the library grows.
 */
export function evaluateDecomposedLandscape(spec, mask) {
  const {
    n,
    u0 = 0,
    h,
    pairs = [],      // [{ i, j, w }]
    triples = [],    // [{ i, j, k, w }]
    lengths,
    ctxBudget,
    alphaCtx = 1.0,
    crowdWeights,
    crowdBudget = 0,
    gammaCrowd = 0.0,
    lambdaCost = 0.0,
  } = spec;

  assert(Number.isInteger(n) && n >= 1 && n <= 20, 'n in [1, 20]');
  assert(Number.isInteger(mask) && mask >= 0 && mask < (1 << n), 'mask out of range');

  let linear = 0;
  let load = 0;
  let crowd = 0;
  for (let i = 0; i < n; i++) {
    if ((mask >>> i) & 1) {
      linear += h[i];
      load += lengths ? lengths[i] : 1;
      crowd += crowdWeights ? crowdWeights[i] : 1;
    }
  }

  let pairSum = 0;
  for (const { i, j, w } of pairs) {
    if (((mask >>> i) & 1) && ((mask >>> j) & 1)) pairSum += w;
  }

  let tripleSum = 0;
  for (const { i, j, k, w } of triples) {
    if (((mask >>> i) & 1) && ((mask >>> j) & 1) && ((mask >>> k) & 1)) tripleSum += w;
  }

  const structural = linear + pairSum + tripleSum;
  const routingScale = gammaCrowd > 0
    ? 1 / (1 + gammaCrowd * Math.max(0, crowd - crowdBudget))
    : 1.0;
  const satPenalty = contextSaturationPenalty(load, ctxBudget, alphaCtx);
  const costPenalty = lambdaCost * load;

  return u0 + routingScale * structural - satPenalty - costPenalty;
}

// ── Exact Mobius / Polynomial Interaction Spectrum (Sparsity Audit) ──────────

/**
 * Exact Mobius transform on the Boolean cube {0,1}^N:
 * Given f(mask) for all mask in [0, 2^N), recovers the exact unique multilinear
 * polynomial coefficients c(S) such that:
 *   f(x) = sum_{S subseteq [N]} c(S) * prod_{i in S} x_i
 *
 * Runs in O(N * 2^N) time.
 */
export function exactMobiusSpectrum(values, n) {
  const size = 1 << n;
  assert.equal(values.length, size, 'values length must be 2^n');
  const coeff = Float64Array.from(values);
  for (let i = 0; i < n; i++) {
    const bit = 1 << i;
    for (let mask = 0; mask < size; mask++) {
      if (mask & bit) coeff[mask] -= coeff[mask ^ bit];
    }
  }

  // Aggregate L2 energy by interaction order |S|
  const energyByOrder = new Array(n + 1).fill(0);
  let totalNonConstEnergy = 0;
  const terms = [];
  for (let mask = 0; mask < size; mask++) {
    const ord = popcount(mask);
    const c = coeff[mask];
    const e = c * c;
    energyByOrder[ord] += e;
    if (ord >= 1) {
      totalNonConstEnergy += e;
      if (Math.abs(c) > 1e-12) terms.push({ mask, order: ord, coeff: c, energy: e });
    }
  }
  terms.sort((a, b) => b.energy - a.energy);

  const lowOrderEnergy = (energyByOrder[1] || 0) + (energyByOrder[2] || 0);
  const lowOrderFraction = totalNonConstEnergy > 0 ? lowOrderEnergy / totalNonConstEnergy : 1;

  const topKEnergyFraction = (k) => {
    if (totalNonConstEnergy <= 0) return 1;
    let s = 0;
    for (let i = 0; i < Math.min(k, terms.length); i++) s += terms[i].energy;
    return s / totalNonConstEnergy;
  };

  return {
    coeff,
    energyByOrder,
    totalNonConstEnergy,
    lowOrderFraction,
    topKEnergyFraction,
    topTerms: terms.slice(0, 20),
  };
}

// ── Linear Algebra Helper (Gaussian Elimination with Partial Pivoting) ───────

export function solveLinearSystem(A, b, ridge = 1e-8) {
  const m = b.length;
  const M = A.map((row, i) => {
    const r = Float64Array.from(row);
    r[i] += ridge;
    return r;
  });
  const rhs = Float64Array.from(b);

  for (let col = 0; col < m; col++) {
    let pivot = col;
    let maxVal = Math.abs(M[col][col]);
    for (let row = col + 1; row < m; row++) {
      const v = Math.abs(M[row][col]);
      if (v > maxVal) { maxVal = v; pivot = row; }
    }
    assert(maxVal > 1e-14, `Singular matrix at column ${col}`);
    if (pivot !== col) {
      const tmp = M[col]; M[col] = M[pivot]; M[pivot] = tmp;
      const t = rhs[col]; rhs[col] = rhs[pivot]; rhs[pivot] = t;
    }
    const diag = M[col][col];
    for (let row = col + 1; row < m; row++) {
      const factor = M[row][col] / diag;
      if (factor === 0) continue;
      for (let j = col; j < m; j++) M[row][j] -= factor * M[col][j];
      rhs[row] -= factor * rhs[col];
    }
  }

  const x = new Float64Array(m);
  for (let i = m - 1; i >= 0; i--) {
    let s = rhs[i];
    for (let j = i + 1; j < m; j++) s -= M[i][j] * x[j];
    x[i] = s / M[i][i];
  }
  return Array.from(x);
}

// ── Shell-Peeled vs Naive Surrogate Fitters ──────────────────────────────────

/**
 * Fit an additive or pairwise (hypergraph-constrained) model on a subset of masks.
 *
 * @param {object} opts
 * @param {number} opts.n - Number of knowledge units
 * @param {Array<{mask: number, y: number}>} opts.observations - Training subset observations
 * @param {'additive'|'pairwise'} opts.order - Interaction order
 * @param {Array<[number, number]>|null} opts.allowedPairs - Trigger-overlap hypergraph edges (null = all pairs)
 * @param {object|null} opts.shell - Known/estimated shell { lengths, ctxBudget, alphaCtx, crowdWeights, crowdBudget, gammaCrowd, lambdaCost }
 * @param {number} opts.ridge - L2 regularization
 */
export function fitLandscapeSurrogate({
  n,
  observations,
  order = 'pairwise',
  allowedPairs = null,
  shell = null,
  ridge = 1e-6,
}) {
  assert(observations.length > 0, 'non-empty observations required');
  const pairList = order === 'pairwise'
    ? (allowedPairs ?? (() => {
        const ps = [];
        for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) ps.push([i, j]);
        return ps;
      })())
    : [];

  const dim = 1 + n + pairList.length;

  function shellTransform(mask) {
    if (!shell) return { scale: 1.0, offset: 0.0 };
    let load = 0, crowd = 0;
    for (let i = 0; i < n; i++) {
      if ((mask >>> i) & 1) {
        load += shell.lengths ? shell.lengths[i] : 1;
        crowd += shell.crowdWeights ? shell.crowdWeights[i] : 1;
      }
    }
    const scale = (shell.gammaCrowd ?? 0) > 0
      ? 1 / (1 + shell.gammaCrowd * Math.max(0, crowd - (shell.crowdBudget ?? 0)))
      : 1.0;
    const sat = contextSaturationPenalty(load, shell.ctxBudget ?? Infinity, shell.alphaCtx ?? 1.0);
    const cost = (shell.lambdaCost ?? 0) * load;
    return { scale, offset: -sat - cost };
  }

  function features(mask, scale) {
    const phi = new Float64Array(dim);
    phi[0] = 1.0; // u0 is unscaled baseline
    for (let i = 0; i < n; i++) {
      if ((mask >>> i) & 1) phi[1 + i] = scale;
    }
    for (let p = 0; p < pairList.length; p++) {
      const [i, j] = pairList[p];
      if (((mask >>> i) & 1) && ((mask >>> j) & 1)) phi[1 + n + p] = scale;
    }
    return phi;
  }

  // Normal equations: (Phi^T Phi + ridge * I) theta = Phi^T (y - offset)
  const XtX = Array.from({ length: dim }, () => new Float64Array(dim));
  const Xty = new Float64Array(dim);

  for (const { mask, y } of observations) {
    const { scale, offset } = shellTransform(mask);
    const phi = features(mask, scale);
    const target = y - offset;
    for (let a = 0; a < dim; a++) {
      if (phi[a] === 0) continue;
      Xty[a] += phi[a] * target;
      for (let b = a; b < dim; b++) {
        if (phi[b] === 0) continue;
        XtX[a][b] += phi[a] * phi[b];
      }
    }
  }
  for (let a = 0; a < dim; a++) {
    for (let b = 0; b < a; b++) XtX[a][b] = XtX[b][a];
  }

  const theta = solveLinearSystem(XtX, Xty, ridge);

  function predict(mask) {
    const { scale, offset } = shellTransform(mask);
    const phi = features(mask, scale);
    let pred = offset;
    for (let a = 0; a < dim; a++) pred += phi[a] * theta[a];
    return pred;
  }

  return {
    u0: theta[0],
    h: theta.slice(1, 1 + n),
    pairs: pairList.map(([i, j], idx) => ({ i, j, w: theta[1 + n + idx] })),
    theta,
    predict,
  };
}

/**
 * Jointly estimate unknown shell hyperparameters (ctxBudget, alphaCtx, gammaCrowd, crowdBudget)
 * via profile-least-squares on training observations ONLY (no oracle shell parameters!).
 * Uses a deterministic grid over shell candidates and selects the one minimizing held-out
 * cross-validation / training residual on the observed training masks.
 */
export function estimateShellAndFit({
  n,
  observations,
  lengths,
  crowdWeights,
  order = 'pairwise',
  allowedPairs = null,
  ridge = 1e-3,
  ctxBudgetGrid = [2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0, 6.5],
  alphaCtxGrid = [0.0, 0.1, 0.18, 0.25, 0.5, 1.0],
  gammaCrowdGrid = [0.0, 0.06, 0.12, 0.20],
  crowdBudget = 3.0,
  lambdaCost = 0.0,
}) {
  assert(observations.length >= 4, 'need at least 4 observations for shell estimation');
  // Deterministic 5-fold CV over observations to avoid overfitting shell parameters
  const K = Math.min(5, observations.length);
  let bestCvMse = Infinity;
  let bestShell = null;

  for (const ctxBudget of ctxBudgetGrid) {
    for (const alphaCtx of alphaCtxGrid) {
      if (alphaCtx === 0 && ctxBudget !== ctxBudgetGrid[0]) continue; // avoid duplicate zero-penalty grids
      for (const gammaCrowd of gammaCrowdGrid) {
        const shell = { lengths, ctxBudget, alphaCtx, crowdWeights, crowdBudget, gammaCrowd, lambdaCost };
        let sqErr = 0;
        for (let fold = 0; fold < K; fold++) {
          const tr = [], va = [];
          for (let idx = 0; idx < observations.length; idx++) {
            if (idx % K === fold) va.push(observations[idx]);
            else tr.push(observations[idx]);
          }
          const m = fitLandscapeSurrogate({ n, observations: tr, order, allowedPairs, shell, ridge });
          for (const pt of va) {
            const e = m.predict(pt.mask) - pt.y;
            sqErr += e * e;
          }
        }
        const cvMse = sqErr / observations.length;
        if (cvMse < bestCvMse) {
          bestCvMse = cvMse;
          bestShell = shell;
        }
      }
    }
  }

  const finalModel = fitLandscapeSurrogate({ n, observations, order, allowedPairs, shell: bestShell, ridge });
  return { ...finalModel, estimatedShell: bestShell, cvRmse: Math.sqrt(bestCvMse) };
}

// ── Exact-Cardinality Forgetting-Generalization Curve G(k) & MEV_i ───────────

/**
 * Compute the exact-cardinality forgetting response curve:
 *   G(k) = max_{||x||_0 = k} U(x) - U(1)   for k = 0, 1, ..., N.
 * Also computes Marginal Exclusion Value MEV_i(1) = U(1_{-i}) - U(1).
 *
 * @param {Float64Array|number[]} allValues - Utility values for all 2^N masks
 * @param {number} n - Number of units
 */
export function computeForgettingCurve(allValues, n) {
  const size = 1 << n;
  assert.equal(allValues.length, size);
  const fullMask = size - 1;
  const uFull = allValues[fullMask];

  const bestByK = Array.from({ length: n + 1 }, (_, k) => ({
    k,
    forgettingRatio: (n - k) / n,
    bestMask: -1,
    bestUtility: -Infinity,
    gainOverFull: -Infinity,
  }));

  for (let mask = 0; mask < size; mask++) {
    const k = popcount(mask);
    const u = allValues[mask];
    if (u > bestByK[k].bestUtility) {
      bestByK[k].bestUtility = u;
      bestByK[k].bestMask = mask;
      bestByK[k].gainOverFull = u - uFull;
    }
  }

  // Global optimal retention size k* (tie-break: smaller k, i.e., more parsimonious library)
  let kStar = 0;
  for (let k = 1; k <= n; k++) {
    if (bestByK[k].bestUtility > bestByK[kStar].bestUtility + 1e-12) {
      kStar = k;
    }
  }

  // Marginal Exclusion Values at full library x = 1
  const mevFull = [];
  for (let i = 0; i < n; i++) {
    mevFull.push(allValues[fullMask ^ (1 << i)] - uFull);
  }

  // Beneficial forgetting discrete condition: G(N-1) > 0 <=> max_i MEV_i(1) > 0
  const beneficialForgettingAtFull = bestByK[n - 1].gainOverFull > 1e-12;

  return {
    uFull,
    bestByK,
    kStar,
    fStar: (n - kStar) / n,
    maxUtility: bestByK[kStar].bestUtility,
    maxGainOverFull: bestByK[kStar].gainOverFull,
    mevFull,
    beneficialForgettingAtFull,
  };
}

// ── Evaluation Metrics (Unseen Subset MAE, Sign Acc, Spearman Rank) ──────────

export function spearmanRankCorrelation(a, b) {
  assert.equal(a.length, b.length);
  const n = a.length;
  if (n < 2) return 1;
  const rank = (arr) => {
    const indexed = arr.map((v, i) => ({ v, i })).sort((x, y) => x.v - y.v);
    const r = new Array(n);
    for (let i = 0; i < n; ) {
      let j = i;
      while (j + 1 < n && indexed[j + 1].v === indexed[i].v) j++;
      const avgRank = (i + j) / 2;
      for (let t = i; t <= j; t++) r[indexed[t].i] = avgRank;
      i = j + 1;
    }
    return r;
  };
  const ra = rank(a), rb = rank(b);
  const ma = ra.reduce((s, v) => s + v, 0) / n;
  const mb = rb.reduce((s, v) => s + v, 0) / n;
  let num = 0, da = 0, db = 0;
  for (let i = 0; i < n; i++) {
    const xa = ra[i] - ma, xb = rb[i] - mb;
    num += xa * xb; da += xa * xa; db += xb * xb;
  }
  return (da > 0 && db > 0) ? num / Math.sqrt(da * db) : 0;
}

export function evaluatePredictions(truth, pred) {
  assert.equal(truth.length, pred.length);
  let absSum = 0, sqSum = 0, signCorrect = 0, signTotal = 0;
  for (let i = 0; i < truth.length; i++) {
    const err = pred[i] - truth[i];
    absSum += Math.abs(err);
    sqSum += err * err;
    if (Math.abs(truth[i]) > 1e-12) {
      signTotal++;
      if ((truth[i] > 0 && pred[i] > 0) || (truth[i] < 0 && pred[i] < 0)) signCorrect++;
    }
  }
  return {
    n: truth.length,
    mae: absSum / truth.length,
    rmse: Math.sqrt(sqSum / truth.length),
    signAccuracy: signTotal > 0 ? signCorrect / signTotal : 1,
    spearman: spearmanRankCorrelation(truth, pred),
  };
}
