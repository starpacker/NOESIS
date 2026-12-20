import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  buildStructuredHypergraph,
  measurementComplexityBounds,
  controlVariateEstimate,
  computeDecisionVoI,
  classifyDecision,
  buildHypergraphProbeSchedule,
} from '../../src/measurement/index.mjs';

const ROOT = '/data/yjh/NOESIS';
const RES_A = path.join(ROOT, 'results/phase03/complexity_and_pareto.json');
const RES_B = path.join(ROOT, 'results/phase03/real_hypergraph_and_val_recovery.json');
const RES_C = path.join(ROOT, 'results/phase03/breakdown_and_bias_stress.json');

test('Phase 03 Unit: buildStructuredHypergraph compresses O(N^2) pairs to sparse structured neighborhood', () => {
  const preds = [
    ['op:a', 'op:shared1'],
    ['op:b', 'op:shared1'],
    ['op:c', 'op:shared2'],
    ['op:d', 'op:shared2'],
    ['op:e'],
  ];
  const h = buildStructuredHypergraph(preds, 0.25);
  assert.equal(h.n, 5);
  assert.equal(h.edgeCount, 2);
  assert.equal(h.dMax, 1);
  assert.ok(h.compressionRatio > 1.8);
});

test('Phase 03 Unit: Theorem 5 sample complexity bounds obey LB <= activeMF < uniformSF and exact bias cliff', () => {
  const margins = [0.8, 0.6, 0.2, -0.25, -0.7];
  const b0 = measurementComplexityBounds({ margins, sigma2: 0.24, biasBound: 0.0, rho: 0.85, probeRatio: 10, alpha: 0.05 });
  assert.equal(b0.identifiable, true);
  assert.ok(b0.infoTheoreticLowerBound <= b0.activeMultiFidelity);
  assert.ok(b0.activeMultiFidelity < b0.activeSingleFidelity);
  assert.ok(b0.activeSingleFidelity < b0.uniformSingleFidelity);
  assert.ok(Math.abs(b0.varianceReductionFactor - (1 - 0.85 * 0.85 * 0.9)) < 1e-9);

  // Bias cliff: B >= deltaMin => non-identifiable (Infinity)
  const bCliff = measurementComplexityBounds({ margins, sigma2: 0.24, biasBound: 0.20, rho: 0.85, probeRatio: 10, alpha: 0.05 });
  assert.equal(bCliff.identifiable, false);
  assert.equal(bCliff.activeMultiFidelity, Infinity);
});

test('Phase 03 Unit: Control Variates unbiasedly remove constant proxy bias & VoI peaks near decision boundary', () => {
  // Even when Fidelity-1 has a huge constant proxy bias (+5.0), Control Variates cancel it identically!
  const pairedFull = [
    { y2: 0.50, y1: 5.50 },
    { y2: 0.70, y1: 5.70 },
    { y2: 0.30, y1: 5.30 },
    { y2: 0.50, y1: 5.50 },
  ];
  const cheapOnly = [5.50, 5.50, 5.50, 5.50, 5.50, 5.50];
  const est = controlVariateEstimate({ pairedFull, cheapOnly, priorAlpha: 1.0, fallbackSigma2: 0.2 });
  assert.ok(Math.abs(est.muHat - 0.50) < 1e-9, `expected 0.50, got ${est.muHat}`);
  assert.ok(est.se < 0.12);

  // VoI strictly higher for boundary unit (mu=0.02) than confident unit (mu=0.80) at same se & cost
  const voiBoundary = computeDecisionVoI({ mu: 0.02, se: 0.20, seNext: 0.14, cost: 2400 });
  const voiConfident = computeDecisionVoI({ mu: 0.80, se: 0.20, seNext: 0.14, cost: 2400 });
  assert.ok(voiBoundary.voiPerCost > voiConfident.voiPerCost * 10);
  assert.equal(classifyDecision({ mu: 0.80, se: 0.10, zCrit: 2.0 }), 'KEEP');
  assert.equal(classifyDecision({ mu: -0.80, se: 0.10, zCrit: 2.0 }), 'FORGET');
  assert.equal(classifyDecision({ mu: 0.05, se: 0.10, zCrit: 2.0 }), 'AMBIGUOUS');

  // Probe schedule includes baseline, singletons, edges, multi-cardinality shell probes, and full mask
  const sched = buildHypergraphProbeSchedule({ n: 6, edges: [{ i: 0, j: 1 }], ctxBudget: 3 });
  assert.ok(sched.includes(0) && sched.includes(63) && sched.includes(3));
});

test('Phase 03 Experiment A: Gate 03 quantitative targets all pass under ledger.mjs Total Cost Accounting', () => {
  const data = JSON.parse(fs.readFileSync(RES_A, 'utf8'));
  const m = data.paretoSummary.M_noesis_mf_voi;
  assert.ok(m.rolloutReductionPct >= 80.0, `rollout reduction ${m.rolloutReductionPct}% < 80%`);
  assert.ok(m.tokenReductionPct >= 70.0, `token reduction ${m.tokenReductionPct}% < 70%`);
  assert.ok(m.decisionAccuracy >= 0.90, `accuracy ${m.decisionAccuracy} < 0.90`);
  assert.ok(m.perfLossPctPts <= 2.0, `perf loss ${m.perfLossPctPts}pp > 2.0pp`);
  assert.equal(m.meanUnsafeKept, 0);
  for (const [k, v] of Object.entries(data.checks)) {
    assert.equal(v, true, `Exp A check ${k} failed`);
  }
});

test('Phase 03 Experiment B: real BioMniBench compression > 5x and Phase 00 validation exact recovery at -79.7% subsets', () => {
  const data = JSON.parse(fs.readFileSync(RES_B, 'utf8'));
  assert.equal(data.part1_real_biomnibench_hypergraph.nSkills, 23);
  assert.ok(data.part1_real_biomnibench_hypergraph.queryReductionPct >= 80.0);
  const sparse = data.part2_phase00_validation_recovery.schedules[0];
  assert.ok(sparse.unseenMae < 1e-4);
  assert.equal(sparse.regret, 0);
  for (const [k, v] of Object.entries(data.checks)) {
    assert.equal(v, true, `Exp B check ${k} failed`);
  }
});

test('Phase 03 Experiment C: graceful unbiased fallback at rho=0 and Sigma rescue at Fidelity-2 bias cliff', () => {
  const data = JSON.parse(fs.readFileSync(RES_C, 'utf8'));
  const r90 = data.rhoCorrelationBreakdown[0];
  const r00 = data.rhoCorrelationBreakdown[data.rhoCorrelationBreakdown.length - 1];
  assert.ok(r00.decisionAccuracy >= 0.95);
  assert.ok(r00.meanRollouts > r90.meanRollouts * 1.4);
  for (const [k, v] of Object.entries(data.checks)) {
    assert.equal(v, true, `Exp C check ${k} failed`);
  }
});
