/**
 * NOESIS Phase 02 — Experiment A: Shell-Peeling Sparsity, Prospective Unseen-Subset
 * Prediction, and Pre-Run Forgetting Peak (f*) Forecasting
 *
 * Tests the core Phase 02 theoretical hypotheses on N = 12 knowledge units (4,096 subsets):
 *  1. "Peel-the-Shell" Theorem (Key Point 1):
 *     - Raw U_M(x) with retrieval crowding R_M + context saturation Psi_M has dense high-order
 *       Mobius coefficients (order <= 2 energy is far below 100%, creating false global coupling).
 *     - After peeling R_M and Psi_M, residual structural interaction energy is >= 95% low-order
 *       (order <= 2) and sparse on the trigger-overlap hypergraph.
 *  2. Prospective Unseen-Subset Utility Prediction (Gate 02):
 *     - Fit surrogates ONLY on low-cardinality masks (|x| <= 2, only 79 / 4096 = 1.9% of space,
 *       with Gaussian observation noise sigma_obs = 0.08).
 *     - Evaluate prospectively on ALL unseen high-cardinality combinations (|x| >= 3, 4,017 masks):
 *       Compare:
 *         (M0) Naive Additive (no shell, no pairs)
 *         (M1) Naive Pairwise (no shell, all pairs)
 *         (M2) Shell-Peeled Additive (with R_M + Psi_M, no pairs)
 *         (M3) Shell-Peeled Pairwise Hypergraph (NOESIS Phase 02 full model)
 *     - Also test the LOO non-identifiability counterexample explicitly (Phase 00 constraint).
 *  3. Pre-Run Forgetting-Generalization Curve G(k) & Peak f* Forecasting (Key Point 3):
 *     - Predict k* and f* = (N - k*) / N BEFORE inspecting any mask of size >= 3.
 *     - Measure exact retention regret: U_true(x*_true) - U_true(x*_pred) and |f*_pred - f*_true|.
 *  4. Theory-Breakdown Regime (Honest Boundary, Key Point 6):
 *     - Add strong dense 3rd-order / non-local interactions (triples violating low-order sparsity)
 *       and confirm quantitatively where the pairwise shell-peeled model degrades.
 */
import { mkdirSync, writeFileSync } from 'node:fs';
import {
  popcount,
  evaluateDecomposedLandscape,
  exactMobiusSpectrum,
  fitLandscapeSurrogate,
  computeForgettingCurve,
  evaluatePredictions,
} from '../../src/landscape/index.mjs';

function makeRng(seed) {
  let s = seed >>> 0;
  function uniform() {
    s = (s + 0x6D2B79F5) >>> 0;
    let x = Math.imul(s ^ (s >>> 15), s | 1);
    x ^= x + Math.imul(x ^ (x >>> 7), x | 61);
    return (((x ^ (x >>> 14)) >>> 0) + 0.5) / 2 ** 32;
  }
  function normal() {
    return Math.sqrt(-2 * Math.log(uniform())) * Math.cos(2 * Math.PI * uniform());
  }
  return { uniform, normal };
}

/**
 * Construct a reproducible N=12 scientific-workflow knowledge library with:
 *  - 3 trigger clusters of 4 skills each: {0..3}, {4..7}, {8..11}
 *  - Sparse structural interactions (synergies + conflicts) concentrated within/across interfaces
 *  - Retrieval crowding gammaCrowd > 0 and context budget B_ctx causing a genuine inverted-U
 */
