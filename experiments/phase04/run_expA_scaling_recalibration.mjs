#!/usr/bin/env node
/**
 * NOESIS Phase 04 — Experiment A:
 * Three-Class Mechanistic Scaling Laws, Sign-Reversal Capture & O(log N) Cross-Model Recalibration
 *
 * Implements the Roadmap Key Point 5 + Gate 04 + Gate 02.5 R3 benchmark:
 *   - 6-model multi-dimensional capability fleet (anchored to real imaging-101 axis orthogonality):
 *       Train fleet (5 models, spanning weak -> strong, non-collinear across param/proc/ctx):
 *         M1_small_7b        (0.28, 0.26, 0.30, 0.60)
 *         M2_mid_32b         (0.54, 0.48, 0.52, 0.72)
 *         M3_coder_proc_heavy(0.48, 0.72, 0.60, 0.76)  -- strong proc, modest param (like GLM-5)
 *         M4_knowledge_heavy (0.76, 0.44, 0.65, 0.78)  -- strong param, weaker proc (like qwen/gpt split)
 *         M5_strong_70b      (0.74, 0.74, 0.76, 0.84)
 *       HELD-OUT UNSEEN FRONTIER REASONING MODEL (never touched during fitting!):
 *         M6_frontier_reasoner (0.90, 0.91, 0.90, 0.94)
 *
 *   - Library of N = 48 knowledge units equally balanced across the 3 mechanistic classes:
 *       16 Compensatory (fact/formula patch; decays with kappa_param, reverses when redundant/stale)
 *       16 Procedural Anchoring (rigid step scaffolding; inverted-U in kappa_proc, reverses on M6!)
 *       16 Environmental / Irreducible (local schemas/private protocols; invariant positive utility)
 *     plus sparse structured interaction edges E (Phase 02.5 R1) and context-load shell.
 *
 *   - Strict Phase 00 ledger.mjs Total Cost Accounting across all methods:
 *       * B0_inherit_weak_optimal   : Zero recalibration cost; blindly loads M2/M5 optimal library on M6
 *       * B1_uniform_retest_100pct  : Full 100% re-evaluation on M6 (48 units × 6 reps = 288 rollouts)
 *       * B2_scalar_1d_scaling      : Ablation — collapses m(M) to a 1D scalar average (falsified by Gate 02.5)
 *       * B3_unconstrained_svd_r2   : Ablation — blind rank-2 SVD from K probes (Gate 02.5 R3 caveat)
 *       * M_noesis_coevolution      : Explicit physical probes (kappa_param, kappa_proc, kappa_ctx)
 *                                     + Empirical-Bayes 3-class scaling + uncertainty-triggered re-probing
 *                                     at <15% recalibration cost!
 *
 *   - Also evaluates M_noesis_coevolution under increasing cross-model idiosyncrasy
 *     sigma_idio in [0.0, 0.10, 0.25, 0.50] to test honest breakdown & adaptive fallback!
 */
import fs from 'node:fs';
import path from 'node:path';
import { account } from '../../ledger.mjs';
import {
  KNOWLEDGE_CLASSES,
  mean,
  std,
  spearmanRank,
  pearsonCorr,
  solveLinearSystem,
  mechanisticUnitUtility,
  theoreticalSignReversalThreshold,
  evaluateLibraryUtility,
  optimizeSubset,
  fitCoEvolutionModel,
  runCrossModelRecalibration,
  evaluateRecalibrationAccuracy,
} from '../../src/coevolution/index.mjs';

const OUT_PATH = '/data/yjh/NOESIS/results/phase04/expA_scaling_and_recalibration.json';
fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });

// Deterministic PRNG (Mulberry32 + Box-Muller)
function makeRng(seed) {
  let a = seed >>> 0;
  const rand = () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const randn = () => {
    const u1 = Math.max(1e-12, rand());
    const u2 = rand();
    return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
  };
  return { rand, randn };
}

