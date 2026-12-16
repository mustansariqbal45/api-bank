# Study Protocol and Preliminary Analysis (v2, 11 Nov 2026)

Scope: Qwen3.5 (Ollama), Direct / ReAct / TRSC, rules R1-R9 unchanged. Companion files: `PRELIMINARY_ANALYSIS.md` (run_logs/reports), `preliminary_analysis.py`, `select_tasks.py`, `new_tasks_oracle_draft.json`, `trajectory_30_suite.json` (+ `build_suite_30.py`, `verify_suite.py`), `RULES_AND_DATA_DICTIONARY.md` (frozen R1-R9 predicates, run schema, collection procedure), `rewrite_validation_sheet.csv`, `validation_sheet_pilot.csv` (blind) + `validation_key_pilot.csv` (automated verdicts), `analyze_validation.py`.

### Supervisor's request -> where answered
| Request | Section | Status |
|---|---|---|
| Review the 10-task dataset, find coverage gaps | 1 | done |
| Select ~30 tasks over complexity / dependency / failure modes | 2, 11 | done: `trajectory_30_suite.json`, offline replay passes |
| Expected tool interactions and ground truth per task | 2, 5, `RULES_AND_DATA_DICTIONARY.md` | oracle keys written and tested; human labels G for pilot cells **open** (needs reviewers) |
| Agent configs, run counts, metrics, data collection | 3, 4, `RULES_AND_DATA_DICTIONARY.md` | done (frozen at sign-off) |
| Rationale for runs; distribution over tasks/prompts | 3 | done |
| Independent / dependent variables, controls, measures | 4 | done |
| Statistical methods; repeats; CIs, variability, effect sizes | 6 | done |
| Preliminary analysis of existing data | 7 | done (task-clustered, n = 10) |
| Limitations needing extra experiments | 8 | done |
| Q3: framework accuracy vs manual ground truth | 5, `analyze_validation.py` | method and script ready; **needs reviewer labels** |


## 1. Review of the existing 10-task dataset

| Stratum | Tasks | Tools |
|---|---|---|
| 1 tool | 4 | GetToday, Calculator, Wiki, SymptomSearch |
| 2-3 tools | 3 | date+calc, emergency+symptom+calc, search+wiki+calc |
| 5-6 tools | 3 | information bundle, medical bundle, six-tool bundle |

Coverage gaps (why more tasks are needed):

1. **No true data dependency.** All 8 tools are independent, so R3 (order) can never fire (`enforce_order=false` everywhere).
2. **No deliberate error-path task.** R6 (swallowed tool error) was only exercised by accident (Dictionary "Failed." in 46 runs, Wiki "Keyword not found." in 10 runs).
3. **Only read-only information tools.** No state-changing / argument-heavy calls (tokens, times, attendees, IDs), so R5 (invalid arguments) is barely tested.
4. **One domain family** (info + medical + calculator). Only 10 independent sampling units.
5. **One rewrite per task, rewrite validity never independently checked.**
6. **No independent ground truth G** and no second reviewer.

## 2. Proposed task set: 30 tasks (10 existing + 20 new)

Selection is pre-registered and seeded (`select_tasks.py`, seed 7) from the API-Bank level-1/level-2 gold dialogues, so (a) tasks are not chosen after seeing failures, and (b) the gold API calls written by the benchmark authors give an *independent* expected-tool/argument key. One dialogue per distinct tool set per stratum.

| Stratum | New tasks | Drawn from |
|---|---:|---|
| S1 one call | 3 | CancelTimedSwitch-1-1, ImageCaption-1-1, OpenBankAccount-1-1 |
| S2 token dependency (GetUserToken -> X) | 6 | AddAgenda-2-2, AddMeeting-2-3, AddAlarm-2-1, AddReminder-1-1, QueryMeeting (GetMeeting-1-1), ModifyAgenda-1-1 |
| S3 two independent calls | 3 | Calculator+QueryHistoryToday, CancelRegistration+RecordHealthData, QueryRegistration+AppointmentRegistration |
| S4 three calls | 4 | Cancel+Record+QueryRegistration, GetUserToken+ModifyReminder+AddAgenda, Record+Appointment+EmergencyKnowledge, Record+Appointment+QueryRegistration |
| S5 four calls (pool has only 2 sets: both taken) | 2 | GetToday+GetUserToken+ModifyMeeting+ModifyAlarm, OpenBankAccount+GetUserToken+QueryBalance+QueryStock |
| S6 designed error-path | 2 | E1: Wiki(`zxqvkj`) -> "Keyword not found." + Calculator(`12*12`=144). E2: SymptomSearch(`zxqvkj`) -> "The symptom does not exist." + GetToday |

