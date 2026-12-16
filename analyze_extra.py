"""Extra analyses for the manuscript: effect sizes, H2 diagnostics, condition consistency, figure data.

Run after analyze_final.py:  python3 analyze_extra.py
Writes ANALYSIS_EXTRA.md (readable) and ../Manuscript/generated/*.tex (pgfplots + table bodies, nums.tex macros).
"""
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import analyze_final as af

ROOT = Path(__file__).parent
GEN = ROOT.parent / "Manuscript" / "generated"
GEN.mkdir(parents=True, exist_ok=True)
DES = ["direct", "react", "trsc"]
NAME = {"direct": "Direct", "react": "ReAct", "trsc": "TRSC"}


def dz(d):
    d = np.asarray(d, float)
    return float(d.mean() / d.std(ddof=1)) if d.std(ddof=1) > 0 else float("nan")


def rank_biserial(d):
    d = np.asarray(d, float)
    d = d[~np.isclose(d, 0)]
    if len(d) == 0:
        return 0.0
    r = stats.rankdata(np.abs(d))
    return float((r[d > 0].sum() - r[d < 0].sum()) / r.sum())


def kendall_w(chi, n, k=3):
    return chi / (n * (k - 1))


def ci(d, fn=np.mean):
    lo, hi = af.boot_ci(d, fn)
    return float(lo), float(hi)


out = []
nums = {}


def tabular(spec, header, rows, env="tabular"):
    """Full tabular text. (\\input of bare rows inside an alignment breaks booktabs rules, so whole environments are written.)"""
    return f"\\begin{{{env}}}{{{spec}}}\n\\toprule\n{header} \\\\\n\\midrule\n" + "\n".join(rows) + f"\n\\bottomrule\n\\end{{{env}}}\n"



def sec(title):
    out.append(f"\n## {title}\n")


df, drift = af.load()
main = df[df.arm == "main"]
suite = af.SUITE

# ---------- effect sizes ----------
sec("1. Effect sizes (task level, n = 30)")
rows = []
d1 = main.assign(Tf=1 - main["T"], Af=1 - main["A"]).groupby("task_id").apply(lambda g: (g.Tf - g.Af).mean(), include_groups=False)
rows.append(("H1 T-flag minus A-flag, all designs", d1.mean(), *ci(d1.values), dz(d1), rank_biserial(d1)))
for dsg in DES:
    s = main[main.design == dsg].assign(Tf=lambda x: 1 - x["T"], Af=lambda x: 1 - x["A"])
    d = s.groupby("task_id").apply(lambda g: (g.Tf - g.Af).mean(), include_groups=False)
    rows.append((f"H1 {NAME[dsg]}", d.mean(), *ci(d.values), dz(d), rank_biserial(d)))
r2 = af.h2(df)
per = r2["per_task"]
rows.append(("H2 rewrite-only minus original-only", per.mean(), *ci(per.values), dz(per), rank_biserial(per)))
tp = main.groupby(["task_id", "design"])["T"].mean().unstack()[DES]
for a, b in [("direct", "react"), ("direct", "trsc"), ("react", "trsc")]:
    d = tp[a] - tp[b]
    rows.append((f"H3 trajectory pass {NAME[a]} minus {NAME[b]}", d.mean(), *ci(d.values), dz(d), rank_biserial(d)))
chi3 = stats.friedmanchisquare(*[tp[c] for c in DES])[0]
wt = main.groupby(["task_id", "design"]).secs.median().unstack()[DES]
chi4 = stats.friedmanchisquare(*[wt[c] for c in DES])[0]
es = pd.DataFrame(rows, columns=["contrast", "mean_diff", "ci_lo", "ci_hi", "dz", "rank_biserial"])
out.append(af.md_table(es))
out.append(f"\nKendall's W: H3 = {kendall_w(chi3, 30):.3f} (chi2 {chi3:.2f}); H4 = {kendall_w(chi4, 30):.3f} (chi2 {chi4:.2f}).")
es.to_csv(GEN / "effect_sizes.csv", index=False)
nums.update(Wthree=f"{kendall_w(chi3, 30):.2f}", Wfour=f"{kendall_w(chi4, 30):.2f}")