// 6-model fleet with orthogonal capability coordinates
const MODELS = [
  { name: 'M1_small_7b', split: 'train', m: { kappaParam: 0.28, kappaProc: 0.26, kappaCtx: 0.30, kappaCal: 0.60 } },
  { name: 'M2_mid_32b', split: 'train', m: { kappaParam: 0.54, kappaProc: 0.48, kappaCtx: 0.52, kappaCal: 0.72 } },
  { name: 'M3_coder_proc', split: 'train', m: { kappaParam: 0.46, kappaProc: 0.74, kappaCtx: 0.58, kappaCal: 0.76 } },
  { name: 'M4_knowledge_heavy', split: 'train', m: { kappaParam: 0.78, kappaProc: 0.42, kappaCtx: 0.64, kappaCal: 0.78 } },
  { name: 'M5_strong_70b', split: 'train', m: { kappaParam: 0.74, kappaProc: 0.74, kappaCtx: 0.76, kappaCal: 0.84 } },
  { name: 'M6_frontier_reasoner', split: 'heldout_test', m: { kappaParam: 0.90, kappaProc: 0.91, kappaCtx: 0.90, kappaCal: 0.94 } },
];

const TRAIN_MODELS = MODELS.filter((x) => x.split === 'train');
const TARGET_MODEL = MODELS.find((x) => x.split === 'heldout_test');
const PREV_MODEL = TRAIN_MODELS[1]; // M2_mid_32b (weak/mid model whose optimal library users naively carry over!)

// Construct 48-unit heterogeneous knowledge library (16 per class) + sparse structured edges
function buildLibrary(rng) {
  const units = [];
  let idx = 0;

  // 16 Compensatory units: mix of steep (reverses on M6) and gentle decay
  for (let k = 0; k < 16; k++) {
    const reversesStrongly = k < 10;
    units.push({
      id: `comp_${k}`,
      cls: 'compensatory',
      cost: 1.0,
      a: reversesStrongly ? 1.15 + 0.35 * rng.rand() : 1.55 + 0.35 * rng.rand(),
      gamma: 1.1 + 0.3 * rng.rand(),
      cRed: reversesStrongly ? 0.55 + 0.35 * rng.rand() : 0.10 + 0.10 * rng.rand(),
      cCtx: 0.08 + 0.08 * rng.rand(),
    });
    idx++;
  }

  // 16 Procedural Anchoring units: strong positive on M2 (kr=0.48), majority reverse on M6 (kr=0.91)
  for (let k = 0; k < 16; k++) {
    const rigidScaffold = k < 13; // 13/16 rigid scaffolds over-constrain frontier reasoning
    units.push({
      id: `proc_${k}`,
      cls: 'procedural',
      cost: 1.0,
      b: 1.05 + 0.40 * rng.rand(),
      d: 0.30 + 0.25 * rng.rand(),
      rRig: rigidScaffold ? 1.70 + 0.80 * rng.rand() : 0.20 + 0.15 * rng.rand(),
      tau: rigidScaffold ? 0.56 + 0.10 * rng.rand() : 0.78 + 0.08 * rng.rand(),
      power: 1.30 + 0.15 * rng.rand(),
      cCtx: 0.10 + 0.08 * rng.rand(),
    });
    idx++;
  }

  // 16 Environmental / Irreducible Invariant units: remain positive across ALL model generations
  for (let k = 0; k < 16; k++) {
    units.push({
      id: `env_${k}`,
      cls: 'environmental',
      cost: 1.0,
      e: 0.90 + 0.65 * rng.rand(),
      eta: 0.10 + 0.15 * rng.rand(),
      cCtx: 0.06 + 0.08 * rng.rand(),
    });
    idx++;
  }

  // Sparse structured interaction edges (within-class / workflow-coupled pairs, ~5% density)
  const edges = [];
  for (let k = 0; k < 8; k++) {
    // Synergistic environmental pairs (domain tool + schema constraint)
    edges.push({ i: 32 + 2 * k, j: 32 + 2 * k + 1, J: 0.25 + 0.15 * rng.rand() });
    // Conflicting procedural pairs (competing rigid workflow templates)
    edges.push({ i: 16 + 2 * k, j: 16 + 2 * k + 1, J: -(0.22 + 0.18 * rng.rand()) });
  }
  return { units, edges };
}

