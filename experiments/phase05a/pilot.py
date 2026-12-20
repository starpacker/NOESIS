"""Prequential controller. Replay uses the same policy and immutable responses."""
import random
import json
import re
import subprocess
from pathlib import Path

from src.evolution import controller as ctl
from . import tasks, stats
from .service import Campaign, digest, encode, reserve, carry, MAX_INPUT, MAX_OUTPUT


def protocol(config, seed, run):
    files = sorted(Path('experiments/phase05a').glob('*.py')) + [
        Path('src/evolution/controller.py'), Path('ledger.mjs')]
    return dict(mode='live', run=run, seed=seed, config=config, threshold=.8,
                commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                code={str(f):digest(f.read_text()) for f in files},
                manifest={k:[digest(t) for t in v] for k,v in tasks.pools(seed).items()})


def public_family(t):
    text = t['text']
    if text.startswith('House-v1 unit conversion'):
        return 'units'
    if 'heat flow' in text:
        return 'flow'
    return 'parallel' if 'in parallel' in text else 'series'


def question(t, units):
    # E source tasks carry their explicit general convention for learning;
    # target, probe and held-out tasks receive only the current library.
    notes = [u['text'] for u in units]
    if t.get('source') and t.get('rule') and not notes:
        notes = [t['rule']]
    joined = ' '.join(notes)
    if len(units)>2 or len(joined.encode())>512:
        raise ValueError("context budget")
    return ('Rule: '+joined+' ' if joined else '')+t['text']


def candidate(t, text, uid):
    if not ctl.admissible(text):
        return None
    return dict(id=uid,family=public_family(t),text=text,source=[t['id']],parents=[],
                length_bytes=len(text.encode()),
                env='thermal-v1', **{'in':'resistance' if t['family']=='flow' else 'network',
                                    'out':'watts' if t['family']=='flow' else 'resistance'})


def observe(api, rng, t, before, after, prefix, remaining):
    arms = ['before','after']
    rng.shuffle(arms)
    response = {}
    for j,arm in enumerate(arms):
        units = before if arm=='before' else after
        response[arm] = api.call(prefix+':'+t['id']+':'+arm,question(t,units),remaining-j)
    return [response['before'],response['after']]


def measure(api,rng,seg,pool,bank,kb,counts,decisions,pairs):
    # One independent two-pair block per family. Counts are background-specific.
    available = list(tasks.FAMILIES)
    while available:
        options = []
        for u in bank:
            if u['family'] not in available:
                continue
            base = [v for v in ctl.route(kb,u['family']) if v != u]
            if len(base)>=2 or sum(len(v['text'])+1 for v in base)+len(u['text'])>512:
                continue
            key = digest([u,base])
            a = counts.setdefault(key,[1,1,1])
            cost = sum(len(question(t,base).encode())+len(question(t,base+[u]).encode())+128
                       for t in pool if public_family(t)==u['family'])
            options.append(dict(id=u['id'],key=key,fresh=sum(a)==3,prior=a.copy(),
                                **ctl.estimate(a,cost)))
        pick = ctl.choose(options)
        if not pick:
            break
        u = next(unit for unit in bank if unit['id']==pick['id'])
        base = [v for v in ctl.route(kb,u['family']) if v!=u]
        available.remove(u['family'])
        a = counts[pick['key']]
        ranking = [x['id'] for x in sorted(options, key=lambda x: (x['fresh'],
                   x['voi_per_cost'], x['variance']/x['cost'], x['id']), reverse=True)]
        plan = dict(segment=seg, options=options, ranking=ranking,
                    selected=u['id'], background=base,
                    reason='explore, then two-step VoI per cost, variance tie-break')
        api.seal('decision-'+str(len(decisions)),plan)
        delta = []
        for j,t in enumerate(v for v in pool if public_family(v)==u['family']):
            replies = observe(api,rng,t,base,ctl.route(base+[u],public_family(t)),'P',4-2*j)
            x,y = [tasks.score(t,r) for r in replies]
            pairs.append(dict(task=t['id'],unit=u['id'],scores=[x,y]))
            if None not in (x,y):
                delta.append(y-x)
                a[y-x+1] += 1
        action = ctl.transition(kb,u,a) if len(delta)==2 else 'incomplete'
        decisions.append(dict(**plan, delta=delta, posterior=a.copy(),action=action,
                              estimate=ctl.mean(a), kb_hash=digest(kb)))


