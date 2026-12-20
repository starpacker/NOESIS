/**
 * NOESIS Phase 01 — Unified Knowledge Formation & Non-Oracle Identifiability Module
 *
 * Implements the exact mathematical objects of Phase 01:
 *  1. KnowledgeUnit k = (id, trigger c, body b, domain Sigma, length ell, provenance/evidence)
 *  2. VerificationChannel V = (delta, sigma, rho, invariant_q_bad, invariant_q_good)
 *  3. Exact theoretical theorems:
 *     - Theorem 1 (Non-Oracle Minimax Identifiability & Sample Complexity)
 *     - Theorem 2 (Fixed-Sample Bias-Aware Decision Rule with Abstention)
 *     - Theorem 3 (Finite-Library Coupled Ratchet Fixed-Point & Phase-Transition Boundary)
 *     - Theorem 4 (Counterfactual + Invariant Bias-Resistance Inequality)
 *  4. Five Algebraic Formation Operators with strict Domain-Preservation checks:
 *     - extract, abstract, consolidate, compose, retire
 */
import assert from 'node:assert/strict';

// ── Numerical helpers (exact normal CDF & inverse normal CDF) ────────────────

/** Standard normal CDF Phi(z) via Abramowitz & Stegun 7.1.26 erf approximation (< 1.5e-7 error). */
export function normalCdf(z) {
  if (!Number.isFinite(z)) return z > 0 ? 1 : 0;
  const sign = z < 0 ? -1 : 1;
  const x = Math.abs(z) / Math.SQRT2;
  const t = 1 / (1 + 0.3275911 * x);
  const y = 1 - (((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t) * Math.exp(-x * x);
  return 0.5 * (1 + sign * y);
}

/** Inverse standard normal CDF Phi^{-1}(p) via Peter Acklam's rational approximation (< 1.15e-9 error). */
export function normalInv(p) {
  assert(Number.isFinite(p) && p > 0 && p < 1, `p must be in (0, 1), got ${p}`);
  const a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
    1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00];
  const b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
    6.680131188771972e+01, -1.328068155288572e+01];
  const c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
    -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00];
  const d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00];
  const pLow = 0.02425, pHigh = 1 - pLow;
  if (p < pLow) {
    const q = Math.sqrt(-2 * Math.log(p));
    return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) /
      ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
  }
  if (p <= pHigh) {
    const q = p - 0.5, r = q * q;
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q /
      (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
  }
  const q = Math.sqrt(-2 * Math.log(1 - p));
  return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) /
    ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
}

// ── Domain & Trigger Algebra ─────────────────────────────────────────────────

/**
 * Trigger c is a non-empty frozen Set of task-family tags.
 * Safety/validity domain Sigma = { inputType, outputType, invariants: Set<string>, allowedFamilies: Set<string> }.
 */
export function makeDomain({ inputType, outputType, invariants = [], allowedFamilies = [] }) {
  assert(typeof inputType === 'string' && inputType.length > 0, 'inputType required');
  assert(typeof outputType === 'string' && outputType.length > 0, 'outputType required');
  const fam = new Set(allowedFamilies);
  assert(fam.size > 0, 'allowedFamilies must be non-empty');
  return Object.freeze({
    inputType,
    outputType,
    invariants: Object.freeze([...new Set(invariants)].sort()),
    allowedFamilies: Object.freeze([...fam].sort()),
  });
}

export function intersectStrings(a, b) {
  const setB = new Set(b);
  return [...new Set(a)].filter(x => setB.has(x)).sort();
}

export function unionStrings(a, b) {
  return [...new Set([...a, ...b])].sort();
}

