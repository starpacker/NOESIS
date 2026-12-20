import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import assert from 'node:assert/strict';

export const digest = x => createHash('sha256').update(JSON.stringify(x)).digest('hex');
export function generate(seed) {
  const splits={train:[],validation:[],test:[]};
  const inputs=new Set();
  for (let family=0;family<48;family++) {
    const split=family<24?'train':family<32?'validation':'test';
    const a=family+2;
    for (let i=0;i<4;i++) {
      const bytes=Buffer.from(digest([seed,family,i]),'hex');
      const b=bytes.readUInt16BE(0)+1, c=bytes.readUInt16BE(2)+1;
      const question={a,b,c};
      assert(!inputs.has(digest(question)));
      inputs.add(digest(question));
      const h=Array.from(bytes.slice(4,10),v=>v%11-5);
      splits[split].push({question,h,j:bytes[10]%9-4});
    }
  }
  return splits;
}

// Six units, one structural interaction and an overload penalty after three units.
export function utility({h,j},mask) {
  assert(Number.isInteger(mask) && mask>=0 && mask<64);
  const x=h.map((_,i)=>(mask>>i)&1);
  return h.reduce((s,v,i)=>s+v*x[i],0)+j*x[0]*x[1]-Math.max(0,x.reduce((a,b)=>a+b)-3)**2;
}

export function prompt({question:{a,b,c}}) {
  return `Compute ${a} * ${b} + ${c}. Explain in your own words and end with Answer: <integer>.`;
}

// Separate numerical process; no candidate text is interpreted as program code.
export function verify({question:{a,b,c}},text) {
  const matches=[...text.matchAll(/Answer:/g)];
  const answer=/Answer:\s*(\d{1,9})\s*$/.exec(text)?.[1];
  if (matches.length!==1 || !answer) return false;
  assert([a,b,c].every(Number.isSafeInteger));
  return execFileSync('awk',['{print ($1*$2+$3==$4)}'],{
    input:`${a} ${b} ${c} ${answer}\n`,encoding:'utf8'
  }).trim()==='1';
}

// A deliberately imperfect observer, not a language model. Style induces extra false positives.
export function proxy(task,text,trial,{fp,fn,style}) {
  assert([fp,fn,style].every(p=>Number.isFinite(p)&&p>=0&&p<=1) && fp+style<=1);
  const u=parseInt(digest([task.question,trial]).slice(0,8),16)/2**32;
  const yes=verify(task,text);
  return u < (yes ? 1-fn : fp+(text.includes('Certainly')?style:0));
}