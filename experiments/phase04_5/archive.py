import json, sys
from pathlib import Path
import numpy as np
from scipy.stats import rankdata

root = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'experiments/phase04'))
from run_expB_real_imaging101_lomo import load_imaging_matrices

def candidates(train,anchors,observed):
    mu=train.mean(0)
    residual=observed-mu[anchors]
    v=train.var(0)
    basis=np.linalg.svd(train-mu,full_matrices=False)[2]
    svd=[]
    for r in [1,2,3]:
        z=basis[:r,anchors]
        for ridge in [.01,.1,1]:
            w=np.linalg.solve(z@z.T+ridge*np.eye(r),z@residual)
            svd.append(mu+w@basis[:r])
    return {'prior':np.array([mu+t*(mu.mean()-mu) for t in [0,.1,.3]]),
            'svd':np.clip(svd,0,1),
            'partial':np.clip([mu+t*residual.mean()*v/(v+.05) for t in [0,.25,.5,.75,1]],0,1)}

def metrics(y,p,binary):
    err=((y-p)**2).mean()
    acc=((p>=.5)==(y==1)).mean()
    if binary:
        a,b=p[y==1,None],p[y==0]
        return [err,((a>b)+.5*(a==b)).mean() if a.size*b.size else np.nan,acc]
    rho=np.corrcoef(rankdata(y),rankdata(p))[0,1] if len(set(p))>1 and len(set(y))>1 else 0
    return [abs(y-p).mean(),np.sqrt(err),rho,acc]

def evaluate(Y,n,binary):
    rng=np.random.default_rng(45)
    cuts=[rng.permutation(Y.shape[1]) for _ in range(20)]
    folds=[]
    for i,m in enumerate(models):
        train=np.delete(Y,i,axis=0)
        values={k:[] for k in ['prior','svd','partial']}
        selected={k:[] for k in values}
        for cut in cuts:
            a,u=cut[:n],cut[n:]
            loss={k:[] for k in values}
            for j,row in enumerate(train):
                for k,p in candidates(np.delete(train,j,axis=0),a,row[a]).items():
                    loss[k].append(((p[:,u]-row[u])**2).mean(1))
            for k,p in candidates(train,a,Y[i,a]).items():
                idx=int(np.argmin(np.mean(loss[k],0)))
                selected[k].append(idx)
                values[k].append(metrics(Y[i,u],p[idx,u],binary))
        folds.append(dict(model=m,choices=selected,metrics={k:np.nanmean(v,0).tolist() for k,v in values.items()}))
    matrix={k:np.array([f['metrics'][k] for f in folds]) for k in folds[0]['metrics']}
    boot=rng.integers(len(models),size=(10000,len(models)))
    intervals={k:np.quantile((matrix['partial']-matrix[k])[boot].mean(1),[.025,.975],axis=0).tolist() for k in ['prior','svd']}
    return dict(metrics=['Brier','AUC','accuracy'] if binary else ['MAE','RMSE','rho','accuracy'],
                anchors=[c[:n].tolist() for c in cuts],folds=folds,means={k:v.mean(0).tolist() for k,v in matrix.items()},deltaCI=intervals)

models,e,f,E,_,F,*_=load_imaging_matrices()
assert F.shape==(6,70) and E.shape==(6,54)
res={'function':evaluate(F,10,False),'e2e':evaluate(E,8,True)}
for v in res.values():
    print(v['means'],v['deltaCI'])
(root/'results/phase04_5/archive.json').write_text(json.dumps(res,indent=2,allow_nan=False))