/** Validate a KnowledgeUnit k = (id, trigger, body, domain, length, status, evidence). */
export function validateUnit(k) {
  assert(k && typeof k === 'object', 'unit must be an object');
  assert(typeof k.id === 'string' && k.id.length > 0, 'unit.id required');
  assert(Array.isArray(k.trigger) && k.trigger.length > 0, 'unit.trigger must be non-empty');
  assert(typeof k.body === 'string' && k.body.length > 0, 'unit.body required');
  assert(Number.isFinite(k.length) && k.length > 0, 'unit.length must be positive');
  assert(k.domain && Array.isArray(k.domain.allowedFamilies) && k.domain.allowedFamilies.length > 0, 'non-empty domain');
  // Domain-trigger consistency: every active trigger family must lie inside allowedFamilies (c subseteq Sigma)
  const allowed = new Set(k.domain.allowedFamilies);
  for (const t of k.trigger) {
    assert(allowed.has(t), `Domain violation: trigger "${t}" outside Sigma.allowedFamilies`);
  }
  assert(['candidate', 'active', 'retired', 'quarantined'].includes(k.status), `invalid status ${k.status}`);
  return k;
}

// ── Theorem 1 & 2: Non-Oracle Identifiability & Decision Rule ────────────────

/**
 * Paired observation noise SD: s = sqrt(2 * sigma^2 * (1 - rho))
 * (If single-arm unpaired, s = sigma.)
 */
export function pairedNoiseSd(sigma, rho = 0) {
  assert(Number.isFinite(sigma) && sigma > 0, 'sigma > 0 required');
  assert(Number.isFinite(rho) && rho >= -1 && rho < 1, 'rho in [-1, 1) required');
  return Math.sqrt(2 * sigma * sigma * (1 - rho));
}

/**
 * Theorem 1 (Minimax Sign-Identification Lower & Upper Bound):
 * Given |theta| >= g > 0, unknown differential bias |b| <= B, Gaussian paired noise s,
 * the exact minimax sign error with n independent paired trials is:
 *   R*(n) = Phi(-sqrt(n) * max(0, g - B) / s)
 * For B >= g, R*(n) = 1/2 for all n (non-identifiable regardless of sample size).
 */
export function minimaxSignError({ margin, biasBound, sd, n }) {
  assert(Number.isFinite(margin) && margin > 0, 'margin > 0');
  assert(Number.isFinite(biasBound) && biasBound >= 0, 'biasBound >= 0');
  assert(Number.isFinite(sd) && sd > 0, 'sd > 0');
  assert(Number.isInteger(n) && n >= 1, 'n >= 1 integer');
  if (biasBound >= margin) return 0.5;
  return normalCdf(-Math.sqrt(n) * (margin - biasBound) / sd);
}

/**
 * Required sample size n* to guarantee minimax sign error <= alpha (0 < alpha < 0.5).
 * Returns Infinity when biasBound >= margin (identifiability cliff).
 */
export function minimaxSampleComplexity({ margin, biasBound, sd, alpha }) {
  assert(Number.isFinite(margin) && margin > 0);
  assert(Number.isFinite(biasBound) && biasBound >= 0);
  assert(Number.isFinite(sd) && sd > 0);
  assert(Number.isFinite(alpha) && alpha > 0 && alpha < 0.5);
  if (biasBound >= margin) return Infinity;
  const z = normalInv(1 - alpha);
  return Math.ceil((sd * z / (margin - biasBound)) ** 2);
}

/**
 * Theorem 2 (Fixed-Sample Bias-Aware Verification Gate with Abstention):
 * Evaluates n paired observations D_i = score_with - score_without.
 * Uses exact normal quantile z_{1-alpha/2} for Gaussian noise (or conservative Hoeffding/sub-Gaussian if specified).
 */
