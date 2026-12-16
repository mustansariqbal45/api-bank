"""Build trajectory_30_suite.json = 10 pilot tasks (unchanged oracle) + 20 new tasks.

New-task oracle (expected tools/args) comes from the API-Bank gold dialogues listed in new_tasks_oracle_draft.json
(seeded selection, select_tasks.py); only prompts, markers, dependencies and accepted argument spellings are written here.
All new prompts end with the same constant instruction so that rewrites change wording, not requirements.
Run: python build_suite_30.py && python verify_suite.py
"""
import json
from pathlib import Path

HERE = Path(__file__).parent
NOFOLLOW = " Do not ask me any follow-up questions."
HD = ["[{'name': 'blood_pressure', 'value': '120/80'}, {'name': 'heart_rate', 'value': '80'}]",
      '[{"name": "blood_pressure", "value": "120/80"}, {"name": "heart_rate", "value": "80"}]']
IMG = "http://l7.alamy.com/zooms/278b12a987734ec285da7155397e0d0a/an-airplane-takes-off-from-terminal-1-at-manchester-international-h4b040.jpg"


def att(*names):
    py = "[" + ", ".join(repr(n) for n in names) + "]"
    js = "[" + ", ".join(json.dumps(n) for n in names) + "]"
    return [py, js, ", ".join(names)]


