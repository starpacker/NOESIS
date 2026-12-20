/**
 * NOESIS Phase 02 — Experiment B: Phase 00 Benchmark Validation (No Test Split Access!)
 *
 * Implements the exact Phase 00 prospective protocol on the public validation split
 * (32 cases across 8 multiplier families; frozen test split in benchmark.lock.json is NEVER touched):
 *  - Train ONLY on masks of size 0, 1, 2 (22 / 64 masks per case)
 *  - Predict ALL unseen high-cardinality masks of size 3, 4, 5, 6 (42 / 64 masks per case)
 *  - Primary contrast: paired difference in MAE (pairwise minus additive), averaged within
 *    multiplier family then across families, with family-level paired bootstrap 95% CI.
 *  - Also evaluates the NOESIS shell-peeled pairwise model (both known shell and CV-estimated
 *    shell from size 0..2 + 3-unit probes, and reports exact retention regret at predicted k*).
 */
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import assert from 'node:assert/strict';
import { generate, utility } from '../../benchmark.mjs';
import {
  popcount,
  fitLandscapeSurrogate,
  estimateShellAndFit,
  computeForgettingCurve,
  evaluatePredictions,
} from '../../src/landscape/index.mjs';

function makeRng(seed) {
  let s = seed >>> 0;
  return () => {
    s = (s + 0x6D2B79F5) >>> 0;
    let x = Math.imul(s ^ (s >>> 15), s | 1);
    x ^= x + Math.imul(x ^ (x >>> 7), x | 61);
    return (((x ^ (x >>> 14)) >>> 0) + 0.5) / 2 ** 32;
  };
}

function bootstrapMeanCi(values, nBoot = 2000, seed = 202602) {
  const rng = makeRng(seed);
  const n = values.length;
  const mean = values.reduce((a, b) => a + b, 0) / n;
  const boots = new Float64Array(nBoot);
  for (let b = 0; b < nBoot; b++) {
    let s = 0;
    for (let i = 0; i < n; i++) s += values[Math.floor(rng() * n)];
    boots[b] = s / n;
  }
  boots.sort();
  return {
    mean: Number(mean.toFixed(5)),
    ci95Low: Number(boots[Math.floor(0.025 * nBoot)].toFixed(5)),
    ci95High: Number(boots[Math.floor(0.975 * nBoot)].toFixed(5)),
  };
}

// Use the private Phase 00 seed ONLY to access train/validation splits; NEVER touch splits.test!
const seed = readFileSync(new URL('../../.evaluation/seed', import.meta.url), 'utf8').trim();
const splits = generate(seed);
const valTasks = splits.validation;
assert.equal(valTasks.length, 32, 'Phase 00 validation split must have 32 tasks');

// Group validation tasks by multiplier family (task.question.a)
const families = new Map();
for (const t of valTasks) {
  const fam = t.question.a;
  if (!families.has(fam)) families.set(fam, []);
  families.get(fam).push(t);
}
assert.equal(families.size, 8, 'Validation split must have 8 disjoint multiplier families');

const n = 6;
const size = 1 << n;
const trainMasks = [];
const unseenMasks = [];
for (let m = 0; m < size; m++) {
  if (popcount(m) <= 2) trainMasks.push(m);
  else unseenMasks.push(m);
}
assert.equal(trainMasks.length, 22);
assert.equal(unseenMasks.length, 42);

// Also test a shell-estimation protocol with 4 multi-cardinality probe masks (sizes 3, 4, 5, 6)
// because a quadratic overload envelope (max(0, k - B_ctx)^2) has 2 unknowns (B_ctx, alpha_ctx)
// and therefore requires probes spanning multiple cardinalities above B_ctx to be uniquely identified!
const overloadProbeMasks = [0b000111, 0b001111, 0b011111, 0b111111]; // 1 mask each of sizes 3, 4, 5, 6
const trainMasksWithProbes = [...trainMasks, ...overloadProbeMasks];
const unseenAfterProbes = unseenMasks.filter(m => !overloadProbeMasks.includes(m));

const knownShell = {
  lengths: [1, 1, 1, 1, 1, 1],
  ctxBudget: 3,
  alphaCtx: 1.0,
  crowdWeights: [1, 1, 1, 1, 1, 1],
  crowdBudget: 0,
  gammaCrowd: 0,
  lambdaCost: 0,
};

const familyMetrics = {
  additive: { mae: [], regret: [], kErr: [] },
  pairwiseNoShell: { mae: [], regret: [], kErr: [] },
  peeledAdditive: { mae: [], regret: [], kErr: [] },
  peeledPairwiseKnownShell: { mae: [], regret: [], kErr: [] },
  peeledPairwiseEstimatedShell: { mae: [], regret: [], kErr: [] },
  pairedDiffPairwiseMinusAdditive: [],
  pairedDiffPeeledPairwiseMinusPeeledAdditive: [],
};