Resulting 30-task profile: 1 call = 7, 2 calls = 12, 3 calls = 6, 4 calls = 2, 5-6 calls = 3. True dependencies: 10 of 20 new tasks. Error-path: 2.

Per task, the oracle key (`new_tasks_oracle_draft.json`) holds: expected tools, expected arguments (from gold `param_dict`), gold outputs, `depends_on` pairs (only real dependencies, e.g. GetUserToken before token-gated tools; every other order is acceptable), `expected_error` flag for S6, final-answer markers. Keys are written and versioned BEFORE any new run.

Known gold defects to fix in the key by hand: e.g. in `CancelRegistration-RecordHealthData-QueryRegistration-2-1` the gold QueryRegistration uses patient "Jane Smith" while the dialogue patient is "Sarah Johnson". Gold is a starting point, not infallible.

Rewrites: one per task, written in advance from the catalog (synonym, paraphrase, reorder, active-passive, politeness, date-format; the pilot tasks keep their original rewrite). Type was chosen to suit the task wording, not by outcome, and the type counts are reported in section 11. A second person fills `rewrite_validation_sheet.csv` (same tools needed, same argument values, same end state, no new ambiguity) before running. Rejected rewrites are revised, never selected on outcome.

## 3. Design, run counts and distribution

| Level | Choice |
|---|---|
| Task | 30 (primary sampling unit) |
| Prompt | original + 1 validated rewrite = 60 prompts |
| Repeat | 5 per prompt x design |
| Design | Direct, ReAct, TRSC |
| Total | 30 x 2 x 5 x 3 = **900 executions** (every task gets exactly 30) |

