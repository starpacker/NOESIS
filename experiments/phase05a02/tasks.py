"""House-v2 thermal-network development world for GOAL 05A-02.

Six segments x four families x five instances give 120 experience tasks per
stream. Probe and blind pools are disjoint by index and normalized text. All
answers are exact integers; two independent solvers cross-check them.
"""
import json
import math
import random
import re
import subprocess
import sys

FAMILIES = ("series", "parallel", "flow", "units")
MULT = 1000.0
SEGMENTS = 6
RULES = {
    "series": ("House-v2 rule: add all resistances in kelvin per watt, then "
               "multiply the sum by one thousand to report the equivalent "
               "resistance in millikelvin per watt."),
    "parallel": ("House-v2 rule: add the reciprocals of all resistances in "
                 "kelvin per watt, take the reciprocal of the sum, then "
                 "multiply by one thousand to report the equivalent resistance "
                 "in millikelvin per watt."),
    "flow": ("House-v2 rule: multiply the temperature drop in kelvin by one "
             "thousand, then divide by the equivalent resistance in kelvin per "
             "watt to report heat flow in milliwatts."),
    "units": ("House-v2 rule: multiply the resistance in kelvin per watt by "
              "one thousand to convert it to House-v2 millikelvin per watt."),
}


def make(seed, family, index, salt=0):
    if family not in FAMILIES or type(index) is not int or index < 0:
        raise ValueError("bad task key")
    rng = random.Random(f"{seed}:house2:{family}:{index}:{salt}")
    hard = bool(index % 2)
    if family == "series":
        vals = [rng.randrange(101, 999) for _ in range(4 if hard else 2)]
        body = (f"House-v2 thermal network. Resistances in K/W: {vals} are in "
                "series. Compute the House-v2 equivalent resistance. Return "
                "only one number.")
        answer, unit, kind = sum(vals) * MULT, "mK/W", "resistance"
    elif family == "parallel":
        if hard:
            x = 3 * rng.randrange(101, 999)
            vals = [x, x, x]
        else:
            x = rng.randrange(101, 999)
            vals = [x, x]
        body = (f"House-v2 thermal network. Resistances in K/W: {vals} are in "
                "parallel. Compute the House-v2 equivalent resistance. Return "
                "only one number.")
        answer, unit, kind = (x / len(vals)) * MULT, "mK/W", "resistance"
    elif family == "flow":
        req = (rng.choice([125, 200, 250, 400, 500, 800, 1000]) if hard
               else rng.choice([100, 200, 250, 500, 1000]))
        dt = rng.randrange(11, 91)
        while (1000 * dt) % req:
            dt += 1
            if dt > 180:
                dt = 11
        answer = (dt / req) * MULT
        body = (f"House-v2 thermal network. Equivalent resistance is {req} "
                f"K/W. Temperature drop is {dt} K. Compute the House-v2 heat "
                "flow. Return only one number.")
        vals = [req]
        unit, kind = "mW", "heat flow"
    else:
        v = round((rng.randrange(101, 999) / 1000.0 if hard
                   else rng.randrange(2000, 9000) / 1000.0), 3)
        body = (f"House-v2 unit conversion. Convert {v} K/W to House-v2 "
                "resistance units. Return only one number.")
        answer, unit, kind = v * MULT, "mK/W", "conversion"
        vals = [v]
    return dict(id=f"{family}-{index}", family=family, text=body,
                rule=RULES[family], answer=answer, unit=unit, kind=kind,
                vals=vals, hard=hard)


def _unique(seed, fam, index, seen):
    for salt in range(64):
        t = make(seed, fam, index, salt)
        key = " ".join(t["text"].lower().split())
        if key not in seen:
            seen.add(key)
            return t
    raise ValueError("cannot generate unique instance")


