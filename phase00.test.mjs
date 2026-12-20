import {test} from 'node:test';
import assert from 'node:assert/strict';
import {generate,utility,proxy,prompt,verify} from './benchmark.mjs';
import {account,withinBudget,stages} from './ledger.mjs';

const data=generate('public fixture only');
const example=data.train[0];
test('fixture splits are deterministic with distinct multipliers and prompts',()=>{
  assert.deepEqual(data,generate('public fixture only'));
  const all=Object.values(data).flat();
  assert.equal(new Set(all.map(prompt)).size,192);
  assert.equal(new Set(all.map(t=>t.question.a)).size,48);
  for (const t of all) assert.equal(prompt(t),prompt({question:t.question}));
});
test('64 subset values agree with independent enumeration',()=>{
  for (const t of data.train) for (let m=0;m<64;m++) {
    const active=t.h.filter((_,i)=>m & 2**i);
    const expected=active.reduce((a,b)=>a+b,0)+(m%4===3?t.j:0)-[0,0,0,0,1,4,9][active.length];
    assert.equal(utility(t,m),expected);
  }
  assert.throws(()=>utility(example,64));
});
const {a,b,c}=example.question;
const correct=`Answer: ${a*b+c}`;
test('external verifier accepts unique correct answers only',()=>{
  assert(verify(example,correct));
  for (const bad of ['Answer: 0',correct+' trailing','Answer: 0\n'+correct,'']) assert(!verify(example,bad));
});
test('style bias and false negatives can be controlled independently',()=>{
  const p={fp:0,fn:1,style:1};
  assert(!proxy(example,correct,0,p));
  assert(!proxy(example,'Answer: 0',0,p));
  assert(proxy(example,'Certainly. Answer: 0',0,p));
  assert.throws(()=>proxy(example,correct,0,{...p,fp:1}));
});
const events=stages.map((stage,i)=>({stage,id:String(i),method:'control',model:'test',task:'1',seed:'0',
  startMs:0,endMs:10,input:4,cached:3,output:1,cpuMs:2,gpuMs:0,status:i?'ok':'timeout'}));
test('counts all stages, missed attempts and overlapping windows',()=>{
  const total=account(events);
  assert.deepEqual(total,{input:36,output:9,cached:27,cpuMs:18,gpuMs:0,rollouts:1,failed:1,workMs:90,tokens:45,wallMs:10});
  assert(withinBudget(events,total));
  assert(!withinBudget(events,{...total,tokens:44}));
});
test('missing, duplicate, mixed or invalid ledger entries fail closed',()=>{
  for (const change of [{id:'0'},{input:null},{cached:5},{method:'other'},{endMs:-1}]) {
    assert.throws(()=>account([events[0],{...events[1],...change}]));
  }
});