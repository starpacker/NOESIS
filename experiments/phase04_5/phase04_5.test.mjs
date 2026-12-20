import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';

const read = name => readFileSync(new URL('../../results/phase04_5/'+name,import.meta.url),'utf8');
const hash = s => createHash('sha256').update(s).digest('hex');
const load = name => JSON.parse(read(name+'.json'));
const rows = read('calls.jsonl').trim().split('\n').map(JSON.parse);
test('short pilot: sealed forecast, missing target control and conditional contrasts',()=>{
  const s=read('short/calls.jsonl').trim().split('\n').map(JSON.parse);
  const seal=load('short/seal'), audit=load('audit');
  assert.equal(hash(read('short/forecast.json')),seal.sha256);
  assert.equal(audit.total.n,s.length+rows.length);
  assert.ok(audit.total.n<=102);
  for(const r of s)if(r.i===2&&!['proc','cal'].includes(r.k))assert.ok(r.startMs>=seal.timeMs);
  assert.deepEqual(load('short/effects').target.h,{});
  for(const [m,effects] of Object.entries(audit.conditional)){
    const score=k=>s.find(r=>r.served===m&&r.k===k&&r.status==='ok').score;
    for(const [key,v] of Object.entries(effects)){
      const [k,b]=key.split('|');
      assert.equal(score([k,b].sort().join(''))-score(b),v);
    }
  }
});
test('pilot lock, pairing and pre-reveal seal',()=>{
  const lock=load('lock'), seal=load('seal');
  for(const name of Object.keys(lock)) assert.equal(hash(readFileSync(new URL(name.endsWith('.md')?'../../'+name:name,import.meta.url))),lock[name]);
  assert.equal(hash(read('forecast.json')),seal.sha256);
  assert.ok(rows.length<=102);
  assert.equal(new Set(rows.map(r=>[r.i,r.b,r.k].join())).size,rows.length);
  const prompts=new Map();
  for(const r of rows){
    const key=[r.b,r.k].join();
    if(prompts.has(key)) assert.equal(prompts.get(key),r.promptHash);
    prompts.set(key,r.promptHash);
    if(r.i===2 && /^(empty|[ABCD]{1,2})$/.test(r.k)) assert.ok(r.startMs>=seal.timeMs);
  }
});
test('no imputation in paired effects or cost claims',()=>{
  const a=load('analysis');
  assert.equal(a.total.n,rows.length);
  assert.equal(a.total.failed,rows.filter(r=>r.status!=='ok').length);
  assert.equal(a.total.unknown,rows.filter(r=>r.input==null||r.output==null).length);
  assert.equal(a.confirmedCount,null);
  for(const [i,p] of a.profiles.entries()){
    const avg=k=>{
      const rs=rows.filter(r=>r.i===i&&r.k===k&&r.status==='ok');
      assert.equal(rs.length,2);
      return (rs[0].score+rs[1].score)/2;
    };
    for(const [k,h] of Object.entries(p.h)) assert.ok(Math.abs(avg(k)-avg('empty')-h)<1e-7);
    for(const [k,j] of Object.entries(p.J)) assert.ok(Math.abs(avg(k)-avg(k[0])-avg(k[1])+avg('empty')-j)<1e-7);
  }
});
test('nested comparison covers six models and matched budgets',()=>{
  for(const [stage,v] of Object.entries(load('archive'))){
    assert.equal(v.anchors.length,20);
    for(const a of v.anchors)assert.equal(new Set(a).size,stage==='function'?10:8);
    assert.equal(new Set(v.folds.map(f=>f.model)).size,6);
    for(const f of v.folds)for(const k of ['prior','svd','partial']){
      assert.equal(f.choices[k].length,20);
      assert.ok(f.metrics[k].every(Number.isFinite));
    }
  }
});