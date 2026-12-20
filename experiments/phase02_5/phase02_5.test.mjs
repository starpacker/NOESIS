import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const ROOT = '/data/yjh/NOESIS';
const RES_12 = path.join(ROOT, 'results/phase02_5/falsification_tests_1_2.json');
const RES_3 = path.join(ROOT, 'results/phase02_5/falsification_test_3_cross_model.json');

test('Phase 02.5 Test 1: structured domain predicates restore sparsity on real BioMniBench skills', () => {
  const data = JSON.parse(fs.readFileSync(RES_12, 'utf8'));
  const t1 = data.test1;
  assert.equal(t1.nSkills, 23);
  assert.ok(t1.rawLexical.densityGe020 > 0.90, 'raw lexical similarity should be empirically dense');
  assert.ok(t1.structuredPredicates.densityGe010 <= 0.15, 'structured predicates should drop density <= 15%');
  assert.ok(t1.structuredPredicates.densityGe015 <= 0.02, 'structured predicates should drop density@0.15 <= 2%');
  assert.equal(data.checks.test1StructuredPredicatesRestoreSparsity, true);
});

test('Phase 02.5 Test 2: forgetting peak f* survives real Phase 01 judge variance, breaks under super-cliff bias, and is rescued by Sigma quarantine', () => {
  const data = JSON.parse(fs.readFileSync(RES_12, 'utf8'));
  const t2 = data.test2;
  assert.ok(Math.abs(t2.phase01AnchoredParams.realJudgeSdPooled - 0.2393) < 1e-3);
  const unbiased1Rep = t2.stressResults.find((r) => r.name === 'real_qwen_sd_unbiased_1rep');
  const superCliff = t2.stressResults.find((r) => r.name === 'real_qwen_sd_super_cliff_bias_1.60_1rep_BREAKDOWN');
  const rescued = t2.stressResults.find((r) => r.name === 'real_qwen_sd_super_cliff_bias_1.60_plus_Sigma_quarantine');

  assert.ok(unbiased1Rep.peakGainCapturedFrac >= 0.98);
  assert.ok(superCliff.retentionRegret > unbiased1Rep.retentionRegret * 5.0);
  assert.ok(superCliff.unseenMae > unbiased1Rep.unseenMae * 5.0);
  assert.ok(rescued.retentionRegret <= unbiased1Rep.retentionRegret + 1e-6);
  assert.equal(data.checks.test2SurvivesRealJudgeVariance, true);
  assert.equal(data.checks.test2BreaksUnderSuperCliffStyleBias, true);
  assert.equal(data.checks.test2SigmaQuarantineRescuesForecast, true);
});

test('Phase 02.5 Test 3: real 6-model x 54-task imaging-101 matrix shows multi-dimensional separation and low-rank few-shot signal', () => {
  const data = JSON.parse(fs.readFileSync(RES_3, 'utf8'));
  assert.equal(data.n_models, 6);
  assert.ok(data.n_common_tasks >= 50);
  assert.ok(data.svd_spectrum.raw_cum_energy[2] >= 0.80);
  assert.ok(data.plan_stage_continuous_matrix.task_centered_cum_energy[1] >= 0.80);
  assert.ok(Math.abs(data.capability_axis_orthogonality.corr_exec_ok_vs_metric_acc_given_exec) < 0.70);
  assert.ok(Math.abs(data.capability_axis_orthogonality.corr_plan_knowledge_vs_e2e_pass) < 0.70);
  const k10 = data.lomo_few_shot_recalibration.K_10_probes.methods;
  assert.ok(k10.additive_model_plus_task_rank1.roc_auc >= 0.80);
  assert.ok(k10.additive_model_plus_task_rank1.brier < k10.const_model_mean.brier);
  for (const [k, v] of Object.entries(data.checks)) {
    assert.equal(v, true, `Check ${k} must pass`);
  }
});
