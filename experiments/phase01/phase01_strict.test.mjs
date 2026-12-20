/**
 * NOESIS Phase 01 — Comprehensive Unit & Integration Test Suite
 *
 * Verifies:
 *  1. Normal CDF / Inverse CDF numerical accuracy
 *  2. Theorem 1: Minimax sign-error lower/upper bound & identifiability cliff (B >= g => R*=0.5, n*=Infinity)
 *  3. Theorem 2: Fixed-sample bias-aware decideFormation() gate (activate / retire / defer / quarantine)
 *  4. Theorem 3 & 4: Coupled finite-library fixed-point solver & exact critical bias thresholds
 *  5. Five formal operators: Extract, Abstract, Consolidate, Compose, Retire
 *     - Algebraic laws: idempotence, commutativity, associativity, domain preservation, budget enforcement
 *  6. Experiment A (closed_loop_ratchet.json): preregistered checks & RMSE / threshold accuracy
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import {
  normalCdf,
  normalInv,
  makeDomain,
  pairedNoiseSd,
  minimaxSignError,
  minimaxSampleComplexity,
  decideFormation,
  predictRatchetEquilibrium,
  extractUnit,
  abstractUnits,
  consolidateUnits,
  composeUnits,
  retireUnit,
} from '../../src/formation/index.mjs';

test('normalCdf and normalInv are accurate inverses across tails and center', () => {
  for (const p of [0.001, 0.01, 0.025, 0.05, 0.25, 0.5, 0.75, 0.95, 0.975, 0.99, 0.999]) {
    const z = normalInv(p);
    const pBack = normalCdf(z);
    assert(Math.abs(pBack - p) < 1e-6, `roundtrip failed at p=${p}: ${pBack}`);
  }
  assert(Math.abs(normalInv(0.975) - 1.9599639845) < 1e-6);
});

test('Theorem 1: minimax sign error exhibits exact identifiability cliff at B >= g', () => {
  assert.equal(minimaxSignError({ margin: 0.5, biasBound: 0.5, sd: 0.2, n: 10000 }), 0.5);
  assert.equal(minimaxSignError({ margin: 0.5, biasBound: 0.8, sd: 0.2, n: 10000 }), 0.5);
  assert.equal(minimaxSampleComplexity({ margin: 0.5, biasBound: 0.5, sd: 0.2, alpha: 0.05 }), Infinity);

  const nReq = minimaxSampleComplexity({ margin: 0.5, biasBound: 0.2, sd: 0.6, alpha: 0.05 });
  assert(Number.isInteger(nReq) && nReq > 0);
  assert(minimaxSignError({ margin: 0.5, biasBound: 0.2, sd: 0.6, n: nReq }) <= 0.05 + 1e-9);
  if (nReq > 1) {
    assert(minimaxSignError({ margin: 0.5, biasBound: 0.2, sd: 0.6, n: nReq - 1 }) > 0.05);
  }
  // Paired correlation reduces effective noise SD
  assert(pairedNoiseSd(1, 0.75) < pairedNoiseSd(1, 0));
});

test('Theorem 2: decideFormation separates activate, retire, defer, and quarantine', () => {
  const mk = (d, n = 40) => Array.from({ length: n }, (_, i) => ({ id: `p${i}`, withUnit: 5 + d, withoutUnit: 5 }));
  assert.equal(decideFormation(mk(0.8), { biasBound: 0.2, sd: 0.5, alpha: 0.05, invariantsPassed: true }).action, 'activate');
  assert.equal(decideFormation(mk(-0.8), { biasBound: 0.2, sd: 0.5, alpha: 0.05, invariantsPassed: true }).action, 'retire');
  assert.equal(decideFormation(mk(0.15), { biasBound: 0.2, sd: 0.5, alpha: 0.05, invariantsPassed: true }).action, 'defer');
  assert.equal(decideFormation(mk(0.8), { biasBound: 0.2, sd: 0.5, alpha: 0.05, invariantsPassed: false }).action, 'quarantine');
  assert.throws(() => decideFormation([...mk(0.8, 2), ...mk(0.8, 2)], { biasBound: 0.1, sd: 0.5, alpha: 0.05, invariantsPassed: true }));
});

test('Theorem 3 & 4: coupled fixed-point satisfies self-consistency equation exactly', () => {
  const cfg = {
    gGood: 0.6, gBad: 0.6, deltaBad: 1.2, deltaGood: 0, sd: 0.5, n: 1, tau: 0,
    qBad: 1, qGood: 1, eta: 0.85, piBad: 0.35, gammaCorrupt: 0.08, gammaFix: 0,
  };
  const eq = predictRatchetEquilibrium(cfg);
  const pProp = (1 - cfg.eta) * cfg.piBad + cfg.eta * (cfg.gammaCorrupt + (1 - cfg.gammaFix - cfg.gammaCorrupt) * eq.pStar);
  const lhs = eq.pStar;
  const rhs = (eq.aBad * pProp) / (eq.aBad * pProp + eq.aGood * (1 - pProp));
  assert(Math.abs(lhs - rhs) < 1e-9, `fixed point residual too large: ${lhs} vs ${rhs}`);

  // At deltaZeroUtility, predicted expected utility must equal 0 within normalCdf approximation precision (< 1.5e-7)
  assert(Number.isFinite(eq.deltaZeroUtility));
  const atZero = predictRatchetEquilibrium({ ...cfg, deltaBad: eq.deltaZeroUtility });
  assert(Math.abs(atZero.expectedUtility) < 1e-6, `expectedUtility at deltaZeroUtility = ${atZero.expectedUtility}`);
});

test('Five formation operators satisfy algebraic & domain-preservation laws', () => {
  const domA = { inputType: 'sinogram', outputType: 'image', invariants: ['finite'], allowedFamilies: ['ct', 'mri', 'pet'] };
  const domB = { inputType: 'image', outputType: 'metrics', invariants: ['nonneg'], allowedFamilies: ['ct', 'mri'] };

  // 1. Extract restricts trigger to Sigma and rejects empty intersection
  const k1 = extractUnit({ id: 'k1', trigger: ['ct', 'mri', 'outside_family'], body: 'fbp()', domain: domA, length: 20, evidenceIds: ['e1'] });
  assert.deepEqual(k1.trigger, ['ct', 'mri']);
  assert.throws(() => extractUnit({ id: 'bad', trigger: ['outside_only'], body: 'x', domain: domA, length: 5 }));

  // 2. Abstract is idempotent and strengthens invariants while intersecting families
  const k1Dup = extractUnit({ id: 'k1b', trigger: ['ct'], body: 'fbp_alt()', domain: { ...domA, invariants: ['finite', 'bounded'], allowedFamilies: ['ct', 'mri'] }, length: 18, evidenceIds: ['e2'] });
  const abs1 = abstractUnits(k1, k1Dup, { id: 'abs1', body: 'fbp_common()', length: 15 });
  assert.deepEqual(abs1.trigger, ['ct']);
  assert.deepEqual(abs1.domain.invariants, ['bounded', 'finite']);
  assert.equal(abs1.status, 'candidate'); // must re-verify
  const absIdem = abstractUnits(abs1, abs1, { id: 'abs1', body: abs1.body, length: abs1.length });
  assert.deepEqual(absIdem.trigger, abs1.trigger);
  assert.deepEqual(absIdem.domain, abs1.domain);

  // 3. Consolidate merges evidence idempotently & commutatively only for identical estimands
  const k1More = extractUnit({ id: 'k1', trigger: ['ct', 'mri'], body: 'fbp()', domain: domA, length: 20, evidenceIds: ['e2', 'e1'] });
  const c12 = consolidateUnits(k1, k1More);
  const c21 = consolidateUnits(k1More, k1);
  assert.deepEqual(c12.evidenceIds, ['e1', 'e2']);
  assert.deepEqual(c12.evidenceIds, c21.evidenceIds);
  assert.throws(() => consolidateUnits(k1, k1Dup)); // different body/trigger rejected

  // 4. Compose checks intermediate type match, context budget, and domain preservation
  const k2 = extractUnit({ id: 'k2', trigger: ['ct', 'mri'], body: 'eval_metrics()', domain: domB, length: 12, evidenceIds: ['e3'] });
  const comp = composeUnits(k1, k2, { id: 'k12', maxContextBudget: 40 });
  assert.equal(comp.domain.inputType, 'sinogram');
  assert.equal(comp.domain.outputType, 'metrics');
  assert.deepEqual(comp.domain.invariants, ['finite', 'nonneg']);
  assert.equal(comp.length, 32);
  assert.throws(() => composeUnits(k2, k1, { id: 'bad_type', maxContextBudget: 40 })); // metrics != sinogram
  assert.throws(() => composeUnits(k1, k2, { id: 'over_budget', maxContextBudget: 25 })); // 32 > 25

  // 5. Retire is idempotent and preserves provenance
  const r1 = retireUnit(k1, 'negative_mev');
  const r2 = retireUnit(r1, 'other');
  assert.equal(r1.status, 'retired');
  assert.strictEqual(r1, r2);
  assert.deepEqual(r1.evidenceIds, ['e1']);
});

test('Experiment A closed-loop results satisfy all preregistered accuracy & breakdown checks', () => {
  const path = new URL('../../results/phase01/closed_loop_ratchet.json', import.meta.url);
  assert(existsSync(path), 'closed_loop_ratchet.json must exist');
  const data = JSON.parse(readFileSync(path, 'utf8'));
  for (const [k, v] of Object.entries(data.checks)) {
    assert.equal(v, true, `Experiment A check failed: ${k}`);
  }
});

test('Experiment B real judge calibration artifact is complete and consistent', () => {
  const path = new URL('../../results/phase01/real_judge_calibration.json', import.meta.url);
  assert(existsSync(path), 'real_judge_calibration.json must exist');
  const data = JSON.parse(readFileSync(path, 'utf8'));
  assert.equal(data.full_corpus_invariant_stats.n_total, 212);
  assert(data.channel_metrics.n_calls_succeeded >= 40);
  assert(data.channel_metrics.fpr_judge_plus_sigma_raw < data.channel_metrics.fpr_judge_only_raw);
  assert(data.channel_metrics.amplification_ratio_with_sigma_raw < data.channel_metrics.amplification_ratio_judge_raw);
  assert(data.cost_ledger.total_tokens > 0 && data.cost_ledger.wall_ms > 0);
});
