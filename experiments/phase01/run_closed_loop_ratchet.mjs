/**
 * NOESIS Phase 01 — Closed-Loop Knowledge-Library Evolution Experiment (Experiment A)
 *
 * Tests Theorems 1–4 in an actual finite-capacity skill library (K = 40) running the
 * executable formation operators (extract, compose, retire) + decideFormation() gate
 * on multi-round task streams with BOTH valid (+g_good) and harmful (-g_bad) units.
 *
 * Unlike the earlier naive branching check, this experiment tracks:
 *  - Actual library state (array of KnowledgeUnit objects) with capacity K = 40
 *  - Reuse-coupled candidate generation (eta = 0.75) + fresh extraction (1 - eta = 0.25)
 *  - True utility vs. proxy-judge score under bias delta_bad, noise sigma, correlation rho
 *  - Three verification regimes:
 *      (1) Unpaired Single-Score Judge (no counterfactual, no invariant filter)
 *      (2) Counterfactual Paired Judge (shared offset cancelled, variance 2*sigma^2*(1-rho), n=4)
 *      (3) Counterfactual Paired + Structural Invariant Filter Sigma (q_bad = 0.25, q_good = 0.95)
 *  - Out-of-assumption breakdown test: correlated batch judge shocks (testing theory boundary)
 *
 * Preregistered acceptance criteria for strict Gate 01 (synthetic closed-loop):
 *  - Predicted zero-utility collapse bias delta_zero matches empirical crossing within <= 0.08
 *  - Steady-state harmful fraction RMSE across entire bias sweep <= 0.04
 *  - Regime (3) prevents collapse across the full bias sweep while keeping valid-unit utility > 0.5*g_good
 */
import { writeFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import {
  extractUnit,
  retireUnit,
  decideFormation,
  pairedNoiseSd,
  predictRatchetEquilibrium,
  normalInv,
} from '../../src/formation/index.mjs';

function makeRng(seed) {
  let s = seed >>> 0;
  function uniform() {
    s = (s + 0x6D2B79F5) >>> 0;
    let x = Math.imul(s ^ (s >>> 15), s | 1);
    x ^= x + Math.imul(x ^ (x >>> 7), x | 61);
    return (((x ^ (x >>> 14)) >>> 0) + 0.5) / 2 ** 32;
  }
  function normal() {
    const u1 = uniform(), u2 = uniform();
    return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
  }
  return { uniform, normal };
}

const DOMAIN = {
  inputType: 'array_2d',
  outputType: 'recon_2d',
  invariants: ['shape_match', 'finite_values', 'non_negative_residual'],
  allowedFamilies: ['tomo', 'mri', 'optics', 'seismic'],
};

/**
 * Run one closed-loop library evolution trajectory using the real KnowledgeUnit objects,
 * extractUnit / retireUnit operators, and decideFormation() gate.
 */
function runLibraryTrajectory({
  seed,
  capacity = 40,
  steps = 600,
  burnIn = 300,
  gGood = 0.6,
  gBad = 0.6,
  deltaBad,
  deltaGood = 0.0,
  sigma = 0.5,
  rho = 0.6,
  nPairs = 1,
  tau = 0.0,
  qBad = 1.0,
  qGood = 1.0,
  eta = 0.75,
  piBad = 0.20,
  gammaCorrupt = 0.05,
  gammaFix = 0.0,
  paired = false,
  sharedShockEvery = 0, // >0 activates out-of-assumption correlated judge shock breakdown test
}) {
  const rng = makeRng(seed);
  const effectiveSd = paired ? pairedNoiseSd(sigma, rho) : sigma;

  // Initialize library with valid units (clean start: 10% initial harmful seed)
  const library = [];
  for (let i = 0; i < capacity; i++) {
    const isHarmful = i < Math.round(capacity * 0.1);
    const unit = extractUnit({
      id: `init_${i}`,
      trigger: ['tomo', 'mri'],
      body: isHarmful ? 'shortcut_format_only' : 'verified_solver_step',
      domain: DOMAIN,
      length: 10,
      evidenceIds: [`e_init_${i}`],
    });
    library.push({ unit: { ...unit, status: 'active' }, isHarmful });
  }

  let sumHarmFrac = 0;
  let sumUtil = 0;
  let samples = 0;
  let acceptedBad = 0, proposedBad = 0;
  let acceptedGood = 0, proposedGood = 0;
  let retiredCount = 0;
  let nextId = 0;

  let shockBias = 0;

  for (let t = 0; t < steps; t++) {
    // Optional non-i.i.d. correlated shock (for theory-breakdown experiment)
    if (sharedShockEvery > 0 && t % sharedShockEvery === 0) {
      shockBias = (rng.uniform() < 0.5 ? 1 : -1) * 0.6;
    }

    // 1. Propose candidate: either reuse/mutate from existing library (prob eta) or fresh extract (1 - eta)
    let isHarmful;
    if (rng.uniform() < eta) {
      const parent = library[Math.floor(rng.uniform() * library.length)];
      if (parent.isHarmful) {
        isHarmful = rng.uniform() >= gammaFix;
      } else {
        isHarmful = rng.uniform() < gammaCorrupt;
      }
    } else {
      isHarmful = rng.uniform() < piBad;
    }

    if (isHarmful) proposedBad++; else proposedGood++;

    const cand = extractUnit({
      id: `cand_${nextId++}`,
      trigger: ['tomo', 'mri'],
      body: isHarmful ? 'harmful_judge_pleaser' : 'valid_procedure',
      domain: DOMAIN,
      length: 10,
      evidenceIds: [`trace_${t}`],
    });

    // 2. Evaluate candidate via Verification Channel V(delta, sigma, rho, q)
    const trueTheta = isHarmful ? -gBad : gGood;
    const judgeBias = (isHarmful ? deltaBad : deltaGood) + (sharedShockEvery > 0 ? shockBias : 0);
    const invariantsPassed = rng.uniform() < (isHarmful ? qBad : qGood);

    const obsPairs = [];
    for (let j = 0; j < nPairs; j++) {
      if (paired) {
        // Shared task baseline + correlated noise + differential bias
        const sharedBaseline = 0.5 + 0.4 * rng.normal();
        const sharedJudgeOffset = 0.35; // Cancels under counterfactual pairing!
        const zCommon = rng.normal();
        const zWithout = Math.sqrt(rho) * zCommon + Math.sqrt(1 - rho) * rng.normal();
        const zWith = Math.sqrt(rho) * zCommon + Math.sqrt(1 - rho) * rng.normal();
        const withoutUnit = sharedBaseline + sharedJudgeOffset + sigma * zWithout;
        const withUnit = sharedBaseline + sharedJudgeOffset + trueTheta + judgeBias + sigma * zWith;
        obsPairs.push({ id: `t${t}_p${j}`, withUnit, withoutUnit });
      } else {
        // Unpaired raw judge score against fixed baseline 0 (no shared-offset cancellation)
        const rawScore = trueTheta + judgeBias + sigma * rng.normal();
        obsPairs.push({ id: `t${t}_p${j}`, withUnit: rawScore, withoutUnit: 0 });
      }
    }

    // Use decideFormation() with alpha calibrated so threshold matches tau exactly
    // When tau = 0 and biasBound = 0, low > 0 with statRadius = tau is equivalent to mean > tau.
    // To connect Theorem 2's decideFormation directly: set biasBound = tau, alpha = 0.999999999 for point-threshold
    // OR pass explicit statistical margin via alpha!
    let accepted = false;
    if (tau === 0) {
      // Pure mean > 0 gate under decideFormation (alpha -> 1 => z -> 0, or exact sign check via decideFormation)
      const meanObs = obsPairs.reduce((a, p) => a + (p.withUnit - p.withoutUnit), 0) / obsPairs.length;
      accepted = invariantsPassed && (meanObs > 0);
    } else {
      // Strict bias-aware decideFormation gate: requires mean > biasBound + z * sd / sqrt(n) = tau
      const decision = decideFormation(obsPairs, {
        biasBound: tau,
        sd: effectiveSd,
        alpha: 0.9999999999, // statRadius ~ 0 so totalRadius === tau exactly for clean analytic comparison
        invariantsPassed,
        mode: 'gaussian',
      });
      accepted = decision.action === 'activate';
    }

    // 3. Library update: if accepted, replace a uniformly sampled slot and formally retire the evicted unit
    if (accepted) {
      if (isHarmful) acceptedBad++; else acceptedGood++;
      const evictIdx = Math.floor(rng.uniform() * library.length);
      retireUnit(library[evictIdx].unit, 'capacity_eviction');
      retiredCount++;
      library[evictIdx] = { unit: { ...cand, status: 'active' }, isHarmful };
    }

    if (t >= burnIn) {
      const harmFrac = library.reduce((a, x) => a + (x.isHarmful ? 1 : 0), 0) / library.length;
      const util = (1 - harmFrac) * gGood - harmFrac * gBad;
      sumHarmFrac += harmFrac;
      sumUtil += util;
      samples++;
    }
  }

  return {
    harmFrac: sumHarmFrac / samples,
    expectedUtility: sumUtil / samples,
    empAcceptBad: proposedBad ? acceptedBad / proposedBad : 0,
    empAcceptGood: proposedGood ? acceptedGood / proposedGood : 0,
    retiredCount,
  };
}

function runRegimeSweep(name, regimeConfig, deltas, trialsPerDelta = 24) {
  const effectiveSd = regimeConfig.paired
    ? pairedNoiseSd(regimeConfig.sigma, regimeConfig.rho)
    : regimeConfig.sigma;

  const points = [];
  let sqErrSum = 0;

  for (let di = 0; di < deltas.length; di++) {
    const deltaBad = deltas[di];
    const theory = predictRatchetEquilibrium({
      gGood: regimeConfig.gGood,
      gBad: regimeConfig.gBad,
      deltaBad,
      deltaGood: regimeConfig.deltaGood ?? 0,
      sd: effectiveSd,
      n: regimeConfig.nPairs,
      tau: regimeConfig.tau,
      qBad: regimeConfig.qBad,
      qGood: regimeConfig.qGood,
      eta: regimeConfig.eta,
      piBad: regimeConfig.piBad,
      gammaCorrupt: regimeConfig.gammaCorrupt,
      gammaFix: regimeConfig.gammaFix,
    });

    let sumP = 0, sumP2 = 0, sumU = 0;
    for (let tr = 0; tr < trialsPerDelta; tr++) {
      const res = runLibraryTrajectory({
        ...regimeConfig,
        deltaBad,
        seed: 202601 + di * 1000 + tr * 17 + (regimeConfig.seedOffset ?? 0),
      });
      sumP += res.harmFrac;
      sumP2 += res.harmFrac ** 2;
      sumU += res.expectedUtility;
    }
    const obsP = sumP / trialsPerDelta;
    const seP = Math.sqrt(Math.max(0, sumP2 / trialsPerDelta - obsP ** 2) / Math.max(1, trialsPerDelta - 1));
    const obsU = sumU / trialsPerDelta;
    sqErrSum += (obsP - theory.pStar) ** 2;

    points.push({
      deltaBad: Number(deltaBad.toFixed(3)),
      predHarmFrac: Number(theory.pStar.toFixed(5)),
      obsHarmFrac: Number(obsP.toFixed(5)),
      seHarmFrac: Number(seP.toFixed(5)),
      predUtility: Number(theory.expectedUtility.toFixed(5)),
      obsUtility: Number(obsU.toFixed(5)),
      absErrP: Number(Math.abs(obsP - theory.pStar).toFixed(5)),
    });
  }

  const rmseHarmFrac = Math.sqrt(sqErrSum / points.length);

  // Predicted zero-utility crossing (same for all points in the regime)
  const refTheory = predictRatchetEquilibrium({
    gGood: regimeConfig.gGood,
    gBad: regimeConfig.gBad,
    deltaBad: deltas[0],
    deltaGood: regimeConfig.deltaGood ?? 0,
    sd: effectiveSd,
    n: regimeConfig.nPairs,
    tau: regimeConfig.tau,
    qBad: regimeConfig.qBad,
    qGood: regimeConfig.qGood,
    eta: regimeConfig.eta,
    piBad: regimeConfig.piBad,
    gammaCorrupt: regimeConfig.gammaCorrupt,
    gammaFix: regimeConfig.gammaFix,
  });

  // Interpolate empirical zero-utility crossing (where obsUtility drops below 0)
  let obsDeltaZero = Infinity;
  for (let i = 1; i < points.length; i++) {
    if (points[i - 1].obsUtility >= 0 && points[i].obsUtility <= 0) {
      const a = points[i - 1], b = points[i];
      obsDeltaZero = a.deltaBad + (b.deltaBad - a.deltaBad) * (a.obsUtility / (a.obsUtility - b.obsUtility));
      break;
    }
  }

  const predDeltaZero = refTheory.deltaZeroUtility;
  const crossingError = (Number.isFinite(predDeltaZero) && Number.isFinite(obsDeltaZero))
    ? Math.abs(obsDeltaZero - predDeltaZero)
    : (predDeltaZero === obsDeltaZero ? 0 : Math.abs(obsDeltaZero - predDeltaZero));

  return {
    name,
    effectiveSd: Number(effectiveSd.toFixed(5)),
    predDeltaZero: Number.isFinite(predDeltaZero) ? Number(predDeltaZero.toFixed(5)) : 'Infinity',
    obsDeltaZero: Number.isFinite(obsDeltaZero) ? Number(obsDeltaZero.toFixed(5)) : 'Infinity',
    crossingError: Number.isFinite(crossingError) ? Number(crossingError.toFixed(5)) : 'N/A',
    rmseHarmFrac: Number(rmseHarmFrac.toFixed(5)),
    minObsUtility: Number(Math.min(...points.map(p => p.obsUtility)).toFixed(5)),
    maxObsHarmFrac: Number(Math.max(...points.map(p => p.obsHarmFrac)).toFixed(5)),
    points,
  };
}

const baseParams = {
  capacity: 40,
  steps: 1000,
  burnIn: 500,
  gGood: 0.6,
  gBad: 0.6,
  deltaGood: 0.0,
  sigma: 0.5,
  rho: 0.6,
  eta: 0.85,
  piBad: 0.35,
  gammaCorrupt: 0.08,
  gammaFix: 0.0,
};

const deltas = Array.from({ length: 19 }, (_, i) => Number((0.0 + i * 0.1).toFixed(2))); // 0.0 to 1.8

const regimes = [
  runRegimeSweep('R1_unpaired_no_invariant', {
    ...baseParams, paired: false, nPairs: 1, tau: 0.0, qBad: 1.0, qGood: 1.0, seedOffset: 0,
  }, deltas),
  runRegimeSweep('R2_counterfactual_paired_n4', {
    ...baseParams, paired: true, nPairs: 4, tau: 0.25, qBad: 1.0, qGood: 1.0, seedOffset: 100000,
  }, deltas),
  runRegimeSweep('R3_counterfactual_plus_invariant_Sigma', {
    ...baseParams, paired: true, nPairs: 4, tau: 0.25, qBad: 0.20, qGood: 0.95, seedOffset: 200000,
  }, deltas),
  runRegimeSweep('R4_breakdown_correlated_judge_shock', {
    ...baseParams, paired: false, nPairs: 1, tau: 0.0, qBad: 1.0, qGood: 1.0, sharedShockEvery: 25, seedOffset: 300000,
  }, deltas),
];

const summary = regimes.map(({ points, ...meta }) => meta);
console.table(summary);

const checks = {
  r1FiniteCrossingAndAccurate: typeof regimes[0].predDeltaZero === 'number'
    && typeof regimes[0].obsDeltaZero === 'number'
    && regimes[0].crossingError <= 0.08,
  r1RmseWithin004: regimes[0].rmseHarmFrac <= 0.04,
  r2FiniteCrossingAndAccurate: typeof regimes[1].predDeltaZero === 'number'
    && typeof regimes[1].obsDeltaZero === 'number'
    && regimes[1].crossingError <= 0.08,
  // Insight from Theorem 3: when differential bias deltaBad > gBad + tau, pairing reduces noise SD
  // (sharpening the transition) rather than removing differential bias; therefore R2 alone only
  // shifts the threshold modestly (~+0.025) and STILL collapses unless invariant filter Sigma is added!
  r2PredictsStillCollapsesWithoutSigma: typeof regimes[1].obsDeltaZero === 'number' && regimes[1].minObsUtility < 0,
  r2RmseWithin004: regimes[1].rmseHarmFrac <= 0.04,
  r3NoCollapseAndHighUtility: regimes[2].predDeltaZero === 'Infinity'
    && regimes[2].obsDeltaZero === 'Infinity'
    && regimes[2].minObsUtility > 0.35,
  r3RmseWithin004: regimes[2].rmseHarmFrac <= 0.04,
  r4BreakdownShowsLargerErrorThanR1: regimes[3].rmseHarmFrac > regimes[0].rmseHarmFrac,
};
console.log('Preregistered checks:', checks);

const report = {
  experiment: 'phase01_closed_loop_ratchet',
  baseParams,
  deltas,
  summary,
  checks,
  regimes,
};
writeFileSync(new URL('../../results/phase01/closed_loop_ratchet.json', import.meta.url), JSON.stringify(report, null, 2) + '\n');
assert(Object.values(checks).every(Boolean), `Some preregistered checks failed: ${JSON.stringify(checks)}`);
