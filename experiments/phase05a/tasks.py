"""Series of parallel stages. Reference solvers never enter service prompts."""
import json
import math
import random
import subprocess
import sys

FAMILIES = ("series", "parallel", "flow", "units")


def make(seed, family, index):
    rng = random.Random(f"{seed}:{family}:{index}")
    n = 2 + 2 * (index % 2)
    sizes = {"series": [1] * n, "parallel": [n], "flow": [1, n],
             "units": [n, 1]}[family]
    groups = [[rng.randrange(101, 999) for _ in range(size)] for size in sizes]
    dt = rng.randrange(11, 91)
    scale = 1000 if family == "units" else 1
    unit = "mK/W" if scale > 1 else "K/W"
    target = (f"heat flow in W for a {dt} K drop" if family == "flow"
              else "equivalent resistance in K/W")
    text = (f"Steady thermal network. Stages in series, each inner list gives "
            f"parallel resistances in {unit}: {groups}. Compute {target}. "
            "Return only one number with at least eight significant digits.")
    return dict(id=f"{family}-{index}", family=family, text=text,
                groups=groups, scale=scale, dt=dt)


def pools(seed):
    items = {}
    for section, start, width in [('E', 0, 2), ('P', 6, 2), ('H', 12, 1)]:
        for segment in range(3):
            items[section + str(segment)] = [
                make(seed, f, start + width * segment + j)
                for f in FAMILIES for j in range(width)]
    rows = sum(items.values(), [])
    if (len({t['id'] for t in rows}) != 60 or len({' '.join(t['text'].lower().split()) for t in rows}) != 60
            or len({tuple(sorted(tuple(sorted(g)) for g in t['groups'])) for t in rows}) != 60):
        raise ValueError("duplicate instance")
    return items


def reduce_network(t):
    resistance = sum(1 / sum(t['scale'] / v for v in g) for g in t['groups'])
    return t['dt'] / resistance if t['family'] == 'flow' else resistance


def nodal(t):
    # Ground the last node, inject one watt at the first; solve G T = b.
    n = len(t['groups'])
    a = [[0.] * (n + 1) for _ in range(n)]
    a[0][-1] = 1.
    for i, group in enumerate(t['groups']):
        for value in group:
            conductance = 1 / (value / t['scale'])
            a[i][i] += conductance
            if i + 1 < n:
                a[i+1][i+1] += conductance
                a[i+1][i] -= conductance
                a[i][i+1] -= conductance
    for j in range(n):
        a[j] = [x / a[j][j] for x in a[j]]
        for i in range(n):
            if i != j:
                a[i] = [x - a[i][j] * y for x, y in zip(a[i], a[j])]
    r = a[0][-1]
    return t['dt'] / r if t['family'] == 'flow' else r


def validate(seed):
    pools(seed)
    diffs = []
    for f in FAMILIES:
        for i in range(100):
            task = make(seed + 10000, f, i)
            v, w = reduce_network(task), nodal(task)
            diffs.append(abs(v - w) / v)
    if any(not math.isfinite(d) or d > 1e-10 for d in diffs):
        raise ValueError("solver disagreement")
    return dict(checked=len(diffs), per_family=100, max_relative_error=max(diffs),
                disagreements=sum(d > 1e-10 for d in diffs))


def score(task, answer):
    if answer is None:
        return None
    try:
        x = float(answer)
    except (ValueError, TypeError):
        return 0
    return int(math.isfinite(x) and math.isclose(x, nodal(task), rel_tol=1e-6, abs_tol=1e-10))


def heldout(seed, answers):
    # No service credentials, snapshots or learning code passed to this process.
    data = json.dumps([seed, answers])
    return json.loads(subprocess.check_output(
        [sys.executable, '-I', __file__], input=data, text=True, env={}))


if __name__ == '__main__':
    seed, answers = json.load(sys.stdin)
    lookup = {t['id']: t for k, tasks in pools(seed).items() if k.startswith('H') for t in tasks}
    print(json.dumps([score(lookup[key], reply) for key, reply in answers]))
