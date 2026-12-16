"""Framework accuracy vs manual ground truth G (RQ3) and H1 sensitivity, from the filled reviewer sheet.

Usage: python analyze_validation.py --sheet validation_sheet_all.csv [--sheet2 validation_sheet_R2.csv] [--key validation_key_all.csv]
       python analyze_validation.py --rewrite1 rewrite_R1.csv [--rewrite2 rewrite_R2.csv]
       python analyze_validation.py --self-test
Sheet column G_genuine_failure(0/1) is the human label (blank rows are skipped). A cell stands for
n_runs_with_this_outcome identical runs; the key file holds the automated verdicts and is kept away from reviewers.
Unit of inference = task: per-task sensitivity is computed first, then compared (exact sign-flip test, task bootstrap).
"""
import argparse
import csv
import itertools
import random
from collections import defaultdict

G_COL = "G_genuine_failure(0/1)"


def load(sheet, key):
    auto = {r["cell_id"]: r for r in csv.DictReader(open(key, encoding="utf-8"))}
    cells = []
    for r in csv.DictReader(open(sheet, encoding="utf-8")):
        if r[G_COL].strip() not in ("0", "1"):
            continue
        a = auto[r["cell_id"]]
        cells.append({"cell": r["cell_id"], "task": r["task"], "n": int(r["n_runs_with_this_outcome"]), "G": int(r[G_COL]),
                      "T": int(a["auto_trajectory_failed"] in ("True", "1", "true")),
                      "A": int(a["auto_answer_ok"] not in ("True", "1", "true")),  # A = answer check flags failure
                      "S": int(a.get("strict_match_failed", "0") == "1")})  # S = strict ordered gold-sequence match flags failure
    return cells


def confusion(cells, flag):
    tp = sum(c["n"] for c in cells if c[flag] and c["G"]); fn = sum(c["n"] for c in cells if not c[flag] and c["G"])
    fp = sum(c["n"] for c in cells if c[flag] and not c["G"]); tn = sum(c["n"] for c in cells if not c[flag] and not c["G"])
    return tp, fn, fp, tn


def kappa(tp, fn, fp, tn):
    n = tp + fn + fp + tn
    po = (tp + tn) / n
    pe = ((tp + fn) * (tp + fp) + (fp + tn) * (fn + tn)) / n ** 2
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


def wilson(k, n, z=1.96):
    if not n:
        return float("nan"), float("nan")
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** .5) / (1 + z * z / n)
    return c - h, c + h


def rate(a, b):
    return a / b if b else float("nan")


def task_sens(cells, flag):
    d = defaultdict(lambda: [0, 0])
    for c in cells:
        if c["G"]:
            d[c["task"]][1] += c["n"]; d[c["task"]][0] += c["n"] * c[flag]
    return {t: v[0] / v[1] for t, v in d.items()}


def h1(cells, boot=10000, seed=7):
    sT, sA = task_sens(cells, "T"), task_sens(cells, "A")
    diffs = [sT[t] - sA[t] for t in sT]
    n, obs = len(diffs), sum(diffs) / len(diffs)
    rng = random.Random(seed)
    bs = sorted(sum(rng.choice(diffs) for _ in diffs) / n for _ in range(boot))
    if n <= 16:  # exact sign-flip
        sums = [abs(sum(s * d for s, d in zip(signs, diffs)) / n) for signs in itertools.product((1, -1), repeat=n)]
        p = sum(x >= abs(obs) - 1e-12 for x in sums) / len(sums)
    else:  # Monte Carlo sign-flip, 200k draws, add-one so p is never 0
        hits = sum(abs(sum(rng.choice((1, -1)) * d for d in diffs) / n) >= abs(obs) - 1e-12 for _ in range(200_000))
        p = (hits + 1) / 200_001
    return n, obs, bs[int(.025 * boot)], bs[int(.975 * boot)], p, sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)