def ledger(api):
    rows = api.used
    if len({r['id'] for r in rows})!=len(rows) or (api.readonly and len(rows)!=len(api.history)):
        raise ValueError("unmatched attempt")
    if len(list(api.path.glob('receipt-*.json'))) != len(rows):
        raise ValueError("unmatched receipt")
    if len(list(api.path.glob('failed-*.json'))) != len(api.failures):
        raise ValueError('unmatched failure')
    reserve(api.c,rows,0,(rows[-1]['endMs']-rows[0]['startMs'])/1000,len(api.failures))
    events = [dict(id=r['id'],method='05A-01',task=r['id'],model=r['model'],
                   seed=str(api.protocol['seed']),stage='extraction' if r['id'].startswith('X') else 'rollout',
                   status='failed' if r['answer'] is None else 'ok',cpuMs=0,gpuMs=0,
                   **{k:r[k] for k in ['input','output','startMs','endMs']},
                   cached=r['cached'] or 0) for r in rows]
    script = """import {account} from './ledger.mjs';
    import {readFileSync} from 'node:fs';
    console.log(JSON.stringify(account(JSON.parse(readFileSync(0,'utf8')))));"""
    import json
    total = json.loads(subprocess.check_output(['node','--input-type=module','-e',script],
                        input=encode(events),text=True,env={}))
    usd = None if api.c.get('accounting') == 'tokens' else sum(r['usd'] for r in rows)
    held = carry(api.c)+len(api.failures)
    total.update(usd_upper_bound=usd,requests=len(rows)+held,unknown_usage_requests=held,
                 reserved_tokens=held*(MAX_INPUT+MAX_OUTPUT),
                 cached_known=sum(r['cached'] is not None for r in rows),
                 reasoning_known=sum(r['reasoning'] is not None for r in rows),
                 reasoning=sum(r['reasoning'] or 0 for r in rows),
                 device_times='unobserved, ledger zeros are placeholders only')
    api.seal('ledger',events)
    api.seal('costs',total)
    return total


