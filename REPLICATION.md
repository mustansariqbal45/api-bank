# Replication package

Data and code for *Detecting Hidden Failures in Tool-Calling LLM Agents through Trajectory-Level Testing: An Empirical Evaluation* (submitted to Software Quality Journal). Built on the API-Bank tools and tasks (Li et al., EMNLP 2023; Apache-2.0).

## Contents

| Path | What |
|---|---|
| `trajectory_30_suite.json` | The 30 tasks with oracle keys (expected tools, arguments, dependencies, reply markers) and rewrites |
| `trajectory_experiment.py` | Test harness, rules R1-R9, runner (Ollama) |
| `verify_suite.py` | Offline check: gold replay of all 30 tasks + 211 mutants. Prints `ALL CHECKS PASSED` |
| `run_logs/final/`, `run_logs/reports/`, `run_logs/supplement/` | Run logs: main arm (900 runs incl. pilot), baseline (180), controls S1 (180) and S2 (600) |
| `validation_labels/` | Human labels. `*_Anees.csv` = Reviewer 2 (blind, ground truth); `*_ai_assisted.csv` = Reviewer 1 (checked an AI draft, changed nothing) |
| `reviewer_packet/`, `validation_*.csv`, `oracle_validation_sheet.csv`, `rewrite_validation_sheet.csv` | Material given to reviewers; automated verdict key |
| `analysis_runs.csv`, `ANALYSIS_*.md` | Consolidated run table and generated analysis output |
| `analyze_final.py`, `analyze_extra.py`, `analyze_supplement.py`, `analyze_validation.py` | Analysis scripts |
| `STUDY_PROTOCOL.md`, `RULES_AND_DATA_DICTIONARY.md` | Protocol and rule / column definitions |
| `apis/`, `init_database/`, `tool_manager.py`, `utils.py`, `api_call_extraction.py` | API-Bank tools (modified: offline Dictionary, no live services) |

## Reproduce (no model needed)

```bash
pip install -r requirements.txt
python3 verify_suite.py                      # ALL CHECKS PASSED
python3 analyze_validation.py --sheet validation_labels/validation_sheet_all_Anees.csv
python3 analyze_final.py && python3 analyze_extra.py && python3 analyze_supplement.py
```

Re-running the experiment needs [Ollama](https://ollama.com) with `qwen3.5:latest`; see `run_final_study.sh` and `run_supplement.sh`. LLM output is not guaranteed to repeat exactly, so new runs may differ slightly from the logged ones.