for (const [fam, tasks] of families.entries()) {
  const fAcc = {
    addMae: [], pwMae: [], pAddMae: [], pPwMae: [], estPwMae: [],
    addReg: [], pwReg: [], pAddReg: [], pPwReg: [], estPwReg: [],
    addKErr: [], pwKErr: [], pAddKErr: [], pPwKErr: [], estPwKErr: [],
    diffPwAdd: [], diffPeeled: [],
  };

  for (const task of tasks) {
    const allTruth = Float64Array.from({ length: size }, (_, m) => utility(task, m));
    const trueCurve = computeForgettingCurve(allTruth, n);
    const trainObs = trainMasks.map(m => ({ mask: m, y: allTruth[m] }));
    const trainObsProbes = trainMasksWithProbes.map(m => ({ mask: m, y: allTruth[m] }));

    const mAdd = fitLandscapeSurrogate({ n, observations: trainObs, order: 'additive', shell: null, ridge: 1e-6 });
    const mPw = fitLandscapeSurrogate({ n, observations: trainObs, order: 'pairwise', shell: null, ridge: 1e-6 });
    const mPAdd = fitLandscapeSurrogate({ n, observations: trainObs, order: 'additive', shell: knownShell, ridge: 1e-6 });
    const mPPw = fitLandscapeSurrogate({ n, observations: trainObs, order: 'pairwise', shell: knownShell, ridge: 1e-6 });
    const mEst = estimateShellAndFit({
      n,
      observations: trainObsProbes,
      lengths: [1, 1, 1, 1, 1, 1],
      crowdWeights: [1, 1, 1, 1, 1, 1],
      order: 'pairwise',
      ridge: 1e-6,
      ctxBudgetGrid: [2, 3, 4],
      alphaCtxGrid: [0.0, 0.5, 1.0, 2.0],
      gammaCrowdGrid: [0.0],
    });

    const evalModel = (model, evalMasks) => {
      const predAll = Float64Array.from({ length: size }, (_, m) => model.predict(m));
      const predCurve = computeForgettingCurve(predAll, n);
      const pickedMask = predCurve.bestByK[predCurve.kStar].bestMask;
      const regret = trueCurve.maxUtility - allTruth[pickedMask];
      const kErr = Math.abs(predCurve.kStar - trueCurve.kStar);
      const ev = evaluatePredictions(evalMasks.map(m => allTruth[m]), evalMasks.map(m => predAll[m]));
      return { mae: ev.mae, regret, kErr };
    };

    const eAdd = evalModel(mAdd, unseenMasks);
    const ePw = evalModel(mPw, unseenMasks);
    const ePAdd = evalModel(mPAdd, unseenMasks);
    const ePPw = evalModel(mPPw, unseenMasks);
    const eEst = evalModel(mEst, unseenAfterProbes);

    fAcc.addMae.push(eAdd.mae); fAcc.addReg.push(eAdd.regret); fAcc.addKErr.push(eAdd.kErr);
    fAcc.pwMae.push(ePw.mae); fAcc.pwReg.push(ePw.regret); fAcc.pwKErr.push(ePw.kErr);
    fAcc.pAddMae.push(ePAdd.mae); fAcc.pAddReg.push(ePAdd.regret); fAcc.pAddKErr.push(ePAdd.kErr);
    fAcc.pPwMae.push(ePPw.mae); fAcc.pPwReg.push(ePPw.regret); fAcc.pPwKErr.push(ePPw.kErr);
    fAcc.estPwMae.push(eEst.mae); fAcc.estPwReg.push(eEst.regret); fAcc.estPwKErr.push(eEst.kErr);
    fAcc.diffPwAdd.push(ePw.mae - eAdd.mae);
    fAcc.diffPeeled.push(ePPw.mae - ePAdd.mae);
  }

  const avg = arr => arr.reduce((a, b) => a + b, 0) / arr.length;
  familyMetrics.additive.mae.push(avg(fAcc.addMae));
  familyMetrics.additive.regret.push(avg(fAcc.addReg));
  familyMetrics.additive.kErr.push(avg(fAcc.addKErr));

  familyMetrics.pairwiseNoShell.mae.push(avg(fAcc.pwMae));
  familyMetrics.pairwiseNoShell.regret.push(avg(fAcc.pwReg));
  familyMetrics.pairwiseNoShell.kErr.push(avg(fAcc.pwKErr));

  familyMetrics.peeledAdditive.mae.push(avg(fAcc.pAddMae));
  familyMetrics.peeledAdditive.regret.push(avg(fAcc.pAddReg));
  familyMetrics.peeledAdditive.kErr.push(avg(fAcc.pAddKErr));

  familyMetrics.peeledPairwiseKnownShell.mae.push(avg(fAcc.pPwMae));
  familyMetrics.peeledPairwiseKnownShell.regret.push(avg(fAcc.pPwReg));
  familyMetrics.peeledPairwiseKnownShell.kErr.push(avg(fAcc.pPwKErr));

  familyMetrics.peeledPairwiseEstimatedShell.mae.push(avg(fAcc.estPwMae));
  familyMetrics.peeledPairwiseEstimatedShell.regret.push(avg(fAcc.estPwReg));
  familyMetrics.peeledPairwiseEstimatedShell.kErr.push(avg(fAcc.estPwKErr));

  familyMetrics.pairedDiffPairwiseMinusAdditive.push(avg(fAcc.diffPwAdd));
  familyMetrics.pairedDiffPeeledPairwiseMinusPeeledAdditive.push(avg(fAcc.diffPeeled));
}

