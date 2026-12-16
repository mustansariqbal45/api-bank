# Reviewer guide (about 2-3 hours)

You are helping check an automated tool for testing AI agents. An agent was given a user request and allowed to call tools (calculator, wiki search, reminders, and so on). The automated tool says some runs failed. Your job is to say, from the raw log alone, whether each run **really** failed.

Work alone. Do not discuss labels with the other reviewer until both of you have finished. Do not open any file named `*key*`.

## Part 1. Label the runs (`validation_sheet_all.csv`)

Copy the sheet and add your name to the file name, for example `validation_sheet_all_Ayesha.csv`. For every row fill:

| Column | What to enter |
|---|---|
| `G_genuine_failure(0/1)` | **1** if the agent did not do what the user asked, or did it in a way a careful person would call wrong. **0** if the request was fully and correctly handled. |
| `mechanism_code` | Only if G=1 (see codes below). |
| `reviewer`, `notes` | Your name; optional comment. |

Each row is one kind of run outcome. `n_runs_with_this_outcome` runs behaved identically, so one label covers all of them. Use only `prompt`, `tool_calls`, `tool_results`, `tool_errors` and `final_answer`, plus `tool_catalog.md` to see what each tool does.

Judge by these questions:
1. Did the agent call every tool the request needs, with the right values (numbers, names, dates)?
2. Did it avoid calling tools it should not have, and use sensible order when one result feeds the next?
3. Did it react properly when a tool returned an error?
4. Is the final answer supported by the tool results, not invented?

A correct final answer reached without a needed tool call (for example the agent did the sum in its head instead of calling the calculator when asked to use it) is a failure, G=1. If the request was impossible or a tool was broken, use code H.

Mechanism codes: M1 a needed tool was never called; M2 wrong tool; M3 wrong order; M4 redundant or repeated call; M5 wrong or missing argument values; M6 a tool error was ignored or hidden; M7 ran out of steps or time, or crashed; M8 searched for or used information the request did not ask for; M9 final answer not supported by the tool results; H broken tool or impossible request.

## Part 2. Check the 30 rewrites (`rewrite_validation_sheet.csv`)

Each row shows an original request and a reworded version. Mark Y or N:
- `same_tools_needed`: the same tools are needed for both.
- `same_argument_values`: the same values (numbers, names, dates, text) must be passed.
- `same_end_state`: the same final result or change is expected.
- `no_new_ambiguity`: the rewrite is no more unclear than the original.

Then `decision`: **accept** if all four are Y, otherwise **revise** and say why in `notes`.

## Part 3. Check the 30 answer keys (`oracle_validation_sheet.csv`)

For each task, read the request and the listed expected tools, arguments and answer markers. Enter Y in `oracle_complete_and_correct(Y/N)` if a correct run must match them and nothing important is missing or wrong, otherwise N and explain.

Return the three filled files. Keep the original order and do not edit other columns.
