import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {
  mechanisticUnitUtility,
  theoreticalSignReversalThreshold,
  fitCoEvolutionModel,
  runCrossModelRecalibration,
  evaluateRecalibrationAccuracy,
  interactionTopologyInvariance,
} from '../../src/coevolution/index.mjs';

test('Phase 04 Theorem 7: three knowledge classes exhibit distinct scaling & sign-reversal regimes', () => {
  const comp = { cls: 'compensatory', a: 1.3, gamma: 1.2, cRed: 0.7, cCtx: 0.08 };
  const proc = { cls: 'procedural', b: 1.2, d: 0.4, rRig: 2.2, tau: 0.58, power: 1.35, cCtx: 0.08 };
  const env = { cls: 'environmental', e: 1.25, eta: 0.15, cCtx: 0.08 };

  const weak = { kappaParam: 0.25, kappaProc: 0.25, kappaCtx: 0.4, kappaCal: 0.6 };
  const mid = { kappaParam: 0.50, kappaProc: 0.50, kappaCtx: 0.6, kappaCal: 0.75 };
  const frontier = { kappaParam: 0.92, kappaProc: 0.92, kappaCtx: 0.92, kappaCal: 0.95 };

  // Compensatory: monotonically decreases & flips negative on frontier
  assert.ok(mechanisticUnitUtility(comp, weak) > mechanisticUnitUtility(comp, mid));
  assert.ok(mechanisticUnitUtility(comp, weak) > 0 && mechanisticUnitUtility(comp, frontier) < 0);

  // Procedural: inverted-U peak near mid, flips strongly negative on frontier
  assert.ok(mechanisticUnitUtility(proc, mid) > mechanisticUnitUtility(proc, weak));
  assert.ok(mechanisticUnitUtility(proc, mid) > 0 && mechanisticUnitUtility(proc, frontier) < 0);

  // Environmental: stays positive across all generations (irreducible invariant)
  assert.ok(mechanisticUnitUtility(env, weak) > 0.5);
  assert.ok(mechanisticUnitUtility(env, frontier) > 0.8);

  const thComp = theoreticalSignReversalThreshold(comp);
  const thProc = theoreticalSignReversalThreshold(proc);
  const thEnv = theoreticalSignReversalThreshold(env);
  assert.equal(thComp.reverses, true);
  assert.equal(thProc.reverses, true);
  assert.equal(thEnv.reverses, false);
});