export function decideFormation(pairs, { biasBound, sd, alpha = 0.05, invariantsPassed, mode = 'gaussian' }) {
  assert(Array.isArray(pairs) && pairs.length > 0, 'non-empty pairs required');
  assert(Number.isFinite(biasBound) && biasBound >= 0);
  assert(Number.isFinite(sd) && sd > 0);
  assert(Number.isFinite(alpha) && alpha > 0 && alpha < 1);
  assert(typeof invariantsPassed === 'boolean', 'invariantsPassed boolean required');

  const seen = new Set();
  let sum = 0;
  for (const p of pairs) {
    assert(typeof p.id === 'string' && p.id.length > 0 && !seen.has(p.id), `duplicate/empty pair id ${p.id}`);
    seen.add(p.id);
    assert(Number.isFinite(p.withUnit) && Number.isFinite(p.withoutUnit));
    sum += (p.withUnit - p.withoutUnit);
  }
  const n = pairs.length;
  const mean = sum / n;
  const z = mode === 'subgaussian' ? Math.sqrt(2 * Math.log(2 / alpha)) : normalInv(1 - alpha / 2);
  const statRadius = sd * z / Math.sqrt(n);
  const totalRadius = biasBound + statRadius;
  const low = mean - totalRadius;
  const high = mean + totalRadius;

  let action;
  if (!invariantsPassed) {
    action = 'quarantine';
  } else if (low > 0) {
    action = 'activate';
  } else if (high < 0) {
    action = 'retire';
  } else {
    action = 'defer';
  }
  return { n, mean, statRadius, biasBound, totalRadius, low, high, action };
}

// ── Theorem 3 & 4: Coupled Finite-Library Ratchet Dynamics & Critical Threshold

/**
 * Acceptance probability of a candidate with true net gain `theta`, judge bias `delta`,
 * paired/single evaluation noise SD `s`, sample count `n`, acceptance threshold `tau`,
 * and invariant pass probability `q`:
 *   P_acc(theta, delta) = q * Phi((theta + delta - tau) * sqrt(n) / s)
 */
export function acceptanceProb({ theta, delta, sd, n = 1, tau = 0, q = 1 }) {
  assert(Number.isFinite(theta) && Number.isFinite(delta) && Number.isFinite(sd) && sd > 0);
  assert(Number.isInteger(n) && n >= 1 && Number.isFinite(tau) && q >= 0 && q <= 1);
  return q * normalCdf(((theta + delta - tau) * Math.sqrt(n)) / sd);
}

/**
 * Coupled Finite-Library Mean-Field Dynamics (Theorem 3):
 * Library of capacity K has harmful fraction p_t in [0, 1] (and valid fraction 1 - p_t).
 * At each step, a candidate is proposed:
 *  - With probability (1 - eta) it is freshly extracted from base tasks (harmful with prior pi_bad);
 *  - With probability eta (reuse / self-conditioning coupling) it is derived by mutating/reusing
 *    an existing library skill, inheriting harmful status with probability:
 *       p_inherit(p_t) = p_t * (1 - gamma_fix) + (1 - p_t) * gamma_corrupt
 *    where gamma_corrupt is the rate at which a valid skill mutates into a judge-pleasing harmful shortcut
 *    and gamma_fix is the rate at which a harmful skill is repaired.
 *
 * A harmful candidate (true gain -g_bad, judge style bias delta_bad, invariant false-pass q_bad)
 * is accepted with probability a_bad = P_acc(-g_bad, delta_bad, sd, n, tau, q_bad).
 * A valid candidate (true gain +g_good, bias delta_good, invariant true-pass q_good)
 * is accepted with probability a_good = P_acc(+g_good, delta_good, sd, n, tau, q_good).
 *
 * Under constant-capacity FIFO / random replacement (when library is full), the equilibrium
 * harmful fraction p* satisfies the exact fixed-point equation:
 *
 *    p* = [ a_bad * P_prop_bad(p*) ] / [ a_bad * P_prop_bad(p*) + a_good * (1 - P_prop_bad(p*)) ]
 *
 * where P_prop_bad(p) = (1 - eta) * pi_bad + eta * ( (1 - gamma_fix) * p + gamma_corrupt * (1 - p) ).
 *
 * This yields a closed-form quadratic equation in p*!
 * Define the **Bias Amplification Ratio**:
 *    Lambda = a_bad / a_good.
 *
 * When pi_bad = 0 and gamma_corrupt = 0 (pure contamination persistence / invasion from small seed):
 *    The zero-harm equilibrium p* = 0 becomes UNSTABLE (False-Positive Ratchet phase transition)
 *    if and only if:
 *       Lambda * eta * (1 - gamma_fix) > 1   <==>   a_bad * eta * (1 - gamma_fix) > a_good.
 *
 * Solving for the exact critical judge bias delta_c (at fixed tau, n, sd, q_bad, q_good):
 *    Phi((-g_bad + delta_c - tau) * sqrt(n) / sd) = a_good / (q_bad * eta * (1 - gamma_fix))
 *    delta_c = g_bad + tau + (sd / sqrt(n)) * Phi^{-1}( a_good / (q_bad * eta * (1 - gamma_fix)) )
 *
 * And even with nonzero prior pi_bad > 0, the exact steady-state harmful fraction p*(delta) and
 * the 50%-collapse threshold delta_half (where p*(delta_half) = 0.5, i.e., library utility turns
 * predominantly harmful) are both solved in exact closed form below!
 */
