"""Task-clustered analysis of the final 30-task study (H1-H4 per STUDY_PROTOCOL.md section 6).

Unit of inference = task (n=30). Runs/repeats/designs are nested inside tasks and never counted as n.
Data: 8 retained pilot tasks (old logs, re-validated with the current validator) + 2 Dictionary re-runs
+ 20 new tasks, all temperature 0; plus the temperature-0.7 baseline arm for H2.
Run:  python3 analyze_final.py  -> writes ANALYSIS_RESULTS.md and analysis_runs.csv
"""
import itertools
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from trajectory_experiment import validate_run

ROOT = Path(__file__).parent
FINAL = ROOT / "run_logs" / "final"
PILOT = {"direct": "direct_qwen35_100_tests_20260908", "react": "react_qwen35_100_tests_20260908",
         "trsc": "ollama_qwen35_100_tests_20260908"}
DESIGNS = ["direct", "react", "trsc"]
QUERY_REG_TASKS = ["s3_query_then_register", "s4_cancel_record_query", "s4_record_appointment_query"]
SEED = 20261111  # every bootstrap / Monte Carlo call re-seeds, so results do not depend on call order
SUITE = {t["task_id"]: t for t in json.loads((ROOT / "trajectory_30_suite.json").read_text())}
DICT_TASKS = {k for k, t in SUITE.items() if "Dictionary" in t["expected_tools"]}
N_BOOT = 10_000


def runs_of(path):
    return json.loads((path / "checkpoint.json").read_text())["completed_runs"]


def to_row(run, source, arm):
    v = run["validation"]
    t0, t1 = (datetime.fromisoformat(run[k]) for k in ("started_at", "completed_at"))
    err = str(run.get("run_error") or "")
    return dict(
        source=source, arm=arm, design=run["architecture"], task_id=run["task_id"],
        variant="original" if run["variant"] == "original" else "rewrite", repeat=run["repeat"],
        T=int(v["trajectory_passed"]), A=int(v["final_output_success"]), hidden=int(v["hidden_failure"]),
        secs=(t1 - t0).total_seconds(), timeout=int("timed out" in err),
        sig=json.dumps(v["trajectory_signature"], sort_keys=True), calls=len(run["api_calls"]), failures="|".join(sorted({f["type"] for f in v["failures"]})),
    )


def load():
    rows, drift = [], 0
    for design, d in PILOT.items():
        for run in runs_of(ROOT / "run_logs" / "reports" / d):
            if run["task_id"] in DICT_TASKS:
                continue  # replaced by offline re-runs
            run.setdefault("architecture", design)
            before = run["validation"]["passed"]  # oldest TRSC log lacks the T/A split, so drift is checked on the overall verdict
            validate_run(SUITE[run["task_id"]], run)
            drift += before != run["validation"]["passed"]
            rows.append(to_row(run, "pilot", "main"))
    for d in sorted(FINAL.iterdir()):
        if not (d / "checkpoint.json").exists():
            continue
        arm = "baseline" if d.name.startswith("baseline") else "main"
        src = "dictionary_rerun" if d.name.startswith("dictionary") else ("baseline" if arm == "baseline" else "new20")
        rows += [to_row(r, src, arm) for r in runs_of(d)]
    df = pd.DataFrame(rows)
    df["complexity"] = df.task_id.map(lambda t: SUITE[t]["complexity"])
    return df, drift


# ---------- inference helpers ----------
def signflip_p(d):
    """Two-sided sign-flip permutation p for mean(d)=0. Exact (DP) when d is a multiple of 1/360, else Monte Carlo."""
    d = np.asarray(d, float)
    d = d[~np.isclose(d, 0)]
    if len(d) == 0:
        return 1.0
    scaled = np.round(np.abs(d) * 360)
    if np.allclose(scaled, np.abs(d) * 360, atol=1e-6):
        w = scaled.astype(int)
        dist = {0: 1.0}
        for x in w:
            nxt = {}
            for s, c in dist.items():
                nxt[s + x] = nxt.get(s + x, 0) + c / 2
                nxt[s - x] = nxt.get(s - x, 0) + c / 2
            dist = nxt
        obs = abs(int(round(d.sum() * 360)))
        return float(sum(c for s, c in dist.items() if abs(s) >= obs))
    flips = np.random.default_rng(SEED).choice([-1, 1], size=(200_000, len(d)))
    return float(((np.abs(flips @ d) >= abs(d.sum()) - 1e-12).mean()))


