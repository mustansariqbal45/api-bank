"""Build the human-labelling material for all 30 tasks from the main (temperature 0) arm.

  python3 build_validation_sheets.py              -> validation_sheet_all.csv (blind, for Reviewer 1)
                                                     validation_key_all.csv   (automated verdicts, reviewers must not open)
                                                     oracle_validation_sheet.csv (30 rows: is the task oracle itself right?)
  python3 build_validation_sheets.py --r2 FILLED_R1.csv
                                                  -> validation_sheet_R2.csv (blind): random stratified sample + every cell
                                                     where Reviewer 1's G disagrees with the trajectory check T or answer check A
A cell = runs of one design/task/prompt with the same trajectory signature and the same T/A/rule verdicts; one
representative run is shown, the label is inherited by the others (same rule as the pilot sheet).
"""
import argparse
import csv
import random
from collections import defaultdict

from analyze_final import FINAL, PILOT, ROOT, SUITE, DICT_TASKS, runs_of
from trajectory_experiment import validate_run

G_COL = "G_genuine_failure(0/1)"
SHEET_COLS = ["cell_id", "design", "task", "variant", "n_runs_with_this_outcome", "run_id", "prompt", "tool_calls",
              "tool_results", "tool_errors", "final_answer", G_COL, "mechanism_code", "reviewer", "notes"]
KEY_COLS = ["cell_id", "task", "variant", "design", "n_runs_with_this_outcome", "auto_trajectory_failed", "auto_rules_fired",
            "auto_answer_ok", "strict_match_failed"]  # same layout as validation_key_pilot.csv so analyze_validation.py reads it unchanged
R2_SAMPLE_PER_STRATUM = 4  # random cells per (T, A) verdict class on top of the discordant ones


def main_arm_runs():
    runs = []
    for design, d in PILOT.items():
        for run in runs_of(ROOT / "run_logs" / "reports" / d):
            if run["task_id"] in DICT_TASKS:
                continue  # replaced by offline re-runs, same as analyze_final.load
            run.setdefault("architecture", design)
            validate_run(SUITE[run["task_id"]], run)
            runs.append(run)
    for d in sorted(FINAL.iterdir()):
        if (d / "checkpoint.json").exists() and not d.name.startswith("baseline"):
            runs += runs_of(d)
    return runs


def fmt_call(c):
    args = ", ".join(f"{k}={v!r}" for k, v in (c.get("parameters") or {}).items())
    return f"{c['api_name']}({args})"


def build_cells(runs):
    groups = defaultdict(list)
    for r in runs:
        v = r["validation"]
        key = (r["architecture"], r["task_id"], r["variant"], str(v["trajectory_signature"]), v["trajectory_passed"],
               v["final_output_success"], tuple(sorted({f["type"] for f in v["failures"]})))
        groups[key].append(r)
    cells = []
    for key in sorted(groups):
        rep = groups[key][0]
        v = rep["validation"]
        calls = rep["api_calls"]
        cells.append({
            "design": rep["architecture"], "task": rep["task_id"], "variant": rep["variant"], "n": len(groups[key]), "n_runs_with_this_outcome": len(groups[key]),
            "run_id": rep["run_id"], "prompt": rep["prompt"],
            "tool_calls": " > ".join(fmt_call(c) for c in calls),
            "tool_results": " | ".join(f"{c['api_name']}: {str(c.get('result'))[:300]}" for c in calls),
            "tool_errors": " | ".join(f"{c['api_name']}: {c['execution_error']}" for c in calls if c.get("execution_error")),
            "final_answer": rep["final_output"] or f"[no final answer; run_error={rep.get('run_error')}]",
            "T_failed": int(not v["trajectory_passed"]), "A_ok": int(v["final_output_success"]),
            "rules": "|".join(sorted({f["type"] for f in v["failures"]})),
            # comparison check S: executed tool names must equal the key's expected_tools exactly and in listed order
            # (a strict gold-sequence match of the kind used by per-call benchmarks), ToolSearcher calls ignored
            "S_failed": int([c["api_name"] for c in calls if c["api_name"] != "ToolSearcher"] != list(SUITE[rep["task_id"]]["expected_tools"])),
        })
    return cells


def write(path, cols, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main_sheets():
    cells = build_cells(main_arm_runs())
    random.Random(20261120).shuffle(cells)  # reviewer must not see designs/tasks in an order that hints at the verdict
    for i, c in enumerate(cells, 1):
        c["cell_id"] = f"V{i:03d}"
    write(ROOT / "validation_sheet_all.csv", SHEET_COLS, cells)
    write(ROOT / "validation_key_all.csv", KEY_COLS,
          [{**c, "auto_trajectory_failed": c["T_failed"], "auto_rules_fired": c["rules"],
            "auto_answer_ok": c["A_ok"], "strict_match_failed": c["S_failed"]} for c in cells])
    oracle = [{"task_id": t["task_id"], "user_prompt": t["prompts"]["original"], "expected_tools": " > ".join(t["expected_tools"]),
               "expected_args": str(t.get("expected_args")), "final_markers": str(t.get("final_markers")),
               "oracle_complete_and_correct(Y/N)": "", "reviewer": "", "notes": ""} for t in SUITE.values()]
    write(ROOT / "oracle_validation_sheet.csv", list(oracle[0]), oracle)
    print(f"{len(cells)} cells covering {sum(c['n'] for c in cells)} runs, {len({c['task'] for c in cells})} tasks")


def r2_sheet(r1_path):
    sheet = {r["cell_id"]: r for r in csv.DictReader(open(ROOT / "validation_sheet_all.csv", encoding="utf-8"))}
    key = {r["cell_id"]: r for r in csv.DictReader(open(ROOT / "validation_key_all.csv", encoding="utf-8"))}
    g = {r["cell_id"]: r[G_COL].strip() for r in csv.DictReader(open(r1_path, encoding="utf-8")) if r[G_COL].strip() in ("0", "1")}
    if len(g) < len(sheet):
        raise SystemExit(f"Reviewer 1 has labelled {len(g)}/{len(sheet)} cells; finish first")
    disputed = {c for c, k in key.items() if int(g[c]) != int(k["auto_trajectory_failed"]) or int(g[c]) != 1 - int(k["auto_answer_ok"])}
    strata = defaultdict(list)
    for c, k in key.items():
        if c not in disputed:
            strata[(k["auto_trajectory_failed"], k["auto_answer_ok"])].append(c)
    rng = random.Random(20261121)
    picked = disputed | {c for cs in strata.values() for c in rng.sample(cs, min(R2_SAMPLE_PER_STRATUM, len(cs)))}
    rows = [{**sheet[c], G_COL: "", "mechanism_code": "", "reviewer": "", "notes": ""} for c in sorted(picked)]
    rng.shuffle(rows)
    write(ROOT / "validation_sheet_R2.csv", SHEET_COLS, rows)
    print(f"R2 sheet: {len(rows)} cells ({len(disputed)} disputed + sample)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--r2")
    a = ap.parse_args()
    r2_sheet(a.r2) if a.r2 else main_sheets()