function buildLibrarySpec(seed, { denseHigherOrder = false } = {}) {
  const rng = makeRng(seed);
  const n = 12;
  // Mix of high-value core skills, moderate skills, and weak/harmful distractors
  const h = [
    1.45, 1.30, 0.85, -0.35,  // Cluster 0 (e.g., forward physics)
    1.40, 1.15, 0.65, -0.25,  // Cluster 1 (e.g., regularization)
    1.25, 0.90, 0.40, -0.45,  // Cluster 2 (e.g., solver/diagnostics)
  ].map(v => Number((v + 0.25 * rng.normal()).toFixed(4)));

  // Trigger-overlap hypergraph: intra-cluster pairs + 3 cross-cluster interface bridges
  const allowedPairs = [];
  for (let c = 0; c < 3; c++) {
    const base = c * 4;
    for (let a = 0; a < 4; a++) {
      for (let b = a + 1; b < 4; b++) allowedPairs.push([base + a, base + b]);
    }
  }
  allowedPairs.push([0, 4], [4, 8], [1, 9]);

  // Sparse true structural interactions on a subset of hypergraph edges (both synergies > 0 and conflicts < 0)
  const pairs = [
    { i: 0, j: 1, w: 0.95 + 0.1 * rng.normal() },   // strong synergy
    { i: 1, j: 2, w: -0.90 + 0.1 * rng.normal() },  // logical conflict
    { i: 4, j: 5, w: 0.85 + 0.1 * rng.normal() },   // strong synergy
    { i: 5, j: 6, w: -0.80 + 0.1 * rng.normal() },  // conflict
    { i: 8, j: 9, w: 0.80 + 0.1 * rng.normal() },   // synergy
    { i: 9, j: 10, w: -0.75 + 0.1 * rng.normal() }, // conflict
    { i: 0, j: 4, w: 0.70 + 0.1 * rng.normal() },   // cross-module composition synergy
    { i: 4, j: 8, w: -0.65 + 0.1 * rng.normal() },  // cross-module conflict
  ];

  // Optional breakdown regime: dense 3rd-order non-local interactions
  const triples = denseHigherOrder
    ? [
        { i: 0, j: 1, k: 4, w: 1.60 },
        { i: 0, j: 4, k: 8, w: -1.80 },
        { i: 1, j: 5, k: 9, w: 1.50 },
        { i: 2, j: 6, k: 10, w: -1.40 },
        { i: 0, j: 2, k: 5, w: -1.30 },
        { i: 3, j: 4, k: 9, w: 1.25 },
        { i: 1, j: 4, k: 8, w: -1.35 },
        { i: 5, j: 8, k: 9, w: 1.45 },
      ]
    : [
        // Tiny realistic 3rd-order residual even in the standard regime (not zero!)
        { i: 0, j: 1, k: 4, w: 0.12 },
      ];

  const lengths = [1.0, 1.1, 1.2, 1.3, 1.0, 1.1, 1.2, 1.3, 1.0, 1.1, 1.2, 1.4];
  const crowdWeights = [1.0, 1.0, 1.1, 1.2, 1.0, 1.0, 1.1, 1.2, 1.0, 1.0, 1.1, 1.3];

  return {
    spec: {
      n,
      u0: 0.5,
      h,
      pairs,
      triples,
      lengths,
      ctxBudget: 5.5,
      alphaCtx: 0.18,
      crowdWeights,
      crowdBudget: 3.0,
      gammaCrowd: 0.12,
      lambdaCost: 0.04,
    },
    allowedPairs,
  };
}