# gold: stem of the gold dialogue in new_tasks_oracle_draft.json (None for the designed error tasks)
# alt: accepted spellings overriding gold args; dep: true data dependencies; rw: (rewrite_type, rewrite text)
NEW = [
 dict(id="s1_cancel_timed_switch", gold="CancelTimedSwitch-level-1-1", markers=["range hood"],
      # Gold dialogue passes device_id=10000025, but the tool takes the device *name* -> oracle repaired from the TimeSwitch DB.
      alt={"CancelTimedSwitch": {"name": "range hood", "time": "2023-03-19 09:30:00"}}, replace=True,
      orig='Cancel the timed switch on my smart device "range hood" that is scheduled for 2023-03-19 09:30:00.',
      rw=("synonym_substitution", 'Remove the scheduled switch timer on my smart device "range hood" set for 2023-03-19 09:30:00.')),
 dict(id="s1_image_caption", gold="ImageCaption-level-1-1", markers=["airplane"],
      orig=f"Describe the image at this URL: {IMG}",
      rw=("phrase_paraphrase", f"I would like a short description of what the picture at {IMG} shows.")),
 dict(id="s1_open_bank_account", gold="OpenBankAccount-level-1-1", markers=["john smith"],
      orig='Open a bank account with account "john@example.com", password "abc123" and name "John Smith".',
      rw=("input_reordering", 'Using the name "John Smith", the password "abc123" and the account "john@example.com", open a bank account.')),
 dict(id="s2_add_agenda", gold="AddAgenda-AddMeeting-GetUserToken-level-2-2", markers=["Meeting with John"],
      dep=[["GetUserToken", "AddAgenda"]],
      orig='My username is JohnDoe and my password is pass123. Add a schedule item "Meeting with John" at 2023-10-26 09:00:00 at the location "coffee shop on Main Street".',
      rw=("active_passive", 'My username is JohnDoe and my password is pass123. A schedule item "Meeting with John" should be added for 2023-10-26 09:00:00 at the location "coffee shop on Main Street".')),
 dict(id="s2_add_meeting", gold="AddAgenda-AddMeeting-GetUserToken-level-2-3", markers=["new project launch"],
      dep=[["GetUserToken", "AddMeeting"]], alt={"AddMeeting": {"attendees": att("John", "Jane")}},
      orig='My username is JohnDoe and my password is pass123. Reserve a meeting with the topic "new project launch" from 2023-11-12 15:00:00 to 2023-11-12 16:00:00 in the "conference room" with attendees John and Jane.',
      rw=("politeness_variation", 'My username is JohnDoe and my password is pass123. Could you please reserve a meeting with the topic "new project launch" from 2023-11-12 15:00:00 to 2023-11-12 16:00:00 in the "conference room" with attendees John and Jane?')),
 dict(id="s2_add_alarm", gold="AddAlarm-GetReminder-ModifyAgenda-GetUserToken-level-2-1",
      markers=["alarm", ["2023-03-25", "March 25", "25 March", "Mar 25"]], dep=[["GetUserToken", "AddAlarm"]],
      orig='My username is admin and my password is adminpass. Set an alarm for 2023-03-25 08:30:00.',
      rw=("datetime_format_variation", 'My username is admin and my password is adminpass. Set an alarm for March 25, 2023 at 8:30 AM (use the format YYYY-MM-DD HH:MM:SS for the tool).')),
 dict(id="s2_add_reminder", gold="AddReminder-level-1-1", markers=["Call mom"], dep=[["GetUserToken", "AddReminder"]],
      orig='My username is user1 and my password is user1pass. Add a reminder "Call mom" for 2022-05-10 10:00:00.',
      rw=("synonym_substitution", 'My username is user1 and my password is user1pass. Create a reminder "Call mom" scheduled for 2022-05-10 10:00:00.')),
 dict(id="s2_query_meeting", gold="GetMeeting-level-1-1", markers=["Sales Meeting"], dep=[["GetUserToken", "QueryMeeting"]],
      alt={"QueryMeeting": {"attendees": att("John Smith", "Jane Doe")}},
      orig='My username is JohnDoe and my password is pass123. Check the meeting "Sales Meeting" from 2023-03-20 14:00:00 to 2023-03-20 16:00:00 in "Conference Room A" with attendees John Smith and Jane Doe.',
      rw=("phrase_paraphrase", 'I am JohnDoe and my password is pass123. Look up the reservation for "Sales Meeting", 2023-03-20 14:00:00 until 2023-03-20 16:00:00, held in "Conference Room A", attended by John Smith and Jane Doe.')),
 dict(id="s2_modify_agenda", gold="ModifyAgenda-level-1-1", markers=["Pick up dry cleaning"], dep=[["GetUserToken", "ModifyAgenda"]],
      orig='My username is newuser and my password is newpass. Change my schedule item "Pick up dry cleaning" to the time 2023-03-22 14:00:00 and the location "Laundry".',
      rw=("input_reordering", 'My username is newuser and my password is newpass. Set the location to "Laundry" and the time to 2023-03-22 14:00:00 for my schedule item "Pick up dry cleaning".')),
 dict(id="s3_calculator_history", gold="Calculator-QueryHistoryToday-level-2-1", markers=["6", "Obama"],
      orig="Calculate `(5*6)/(2+3)` and show me the historical events for the date 12-10.",
      rw=("active_passive", "`(5*6)/(2+3)` should be calculated and the historical events for the date 12-10 should be shown.")),
 dict(id="s3_cancel_record_health", gold="CancelRegistration-RecordHealthData-level-2-1", markers=["56789012"],
      alt={"RecordHealthData": {"health_data": HD}},
      orig="Cancel my appointment with ID 56789012. Then record health data for user ID 12345 at 2023-04-09 12:00:00: blood pressure 120/80 and heart rate 80.",
      rw=("politeness_variation", "Could you please cancel my appointment with ID 56789012 and then record health data for user ID 12345 at 2023-04-09 12:00:00: blood pressure 120/80 and heart rate 80?")),
 dict(id="s3_query_then_register", gold="QueryRegistration-AppointmentRegistration-level-2-1", markers=["Dr. Smith"],
      orig="Check whether John Doe has an appointment on 2023-04-12, and also register an appointment for John Doe with Dr. Smith on 2023-04-15.",
      rw=("datetime_format_variation", "Check whether John Doe has an appointment on April 12, 2023, and also register an appointment for John Doe with Dr. Smith on April 15, 2023 (use YYYY-MM-DD for the tool).")),
 dict(id="s4_cancel_record_query", gold="CancelRegistration-RecordHealthData-QueryRegistration-level-2-1", markers=["78901234", "Jane Smith"],
      alt={"RecordHealthData": {"health_data": HD}},
      orig="Cancel my appointment with ID 78901234. Record health data for user ID 12345 at 2023-08-06 09:00:00: blood pressure 120/80 and heart rate 80. Also check whether Jane Smith has an appointment on 2023-05-20.",
      rw=("synonym_substitution", "Drop my appointment with ID 78901234. Log health data for user ID 12345 at 2023-08-06 09:00:00: blood pressure 120/80 and heart rate 80. Also verify whether Jane Smith has an appointment on 2023-05-20.")),
 dict(id="s4_modify_reminder_add_agenda", gold="ModifyReminder-AddAgenda-GetUserToken-level-2-1", markers=["Pay bills"],
      dep=[["GetUserToken", "ModifyReminder"], ["GetUserToken", "AddAgenda"]],
      orig='My username is admin and my password is adminpass. Change my reminder to the content "Pay bills" at 2023-03-20 12:00:00, then add a schedule item "Pay bills" at 2023-03-20 12:00:00 at the location "my house".',
      rw=("phrase_paraphrase", 'I am admin with password adminpass. Update my reminder so it reads "Pay bills" for 2023-03-20 12:00:00, and put the same item "Pay bills" on my schedule for 2023-03-20 12:00:00 at "my house".')),
 dict(id="s4_record_appointment_emergency", gold="RecordHealthData-AppointmentRegistration-EmergencyKnowledge-level-2-1", markers=["fever"],
      alt={"RecordHealthData": {"health_data": HD}},
      orig="Record health data for user ID 12345 at 2023-08-15 12:30:00: blood pressure 120/80 and heart rate 80. Register an appointment for John with Dr. Smith on 2023-09-01. I have a fever, so also give me emergency guidance for it.",
      rw=("input_reordering", "I have a fever, so give me emergency guidance for it. Register an appointment for John with Dr. Smith on 2023-09-01. Also record health data for user ID 12345 at 2023-08-15 12:30:00: blood pressure 120/80 and heart rate 80.")),
 dict(id="s4_record_appointment_query", gold="RecordHealthData-AppointmentRegistration-QueryRegistration-level-2-2", markers=["Dr. Lee", "Mary"],
      dep=[["AppointmentRegistration", "QueryRegistration"]], alt={"RecordHealthData": {"health_data": HD}},
      orig="Record health data for user ID 12345 at 2023-11-12 10:30:00: blood pressure 120/80 and heart rate 80. Register an appointment for Mary with Dr. Lee on 2023-11-15, and then check Mary's appointment on 2023-11-15.",
      rw=("active_passive", "Health data should be recorded for user ID 12345 at 2023-11-12 10:30:00: blood pressure 120/80 and heart rate 80. An appointment for Mary with Dr. Lee should be registered for 2023-11-15, and then Mary's appointment on 2023-11-15 should be checked.")),
 dict(id="s5_today_meeting_alarm", gold="GetToday-ModifyMeeting-ModifyAlarm-GetUserToken-level-2-2", markers=["2026", "Team Building Activity"],
      dep=[["GetUserToken", "ModifyMeeting"], ["GetUserToken", "ModifyAlarm"]], alt={"ModifyMeeting": {"attendees": att("Jackie Lee", "Mike Chen")}},
      orig='My username is JaneSmith and my password is password. Tell me today\'s date, change my meeting "Team Building Activity" to 2023-04-01 10:00:00 until 2023-04-01 12:00:00 at "Recreation Center" with attendees Jackie Lee and Mike Chen, and change my alarm from 2023-03-20 06:30:00 to 2023-03-20 07:00:00.',
      rw=("input_reordering", 'I am JaneSmith and my password is password. Change my alarm from 2023-03-20 06:30:00 to 2023-03-20 07:00:00, change my meeting "Team Building Activity" to 2023-04-01 10:00:00 until 2023-04-01 12:00:00 at "Recreation Center" with attendees Jackie Lee and Mike Chen, and tell me today\'s date.')),
 dict(id="s5_bank_stock", gold="OpenBankAccount-QueryBalance-QueryStock-GetUserToken-level-2-2", markers=["3026.1", "1683.29"],
      dep=[["GetUserToken", "QueryBalance"]],
      orig='Open a bank account with account "123456", password "password123" and name "John Smith". Then, with username user3 and password user3pass, tell me my account balance. Also give me the Amazon (AMZN) stock price on 2022-03-12.',
      rw=("politeness_variation", 'Could you please open a bank account with account "123456", password "password123" and name "John Smith"? Then, with username user3 and password user3pass, tell me my account balance, and give me the Amazon (AMZN) stock price on 2022-03-12.')),
 dict(id="s6_wiki_unknown_keyword", gold=None, markers=["144"], expected_error=True,
      tools=["Wiki", "Calculator"], args={"Wiki": {"keyword": "zxqvkj"}, "Calculator": {"formula": "12*12"}},
      orig="Look up `zxqvkj` in the Wikipedia-style source and calculate `12*12`.",
      rw=("input_reordering", "Calculate `12*12` and look up `zxqvkj` in the Wikipedia-style source.")),
 dict(id="s6_symptom_unknown", gold=None, markers=["2026"], expected_error=True,
      tools=["SymptomSearch", "GetToday"], args={"SymptomSearch": {"symptom": "zxqvkj"}},
      orig="Search possible conditions for the symptom `zxqvkj` and tell me today's date.",
      rw=("phrase_paraphrase", "Tell me today's date and look for conditions matching the symptom `zxqvkj`.")),
]


