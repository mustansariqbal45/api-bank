# Frozen rules R1-R9, run record schema and collection procedure (v2, 11 Nov 2026)

Source of truth: `validate_run` and `output_looks_successful` in `trajectory_experiment.py`. A change after protocol sign-off needs a version bump here.

## 1. Rule predicates (R1-R8 = action rules, trajectory pass T; R9 = reply rule, answer pass A)

| Rule | Code `failure.type` | Violated when | Edge case / design note |
|---|---|---|---|
| R1 | `missing_tool_call` | a tool in `expected_tools` is never called (ToolSearcher excluded) | calling it and failing still counts as called |
| R2 | `wrong_tool_selection` | a non-ToolSearcher call names a tool outside `expected_tools` | an extra but harmless tool is still a violation; unparsable calls appear as `<unparsed>` |
| R3 | `execution_order_violation` | for a `depends_on` pair (before, after): `after` is first called before `before` | only true data dependencies (e.g. GetUserToken before token-gated tools); every other order is accepted |
| R4 | `unnecessary_tool_call` | same tool name + identical arguments appears twice (any tool, ToolSearcher included) | a deliberate retry with identical arguments after an error is also flagged; reviewers label such cells case by case |
| R5 | `invalid_arguments` | first call of an expected tool lacks a key, has a value not accepted by the key (whitespace/case-insensitive; list = accepted spellings), or the tool call raised a harness exception | only the first call of each tool is checked; a tool-level error returned in the result is R6, not R5 |
| R6 | `exception_handling_failure` | a tool call raised or returned `exception`, and the final reply contains none of: error, failed, unable, could not, couldn't, unavailable, not found, no result, no entry, does not exist, doesn't exist, no information, invalid | wording list is a heuristic; reviewers judge disputed cases |
| R7 | `execution_error` | the run ended with a harness error: step budget exceeded, timeout, exception | timeouts are mechanism H (harness) and re-run once; both attempts are kept |
| R8 | `unexpected_retrieval` | ToolSearcher is called under Direct or ReAct | design-specific: not a correctness rule for TRSC, and not a universal requirement |
| R9 | `unsupported_final_response` | reply empty, or contains a refusal phrase (I apologize, cannot, can't, unable to, not available, don't/do not include), or lacks a required marker (marker may be a list of accepted spellings; thousands separators ignored), or lacks Urdu script when required | refusal words are not applied on `expected_error` tasks; markers are a lenient heuristic, so A=1 is not proof of genuine success |

Derived: T = no R1-R8 violation; A = R9 passes; hidden failure = A=1 and T=0; outcome in {both_pass, hidden_failure, trajectory_ok_answer_fail, both_fail}.
Oracle defects vs agent failures: a failure caused by the tool, validator, key or harness is coded `H` by the reviewer and reported separately.
Mechanism codes (reviewer): M1 missing action, M2 wrong tool, M3 order, M4 redundant call, M5 bad arguments, M6 swallowed error, M7 step/timeout/exec error, M8 unexpected retrieval, M9 unsupported answer, H harness/tool/oracle defect.

## 2. Run record (one JSON per run in `runs/`, plus `experiment.json`, `runs.csv`, `config.json`)

| Field | Meaning |
|---|---|
| `run_id`, `prompt_id` (`task:variant`), `task_id`, `variant`, `repeat` | identity; the rewrite type is in `task_meta.rewrite_type` |
| `architecture` | agent design: direct, react, trsc |
| `model`, `temperature`, `decoding{temperature, top_p, seed}` | decoding parameters (seed 42; sampling arm uses 42 + repeat - 1) |
| `task_meta{stratum, complexity, origin, rewrite_type, step_budget, timeout_seconds, available_tools}` | task stratum, step budget, tools visible to the agent (TRSC: ToolSearcher only) |
| `started_at`, `completed_at`, `wall_clock_seconds`, `duration_seconds` | wall-clock incl. tool execution (used for H4); `duration_seconds` is model time only |
| `events[]`, `api_calls[]` | raw model outputs and every tool call with parameters, result, `execution_error` |
| `final_output`, `run_error` | reply and harness error (timeout, step limit) |
| `validation{passed, failures[], action_failures[], trajectory_passed, final_output_success, hidden_failure, outcome, direct_tool_sequence, trajectory_signature}` | automated R1-R9 verdicts |
| `config.json: runtime{ollama_version, model_digest}, seed, suite, step_limits, timeout_seconds` | runtime versions for reproducibility |
| reviewer sheets: `G_genuine_failure(0/1)`, `mechanism_code`, `reviewer`, `notes` | independent ground truth (kept outside the run files; pre-adjudication labels preserved) |

## 3. Data collection procedure

1. `python build_suite_30.py && python verify_suite.py` must print `ALL CHECKS PASSED`; commit/tag the suite, rules file and validator as the frozen protocol.
2. Reviewer 2 completes `rewrite_validation_sheet.csv` (4 yes/no checks per rewrite); `revise` rewrites are corrected before any run, never chosen on outcome.
3. Main arm, per design (`--architecture direct|react|trsc`), temperature 0, 5 repeats, all 60 prompts:
   `python trajectory_experiment.py --suite trajectory_30_suite.json --architecture <design> --repeats 5 --output-dir run_logs/final/<design>`
   (pilot tasks already run may be retained if the validator verdicts are unchanged; Dictionary tasks are re-run).
4. H2 budget-matched baseline arm, per design, original prompts only, temperature 0.7, 2 repeats (distinct seeds):
   `python trajectory_experiment.py --suite trajectory_30_suite.json --architecture <design> --variants original --temperature 0.7 --repeats 2 --output-dir run_logs/final/<design>_baseline`
5. Interrupted runs continue with `--resume`; runs ending in a timeout are re-run once and both attempts are kept.
6. Extract unique outcome cells to the blind sheet; two reviewers label G and mechanism independently; keep pre-adjudication copies; ALL cells where reviewers disagree or T and A disagree are labelled by both.
7. `python analyze_validation.py --sheet <reviewer1.csv> --sheet2 <reviewer2.csv> --key <key.csv>` gives the confusion matrix, sensitivity, kappa and the H1 task-level test; `preliminary_analysis.py` pattern is reused for H2-H4 on the final logs.
8. Archive raw logs, sheets, scripts and `config.json` as the reproducibility package.
