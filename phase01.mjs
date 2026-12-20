import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {criticalBias} from './formation.mjs';

const config={seed:1901,roots:10000,horizon:5,gain:1,scale:0.5,reuse:3,tolerance:0.05};
const {roots,horizon,gain,scale,reuse}=config;
let state=config.seed;
// Mulberry32, using midpoints to keep logistic draws finite.
function random() {
  state=(state+0x6D2B79F5)>>>0;
  let x=Math.imul(state^(state>>>15),state|1);
  x^=x+Math.imul(x^(x>>>7),x|61);
  return (((x^(x>>>14))>>>0)+0.5)/2**32;
}

function simulate(delta,q,shared=false) {
  let total=0, alive=0, squares=0;
  for (let i=0;i<roots;i++) {
    let count=1;
    for (let h=0;h<horizon && count;h++) {
      if (shared && random()>=q) { count=0; break; }
      const attempts=count*reuse;
      count=0;
      for (let j=0;j<attempts;j++) {
        const u=random();
        const score=delta-gain+scale*Math.log(u/(1-u));
        if (score>0 && (shared || random()<q)) count++;
      }
    }
    total+=count;
    squares+=count**2;
    if (count) alive++;
  }
  const mean=total/roots;
  return {delta,mean,se:Math.sqrt((squares/roots-mean**2)/(roots-1)),survival:alive/roots};
}

const experiments=[1,0.6].map(q=>{
  const predicted=criticalBias(config,q);
  const curve=Array.from({length:61},(_,i)=>simulate(i/40,q));
  const i=curve.findIndex(row=>row.mean>=1);
  assert(i>0,'no interior crossing');
  const a=curve[i-1], b=curve[i];
  const observed=a.delta+(b.delta-a.delta)*(1-a.mean)/(b.mean-a.mean);
  const error=Math.abs(observed-predicted);
  return {q,predicted,observed,error,pass:error<=config.tolerance,curve};
});
const control=simulate(1.5,0.6,true);
const report={config,experiments,control};
writeFileSync(new URL('phase01.json',import.meta.url),JSON.stringify(report,null,2)+'\n');
console.table(experiments.map(({curve,...stats})=>stats));
console.log({independent:experiments[1].curve.at(-1),control});
assert(experiments.every(e=>e.pass));