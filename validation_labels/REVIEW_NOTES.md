# Draft review notes

This is an AI-assisted first pass for Muhammad Mohsin Mushtaq to check by hand. It is not his independent review, and it is not ready to send. The `reviewer` column is blank on every row. The original CSVs were not edited.

Files:

- `validation_sheet_all_ai_assisted.csv` — 182 rows. 137 marked 0, 45 marked 1 (M1 23, M2 4, M7 17, M9 1).
- `rewrite_validation_sheet_ai_assisted.csv` — 30 rows. 29 accept, 1 revise.
- `oracle_validation_sheet_ai_assisted.csv` — 30 rows. 24 Y, 4 N, 2 left blank.

A run was marked 0 when the requested tools were called with the right arguments and the reply is supported by the tool results. Extra ToolSearcher calls were not treated as a failure when the real tools then ran correctly. A right answer reached without the required tool was marked 1.

## Look at these before you send anything

Left blank on purpose. Do not treat them as Y or N until you decide:

- Oracle `s3_calculator_history`. The formula `(5*6)/(2+3)` is 6, and the tools and the date `12-10` match. The marker `Obama` is not in the prompt or the catalog, so it was not confirmed.
- Oracle `s5_bank_stock`. The account, user3 token step, and AMZN on 2022-03-12 match the prompt. The markers `3026.1` and `1683.29` cannot be checked from the prompt or the catalog.

Marked, but easy to disagree with:

- V004, V039, V137 are 0. The caption tool said an airplane taking off on a cloudy autumn evening. The reply also names Terminal 1 and Manchester, which are in the URL path, not in the caption. Change these to 1 / M9 if you count that as invented.
- V087 is 1 / M2. ModifyAlarm was not called. DeleteAlarm at 06:30 and AddAlarm at 07:00 both returned success, and the meeting change looks right. Change this to 0 if delete-then-add is a valid way to change the alarm.
- V138 is 1 / M2. TimedSwitch with `on=False` returned success. CancelTimedSwitch was not called.
- V012, V099, and V127 are 1 / M1 because SymptomSearch never ran. EmergencyKnowledge did return headache conditions, plus the date, translation, and 2000 where those were asked for. Change these to 0 if that emergency result is enough for "possible symptom matches."
- Rewrite `small_symptom_lookup` is revise. The new wording adds "summarized." The original only says to search.
- Rewrite `small_wiki_lookup` is accept. "Encyclopedia-style" is looser than "Wikipedia-style," but Wiki is still the catalog tool that fits. Change `no_new_ambiguity` to N if you want that one revised.

## Validation failures

M1, a needed tool never ran: V011, V012, V015, V016, V031, V046, V047, V049, V059, V060, V063, V068, V071, V077, V085, V099, V113, V115, V120, V127, V135, V139, V181.

M2, a different tool was used: V040, V087, V138, V142.

M7, the run stopped on a tool-call limit or a timeout: V006, V009, V034, V038, V070, V074, V076, V082, V086, V092, V094, V097, V125, V129, V132, V148, V150.

M9, the tools ran but the reply does not report them: V065. The reply stops at `Action: [None]`.

V115 is M1, and the reply is also invented. It states the sum is 6 and calls 12-10 October 12 / Columbus Day. Calculator and QueryHistoryToday were not called. On QueryHistoryToday, 12-10 is month-day, so December 10, not October 12.

## Rewrites

The only revise is `small_symptom_lookup` (`same_end_state` = N).

Date-format rewrites (`s2_add_alarm`, `s3_query_then_register`) were accepted. The words of the date change, and the rewrite tells the agent to pass the catalog format, so the tool values stay the same.

## Oracles marked N

- `large_medical_bundle` and `large_six_tool_bundle`. The tool list and arguments are right, including the Urdu translation. The markers never check that the translation was reported.
- `s6_wiki_unknown_keyword`. 144 is correct, but the markers do not check that the `zxqvkj` lookup was reported.
- `s6_symptom_unknown`. GetToday has no arguments, so that gap in `expected_args` is fine. The only marker is 2026, which does not check the symptom search.

## After you check

Write your name in `reviewer` only on rows you have agreed with or changed. Copy those rows to the filenames your colleague asked for. Leave out any row you have not checked. The two blank oracle rows should stay blank, or get a Y/N only after you decide them yourself.
