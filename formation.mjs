import assert from 'node:assert/strict';

export function decide(pairs,{bias,sd,alpha,invariant}) {
  assert(pairs.length && Number.isFinite(bias) && bias>=0 && Number.isFinite(sd) && sd>0);
  assert(alpha>0 && alpha<1 && typeof invariant==='boolean');
  const ids=new Set();
  let sum=0;
  for (const {id,withUnit,withoutUnit} of pairs) {
    assert(typeof id==='string' && id && !ids.has(id));
    ids.add(id);
    assert(Number.isFinite(withUnit) && Number.isFinite(withoutUnit));
    sum+=withUnit-withoutUnit;
  }
  assert(Number.isFinite(sum));
  const mean=sum/pairs.length;
  const radius=bias+sd*Math.sqrt(2*Math.log(2/alpha)/pairs.length);
  const low=mean-radius, high=mean+radius;
  return {low,high,action:high<0?'retire':low>0 && invariant?'activate':'defer'};
}

export function criticalBias({gain,scale,reuse},q) {
  assert(Number.isInteger(reuse) && reuse>=2 && gain>0 && scale>0 && q>=0 && q<=1);
  return reuse*q<=1 ? Infinity : gain-scale*Math.log(reuse*q-1);
}