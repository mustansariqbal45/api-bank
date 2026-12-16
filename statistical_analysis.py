"""Statistical tests on the 300-run experiment (3 architectures x 20 prompts x 5 repeats).

Unit of analysis = prompt (task x variant), paired across architectures, because the 5
repeats at temperature 0 are near-identical and would inflate n if counted as independent.
Run:  python statistical_analysis.py  ->  writes STATISTICAL_TESTS.md next to the master report.
"""
import itertools
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPORTS = Path(__file__).parent / "run_logs" / "reports"
SOURCES = {
    "TRSC": "ollama_qwen35_100_tests_20260908",
    "Direct": "direct_qwen35_100_tests_20260908",
    "ReAct": "react_qwen35_100_tests_20260908",
}
OUT = REPORTS / "MASTER_20260909" / "STATISTICAL_TESTS.md"
ARCHS = list(SOURCES)
RNG = np.random.default_rng(0)

df = pd.concat(
    [pd.read_csv(REPORTS / d / "runs.csv").assign(arch=a) for a, d in SOURCES.items()],
    ignore_index=True,
)
df["traj_ok"] = df.validation_passed.astype(int)
df["ans_ok"] = df.final_output_success.astype(int)
df["hidden"] = df.hidden_failure.astype(int)
df["is_original"] = df.variant == "original"
assert len(df) == 300 and df.groupby("arch").size().eq(100).all()

# one row per prompt (task x variant), one column per architecture
prompt = df.groupby(["arch", "task_id", "variant"]).agg(
    traj_ok=("traj_ok", "mean"), ans_ok=("ans_ok", "mean"), hidden=("hidden", "mean"),
    calls=("tool_call_count", "mean"), secs=("duration_seconds", "mean"),
).reset_index()


def wide(col):
    return prompt.pivot(index=["task_id", "variant"], columns="arch", values=col)[ARCHS]


def holm(pvals):
    order = np.argsort(pvals)
    adj, running = np.empty(len(pvals)), 0.0
    for rank, i in enumerate(order):
        running = max(running, (len(pvals) - rank) * pvals[i])
        adj[i] = min(1.0, running)
    return adj


def friedman_block(col, label):
    w = wide(col)
    chi, p = stats.friedmanchisquare(*[w[a] for a in ARCHS])
    n, k = w.shape
    kendall_w = chi / (n * (k - 1))
    rows, raw = [], []
    for a, b in itertools.combinations(ARCHS, 2):
        d = w[a] - w[b]
        pw = 1.0 if (d == 0).all() else stats.wilcoxon(w[a], w[b]).pvalue
        raw.append(pw)
        rows.append((a, b, d.mean()))
    adj = holm(np.array(raw))
    lines = [f"**{label}** (n={n} prompts): Friedman chi2={chi:.2f}, p={p:.4f}, Kendall W={kendall_w:.2f}"]
    lines.append("")
    lines.append("| Pair | Mean difference | Wilcoxon p (Holm-adjusted) |")
    lines.append("|---|---:|---:|")
    for (a, b, md), pr in zip(rows, adj):
        lines.append(f"| {a} vs {b} | {md:+.3f} | {pr:.4f} |")
    return "\n".join(lines)


md = ["# Statistical tests on the 300-run experiment", "",
      "Unit of analysis: the prompt (10 tasks x 2 variants = 20 prompts), paired across the three "
      "architectures. The 5 repeats per prompt are near-identical at temperature 0 (TSR ~ 1), so counting "
      "them as independent would overstate n. Significance level 0.05, Holm correction for pairwise tests.",
      "", "## Why not t-test / ANOVA?", ""]

# --- normality check justifying nonparametric tests
shap = {c: stats.shapiro(wide(c).to_numpy().ravel()).pvalue for c in ("hidden", "calls", "secs")}
md += [f"Shapiro-Wilk on per-prompt values: hidden-failure rate p={shap['hidden']:.4g}, tool calls p={shap['calls']:.4g}, "
       f"duration p={shap['secs']:.4g}. Outcomes are binary/proportions or skewed, so the normality assumption of "
       "t-test and one-way ANOVA fails, and the same 20 prompts are used in all three architectures (paired design). "
       "The matching tests are **Friedman** (repeated-measures ANOVA analogue), **Wilcoxon signed-rank** (paired t-test "
       "analogue), **chi-square** and **McNemar** (categorical).", ""]

# --- Q1: do architectures differ?
md += ["## Q1. Do the three architectures differ? (objective O5)", "",
       friedman_block("hidden", "Hidden-failure rate per prompt"), "",
       friedman_block("traj_ok", "Trajectory-valid rate per prompt"), "",
       friedman_block("calls", "Tool calls per run (mean per prompt)"), "",
       friedman_block("secs", "Duration in seconds (mean per prompt)"), ""]