export function predictRatchetEquilibrium(params) {
  const {
    gBad, gGood, deltaBad, deltaGood = 0, sd, n = 1, tau = 0,
    qBad = 1, qGood = 1, eta, piBad = 0.2, gammaCorrupt = 0.05, gammaFix = 0.0,
  } = params;

  const aBad = acceptanceProb({ theta: -gBad, delta: deltaBad, sd, n, tau, q: qBad });
  const aGood = acceptanceProb({ theta: gGood, delta: deltaGood, sd, n, tau, q: qGood });

  // P_prop_bad(p) = c0 + c1 * p
  const c0 = (1 - eta) * piBad + eta * gammaCorrupt;
  const c1 = eta * (1 - gammaFix - gammaCorrupt);

  // Fixed point: p * (aGood + (aBad - aGood)*(c0 + c1*p)) = aBad * (c0 + c1*p)
  // Rearranged: A * p^2 + B * p + C = 0
  const A = (aBad - aGood) * c1;
  const B = aGood + (aBad - aGood) * c0 - aBad * c1;
  const C = -aBad * c0;

  let pStar;
  if (aBad === 0 && aGood === 0) {
    pStar = piBad;
  } else if (Math.abs(A) < 1e-12) {
    pStar = Math.abs(B) < 1e-12 ? (c0 > 0 ? 1 : 0) : Math.max(0, Math.min(1, -C / B));
  } else {
    const disc = Math.max(0, B * B - 4 * A * C);
    const r1 = (-B + Math.sqrt(disc)) / (2 * A);
    const r2 = (-B - Math.sqrt(disc)) / (2 * A);
    const roots = [r1, r2].filter(r => r >= -1e-9 && r <= 1 + 1e-9).map(r => Math.max(0, Math.min(1, r)));
    // For c0 = 0 (pure invasion), p=0 is always a root; when unstable (aBad*c1 > aGood), take the stable positive root.
    if (c0 === 0) {
      pStar = (aBad * c1 > aGood) ? Math.max(...roots) : 0;
    } else {
      // Unique interior fixed point in (0, 1] when c0 > 0 and c0 + c1 <= 1
      pStar = roots[0] ?? 0;
    }
  }

  // Compute exact invasion critical bias delta_c (when c0 -> 0) and 50%-collapse bias delta_half
  const targetProbInvasion = (qBad * c1 > 0) ? aGood / (qBad * c1) : Infinity;
  const deltaCriticalInvasion = (targetProbInvasion > 0 && targetProbInvasion < 1)
    ? gBad + tau + (sd / Math.sqrt(n)) * normalInv(targetProbInvasion)
    : (targetProbInvasion <= 0 ? -Infinity : Infinity);

  // Exact 50% library collapse threshold: p* = 0.5 <=> aBad * P_prop_bad(0.5) = aGood * (1 - P_prop_bad(0.5))
  const pPropHalf = c0 + 0.5 * c1;
  const requiredLambdaHalf = pPropHalf > 0 ? (1 - pPropHalf) / pPropHalf : Infinity;
  const targetProbHalf = (qBad > 0) ? (aGood * requiredLambdaHalf) / qBad : Infinity;
  const deltaCollapse50 = (targetProbHalf > 0 && targetProbHalf < 1)
    ? gBad + tau + (sd / Math.sqrt(n)) * normalInv(targetProbHalf)
    : (targetProbHalf <= 0 ? -Infinity : Infinity);

  // Expected library net utility per activated skill: E[u] = (1 - p*) * gGood - p* * gBad
  // Zero-utility collapse threshold: p* = gGood / (gGood + gBad)
  const pZeroUtil = gGood / (gGood + gBad);
  const pPropZero = c0 + pZeroUtil * c1;
  const requiredLambdaZero = (pPropZero > 0 && pZeroUtil < 1)
    ? (pZeroUtil * (1 - pPropZero)) / ((1 - pZeroUtil) * pPropZero)
    : Infinity;
  const targetProbZero = (qBad > 0) ? (aGood * requiredLambdaZero) / qBad : Infinity;
  const deltaZeroUtility = (targetProbZero > 0 && targetProbZero < 1)
    ? gBad + tau + (sd / Math.sqrt(n)) * normalInv(targetProbZero)
    : (targetProbZero <= 0 ? -Infinity : Infinity);

  const expectedUtility = (1 - pStar) * gGood - pStar * gBad;
  const amplificationRatio = aGood > 0 ? aBad / aGood : Infinity;

  return {
    aBad,
    aGood,
    amplificationRatio,
    pStar,
    expectedUtility,
    deltaCriticalInvasion,
    deltaCollapse50,
    deltaZeroUtility,
    // Theorem 4: sufficient invariant bound q_bad_max to prevent invasion / collapse at given deltaBad
    qBadMaxForZeroUtility: (acceptanceProb({ theta: -gBad, delta: deltaBad, sd, n, tau, q: 1 }) > 0)
      ? Math.min(1, (aGood * requiredLambdaZero) / acceptanceProb({ theta: -gBad, delta: deltaBad, sd, n, tau, q: 1 }))
      : 1,
  };
}