def sign_test_p(d):
    d = np.asarray(d, float)
    pos, neg = int((d > 1e-12).sum()), int((d < -1e-12).sum())
    return 1.0 if pos + neg == 0 else float(stats.binomtest(pos, pos + neg, 0.5).pvalue)


def boot_ci(d, fn=np.mean):
    d = np.asarray(d, float)
    idx = np.random.default_rng(SEED).integers(0, len(d), size=(N_BOOT, len(d)))
    return tuple(np.percentile(fn(d[idx], axis=1), [2.5, 97.5]))


def holm(ps):
    order = np.argsort(ps)
    out, running = np.empty(len(ps)), 0.0
    for rank, i in enumerate(order):
        running = max(running, (len(ps) - rank) * ps[i])
        out[i] = min(1.0, running)
    return out


def md_table(df):
    cols = list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(
            ("<0.001" if c.startswith("p_") and x < 0.001 else f"{x:.3f}") if isinstance(x, float) else str(x)
            for c, x in zip(cols, r)) + " |")
    return "\n".join(lines)


def fmt(m, ci, p=None):
    s = f"{m:+.3f} [{ci[0]:+.3f}, {ci[1]:+.3f}]"
    return s + (f", p = {p:.4f}" if p is not None else "")


# ---------- H1 ----------
def h1(df):
    out = []
    d = df.assign(Tf=1 - df["T"], Af=1 - df["A"])
    for label, sub in [("all designs", d)] + [(x, d[d.design == x]) for x in DESIGNS]:
        per_task = sub.groupby("task_id").apply(lambda g: (g.Tf - g.Af).mean(), include_groups=False)
        a, t = sub.Af.sum(), sub.Tf.sum()
        both, t_only, a_only = int(((sub.Tf == 1) & (sub.Af == 1)).sum()), int(((sub.Tf == 1) & (sub.Af == 0)).sum()), int(((sub.Tf == 0) & (sub.Af == 1)).sum())
        out.append(dict(subset=label, runs=len(sub), T_flags=int(t), A_flags=int(a), both=both, T_only_hidden=t_only,
                        A_only=a_only, tasks_T_gt_A=int((per_task > 1e-12).sum()), tasks_A_gt_T=int((per_task < -1e-12).sum()),
                        mean_diff_CI=fmt(per_task.mean(), boot_ci(per_task.values)), p_signflip=signflip_p(per_task.values)))
    return pd.DataFrame(out)


# ---------- H2 ----------
def cell_fail(df, variant, first_n=None, arm="main"):
    s = df[(df.variant == variant) & (df.arm == arm)]
    if first_n:
        s = s[s.repeat <= first_n]
    return s


def h2(df):
    main = df[df.arm == "main"]
    maj = lambda s: (1 - s["T"]).groupby([s.task_id, s.design]).mean() > 0.5
    fo, fr = maj(main[main.variant == "original"]), maj(main[main.variant == "rewrite"])
    cells = pd.DataFrame({"orig_fail": fo, "rew_fail": fr}).dropna()
    cells["cls"] = np.select([cells.orig_fail & cells.rew_fail, cells.orig_fail, cells.rew_fail],
                             ["both", "original_only", "rewrite_only"], "neither")
    per = cells.assign(d=(cells.cls == "rewrite_only").astype(float) - (cells.cls == "original_only")).groupby("task_id").d.mean()
    any_fail = lambda s: (1 - s["T"]).groupby([s.task_id, s.design]).max() > 0
    # budget match: first 2 rewrite repeats (temp 0) vs the 2 baseline draws (original, temp 0.7)
    rew2 = any_fail(main[(main.variant == "rewrite") & (main.repeat <= 2)])
    base2 = any_fail(df[df.arm == "baseline"])
    y = pd.DataFrame({"orig_pass": ~fo, "rew2": rew2, "base2": base2}).dropna()
    y["rew_yield"] = (y.orig_pass & y.rew2).astype(float)
    y["base_yield"] = (y.orig_pass & y.base2).astype(float)
    ypt = y.groupby("task_id")[["rew_yield", "base_yield"]].mean()
    dy = ypt.rew_yield - ypt.base_yield
    counts = cells.cls.value_counts().reindex(["both", "original_only", "rewrite_only", "neither"], fill_value=0)
    ctab = cells.reset_index().pivot_table(index="design", columns="cls", values="orig_fail", aggfunc="size", fill_value=0)
    # failure mechanisms seen only under rewrites
    mech = lambda v: set("|".join(main[(main.variant == v) & (main["T"] == 0)].failures).split("|")) - {""}
    return dict(cells=counts, by_design=ctab, per_task=per, rew=fmt(per.mean(), boot_ci(per.values)),
                p_sign=sign_test_p(per.values), p_flip=signflip_p(per.values),
                matched=dict(rew=ypt.rew_yield.mean(), base=ypt.base_yield.mean(), diff=fmt(dy.mean(), boot_ci(dy.values)),
                             p_sign=sign_test_p(dy.values), p_flip=signflip_p(dy.values), n_base_cells=int(y.base2.notna().sum())),
                new_mech=sorted(mech("rewrite") - mech("original")))