def execute(folder, cfg, seed, readonly=False):
    api = Campaign(folder,protocol(cfg,seed,folder.name),readonly)
    rng = random.Random(seed)
    pools = tasks.pools(seed)
    api.seal('manifest',api.protocol['manifest'])
    api.seal('budget',{k:cfg[k] for k in ('requests','seconds','tokens','usd')})
    api.seal('lock',dict(protocol=digest(api.protocol)))
    consecutive = 0
    for j in range(3):
        ans = api.call('preflight:'+str(j),f'Return only the sum of {j+2} and seven.')
        consecutive = consecutive+1 if ans and ans.strip()==str(j+9) else 0
        if consecutive==2:
            break
    if consecutive!=2:
        raise ValueError('preflight failed')
    kb, bank, counts = [], [], {}
    experience, decisions, probes, snapshots, extractions = [], [], [], [], []
    for seg in range(3):
        before = kb.copy()
        winners = {}
        for t in pools['E'+str(seg)]:
            used = ctl.route(kb,public_family(t))
            q = question(t,used)
            ans = api.call('E:'+t['id'],q)
            result = tasks.score(t,ans)
            experience.append(dict(id=t['id'],family=public_family(t),injected=[u['id'] for u in used],score=result))
            if result==1:
                winners[public_family(t)] = (t,ans,q)
        # Prefer families not yet covered, tie-break by seeded permutation.
        families = list(winners)
        rng.shuffle(families)
        families.sort(key=lambda f:sum(u['family']==f for u in bank))
        for f in families:
            if sum(u['family']==f for u in bank) >= 1:
                extractions.append(dict(family=f, admitted=False,
                                        reason='family_already_represented'))
                continue
            if sum(e['admitted'] for e in extractions) >= 2:
                break
            t, ans, q = winners[f]
            uid = 'X:'+t['id']
            if any(u['id']==uid for u in bank):
                continue
            prompt = ("Extract the general reusable rule from this verified example in one "
                      "sentence of at most one hundred ninety ASCII characters. Use only English "
                      "letters, spaces, commas, periods, semicolons, and hyphens. Do not use "
                      "digits. State the operation and say to multiply by one thousand. Mention "
                      "thermal resistance, kelvin, and watt. Example: "+q+
                      " Verified answer: "+ans.strip()+" Rule:")
            reply = api.call(uid,prompt)
            text = (reply or '').strip()
            if text.lower().startswith('rule:'):
                text = text[5:].strip()
            u = candidate(t,text,uid)
            admitted = bool(u and all(v['text']!=text for v in bank))
            if admitted:
                bank.append(u)
            extractions.append(dict(uid=uid,source=t['id'],reply_digest=digest(text),
                                    admitted=admitted,reason=None if admitted else
                                    ('not_admissible' if not u else 'duplicate_text'),
                                    length=len(text)))
        if seg:
            combinations = [ctl.compose(x,y) for x in kb for y in kb if not x['parents'] and not y['parents']]
            new = next((u for u in combinations if u and u not in bank),None)
            if new:
                bank.append(new)
        if not bank and seg == 0:
            raise ValueError('no admissible extracted unit')
        measure(api,rng,seg,pools['P'+str(seg)],bank,kb,counts,decisions,probes)
        # Route-level approximation; no summing two effects in the same family.
        effects = {}
        for f in tasks.FAMILIES:
            old, new = ctl.route(before,f), ctl.route(kb,f)
            if old==new:
                effects[f]=0.
            else:
                change = next(d for d in reversed(decisions) if d['segment']==seg and
                              any(u['id']==d['selected'] for u in old+new))
                effects[f]=change['estimate']*(1 if change['action']=='activate' else -1)
        snap = dict(before=before,after=kb.copy(),segment=seg,effects=effects,
                    prediction=sum(effects.values())/4, bounds=[-1,1],
                    uncertainty='support only, no calibrated interval in development',
                    prefix=digest(api.used))
        api.seal('prediction-'+str(seg),snap)
        snapshots.append(snap)
    api.seal('units',bank)
    api.seal('extractions',extractions)
    api.seal('decisions',decisions)
    api.seal('experience',experience)
    api.seal('predictions',snapshots)
    # No H replies until all three predictions are durable. No state update after this line.
    answers = []
    for seg,snap in enumerate(snapshots):
        for t in pools['H'+str(seg)]:
            arms = [ctl.route(snap[k],public_family(t)) for k in ('before','after')]
            answers.extend((t['id'],r) for r in observe(api,rng,t,*arms,'H',2))
    scores = tasks.heldout(seed,answers)
    hrows = list(zip(scores[::2],scores[1::2]))
    api.seal('pairs',dict(probes=probes,heldout=[dict(task=answers[i*2][0],scores=list(v))
                                                  for i,v in enumerate(hrows)]))
    costs = ledger(api)
    api.seal('effects',{u['id']:stats.paired([r['scores'] for r in probes if r['unit']==u['id']]) for u in bank})
    audit = dict(complete_e=sum(e['score'] is not None for e in experience),n_e=len(experience),
                 used=any(e['injected'] for e in experience),
                 choice=any(len(d['options'])>1 for d in decisions),
                 reeval=any(not next(o['fresh'] for o in d['options'] if o['id']==d['selected'])
                            and d['delta'] for d in decisions),
                 p=stats.paired([p['scores'] for p in probes]),h=stats.paired(hrows),
                 changed=any(s['before']!=s['after'] for s in snapshots),
                 checkpoints=[dict(size=len(s['after']),predicted=s['prediction'],
                                   observed=stats.paired(hrows[4*i:4*i+4]))
                              for i,s in enumerate(snapshots)],costs=costs)
    api.seal('summary',audit)
    return audit
