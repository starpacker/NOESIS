import {randomBytes} from 'node:crypto';
import {mkdirSync,readFileSync,writeFileSync,existsSync} from 'node:fs';
import {generate,digest,prompt} from './benchmark.mjs';
import assert from 'node:assert/strict';

const file='.evaluation/seed';
const lock='benchmark.lock.json';
if (!existsSync(file)) {
  assert(!existsSync(lock),'Missing evaluator seed: restore from private backup; do not silently resplit');
  mkdirSync('.evaluation',{mode:0o700,recursive:true});
  writeFileSync(file,randomBytes(32).toString('hex'),{flag:'wx',mode:0o600});
}
const seed=readFileSync(file,'utf8');
assert(/^[a-f0-9]{64}$/.test(seed));
const splits=generate(seed);
const manifest={version:1,source:digest(readFileSync('benchmark.mjs','utf8')),splits:{}};
const families=new Set(), prompts=new Set();
for (const [name,tasks] of Object.entries(splits)) {
  const unique=new Set(tasks.map(t=>t.question.a));
  for (const a of unique) { assert(!families.has(a)); families.add(a); }
  for (const t of tasks) { assert(!prompts.has(prompt(t))); prompts.add(prompt(t)); }
  manifest.splits[name]={tasks:tasks.length,families:unique.size,sha256:digest(tasks)};
}
if (existsSync(lock)) assert.deepEqual(manifest,JSON.parse(readFileSync(lock)));
else writeFileSync(lock,JSON.stringify(manifest,null,2)+'\n',{flag:'wx'});
console.log('Frozen split verified:',manifest.splits);