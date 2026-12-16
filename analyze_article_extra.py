"""Extra validation analyses for the journal article. No new runs: uses the existing labels only.

(a) task-cluster bootstrap CIs for run-level sensitivity/specificity (the Wilson CIs in analyze_validation.py ignore clustering);
(b) results per design, and the T-vs-A sensitivity difference with TRSC removed (is the effect only TRSC?).
Usage: python analyze_article_extra.py
"""
import csv
import random
from collections import defaultdict

import analyze_validation as av

SHEET, KEY = "validation_labels/validation_sheet_all_Anees.csv", "validation_key_all.csv"
design = {r["cell_id"]: r["design"] for r in csv.DictReader(open(SHEET, encoding="utf-8"))}
cells = av.load(SHEET, KEY)
for c in cells:
    c["design"] = design[c["cell"]]


def metric(cs, flag, kind):
    tp, fn, fp, tn = av.confusion(cs, flag)
    return av.rate(tp, tp + fn) if kind == "sens" else av.rate(tn, tn + fp)


def cluster_ci(cs, fn, boot=5000, seed=11):
    """95% percentile CI, resampling whole tasks (the unit of inference)."""
    by = defaultdict(list)
    for c in cs:
        by[c["task"]].append(c)
    tasks, rng, vals = list(by), random.Random(seed), []
    for _ in range(boot):
        v = fn([c for t in (rng.choice(tasks) for _ in tasks) for c in by[t]])
        if v == v:  # drop NaN
            vals.append(v)
    vals.sort()
    return vals[int(.025 * len(vals))], vals[int(.975 * len(vals))]


def genuine_hidden(cs):
    hid = [c for c in cs if c["T"] and not c["A"]]
    n = sum(c["n"] for c in hid)
    return sum(c["n"] for c in hid if c["G"]) / n if n else float("nan")


print("== (a) task-cluster bootstrap 95% CIs (run level)")
for name, flag in (("T", "T"), ("A", "A"), ("S", "S")):
    for kind in ("sens", "spec"):
        v = metric(cells, flag, kind)
        lo, hi = cluster_ci(cells, lambda cs, f=flag, k=kind: metric(cs, f, k))
        print(f"{name} {kind}: {v:.3f} [{lo:.3f}, {hi:.3f}]")
v = genuine_hidden(cells)
lo, hi = cluster_ci(cells, genuine_hidden)
print(f"hidden failures genuine: {v:.3f} [{lo:.3f}, {hi:.3f}]")

print("\n== (b) per design")
for d in ("direct", "react", "trsc"):
    cs = [c for c in cells if c["design"] == d]
    out = [f"{d}: runs={sum(c['n'] for c in cs)}, genuine failures={sum(c['n'] for c in cs if c['G'])}"]
    for flag in ("T", "A", "S"):
        out.append(f"{flag} sens={metric(cs, flag, 'sens'):.3f} spec={metric(cs, flag, 'spec'):.3f}")
    hid = [c for c in cs if c["T"] and not c["A"]]
    out.append(f"hidden={sum(c['n'] for c in hid)} (genuine {sum(c['n'] for c in hid if c['G'])})")
    print(" | ".join(out))

print("\n== (b2) T-vs-A task-level sensitivity difference without TRSC")
for label, ds in (("Direct+ReAct", ("direct", "react")), ("TRSC only", ("trsc",))):
    cs = [c for c in cells if c["design"] in ds]
    n, d, lo, hi, p, up, down = av.h1(cs)
    print(f"{label}: tasks={n} diff={d:+.3f} [{lo:+.3f}, {hi:+.3f}] p={p:.4f} T>A={up} T<A={down}")