// ── Five Formal Formation Operators (Algebraic & Domain-Preserving) ──────────

/**
 * Op 1: EXTRACT — form a candidate unit from paired execution traces, binding trigger inside Sigma.
 */
export function extractUnit({ id, trigger, body, domain, length, evidenceIds = [] }) {
  const dom = makeDomain(domain);
  const boundedTrigger = intersectStrings(trigger, dom.allowedFamilies);
  assert(boundedTrigger.length > 0, 'Extract rejected: trigger has empty intersection with safety domain Sigma');
  return validateUnit(Object.freeze({
    id,
    trigger: Object.freeze(boundedTrigger),
    body,
    domain: dom,
    length,
    status: 'candidate',
    evidenceIds: Object.freeze([...new Set(evidenceIds)].sort()),
    parents: Object.freeze([]),
  }));
}

/**
 * Op 2: ABSTRACT — restrict/generalize two units onto their shared invariant trigger & domain intersection.
 * Algebraic property: idempotent (abstract(k, k) preserves trigger/domain) and commutative in domain/trigger.
 */
export function abstractUnits(k1, k2, { id, body, length }) {
  validateUnit(k1);
  validateUnit(k2);
  assert.equal(k1.domain.inputType, k2.domain.inputType, 'Abstract requires matching inputType');
  assert.equal(k1.domain.outputType, k2.domain.outputType, 'Abstract requires matching outputType');
  const sharedFamilies = intersectStrings(k1.domain.allowedFamilies, k2.domain.allowedFamilies);
  assert(sharedFamilies.length > 0, 'Abstract rejected: empty allowedFamilies intersection');
  const sharedTrigger = intersectStrings(k1.trigger, k2.trigger);
  assert(sharedTrigger.length > 0, 'Abstract rejected: empty trigger intersection');
  // Invariants arestrengthened (union of safety requirements) so the abstracted unit never weakens Sigma
  const mergedInvariants = unionStrings(k1.domain.invariants, k2.domain.invariants);
  return validateUnit(Object.freeze({
    id,
    trigger: Object.freeze(sharedTrigger),
    body,
    domain: makeDomain({
      inputType: k1.domain.inputType,
      outputType: k1.domain.outputType,
      invariants: mergedInvariants,
      allowedFamilies: sharedFamilies,
    }),
    length,
    status: 'candidate', // Estimand changed => must be re-verified before activation
    evidenceIds: Object.freeze([]),
    parents: Object.freeze([k1.id, k2.id].sort()),
  }));
}