// Baseline 2: 1D scalar model scaling (collapses m(M) -> scalar avg)
function runScalar1DBaseline(units, trainModels, trainHMat, targetProbeObs) {
  const N = units.length;
  const M = trainModels.length;
  const sTrain = trainModels.map((t) => (t.m.kappaParam + t.m.kappaProc + t.m.kappaCtx) / 3);
  // Fit simple linear h_i(s) = a_i + b_i * s per unit
  const coefs = [];
  for (let i = 0; i < N; i++) {
    let sx = 0, sxx = 0, sy = 0, sxy = 0;
    for (let t = 0; t < M; t++) {
      sx += sTrain[t];
      sxx += sTrain[t] * sTrain[t];
      sy += trainHMat[t][i];
      sxy += sTrain[t] * trainHMat[t][i];
    }
    const sol = solveLinearSystem(
      [
        [M + 0.1, sx],
        [sx, sxx + 0.1],
      ],
      [sy, sxy]
    );
    coefs.push(sol);
  }
  // Infer scalar sHat from targetProbeObs
  let bestS = 0.5;
  let bestL = Infinity;
  for (let g = 0; g <= 100; g++) {
    const s = g / 100;
    let l = 0;
    for (const o of targetProbeObs) {
      const p = coefs[o.idx][0] + coefs[o.idx][1] * s;
      l += (p - o.y) ** 2;
    }
    if (l < bestL) {
      bestL = l;
      bestS = s;
    }
  }
  return units.map((_, i) => coefs[i][0] + coefs[i][1] * bestS);
}

// Baseline 3: Blind Unconstrained Rank-2 SVD regression (Gate 02.5 R3 failure mode)
function runBlindSvdRank2Baseline(units, trainHMat, targetProbeObs) {
  const M = trainHMat.length;
  const N = units.length;
  // Center by unit mean across train models
  const colMean = new Array(N).fill(0);
  for (let i = 0; i < N; i++) {
    for (let t = 0; t < M; t++) colMean[i] += trainHMat[t][i] / M;
  }
  const R = trainHMat.map((row) => row.map((v, i) => v - colMean[i]));

  // Power-iteration top 2 right singular vectors of R (M x N) via R^T R (using M x M Gram matrix G = R R^T)
  const G = Array.from({ length: M }, (_, a) =>
    Array.from({ length: M }, (_, b) => {
      let s = 0;
      for (let i = 0; i < N; i++) s += R[a][i] * R[b][i];
      return s;
    })
  );

  const eigVecs = [];
  const Gwork = G.map((row) => [...row]);
  for (let comp = 0; comp < 2; comp++) {
    let v = Array.from({ length: M }, (_, i) => (i === comp ? 1 : 0.2));
    for (let it = 0; it < 60; it++) {
      const w = Gwork.map((row) => row.reduce((s, val, j) => s + val * v[j], 0));
      const norm = Math.sqrt(w.reduce((s, x) => s + x * x, 0)) || 1;
      v = w.map((x) => x / norm);
    }
    const lam = v.reduce((s, x, i) => s + x * Gwork[i].reduce((a, b, j) => a + b * v[j], 0), 0);
    eigVecs.push({ u: v, sigma: Math.sqrt(Math.max(1e-12, lam)) });
    for (let a = 0; a < M; a++) {
      for (let b = 0; b < M; b++) Gwork[a][b] -= lam * v[a] * v[b];
    }
  }

  // Right singular vectors V (2 x N): v_k = (R^T u_k) / sigma_k
  const V = eigVecs.map(({ u, sigma }) =>
    Array.from({ length: N }, (_, i) => {
      let s = 0;
      for (let t = 0; t < M; t++) s += R[t][i] * u[t];
      return s / sigma;
    })
  );

  // Regress targetProbeObs residuals onto [1, V[0][idx], V[1][idx]] with mild ridge
  const XtX = [
    [0.05, 0, 0],
    [0, 0.05, 0],
    [0, 0, 0.05],
  ];
  const Xty = [0, 0, 0];
  for (const o of targetProbeObs) {
    const phi = [1, V[0][o.idx], V[1][o.idx]];
    const r = o.y - colMean[o.idx];
    for (let a = 0; a < 3; a++) {
      Xty[a] += phi[a] * r;
      for (let b = 0; b < 3; b++) XtX[a][b] += phi[a] * phi[b];
    }
  }
  const beta = solveLinearSystem(XtX, Xty);
  return Array.from({ length: N }, (_, i) => colMean[i] + beta[0] + beta[1] * V[0][i] + beta[2] * V[1][i]);
}