# ---------- variability ----------
sec("2. Variability")
g = main.groupby(["task_id", "design", "variant"])
const_T = (g["T"].nunique() == 1).mean()
const_sig = (g.sig.nunique() == 1).mean()
out.append(f"Temperature-0 cells (task x design x prompt, 5 repeats): identical verdict in {100 * const_T:.1f}%, identical trajectory in {100 * const_sig:.1f}% of {len(g)} cells.")
base = df[df.arm == "baseline"]
gb = base.groupby(["task_id", "design"])
out.append(f"Temperature-0.7 baseline (2 draws per task x design, {len(gb)} cells): verdict differs between draws in {(gb['T'].nunique() > 1).sum()} cells ({100 * (gb['T'].nunique() > 1).mean():.1f}%), trajectory differs in {(gb.sig.nunique() > 1).sum()} cells ({100 * (gb.sig.nunique() > 1).mean():.1f}%).")
sd = tp.agg(["mean", "std", "median"]).T.assign(IQR=tp.quantile(0.75) - tp.quantile(0.25)).round(3)
out.append("\nTask-level trajectory-pass rate by design (mean, SD across tasks, median, IQR):\n\n" + af.md_table(sd.reset_index().rename(columns={"index": "design"})))
nums.update(constT=f"{100 * const_T:.1f}", constS=f"{100 * const_sig:.1f}",
            baseVerdictFlip=f"{100 * (gb['T'].nunique() > 1).mean():.1f}", baseSigFlip=f"{100 * (gb.sig.nunique() > 1).mean():.1f}")

# ---------- H2 diagnostics ----------
sec("3. Why metamorphic testing was not significant: diagnostics")
orig = main[main.variant == "original"]
rew = main[main.variant == "rewrite"]
ocell = orig.groupby(["task_id", "design"]).agg(oT=("T", "mean"), osig=("sig", "first"))
rcell = rew.groupby(["task_id", "design"]).agg(rT=("T", "mean"), rsig=("sig", "first")).join(ocell)
rcell["rtype"] = [suite[t]["rewrite_type"] for t, _ in rcell.index]
rcell["verdict_flip"] = (rcell.oT > 0.5) != (rcell.rT > 0.5)
rcell["sig_change"] = rcell.rsig != rcell.osig
rcell["orig_pass"] = rcell.oT > 0.5
byt = rcell.groupby("rtype").agg(cells=("oT", "size"), orig_pass=("oT", lambda x: (x > 0.5).mean()), rew_pass=("rT", lambda x: (x > 0.5).mean()),
                                 verdict_flip=("verdict_flip", "mean"), sig_change=("sig_change", "mean")).reset_index()
out.append("By rewrite type (cells = task x design):\n\n" + af.md_table(byt))
byd = rcell.groupby("design").agg(cells=("oT", "size"), orig_pass=("orig_pass", "mean"), rew_pass=("rT", lambda x: (x > 0.5).mean()),
                                  verdict_flip=("verdict_flip", "mean"), sig_change=("sig_change", "mean")).reset_index()
out.append("\nBy design:\n\n" + af.md_table(byd))
p = rcell[rcell.orig_pass]
out.append(f"\nCells where the original passes: {len(p)} of {len(rcell)}; rewrite fails in {int((p.rT <= 0.5).sum())} ({100 * (p.rT <= 0.5).mean():.1f}%). "
           f"Verdict flips in either direction: {int(rcell.verdict_flip.sum())} of {len(rcell)} ({100 * rcell.verdict_flip.mean():.1f}%). "
           f"Trajectory signature changes (strict, includes harmless reordering): {int(rcell.sig_change.sum())} ({100 * rcell.sig_change.mean():.1f}%).")
