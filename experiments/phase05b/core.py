"""Shared sealed-run utilities for Phase 05B experiments."""
import hashlib
import json
import math
import random
from pathlib import Path

from . import provider
from .provider import digest, encode, load, save


def file_hashes(files):
    return {str(f): digest(Path(f).read_text()) for f in files}


def protocol(cfg, seed, run, files, extra=None):
    out = dict(mode='live', run=run, seed=seed, config=cfg,
               code=file_hashes(files))
    if extra:
        out.update(extra)
    return out


def paired_stats(rows):
    """rows: list of (before, after) with 0/1/None."""
    complete = [(x, y) for x, y in rows if x is not None and y is not None]
    n = len(complete)
    if not n:
        return dict(planned=len(rows), complete=0, p=None, r=None, d=None,
                    h=None, table={}, mean=None,
                    bounds=[None, None], non_tie=None)
    table = {f'{x}{y}': complete.count((x, y)) for x in (0, 1) for y in (0, 1)}
    good = sum(x for x, y in complete)
    n01, n10 = table['01'], table['10']
    p = (n10 + table['11']) / n
    R = n01 / n
    D = n10 / n
    h = (n01 - n10) / n
    r = n01 / (table['00'] + n01) if table['00'] + n01 else None
    d = n10 / (n10 + table['11']) if n10 + table['11'] else None
    lo = sum((y if y is not None else 0) - (x if x is not None else 1)
             for x, y in rows)
    hi = sum((y if y is not None else 1) - (x if x is not None else 0)
             for x, y in rows)
    return dict(planned=len(rows), complete=n, p=p, r=r, d=d, h=h, table=table,
                mean=sum(y - x for x, y in complete) / n,
                non_tie=R + D, bounds=[lo / len(rows), hi / len(rows)])


def bootstrap_mean(values, reps=5000, seed=0, clusters=None):
    """Cluster bootstrap 95% percentile interval; values can be None."""
    values = [v for v in values if v is not None]
    if not values:
        return dict(mean=None, lo=None, hi=None, n=0)
    rng = random.Random(seed)
    means = []
    if clusters is None:
        for _ in range(reps):
            sample = [values[rng.randrange(len(values))] for _ in values]
            means.append(sum(sample) / len(sample))
    else:
        keys = sorted({c for c, v in clusters if v is not None})
        groups = {}
        for c, v in clusters:
            if v is not None:
                groups.setdefault(c, []).append(v)
        for _ in range(reps):
            chosen = [groups[keys[rng.randrange(len(keys))]] for _ in keys]
            flat = [v for g in chosen for v in g]
            means.append(sum(flat) / len(flat))
    means.sort()
    return dict(mean=sum(values) / len(values),
                lo=means[int(0.025 * reps)], hi=means[int(0.975 * reps)],
                n=len(values), reps=reps)


def wilson(k, n, z=1.96):
    if not n:
        return [None, None]
    p = k / n
    den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [max(0.0, center - half), min(1.0, center + half)]


def sample_tasks(seed, cells, per_cell, base=0):
    """cells: list of (family, modifier); returns deterministic task list."""
    from . import world
    seen, out = set(), []
    for i, (fam, mod) in enumerate(cells):
        for j in range(per_cell):
            out.append(world.unique(seed, fam, mod, base + i * 100 + j, seen))
    return out


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, sort_keys=True) + '\n')


def run_gate(protocol_obj, seed, manifest, cfg, folder, checks=None):
    return dict(protocol=digest(protocol_obj), seed=seed,
                manifest=digest(manifest), config=cfg, folder=str(folder),
                checks=checks or {})
