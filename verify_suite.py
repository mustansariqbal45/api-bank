"""Pre-registration checks for trajectory_30_suite.json (run before any experiment; must print 'ALL CHECKS PASSED').

1. Structure: ids unique, original + one rewrite, every expected tool exists, strata/complexity counts.
2. Offline: network disabled, gold calls replayed through the real ToolManager; only designed error tools may throw.
3. Oracle: a perfect trajectory built from the replay must be both_pass; mutants (drop tool, wrong arg, wrong order,
   missing answer marker) must be caught. Failure here means the oracle key or validator is wrong, not the agent.
"""
import copy
import json
import socket
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from tool_manager import ToolManager  # noqa: E402
from trajectory_experiment import validate_run  # noqa: E402


def _no_network(*a, **k):
    raise RuntimeError("network access attempted during gold replay")


socket.socket.connect = _no_network


def first(v):
    return sorted(v, key=str)[0] if isinstance(v, (list, set, tuple)) else v


def replay(task):
    manager, calls, token = ToolManager(), [], None
    for tool in task["expected_tools"]:
        params = {k: first(v) for k, v in task["expected_args"].get(tool, {}).items()}
        if "token" in params and token:
            params["token"] = token
        result = manager.api_call(tool, **params)
        if tool == "GetUserToken" and result["output"]:
            token = result["output"]["token"]
        calls.append({"step": len(calls) + 1, "api_name": tool, "parameters": {k: first(v) for k, v in task["expected_args"].get(tool, {}).items()},
                      "result": result, "execution_error": None})
    return calls


def final_text(task):
    text = " ".join(first(m) for m in task["final_markers"])
    if task.get("expected_error"):
        text += " (one lookup returned an error)"
    return text + (" ہیلو" if task["requires_urdu"] else "")


def run_of(task, calls, text):
    return {"architecture": "direct", "api_calls": copy.deepcopy(calls), "final_output": text, "run_error": None}


def main():
    tasks = json.load(open(Path(__file__).parent / "trajectory_30_suite.json"))
    problems = []
    ids = [t["task_id"] for t in tasks]
    assert len(ids) == len(set(ids)) == 30, "need 30 unique tasks"
    for t in tasks:
        if len(t["prompts"]) != 2 or "original" not in t["prompts"] or t["rewrite_type"] not in t["prompts"]:
            problems.append(f"{t['task_id']}: needs original + exactly one rewrite")
        calls = replay(t)
        errs = {c["api_name"] for c in calls if c["result"]["exception"]}
        want = set(t["expected_args"]) & {"Wiki", "SymptomSearch"} if t["expected_error"] else set()
        if not t["expected_error"] and errs:
            problems.append(f"{t['task_id']}: gold replay raised {errs}")
        if t["expected_error"] and not errs:
            problems.append(f"{t['task_id']}: designed error path did not error")
        run = run_of(t, calls, final_text(t))
        validate_run(t, run)
        if run["validation"]["outcome"] != "both_pass":
            problems.append(f"{t['task_id']}: perfect trajectory scored {run['validation']['outcome']} {run['validation']['failures']}")
            continue
        # mutants
        for i, tool in enumerate(t["expected_tools"]):
            m = run_of(t, calls[:i] + calls[i + 1:], final_text(t)); validate_run(t, m)
            if m["validation"]["trajectory_passed"]:
                problems.append(f"{t['task_id']}: dropping {tool} not caught")
            if t["expected_args"].get(tool):
                bad = run_of(t, calls, final_text(t))
                key = next(iter(t["expected_args"][tool]))
                bad["api_calls"][i]["parameters"][key] = "WRONG"; validate_run(t, bad)
                if bad["validation"]["trajectory_passed"]:
                    problems.append(f"{t['task_id']}: wrong {tool}.{key} not caught")
        for before, after in t["depends_on"]:
            names = [c["api_name"] for c in calls]
            sw = copy.deepcopy(calls); a, b = names.index(before), names.index(after)
            sw[a], sw[b] = sw[b], sw[a]; m = run_of(t, sw, final_text(t)); validate_run(t, m)
            if m["validation"]["trajectory_passed"]:
                problems.append(f"{t['task_id']}: dependency inversion {before}->{after} not caught")
        m = run_of(t, calls, "done error" if t["expected_error"] else "done"); validate_run(t, m)
        if m["validation"]["outcome"] != "trajectory_ok_answer_fail":
            problems.append(f"{t['task_id']}: missing answer markers not caught")
        m = run_of(t, calls[:-1], final_text(t)); validate_run(t, m)  # hidden failure: answer fine, trajectory wrong
        if m["validation"]["outcome"] != "hidden_failure":
            problems.append(f"{t['task_id']}: hidden-failure case not produced")
    bank = next(t for t in tasks if t["task_id"] == "s5_bank_stock")
    m = run_of(bank, replay(bank), "Balance $1,683.29; AMZN $3,026.10"); validate_run(bank, m)
    if m["validation"]["outcome"] != "both_pass":
        problems.append("thousands-separator formatting wrongly fails the answer check")
    print("strata:", dict(Counter(t["stratum"] for t in tasks)))
    print("complexity:", dict(Counter(t["complexity"] for t in tasks)))
    print("rewrite types:", dict(Counter(t["rewrite_type"] for t in tasks)))
    print("expected calls:", sum(len(t["expected_tools"]) for t in tasks), "| executions per design @5 repeats:", 30 * 2 * 5)
    if problems:
        print("\n".join(problems)); sys.exit(1)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
