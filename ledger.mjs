import assert from 'node:assert/strict';

export const stages = ['generation','extraction','judge','training','mining','probe','rollout','selection','recalibration'];
export function account(events) {
  assert(events.length);
  const seen = new Set();
  const totals = {input:0,output:0,cached:0,cpuMs:0,gpuMs:0,rollouts:0,failed:0,workMs:0};
  let start=Infinity, end=-Infinity;
  for (const e of events) {
    for (const k of ['id','method','model','task','seed']) assert(typeof e[k]==='string' && e[k].trim());
    assert(e.method===events[0].method && !seen.has(e.id));
    seen.add(e.id);
    assert(stages.includes(e.stage) && ['ok','failed','timeout'].includes(e.status));
    for (const k of ['input','cached','output','cpuMs','gpuMs','startMs','endMs']) {
      assert(Number.isSafeInteger(e[k]) && e[k]>=0, `invalid ${k}`);
      if (k in totals) totals[k]+=e[k];
    }
    assert(e.cached<=e.input && e.startMs<=e.endMs);
    start=Math.min(start,e.startMs);
    end=Math.max(end,e.endMs);
    totals.workMs+=e.endMs-e.startMs;
    totals.rollouts+=Number(e.stage==='rollout');
    totals.failed+=Number(e.status!=='ok');
  }
  return {...totals,tokens:totals.input+totals.output,wallMs:end-start};
}

export function withinBudget(events, caps) {
  const total=account(events);
  return ['tokens','wallMs','cpuMs','gpuMs','rollouts'].every(k=>Number.isSafeInteger(caps[k]) && total[k]<=caps[k]);
}