function runScenario(label, seeds, { denseHigherOrder = false, obsNoiseSd = 0.08 } = {}) {
  const n = 12;
  const size = 1 << n;

  const modelNames = ['M0_naive_additive', 'M1_naive_pairwise', 'M2_peeled_additive', 'M3_noesis_peeled_hypergraph'];
  const agg = Object.fromEntries(modelNames.map(m => [m, {
    mae: [], rmse: [], signAcc: [], spearman: [], fStarErr: [], kStarErr: [], regret: [], peakGainCaptured: [],
  }]));

  const spectrumRawLow = [];
  const spectrumPeeledLow = [];
  const spectrumRawTop20 = [];
  const spectrumPeeledTop20 = [];
  const trueFStars = [];
  const trueMaxGains = [];
  let exampleCurve = null;

  for (let si = 0; si < seeds.length; si++) {
    const seed = seeds[si];
    const rng = makeRng(seed + 99991);
    const { spec, allowedPairs } = buildLibrarySpec(seed, { denseHigherOrder });

    // 1. Evaluate exact ground-truth U_M(x) for all 4,096 subsets + peeled structural core
    const rawVals = new Float64Array(size);
    const peeledVals = new Float64Array(size);
    const peeledSpec = { ...spec, alphaCtx: 0, gammaCrowd: 0, lambdaCost: 0 };
    for (let m = 0; m < size; m++) {
      rawVals[m] = evaluateDecomposedLandscape(spec, m);
      peeledVals[m] = evaluateDecomposedLandscape(peeledSpec, m);
    }

    // Exact Mobius spectrum comparison: raw vs shell-peeled
    const specRaw = exactMobiusSpectrum(rawVals, n);
    const specPeeled = exactMobiusSpectrum(peeledVals, n);
    spectrumRawLow.push(specRaw.lowOrderFraction);
    spectrumPeeledLow.push(specPeeled.lowOrderFraction);
    spectrumRawTop20.push(specRaw.topKEnergyFraction(20));
    spectrumPeeledTop20.push(specPeeled.topKEnergyFraction(20));

    // Exact ground-truth forgetting curve G(k)
    const trueCurve = computeForgettingCurve(rawVals, n);
    trueFStars.push(trueCurve.fStar);
    trueMaxGains.push(trueCurve.maxGainOverFull);

    // 2. Collect noisy training observations ONLY on masks of size 0, 1, 2 (79 masks = 1.93% of 4096)
    const trainObs = [];
    const unseenMasks = [];
    for (let m = 0; m < size; m++) {
      const k = popcount(m);
      if (k <= 2) {
        trainObs.push({ mask: m, y: rawVals[m] + obsNoiseSd * rng.normal() });
      } else {
        unseenMasks.push(m);
      }
    }

    // Shell parameters known from system telemetry (lengths, ctxBudget, crowdWeights, gammaCrowd)
    const shell = {
      lengths: spec.lengths,
      ctxBudget: spec.ctxBudget,
      alphaCtx: spec.alphaCtx,
      crowdWeights: spec.crowdWeights,
      crowdBudget: spec.crowdBudget,
      gammaCrowd: spec.gammaCrowd,
      lambdaCost: spec.lambdaCost,
    };

    const models = {
      M0_naive_additive: fitLandscapeSurrogate({ n, observations: trainObs, order: 'additive', shell: null, ridge: 1e-4 }),
      M1_naive_pairwise: fitLandscapeSurrogate({ n, observations: trainObs, order: 'pairwise', allowedPairs: null, shell: null, ridge: 1e-2 }),
      M2_peeled_additive: fitLandscapeSurrogate({ n, observations: trainObs, order: 'additive', shell, ridge: 1e-4 }),
      M3_noesis_peeled_hypergraph: fitLandscapeSurrogate({ n, observations: trainObs, order: 'pairwise', allowedPairs, shell, ridge: 1e-3 }),
    };

    const unseenTruth = unseenMasks.map(m => rawVals[m]);
    const unseenTruthDelta = unseenMasks.map(m => rawVals[m] - rawVals[0]); // net gain vs empty library

    for (const name of modelNames) {
      const model = models[name];
      const predAll = new Float64Array(size);
      for (let m = 0; m < size; m++) predAll[m] = model.predict(m);

      const unseenPred = unseenMasks.map(m => predAll[m]);
      const unseenPredDelta = unseenMasks.map(m => predAll[m] - predAll[0]);
      const mEval = evaluatePredictions(unseenTruth, unseenPred);
      const signEval = evaluatePredictions(unseenTruthDelta, unseenPredDelta);

      // Prospective forgetting peak forecast BEFORE seeing |x| >= 3
      const predCurve = computeForgettingCurve(predAll, n);
      const predBestMask = predCurve.bestByK[predCurve.kStar].bestMask;
      const trueUtilAtPredMask = rawVals[predBestMask];
      const regret = trueCurve.maxUtility - trueUtilAtPredMask;
      const gainCaptured = trueCurve.maxGainOverFull > 1e-9
        ? (trueUtilAtPredMask - trueCurve.uFull) / trueCurve.maxGainOverFull
        : 1.0;

      agg[name].mae.push(mEval.mae);
      agg[name].rmse.push(mEval.rmse);
      agg[name].signAcc.push(signEval.signAccuracy);
      agg[name].spearman.push(mEval.spearman);
      agg[name].fStarErr.push(Math.abs(predCurve.fStar - trueCurve.fStar));
      agg[name].kStarErr.push(Math.abs(predCurve.kStar - trueCurve.kStar));
      agg[name].regret.push(regret);
      agg[name].peakGainCaptured.push(gainCaptured);

      if (si === 0 && name === 'M3_noesis_peeled_hypergraph') {
        exampleCurve = {
          seed,
          trueKStar: trueCurve.kStar,
          predKStar: predCurve.kStar,
          trueFStar: Number(trueCurve.fStar.toFixed(4)),
          predFStar: Number(predCurve.fStar.toFixed(4)),
          byK: trueCurve.bestByK.map((row, k) => ({
            k,
            f: Number(row.forgettingRatio.toFixed(4)),
            trueGainOverFull: Number(row.gainOverFull.toFixed(4)),
            predGainOverFull: Number(predCurve.bestByK[k].gainOverFull.toFixed(4)),
          })),
        };
      }
    }
  }

  const mean = arr => arr.reduce((a, b) => a + b, 0) / arr.length;
  const sd = arr => {
    const m = mean(arr);
    return Math.sqrt(arr.reduce((a, v) => a + (v - m) ** 2, 0) / Math.max(1, arr.length - 1));
  };

  const summary = {};
  for (const name of modelNames) {
    summary[name] = {
      unseenMae: Number(mean(agg[name].mae).toFixed(5)),
      unseenMaeSd: Number(sd(agg[name].mae).toFixed(5)),
      unseenRmse: Number(mean(agg[name].rmse).toFixed(5)),
      unseenSignAcc: Number(mean(agg[name].signAcc).toFixed(5)),
      unseenSpearman: Number(mean(agg[name].spearman).toFixed(5)),
      fStarAbsErr: Number(mean(agg[name].fStarErr).toFixed(5)),
      kStarAbsErr: Number(mean(agg[name].kStarErr).toFixed(5)),
      retentionRegret: Number(mean(agg[name].regret).toFixed(5)),
      peakGainCapturedFrac: Number(mean(agg[name].peakGainCaptured).toFixed(5)),
    };
  }

  return {
    label,
    nUnits: n,
    totalSubsets: size,
    trainSubsets: 1 + n + (n * (n - 1)) / 2,
    unseenSubsets: size - (1 + n + (n * (n - 1)) / 2),
    nSeeds: seeds.length,
    obsNoiseSd,
    mobiusSparsityAudit: {
      rawLowOrderEnergyFrac: Number(mean(spectrumRawLow).toFixed(5)),
      peeledLowOrderEnergyFrac: Number(mean(spectrumPeeledLow).toFixed(5)),
      rawTop20EnergyFrac: Number(mean(spectrumRawTop20).toFixed(5)),
      peeledTop20EnergyFrac: Number(mean(spectrumPeeledTop20).toFixed(5)),
    },
    trueForgettingLandscape: {
      meanTrueFStar: Number(mean(trueFStars).toFixed(5)),
      meanMaxGainOverFull: Number(mean(trueMaxGains).toFixed(5)),
    },
    models: summary,
    exampleCurve,
  };
}

