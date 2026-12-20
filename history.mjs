import {readFileSync, existsSync, globSync, writeFileSync, realpathSync} from 'node:fs';
import {resolve, dirname} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';

const root = resolve(process.argv[2] ?? '..');
const base = `${root}/skill-transfer-eval`;
const hash = createHash('sha256');
function load(file) {
  const bytes = readFileSync(file);
  hash.update(createHash('sha256').update(bytes).digest());
  return bytes.toString();
}
const json = file => JSON.parse(load(file));
const index = json(`${base}/results_index.json`);
const inventory = Object.fromEntries(['baselines','oracles','pruned_skills','transfers'].map(k=>[k,Object.keys(index[k]).length]));
for (const variant of ['selfselect','anon']) {
  const data = json(`${root}/ablation-selfselect/results_${variant}.json`);
  inventory[variant] = Object.fromEntries(Object.entries(data).map(([k,v])=>[k,Object.keys(v.tasks).length]));
}
const seen = new Set();
const groups = {};
function measure(name, path, record) {
  const g = groups[name] ??= {records:0, flags:0, noSummary:0, duplicate:0, timed:0, observedMs:0,
    tokens:null, dirty:0, unknownGitState:0, acceptedBelowOne:0, invalidEvents:0};
  g.records++;
  if (record?.pollution_findings?.length) g.flags++;
  if (record?.accepted && Number.isFinite(record.reward) && record.reward < 1) g.acceptedBelowOne++;
  if (!path || !existsSync(path)) { g.noSummary++; return; }
  const file = realpathSync(path);
  assert(file.startsWith(realpathSync(base)+'/') && file.endsWith('/run_summary.json'));
  if (seen.has(file)) { g.duplicate++; return; }
  seen.add(file);
  const meta = json(file).run_metadata;
  if (meta?.git_dirty === true) g.dirty++;
  if (typeof meta?.git_dirty !== 'boolean') g.unknownGitState++;
  const events = `${dirname(file)}/run_events.jsonl`;
  if (!existsSync(events)) return;
  let start, end;
  try {
    for (const line of load(events).trim().split('\n')) {
      const e = JSON.parse(line);
      if (e.type === 'run_started') { if (start) throw Error(); start=e; }
      if (e.type === 'run_finished') { if (end) throw Error(); end=e; }
    }
  } catch (err) {
    if (err.code) throw err;
    g.invalidEvents++; return;
  }
  const ms = Date.parse(end?.timestamp)-Date.parse(start?.timestamp);
  if (start?.run_id && start.run_id === end?.run_id && ms>=0) {
    g.timed++; g.observedMs+=ms;
  }
}
for (const [name,pattern] of [['legacy','ablations/*'],['factorial','rebuttal_data/new_ablations/runs/E*/*']]) {
  const files = globSync(`${base}/${pattern}/ablation_summary.json`).sort();
  assert(files.length);
  inventory[name] = files.length;
  for (const f of files) for (const r of json(f).records) measure(name,r.run_summary_path,r);
}
for (const name of ['baseline','generalized','transfer','transfer_full','transfer_shortened','transfer_pruned','transfer_pruned_raw']) {
  const files = globSync(`${base}/${name}/*/logs/run_summary.json`).sort();
  inventory[name] = files.length;
  for (const file of files) measure(name,file);
}
const report = {classification:'development-only', inventory, groups, inputDigest:hash.digest('hex')};
writeFileSync(new URL('history.json',import.meta.url),JSON.stringify(report,null,2)+'\n');
console.log(inventory);
console.table(groups);