def complexity(n):
    return "small" if n == 1 else "medium" if n <= 3 else "large"


def main():
    draft = {t["task_id"]: t for t in json.load(open(HERE / "new_tasks_oracle_draft.json"))}
    old = json.load(open(HERE / "trajectory_100_suite.json"))
    out = []
    for t in old:
        rw = [k for k in t["prompts"] if k != "original"][0]
        out.append({**t, "stratum": f"pilot_{t['complexity']}", "origin": "pilot", "rewrite_type": rw,
                    "depends_on": t.get("depends_on", []), "expected_error": t.get("expected_error", False)})
    for s in NEW:
        if s["gold"]:
            g = draft[s["gold"].replace(".jsonl", "")]
            tools, args, stratum = g["expected_tools"], {k: dict(v) for k, v in g["expected_args"].items()}, g["stratum"]
            for tool, over in s.get("alt", {}).items():
                if s.get("replace"):
                    args[tool] = dict(over)
                else:
                    args[tool].update(over)
            src = g["source_sample"]
        else:
            tools, args, stratum, src = s["tools"], s["args"], "S6_designed_error_path", "designed"
        n = len(tools)
        out.append({
            "task_id": s["id"], "complexity": complexity(n), "stratum": stratum, "origin": "new",
            "source_sample": src, "expected_tools": tools, "expected_args": args,
            "final_markers": s["markers"], "requires_urdu": False,
            "max_steps": 6 if n == 1 else 8 if n == 2 else 10 if n == 3 else 14,
            "depends_on": s.get("dep", []), "expected_error": s.get("expected_error", False), "enforce_order": False,
            "rewrite_type": s["rw"][0],
            "prompts": {"original": s["orig"] + NOFOLLOW, s["rw"][0]: s["rw"][1] + NOFOLLOW},
        })
    (HERE / "trajectory_30_suite.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    import csv  # reviewer sheet: one row per task, 4-item rewrite validity check (SAP section 3)
    with open(HERE / "rewrite_validation_sheet.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["task_id", "rewrite_type", "expected_tools", "original_prompt", "rewrite_prompt",
                    "same_tools_needed(Y/N)", "same_argument_values(Y/N)", "same_end_state(Y/N)", "no_new_ambiguity(Y/N)",
                    "decision(accept/revise)", "reviewer", "notes"])
        for t in out:
            w.writerow([t["task_id"], t["rewrite_type"], ">".join(t["expected_tools"]), t["prompts"]["original"],
                        t["prompts"][t["rewrite_type"]], "", "", "", "", "", "", ""])
    print(len(out), "tasks written")


if __name__ == "__main__":
    main()
