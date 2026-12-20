import fcntl, hashlib, json, os, random, subprocess, time
from pathlib import Path
from urllib.parse import urlsplit
import requests
from . import tasks

HERE=Path(__file__).parent
FILES=['protocol.json','manifest.jsonl','skills.json','budget.json']
CORE=['B','S1','S2','L']


def dump(x):
    return json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':'))


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def write(path,obj):
    with path.open('x') as f:
        print(dump(obj),file=f)


def example():
    return load(HERE/'pilot.example.json')


def blockers(c):
    errors=[]
    url=urlsplit(c['endpoint'])
    if not c['live'] or url.scheme!='https' or not url.hostname or url.hostname.endswith('.invalid') or url.username or url.query:
        errors.append('explicit live HTTPS endpoint')
    if os.getenv('NOESIS_APPROVED_SHA256')!=sha(dump(c)):
        errors.append('run-specific approval of models, exclusions, prices and caps')
    if not os.getenv('NOESIS_API_KEY'):
        errors.append('NOESIS_API_KEY')
    models=c['models']
    if (not c['excludedFamilies'] or len(models)!=3 or len({m['version'] for m in models})!=3
        or len({m['family'] for m in models})<2 or any(not m['alias'] or not m['version'] or not m['family'] or
        m['family'] in c['excludedFamilies'] or 'mock' in dump(m) or m['context']<c['inputMax']+c['outputMax'] for m in models)):
        errors.append('versioned development roster and reserved family exclusions')
    prices=c.get('microUSDperToken',[])
    if (len(prices)!=3 or set(c['caps'])!=set(example()['caps']) or c['caps']['requests']>1600 or
        any(type(x)!=int or x<0 for x in [*prices,*c['caps'].values()]) or not min(prices[0],prices[-1]) or
        any(type(c[k])!=int or c[k]<=0 for k in ['inputMax','outputMax','timeoutMs','cpuMaxMs'])):
        errors.append('certified hard caps and tariff')
    return errors


def worst(c):
    a,b,d=c['microUSDperToken']
    return dict(requests=1,tokens=c['inputMax']+c['outputMax'],rollouts=1,
                wallMs=c['timeoutMs'],gpuMs=0,cpuMs=c['cpuMaxMs'],
                microUSD=max(a,b)*c['inputMax']+d*c['outputMax'])