ct = pd.crosstab(df.arch, np.select([df.traj_ok.eq(1), df.hidden.eq(1)], ["both pass", "hidden failure"], "both fail"))
chi, p, dof, _ = stats.chi2_contingency(ct)
cramers_v = np.sqrt(chi / (ct.to_numpy().sum() * (min(ct.shape) - 1)))
md += ["Run-level outcome table (chi-square treats runs as independent, so read it as supporting evidence only):", "",
       "| Architecture | " + " | ".join(ct.columns) + " |", "|---|" + "---:|" * ct.shape[1],
       *[f"| {a} | " + " | ".join(str(v) for v in row) + " |" for a, row in ct.iterrows()], "",
       f"Chi-square({dof})={chi:.2f}, p={p:.3g}, Cramer's V={cramers_v:.2f}.", ""]

# --- Q2: does answer-only checking miss failures? (objective O4)
md += ["## Q2. Does answer-only checking miss failures? (objective O4)", "",
       "Per architecture: the same runs are judged twice (answer vs trajectory). McNemar exact test on the "
       "discordant runs; HFDR with 95% bootstrap CI (resampling prompts, 5000 draws).", "",
       "| Architecture | Answer passes | Trajectory passes | Hidden (answer ok, trajectory bad) | Opposite | McNemar exact p | HFDR [95% CI] |",
       "|---|---:|---:|---:|---:|---:|---|"]
for a in ARCHS:
    d = df[df.arch == a]
    b, c = int(((d.ans_ok == 1) & (d.traj_ok == 0)).sum()), int(((d.ans_ok == 0) & (d.traj_ok == 1)).sum())
    pm = 1.0 if b + c == 0 else stats.binomtest(b, b + c, 0.5).pvalue
    g = [x for _, x in d.groupby(["task_id", "variant"])]
    boots = []
    for _ in range(5000):
        s = pd.concat([g[i] for i in RNG.integers(0, len(g), len(g))])
        failed = (s.traj_ok == 0).sum()
        boots.append(s.hidden.sum() / failed if failed else np.nan)
    lo, hi = np.nanpercentile(boots, [2.5, 97.5])
    hfdr = d.hidden.sum() / (d.traj_ok == 0).sum()
    md.append(f"| {a} | {int(d.ans_ok.sum())}/100 | {int(d.traj_ok.sum())}/100 | {b} | {c} | {pm:.2g} | {hfdr:.2f} [{lo:.2f}, {hi:.2f}] |")
md.append("")

# --- Q3: does rewording change reliability? (objective O3)
md += ["## Q3. Does rewording the prompt change reliability? (objective O3)", "",
       "Paired by task: trajectory-valid rate of the original prompt vs its reworded variant, Wilcoxon signed-rank (n=10 tasks per architecture).", "",
       "| Architecture | Original valid | Reworded valid | Wilcoxon p |", "|---|---:|---:|---:|"]
for a in ARCHS:
    d = df[df.arch == a]
    t = d.groupby(["task_id", "is_original"]).traj_ok.mean().unstack()
    diff = t[True] - t[False]
    pw = 1.0 if (diff == 0).all() else stats.wilcoxon(t[True], t[False]).pvalue
    md.append(f"| {a} | {t[True].mean():.2f} | {t[False].mean():.2f} | {pw:.3f} |")
md.append("")

# --- Q4: does task size matter?
size = df.task_id.str.split("_").str[0]
md += ["## Q4. Does the number of tools (task size) matter?", "",
       "Trajectory-valid rate by task size, chi-square on run counts per architecture:", "",
       "| Architecture | " + " | ".join(sorted(size.unique())) + " | Chi-square p |", "|---|" + "---:|" * (size.nunique() + 1)]
for a in ARCHS:
    d = df[df.arch == a]
    ctab = pd.crosstab(size[d.index], d.traj_ok)
    rates = d.groupby(size[d.index]).traj_ok.mean()
    pc = stats.chi2_contingency(ctab)[1] if ctab.shape[1] > 1 else 1.0
    md.append(f"| {a} | " + " | ".join(f"{rates[s]:.2f}" for s in sorted(size.unique())) + f" | {pc:.2g} |")
md.append("")

md += ["## Limitations of the tests", "",
       "- 20 prompts per architecture is a small n; p-values show direction of effect, not precise effect sizes.",
       "- One model (qwen3.5) at temperature 0. Repeats add little independent information, so run-level tests (chi-square, McNemar on runs) are shown only as supporting evidence.",
       "- Wilcoxon with many tied (zero) differences has low power; Holm correction is conservative.", ""]

OUT.write_text("\n".join(md))
print("\n".join(md))
