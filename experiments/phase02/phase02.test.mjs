/**
 * NOESIS Phase 02 — Comprehensive Unit & Integration Test Suite
 *
 * Verifies:
 *  1. Exact Mobius transform reconstructs any Boolean function to machine precision
 *  2. Exact-cardinality forgetting curve G(k) produces genuine non-monotonic inverted-U
 *     and satisfies G(N-1) > 0 <=> max_i MEV_i(1) > 0
 *  3. Shell-peeled pairwise surrogate recovers exact structural parameters (h, J) when noise = 0
 *  4. estimateShellAndFit recovers unknown (B_ctx, alpha_ctx) from multi-cardinality probes
 *  5. Experiment A (shell_peeling_forgetting.json): all preregistered checks pass
 *  6. Experiment B (phase00_validation_landscape.json): all preregistered checks pass & test split untouched
 *  7. Experiment C (real_library_crowding_audit.json): complete exploratory real-library audit
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import {
  popcount,
  evaluateDecomposedLandscape,
  exactMobiusSpectrum,
  fitLandscapeSurrogate,
  estimateShellAndFit,
  computeForgettingCurve,
  spearmanRankCorrelation,
} from '../../src/landscape/index.mjs';

test('exactMobiusSpectrum reconstructs every Boolean mask exactly and identifies low-order energy', () => {
  const spec = {
    n: 5,
    u0: 1.2,
    h: [2.0, -1.0, 0.5, 1.5, -0.5],
    pairs: [{ i: 0, j: 1, w: 0.8 }, { i: 2, j: 4, w: -1.1 }],
    triples: [{ i: 0, j: 2, k: 3, w: 0.4 }],
    lengths: [1, 1, 1, 1, 1],
    ctxBudget: 10,
    alphaCtx: 0,
    crowdWeights: [1, 1, 1, 1, 1],
    gammaCrowd: 0,
  };
  const vals = Float64Array.from({ length: 32 }, (_, m) => evaluateDecomposedLandscape(spec, m));
  const mob = exactMobiusSpectrum(vals, 5);

  // Reconstruct every mask from Mobius coefficients
  for (let m = 0; m < 32; m++) {
    let rec = 0;
    for (let s = 0; s < 32; s++) {
      if ((s & m) === s) rec += mob.coeff[s];
    }
    assert(Math.abs(rec - vals[m]) < 1e-11, `Mobius reconstruction failed at mask ${m}`);
  }
  assert(Math.abs(mob.coeff[0] - 1.2) < 1e-11);
  assert(Math.abs(mob.coeff[(1 << 0) | (1 << 1)] - 0.8) < 1e-11);
  assert(Math.abs(mob.coeff[(1 << 0) | (1 << 2) | (1 << 3)] - 0.4) < 1e-11);
  assert(mob.energyByOrder[4] < 1e-20 && mob.energyByOrder[5] < 1e-20);
});

test('computeForgettingCurve captures inverted-U and exact MEV beneficial-forgetting theorem', () => {
  const spec = {
    n: 6,
    u0: 0,
    h: [2.0, 2.0, 2.0, 0.5, 0.5, 0.5],
    pairs: [{ i: 0, j: 1, w: 1.0 }],
    lengths: [1, 1, 1, 1, 1, 1],
    ctxBudget: 3,
    alphaCtx: 1.2,
    crowdWeights: [1, 1, 1, 1, 1, 1],
    gammaCrowd: 0,
  };
  const vals = Float64Array.from({ length: 64 }, (_, m) => evaluateDecomposedLandscape(spec, m));
  const curve = computeForgettingCurve(vals, 6);

  // Optimal retention is interior (k* = 3, f* = 0.5), giving an inverted-U in k
  assert.equal(curve.kStar, 3);
  assert.equal(curve.fStar, 0.5);
  assert(curve.bestByK[3].bestUtility > curve.bestByK[0].bestUtility);
  assert(curve.bestByK[3].bestUtility > curve.bestByK[6].bestUtility);
  // Exact theorem: G(N-1) === max_i MEV_i(1)
  const maxMev = Math.max(...curve.mevFull);
  assert(Math.abs(curve.bestByK[5].gainOverFull - maxMev) < 1e-12);
  assert.equal(curve.beneficialForgettingAtFull, maxMev > 0);
});

test('fitLandscapeSurrogate and estimateShellAndFit recover noiseless ground truth exactly', () => {
  const spec = {
    n: 6,
    u0: 0.7,
    h: [1.2, 0.9, -0.4, 1.5, 0.3, -0.7],
    pairs: [{ i: 0, j: 1, w: 0.9 }, { i: 1, j: 3, w: -0.8 }],
    lengths: [1, 1, 1, 1, 1, 1],
    ctxBudget: 3,
    alphaCtx: 1.0,
    crowdWeights: [1, 1, 1, 1, 1, 1],
    crowdBudget: 0,
    gammaCrowd: 0,
    lambdaCost: 0,
  };
  const allVals = Float64Array.from({ length: 64 }, (_, m) => evaluateDecomposedLandscape(spec, m));
  const obs = [];
  for (let m = 0; m < 64; m++) {
    if (popcount(m) <= 2) obs.push({ mask: m, y: allVals[m] });
  }
  // Add 4 multi-cardinality probes to identify (ctxBudget, alphaCtx)
  for (const pm of [0b000111, 0b001111, 0b011111, 0b111111]) {
    obs.push({ mask: pm, y: allVals[pm] });
  }

  const fit = estimateShellAndFit({
    n: 6,
    observations: obs,
    lengths: spec.lengths,
    crowdWeights: spec.crowdWeights,
    order: 'pairwise',
    ridge: 1e-8,
    ctxBudgetGrid: [2, 3, 4],
    alphaCtxGrid: [0, 0.5, 1.0, 2.0],
    gammaCrowdGrid: [0],
  });
  assert.equal(fit.estimatedShell.ctxBudget, 3);
  assert.equal(fit.estimatedShell.alphaCtx, 1.0);
  for (let m = 0; m < 64; m++) {
    assert(Math.abs(fit.predict(m) - allVals[m]) < 1e-5, `Prediction error at mask ${m}`);
  }
  assert.equal(spearmanRankCorrelation([1, 2, 3, 4], [10, 20, 30, 40]), 1);
});

test('Experiment A (shell_peeling_forgetting.json) passes all preregistered checks', () => {
  const p = new URL('../../results/phase02/shell_peeling_forgetting.json', import.meta.url);
  assert(existsSync(p), 'shell_peeling_forgetting.json must exist');
  const data = JSON.parse(readFileSync(p, 'utf8'));
  for (const [k, v] of Object.entries(data.checks)) {
    assert.equal(v, true, `Experiment A check failed: ${k}`);
  }
});

test('Experiment B (phase00_validation_landscape.json) passes all preregistered checks without touching test split', () => {
  const p = new URL('../../results/phase02/phase00_validation_landscape.json', import.meta.url);
  assert(existsSync(p), 'phase00_validation_landscape.json must exist');
  const data = JSON.parse(readFileSync(p, 'utf8'));
  assert(data.summary.splitUsed.includes('validation_only'));
  for (const [k, v] of Object.entries(data.checks)) {
    assert.equal(v, true, `Experiment B check failed: ${k}`);
  }
});

test('Experiment C (real_library_crowding_audit.json) is complete and records real BioMniBench metrics', () => {
  const p = new URL('../../results/phase02/real_library_crowding_audit.json', import.meta.url);
  assert(existsSync(p), 'real_library_crowding_audit.json must exist');
  const data = JSON.parse(readFileSync(p, 'utf8'));
  assert.equal(data.biomnibenchSelfSelectAudit.nTasks, 23);
  assert.equal(data.biomnibenchSkillHypergraphAudit.nSkills, 23);
  assert(data.biomnibenchSelfSelectAudit.deltaAnonMinusV10 < 0);
  assert(data.biomnibenchSelfSelectAudit.meanSkillsLoadedAnon > data.biomnibenchSelfSelectAudit.meanSkillsLoadedNameLeak);
});
