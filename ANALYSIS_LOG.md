# Analysis Track Record (append-only)

Each entry: time, what was done, files touched, result/decision. Newest at the bottom.

## 11 Nov 2026

**01:36** Launched `run_final_study.sh` (new20 x3 designs x 5 repeats, Dictionary re-runs, temp-0.7 baseline). First launch died with its shell; relaunched in a long-lived shell with `caffeinate`. Checkpoint resume lost nothing.

**~09:30** Campaign finished (`ALL DONE`, no `FAILED`): 9 arms, 840 runs (new20 600, dictionary re-run 60, baseline 180). Logs: `run_logs/final/runner.log`, per-arm `FINAL_REPORT.md`, `runs.csv`, `checkpoint.json`.

**09:35** Counted harness timeouts (Ollama `ReadTimeout`, 300 s): 33 of 840 runs. Remaining `run_error`s are tool-call-limit hits (genuine R2 behaviour), not defects.

**09:40** Wrote `retry_timeouts.sh` (protocol rule 8: timeout = mechanism H, retry once). Originals saved per arm as `timeout_first_attempts.json`; retry log `run_logs/final/retry.log`.

**12:20** Retry done. Same 33 runs timed out again (new run_ids, ~300 s apart). Cause: temperature 0 and fixed seed make the generation deterministic, so retry reproduces it. Affected cells (all repeats of the cell):
`new20_trsc`: s3_calculator_history/active_passive, s3_cancel_record_health/politeness_variation, s5_bank_stock/politeness_variation, s6_symptom_unknown/original (20 runs); `new20_direct`: s6_symptom_unknown/phrase_paraphrase (5); `dictionary_rerun_trsc`: large_information_bundle/input_reordering (5); `baseline_trsc`: 3 single runs.
Decision: primary analysis keeps them as failures labelled mechanism H; sensitivity analysis excludes them; report 33/840 (3.9%) in limitations.

**12:46** User approved analysis. Plan: `analyze_final.py` -> `ANALYSIS_RESULTS.md`. Data = 8 pilot tasks (old 300-run logs, re-validated with current validator) + 2 Dictionary re-runs + 20 new tasks; baseline arm for H2. No `statsmodels` installed -> H3 uses the protocol fallback (Friedman + Holm paired permutation); no new dependency added.

**12:50** Wrote `analyze_final.py` (task-clustered H1-H4; sign-flip permutation exact via DP, 10,000-resample task bootstrap, Holm, Friedman; scipy/pandas only). Output: `ANALYSIS_RESULTS.md`, `analysis_runs.csv` (1080 rows). Bugs fixed while building: oldest TRSC pilot log has no T/A split in `validation` (drift checked on overall verdict instead, 0 changes); crosstab duplicate index; p-values printing as 0.000 now `<0.001`.
Data audit: 30 tasks x 3 designs x 10 runs in the main arm = 900, plus 180 baseline; 38 timeouts of 1080 (the 33 above + 5 old pilot Direct timeouts).

**12:51** Results (main arm, temp 0; details in `ANALYSIS_RESULTS.md`):
- Trajectory pass rate: Direct 0.867, ReAct 0.950, TRSC 0.420. Answer pass: 0.933 / 0.967 / 0.587.
- H1 (confirmatory): trajectory check flags more than answer check. All designs: mean per-task difference +0.086 [+0.039, +0.139], 12 tasks T>A vs 1 task A>T, p = 0.001, Holm 0.0024. Driven by TRSC (+0.181, 12 vs 0 tasks, p < 0.001); Direct +0.061 (4 vs 0, p = 0.125, floor of the exact test with 4 discordant tasks); ReAct null. Holds with timeouts excluded (p = 0.002). Hidden failures: 100 of 1080 runs; reverse cases (A fail, T pass) 7, all ReAct.
- H2 (confirmatory): NOT supported. Task x design cells: both 15, original-only 6, rewrite-only 10, neither 59; per-task +0.044 [-0.044, +0.133], sign test p = 0.61. Budget-matched baseline: rewrite yield 0.111 vs baseline 0.078, +0.033 [-0.033, +0.100], p = 0.51. Only new failure type under rewrites: invalid_arguments.
- H3 (secondary): Friedman p < 0.0001; TRSC lower than Direct (-0.447) and ReAct (-0.530), Holm p < 0.001; Direct vs ReAct n.s. (Holm 0.125). Stable across 3 sensitivity checks (timeouts excluded, QueryRegistration tasks dropped, new-20 only).
- H4 (secondary): TRSC median wall-clock 2-2.5x Direct/ReAct (ratio Direct/TRSC 0.48 [0.39, 0.64]); Direct vs ReAct n.s. Holds without timeouts (0.54).
- Not done: G-based sensitivity/specificity/kappa (needs the blinded reviewer sheets), logistic mixed model (statsmodels not installed; protocol fallback used), manual check of discordant cases.

