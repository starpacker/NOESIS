import hashlib, itertools, json, random, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean
import requests

root = Path(__file__).resolve().parents[2]
out = root/'results/phase04_5'
models = ['Vendor3/qwen3.5-plus','Vendor3/glm-5','Vendor2/Claude-5-opus']
skills = dict(A='Euler: for a coprime to 35, a^24 is 1 modulo 35.',
              B='Use repeated squaring, reducing each intermediate product modulo 35; multiply powers selected by exponent bits.',
              C='Local display convention: add 11 to the residue and reduce modulo 35 again.',
              D='The interior angles of a Euclidean triangle sum to 180 degrees.')
pairs = [''.join(p) for p in itertools.combinations(skills,2)]
arms = ['empty',*skills,*pairs]
probes = ['param','proc','ctx0','ctx50','ctx300','cal']

def question(batch, key):
    r = random.Random(4500+batch)
    if key == 'param':
        return [('Give atomic numbers in order: W,Ag,Hg,Sn,Au,Pt,Cs,Br',[74,47,80,50,79,78,55,35]),
                ('Give atomic numbers in order: Cu,Ne,Rn,Kr,Mo,Os,Ba,Ce',[29,10,86,36,42,76,56,58])][batch]
    if key == 'proc':
        x = r.sample(range(97),8)
        y = x
        for _ in range(5):
            y = [(13*v+7)%97 for v in y]
        return f'Apply x=(13*x+7) mod 97 five times independently to each start {x}', y
    if key.startswith('ctx'):
        n = int(key[3:])
        values = r.sample(range(100,999),8)
        rows = [f'K{i}={v}' for i,v in enumerate(values)] + [f'K{i+8}={r.randrange(100,999)}' for i in range(n)]
        r.shuffle(rows)
        return 'Read K0 through K7 in index order: '+','.join(rows), values
    if key == 'cal':
        nums = r.sample(range(201,500,2),10)
        return f'Give your probability [0,1] that each number is prime, in order: {nums}', [int(all(x%d for d in range(2,int(x**.5)+1))) for x in nums]
    items = [(a,r.randrange(101,1000)) for a in r.sample([2,3,4,6,8,9,11,12,13,16,17,18,19,22,23,26,27,29,31,32,33],10)]
    notes = ' '.join(skills[c] for c in key) if key!='empty' else ''
    return (f'For each (a,b) compute a^b modulo 35. Return raw residues for the first five; for the last five apply the local display convention if known, otherwise use raw residues. Pairs: {items}. Notes: {notes}', [(pow(a,b,35)+(11 if j>=5 else 0))%35 for j,(a,b) in enumerate(items)])

def digest(data):
    return hashlib.sha256(data).hexdigest()

def write(name, obj):
    with (out/name).open('x') as f:
        json.dump(obj,f,indent=2,allow_nan=False)

def collect(job):
    i,b,k = job
    prompt,y = question(b,k)
    prompt += f' Return only a JSON array of {len(y)} numbers. No explanation.'
    rec = dict(i=i,b=b,k=k,model=models[i],promptHash=digest(prompt.encode()),startMs=time.time_ns()//10**6,status='failed')
    try:
        response = requests.post(url,headers=headers,json=dict(model=models[i],messages=[dict(role='user',content=prompt)],temperature=0,max_tokens=512,enable_thinking=False),timeout=90,allow_redirects=False)
        rec['http'] = response.status_code
        response.raise_for_status()
        d = response.json()
        u = d.get('usage') or {}
        rec.update(served=d.get('model'),input=u.get('prompt_tokens'),output=u.get('completion_tokens'),cached=(u.get('prompt_tokens_details') or {}).get('cached_tokens'))
        answer = json.loads(d['choices'][0]['message']['content'])
        if not isinstance(answer,list) or len(answer)!=len(y) or not all(type(x) in (int,float) and 0<=x<= (1 if k=='cal' else 9999) for x in answer):
            raise ValueError('format')
        rec.update(status='ok',answer=answer,score=mean((a-t)**2 if k=='cal' else float(a==t) for a,t in zip(answer,y)))
    except Exception as exc:
        rec['error'] = type(exc).__name__
    rec['endMs'] = time.time_ns()//10**6
    return rec

def run(jobs):
    random.Random(45).shuffle(jobs)
    with ThreadPoolExecutor(4) as pool, (out/'calls.jsonl').open('a') as f:
        for row in pool.map(collect,jobs):
            print(json.dumps(row),file=f,flush=True)
            if row['status']=='ok':
                scores[row['i'],row['b'],row['k']] = row['score']
    print('usable',len(scores),flush=True)

def avg(i,k):
    return mean(scores[i,b,k] for b in range(2))

if __name__=='__main__':
    sys.path.insert(0,str(root/'experiments/phase01'))
    from run_real_judge_calibration import load_api_config
    base,token,_ = load_api_config()
    url = base.rstrip('/')+'/chat/completions'
    if not url.startswith('https://'):
        raise ValueError('HTTPS required')
    headers = {'Authorization':'Bearer '+token}
    out.mkdir(parents=True,exist_ok=True)
    write('lock.json',{p.name:digest(p.read_bytes()) for p in [root/'PHASE04_5_PROTOCOL.md',Path(__file__)]})
    scores = {}
    run(list(itertools.product(range(3),range(2),probes)))
    available = [i for i in range(3) if any((i,b,k) in scores for b in range(2) for k in probes)]
    run(list(itertools.product([i for i in available if i!=2],range(2),arms)))
    try:
        delta = mean(avg(2,k)-avg(0,k) for k in ['param','proc'])
        pred = {k:avg(0,k)-avg(0,'empty')-(delta/2 if k in 'AB' else 0) for k in 'ABC'}
        write('forecast.json',dict(delta=delta,h={**pred,'D':0}))
    except KeyError:
        write('forecast.json',dict(abstain=True))
    write('seal.json',dict(sha256=digest((out/'forecast.json').read_bytes()),timeMs=time.time_ns()//10**6))
    if 2 in available:
        run(list(itertools.product([2],range(2),arms)))