# ---------- H3 / H4 ----------
def friedman_block(mat, name, higher_is="validity"):
    """mat: tasks x 3 designs (complete cases). Friedman + Holm paired sign-flip follow-ups + task bootstrap CIs."""
    mat = mat.dropna()
    chi, p = stats.friedmanchisquare(*[mat[c] for c in DESIGNS])
    pairs = list(itertools.combinations(DESIGNS, 2))
    diffs = [mat[a] - mat[b] for a, b in pairs]
    raw = [signflip_p(x.values) for x in diffs]
    adj = holm(np.array(raw))
    rows = [dict(contrast=f"{a} - {b}", mean_diff_CI=fmt(x.mean(), boot_ci(x.values)), p_raw=r, p_holm=h)
            for (a, b), x, r, h in zip(pairs, diffs, raw, adj)]
    return dict(n=len(mat), medians=mat.median().round(3).to_dict(), means=mat.mean().round(3).to_dict(),
                friedman=f"chi2 = {chi:.3f}, p " + (f"= {p:.4f}" if p >= 1e-4 else "< 0.0001"), table=pd.DataFrame(rows))


def h3(df, tasks=None, drop_timeouts=False):
    s = df[df.arm == "main"]
    s = s[s.task_id.isin(tasks)] if tasks is not None else s
    s = s[s.timeout == 0] if drop_timeouts else s
    return friedman_block(s.groupby(["task_id", "design"])["T"].mean().unstack()[DESIGNS], "H3")


def h4(df, tasks=None, drop_timeouts=False):
    s = df[df.arm == "main"]
    s = s[s.task_id.isin(tasks)] if tasks is not None else s
    s = s[s.timeout == 0] if drop_timeouts else s
    blk = friedman_block(s.groupby(["task_id", "design"]).secs.median().unstack()[DESIGNS], "H4")
    m = s.groupby(["task_id", "design"]).secs.median().unstack()[DESIGNS].dropna()
    ratios = {f"{a}/{b}": (m[a] / m[b]) for a, b in itertools.combinations(DESIGNS, 2)}
    blk["ratios"] = {k: f"{np.median(v):.2f} [{boot_ci(v.values, np.median)[0]:.2f}, {boot_ci(v.values, np.median)[1]:.2f}]" for k, v in ratios.items()}
    return blk


def render(name, b):
    s = f"n tasks = {b['n']}; Friedman {b['friedman']}\n\nper-design task-level means: {b['means']}; medians: {b['medians']}\n\n{md_table(b['table'])}\n"
    if "ratios" in b:
        s += f"\nmedian paired ratio [95% CI]: {b['ratios']}\n"
    return f"**{name}**\n\n{s}\n"