def report(cells, cells2=None):
    out = [f"labelled cells: {len(cells)}, runs covered: {sum(c['n'] for c in cells)}, tasks: {len({c['task'] for c in cells})}"]
    for name, flag in (("Trajectory check T", "T"), ("Answer-only check A", "A"), ("Strict sequence match S", "S")):
        tp, fn, fp, tn = confusion(cells, flag)
        sl, sh = wilson(tp, tp + fn); pl, ph = wilson(tn, tn + fp)  # run-level Wilson CIs ignore clustering: descriptive only
        out.append(f"{name}: TP={tp} FN={fn} FP={fp} TN={tn} | sensitivity={rate(tp, tp + fn):.3f} [{sl:.3f},{sh:.3f}] "
                   f"specificity={rate(tn, tn + fp):.3f} [{pl:.3f},{ph:.3f}] "
                   f"PPV={rate(tp, tp + fp):.3f} NPV={rate(tn, tn + fn):.3f} kappa={kappa(tp, fn, fp, tn):.3f}  (run-level, descriptive)")
    hid = [c for c in cells if c["T"] and not c["A"]]  # hidden failures: trajectory check flags, answer check accepts
    if hid:
        g = sum(c["n"] for c in hid if c["G"]); tot = sum(c["n"] for c in hid)
        lo_, hi_ = wilson(g, tot)
        out.append(f"Hidden failures (T flags, A accepts): {tot} runs in {len(hid)} cells; reviewer judged genuine failure: {g}/{tot} = {g / tot:.3f} [{lo_:.3f},{hi_:.3f}]")
    n, d, lo, hi, p, up, down = h1(cells)
    out.append(f"H1 task-level sensitivity difference (T-A) over {n} tasks with G=1: {d:+.3f} [95% CI {lo:+.3f}, {hi:+.3f}], "
               f"exact sign-flip p={p:.4f}, tasks T>A: {up}, T<A: {down}")
    if cells2:
        m2 = {c["cell"]: c["G"] for c in cells2}
        pairs = [(c["G"], m2[c["cell"]]) for c in cells if c["cell"] in m2]
        a, b = sum(x and y for x, y in pairs), sum(x and not y for x, y in pairs)
        c_, d_ = sum((not x) and y for x, y in pairs), sum((not x) and (not y) for x, y in pairs)
        out.append(f"Reviewer agreement on {len(pairs)} cells: kappa={kappa(a, b, c_, d_):.3f} positive agreement={rate(2*a, 2*a+b+c_):.3f} "
                   f"negative agreement={rate(2*d_, 2*d_+b+c_):.3f} (prevalence caveat applies)")
    return "\n".join(out)


def rewrite_report(path1, path2=None):
    """Rewrite validation: share of the 30 rewrites each reviewer accepted on every dimension, and agreement between reviewers."""
    dims = ["same_tools_needed(Y/N)", "same_argument_values(Y/N)", "same_end_state(Y/N)", "no_new_ambiguity(Y/N)"]
    load_ = lambda p: {r["task_id"]: r for r in csv.DictReader(open(p, encoding="utf-8")) if r["decision(accept/revise)"].strip()}
    r1 = load_(path1)
    out = [f"Reviewer 1: {len(r1)} rewrites judged, accepted {sum(r['decision(accept/revise)'] == 'accept' for r in r1.values())}"]
    for d in dims:
        out.append(f"  {d}: Y={sum(r[d].strip().upper() == 'Y' for r in r1.values())}/{len(r1)}")
    if path2:
        r2 = load_(path2)
        common = sorted(set(r1) & set(r2))
        for col in dims + ["decision(accept/revise)"]:
            yes = "accept" if col.startswith("decision") else "y"
            a, b = ([r[t][col].strip().lower() == yes for t in common] for r in (r1, r2))
            tp, fn, fp, tn = (sum(x and y for x, y in zip(a, b)), sum(x and not y for x, y in zip(a, b)),
                              sum((not x) and y for x, y in zip(a, b)), sum((not x) and (not y) for x, y in zip(a, b)))
            out.append(f"  agreement {col}: {sum(x == y for x, y in zip(a, b))}/{len(common)} kappa={kappa(tp, fn, fp, tn):.3f}")
    return "\n".join(out)


def self_test():
    cells = [{"cell": f"C{i}", "task": f"t{i % 4}", "n": 5, "G": g, "T": t, "A": a, "S": t}
             for i, (g, t, a) in enumerate([(1, 1, 0), (1, 1, 1), (0, 0, 0), (1, 1, 0), (0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 1)])]
    tp, fn, fp, tn = confusion(cells, "T")
    assert (tp, fn, fp, tn) == (20, 5, 5, 10), (tp, fn, fp, tn)
    n, d, lo, hi, p, up, down = h1(cells, boot=500)
    assert up >= 1 and down == 0 and 0 < p <= 1 and lo <= d <= hi
    assert abs(kappa(10, 0, 0, 10) - 1) < 1e-9
    assert abs(sum(wilson(5, 10)) - 1) < 1e-9
    print(report(cells)); print("self-test passed")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet"); ap.add_argument("--sheet2"); ap.add_argument("--key", default="validation_key_all.csv")
    ap.add_argument("--exclude", nargs="*", default=[], help="task ids to drop (sensitivity analysis)")
    ap.add_argument("--rewrite1"); ap.add_argument("--rewrite2")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test()
    elif a.rewrite1:
        print(rewrite_report(a.rewrite1, a.rewrite2))
    else:
        cells = [c for c in load(a.sheet, a.key) if c["task"] not in a.exclude]
        if not cells:
            raise SystemExit("no labelled rows: fill column G_genuine_failure(0/1) first")
        print(report(cells, load(a.sheet2, a.key) if a.sheet2 else None))