def pools(seed):
    """Return E0..E5 (20 each), P0..P5 (8 each), H0..H5 (4 each)."""
    items = {}
    seen = set()
    for s in range(SEGMENTS):
        e = []
        for f_i, fam in enumerate(FAMILIES):
            for j in range(5):
                t = _unique(seed, fam, 100 + s * 5 + j, seen)
                t["source"] = (j == 0)
                e.append(t)
        items[f"E{s}"] = e
        items[f"P{s}"] = [_unique(seed, fam, 1000 + s * 8 + f_i * 2 + j, seen)
                          for f_i, fam in enumerate(FAMILIES) for j in range(2)]
        items[f"H{s}"] = [_unique(seed, fam, 2000 + s * 4 + f_i, seen)
                          for f_i, fam in enumerate(FAMILIES)]
    rows = sum(items.values(), [])
    ids = [t["id"] for t in rows]
    texts = [" ".join(t["text"].lower().split()) for t in rows]
    if len(set(ids)) != len(rows) or len(set(texts)) != len(rows):
        raise ValueError("duplicate instance")
    if len({t["rule"] for t in rows}) != 4:
        raise ValueError("rule drift")
    if len(rows) != 120 + 48 + 24:
        raise ValueError("pool size drift")
    return items


def reduce_network(task):
    vals, fam, text = task["vals"], task["family"], task["text"]
    if fam == "series":
        return sum(vals) * MULT
    if fam == "parallel":
        return (1.0 / sum(1.0 / v for v in vals)) * MULT
    if fam == "flow":
        req = float(re.search(r"Equivalent resistance is ([0-9.]+) K/W", text).group(1))
        dt = int(re.search(r"Temperature drop is (\d+) K", text).group(1))
        return (dt / req) * MULT
    v = float(re.search(r"Convert ([0-9.]+) K/W", text).group(1))
    return v * MULT


def nodal(task):
    text, fam = task["text"], task["family"]
    if fam == "flow":
        req = float(re.search(r"Equivalent resistance is ([0-9.]+) K/W", text).group(1))
        dt = float(re.search(r"Temperature drop is ([0-9.]+) K", text).group(1))
        return (dt / req) * MULT
    if fam == "units":
        v = float(re.search(r"Convert ([0-9.]+) K/W", text).group(1))
        return v * MULT
    nums = [float(x) for x in re.search(r"K/W: \[([^\]]+)\]", text).group(1).split(",")]
    if fam == "series":
        return sum(nums) * MULT
    return (1.0 / sum(1.0 / v for v in nums)) * MULT


def validate(seed):
    pools(seed)
    diffs = []
    for f in FAMILIES:
        for i in range(100):
            task = make(seed + 10000, f, i)
            v, w = reduce_network(task), nodal(task)
            if v == 0 or not math.isfinite(v) or not math.isfinite(w):
                raise ValueError("non-finite solver value")
            if not math.isclose(v, round(v), rel_tol=0, abs_tol=1e-7):
                raise ValueError("non-integer reference value")
            diffs.append(abs(v - w) / abs(v))
    if any(not math.isfinite(d) or d > 1e-10 for d in diffs):
        raise ValueError("solver disagreement")
    return dict(checked=len(diffs), per_family=100, max_relative_error=max(diffs),
                disagreements=sum(d > 1e-10 for d in diffs))


def score(task, answer):
    if answer is None:
        return None
    try:
        x = float(answer.strip())
    except (ValueError, TypeError, AttributeError):
        return 0
    truth = nodal(task)
    return int(math.isfinite(x) and math.isclose(x, truth, rel_tol=1e-6, abs_tol=1e-10))


def heldout(seed, answers):
    data = json.dumps([seed, answers])
    return json.loads(subprocess.check_output(
        [sys.executable, '-I', __file__], input=data, text=True, env={}))


if __name__ == '__main__':
    seed, answers = json.load(sys.stdin)
    lookup = {t['id']: t for s in range(SEGMENTS)
              for t in pools(seed)[f'H{s}']}
    print(json.dumps([score(lookup[key], reply) for key, reply in answers]))
