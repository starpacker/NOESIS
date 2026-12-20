"""Record offline evidence only. No inference calls or generated completions."""
import sys
import time
from pathlib import Path
from .cli import software
from .service import digest, load, prior, save

ROOT = Path('results/phase05a/server-audit-20261220')


def evaluate(at):
    checks = software(5101)
    for name in ('node', 'python'):
        checks[name]['summary'] = [s for s in checks[name]['summary'] if 'duration_ms' not in s and not s.startswith('Ran ')]
    history = prior(at)
    if not history['expired']:
        raise ValueError('not the expired-window audit')
    passed = (checks['freeze']=='PASS' and checks['checked']>=400 and checks['per_family']>=100
              and checks['disagreements']==0 and checks['node']['ok'] and checks['python']['ok'])
    return dict(at=at, software=checks, history=history, inference_receipts=0,
                status='BLOCKED', gates=dict(S='PASS' if passed else 'BLOCKED',
                **{k:'BLOCKED' for k in 'LKPI'}))


if __name__ == '__main__':
    path = ROOT/'gate.json'
    if sys.argv[1:]==['--record']:
        ROOT.mkdir(exist_ok=True)
        save(path,evaluate(int(time.time())))
    stored = load(path)
    if digest(stored)!=digest(evaluate(stored['at'])):
        raise ValueError('audit mismatch')
    print(stored)