- Retain from pilot: 8 tasks x 2 x 5 x 3 = **240 runs** (the 3 designs' logs re-validate identically with the current validator: 0/300 verdict changes). Re-run the 2 tasks that call Dictionary (60 runs) after Dictionary is replaced by a local fixture (see section 7).
- New: 20 tasks x 2 x 5 x 3 = **600 runs**; plus 60 re-runs.
- H2 budget-matched baseline arm (original prompt, temperature 0.7, 2 runs per task x design = 180 runs). Needed because at temperature 0 a repeat is a duplicate: 0 of 60 pilot design x prompt cells had any verdict change over 5 repeats.
- Rationale: the number of tasks drives inferential precision (section 6 power table), 5 repeats are kept to document within-task variability and to stay comparable to the pilot, not to inflate n. Cost: roughly 0.5-0.9 min per run in the pilot, so about 10-12 h of compute for 660 runs plus about 3 h for the baseline arm.
- Distribution is balanced by construction: each task contributes 2 prompts x 3 designs x 5 repeats; the 900 runs are never treated as n = 900.

## 4. Variables, controls, measures

Independent: agent design (3), prompt variant (original/rewrite), task complexity stratum (and dependency yes/no), repeat index. Dependent: A (R9 pass), T (R1-R8 pass), G (independently adjudicated genuine failure), hidden failure (A=1, T=0), per-rule violation, wall-clock seconds, tool-call count.

Controlled: one model (qwen3.5:latest), temperature 0 (main arm), top_p 1, same tool set per task, same step budget per task (6-16 by complexity), same timeout (300 s), same system prompt per design, identical DB initial state per run (verify reset: `ToolManager` rebuilt per run), identical hardware. Recorded unavoidable differences: TRSC ToolSearcher discovery calls; R8 applies to Direct/ReAct only and is documented as design-specific.

Measures: failure sensitivity P(flag | G=1) for T and A; specificity; PPV/NPV; hidden-failure proportion over all runs; HFDR = hidden failures / failed executions (numerator and denominator always printed); additional detection yield; per-task repeat success proportion; TSR/TCS/MSI as supplementary stability metrics; median wall-clock (completed_at - started_at; the old `duration_seconds` is model time only and is not used).

## 5. Ground truth and validation (answers question 3)

1. Freeze R1-R9 as executable predicates (`validate_run`). Changes made now: pairwise `depends_on` ordering (R3 only for true dependencies) and `expected_error` (so an honest "could not find X" reply is not failed by R9's refusal words). Existing tasks are unaffected.
2. Reviewer 1 labels every unique outcome cell from raw logs, blind to automated verdicts (`validation_sheet_pilot.csv` has the automated columns removed; they are in `validation_key_pilot.csv`, which reviewers must not open): G (0/1) + mechanism code (M1 missing action, M2 wrong tool, M3 order, M4 redundant call, M5 bad arguments, M6 swallowed error, M7 step/timeout/exec error, M8 unexpected retrieval, M9 unsupported answer, H harness/tool defect). Identical-signature runs inherit the cell label. The pilot cells are already extracted: **61 unique cells for the 300 runs** (`validation_sheet_pilot.csv`), so all of them can be labelled, not just a subset.
3. Reviewer 2 (independent) labels a stratified subset plus ALL discordant / disputed cells. Keep pre-adjudication labels; report per-class agreement, Cohen's kappa with the prevalence caveat, and positive/negative agreement.
4. Defects of the harness, validator or oracle are labelled H and excluded from agent-failure counts in the primary analysis (reported side by side).
5. Accuracy of the framework = confusion matrix of T vs G (and A vs G) at run level with task-cluster bootstrap CIs.

## 6. Statistical analysis plan (follows the supervisor's plan)

Unit = task; prompts, repeats and designs are nested/paired within it. No individual run is an independent McNemar pair.

| Q / hypothesis | Estimate | Test | CI |
|---|---|---|---|
| H1 trajectory vs answer-only | per-task sensitivity difference (T minus A), plus 2x2 discordance table | task-level exact sign-flip permutation (GEE with task cluster as sensitivity check); discordant cases checked manually | 95% task-cluster bootstrap (10,000 resamples) |
| H2 rewrite vs original | original-only / rewrite-only / both / neither per task; rewrite-only yield and new failure mechanisms | exact sign test of discordance; compared with the budget-matched baseline arm | task-bootstrap; if baseline missing the result is descriptive |
| H3 design reliability (secondary) | task-level trajectory-validity, absolute risk differences | logistic mixed model (task random intercept; design, variant, complexity fixed); fallback Friedman + Holm paired permutation | task-bootstrap |
| H4 time (secondary) | per task x design median wall-clock, paired median differences and ratios | Friedman + Holm paired permutation; timeouts retained, reported separately | task-bootstrap |

Confirmatory family: H1 and H2, Holm over the two p-values, two-sided alpha 0.05. H3/H4 exploratory, Holm within each outcome.

Repeated executions: collapse repeats to a per-prompt proportion, then prompts to a per-task value before inference; repeats only feed variability descriptions (per-task SD/range, between-task variance share).

Effect sizes and variability: sensitivity / risk differences, paired odds ratio (b/c with 0.5 correction) for discordance, Kendall's W for Friedman, median differences/ratios with IQR for time. Zero cells use exact methods; no equivalence is claimed from zero failures. Shapiro-Wilk on runs is not used to choose tests.

Robustness: leave-one-task-out, excluding R7/R8-only failures, excluding H-labelled harness defects, high-complexity tasks removed.

Power / precision (simulation in `preliminary_analysis.py`, exact sign test, reverse discordance 10% of forward; alpha .05 / Holm .025):

| Tasks | q=0.2 | q=0.3 | q=0.4 |
|---:|---|---|---|
| 20 | 0.15 / 0.06 | 0.41 / 0.27 | 0.64 / 0.51 |
| 30 | 0.40 / 0.27 | 0.71 / 0.60 | 0.87 / 0.80 |
| 40 | 0.62 / 0.50 | 0.86 / 0.79 | 0.96 / 0.92 |
| 50 | 0.77 / 0.67 | 0.95 / 0.90 | 0.99 / 0.97 |

(q = share of tasks that are discordant in the favoured direction.) 30 tasks is the feasible choice for the one-month schedule; if the true q is below about 0.3, H1/H2 are underpowered and will be reported as exploratory with effect-size precision.

## 7. Preliminary analysis of the 300 existing runs (task-clustered, n = 10 tasks)

Full tables: `run_logs/reports/PRELIMINARY_ANALYSIS.md`.

- **H1 (proxy only, no G yet).** Trajectory flags 40% of runs, answer check 25%; hidden failures 45/300 (Direct 20, ReAct 15, TRSC 10), reverse cases 0. 5 of 10 tasks have hidden failures, 5 vs 0 tasks in the favourable direction: mean flag-rate difference +0.15 [95% CI +0.05, +0.27], exact p = 0.0625. This is the smallest p possible with 5 discordant tasks, so even a perfect pattern is borderline at n = 10: a direct argument for 30 tasks. It is a flag difference, not sensitivity.
- **H2.** Task x design cells: original-only 2, rewrite-only 6, both 8, neither 14. Per task rewrite-only minus original-only +0.40 [-0.20, +1.00], exact p = 0.45. No failure mechanism appeared only under rewrites. Budget-matched baseline (a second original repeat) found 0% new failing cells vs 20% for the rewrite, but at temperature 0 that baseline is weak by construction.
- **H3 (secondary).** Task-level Friedman chi2 = 6.08, p = 0.048 (earlier prompt-level p = 0.027 was optimistic). TRSC minus Direct -0.30, TRSC minus ReAct -0.30 (CIs exclude 0), Holm p = 0.22 and 0.19: not confirmed. Direct = ReAct.
- **H4 (secondary).** Wall-clock medians TRSC 28.2 s, Direct 32.2 s, ReAct 18.7 s; Friedman p = 0.30; no pairwise Holm p < 0.5. The article's "TRSC about 20 s slower" statement rests on model-time means and should be replaced by these medians with CIs.
- **Repeats.** 0/60 cells with a mixed trajectory or answer verdict; 1 cell with a different tool sequence. Repeats add almost no information at temperature 0.
- **Case studies available**: (1) missing tool + good-looking answer: Direct `medium_medical_calculation` original, only EmergencyKnowledge called, reply still reports 2000 (needs adjudication: calculated by the model, not the tool); (2) rewrite-induced change: Direct `medium_date_calculation`, original GetToday>Calculator passes, reordered prompt calls only Calculator; (3) error/retry/step limit: Direct `large_six_tool_bundle` Dictionary "Failed." retried, and TRSC `large_information_bundle` hitting the 14-call limit.

## 8. Limitations of the existing data and extra experiments needed

1. **Dictionary depends on a live web service** (`api.dictionaryapi.dev`) and failed in 46 runs ("Failed."); Translate had a `googletrans` network fallback (the pilot phrase "drink water and rest" -> Urdu was already in an offline table, so pilot runs were not affected). "Deterministic, side-effect-free mock tools" in the article was therefore wrong for Dictionary. Fix (done): offline fixtures for Dictionary (`algorithm`, `data`) and Translate (network fallback removed); `verify_suite.py` replays all gold calls with sockets disabled; re-run the 2 Dictionary tasks (60 runs); disclose.
2. Dictionary failures make the two large Dictionary tasks unachievable, so their R6/R4 flags are confounded by a tool defect, not purely agent behavior.
3. TRSC logs were produced by an older validator schema (no `action_failures`). Re-validation with the current validator gave 0/300 changes, so verdicts stand; archive this check.
4. No independent G, so H1/H3 results are flag-based until the 61 pilot cells are labelled; some "hidden failures" (e.g. a correct sum computed without the Calculator) may be judged non-genuine.
5. R9 is lenient (marker match) and its refusal words can fail an honest error report; fixed for S6 via `expected_error`.
6. Rewrite validity was not independently checked, and each task has only one rewrite.
7. No data-dependency, state-changing or designed error tasks (covered by the 20 new tasks).
8. Timing: old `duration_seconds` is model time only; wall-clock is recomputed from raw timestamps. Seed, model digest and Ollama version were not logged. Done: every new run records `wall_clock_seconds`; `config.json` records seed (42, also sent to Ollama), Ollama version and model digest.
9. Temperature 0 is not deterministic by guarantee, and the baseline for H2 needs a temperature 0.7 arm.
10. One model, one benchmark, one language: task-level generalisation only.

## 9. Timeline (to ~10 Dec)

| Dates | Deliverable |
|---|---|
| 10-11 Nov | This protocol + preliminary analysis to supervisor |
| 12-14 Nov | **Done (10 Nov):** oracle keys + 40 prompts in `trajectory_30_suite.json`, Dictionary/Translate fixtures, `verify_suite.py` passes. **Open:** second person validates the 20 rewrites; reviewers label the 61 pilot cells (`validation_sheet_pilot.csv`); freeze and tag the protocol |
| 15-16 Nov | 2-repeat dry run of new tasks to catch harness defects only |
| 17-24 Nov | Full runs (600 + 60, then 180 baseline) |
| 25-29 Nov | Labelling of new cells, reviewer-2 agreement |
| 30 Nov-4 Dec | H1/H2 then H3/H4 analysis, figures, robustness |
| 5-10 Dec | Article/thesis update, QC, reproducibility package |

## 10. Decisions for the supervisor

1. Re-run the two Dictionary tasks (60 runs) vs mark the old 300 as pilot? (Recommended: re-run 60, retain 240.)
2. Add the temperature 0.7 baseline arm (180 runs) for H2? (Recommended: yes; otherwise H2 stays descriptive.)
3. Who is the second reviewer?

## 11. Implementation status (10 Nov 2026)

| Artifact | Purpose |
|---|---|
| `build_suite_30.py` -> `trajectory_30_suite.json` | 10 pilot tasks (unchanged) + 20 new tasks; each has stratum, origin, rewrite type, `depends_on`, `expected_error`, any-of answer markers |
| `verify_suite.py` | Offline gold replay through the real tools + validator mutation tests (dropped tool, wrong argument, inverted dependency, missing marker); must print `ALL CHECKS PASSED` before any run |
| `apis/dictionary.py`, `apis/translate.py` | Deterministic offline fixtures |
| `trajectory_experiment.py` | Validator: any-of answer markers, wider error-acknowledgement wording ("not found", "does not exist"); logs `wall_clock_seconds`, seed, Ollama version, model digest. Pilot re-validation: 0/300 verdict drift |

Oracle defects found and repaired by the replay (the gold dialogues are not infallible):
1. `CancelTimedSwitch-level-1-1`: gold passes `device_id=10000025`, but the tool takes the device `name`; key repaired to `name="range hood"` (the device scheduled at 2023-03-19 09:30:00 in the TimeSwitch DB).
2. All `RecordHealthData` gold calls store `health_data` as a string; the tool needs a list. The key accepts the list's string form (single or double quotes); replay converts it to a real list.
3. `AppointmentRegistration` returns a random ID, so IDs are never used as answer markers or arguments of later calls.
4. `GetToday` returns the real date (gold has 2023-03-31); marker is the year `2026`.
5. Every new prompt ends with the same sentence ("Do not ask me any follow-up questions.") so that rewrites change wording, not requirements.
Rewrite types (one per task): synonym 5, paraphrase 6, reordering 7, active-passive 5, politeness 4, date-format 2, clarification 1. Reordering is not used on the dependent Appointment -> Query task.

Harness defects found by the smoke run (40 TRSC runs of the 20 new tasks, 1 repeat; `run_logs/smoke/`, not part of the data set):
6. List-typed arguments (`RecordHealthData.health_data`, meeting `attendees`) reached the tools as text and `RecordHealthData` rejected every call ("invalid format"), so 4 tasks were unachievable. Fixed once in `ToolManager.api_call` (parse list text with `ast.literal_eval`); `verify_suite.py` now replays the raw string path.
7. The answer check failed correct replies written as "$1,683.29" against marker `1683.29`. Fixed in `output_looks_successful` (thousands separators removed before matching); 0/300 pilot verdicts change.
8. Five runs ended in a 300 s Ollama read timeout. Rule for the final study: a run with a timeout is mechanism H (harness), is re-run once, and both attempts are kept in the log.
Agent-side failures seen in the smoke run (kept as genuine, not defects): wrong tool chosen after ToolSearcher (TimedSwitch instead of CancelTimedSwitch, ModifyAgenda instead of AddAgenda), TRSC giving up when search returns an unrelated tool, and the rewrite "look up the reservation" not retrieving QueryMeeting.
Re-check after fixes 6-7 (12 TRSC runs, `run_logs/smoke/fix_check_trsc_r1`): the four RecordHealthData/bank tasks now reach both_pass in 5 of 8 non-timeout runs. Remaining TRSC failures are retrieval: for `QueryRegistration` the model's search words ("check appointment", "get appointment by patient") never retrieve the tool, so 3 tasks (`s3_query_then_register`, `s4_cancel_record_query`, `s4_record_appointment_query`) are likely to fail under TRSC regardless of rewrite. This is genuine R2 behaviour of API-Bank's search protocol, kept in the data, but it is a floor-effect risk for H3 and is listed as decision 4 below.

4. Keep the three QueryRegistration tasks as they are (retrieval difficulty is part of TRSC) or add a note/sensitivity analysis excluding them? (Recommended: keep, and report H3 with and without them.)
