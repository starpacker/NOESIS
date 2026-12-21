"""Run from repository root. Only preflight and collect can dispatch live calls."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from . import pilot as p, stats, tasks

ROOT=Path('results/phase04r/goal01')


def estimate(c):
    one=p.worst(c)
    capacity=min(c['caps'][k]//v for k,v in one.items() if v)
    count=max(0,capacity-9)
    blocks=min(72,count//5)+min(288,max(0,count-360)//4)
    return dict(range=360,remaining=1152,preflight_max=9,max_requests=1521,
                reserved_tokens=1521*one['tokens'],microUSD=[0,1521*one['microUSD']],
                hypothetical=not c['live'],blocks_at_caps=blocks,authorized_blocks=0 if p.blockers(c) else blocks,
                missing=p.blockers(c),config_sha256=p.sha(p.dump(c)))


def ledger(out,events,c,mode):
    known=[]
    unknown=[]
    fee=0
    with (out/'ledger.jsonl').open('x') as f:
        for e in events:
            if e['mode']!=mode:
                raise ValueError('mode drift')
            if e['input'] is None:
                unknown.append(e['attempt_id'])
                print(p.dump(dict(id=e['attempt_id'],unavailable=True,reserved=p.worst(c))),file=f)
                continue
            a,b,d=c['microUSDperToken']
            if e['microUSD']!=(e['input']-e['cached'])*a+e['cached']*b+e['output']*d:
                raise ValueError('tariff mismatch')
            fee+=e['microUSD']
            item={k:e[k] for k in ('input','cached','output','cpuMs','startMs','endMs')}
            item.update(id=e['attempt_id'],method='04R-01-'+mode,model=e['model_version'],task=e['task_id'],
                        seed=str(e['seed']),gpuMs=0,stage='rollout',status='timeout' if e['status']=='timeout' else
                        'failed' if e['score'] is None else 'ok')
            known.append(item)
            print(p.dump(item),file=f)
    accounting={'totals':None,'within':None}
    if known:
        accounting=json.loads(subprocess.check_output(['node',p.HERE/'ledger.mjs'],text=True,
                             input=p.dump(dict(events=known,caps=c['caps']))))
    safe=True
    try:
        p.safe(c,events)
    except ValueError:
        safe=False
    budget_ok=bool(safe and accounting['within'] and not unknown and fee<=c['caps']['microUSD'] and len(events)<=c['caps']['requests'])
    cost=dict(mode=mode,requests=len(events),unknown=unknown,knownMicroUSD=fee,providerDeviceMs=None,
              liveRequests=len(events) if mode=='live' else 0,liveTokens=None if unknown else sum(e['input']+e['output'] for e in events) if mode=='live' else 0,
              liveMicroUSD=None if unknown else fee if mode=='live' else 0,withinAll=budget_ok,**accounting)
    p.write(out/'costs.json',cost)
    return cost


def quality(plan,events,rows):
    actual=[e for e in events if e['arm']!='preflight']
    attempts={(e['block_id'],e['arm']) for e in actual}
    valid={(e['block_id'],e['arm']) for e in actual if e['score'] is not None}
    complete=[b for b in plan if all((b['block_id'],a) in valid for a in p.CORE)]
    counts={m:sum(b['model_version']==m for b in complete) for m in sorted({b['model_version'] for b in plan})}
    cells={}
    for r in rows:
        k=r['model_version']+':'+r['skill_id']
        cells[k]=cells.get(k,0)+int(not r['missing'])
    arm_stats={}
    for a in p.CORE+['Bp']:
        arm=[e for e in actual if e['arm']==a and e['score'] is not None]
        arm_stats[a]=dict(complete=len(arm),format=sum(e['parsed']=='format' for e in arm),
                          unknown=sum(e['parsed']=='unknown' for e in arm),refusal=sum(e['status']=='refusal' for e in arm))
    scheduled=sum(all((b['block_id'],a) in attempts for a in p.CORE) for b in plan)
    ok=(scheduled==360 and len(complete)>=342 and min(counts.values())>=114 and len(cells)==36 and min(cells.values())>=18
        and arm_stats['Bp']['complete']>=68 and all(v['complete'] and v['format']<=.05*v['complete'] for v in arm_stats.values()))
    return dict(scheduled=scheduled,complete=len(complete),by_model=counts,by_cell=cells,arms=arm_stats,
                valid_pairs=sum(cells.values()),pair_rows=len(rows),attempts=len(events),
                planned_attempts=sum(len(b['arms']) for b in plan),range_check=p.range_check(plan,events)),ok


def gates(pr,c,observed,acquired,summary,cost,validation,tests,replay_ok=False):
    mode=pr['mode']
    offline=mode!='live'
    result={}
    def gate(name,value,threshold,n,ok,path,reason=''):
        status='PASS' if ok else 'FAIL'
        if name!='G0' and offline:
            status='BLOCKED'
            reason='No live pilot; mock diagnostics only' if mode=='mock' else 'No authorized development roster or budget'
        result[name]=dict(observed=value,threshold=threshold,denominator=n,status=status,
                          reason=reason or ('met' if ok else 'threshold not met'),evidence_path=path)
    g0=validation['checked']>=2400 and not validation['disagreements'] and all(tests.values())
    overall=summary.get('overall') or {}
    g4_ok=bool(observed.get('scheduled')==360 and observed.get('pair_rows')==720
               and len(observed.get('by_cell',{}))==36 and overall.get('status')=='ok'
               and all(overall.get(k) is not None for k in ('h','lower','upper','R','D','p','r','d'))
               and summary.get('bootstrap_reps')==stats.REPS)
    g5_ok=bool(cost['withinAll'] and replay_ok and observed.get('attempts')==cost['requests']
               and observed.get('scheduled')==360
               and observed.get('attempts',0)>=observed.get('planned_attempts',1))
    gate('G0',dict(checked=validation['checked'],disagreements=validation['disagreements'],**tests),'2400, zero disagreements, all regressions and freeze',2400,g0,'validation.json')
    gate('G1',dict(slots=len(c['models']),generators=6,skills=12,levels=4,instances=120,lock=True),
         '3 versioned dev models, >=2 families, locked development design',120,not offline,'lock.json')
    gate('G2',observed,'360 scheduled, 342 complete, 114/model, 18/cell, 68 repeats, format <=5% per arm',360,acquired,'missing.csv')
    gate('G3',summary['range_observed'],'3 mixed generators [0.15,0.85] per model, both domains, gap >=0.10',6,summary['range_ok'],'range.csv')
    gate('G4',dict(pairs=observed.get('pair_rows'),valid_pairs=observed['valid_pairs'],scheduled=observed['scheduled'],
                   bootstrap=summary['bootstrap_reps'],algebra=overall.get('status'),
                   missing_bounds=all(overall.get(k) is not None for k in ('lower','upper'))),
         'paired algebra, missing bounds, repeat and power tables',720,g4_ok,'effects.csv')
    gate('G5',dict(attempts=cost['requests'],known_events=observed.get('attempts'),unknown=len(cost['unknown']),
                   within=cost['withinAll'],scheduled=observed['scheduled'],replay=replay_ok),
         'all attempts reconciled, no unknown usage, within caps, replay identical',cost['requests'],g5_ok,'costs.json')
    passed=all(g['status']=='PASS' for g in result.values())
    action=('BLOCKED' if offline or not g0 else 'INCOMPLETE' if not acquired else
            'REVISE_RANGE' if not summary['range_ok'] else 'REVIEW' if passed else 'BLOCKED')
    return dict(mode=mode,gates=result,software_status=result['G0']['status'],live_status=result['G2']['status'],
                measurement_status='PASS' if passed else action,cost_status=result['G5']['status'],next_action=action,
                eligible_for_review_02=passed,replay_ok=bool(replay_ok))


def replay(src,out,replay_ok=True):
    c,pr,plan=p.check(src)
    events=p.readlog(src)
    if (src/'pending').exists():
        raise ValueError('unreconciled pending attempt')
    mode=pr['mode']
    if mode=='blocked' and events:
        raise ValueError('unexpected data')
    rows=p.pair(plan,events)
    for name,table in [('pairs', [r for r in rows if not r['missing']]),('missing',rows)]:
        with (out/(name+'.csv')).open('x') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(table)
    summary=stats.report(rows if events else [],out,pr['seed'],mode)
    observed,ok=quality(plan,events,rows)
    cost=ledger(out,events,c,mode)
    validation=tasks.validate(pr['seed'])
    checks=p.load(src/'checks.json')
    p.write(out/'validation.json',validation)
    p.write(out/'summary.json',summary)
    p.write(out/'gate.json',gates(pr,c,observed,ok,summary,cost,validation,checks,replay_ok))


def hashes(src):
    return ''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in sorted(src.iterdir()) if f.name!='checksums.txt')


def verify(src):
    if (src/'checksums.txt').exists() and hashes(src)!=(src/'checksums.txt').read_text():
        raise ValueError('checksum mismatch')
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)
        gate=p.load(src/'gate.json') if (src/'gate.json').exists() else {}
        replay(src,dest,replay_ok=bool(gate.get('replay_ok')))
        for f in dest.iterdir():
            if f.suffix!='.png' and f.read_bytes()!=(src/f.name).read_bytes():
                raise ValueError('replay mismatch: '+f.name)
    print('verified',src)


def freeze_check():
    """Run frozen split verification only against a trusted root with seed."""
    trusted=Path(os.getenv('NOESIS_FREEZE_ROOT','.'))
    files=('benchmark.mjs','benchmark.lock.json','freeze.mjs')
    if not (trusted/'.evaluation/seed').is_file():
        return False
    if not all((trusted/f).is_file() and (trusted/f).read_bytes()==Path(f).read_bytes() for f in files):
        return False
    return subprocess.run(['node','freeze.mjs'],cwd=trusted,capture_output=True).returncode==0


def mark_replay_ok(src):
    """After an independent replay matches, recompute gate with replay_ok=true."""
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)
        replay(src,dest,replay_ok=True)
        (src/'gate.json').write_bytes((dest/'gate.json').read_bytes())


def analyze(src):
    if (src/'checksums.txt').exists():
        raise FileExistsError('sealed run')
    checks={}
    root=Path.cwd()
    test_cmds=[('node',['node','--test','phase00.test.mjs',*map(str,sorted(root.glob('experiments/phase*/*.test.mjs')))]),
               ('python',[sys.executable,'-m','unittest','discover','-s','experiments/phase04r','-p','test_*.py'])]
    checks['freeze']=freeze_check()
    for key,cmd in test_cmds:
        checks[key]=subprocess.run(cmd,capture_output=True).returncode==0
    p.write(src/'checks.json',checks)
    replay(src,src,replay_ok=False)
    verify(src)
    mark_replay_ok(src)
    verify(src)
    with (src/'checksums.txt').open('x') as f:
        f.write(hashes(src))
    print('next_action:',p.load(src/'gate.json')['next_action'])


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('cmd',choices=['validate','plan','run','preflight','collect','analyze','verify'])
    ap.add_argument('--stage',choices=['range','remaining'])
    ap.add_argument('--mode',choices=['mock','live','blocked'],default='blocked')
    ap.add_argument('--config',type=Path,default=p.HERE/'pilot.example.json')
    ap.add_argument('--seed',type=int,default=4101)
    ap.add_argument('--run-id')
    args=ap.parse_args()
    if args.cmd=='validate':
        v=tasks.validate(args.seed)
        print(v['checked'],v['disagreements'])
        return int(bool(v['disagreements']))
    c=p.load(args.config)
    if args.cmd=='plan':
        print(p.dump(estimate(c)))
        return
    if not re.fullmatch('[a-zA-Z0-9_-]+',args.run_id or ''):
        ap.error('supply a unique --run-id')
    out=(ROOT/'mock' if args.mode=='mock' else ROOT)/args.run_id
    if args.cmd=='run':
        print(p.dump(estimate(c)),flush=True)
        if args.mode=='live' and tasks.validate(args.seed)['disagreements']:
            raise ValueError('invalid generator')
        p.init(out,c,args.seed,args.mode)
        if args.mode=='live':
            return
        if args.mode=='mock':
            print(p.collect(out,'range'))
            print(p.collect(out,'remaining'))
        analyze(out)
    elif args.cmd in ('collect','preflight'):
        if args.mode!='live' or p.load(out/'protocol.json')['mode']!='live' or (args.cmd=='collect' and not args.stage):
            ap.error('explicit --mode live, locked live run and stage required')
        print(p.collect(out,'preflight' if args.cmd=='preflight' else args.stage))
    elif args.cmd=='analyze':
        analyze(out)
    else:
        verify(out)


if __name__=='__main__':
    sys.exit(main())