def main():
    df, drift = load()
    df.to_csv(ROOT / "analysis_runs.csv", index=False)
    main_df = df[df.arm == "main"]
    new_tasks = sorted(main_df[main_df.source == "new20"].task_id.unique())
    complete = main_df.groupby(["task_id", "design"]).size().unstack()
    out = ["# Final Analysis Results (auto-generated by `analyze_final.py`)\n",
           f"Generated {datetime.now():%d %b %Y %H:%M}. Unit of inference: task. This file reports the flag-rate comparison (T vs A) only; "
           "sensitivity against human labels is computed by analyze_validation.py.\n", "## 0. Data audit\n"]
    audit = df.groupby(["arm", "source", "design"]).agg(runs=("T", "size"), tasks=("task_id", "nunique"), timeouts=("timeout", "sum")).reset_index()
    out += [md_table(audit), f"\n- Pilot runs re-validated with the current validator: {drift} verdict changes.",
            f"- Main-arm tasks: {main_df.task_id.nunique()} (expect 30); runs per task x design: "
            f"{sorted({int(x) for x in complete.values.ravel()})} (expect 10).",
            f"- Timeouts (mechanism H, kept as failures in the primary analysis): {int(df.timeout.sum())} of {len(df)} runs "
            f"({100 * df.timeout.mean():.1f}%).\n"]
    summ = main_df.groupby("design").agg(runs=("T", "size"), T_pass=("T", "mean"), A_pass=("A", "mean"), hidden=("hidden", "sum"),
                                         median_secs=("secs", "median")).reset_index()
    tf = main_df.assign(Tf=1 - main_df["T"]).groupby("design").Tf.sum().reindex(summ.design).values
    summ["HFDR"] = [f"{h}/{int(f)}" for h, f in zip(summ.hidden, tf)]
    out += ["## 1. Descriptives (main arm, temperature 0)\n", md_table(summ), "\n"]
    bycomp = main_df.groupby(["complexity", "design"]).T.mean().unstack().reset_index() if False else \
        main_df.groupby(["complexity", "design"])["T"].mean().unstack().reset_index()
    out += ["Trajectory-pass rate by complexity stratum:\n", md_table(bycomp), "\n"]
    out += ["## 2. H1 trajectory vs answer (confirmatory)\n",
            "Per-task mean of (T-flag - A-flag); positive = trajectory check flags more than the answer check. "
            "Exact sign-flip permutation, 10,000-resample task bootstrap.\n", md_table(h1(main_df)), "\n"]
    nt = main_df[main_df.timeout == 0]
    out += ["H1 sensitivity, timeouts excluded:\n", md_table(h1(nt)), "\n"]
    r = h2(df)
    out += ["## 3. H2 rewrite vs original (confirmatory)\n",
            f"Task x design cells (majority-of-5 verdict on T):\n\n{md_table(r['cells'].rename('cells').reset_index())}\n",
            f"\nBy design:\n\n{md_table(r['by_design'].reset_index())}\n",
            f"\nPer-task (rewrite_only - original_only) mean {r['rew']}; exact sign test p = {r['p_sign']:.4f}; sign-flip p = {r['p_flip']:.4f}.\n",
            f"\nBudget-matched comparison (2 rewrite repeats vs 2 baseline draws at temp 0.7, among cells where the original passes): "
            f"rewrite yield {r['matched']['rew']:.3f}, baseline yield {r['matched']['base']:.3f}, difference {r['matched']['diff']}; "
            f"sign test p = {r['matched']['p_sign']:.4f}, sign-flip p = {r['matched']['p_flip']:.4f}.\n",
            f"\nFailure types seen only under rewrites: {r['new_mech'] or 'none'}.\n",
            f"\nConfirmatory family (H1 all-designs, H2 per-task sign test) Holm-adjusted: "]
    h1p = float(h1(main_df).p_signflip.iloc[0])
    adj = holm(np.array([h1p, r["p_sign"]]))
    out[-1] += f"H1 p = {h1p:.4f} -> {adj[0]:.4f}; H2 p = {r['p_sign']:.4f} -> {adj[1]:.4f}.\n"
    out += ["## 4. H3 design reliability (secondary; fallback test per protocol, no mixed model: statsmodels not installed)\n",
            render("Primary: all 30 tasks, timeouts counted as failures", h3(df)),
            render("Sensitivity: timeouts excluded", h3(df, drop_timeouts=True)),
            render("Sensitivity: without the 3 QueryRegistration tasks", h3(df, tasks=[t for t in SUITE if t not in QUERY_REG_TASKS])),
            render("Sensitivity: new 20 tasks only", h3(df, tasks=new_tasks))]
    out += ["## 5. H4 wall-clock (secondary)\n",
            render("Primary: timeouts retained (about 300 s each)", h4(df)),
            render("Sensitivity: timeouts excluded", h4(df, drop_timeouts=True)),
            render("Sensitivity: new 20 tasks only (same session, same load)", h4(df, tasks=new_tasks))]
    ex = main_df[main_df["T"] == 0].assign(failure=lambda x: x.failures.str.split("|")).explode("failure").reset_index(drop=True)
    mech_tab = pd.crosstab(ex.failure[ex.failure != ""], ex.design[ex.failure != ""]).reset_index()
    out += ["## 6. Failure types among trajectory-failed runs (a run can carry several)\n", md_table(mech_tab), "\n"]
    (ROOT / "ANALYSIS_RESULTS.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