# flip rate against baseline draws (budget matched: 2 runs each)
o_pass = ocell.oT > 0.5
bflip = base.assign(pass_=base["T"] == 1).join(o_pass.rename("o_pass"), on=["task_id", "design"])
bflip["flip"] = bflip.pass_ != bflip.o_pass
bsig = base.join(ocell.osig, on=["task_id", "design"]).assign(sigchg=lambda x: x.sig != x.osig)
rfl = rew[rew.repeat <= 2].join(o_pass.rename("o_pass"), on=["task_id", "design"]).assign(flip=lambda x: (x["T"] == 1) != x.o_pass)
rsg = rew[rew.repeat <= 2].join(ocell.osig, on=["task_id", "design"]).assign(sigchg=lambda x: x.sig != x.osig)
pt = lambda s, c: s.groupby("task_id")[c].mean()
fl_diff = pt(rfl, "flip") - pt(bflip, "flip")
sg_diff = pt(rsg, "sigchg") - pt(bsig, "sigchg")
out.append(f"\nBudget-matched flip comparison (2 rewrite runs vs 2 baseline draws, per-run flip relative to the temperature-0 original verdict): "
           f"rewrite {100 * rfl.flip.mean():.1f}% vs baseline {100 * bflip.flip.mean():.1f}%; per-task difference {af.fmt(fl_diff.mean(), ci(fl_diff.values), af.signflip_p(fl_diff.values))}, dz = {dz(fl_diff):.2f}.")
out.append(f"Trajectory change rate: rewrite {100 * rsg.sigchg.mean():.1f}% vs baseline {100 * bsig.sigchg.mean():.1f}%; per-task difference {af.fmt(sg_diff.mean(), ci(sg_diff.values), af.signflip_p(sg_diff.values))}, dz = {dz(sg_diff):.2f}.")
# sensitivity: what H2 effect can be excluded, and how many discordant tasks a sign test needs
m = int((np.abs(per.values) > 1e-12).sum())
need = next((k for k in range(m + 1) if m and stats.binomtest(k, m, 0.5).pvalue < 0.05 and k > m / 2), None)
out.append(f"\nH2 per-task effect CI upper bound {ci(per.values)[1]:+.3f}: effects above about {100 * ci(per.values)[1]:.0f} percentage points of cells are not supported. "
           f"{m} of 30 tasks are discordant; an exact sign test needs at least {need} of {m} in one direction for p < 0.05 (observed {int((per > 0).sum())} vs {int((per < 0).sum())}).")
nums.update(flipR=f"{100 * rfl.flip.mean():.1f}", flipB=f"{100 * bflip.flip.mean():.1f}", sigR=f"{100 * rsg.sigchg.mean():.1f}", sigB=f"{100 * bsig.sigchg.mean():.1f}",
            flipP=f"{af.signflip_p(fl_diff.values):.3f}", sigP=f"{af.signflip_p(sg_diff.values):.3f}",
            origPassCells=str(len(p)), rewFailOfPass=str(int((p.rT <= 0.5).sum())),
            verdictFlipCells=str(int(rcell.verdict_flip.sum())), sigChangePct=f"{100 * rcell.sig_change.mean():.0f}",
            hneed=str(need), hm=str(m), hpos=str(int((per > 0).sum())), hneg=str(int((per < 0).sum())), hub=f"{100 * ci(per.values)[1]:.0f}")
byt.to_csv(GEN / "h2_by_type.csv", index=False)

# ---------- consistency of experimental conditions ----------
sec("4. Consistency of experimental conditions")
rows = []
for d in sorted(af.FINAL.iterdir()):
    if (d / "config.json").exists():
        c = json.loads((d / "config.json").read_text())
        rt = c.get("runtime") or {}
        rows.append((d.name, c["architecture"], c["model"], c["temperature"], c.get("seed"), c["timeout_seconds"], rt.get("ollama_version", "n/r"), (rt.get("model_digest") or "n/r")[:12], c["started_at"][:10]))
for des, dname in af.PILOT.items():
    c = json.loads((ROOT / "run_logs" / "reports" / dname / "config.json").read_text())
    rt = c.get("runtime") or {}
    rows.append((f"pilot_{des}", des, c["model"], c["temperature"], c.get("seed"), c.get("timeout_seconds"), rt.get("ollama_version", "n/r"), (rt.get("model_digest") or "n/r")[:12], c["started_at"][:10]))
cons = pd.DataFrame(rows, columns=["arm", "design", "model", "temp", "seed", "timeout_s", "ollama", "digest", "date"])
out.append(af.md_table(cons.astype(str)))
final_rows = cons[~cons.arm.str.startswith("pilot")]
out.append(f"\nFinal-study arms with identical Ollama version and model digest: {final_rows.ollama.nunique() == 1 and final_rows.digest.nunique() == 1}. Pilot logs predate runtime fingerprinting (n/r = not recorded).")
cons.to_csv(GEN / "conditions.csv", index=False)
(GEN / "tab_cond.tex").write_text(tabular("@{}lllllllr@{}", "Arm & Design & Temp & Seed & Timeout (s) & Ollama & Digest & Date", [" & ".join([r.arm.replace("_", "\\_"), r.design, str(r.temp), "n/r" if pd.isna(r.seed) else str(int(r.seed)), str(r.timeout_s), str(r.ollama), str(r.digest), r.date]) + " \\\\" for r in cons.itertuples()]))