def fits(c,events,n):
    if any(e.get('input') is None or e.get('microUSD') is None for e in events):
        return False
    spent=dict(requests=len(events),rollouts=len(events),gpuMs=0,
               tokens=sum(e['input']+e['output'] for e in events),
               cpuMs=sum(e['cpuMs'] for e in events),microUSD=sum(e['microUSD'] for e in events),
               wallMs=0 if not events else max(events[-1]['endMs'],time.time_ns()//10**6)-events[0]['startMs'])
    return all(spent[k]+n*v<=c['caps'][k] for k,v in worst(c).items())


def prompt(task,b,a):
    s=task['solver_view']
    if a in ('B','Bp'):
        return s
    note=b['load'] if a=='L' else task['skills'][int(a[1])-1]['text']
    return 'Reference: '+note+'\n'+s


def design(c,seed,run):
    rng=random.Random(seed)
    plan,skills=[],{}
    facts=['A violin has strings.','Snow is frozen water.','Gold is a metal.','Mars orbits the Sun.','Ice floats on water.']
    for j in range(5):
        cells=[(g,d) for g in tasks.GENS for d in range(1,5)]
        rng.shuffle(cells)
        for g,d in cells:
            t=tasks.make(g,d,j,seed)
            for sk in t['skills']:
                if skills.setdefault(sk['id'],sk)!=sk:
                    raise ValueError('skill drift')
            # Alternate within each public/private subset and balance 10/10 per generator.
            match=(j//2+d+(1 if j==4 else 0))%2
            length=t['skills'][match]['length']
            candidates=[' '.join(facts[:k]+facts[:l]+[extra]).strip() for k in range(1,6) for l in range(6)
                        for extra in ('','Tin melts.','The Moon orbits Earth.')]
            load_text=min(candidates,key=lambda v:abs(len(v)-length))
            dev=len(load_text)/length-1
            if abs(dev)>.1:
                raise ValueError('load mismatch')
            for m in rng.sample(c['models'],3):
                tid=f'{g}-{d}-{j}'
                arms=CORE+(['Bp'] if j==0 else [])
                rng.shuffle(arms)
                b=dict(run_id=run,model_version=m['version'],family=m['family'],alias=m['alias'],task_id=tid,
                       block_id=m['version']+':'+tid, generator=g,difficulty=d,index=j,private=t['private'],
                       match='S'+str(match+1),load=load_text,deviation=dev,seed=rng.randrange(2**30),
                       repeat_seed=rng.randrange(2**30,2**31),arms=arms,task_hash=sha(t['solver_view']))
                b['hashes']={a:sha(prompt(t,b,a)) for a in arms}
                plan.append(b)
    return plan,skills


def init(out,c,seed,mode):
    if mode=='live' and blockers(c):
        raise ValueError(blockers(c))
    if c.keys()!=example().keys() or any(m.keys()!=example()['models'][0].keys() for m in c['models']):
        raise ValueError('unexpected config field')
    plan,skills=design(c,seed,out.name)
    if len({b['task_hash'] for b in plan})!=120 or len(skills)!=12:
        raise ValueError('duplicate tasks')
    out.mkdir(parents=True,exist_ok=False)
    write(out/'budget.json',c)
    write(out/'skills.json',skills)
    write(out/'protocol.json',dict(seed=seed,mode=mode,run_id=out.name,scoring=tasks.SCORING,retries=1,
          temperature=0,concurrency=1,
          thresholds=dict(completeBlocks=342,perModelBlocks=114,perCellPairs=18,repeatValid=68,
                          maxFormatRate=.05,rangeLow=.15,rangeHigh=.85,minModelGap=.10),
          protocolHash=sha(Path('GOAL_04R_01.md').read_text()),
          commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()))
    (out/'manifest.jsonl').write_text(''.join(dump(b)+'\n' for b in plan))
    (out/'attempts.jsonl').touch()
    write(out/'lock.json',{k:sha((out/k).read_text()) for k in FILES}|{'code':source()})
    return plan


def source():
    return sha(''.join(p.read_text() for p in sorted(HERE.glob('*.py'))+[HERE/'ledger.mjs',Path('ledger.mjs'),Path('GOAL_04R_01.md')]))


def check(out):
    lock=load(out/'lock.json')
    if lock!={k:sha((out/k).read_text()) for k in FILES}|{'code':source()}:
        raise ValueError('lock mismatch')
    cfg,pr=load(out/'budget.json'),load(out/'protocol.json')
    plan,skills=design(cfg,pr['seed'],pr['run_id'])
    if skills!=load(out/'skills.json') or plan!=list(map(json.loads,(out/'manifest.jsonl').read_text().splitlines())):
        raise ValueError('design mismatch')
    return cfg,pr,plan


def readlog(out):
    return list(map(json.loads,(out/'attempts.jsonl').read_text().splitlines()))


def decode(code,obj,version):
    if code!=200:
        return str(code),None
    if obj.get('model')!=version:
        return 'drift',None
    try:
        choice=obj['choices'][0]
        if choice['finish_reason']=='length':
            return 'truncated',None
        if choice['finish_reason']!='stop':
            return 'incomplete',None
        if choice['message'].get('refusal'):
            return 'refusal',''
        text=choice['message']['content']
        if isinstance(text,str):
            return 'complete',text
    except (KeyError,IndexError,TypeError):
        pass
    return 'unreadable',None


def usage(obj,c):
    u=obj.get('usage') or {}
    i,o=u.get('prompt_tokens'),u.get('completion_tokens')
    k=(u.get('prompt_tokens_details') or {}).get('cached_tokens')
    if not all(type(x)==int and x>=0 for x in (i,o,k)) or k>i:
        return None,None,None,None
    a,b,d=c['microUSDperToken']
    return i,k,o,(i-k)*a+k*b+o*d


def transport(c,model,text,seed,raw):
    payload=dict(model=model['alias'],messages=[dict(role='user',content=text)],temperature=0,max_tokens=c['outputMax'])
    if model['seed']:
        payload['seed']=seed
    if len(text.encode())+256>c['inputMax']:
        raise ValueError('prompt budget')
    try:
        r=requests.post(c['endpoint'],json=payload,headers={'Authorization':'Bearer '+os.environ['NOESIS_API_KEY']},
                        timeout=c['timeoutMs']/1000,allow_redirects=False)
        raw.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        with raw.open('xb') as f:
            f.write(r.content)
        try:
            obj=r.json()
            if not isinstance(obj,dict):
                obj={}
        except ValueError:
            obj={}
        return r.status_code,obj
    except requests.Timeout:
        return 'timeout',{}
    except requests.RequestException:
        return 'network',{}


def attempt(out,c,pr,b,a,order,events,retry=0,parent_id=None):
    pre=a=='preflight'
    model=next(m for m in c['models'] if m['version']==b['model_version'])
    seed=b['repeat_seed'] if a=='Bp' else b['seed']
    base_id=b['block_id']+':'+a
    aid=base_id if not retry else f'{base_id}:r{retry}'
    if pre:
        text=f'Return only the integer sum of {order+1} and 7.'
        task={'evaluator_record':dict(kind='integer',answer=order+8)}
    else:
        task=tasks.make(b['generator'],b['difficulty'],b['index'],pr['seed'])
        text=prompt(task,b,a)
        if sha(text)!=b['hashes'][a]:
            raise ValueError('prompt drift')
    start=time.time_ns()//10**6
    cpu=time.process_time_ns()
    pending=out/'pending'
    write(pending,dict(id=aid,reservation=worst(c)))
    if pr['mode']=='mock':
        # Arm-blind independent draws: no injected knowledge effect or reversal.
        rng=random.Random(str(pr['seed'])+aid)
        solved=rng.random()<.81-.14*b['difficulty']+.12*c['models'].index(model)
        answer=str(task['evaluator_record']['answer']) if solved else 'UNKNOWN'
        code,obj=200,dict(model=model['version'],choices=[dict(finish_reason='stop',message=dict(content=answer))],
                        usage=dict(prompt_tokens=len(text.encode()),completion_tokens=len(answer),prompt_tokens_details=dict(cached_tokens=0)))
    elif pr['mode']=='live' and not blockers(c):
        code,obj=transport(c,model,text,seed,Path('raw_runs')/out.name/sha(aid))
    else:
        raise ValueError('BLOCKED')
    status,reply=decode(code,obj,model['version'])
    value,parsed=tasks.score(task,reply) if reply is not None else (None,None)
    i,k,o,fee=usage(obj,c)
    event={key:b[key] for key in ('run_id','block_id','task_id','generator','difficulty','model_version','family','alias')}
    event.update(mode=pr['mode'],attempt_id=aid,parent_id=parent_id,retry=retry,order=order,arm=a,seed=seed,
                 skill_id=b['generator']+a if a in ('S1','S2') else None,prompt_hash=sha(text),
                 response_hash=sha(dump(obj)),served=obj.get('model'),status=status,parsed=parsed,score=value,
                 missing_reason=status if value is None else None,finish_reason=((obj.get('choices') or [{}])[0]).get('finish_reason'),
                 input=i,cached=k,output=o,reasoning=((obj.get('usage') or {}).get('completion_tokens_details') or {}).get('reasoning_tokens'),
                 microUSD=fee,startMs=start,endMs=time.time_ns()//10**6,cpuMs=(time.process_time_ns()-cpu+999999)//1000000)
    with (out/'attempts.jsonl').open('a') as f:
        print(dump(event),file=f,flush=True)
        os.fsync(f.fileno())
    pending.unlink()
    events.append(event)
    safe(c,events)
    if (retry==0 and status in ('429','500','502','503','504') and i==0 and o==0 and fits(c,events,1)):
        attempt(out,c,pr,b,a,order,events,retry=1,parent_id=aid)


def safe(c,events):
    streak={}
    for e in events:
        m=e['model_version']
        streak[m]=0 if e['score'] is not None else streak.get(m,0)+1
        if (e['status'] in ('drift','401','403','404') or streak[m]>=3 or e['input'] is None
            or e['input']>c['inputMax'] or e['output']>c['outputMax'] or e['cpuMs']>c['cpuMaxMs']
            or e['endMs']-e['startMs']>c['timeoutMs']):
            raise ValueError('PAUSED: review endpoint, pending usage or budget')


def range_check(plan,events):
    observed={(e['block_id'],e['arm']):e['score'] for e in events}
    blocks=[b for b in plan if b['index']==0]
    n=sum(all(observed.get((b['block_id'],a)) is not None for a in CORE) for b in blocks)
    mixed=[g for g in tasks.GENS if {observed.get((b['block_id'],'B')) for b in blocks if b['generator']==g}>={0,1}]
    return dict(complete=n,mixed=mixed,ok=n>=.95*72 and len(mixed)>=4 and len({g[0] for g in mixed})==2)


def collect(out,stage):
    with (out/'attempts.jsonl').open('a+') as handle:
        fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        c,pr,plan=check(out)
        if (out/'pending').exists() or (out/'checksums.txt').exists() or pr['mode']=='blocked':
            raise ValueError('blocked, in-flight or sealed')
        events=readlog(out)
        safe(c,events)
        pair(plan,events)
        if pr['mode']=='live':
            if blockers(c):
                raise ValueError(blockers(c))
            for m in c['models']:
                seen=[e for e in events if e['arm']=='preflight' and e['model_version']==m['version'] and e['retry']==0]
                while len(seen)<2 or any(e['parsed']!='ok' for e in seen[-2:]):
                    if stage!='preflight' or len(seen)>=3 or not fits(c,events,1):
                        raise ValueError('preflight not qualified')
                    b=dict(plan[0],model_version=m['version'],family=m['family'],alias=m['alias'],task_id='pre',generator='pre',
                           difficulty=0,block_id=f"pre:{m['version']}:{len(seen)}")
                    attempt(out,c,pr,b,'preflight',len(seen),events)
                    seen.append(events[-1])
        if stage=='preflight':
            return
        done={e['attempt_id'].split(':r')[0] for e in events}
        if stage=='remaining' and (not range_check(plan,events)['ok'] or any(b['block_id']+':'+a not in done for b in plan if not b['index'] for a in b['arms'])):
            raise ValueError('REVISE_RANGE or incomplete range')
        for b in plan:
            if (stage=='range')!=(b['index']==0):
                continue
            todo=[(i,a) for i,a in enumerate(b['arms']) if b['block_id']+':'+a not in done]
            if not todo:
                continue
            if not fits(c,events,len(todo)*(1+pr.get('retries',0))):
                return 'INCOMPLETE: block reservation refused'
            for i,a in todo:
                attempt(out,c,pr,b,a,i,events)
        return range_check(plan,events)


def pair(plan,events):
    by_id={e['attempt_id']:e for e in events}
    if len(by_id)!=len(events):
        raise ValueError('duplicate attempt')
    pairs=[]
    for b in plan:
        arms={}
        for order,a in enumerate(b['arms']):
            base_id=b['block_id']+':'+a
            first=by_id.pop(base_id,None)
            second=by_id.pop(base_id+':r1',None)
            if second is not None:
                if first is None or second.get('parent_id')!=base_id or second.get('retry')!=1:
                    raise ValueError('invalid retry chain')
                e=second
            else:
                e=first
            for item in [x for x in (first,second) if x is not None]:
                if (any(item[k]!=b[k] for k in ('block_id','task_id','model_version','run_id','generator','difficulty','family','alias'))
                    or item['arm']!=a or item['order']!=order or item['prompt_hash']!=b['hashes'][a]
                    or item['seed']!=b['repeat_seed' if a=='Bp' else 'seed'] or item['score'] not in (0,1,None)
                    or (item['score'] is not None and item['served']!=b['model_version'])):
                    raise ValueError('schedule mismatch')
            if e is not None:
                arms[a]=e
        for s in ('S1','S2'):
            r={k:b[k] for k in ('run_id','model_version','task_id','block_id','seed','generator','difficulty','private')}
            r.update(skill_id=b['generator']+s,matched=b['match']==s,triggered=s in arms,
                     category=tasks._SKILLS[b['generator']][int(s[1])-1][0],rule_missing=b['private'] and s=='S1')
            for a in ['B','S','L','Bp']:
                e=arms.get(s if a=='S' else a,{}) if a!='L' or r['matched'] else {}
                r[a]=e.get('score')
                r[a+'_status']=e.get('parsed') or e.get('status') or ('unscheduled' if a=='Bp' and 'Bp' in b['arms'] else None)
            x,y=r['B'],r['S']
            r.update(missing=None in (x,y),transition=None if None in (x,y) else f'{x}{y}',delta=None if None in (x,y) else y-x)
            pairs.append(r)
    if any(e['arm']!='preflight' for e in by_id.values()):
        raise ValueError('unplanned attempt')
    return pairs