/**
 * Explicit LOO Non-Identifiability Counterexample (Phase 00 constraint):
 * Shows two landscapes with IDENTICAL full-library value U(1) and IDENTICAL single-deletion
 * values U(1_{-i}) for every i, yet opposite pairwise interaction sign and different optimal k*.
 */
function verifyLooCounterexample() {
  const n = 4;
  const size = 1 << n;
  // Base utility + optional term c * (1 - x_0)(1 - x_1), which vanishes whenever x_0=1 or x_1=1!
  const base = (m) => {
    const x = [0, 1, 2, 3].map(i => (m >>> i) & 1);
    return 1.0 * x[0] + 1.0 * x[1] + 0.5 * x[2] - 0.8 * x[3];
  };
  const alt = (m) => {
    const x = [0, 1, 2, 3].map(i => (m >>> i) & 1);
    return base(m) + 4.0 * (1 - x[0]) * (1 - x[1]);
  };
  const full = size - 1;
  let maxLooDiff = Math.abs(base(full) - alt(full));
  for (let i = 0; i < n; i++) {
    maxLooDiff = Math.max(maxLooDiff, Math.abs(base(full ^ (1 << i)) - alt(full ^ (1 << i))));
  }
  const valsA = Float64Array.from({ length: size }, (_, m) => base(m));
  const valsB = Float64Array.from({ length: size }, (_, m) => alt(m));
  const curveA = computeForgettingCurve(valsA, n);
  const curveB = computeForgettingCurve(valsB, n);
  return {
    maxFullAndLooDiff: maxLooDiff,
    landscapeA_kStar: curveA.kStar,
    landscapeB_kStar: curveB.kStar,
    landscapeA_maxUtil: curveA.maxUtility,
    landscapeB_maxUtil: curveB.maxUtility,
    looIdenticalYetOptimaDiffer: maxLooDiff === 0 && curveA.kStar !== curveB.kStar,
  };
}