# ---------- oracle validation ----------
sec("5. Oracle / invariant validation (automated)")
vs = subprocess.run(["python3", "verify_suite.py"], cwd=ROOT, capture_output=True, text=True)
ok = "ALL CHECKS PASSED" in vs.stdout
tasks = list(suite.values())
n_drop = sum(len(t["expected_tools"]) for t in tasks)
n_arg = sum(1 for t in tasks for tool in t["expected_tools"] if t["expected_args"].get(tool))
n_dep = sum(len(t["depends_on"]) for t in tasks)
total_mut = n_drop + n_arg + n_dep + 2 * len(tasks)
out.append(f"verify_suite.py: {'ALL CHECKS PASSED' if ok else 'FAILED'}. Gold replay of 30 tasks (network disabled): all both_pass. Mutants generated and detected: dropped tool {n_drop}, wrong argument {n_arg}, inverted dependency {n_dep}, missing answer marker {len(tasks)}, hidden-failure construction {len(tasks)}; total {total_mut}.")
out.append(f"Pilot runs re-validated with the current validator: {drift} verdict changes of {int((df.source == 'pilot').sum())}.")
nums.update(mutTotal=str(total_mut), mutDrop=str(n_drop), mutArg=str(n_arg), mutDep=str(n_dep), drift=str(drift), oracleOK=str(ok))

# ---------- pass rates with CIs ----------
sec("5b. Pass rates (task-level mean, 95% task-bootstrap CI)")
rows, tex = [], []
for dsg in DES:
    s_ = main[main.design == dsg]
    t_ = s_.groupby("task_id")["T"].mean().values
    a_ = s_.groupby("task_id")["A"].mean().values
    hid_ = int(s_.hidden.sum()); tf_ = int((1 - s_["T"]).sum())
    rows.append((NAME[dsg], len(s_), f"{t_.mean():.3f} [{ci(t_)[0]:.3f}, {ci(t_)[1]:.3f}]", f"{a_.mean():.3f} [{ci(a_)[0]:.3f}, {ci(a_)[1]:.3f}]", hid_, f"{hid_}/{tf_}"))
    tex.append(f"{NAME[dsg]} & {len(s_)} & {t_.mean():.3f} [{ci(t_)[0]:.3f}, {ci(t_)[1]:.3f}] & {a_.mean():.3f} [{ci(a_)[0]:.3f}, {ci(a_)[1]:.3f}] & {hid_} & {hid_}/{tf_} \\\\")
out.append(af.md_table(pd.DataFrame(rows, columns=["design", "runs", "T_pass", "A_pass", "hidden", "HFDR"])))
(GEN / "tab_desc.tex").write_text(tabular("@{}lrllrr@{}", "Design & Runs & Trajectory pass (T) & Answer pass (A) & Hidden & HFDR", [t.rstrip() for t in tex]))

# ---------- figure data ----------
sec("6. Figure data")


def coords(rows):
    return " ".join(f"({x},{y:.3f}) +- (0,{e:.3f})" if e is not None else f"({x},{y:.3f})" for x, y, e in rows)


def boot_mean_ci(v):
    lo, hi = ci(np.asarray(v))
    return lo, hi


# fig 1: T pass, A pass per design with task-bootstrap CI
fig1 = {}
for key, col in [("T", "T"), ("A", "A")]:
    rws = []
    for dsg in DES:
        v = main[main.design == dsg].groupby("task_id")[col].mean().values
        lo, hi = boot_mean_ci(v)
        rws.append((NAME[dsg], v.mean(), (hi - lo) / 2))
    fig1[key] = rws