const summary = {
  splitUsed: 'validation_only (frozen test split untouched)',
  nFamilies: families.size,
  nTasks: valTasks.length,
  trainMasksCardinalityLe2: trainMasks.length,
  unseenMasksCardinalityGe3: unseenMasks.length,
  models: {
    additive_no_shell: {
      mae: bootstrapMeanCi(familyMetrics.additive.mae),
      regret: bootstrapMeanCi(familyMetrics.additive.regret),
      kStarErr: bootstrapMeanCi(familyMetrics.additive.kErr),
    },
    pairwise_no_shell: {
      mae: bootstrapMeanCi(familyMetrics.pairwiseNoShell.mae),
      regret: bootstrapMeanCi(familyMetrics.pairwiseNoShell.regret),
      kStarErr: bootstrapMeanCi(familyMetrics.pairwiseNoShell.kErr),
    },
    peeled_additive: {
      mae: bootstrapMeanCi(familyMetrics.peeledAdditive.mae),
      regret: bootstrapMeanCi(familyMetrics.peeledAdditive.regret),
      kStarErr: bootstrapMeanCi(familyMetrics.peeledAdditive.kErr),
    },
    peeled_pairwise_known_shell: {
      mae: bootstrapMeanCi(familyMetrics.peeledPairwiseKnownShell.mae),
      regret: bootstrapMeanCi(familyMetrics.peeledPairwiseKnownShell.regret),
      kStarErr: bootstrapMeanCi(familyMetrics.peeledPairwiseKnownShell.kErr),
    },
    peeled_pairwise_cv_estimated_shell_with_4_probes: {
      mae: bootstrapMeanCi(familyMetrics.peeledPairwiseEstimatedShell.mae),
      regret: bootstrapMeanCi(familyMetrics.peeledPairwiseEstimatedShell.regret),
      kStarErr: bootstrapMeanCi(familyMetrics.peeledPairwiseEstimatedShell.kErr),
    },
  },
  primaryContrasts: {
    noShell_pairwiseMinusAdditive_mae: bootstrapMeanCi(familyMetrics.pairedDiffPairwiseMinusAdditive),
    peeled_pairwiseMinusAdditive_mae: bootstrapMeanCi(familyMetrics.pairedDiffPeeledPairwiseMinusPeeledAdditive),
  },
};

const checks = {
  // Without shell peeling, sizes 0..2 cannot observe the size > 3 overload cliff -> large MAE & regret
  noShellFailsToPredictOverloadCliff: summary.models.additive_no_shell.mae.mean > 1.0 && summary.models.pairwise_no_shell.mae.mean > 1.0,
  // With shell peeling, pairwise beats additive with 95% CI strictly below zero and achieves near-zero error
  peeledPairwiseStrictlyBeatsPeeledAdditive: summary.primaryContrasts.peeled_pairwiseMinusAdditive_mae.ci95High < 0,
  peeledPairwiseExactRecovery: summary.models.peeled_pairwise_known_shell.mae.mean < 1e-4 && summary.models.peeled_pairwise_known_shell.regret.mean < 1e-4,
  // Without oracle shell parameters, just 4 size-4 probes let CV estimate the shell accurately!
  cvEstimatedShellRecoversLandscape: summary.models.peeled_pairwise_cv_estimated_shell_with_4_probes.mae.mean < 1e-4 && summary.models.peeled_pairwise_cv_estimated_shell_with_4_probes.regret.mean < 1e-4,
};

mkdirSync(new URL('../../results/phase02', import.meta.url), { recursive: true });
writeFileSync(
  new URL('../../results/phase02/phase00_validation_landscape.json', import.meta.url),
  JSON.stringify({ experiment: 'phase02_phase00_validation_landscape', summary, checks }, null, 2) + '\n',
);

console.log('=== Phase 02 Experiment B: Phase 00 Validation Split ===');
console.log(JSON.stringify(summary, null, 2));
console.log('Checks:', checks);

for (const [k, v] of Object.entries(checks)) {
  if (!v) {
    console.error(`FAILED CHECK: ${k}`);
    process.exit(1);
  }
}