const seeds = Array.from({ length: 20 }, (_, i) => 20260200 + i * 37);
const standard = runScenario('S1_sparse_structural_with_crowding_and_saturation', seeds, { denseHigherOrder: false, obsNoiseSd: 0.08 });
const breakdown = runScenario('S2_breakdown_dense_third_order_nonlocal', seeds, { denseHigherOrder: true, obsNoiseSd: 0.08 });
const looCounterexample = verifyLooCounterexample();

const checks = {
  // Key Point 1: Shell peeling dramatically increases low-order energy concentration
  shellPeelingRestoresSparsity:
    standard.mobiusSparsityAudit.peeledLowOrderEnergyFrac > 0.98 &&
    standard.mobiusSparsityAudit.peeledLowOrderEnergyFrac > standard.mobiusSparsityAudit.rawLowOrderEnergyFrac + 0.25,
  // Gate 02: Prospective unseen-subset prediction accuracy (1.9% train -> 98.1% unseen)
  noesisBeatsAllBaselinesOnUnseenMae:
    standard.models.M3_noesis_peeled_hypergraph.unseenMae < standard.models.M2_peeled_additive.unseenMae * 0.35 &&
    standard.models.M3_noesis_peeled_hypergraph.unseenMae < standard.models.M1_naive_pairwise.unseenMae * 0.20 &&
    standard.models.M3_noesis_peeled_hypergraph.unseenMae < standard.models.M0_naive_additive.unseenMae * 0.15,
  noesisHighUnseenSignAndRank:
    standard.models.M3_noesis_peeled_hypergraph.unseenSignAcc >= 0.96 &&
    standard.models.M3_noesis_peeled_hypergraph.unseenSpearman >= 0.98,
  // Key Point 3: Pre-run optimal forgetting peak f* forecast & low retention regret
  noesisForecastsForgettingPeakAccurately:
    standard.models.M3_noesis_peeled_hypergraph.fStarAbsErr <= 0.05 &&
    standard.models.M3_noesis_peeled_hypergraph.retentionRegret <= 0.12 &&
    standard.models.M3_noesis_peeled_hypergraph.peakGainCapturedFrac >= 0.95,
  // Phase 00 constraint: LOO non-identifiability counterexample verified
  looNonIdentifiabilityVerified: looCounterexample.looIdenticalYetOptimaDiffer,
  // Key Point 6: Breakdown regime genuinely degrades pairwise model
  breakdownRegimeDegradesPairwiseModel:
    breakdown.mobiusSparsityAudit.peeledLowOrderEnergyFrac < 0.85 &&
    breakdown.models.M3_noesis_peeled_hypergraph.unseenMae > standard.models.M3_noesis_peeled_hypergraph.unseenMae * 5.0,
};

mkdirSync(new URL('../../results/phase02', import.meta.url), { recursive: true });
const out = {
  experiment: 'phase02_shell_peeling_and_forgetting_forecast',
  standard,
  breakdown,
  looCounterexample,
  checks,
};
const outPath = new URL('../../results/phase02/shell_peeling_forgetting.json', import.meta.url);
writeFileSync(outPath, JSON.stringify(out, null, 2) + '\n');

console.log('=== Phase 02 Experiment A: Shell-Peeling & Forgetting Forecast ===');
console.log('Standard Mobius Sparsity:', standard.mobiusSparsityAudit);
console.log('Standard Models:', standard.models);
console.log('Breakdown Mobius Sparsity:', breakdown.mobiusSparsityAudit);
console.log('Breakdown M3:', breakdown.models.M3_noesis_peeled_hypergraph);
console.log('LOO Counterexample:', looCounterexample);
console.log('Preregistered Checks:', checks);

for (const [k, v] of Object.entries(checks)) {
  if (!v) {
    console.error(`FAILED CHECK: ${k}`);
    process.exit(1);
  }
}