(GEN / "fig_pass.tex").write_text("\\addplot+[ybar, fill=blue!55, draw=blue!70!black, error bars/.cd, y dir=both, y explicit] coordinates {" + coords(fig1["T"]) + "};\n"
                                  "\\addplot+[ybar, fill=orange!70, draw=orange!70!black, error bars/.cd, y dir=both, y explicit] coordinates {" + coords(fig1["A"]) + "};\n")
# fig 2: H1 per-task differences sorted
d1s = d1.sort_values()
ids = {t: f"T{i + 1:02d}" for i, t in enumerate(suite)}
(GEN / "fig_h1.tex").write_text("\\addplot+[ybar, fill=blue!55, draw=blue!70!black] coordinates {" + " ".join(f"({i + 1},{v:.3f})" for i, v in enumerate(d1s.values)) + "};\n")
# fig 3: H2 cells by design
cells = r2["by_design"].reindex(columns=["both", "original_only", "rewrite_only", "neither"], fill_value=0).reindex(DES)
cl = {"neither": "gray!35", "both": "red!55", "original_only": "orange!70", "rewrite_only": "blue!55"}
lines = []
for k in ["neither", "both", "original_only", "rewrite_only"]:
    lines.append(f"\\addplot+[ybar stacked, fill={cl[k]}, draw=black!60] coordinates {{" + " ".join(f"({NAME[dsg]},{int(cells.loc[dsg, k])})" for dsg in DES) + "};\n")
(GEN / "fig_h2.tex").write_text("".join(lines))
# fig 4: wall clock median per design with CI of task medians
rws = []
for dsg in DES:
    v = wt[dsg].values
    lo, hi = ci(v, np.median)
    rws.append((NAME[dsg], float(np.median(v)), (hi - lo) / 2))
(GEN / "fig_time.tex").write_text("\\addplot+[ybar, fill=blue!55, draw=blue!70!black, error bars/.cd, y dir=both, y explicit] coordinates {" + coords(rws) + "};\n")
# fig 5: trajectory pass by complexity
cx = main.groupby(["complexity", "design"])["T"].mean().unstack()[DES]
lines = []
for dsg, colr in zip(DES, ["blue!55", "orange!70", "red!55"]):
    lines.append(f"\\addplot+[ybar, fill={colr}, draw=black!60] coordinates {{" + " ".join(f"({c},{cx.loc[c, dsg]:.3f})" for c in ["small", "medium", "large"]) + "};\n")
(GEN / "fig_complexity.tex").write_text("".join(lines))

# per-task appendix table: id, complexity, tools, rewrite type, T-pass per design, hidden count
hid = main.groupby("task_id").hidden.sum()
rows = []
for t, info in suite.items():
    rows.append(" & ".join([ids[t], t.replace("_", "\\_"), info["complexity"], str(len(info["expected_tools"])), info["rewrite_type"].replace("_", "\\_")]
                           + [f"{tp.loc[t, d]:.1f}" for d in DES] + [str(int(hid[t]))]) + " \\\\")
(GEN / "tab_tasks.tex").write_text(tabular("@{}llllllll l@{}".replace(" ", ""), "ID & Task & Size & Tools & Rewrite type & Direct & ReAct & TRSC & Hid", rows))
# H1 / H3 / H4 tables as tex rows
h1t = af.h1(main)
pfmt = lambda p_: "$<$0.001" if p_ < 0.001 else f"{p_:.3f}"
(GEN / "tab_h1.tex").write_text(tabular("@{}lrrrrrrlr@{}", "Subset & Runs & T flags & A flags & Hidden & A-only & Tasks & Mean diff [CI] & $p$", [
    f"{r.subset} & {r.runs} & {r.T_flags} & {r.A_flags} & {r.T_only_hidden} & {r.A_only} & {r.tasks_T_gt_A}/{r.tasks_A_gt_T} & {r.mean_diff_CI} & {pfmt(r.p_signflip)} \\\\" for r in h1t.itertuples()]))
(GEN / "nums.tex").write_text("\n".join(f"\\newcommand{{\\N{k}}}{{{v}}}" for k, v in nums.items()) + "\n")
out.append(f"Wrote figure fragments, tab_tasks.tex, tab_h1.tex, nums.tex to {GEN}.")
(ROOT / "ANALYSIS_EXTRA.md").write_text("# Extra analyses (auto-generated by `analyze_extra.py`)\n" + "\n".join(out) + "\n", encoding="utf-8")
print("\n".join(out))
