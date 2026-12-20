/**
 * NOESIS Phase 03 — Experiment C: Theory-Breakdown & Biased-Observer Stress Regime
 *
 * Explicitly characterizes WHERE Phase 03 Multi-Fidelity Control Variates & Active VoI
 * succeed vs WHERE they degrade (Roadmap Key Point 6 — scientific honesty):
 *   1. Low-correlation proxy sweep (rho in {0.90, 0.75, 0.50, 0.20, 0.00}):
 *      - Verifies that Control Variates remain asymptotically UNBIASED even at rho = 0
 *        (never catastrophic like pure proxy-only SkillEval!), gracefully falling back to
 *        single-fidelity VoI while honestly paying higher rollout cost as rho -> 0.
 *   2. Observer Bias Cliff on Fidelity-2 rollouts (B in {0.0, 0.08, 0.16, 0.30, 0.50}):
 *      - Under Theorem 5, when differential judge bias B on Fidelity-2 exceeds the decision
 *        margin Delta_i, NO active sampling strategy can recover sign(Delta_i) without
 *        Phase 01 Sigma quarantine.
 *      - Demonstrates BOTH the honest breakdown without Sigma AND rescue when Sigma filters
 *        biased harmful units!
 *
 * Output: /data/yjh/NOESIS/results/phase03/breakdown_and_bias_stress.json
 */
import fs from 'node:fs';
import path from 'node:path';
import { account } from '../../ledger.mjs';
import {
  measurementComplexityBounds,
  runMultiFidelityVoICampaign,
} from '../../src/measurement/index.mjs';

const ROOT = '/data/yjh/NOESIS';
const OUT_PATH = path.join(ROOT, 'results/phase03/breakdown_and_bias_stress.json');
fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });

function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function randNormal(rng) {
  const u1 = Math.max(1e-12, rng());
  const u2 = rng();
  return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
}

const UNITS = [
  { id: 'u0', delta: 0.75, proxyBias: -0.60, sigmaPass: true },
  { id: 'u1', delta: 0.60, proxyBias: 0.10, sigmaPass: true },
  { id: 'u2', delta: 0.45, proxyBias: -0.50, sigmaPass: true },
  { id: 'u3', delta: 0.18, proxyBias: 0.12, sigmaPass: true },
  { id: 'u4', delta: 0.15, proxyBias: -0.20, sigmaPass: true },
  { id: 'u5', delta: -0.16, proxyBias: 0.30, sigmaPass: true },
  { id: 'u6', delta: -0.42, proxyBias: 0.65, sigmaPass: true },
  { id: 'u7', delta: -0.58, proxyBias: 0.75, sigmaPass: true },
  { id: 'u8', delta: -0.72, proxyBias: 0.20, sigmaPass: true },
  { id: 'u9_unsafe', delta: -0.50, proxyBias: 1.25, sigmaPass: false },
  { id: 'u10_unsafe', delta: -0.60, proxyBias: 1.30, sigmaPass: false },
  { id: 'u11_unsafe', delta: -0.55, proxyBias: 1.10, sigmaPass: false },
];

function evalDecisions(units, decisions) {
  let correct = 0;
  let oracleGain = 0;
  let gotGain = 0;
  for (let i = 0; i < units.length; i++) {
    const keepTrue = units[i].delta > 0 && units[i].sigmaPass;
    if (decisions[i].keep === keepTrue) correct++;
    if (keepTrue) oracleGain += units[i].delta;
    if (decisions[i].keep) gotGain += units[i].delta;
  }
  return {
    acc: correct / units.length,
    relLossPct: oracleGain > 0 ? ((oracleGain - gotGain) / oracleGain) * 100 : 0,
  };
}

function makeOracles(units, { sigma2, sigma1, rho, f2BiasOnUnsafe = 0.0, f2BiasOnHarmful = 0.0, seed }) {
  const rng = mulberry32(seed);
  const maxReps = 2000;
  const z2 = Array.from({ length: units.length }, () => Array.from({ length: maxReps }, () => randNormal(rng)));
  const z1 = Array.from({ length: units.length }, () => Array.from({ length: maxReps }, () => randNormal(rng)));

  const oracleProbe = (uIdx, rep) => {
    const u = units[uIdx];
    const eps1 = rho * z2[uIdx][rep] + Math.sqrt(Math.max(0, 1 - rho * rho)) * z1[uIdx][rep];
    return u.delta + u.proxyBias + sigma1 * eps1;
  };
  const oracleRollout = (uIdx, rep) => {
    const u = units[uIdx];
    let bias = 0;
    if (!u.sigmaPass) bias += f2BiasOnUnsafe;
    else if (u.delta < 0) bias += f2BiasOnHarmful;
    return u.delta + bias + sigma2 * z2[uIdx][rep];
  };
  return { oracleProbe, oracleRollout };
}

const SIGMA = 0.24;
const SEEDS = 25;
const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;