function runMainExperiment() {
  const N_SEEDS = 30;
  const OBS_SD = 0.09; // empirical rollout noise SD (~2-3 reps of Phase 01 sigma_2=0.24)
  const FULL_RETEST_REPS = 6;
  const TOKENS_PER_ROLLOUT = 2400; // matches Phase 00/03 ledger convention
  const DIRECT_CAP_PROBE_TOKENS = 4800; // 2 lightweight diagnostic rollouts for (kappa_param, kappa_proc, kappa_ctx)

  const methods = [
    'B0_inherit_weak_optimal',
    'B1_uniform_retest_100pct',
    'B2_scalar_1d_scaling',
    'B3_unconstrained_svd_r2',
    'M_noesis_coevolution',
  ];
  const stats = Object.fromEntries(methods.map((m) => [m, []]));
  const classTrajectory = {
    compensatory: MODELS.map(() => []),
    procedural: MODELS.map(() => []),
    environmental: MODELS.map(() => []),
  };

  for (let seed = 1; seed <= N_SEEDS; seed++) {
    const rng = makeRng(4000 + seed * 97);
    const { units, edges } = buildLibrary(rng);
    const N = units.length;

    // Ground-truth utilities across all 6 models (with modest real-world idiosyncrasy sd=0.06)
    const idioSd = 0.06;
    const trueHByModel = MODELS.map((mod) =>
      units.map((u) => mechanisticUnitUtility(u, mod.m) + idioSd * rng.randn())
    );

    // Record class means across the 6-model ladder (for Fig 4 scaling-law curves)
    for (let mIdx = 0; mIdx < MODELS.length; mIdx++) {
      for (const cls of KNOWLEDGE_CLASSES) {
        const vals = units
          .map((u, i) => (u.cls === cls ? trueHByModel[mIdx][i] : null))
          .filter((v) => v !== null);
        classTrajectory[cls][mIdx].push(mean(vals));
      }
    }

    // Historical noisy observations for the 5 training models (4 reps each -> sd = 0.045)
    const trainHMat = TRAIN_MODELS.map((_, tIdx) =>
      trueHByModel[tIdx].map((h) => h + (OBS_SD / 2) * rng.randn())
    );

    const truePrevH = trueHByModel[1]; // M2_mid_32b
    const trueTargetH = trueHByModel[5]; // M6_frontier_reasoner (HELD OUT)
    const targetResiduals = trueTargetH.map((h, i) => h - mechanisticUnitUtility(units[i], TARGET_MODEL.m));

    // Oracle optimal library utility on M6
    const oracleOpt = optimizeSubset(units, edges, TARGET_MODEL.m, { predictedH: trueTargetH });
    const oracleTrueU = evaluateLibraryUtility(oracleOpt.mask, units, edges, TARGET_MODEL.m, {
      unitResiduals: targetResiduals,
    });
    const zeroLibU = evaluateLibraryUtility(new Array(N).fill(0), units, edges, TARGET_MODEL.m, {
      unitResiduals: targetResiduals,
    });

    // Helper: evaluate a predicted utility vector -> optimized subset -> true utility on M6
    const evalStrategy = (methodName, predH, rolloutsUsed, extraTokens = 0, decisionModel = PREV_MODEL.m) => {
      const opt = optimizeSubset(units, edges, decisionModel, { predictedH: predH });
      const trueU = evaluateLibraryUtility(opt.mask, units, edges, TARGET_MODEL.m, {
        unitResiduals: targetResiduals,
      });
      const acc = evaluateRecalibrationAccuracy(predH, trueTargetH, truePrevH);
      const events = [];
      let tMs = 0;
      for (let r = 0; r < rolloutsUsed; r++) {
        const inTok = Math.round(TOKENS_PER_ROLLOUT * 0.75);
        const outTok = TOKENS_PER_ROLLOUT - inTok;
        events.push({
          id: `${methodName}_s${seed}_r${r}`,
          method: methodName,
          model: TARGET_MODEL.name,
          task: 'recalibration_sweep',
          seed: String(seed),
          stage: 'rollout',
          status: 'ok',
          input: inTok,
          cached: 0,
          output: outTok,
          cpuMs: 50,
          gpuMs: 400,
          startMs: tMs,
          endMs: tMs + 1200,
        });
        tMs += 1200;
      }
      if (extraTokens > 0) {
        const inTok = Math.round(extraTokens * 0.75);
        const outTok = extraTokens - inTok;
        events.push({
          id: `${methodName}_s${seed}_cap_probe`,
          method: methodName,
          model: TARGET_MODEL.name,
          task: 'capability_probe',
          seed: String(seed),
          stage: 'recalibration',
          status: 'ok',
          input: inTok,
          cached: 0,
          output: outTok,
          cpuMs: 40,
          gpuMs: 300,
          startMs: tMs,
          endMs: tMs + 1500,
        });
      }
      const ledgerAcc =
        events.length > 0 ? account(events) : { tokens: 0, rollouts: 0, wallMs: 0 };
      // Count how many reversed procedural units were wrongly kept in mask
      let harmfulProceduralKept = 0;
      let trueProceduralReversals = 0;
      for (let i = 0; i < N; i++) {
        if (units[i].cls === 'procedural' && truePrevH[i] > 0 && trueTargetH[i] < 0) {
          trueProceduralReversals++;
          if (opt.mask[i]) harmfulProceduralKept++;
        }
      }
      return {
        trueUtility: trueU,
        oracleUtility: oracleTrueU,
        regret: oracleTrueU - trueU,
        gainCapturedPct: oracleTrueU > zeroLibU ? ((trueU - zeroLibU) / (oracleTrueU - zeroLibU)) * 100 : 100,
        rollouts: ledgerAcc.rollouts,
        totalTokens: ledgerAcc.tokens,
        recalCostPct: (ledgerAcc.tokens / (N * FULL_RETEST_REPS * TOKENS_PER_ROLLOUT)) * 100,
        harmfulProceduralKept,
        trueProceduralReversals,
        ...acc,
      };
    };

    // --- B0: Blindly inherit M2 optimal library (0 recalibration cost) ---
    const b0 = evalStrategy('B0_inherit_weak_optimal', trainHMat[1], 0, 0);
    stats.B0_inherit_weak_optimal.push(b0);

    // --- B1: Full 100% uniform re-evaluation on M6 (6 reps × 48 units = 288 rollouts) ---
    const fullRetestH = trueTargetH.map((h) => h + (OBS_SD / Math.sqrt(FULL_RETEST_REPS)) * rng.randn());
    const b1 = evalStrategy('B1_uniform_retest_100pct', fullRetestH, N * FULL_RETEST_REPS, 0, TARGET_MODEL.m);
    stats.B1_uniform_retest_100pct.push(b1);

    // --- Fit NOESIS Co-Evolution Model ONLY on the 5 training models ---
    const fitted = fitCoEvolutionModel(units, TRAIN_MODELS, trainHMat);

    // Shared noisy 2-rep probe oracle on M6 for fair comparison across few-shot methods
    const probeCache = new Map();
    const REPS_PER_PROBE = 2;
    const probeUnit = (idx) => {
      if (!probeCache.has(idx)) {
        const y = trueTargetH[idx] + (OBS_SD / Math.sqrt(REPS_PER_PROBE)) * rng.randn();
        probeCache.set(idx, y);
      }
      return probeCache.get(idx);
    };

    // Direct physical capability probes (noisy measurement of M6's true capability axes, sd=0.04)
    const directProbes = {
      kappaParam: Math.min(0.99, Math.max(0.01, TARGET_MODEL.m.kappaParam + 0.04 * rng.randn())),
      kappaProc: Math.min(0.99, Math.max(0.01, TARGET_MODEL.m.kappaProc + 0.04 * rng.randn())),
      kappaCtx: Math.min(0.99, Math.max(0.01, TARGET_MODEL.m.kappaCtx + 0.04 * rng.randn())),
      kappaCal: TARGET_MODEL.m.kappaCal,
      weight: 2.5,
    };

    // --- M_noesis_coevolution: O(log N) = 6 anchors + uncertainty-triggered boundary probes ---
    const noesisRes = runCrossModelRecalibration({
      fitted,
      units,
      prevModelH: truePrevH,
      probeUnit,
      directProbes,
      nAnchors: 6, // ceil(log2(48)) = 6
      maxTotalProbes: 14, // cap <= 29% units (2 reps each -> <= 10% of 288 full rollouts!)
      errorTol: 0.14,
      obsNoiseVar: (OBS_SD * OBS_SD) / REPS_PER_PROBE,
      costPerProbe: REPS_PER_PROBE * TOKENS_PER_ROLLOUT,
      directProbeCost: DIRECT_CAP_PROBE_TOKENS,
    });
    const noesisRollouts = noesisRes.totalProbes * REPS_PER_PROBE;
    const mNoesis = evalStrategy('M_noesis_coevolution', noesisRes.predictedH, noesisRollouts, DIRECT_CAP_PROBE_TOKENS, noesisRes.mHat);
    const unseen = units.map((_,i) => i).filter(i => !probeCache.has(i));
    const held = evaluateRecalibrationAccuracy(...[noesisRes.predictedH,trueTargetH,truePrevH].map(v => unseen.map(i => v[i])));
    mNoesis.unseenRank = held.spearman;
    mNoesis.unseenF1 = held.reversalF1;
    mNoesis.totalUnitsProbed = noesisRes.totalProbes;
    mNoesis.anchorProbes = noesisRes.anchorIndices.length;
    mNoesis.uncertaintyProbes = noesisRes.uncertaintyTriggeredIndices.length;
    mNoesis.capEstErr =
      (Math.abs(noesisRes.mHat.kappaParam - TARGET_MODEL.m.kappaParam) +
        Math.abs(noesisRes.mHat.kappaProc - TARGET_MODEL.m.kappaProc) +
        Math.abs(noesisRes.mHat.kappaCtx - TARGET_MODEL.m.kappaCtx)) /
      3;
    stats.M_noesis_coevolution.push(mNoesis);

    // --- B2 & B3: Matched probe budget (same probed units as NOESIS) ---
    const matchedObs = [...probeCache.entries()].map(([idx, y]) => ({ idx, y }));
    const pred1D = runScalar1DBaseline(units, TRAIN_MODELS, trainHMat, matchedObs);
    stats.B2_scalar_1d_scaling.push(evalStrategy('B2_scalar_1d_scaling', pred1D, noesisRollouts, 0));

    const predSvd = runBlindSvdRank2Baseline(units, trainHMat, matchedObs);
    stats.B3_unconstrained_svd_r2.push(evalStrategy('B3_unconstrained_svd_r2', predSvd, noesisRollouts, 0));
  }

  // Summarize all 5 methods
  const summary = {};
  for (const m of methods) {
    const arr = stats[m];
    summary[m] = {
      meanTrueUtility: +mean(arr.map((x) => x.trueUtility)).toFixed(4),
      meanOracleUtility: +mean(arr.map((x) => x.oracleUtility)).toFixed(4),
      meanRegret: +mean(arr.map((x) => x.regret)).toFixed(4),
      meanGainCapturedPct: +mean(arr.map((x) => x.gainCapturedPct)).toFixed(2),
      meanSpearman: +mean(arr.map((x) => x.spearman)).toFixed(4),
      meanMae: +mean(arr.map((x) => x.mae)).toFixed(4),
      meanSignAccuracy: +mean(arr.map((x) => x.signAccuracy)).toFixed(4),
      meanReversalPrecision: +mean(arr.map((x) => x.reversalPrecision)).toFixed(4),
      meanReversalRecall: +mean(arr.map((x) => x.reversalRecall)).toFixed(4),
      meanReversalF1: +mean(arr.map((x) => x.reversalF1)).toFixed(4),
      meanHarmfulProceduralKept: +mean(arr.map((x) => x.harmfulProceduralKept)).toFixed(2),
      meanRollouts: +mean(arr.map((x) => x.rollouts)).toFixed(2),
      meanTotalTokens: +mean(arr.map((x) => x.totalTokens)).toFixed(0),
      meanRecalCostPct: +mean(arr.map((x) => x.recalCostPct)).toFixed(2),
      ...(m === 'M_noesis_coevolution'
        ? {
            meanUnitsProbed: +mean(arr.map((x) => x.totalUnitsProbed)).toFixed(2),
            unseenSpearman: mean(arr.map(x => x.unseenRank)),
            unseenReversalF1: mean(arr.map(x => x.unseenF1)),
            meanUncertaintyProbes: +mean(arr.map((x) => x.uncertaintyProbes)).toFixed(2),
            meanCapabilityEstimationMAE: +mean(arr.map((x) => x.capEstErr)).toFixed(4),
          }
        : {}),
    };
  }

  // Scaling-law curves across the 6-model fleet
  const scalingCurves = MODELS.map((mod, mIdx) => ({
    model: mod.name,
    split: mod.split,
    m: mod.m,
    compensatoryMeanH: +mean(classTrajectory.compensatory[mIdx]).toFixed(4),
    proceduralMeanH: +mean(classTrajectory.procedural[mIdx]).toFixed(4),
    environmentalMeanH: +mean(classTrajectory.environmental[mIdx]).toFixed(4),
  }));

  // --- Idiosyncrasy Breakdown Stress Test (Honest Theory Boundary!) ---
  const idioLevels = [0.02, 0.10, 0.25, 0.50, 0.80];
  const breakdownSweep = [];
  for (const idioSd of idioLevels) {
    const rows = [];
    for (let seed = 1; seed <= 20; seed++) {
      const rng = makeRng(9000 + seed * 31 + Math.round(idioSd * 100));
      const { units, edges } = buildLibrary(rng);
      const N = units.length;
      const trueHByModel = MODELS.map((mod) =>
        units.map((u) => mechanisticUnitUtility(u, mod.m) + idioSd * rng.randn())
      );
      const trainHMat = TRAIN_MODELS.map((_, tIdx) =>
        trueHByModel[tIdx].map((h) => h + 0.04 * rng.randn())
      );
      const truePrevH = trueHByModel[1];
      const trueTargetH = trueHByModel[5];
      const fitted = fitCoEvolutionModel(units, TRAIN_MODELS, trainHMat);
      const directProbes = {
        kappaParam: TARGET_MODEL.m.kappaParam,
        kappaProc: TARGET_MODEL.m.kappaProc,
        kappaCtx: TARGET_MODEL.m.kappaCtx,
        kappaCal: TARGET_MODEL.m.kappaCal,
        weight: 2.5,
      };
      // Uncapped adaptive fallback: lets NOESIS honestly buy more probes when idiosyncrasy explodes!
      const resAdaptive = runCrossModelRecalibration({
        fitted,
        units,
        prevModelH: truePrevH,
        probeUnit: (i) => trueTargetH[i] + 0.06 * rng.randn(),
        directProbes,
        nAnchors: 6,
        maxTotalProbes: N, // allow full fallback if idiosyncrasy breaks low-dim manifold
        errorTol: 0.14,
        obsNoiseVar: 0.06 * 0.06,
      });
      // Compare with rigid no-fallback (anchor-only, ignores uncertainty!)
      const resNoFallback = runCrossModelRecalibration({
        fitted,
        units,
        prevModelH: truePrevH,
        probeUnit: (i) => trueTargetH[i] + 0.06 * rng.randn(),
        directProbes,
        nAnchors: 6,
        maxTotalProbes: 6,
        errorTol: 0.14,
        obsNoiseVar: 0.06 * 0.06,
      });
      const accAdapt = evaluateRecalibrationAccuracy(resAdaptive.predictedH, trueTargetH, truePrevH);
      const accRigid = evaluateRecalibrationAccuracy(resNoFallback.predictedH, trueTargetH, truePrevH);
      rows.push({
        idioInflation: resAdaptive.idioInflation,
        adaptiveProbes: resAdaptive.totalProbes,
        adaptiveProbeFrac: resAdaptive.probeFraction,
        adaptiveSignAcc: accAdapt.signAccuracy,
        adaptiveMae: accAdapt.mae,
        rigidSignAcc: accRigid.signAccuracy,
        rigidMae: accRigid.mae,
      });
    }
    breakdownSweep.push({
      idiosyncrasySd: idioSd,
      meanIdioInflationDetected: +mean(rows.map((r) => r.idioInflation)).toFixed(3),
      meanAdaptiveUnitsProbed: +mean(rows.map((r) => r.adaptiveProbes)).toFixed(2),
      meanAdaptiveProbeFracPct: +(mean(rows.map((r) => r.adaptiveProbeFrac)) * 100).toFixed(1),
      adaptiveSignAccuracy: +mean(rows.map((r) => r.adaptiveSignAcc)).toFixed(4),
      adaptiveMae: +mean(rows.map((r) => r.adaptiveMae)).toFixed(4),
      rigidNoFallbackSignAccuracy: +mean(rows.map((r) => r.rigidSignAcc)).toFixed(4),
      rigidNoFallbackMae: +mean(rows.map((r) => r.rigidMae)).toFixed(4),
    });
  }

  // Theoretical sign-reversal thresholds on representative class units
  const exampleThresholds = {
    compensatory_steep: theoreticalSignReversalThreshold({ cls: 'compensatory', a: 1.3, gamma: 1.2, cRed: 0.7, cCtx: 0.1 }),
    procedural_rigid: theoreticalSignReversalThreshold({ cls: 'procedural', b: 1.2, d: 0.4, rRig: 2.1, tau: 0.60, power: 1.35, cCtx: 0.1 }),
    environmental_invariant: theoreticalSignReversalThreshold({ cls: 'environmental', e: 1.2, eta: 0.15, cCtx: 0.08 }),
  };

  const result = {
    experiment: 'phase04_expA_mechanistic_scaling_and_recalibration',
    nSeeds: N_SEEDS,
    nUnits: 48,
    nTrainModels: TRAIN_MODELS.length,
    heldOutModel: TARGET_MODEL.name,
    prevBaselineModel: PREV_MODEL.name,
    scalingCurves,
    exampleThresholds,
    methodComparison: summary,
    idiosyncrasyBreakdownSweep: breakdownSweep,
    gate04Checks: {
      recalCostBelow15Pct: summary.M_noesis_coevolution.meanRecalCostPct < 15.0,
      reversalF1Above085: summary.M_noesis_coevolution.meanReversalF1 >= 0.85,
      spearmanAbove090: summary.M_noesis_coevolution.meanSpearman >= 0.90,
      beatsBlindInheritanceUtility:
        summary.M_noesis_coevolution.meanTrueUtility > summary.B0_inherit_weak_optimal.meanTrueUtility,
      beats1DScalarAblation:
        summary.M_noesis_coevolution.meanRegret < summary.B2_scalar_1d_scaling.meanRegret,
      beatsBlindSvdAblation:
        summary.M_noesis_coevolution.meanRegret < summary.B3_unconstrained_svd_r2.meanRegret,
      honestBreakdownDetected:
        breakdownSweep[breakdownSweep.length - 1].meanAdaptiveUnitsProbed >
        breakdownSweep[0].meanAdaptiveUnitsProbed * 2.0,
    },
  };

  fs.writeFileSync(OUT_PATH, JSON.stringify(result, null, 2));
  console.log('=== Phase 04 Exp A: Mechanistic Scaling & O(log N) Cross-Model Recalibration ===');
  console.log('\n[1] Three-Class Utility Scaling across 6-Model Fleet:');
  console.table(
    scalingCurves.map((r) => ({
      model: r.model,
      split: r.split,
      kp: r.m.kappaParam,
      kr: r.m.kappaProc,
      Compensatory: r.compensatoryMeanH,
      Procedural: r.proceduralMeanH,
      Environmental: r.environmentalMeanH,
    }))
  );
  console.log('\n[2] Held-Out Frontier Model Recalibration (Total Cost Accounting):');
  console.table(summary);
  console.log('\n[3] Idiosyncrasy Breakdown & Adaptive Uncertainty-Triggered Fallback:');
  console.table(breakdownSweep);
  console.log('\nGate 04 Exp A Checks:', result.gate04Checks);
}

runMainExperiment();