**14:55** User asked to retry the Ollama-timeout runs. Diagnostic: `s3_calculator_history` / `active_passive` / TRSC with `--timeout 900` (3x the protocol value; `run_logs/diag/calc_t900`). Result: timed out again at 900 s (909.7 s wall), after only 2 events (ToolSearcher call returned an unrelated tool, then the next model response never terminated). Ollama was idle/healthy beforehand (`/api/ps`). Conclusion: the 33 timeouts are deterministic runaway generation (no `num_predict` cap in `call_ollama`; temperature 0, fixed seed), not a transient server problem. Longer timeout does not help; changing seed/temperature would break the temp-0 control. Data NOT changed.
Proposed reclassification (needs supervisor/user OK): label these as an agent-side non-termination failure (model never finishes a response), not harness mechanism H; keep as failures in the primary analysis and keep the timeouts-excluded sensitivity. Minor: single-variant runs crash `calculate_metrics` with KeyError when `--variants` omits `original` (diag run only; baseline arms unaffected).

**Nov 15 (correction)** Bug found in `analyze_final.py`: the H1 table and the confirmatory Holm family were computed on all 1080 runs (baseline arm included) instead of the 900 main-arm runs. Fixed (H1 now `main_df`). Corrected H1: mean per-task difference +0.083 [+0.039, +0.133], 10 tasks T>A vs 0 A>T, exact sign-flip p = 0.002 (Holm 0.0039); hidden failures 80 of 900 (Direct 20, ReAct 10, TRSC 50), A-only 5. Earlier figures given to the user (+0.086, 12 vs 1 tasks, p = 0.001, 100 hidden failures) were wrong and must not be quoted. H2-H4 were already main-arm only (unchanged). Also made bootstrap/permutation deterministic per call (fixed seed), so CIs shifted by <=0.001.
**Nov 15** Added `analyze_extra.py` -> `ANALYSIS_EXTRA.md` + `../Manuscript/generated/*` (effect sizes dz / rank-biserial / Kendall W, H2 diagnostics, condition-consistency table, oracle mutant counts, pgfplots data). Supervisor asked for first manuscript draft by 16 Nov (structure: `MS Thesis Structure (Software Engineering).docx`) and consolidated results/validation by 18 Nov.
**Nov 15** First manuscript draft built in `Manuscript/` (LaTeX, thesis structure per `MS Thesis Structure (Software Engineering).docx`; `main.tex` + `chapters/` + `generated/`). Compile: `cd Manuscript && pdflatex main.tex` (x3). Numbers/figures regenerate with `python3 analyze_final.py && python3 analyze_extra.py`. Open (red `\pending{}` in text): human ground-truth labels, second reviewer, rewrite review, university front matter.

## 30 Nov 2026: reviewer labels received and analysed
- Files: `validation_labels/` (copied from Downloads). Reviewer 2 = Muhammad Anees (human, from scratch; main ground truth). Reviewer 1 = Muhammad Mohsin Mushtaq (checked AI-assisted draft): 182/182 cells, 30/30 rewrites, 30/30 oracles filled. Sheets checked: same cell ids, no edits outside label columns.
- `*_ai_assisted.csv` + `REVIEW_NOTES.md`: AI-made first draft, reviewer column blank, notes say it is not an independent review. Reported in the thesis only as a non-independent consistency check, never as a human rater.
- `analyze_validation.py` extended: hidden-failure precision line and `--exclude` for sensitivity runs. Self-test passes.
- Results (Reviewer 1 as G): T sens 0.934 / spec 0.978; A sens 0.651 / spec 0.993; S spec 0.873; hidden failures genuine 65/80; H1 sensitivity diff +0.258 [0.120, 0.410] p=0.004. Human-vs-AI kappa 0.942 (178/182 cells).
- Disagreements T vs G: 15 runs false alarm (corrected wrong Modify call, 3 TRSC cells), 15 runs missed (s1_image_caption, unsupported place name).
- H2 without small_symptom_lookup (AI rater's only "revise"): +0.034, p=0.79; matched +0.023, p=0.73.
- Keys not edited after review. Manuscript updated (abstract, ch3 ethics, ch5 5.4, ch6, ch7, appendix) and recompiled clean, 52 pages.
- Open: second independent human (`reviewer_packet/validation_sheet_R2.csv`, 28 cells) and second human check of rewrites.

- 30 Nov, later: Reviewer 1 (Mohsin) left oracle keys s3_calculator_history and s5_bank_stock blank. Author checked markers against init_database (History.json, Stock.json, Bank.json), both correct, filled Y with note. `reviewer` column filled with his name in `validation_labels/*_ai_assisted.csv` (copies; Downloads originals untouched).