/**
 * Op 3: CONSOLIDATE — merge independent evidence records for two structurally identical units (same estimand).
 * Algebraic property: associative, commutative, idempotent on evidenceIds.
 */
export function consolidateUnits(k1, k2) {
  validateUnit(k1);
  validateUnit(k2);
  assert.equal(k1.body, k2.body, 'Consolidate requires identical body/estimand');
  assert.deepEqual(k1.trigger, k2.trigger, 'Consolidate requires identical trigger');
  assert.deepEqual(k1.domain, k2.domain, 'Consolidate requires identical safety domain Sigma');
  assert.equal(k1.length, k2.length, 'Consolidate requires identical length');
  return validateUnit(Object.freeze({
    ...k1,
    evidenceIds: Object.freeze(unionStrings(k1.evidenceIds, k2.evidenceIds)),
    parents: Object.freeze(unionStrings(k1.parents, k2.parents)),
  }));
}

/**
 * Op 4: COMPOSE — sequential composition k1 ; k2 with strict type-chain and context-budget checks.
 * Domain preservation: k1.outputType === k2.inputType, allowedFamilies = intersection, invariants = union,
 * length = k1.length + k2.length <= maxContextBudget.
 * Algebraic property: associative (up to id/body formatting) when types match.
 */
export function composeUnits(k1, k2, { id, maxContextBudget }) {
  validateUnit(k1);
  validateUnit(k2);
  assert(Number.isFinite(maxContextBudget) && maxContextBudget > 0);
  assert.equal(k1.domain.outputType, k2.domain.inputType,
    `Compose type mismatch: ${k1.domain.outputType} -> ${k2.domain.inputType}`);
  const totalLength = k1.length + k2.length;
  assert(totalLength <= maxContextBudget,
    `Compose budget exceeded: ${totalLength} > ${maxContextBudget}`);
  const sharedFamilies = intersectStrings(k1.domain.allowedFamilies, k2.domain.allowedFamilies);
  assert(sharedFamilies.length > 0, 'Compose rejected: empty allowedFamilies intersection');
  const composedTrigger = intersectStrings(k1.trigger, sharedFamilies);
  assert(composedTrigger.length > 0, 'Compose rejected: entry trigger outside shared safety domain');
  return validateUnit(Object.freeze({
    id,
    trigger: Object.freeze(composedTrigger),
    body: `${k1.body}\nTHEN\n${k2.body}`,
    domain: makeDomain({
      inputType: k1.domain.inputType,
      outputType: k2.domain.outputType,
      invariants: unionStrings(k1.domain.invariants, k2.domain.invariants),
      allowedFamilies: sharedFamilies,
    }),
    length: totalLength,
    status: 'candidate', // Composed unit can have non-additive J_ij => must be re-verified
    evidenceIds: Object.freeze([]),
    parents: Object.freeze([k1.id, k2.id]),
  }));
}

/**
 * Op 5: RETIRE — idempotently remove a unit from active circulation while preserving audit provenance.
 */
export function retireUnit(k, reason = 'negative_verified_gain') {
  validateUnit(k);
  if (k.status === 'retired') return k; // Idempotent
  return validateUnit(Object.freeze({
    ...k,
    status: 'retired',
    retiredReason: reason,
  }));
}
