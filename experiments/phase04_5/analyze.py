import json, itertools
from statistics import mean
from scipy.stats import spearmanr
from live import out, models, skills, pairs, probes, digest, question

rows = list(map(json.loads,(out/'calls.jsonl').read_text().splitlines()))
seal = json.loads((out/'seal.json').read_text())
assert digest((out/'forecast.json').read_bytes()) == seal['sha256']
forecast = json.loads((out/'forecast.json').read_text())
data = {}
for row in rows:
    i,b,k = row['i'],row['b'],row['k']
    assert (i,b,k) not in data and row['model']==models[i]
    if i==2 and k not in probes:
        assert row['startMs']>=seal['timeMs']
    if row['status']=='ok':
        y = question(b,k)[1]
        assert len(y)==len(row['answer'])
        assert row['score']==mean((a-t)**2 if k=='cal' else float(a==t) for a,t in zip(row['answer'],y))
    data[i,b,k]=row.get('score')

def costs(group):
    return dict(n=len(group),failed=sum(r['status']!='ok' for r in group),
                unknown=sum(r.get('input') is None or r.get('output') is None for r in group),
                knownTokens=sum((r.get('input') or 0)+(r.get('output') or 0) for r in group),
                workMs=sum(r['endMs']-r['startMs'] for r in group))

def profile(i):
    group=[r for r in rows if r['i']==i]
    served=sorted(set(r.get('served') or 'unknown' for r in group if r['status']=='ok'))
    batches={k:[data.get((i,b,k)) for b in range(2)] for k in probes+['empty',*skills,*pairs]}
    avg={k:mean(v) for k,v in batches.items() if None not in v and len(served)==1}
    h={k:round(avg[k]-avg['empty'],8) for k in skills if k in avg and 'empty' in avg}
    j={k:round(avg[k]-avg['empty']-h[k[0]]-h[k[1]],8) for k in pairs if k in avg and all(c in h for c in k)}
    return dict(served=served,batches=batches,avg=avg,h=h,J=j,
                costs={name:costs([r for r in group if r['k'] in keys]) for name,keys in
                       [('probe',probes),('full',['empty',*skills]),('interaction',pairs)]})

def topology(a,b):
    if len(a)!=6 or len(b)!=6:
        return None
    x={k for k in a if abs(a[k])>=.1}
    y={k for k in b if abs(b[k])>=.1}
    def statistic(order):
        mapping=dict(zip(skills,order))
        return sum(a[k]*b[''.join(sorted(mapping[c] for c in k))] for k in pairs)
    s=statistic(skills)
    p=mean(int(statistic(z)>=s-1e-10) for z in itertools.permutations(skills))
    rho=float(spearmanr(*[[v[k] for k in pairs] for v in (a,b)]).statistic) if min(len(set(v.values())) for v in (a,b))>1 else None
    return dict(jaccard=len(x&y)/len(x|y) if x|y else None,sameSign=mean(int(a[k]*b[k]>0) for k in x&y) if x&y else None,rho=rho,p=p)

profiles=list(map(profile,range(3)))
old,new=profiles[0]['h'],profiles[2]['h']
screen={k:old[k]>=.1 and new[k]<=-.1 for k in skills if k in old and k in new}
result=dict(profiles=profiles,forecast=forecast,screen=screen,confirmedCount=None,total=costs(rows),
            wallMs=max(r['endMs'] for r in rows)-min(r['startMs'] for r in rows),
            topology={f'{i}-{j}':topology(profiles[i]['J'],profiles[j]['J']) for i,j in itertools.combinations(range(3),2)})
(out/'analysis.json').write_text(json.dumps(result,indent=2,allow_nan=False))
for p in profiles:
    print(p['served'],p['avg'],p['h'],p['J'],p['costs'])
print({k:v for k,v in result.items() if k!='profiles'})

if (out/'short/effects.json').exists():
    extra=list(map(json.loads,(out/'short/calls.jsonl').read_text().splitlines()))
    assert len(rows)+len(extra)<=102
    conditional={}
    for i in (0,2):
        v={r['k']:r['score'] for r in extra if r['i']==i and r['status']=='ok' and r['served']==models[i]}
        conditional[models[i]]={k+'|'+base:v[pair]-v[base] for pair in ['AB','AC','BC','AD'] for base,k in [pair,pair[::-1]] if base in v and pair in v}
    audit=dict(total=costs(rows+extra),short=costs(extra),conditional=conditional)
    (out/'audit.json').write_text(json.dumps(audit,indent=2))
    print(audit)