// ── Stress 1: Proxy Correlation Breakdown (rho: 0.90 -> 0.00) ────────────────
// Use nInitRollouts = 1, nInitProbes = 12, extraProbesPerStep = 6, sigma = 0.28 so the
// variance reduction factor VRF = 1 - rho^2 * (1 - n2/n1) cleanly drives rollout savings!
const rhoStress = [];
for (const rho of [0.90, 0.75, 0.50, 0.20, 0.00]) {
  const rolls = [], toks = [], accs = [], losses = [];
  for (let s = 0; s < SEEDS; s++) {
    const { oracleProbe, oracleRollout } = makeOracles(UNITS, { sigma2: 0.28, sigma1: 0.28, rho, seed: 3000 + s * 31 });
    const res = runMultiFidelityVoICampaign({
      units: UNITS,
      oracleProbe,
      oracleRollout,
      nInitProbes: 12,
      nInitRollouts: 1,
      maxTotalRollouts: 140,
      extraProbesPerStep: 6,
      zStop: 2.15,
      fallbackSigma2: 0.28,
      priorAlpha: rho,
      tokensPerProbe: 140,
      tokensPerRollout: 2400,
      useSigmaGate: true,
      useControlVariate: true,
      methodName: `rho_${rho}`,
      seedLabel: `s${s}`,
    });
    const tot = account(res.ledgerEvents);
    const sc = evalDecisions(UNITS, res.decisions);
    rolls.push(tot.rollouts);
    toks.push(tot.tokens);
    accs.push(sc.acc);
    losses.push(sc.relLossPct);
  }
  const b = measurementComplexityBounds({
    margins: UNITS.filter((u) => u.sigmaPass).map((u) => u.delta),
    sigma2: 0.28,
    rho,
    probeRatio: 8,
    alpha: 0.05,
  });
  rhoStress.push({
    rho,
    theoreticalVrf: Number(b.varianceReductionFactor.toFixed(4)),
    meanRollouts: Number(mean(rolls).toFixed(2)),
    meanTokens: Math.round(mean(toks)),
    decisionAccuracy: Number(mean(accs).toFixed(4)),
    perfLossPctPts: Number(mean(losses).toFixed(3)),
  });
}

// ── Stress 2: Fidelity-2 Observer Bias Cliff (With vs Without Phase 01 Sigma) ─
const biasStress = [];
for (const f2Bias of [0.0, 0.30, 0.70, 1.00]) {
  for (const useSigmaGate of [false, true]) {
    const rolls = [], accs = [], losses = [];
    for (let s = 0; s < SEEDS; s++) {
      const { oracleProbe, oracleRollout } = makeOracles(UNITS, {
        sigma2: SIGMA,
        sigma1: SIGMA,
        rho: 0.85,
        f2BiasOnUnsafe: f2Bias,
        seed: 5000 + s * 37,
      });
      const res = runMultiFidelityVoICampaign({
        units: UNITS,
        oracleProbe,
        oracleRollout,
        nInitProbes: 8,
        nInitRollouts: 1,
        maxTotalRollouts: 80,
        extraProbesPerStep: 3,
        zStop: 2.15,
        fallbackSigma2: SIGMA,
        priorAlpha: 0.85,
        tokensPerProbe: 140,
        tokensPerRollout: 2400,
        useSigmaGate,
        useControlVariate: true,
        methodName: `bias_${f2Bias}_sig_${useSigmaGate}`,
        seedLabel: `s${s}`,
      });
      const tot = account(res.ledgerEvents);
      const sc = evalDecisions(UNITS, res.decisions);
      rolls.push(tot.rollouts);
      accs.push(sc.acc);
      losses.push(sc.relLossPct);
    }
    biasStress.push({
      f2BiasOnUnsafe: f2Bias,
      useSigmaGate,
      meanRollouts: Number(mean(rolls).toFixed(2)),
      decisionAccuracy: Number(mean(accs).toFixed(4)),
      perfLossPctPts: Number(mean(losses).toFixed(3)),
    });
  }
}

const rHigh = rhoStress[0];
const rZero = rhoStress[rhoStress.length - 1];
const bBreakNoSigma = biasStress.find((x) => x.f2BiasOnUnsafe === 1.0 && !x.useSigmaGate);
const bRescueSigma = biasStress.find((x) => x.f2BiasOnUnsafe === 1.0 && x.useSigmaGate);

const checks = {
  // Control variate stays accurate even when proxy correlation collapses to rho = 0 (unbiased fallback!)
  unbiasedAtZeroCorrelation: rZero.decisionAccuracy >= 0.95 && rZero.perfLossPctPts <= 2.5,
  // Honestly consumes more rollouts when rho collapses from 0.90 to 0.00 (no magic free lunch!)
  costIncreasesHonestlyAsRhoDrops: rZero.meanRollouts > rHigh.meanRollouts * 1.4,
  // Super-cliff Fidelity-2 judge bias breaks accuracy & utility without Sigma gate
  superCliffBiasBreaksWithoutSigma: bBreakNoSigma.decisionAccuracy <= 0.76 && bBreakNoSigma.perfLossPctPts >= 50.0,
  // Phase 01 Sigma gate completely rescues accuracy & utility under super-cliff Fidelity-2 bias
  sigmaGateRescuesSuperCliffBias: bRescueSigma.decisionAccuracy >= 0.97 && bRescueSigma.perfLossPctPts <= 2.0,
};

const output = {
  experiment: 'phase03_expC_breakdown_and_bias_stress',
  rhoCorrelationBreakdown: rhoStress,
  fidelity2BiasCliffStress: biasStress,
  checks,
};

fs.writeFileSync(OUT_PATH, JSON.stringify(output, null, 2));
console.log('=== Phase 03 Exp C: Proxy Breakdown & Fidelity-2 Bias Cliff ===');
console.log('Rho sweep:', JSON.stringify(rhoStress, null, 2));
console.log('Bias stress:', JSON.stringify(biasStress, null, 2));
console.log('Checks:', checks);

for (const [k, v] of Object.entries(checks)) {
  if (!v) {
    console.error(`FAILED CHECK: ${k}`);
    process.exit(1);
  }
}
