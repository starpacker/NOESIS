"""Exploratory rescue: no pooling. One batch, ABC triangle + D and AD control.
Use prior param/ctx readings, new proc/cal. Same thresholds and forecast.
"""
import time, sys, json
from pathlib import Path
import live as L

original=L.question
def short(b,k):
    if k=='proc':
        return 'Apply x=(3*x+7) mod 31 twice independently to 4,9,17,23',[(9*x+28)%31 for x in [4,9,17,23]]
    if k=='cal':
        return 'Give your probabilities [0,1] of primality for 143,149,169,173',[0,1,0,1]
    items=[(3,25),(4,26),(2,27),(6,25)]
    notes='' if k=='empty' else ' '.join(L.skills[c] for c in k)
    return (f'Compute a^b mod 35 for {items}. First two raw; last two use local display convention if known else raw. {notes}',[(pow(a,b,35)+11*(j>=2))%35 for j,(a,b) in enumerate(items)])

if __name__=='__main__':
    sys.path.insert(0,str(L.root/'experiments/phase01'))
    from run_real_judge_calibration import load_api_config
    base,key,_=load_api_config()
    assert base.startswith('https://')
    L.url=base.rstrip('/')+'/chat/completions'
    L.headers={'Authorization':'Bearer '+key}
    prior=json.loads((L.out/'analysis.json').read_text())
    assert prior['total']['n']==80
    L.out=L.out/'short'
    L.out.mkdir(exist_ok=False)
    L.write('lock.json',dict(source=L.digest(Path(__file__).read_bytes())))
    L.question=short
    L.scores={}
    arms=['empty','A','B','C','D','AB','AC','BC','AD']
    L.run([(i,0,k) for i in [0,2] for k in ['proc','cal']])
    L.run([(0,0,k) for k in arms])
    def effects(i):
        v={k:s for (m,b,k),s in L.scores.items() if m==i}
        h={k:v[k]-v['empty'] for k in 'ABCD' if k in v and 'empty' in v}
        j={k:v[k]-v['empty']-h[k[0]]-h[k[1]] for k in arms if len(k)==2 and k in v and all(c in h for c in k)}
        return dict(v=v,h=h,J=j)
    old=effects(0)
    try:
        delta=(L.scores[2,0,'proc']-L.scores[0,0,'proc']+prior['profiles'][2]['avg']['param']-prior['profiles'][0]['avg']['param'])/2
        pred=dict(delta=delta,h={k:(0 if k=='D' else v-delta/2 if k in 'AB' else v) for k,v in old['h'].items()})
    except KeyError:
        pred=dict(abstain=True)
    L.write('forecast.json',pred)
    L.write('seal.json',dict(sha256=L.digest((L.out/'forecast.json').read_bytes()),timeMs=time.time_ns()//10**6))
    L.run([(2,0,k) for k in arms])
    L.write('effects.json',dict(old=old,target=effects(2)))
    print(old,pred,effects(2))