"""Parallel sharded live caller with per-shard sealed receipts."""
import concurrent.futures
import threading
from pathlib import Path

from . import core, provider


class Pool:
    def __init__(self, root, cfg, seed, name, files, extra=None, n=12,
                 readonly=False):
        self.root = Path(root)
        self.cfg = cfg
        self.files = files
        self.protocols = []
        self.shards = []
        for i in range(n):
            pr = core.protocol(cfg, seed, f'{name}-s{i:02d}', files, extra)
            self.protocols.append(pr)
            self.shards.append(provider.Provider(
                self.root / f'shard{i:02d}', cfg, pr, readonly=readonly))
        self.lock = threading.Lock()

    def run(self, jobs, workers=None):
        """jobs: list of (label, prompt). Returns answers in input order."""
        n = len(self.shards)
        chunks = [[] for _ in range(n)]
        for idx, job in enumerate(jobs):
            chunks[idx % n].append((idx, job))
        out = [None] * len(jobs)

        def work(si):
            api = self.shards[si]
            for idx, (label, prompt) in chunks[si]:
                ans = api.call(label, prompt)
                with self.lock:
                    out[idx] = ans

        with concurrent.futures.ThreadPoolExecutor(max_workers=n) as ex:
            list(ex.map(work, range(n)))
        return out

    def costs(self):
        agg = dict(requests=0, input=0, output=0, tokens=0, failed=0,
                   wallMs=0, usd_upper_bound=None, cached_known=0,
                   reasoning_known=0, reasoning=0)
        for api in self.shards:
            c = api.costs()
            for k in ('requests', 'input', 'output', 'tokens', 'failed',
                      'cached_known', 'reasoning_known', 'reasoning'):
                agg[k] += c[k]
            agg['wallMs'] = max(agg['wallMs'], c['wallMs'])
        return agg

    def seal(self, name, value):
        for api in self.shards:
            api.seal(name, value)

    def attempts(self):
        rows = []
        for si, api in enumerate(self.shards):
            for r in api.used:
                rows.append(dict(shard=si, **r))
        return rows
