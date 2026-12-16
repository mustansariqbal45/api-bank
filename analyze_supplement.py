"""Supplementary controls S1 and S2 (design limitations, review of 20 Nov 2026). Exploratory; main analysis is unchanged.

S1  rewritten prompts at temperature 0.7 (2 draws, baseline seeds) vs the original-prompt baseline at 0.7: matched decoding for H2.
S2  Direct/ReAct offered all 28 suite tools (not just the task's tools), temperature 0: effect of tool hand-over on H3.
Run: python3 analyze_supplement.py  -> ANALYSIS_SUPPLEMENT.md
"""
import numpy as np
import pandas as pd

from analyze_final import (DESIGNS, FINAL, ROOT, boot_ci, fmt, load, md_table, runs_of, sign_test_p, signflip_p, to_row)

SUP = ROOT / "run_logs" / "supplement"


def load_supplement():
    rows = []
    for d in sorted(SUP.iterdir()) if SUP.exists() else []:
        if (d / "checkpoint.json").exists():
            rows += [to_row(r, "supplement", d.name.split("_")[0]) for r in runs_of(d)]
    return pd.DataFrame(rows)


def paired(a, b):
    """a, b: per-task Series. Returns mean difference [CI] with exact sign-flip and sign-test p."""
    d = (a - b).dropna()
    return dict(n=len(d), diff=fmt(d.mean(), boot_ci(d.values), signflip_p(d.values)), sign_p=sign_test_p(d.values),
                up=int((d > 1e-12).sum()), down=int((d < -1e-12).sum()))


def s1(df, sup):
    main = df[df.arm == "main"]
    orig_fail = (1 - main[main.variant == "original"]["T"]).groupby([main.task_id, main.design]).mean() > 0.5
    any_fail = lambda s: (1 - s["T"]).groupby([s.task_id, s.design]).max() > 0
    rew07, base07 = any_fail(sup[sup.arm == "s1"]), any_fail(df[df.arm == "baseline"])
    y = pd.DataFrame({"orig_pass": ~orig_fail, "rew": rew07, "base": base07}).dropna()
    y["rew_yield"] = (y.orig_pass & y.rew).astype(float)
    y["base_yield"] = (y.orig_pass & y.base).astype(float)
    per = y.groupby("task_id")[["rew_yield", "base_yield"]].mean()
    rows = [dict(design=dz, cells_orig_pass=int(g.orig_pass.sum()), rewrite07_fail=int((g.orig_pass & g.rew).sum()),
                 baseline07_fail=int((g.orig_pass & g.base).sum())) for dz, g in y.groupby(level="design")]
    flip = lambda s: (s.groupby([s.task_id, s.design])["T"].nunique() > 1).mean()
    return dict(cells=len(y), table=pd.DataFrame(rows), rew=per.rew_yield.mean(), base=per.base_yield.mean(),
                test=paired(per.rew_yield, per.base_yield) if len(per) else None,
                flip_rew07=flip(sup[sup.arm == "s1"]), flip_base07=flip(df[df.arm == "baseline"]))


def s2(df, sup):
    main = df[df.arm == "main"]
    t_main = main.groupby(["task_id", "design"])["T"].mean().unstack()
    t_all = sup[sup.arm == "s2"].groupby(["task_id", "design"])["T"].mean().unstack()
    out = {}
    for dz in ("direct", "react"):
        if dz in t_all:
            out[dz] = dict(expected=t_main[dz].mean(), all_tools=t_all[dz].mean(), change=paired(t_all[dz], t_main[dz]),
                           vs_trsc_expected=paired(t_main[dz], t_main["trsc"]), vs_trsc_all=paired(t_all[dz], t_main["trsc"]))
    wrong = lambda s: int(s.failures.str.contains("wrong_tool_selection").sum())
    hidden = lambda s: int(s.hidden.sum())
    counts = [dict(arm=f"{dz} {name}", runs=len(s), trajectory_fail=int((1 - s["T"]).sum()), hidden_failures=hidden(s),
                   wrong_tool_runs=wrong(s), timeouts=int(s.timeout.sum()))
              for dz in ("direct", "react") for name, s in (("expected tools", main[main.design == dz]),
                                                            ("all 28 tools", sup[(sup.arm == "s2") & (sup.design == dz)])) if len(s)]
    return out, pd.DataFrame(counts)


def main():
    df, _ = load()
    sup = load_supplement()
    if sup.empty:
        raise SystemExit("no supplementary runs found")
    md = ["# Supplementary controls S1 and S2 (exploratory)\n", f"Runs loaded: {sup.groupby('arm').size().to_dict()}\n"]
    if (sup.arm == "s1").any():
        r = s1(df, sup)
        md += ["## S1: rewrites at temperature 0.7 vs original-prompt baseline at 0.7\n",
               f"Cells with a prompt-original pass: {r['cells']} (all three designs). Yield = cell fails in either of 2 draws.\n",
               md_table(r["table"]), f"\nPer-task mean yield: rewrite@0.7 {r['rew']:.3f}, baseline@0.7 {r['base']:.3f}.\n",
               f"Paired difference (rewrite - baseline): {r['test']}\n" if r["test"] else "",
               f"Share of cells whose verdict differs between the 2 draws: rewrite@0.7 {r['flip_rew07']:.3f}, baseline@0.7 {r['flip_base07']:.3f}.\n"]
    if (sup.arm == "s2").any():
        out, counts = s2(df, sup)
        md += ["## S2: Direct/ReAct offered all 28 tools\n", md_table(counts), "\n"]
        for dz, v in out.items():
            md.append(f"- **{dz}**: per-task trajectory pass {v['expected']:.3f} (task tools only) vs {v['all_tools']:.3f} (all tools); "
                      f"change {v['change']}. Gap to TRSC: {v['vs_trsc_expected']} (task tools) -> {v['vs_trsc_all']} (all tools).")
    (ROOT / "ANALYSIS_SUPPLEMENT.md").write_text("\n".join(map(str, md)) + "\n", encoding="utf-8")
    print("\n".join(map(str, md)))


if __name__ == "__main__":
    main()
