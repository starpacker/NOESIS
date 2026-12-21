"""Development calibration for B1 relevance-policy forgetting curve."""
import concurrent.futures
import sys
import time
from pathlib import Path

from . import core, provider, world


def run_k(seed, k, per_cell=1):
    tasks = world.pool(seed, per_cell=per_cell)
    lib = list(world.UNITS)
    cfg = dict(model='GPT-5.4', served='GPT-5.4', max_requests=80,
               max_tokens=120000)
    folder = Path(f'results/phase05b/live/devb1rel/s{seed}/k{k}')
    pr = core.protocol(cfg, seed, f'devb1rel-{seed}-k{k}',
                       ['experiments/phase05b/world.py'])
    api = provider.Provider(folder, cfg, pr)
    rows = []
    for t in tasks:
        p, chosen = world.policy_prompt(t, lib, k)
        ans = api.call(f'k{k}:{t["id"]}', p)
        rows.append(dict(id=t['id'], chosen=chosen,
                         score=world.score(t, ans)))
    return seed, k, rows, api.costs()


if __name__ == '__main__':
    seeds = [int(x) for x in sys.argv[1:]] or [7602, 7603]
    jobs = [(s, k) for s in seeds for k in range(9)]
    t0 = time.time()
    out = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        for seed, k, rows, costs in ex.map(lambda a: run_k(*a), jobs):
            out.setdefault(seed, {})[k] = dict(rows=rows, costs=costs)
            print('done', seed, k, sum(r['score'] or 0 for r in rows),
                  '/', len(rows), costs['tokens'], flush=True)
    import json
    for seed in seeds:
        path = Path(f'results/phase05b/live/devb1rel/s{seed}/summary.json')
        path.write_text(json.dumps(out[seed], indent=2, sort_keys=True) + '\n')
    print('wall', time.time() - t0)
