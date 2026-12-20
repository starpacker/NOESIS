"""Run from repository root. Only run --mode live may dispatch."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from . import pilot, tasks, stats, service
from .service import ROOT, LIMITS, check_config, digest, encode, load, save, prior


def software(seed):
    checks = tasks.validate(seed)
    for name, cmd in [('node', ['node','--test','phase00.test.mjs',
                                *map(str,sorted(Path('experiments').glob('phase*/*.test.mjs')))]),
                      ('python',[sys.executable,'-m','unittest','discover','-s','experiments/phase05a',
                                 '-p','test_*.py'])]:
        r = subprocess.run(cmd,capture_output=True,text=True)
        checks[name] = dict(ok=r.returncode==0,summary=(r.stdout if name=='node' else r.stderr).splitlines()[-8:])
    # Never create a replacement split when the private evaluator is absent.
    checks['freeze'] = 'BLOCKED'
    trusted = Path(os.getenv('NOESIS_FREEZE_ROOT','.'))
    files = ('benchmark.lock.json','benchmark.mjs','freeze.mjs')
    if (trusted/'.evaluation/seed').is_file() and all((trusted/f).is_file() and
            (trusted/f).read_bytes()==Path(f).read_bytes() for f in files):
        run = subprocess.run(['node','freeze.mjs'],cwd=trusted,capture_output=True,env={'PATH':os.environ['PATH']})
        checks['freeze'] = 'PASS' if run.returncode==0 else 'FAIL'
        checks['freeze_digest'] = digest(run.stdout.decode())
    return checks


def run_status(audit, checks, reviewed):
    s = (checks['freeze']=='PASS' and checks['checked']>=400 and checks['per_family']>=100
            and checks['max_relative_error']<=1e-10 and all(checks[k]['ok'] for k in ('node','python')))
    gates = stats.gates(dict(audit, verified=reviewed),s)
    status = 'PASS' if all(gates.values()) else (
        'BLOCKED' if not s or not reviewed else 'INCOMPLETE' if not gates['L'] or not gates['P']
        else 'NOT_DEMONSTRATED')
    return dict(status=status,gates=gates,summary=audit,software=checks)


def verify(folder, cfg, seed):
    audit = pilot.execute(folder,cfg,seed,readonly=True)
    files = {p.name:digest(p.read_text()) for p in folder.iterdir()
             if p.name not in ('checksums.json','gate.json','review.json','report.md','checkpoints.svg')}
    if (folder/'checksums.json').exists():
        if files != load(folder/'checksums.json'):
            raise ValueError("file hash mismatch")
    else:
        save(folder/'checksums.json',files)
    # Human provider-side reconciliation cannot be inferred from local hashes.
    review = load(folder/'review.json') if (folder/'review.json').exists() else {}
    reviewed = (review.get('checked_digest')==digest(files) and
                bool(review.get('provider_audit_reference')) and
                review.get('receipts_checked')==audit['costs']['requests'])
    result = run_status(audit,software(seed),reviewed)
    result['review_digest'] = digest(files)
    if not reviewed:
        result['gates']['I']='PENDING_EXTERNAL_RECONCILIATION'
    (folder/'gate.json').write_text(encode(result))
    lines = ['# 05A-01 / '+folder.name, '', 'Status **'+result['status']+'**', '',
             '| Segment | Active | Predicted | Observed | Complete |',
             '|---|---|---|---|---|']
    for i,row in enumerate(audit['checkpoints']):
        v=row['observed']
        lines.append(f"| {i+1} | {row['size']} | {row['predicted']} | {v['mean']} | {v['complete']} |")
    (folder/'checkpoints.svg').write_text(stats.chart(audit['checkpoints']))
    (folder/'report.md').write_text('\n'.join(lines)+'\n\n~~~json\n'+json.dumps(result,indent=2)+'\n~~~\n')
    return result


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('cmd',choices=['validate','plan','run','verify','offline'])
    ap.add_argument('--seed',type=int,default=5101)
    ap.add_argument('--config',default='experiments/phase05a/pilot.example.json')
    ap.add_argument('--mode',choices=['live','offline'],default='offline')
    ap.add_argument('--run-id',default='dev5101')
    args=ap.parse_args()
    if not re.fullmatch('[A-Za-z0-9_-]{1,64}',args.run_id):
        ap.error('invalid run id')
    cfg=load(Path(args.config))
    if args.cmd=='validate':
        return tasks.validate(args.seed)
    if args.cmd=='offline':
        return software(args.seed)
    if args.cmd=='plan':
        issues=[]
        try:
            check_config(cfg)
        except ValueError as e:
            issues.append(str(e))
        try:
            service.secret()
        except RuntimeError as e:
            issues.append(str(e))
        history = prior(time.time())
        if history['expired'] and not service.amended(cfg):
            issues.append('cross-run collection window exhausted')
        accounting = cfg.get('accounting','usd')
        if history['tokens'] is None and not service.amended(cfg):
            issues.append('diagnostic token usage unknown')
        if accounting!='tokens' and history['usd'] is None:
            issues.append('diagnostic cost unknown')
        return dict(limits={k:cfg[k] for k in LIMITS}, accounting=accounting, core=105, prior=history,issues=issues,
                reserved_tokens=service.carry(cfg)*(service.MAX_INPUT+service.MAX_OUTPUT),
                    manifest=digest(tasks.pools(args.seed)))
    if args.mode!='live':
        ap.error("Live mode must be explicit. Simulated trial generation disabled.")
    folder=ROOT/args.run_id
    if args.cmd=='run':
        tasks.validate(args.seed)
        pilot.execute(folder,cfg,args.seed)
    return verify(folder,cfg,args.seed)


if __name__=='__main__':
    os.umask(0o077)
    print(json.dumps(main(),indent=2))
