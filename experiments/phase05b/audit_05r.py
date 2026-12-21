"""Read-only diagnostic for 973b08e. Run from repo root with python3 -m experiments.phase05b.audit_05r."""
import csv
import hashlib
import json
from pathlib import Path
from statistics import mean
from . import world, bank

E = Path("results/phase05b/evidence")
CHECKS = json.loads((E/"checksums.json").read_text())


def read(name):
    data = (E/name).read_bytes()
    if hashlib.sha256(data).hexdigest() != CHECKS[name]:
        raise ValueError("hash mismatch " + name)
    if name.endswith(".csv"):
        return list(csv.DictReader(data.decode().splitlines()))
    return json.loads(data)


def forgetting():
    rows = read("b1/curve.csv")
    def vector(key):
        return [float(r[key]) for r in rows]
    v = vector("measured_ver")
    def curve_mae(key):
        a = vector(key)
        return mean(abs((x-a[-1])-(y-v[-1])) for x,y in zip(a,v))
    return dict(verification_curve_mae={k:curve_mae(k) for k in ("predicted","naive")},
                selected_k=max(range(len(rows)),key=vector("measured_sel").__getitem__),
                verification_best=[k for k,y in enumerate(v) if y==max(v)])


def measurement():
    labels = read("b2/labels.json")["labels"]
    counts = next(r for r in read("b2/probe_counts.csv") if r["strategy"]=="decision_value")
    # A diagnostic of the fixed inclusion prior in run_b2.py, not a deployable strategy.
    return dict(n=len(labels), unprobed=sorted(c for c in labels if int(counts[c])==0),
                matches_prior_only=sum((c in ("E","F")) == v["include"] for c,v in labels.items()))


def composition():
    rows = read("b3/test_results.json")["rows"]
    design = world.heldout_design()
    rates = {}
    for group in ("heldout","seen_matched"):
        rates[group] = {}
        for cond in sorted({r["cond"] for r in rows}):
            arm = [r for r in rows if r["cond"]==cond and (r["family"],r["modifier"]) in design[group]]
            if len(arm)!=16 or len({r["task"] for r in arm})!=16:
                raise ValueError("unbalanced cell")
            rates[group][cond] = mean(r["score"] for r in arm)
    lengths = {}
    for f,m in design["heldout"]:
        ids = [world.FAMILY_UNIT[f], *world.MODIFIER_UNITS[m]]
        long = [world.UNIT_TEXT[u] for u in ids]
        short = [bank.ATOMS[u]["short"] for u in ids]
        joint = [r for r in rows if (r["family"],r["modifier"],r["cond"])==(f,m,"joint")]
        if not all(r["rule_bytes"]==len(long[0].encode()) for r in joint):
            raise ValueError("check actual joint truncation")
        lengths[f+"-"+m] = dict(long_joint=len(" | ".join(long).encode()),
                               short_joint=len(" | ".join(short).encode()),actual_joint=joint[0]["rule_bytes"])
    return dict(rates=rates,bytes_by_cell=lengths,
                held_noesis_minus_bare=rates["heldout"]["noesis"]-rates["heldout"]["bare"],
                seen_bare_minus_noesis=rates["seen_matched"]["bare"]-rates["seen_matched"]["noesis"])


def drift(seed):
    data = read(f"b4/seed{seed}_conditions.json")
    a,b = [data[k]["history"] for k in ("noesis","local_active")]
    def rows(history):
        return {(w["window"],r["task"]):r for w in history for r in w["rows"]}
    x,y = map(rows,(a,b))
    if x.keys()!=y.keys() or len(x)!=64:
        raise ValueError("nonpaired B4")
    return dict(matched_versions=sum(x[i]["version"]==y[i]["version"] for i in x),
                discordant_scores=[i for i in x if x[i]["score"]!=y[i]["score"]],
                probes_by_method=[2*sum(len(w["probes"]) for w in z) for z in (a,b)])


if __name__=="__main__":
    print(json.dumps(dict(B1=forgetting(),B2=measurement(),B3=composition(),
                          B4={s:drift(s) for s in (8504,8505)}),indent=2,sort_keys=True))