test('Phase 04 Theorem 8: O(log N) recalibration recovers unseen frontier utilities & sign reversals', () => {
  const trainModels = [
    { name: 'm1', m: { kappaParam: 0.25, kappaProc: 0.25, kappaCtx: 0.30, kappaCal: 0.60 } },
    { name: 'm2', m: { kappaParam: 0.50, kappaProc: 0.48, kappaCtx: 0.50, kappaCal: 0.70 } },
    { name: 'm3', m: { kappaParam: 0.45, kappaProc: 0.72, kappaCtx: 0.60, kappaCal: 0.75 } },
    { name: 'm4', m: { kappaParam: 0.78, kappaProc: 0.42, kappaCtx: 0.65, kappaCal: 0.78 } },
    { name: 'm5', m: { kappaParam: 0.72, kappaProc: 0.74, kappaCtx: 0.75, kappaCal: 0.85 } },
  ];
  const frontier = { kappaParam: 0.90, kappaProc: 0.91, kappaCtx: 0.90, kappaCal: 0.94 };
  const units = [];
  for (let i = 0; i < 8; i++) units.push({ id: `c${i}`, cls: 'compensatory', a: 1.2, gamma: 1.2, cRed: 0.65, cCtx: 0.08 });
  for (let i = 0; i < 8; i++) units.push({ id: `p${i}`, cls: 'procedural', b: 1.2, d: 0.35, rRig: 2.1, tau: 0.58, power: 1.35, cCtx: 0.08 });
  for (let i = 0; i < 8; i++) units.push({ id: `e${i}`, cls: 'environmental', e: 1.2, eta: 0.15, cCtx: 0.08 });

  const trainHMat = trainModels.map((tm) => units.map((u) => mechanisticUnitUtility(u, tm.m)));
  const prevH = trainHMat[1];
  const trueTargetH = units.map((u) => mechanisticUnitUtility(u, frontier));

  const fitted = fitCoEvolutionModel(units, trainModels, trainHMat);
  const res = runCrossModelRecalibration({
    fitted,
    units,
    prevModelH: prevH,
    probeUnit: (i) => trueTargetH[i],
    directProbes: { ...frontier, weight: 2.0 },
    nAnchors: 5,
    maxTotalProbes: 8,
    errorTol: 0.12,
  });

  const metrics = evaluateRecalibrationAccuracy(res.predictedH, trueTargetH, prevH);
  assert.ok(metrics.spearman > 0.95, `expected Spearman > 0.95, got ${metrics.spearman}`);
  assert.ok(metrics.reversalF1 > 0.95, `expected reversal F1 > 0.95, got ${metrics.reversalF1}`);
  assert.ok(res.totalProbes <= 8);
  const gated = runCrossModelRecalibration({fitted, units: units.map((u,i) => ({...u, sigmaPass:i === 7})),
    maxTotalProbes:1, probeUnit(i) { assert.equal(i,7); return 1; }});
  assert.deepEqual(gated.anchorIndices,[7]);
  assert.equal(gated.totalProbes,1);
  assert.equal(runCrossModelRecalibration({fitted,units,maxTotalProbes:0,probeUnit:assert.fail}).totalProbes,0);

  const topo = interactionTopologyInvariance(
    [{ i: 0, j: 1, J: 0.3 }, { i: 2, j: 3, J: -0.25 }],
    [{ i: 0, j: 1, J: 0.28 }, { i: 2, j: 3, J: -0.30 }]
  );
  assert.equal(topo.signAgreement, 1.0);
});

test('Phase 04 Experiment A artifact satisfies all Gate 04 criteria (<15% cost, sign-reversal F1, beats ablations)', () => {
  const data = JSON.parse(fs.readFileSync('/data/yjh/NOESIS/results/phase04/expA_scaling_and_recalibration.json', 'utf8'));
  const checks = data.gate04Checks;
  for (const [k, v] of Object.entries(checks)) {
    assert.equal(v, true, `Exp A Gate 04 check failed: ${k}`);
  }
  const noesis = data.methodComparison.M_noesis_coevolution;
  const b0 = data.methodComparison.B0_inherit_weak_optimal;
  assert.ok(noesis.meanRecalCostPct < 15.0, `cost ${noesis.meanRecalCostPct}% >= 15%`);
  assert.ok(noesis.meanReversalF1 >= 0.95, `reversal F1 ${noesis.meanReversalF1} < 0.95`);
  assert.equal(noesis.meanHarmfulProceduralKept, 0);
  assert.ok(b0.meanTrueUtility < 0 && noesis.meanTrueUtility > 19.0);
});

test('Phase 04 Experiment B artifact satisfies Gate 04 on real 6-frontier-model imaging-101 LOMO', () => {
  const data = JSON.parse(fs.readFileSync('/data/yjh/NOESIS/results/phase04/expB_real_imaging101_lomo.json', 'utf8'));
  assert.equal(data.n_models, 6);
  assert.equal(data.n_common_function_modules, 70);
  assert.equal(data.n_common_e2e_tasks, 54);
  for (const [k, v] of Object.entries(data.gate04Checks)) {
    assert.equal(v, true, `Exp B Gate 04 check failed: ${k}`);
  }
});

test('Phase 04 C: unmatched controls cannot identify reversals', () => {
  const data = JSON.parse(fs.readFileSync('/data/yjh/NOESIS/results/phase04/expC_real_autoskill_cross_model.json', 'utf8'));
  assert.equal(data.n_pairs, 37);
  assert.notEqual(data.treated_model,data.control_model);
  assert.equal(data.paired_frontier_effect_identifiable,false);
  assert.equal(data.reversal_count,null);
});
