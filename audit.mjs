import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { writeFileSync } from 'node:fs';

const revision = 'ccfe1669d3a9f461c20acc445eeabcbada6cc9f9';
const repo = process.argv[2] ?? '../AutoSkill_work';
const git = (...args) => execFileSync('git', ['-C', repo, ...args], {encoding: 'utf8'});
const inputs = {};
function read(file) {
  const ref = `${revision}:rebuttal_results/${file}`;
  inputs[file] = git('rev-parse', ref).trim();
  return git('show', ref);
}
const json = name => JSON.parse(read(`rebuttal_data/arm_${name}.json`));
const sum = xs => xs.reduce((a,b) => a+b, 0);
const mean = xs => xs.length ? sum(xs)/xs.length : null;
const round = x => x === null ? null : Number(x.toFixed(6));
function index(rows, key) {
  const map = new Map(rows.map(r => [key(r), r]));
  assert.equal(map.size, rows.length, 'duplicate key');
  return map;
}

// Replay A5_arm_comparison.py independently, checking every cell before pairing.
const aligned = json('aligned_comparison');
const key = r => JSON.stringify([r.source, r.target]);
const pairs = index(aligned.pairs, key);
const sources = new Set(aligned.pairs.map(r => r.source));
const targets = new Set(aligned.pairs.map(r => r.target));
const transfer = {};
for (const arm of ['full','shorten','pruned','pruned_raw']) {
  const raw = index(json(`${arm}_rewards`).pairs, key);
  assert.deepEqual(new Set(raw.keys()), new Set(pairs.keys()));
  const scores = [], deltas = [];
  for (const [id, row] of pairs) {
    assert(row.source && row.target && row.source !== row.target);
    const r = raw.get(id);
    const values = ('reward' in r ? [r.reward] : r.rewards).filter(x => x !== null);
    assert(values.length && values.every(x => Number.isFinite(x) && x >= 0 && x <= 1));
    const score = mean(values);
    assert(Number.isFinite(row[arm]) && Math.abs(score-row[arm]) < 1e-9, `${id}: ${arm}`);
    scores.push(score);
    deltas.push(score-row.full);
  }
  assert.equal(scores.length, aligned.summary[arm].n);
  assert.equal(Number(mean(scores).toFixed(4)), aligned.summary[arm].avg_reward);
  transfer[arm] = {mean: round(mean(scores)), deltaVsFull: round(mean(deltas)),
    wins: deltas.filter(d => d>0).length, losses: deltas.filter(d => d<0).length,
    ties: deltas.filter(d => d===0).length};
}

// These two pinned CSVs have unquoted fields. Reject schema drift rather than misparse it.
function csv(name) {
  const text = read(`new_ablations/pruning_ablation_${name}.csv`).trimEnd();
  assert(!text.includes('"'));
  const [header,...rows] = text.split(/\r?\n/).map(line => line.split(','));
  return rows.map(fields => {
    assert.equal(fields.length, header.length);
    return Object.fromEntries(header.map((h,i) => [h,fields[i]]));
  });
}
const rows = csv('raw');
const tasks = [...new Set(rows.map(r => r.task))];
const arms = ['E1','E2','E3','E4'];
const runs = index(rows, r => `${r.arm}:${r.task}`);
assert.equal(runs.size, tasks.length*arms.length);
const run = (arm,t) => runs.get(`${arm}:${t}`);
const complete = r => r.status === 'completed_all_candidates';
const common = tasks.filter(t => arms.every(a => complete(run(a,t))));
const summary = index(csv('summary'), r => r.arm);
const pruning = {};
for (const arm of arms) {
  const all = tasks.map(t => run(arm,t));
  const counts = all.map(r => {
    assert(/^\d+$/.test(r.evaluations));
    return Number(r.evaluations);
  });
  const metrics = {n_tasks: all.length, completed: all.filter(complete).length,
    baseline_failed: all.filter(r => r.status === 'baseline_failed').length,
    timeout: all.filter(r => r.status === 'timeout').length, total_evals: sum(counts)};
  for (const [k,v] of Object.entries(metrics)) assert.equal(v, Number(summary.get(arm)[k]), `${arm}:${k}`);
  pruning[arm] = {...metrics, evalsPerTask: mean(counts),
    evalsPerCommonTask: round(mean(common.map(t => Number(run(arm,t).evaluations)))),
    tokens: null, wallSeconds: null};
}
const report = {revision, inputs, pairs: pairs.size, sources: sources.size, targets: targets.size,
  sourceTargetOverlap: [...sources].filter(s => targets.has(s)).length, transfer,
  commonCompleted: common.length, pruning};
writeFileSync(new URL('phase00.json', import.meta.url), JSON.stringify(report,null,2)+'\n');
console.table(transfer);
console.log({pairs:pairs.size, sources:sources.size, targets:targets.size, overlap:report.sourceTargetOverlap, common:common.length});
console.table(pruning);