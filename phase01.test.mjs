import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {criticalBias,decide} from './formation.mjs';

const options={sd:1,bias:0.25,alpha:0.05,invariant:true};
const pairs=d=>Array.from({length:64},(_,i)=>({id:String(i),withUnit:10+d,withoutUnit:10}));
test('paired rule defers under ambiguity or failed invariant',()=>{
  assert.equal(decide(pairs(1),options).action,'activate');
  assert.equal(decide(pairs(-1),options).action,'retire');
  assert.equal(decide(pairs(0.2),options).action,'defer');
  assert.equal(decide(pairs(1),{...options,invariant:false}).action,'defer');
  assert.throws(()=>decide([...pairs(1),...pairs(1)],options));
});
test('critical bias has unit reproduction and handles unreachable threshold',()=>{
  const c={gain:1,scale:0.5,reuse:3};
  assert.equal(criticalBias(c,1/3),Infinity);
  for (const q of [0.4,0.6,1]) {
    const d=criticalBias(c,q);
    assert(Math.abs(3*q/(1+Math.exp((1-d)/0.5))-1)<1e-12);
  }
});
test('recorded curves cross within tolerance; shared noise suppresses survival',()=>{
  const {experiments,control}=JSON.parse(readFileSync(new URL('phase01.json',import.meta.url)));
  assert.equal(experiments.length,2);
  for (const e of experiments) {
    assert.equal(e.curve.length,61);
    assert(Math.abs(e.predicted-e.observed)<=0.05);
  }
  assert(control.survival<experiments[1].curve.at(-1).survival);
});