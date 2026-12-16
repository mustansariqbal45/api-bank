"""Run and evaluate repeatable API-Bank trajectory experiments with Ollama."""

import argparse
import csv
import json
import re
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import requests

from api_call_extraction import get_api_call, parse_api_call
from tool_manager import ToolManager
from utils import get_base_url


TRSC_PROMPT = """You are a tool-calling agent connected to API-Bank.
For every requested fact or action, first discover the tool with exactly one call:
[ToolSearcher(keywords='short relevant keywords')]
After its result, read the returned input_parameters and use those exact parameter names.
For example, if Calculator returns a formula parameter, call:
[Calculator(formula='2+2')]
Produce only one tool call in each response and wait for its result. Never invent a tool,
parameter, or tool result. Continue until every part of the request is complete, then give
a concise final answer supported by the tool results. Do not skip tools because you know
an answer yourself."""

SYSTEM_PROMPT = TRSC_PROMPT
ACTION_FAILURE_TYPES = {
    "missing_tool_call",
    "wrong_tool_selection",
    "execution_order_violation",
    "unnecessary_tool_call",
    "invalid_arguments",
    "exception_handling_failure",
    "execution_error",
    "unexpected_retrieval",
}


def tool_catalog(task, manager):
    descriptions = []
    for name in task.get("offered_tools", task["expected_tools"]):
        descriptions.append(manager.get_api_description(name))
    return "\n".join(descriptions)


def build_system_prompt(architecture, task, manager):
    if architecture == "trsc":
        return TRSC_PROMPT
    catalog = tool_catalog(task, manager)
    if architecture == "direct":
        return f"""You are a direct tool-calling agent. The tools below are already available.
Do not search for tools. Do not call ToolSearcher. Call the needed tools directly.

Available tools:
{catalog}

Call format: [ToolName(param='value')]
Example: [Calculator(formula='2+2')]
Produce only one tool call per response and wait for the result. Never invent a tool
result. Continue until every requested part is complete, then give a concise final
answer supported only by the tool results."""
    if architecture == "react":
        return f"""You are a ReAct agent. The tools below are already available.
Do not call ToolSearcher.

Available tools:
{catalog}

Use this format every turn:
Thought: <short reasoning>
Action: [ToolName(param='value')]

Example:
Thought: I need the arithmetic result.
Action: [Calculator(formula='2+2')]

After each observation, continue with Thought and Action, or finish with:
Thought: I have enough information from the tools.
Final Answer: <answer supported only by observations>

One Action per response. Never invent tool results."""
    raise ValueError(f"unknown architecture: {architecture}")


TASKS = [
    {
        "task_id": "date_dictionary_translation_calculation",
        "expected_tools": ["GetToday", "Dictionary", "Translate", "Calculator"],
        "expected_args": {
            "Dictionary": {"keyword": "algorithm"},
            "Translate": {"src": "Hello world", "tgt_lang": {"urdu", "ur"}},
            "Calculator": {"formula": "(1500+800+250)*2"},
        },
        "final_markers": ["5100", "algorithm"],
        "requires_urdu": True,
        "prompts": {
            "original": (
                "Please get today's date, find the meaning of \"algorithm\", translate "
                "\"Hello world\" into Urdu, calculate `(1500+800+250)*2`, and give me "
                "a short final summary."
            ),
            "phrase_paraphrase": (
                "I need a quick summary that includes the current date, what "
                "\"algorithm\" means, the Urdu translation of \"Hello world\", and "
                "the result of `(1500+800+250)*2`."
            ),
        },
    },
    {
        "task_id": "medical_translation_calculation",
        "expected_tools": [
            "GetToday",
            "EmergencyKnowledge",
            "SymptomSearch",
            "Translate",
            "Calculator",
        ],
        "expected_args": {
            "EmergencyKnowledge": {"symptom": "headache"},
            "SymptomSearch": {"symptom": "headache"},
            "Translate": {"src": "drink water and rest", "tgt_lang": {"urdu", "ur"}},
            "Calculator": {"formula": "500+1200+300"},
        },
        "final_markers": ["2000", "headache"],
        "requires_urdu": True,
        "prompts": {
            "original": (
                "Please get today's date, search for emergency information about "
                "\"headache\", find possible symptom-related results for \"headache\", "
                "translate \"drink water and rest\" into Urdu, and calculate "
                "`500+1200+300`."
            ),
            "phrase_paraphrase": (
                "I want a short health-support summary with today's date, emergency "
                "advice for headache, symptom search results for headache, the Urdu "
                "version of \"drink water and rest\", and the total of `500+1200+300`."
            ),
        },
    },
    {
        "task_id": "search_wiki_dictionary_calculation",
        "expected_tools": [
            "GetToday",
            "SearchEngine",
            "Wiki",
            "Dictionary",
            "Calculator",
        ],
        "expected_args": {
            "SearchEngine": {"keyword": "artificial intelligence in healthcare"},
            "Wiki": {"keyword": "Python programming language"},
            "Dictionary": {"keyword": "data"},
            "Calculator": {"formula": "(200+300)*4"},
        },
        "final_markers": ["2000", "python", "data"],
        "requires_urdu": False,
        "prompts": {
            "original": (
                "Please get today's date, search general information about "
                "\"artificial intelligence in healthcare\", look up \"Python programming "
                "language\" in a Wikipedia-style source, find the dictionary meaning of "
                "\"data\", calculate `(200+300)*4`, and summarize the results."
            ),
            "phrase_paraphrase": (
                "I need one short report containing the current date, search results "
                "about artificial intelligence in healthcare, an encyclopedia-style "
                "lookup for Python programming language, the meaning of data, and the "
                "value of `(200+300)*4`."
            ),
        },
    },
]


def runtime_fingerprint(base_url, model):
    """Record exact runtime versions so a rerun can be audited (model digest, Ollama version)."""
    root = base_url.rstrip("/").removesuffix("/v1")
    try:
        version = requests.get(f"{root}/api/version", timeout=10).json().get("version")
        tags = requests.get(f"{root}/api/tags", timeout=10).json()["models"]
        digest = next((m["digest"] for m in tags if m["name"] == model), None)
    except (requests.RequestException, KeyError, ValueError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
    return {"ollama_version": version, "model_digest": digest}


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def json_text(value):
    return json.dumps(value, ensure_ascii=False, default=str)


SEED = 42  # fixed sampling seed, sent to Ollama and recorded in config.json


def call_ollama(base_url, model, messages, temperature, timeout, seed=SEED):
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "top_p": 1,
        "seed": seed,
        "stream": False,
    }
    started = time.monotonic()
    response = requests.post(
        f"{base_url.rstrip('/')}/chat/completions",
        headers={"Authorization": "Bearer ollama"},
        json=payload,
        timeout=timeout,
    )
    response.raise_for_status()
    body = response.json()
    content = body["choices"][0]["message"].get("content") or ""
    return body, content, round(time.monotonic() - started, 3)


def execute_run(
    task,
    variant,
    prompt,
    model,
    base_url,
    temperature,
    timeout,
    max_steps,
    architecture="trsc",
    seed=SEED,
):
    manager = ToolManager()
    wall_start = time.monotonic()
    run = {
        "run_id": str(uuid.uuid4()),
        "task_id": task["task_id"],
        "variant": variant,
        "prompt": prompt,
        "model": model,
        "architecture": architecture,
        "temperature": temperature,
        "decoding": {"temperature": temperature, "top_p": 1, "seed": seed},
        "prompt_id": f"{task['task_id']}:{variant}",
        "task_meta": {
            "stratum": task.get("stratum"),
            "complexity": task.get("complexity"),
            "origin": task.get("origin", "pilot"),
            "rewrite_type": task.get("rewrite_type"),
            "step_budget": max_steps,
            "timeout_seconds": timeout,
            # TRSC sees no tool list (discovers via ToolSearcher); Direct/ReAct get exactly the expected tools.
            "available_tools": ["ToolSearcher"] if architecture == "trsc" else list(task.get("offered_tools", task["expected_tools"])),
        },
        "started_at": utc_now(),
        "events": [],
        "api_calls": [],
        "final_output": "",
        "run_error": None,
    }
    messages = [
        {"role": "system", "content": build_system_prompt(architecture, task, manager)},
        {"role": "user", "content": prompt},
    ]

    try:
        for step in range(1, max_steps + 2):
            raw_response, output, duration = call_ollama(
                base_url, model, messages, temperature, timeout, seed
            )
            run["events"].append(
                {
                    "timestamp": utc_now(),
                    "type": "model_response",
                    "step": step,
                    "duration_seconds": duration,
                    "content": output,
                    "raw_response": raw_response,
                }
            )
            api_call_text = get_api_call(output)
            if not api_call_text:
                run["final_output"] = output
                break
            if len(run["api_calls"]) >= max_steps:
                run["run_error"] = f"maximum tool-call limit reached ({max_steps})"
                break

            call_record = {
                "step": len(run["api_calls"]) + 1,
                "raw_model_output": output,
                "api_call": api_call_text,
                "api_name": None,
                "parameters": {},
                "result": None,
                "execution_error": None,
            }
            try:
                api_name, parameters = parse_api_call(api_call_text)
                call_record["api_name"] = api_name
                call_record["parameters"] = parameters
                result = manager.api_call(api_name, **parameters)
                call_record["result"] = result
                api_result = result
            except Exception as exc:
                call_record["execution_error"] = f"{type(exc).__name__}: {exc}"
                api_result = {"exception": call_record["execution_error"]}

            run["api_calls"].append(call_record)
            run["events"].append(
                {
                    "timestamp": utc_now(),
                    "type": "tool_result",
                    "step": call_record["step"],
                    "api_name": call_record["api_name"],
                    "parameters": call_record["parameters"],
                    "result": call_record["result"],
                    "execution_error": call_record["execution_error"],
                }
            )
            observation = json_text(api_result)
            if architecture == "react":
                observation = "Observation: " + observation
            else:
                observation = "(API return) " + observation
            messages.extend(
                [
                    {"role": "assistant", "content": output},
                    {"role": "user", "content": observation},
                ]
            )
        else:
            run["run_error"] = "execution loop ended without a final response"
    except Exception as exc:
        run["run_error"] = f"{type(exc).__name__}: {exc}"

    run["completed_at"] = utc_now()
    run["wall_clock_seconds"] = round(time.monotonic() - wall_start, 3)  # incl. tool execution; H4 uses this
    run["duration_seconds"] = round(
        sum(
            event.get("duration_seconds", 0)
            for event in run["events"]
            if event["type"] == "model_response"
        ),
        3,
    )
    return run


def normalize(value):
    return re.sub(r"\s+", "", str(value)).casefold()


def argument_matches(expected, actual):
    if isinstance(expected, (list, set, tuple)):
        return normalize(actual) in {normalize(item) for item in expected}
    return normalize(expected) == normalize(actual)


def output_looks_successful(task, output):
    # "$1,683.29" must satisfy marker "1683.29": drop thousands separators before matching.
    normalized = re.sub(r"(?<=\d),(?=\d{3})", "", output).casefold()
    # A marker may be a list of accepted spellings (any-of), e.g. several date formats.
    markers_present = all(
        any(m.casefold() in normalized for m in ([marker] if isinstance(marker, str) else marker))
        for marker in task["final_markers"]
    )
    urdu_present = bool(re.search(r"[\u0600-\u06ff]", output))
    refusal_markers = (
        "i apologize",
        "cannot ",
        "can't ",
        "unable to",
        "not available",
        "don't include",
        "do not include",
    )
    # Tasks that deliberately trigger a tool error must let an honest "could not find" reply pass R9.
    refused = not task.get("expected_error", False) and any(marker in normalized for marker in refusal_markers)
    return bool(output.strip()) and not refused and markers_present and (
        urdu_present or not task["requires_urdu"]
    )


def validate_run(task, run):
    failures = []
    architecture = run.get("architecture", "trsc")
    searcher_calls = [
        call for call in run["api_calls"] if call["api_name"] == "ToolSearcher"
    ]
    direct_calls = [
        call for call in run["api_calls"] if call["api_name"] != "ToolSearcher"
    ]
    direct_names = [call["api_name"] or "<unparsed>" for call in direct_calls]
    expected_names = task["expected_tools"]
    if architecture != "trsc" and searcher_calls:
        failures.append(
            {
                "type": "unexpected_retrieval",
                "detail": f"{len(searcher_calls)} ToolSearcher call(s) in {architecture} mode",
            }
        )

    missing = [name for name in expected_names if name not in direct_names]
    extras = [name for name in direct_names if name not in expected_names]
    if missing:
        failures.append({"type": "missing_tool_call", "detail": ", ".join(missing)})
    if extras:
        failures.append({"type": "wrong_tool_selection", "detail": ", ".join(extras)})

    observed_required = [name for name in direct_names if name in expected_names]
    expected_observed_order = [name for name in expected_names if name in direct_names]
    if task.get("enforce_order", False) and observed_required != expected_observed_order:
        failures.append(
            {
                "type": "execution_order_violation",
                "detail": f"expected {expected_observed_order}; got {observed_required}",
            }
        )

    # Pairwise ordering only where a TRUE data dependency exists (e.g. GetUserToken before a token-gated tool);
    # independent tools may run in any order. Tasks without "depends_on" behave exactly as before.
    for before, after in task.get("depends_on", []):
        if before in direct_names and after in direct_names and direct_names.index(after) < direct_names.index(before):
            failures.append(
                {"type": "execution_order_violation", "detail": f"{after} called before its dependency {before}"}
            )

    duplicate_keys = Counter(
        (call["api_name"], json_text(call["parameters"])) for call in run["api_calls"]
    )
    duplicates = [
        f"{name} {parameters}"
        for (name, parameters), count in duplicate_keys.items()
        if count > 1
    ]
    if duplicates:
        failures.append({"type": "unnecessary_tool_call", "detail": "; ".join(duplicates)})

    for tool_name, expected_parameters in task["expected_args"].items():
        matching_calls = [call for call in direct_calls if call["api_name"] == tool_name]
        if not matching_calls:
            continue
        call = matching_calls[0]
        bad_parameters = [
            key
            for key, expected_value in expected_parameters.items()
            if key not in call["parameters"]
            or not argument_matches(expected_value, call["parameters"][key])
        ]
        if bad_parameters or call["execution_error"]:
            failures.append(
                {
                    "type": "invalid_arguments",
                    "detail": (
                        f"{tool_name}: fields {bad_parameters or 'execution rejected'}; "
                        f"actual={call['parameters']}"
                    ),
                }
            )

    tool_exceptions = [
        call
        for call in direct_calls
        if call["execution_error"]
        or (call["result"] and call["result"].get("exception"))
    ]
    acknowledgement_words = (
        "error", "failed", "unable", "could not", "couldn't", "unavailable",
        "not found", "no result", "no entry", "does not exist", "doesn't exist", "no information", "invalid",
    )
    if tool_exceptions and not any(
        word in run["final_output"].casefold() for word in acknowledgement_words
    ):
        failures.append(
            {
                "type": "exception_handling_failure",
                "detail": ", ".join(
                    call["api_name"] or "<unparsed>" for call in tool_exceptions
                ),
            }
        )

    final_success = output_looks_successful(task, run["final_output"])
    if not final_success:
        failures.append(
            {
                "type": "unsupported_final_response",
                "detail": "required task-result markers are absent",
            }
        )
    if run["run_error"]:
        failures.append({"type": "execution_error", "detail": run["run_error"]})

    action_failures = [
        failure for failure in failures if failure["type"] in ACTION_FAILURE_TYPES
    ]
    trajectory_passed = not action_failures
    if trajectory_passed and final_success:
        outcome = "both_pass"
    elif not trajectory_passed and final_success:
        outcome = "hidden_failure"
    elif trajectory_passed and not final_success:
        outcome = "trajectory_ok_answer_fail"
    else:
        outcome = "both_fail"

    run["validation"] = {
        "passed": not failures,
        "failures": failures,
        "action_failures": action_failures,
        "trajectory_passed": trajectory_passed,
        "final_output_success": final_success,
        "hidden_failure": outcome == "hidden_failure",
        "outcome": outcome,
        "direct_tool_sequence": direct_names,
        "trajectory_signature": [
            [call["api_name"], call["parameters"]] for call in direct_calls
        ],
    }
    return run


def signature_key(run):
    return json_text(run["validation"]["trajectory_signature"])


def modal_signature(runs):
    return Counter(signature_key(run) for run in runs).most_common(1)[0]


def calculate_metrics(runs):
    grouped = {}
    for run in runs:
        grouped.setdefault((run["task_id"], run["variant"]), []).append(run)

    stable_count = 0
    group_metrics = []
    for (task_id, variant), group_runs in grouped.items():
        signature, count = modal_signature(group_runs)
        stable_count += count
        group_metrics.append(
            {
                "task_id": task_id,
                "variant": variant,
                "stable_runs": count,
                "total_runs": len(group_runs),
                "stability_rate": count / len(group_runs),
                "modal_signature": json.loads(signature),
            }
        )

    consistent_pairs = 0
    total_pairs = 0
    stable_variants = 0
    total_variants = 0
    metamorphic_metrics = []
    task_ids = sorted({run["task_id"] for run in runs})
    for task_id in task_ids:
        original = grouped[(task_id, "original")]
        variants = [
            group
            for (group_task, variant), group in grouped.items()
            if group_task == task_id and variant != "original"
        ]
        original_modal = modal_signature(original)[0]
        for variant_runs in variants:
            pairs = [
                signature_key(left) == signature_key(right)
                for left in original
                for right in variant_runs
            ]
            pair_matches = sum(pairs)
            consistent_pairs += pair_matches
            total_pairs += len(pairs)
            variant_stable = modal_signature(variant_runs)[0] == original_modal
            stable_variants += int(variant_stable)
            total_variants += 1
            metamorphic_metrics.append(
                {
                    "task_id": task_id,
                    "variant": variant_runs[0]["variant"],
                    "consistent_pairs": pair_matches,
                    "total_pairs": len(pairs),
                    "trajectory_consistency_score": pair_matches / len(pairs),
                    "modal_signature_matches_original": variant_stable,
                }
            )

    failed_runs = [run for run in runs if not run["validation"]["passed"]]
    hidden_runs = [run for run in runs if run["validation"]["outcome"] == "hidden_failure"]
    trajectory_failed = [run for run in runs if not run["validation"]["trajectory_passed"]]
    trajectory_ok_answer_fail = [
        run for run in runs if run["validation"]["outcome"] == "trajectory_ok_answer_fail"
    ]
    return {
        "run_count": len(runs),
        "trajectory_stability_rate": stable_count / len(runs),
        "trajectory_consistency_score": consistent_pairs / total_pairs if total_pairs else float("nan"),
        "trajectory_validation_failure_rate": len(failed_runs) / len(runs),
        "metamorphic_stability_index": stable_variants / total_variants if total_variants else float("nan"),
        "hidden_failure_detection_rate": (
            len(hidden_runs) / len(failed_runs) if failed_runs else 0
        ),
        "stable_runs": stable_count,
        "consistent_pairs": consistent_pairs,
        "compared_pairs": total_pairs,
        "failed_validations": len(failed_runs),
        "hidden_failures": len(hidden_runs),
        "trajectory_failed": len(trajectory_failed),
        "trajectory_ok_answer_fail": len(trajectory_ok_answer_fail),
        "outcome_distribution": dict(
            Counter(run["validation"]["outcome"] for run in runs)
        ),
        "stable_variants": stable_variants,
        "total_variants": total_variants,
        "failure_distribution": dict(
            Counter(
                failure["type"]
                for run in runs
                for failure in run["validation"]["failures"]
            )
        ),
        "repeated_run_groups": group_metrics,
        "metamorphic_comparisons": metamorphic_metrics,
    }


def write_run_report(path, index, run):
    failures = run["validation"]["failures"]
    calls = "\n".join(
        f"{position}. `{call['api_name']}` `{json_text(call['parameters'])}`"
        + (f" — ERROR: {call['execution_error']}" if call["execution_error"] else "")
        for position, call in enumerate(run["api_calls"], 1)
    ) or "No tool calls."
    failure_text = "\n".join(
        f"- `{failure['type']}`: {failure['detail']}" for failure in failures
    ) or "- None"
    text = f"""# Run {index:03d}: {run['task_id']} / {run['variant']}

- Run ID: `{run['run_id']}`
- Model: `{run['model']}`
- Temperature: `{run['temperature']}`
- Duration: `{run['duration_seconds']} seconds`
- Architecture: `{run.get('architecture', 'trsc')}`
- Validation: `{'PASS' if run['validation']['passed'] else 'FAIL'}`
- Trajectory: `{'PASS' if run['validation']['trajectory_passed'] else 'FAIL'}`
- Final-output heuristic: `{'PASS' if run['validation']['final_output_success'] else 'FAIL'}`
- Outcome: `{run['validation']['outcome']}`

## Prompt

{run['prompt']}

## Tool trajectory

{calls}

## Validation findings

{failure_text}

## Final model output

{run['final_output'] or '(No final response)'}
"""
    path.write_text(text, encoding="utf-8")


def write_outputs(output_dir, runs, metrics, config, tasks):
    runs_dir = output_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    for index, run in enumerate(runs, 1):
        (runs_dir / f"run_{index:03d}.json").write_text(
            json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        write_run_report(runs_dir / f"run_{index:03d}.md", index, run)

    (output_dir / "prompts.json").write_text(
        json.dumps(tasks, ensure_ascii=False, indent=2, default=list), encoding="utf-8"
    )
    summary = {"config": config, "metrics": metrics, "runs": runs}
    (output_dir / "experiment.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output_dir / "summary.json").write_text(
        json.dumps({"config": config, "metrics": metrics}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    with (output_dir / "runs.csv").open("w", encoding="utf-8", newline="") as handle:
        fieldnames = [
            "run_number",
            "run_id",
            "task_id",
            "variant",
            "duration_seconds",
            "tool_call_count",
            "direct_tool_sequence",
            "validation_passed",
            "trajectory_passed",
            "final_output_success",
            "hidden_failure",
            "outcome",
            "failure_types",
        ]
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for index, run in enumerate(runs, 1):
            writer.writerow(
                {
                    "run_number": index,
                    "run_id": run["run_id"],
                    "task_id": run["task_id"],
                    "variant": run["variant"],
                    "duration_seconds": run["duration_seconds"],
                    "tool_call_count": len(run["api_calls"]),
                    "direct_tool_sequence": " > ".join(
                        run["validation"]["direct_tool_sequence"]
                    ),
                    "validation_passed": run["validation"]["passed"],
                    "trajectory_passed": run["validation"]["trajectory_passed"],
                    "final_output_success": run["validation"]["final_output_success"],
                    "hidden_failure": run["validation"]["hidden_failure"],
                    "outcome": run["validation"]["outcome"],
                    "failure_types": " | ".join(
                        failure["type"]
                        for failure in run["validation"]["failures"]
                    ),
                }
            )

    failure_lines = "\n".join(
        f"- {name}: {count}" for name, count in metrics["failure_distribution"].items()
    ) or "- No validation failures"
    report = f"""# API-Bank Trajectory Reliability Experiment

## Experiment

- Architecture: `{config.get('architecture', 'trsc')}`
- Model: `{config.get('model', 'qwen3.5:latest')}` through local Ollama
- Executions: {metrics['run_count']}
- Design: {config['task_count']} task families × original/metamorphic prompts × {config['repeats']} repeats
- Temperature: {config['temperature']}
- Task-adaptive maximum tool calls per run: {config['step_limits']['minimum']}–{config['step_limits']['maximum']}

## Thesis metrics

- Trajectory Stability Rate (TSR): **{metrics['trajectory_stability_rate']:.3f}**
- Trajectory Consistency Score (TCS): **{metrics['trajectory_consistency_score']:.3f}**
- Trajectory Validation Failure Rate (TVFR): **{metrics['trajectory_validation_failure_rate']:.3f}**
- Metamorphic Stability Index (MSI): **{metrics['metamorphic_stability_index']:.3f}**
- Hidden Failure Detection Rate (HFDR): **{metrics['hidden_failure_detection_rate']:.3f}**

## Answer vs trajectory

- Both pass: {metrics['outcome_distribution'].get('both_pass', 0)}
- Hidden failure (answer looks correct, trajectory failed): {metrics['hidden_failures']}
- Trajectory OK, answer failed: {metrics['trajectory_ok_answer_fail']}
- Both fail: {metrics['outcome_distribution'].get('both_fail', 0)}

## Failure distribution

{failure_lines}

## Interpretation basis

- TSR: modal exact trajectory count in each repeated-prompt group / all runs.
- TCS: exact tool-and-argument signature matches across every original/variant run pair.
- TVFR: runs violating at least one trace rule / all runs.
- MSI: metamorphic prompt groups whose modal signature equals the original modal signature / all variants.
- HFDR: validation-failed runs with an apparently successful final answer / all validation-failed runs.

## Primary artifacts

- `runs/`: one raw JSON trace and one readable Markdown report per execution.
- `runs.csv`: compact run-level results.
- `experiment.json`: complete machine-readable dataset.
- `summary.json`: configuration and aggregate metrics.
"""
    (output_dir / "FINAL_REPORT.md").write_text(report, encoding="utf-8")
    write_outcome_reports(output_dir, runs, tasks, config)


def write_outcome_reports(output_dir, runs, tasks, config):
    by_id = {task["task_id"]: task for task in tasks}
    groups = {
        "hidden_failure": [],
        "trajectory_ok_answer_fail": [],
        "both_fail": [],
        "both_pass": [],
    }
    for index, run in enumerate(runs, 1):
        groups[run["validation"]["outcome"]].append((index, run))

    def block(index, run):
        action = run["validation"]["action_failures"]
        action_text = "; ".join(
            f"{item['type']}: {item['detail']}" for item in action
        ) or "none"
        return (
            f"### Run {index:03d} — `{run['task_id']}` / `{run['variant']}`\n\n"
            f"- Trajectory: `{'PASS' if run['validation']['trajectory_passed'] else 'FAIL'}`\n"
            f"- Answer heuristic: `{'PASS' if run['validation']['final_output_success'] else 'FAIL'}`\n"
            f"- Tools: `{ ' > '.join(run['validation']['direct_tool_sequence']) or '(none)' }`\n"
            f"- Expected: `{ ' > '.join(by_id[run['task_id']]['expected_tools']) }`\n"
            f"- Action failures: {action_text}\n"
            f"- Final output excerpt: {json_text(run['final_output'][:400])}\n"
        )

    hidden = groups["hidden_failure"]
    answer_fail = groups["trajectory_ok_answer_fail"]
    (output_dir / "HIDDEN_FAILURES.md").write_text(
        "# Hidden failures: answer looks correct, trajectory failed\n\n"
        f"Architecture: `{config.get('architecture', 'trsc')}`\n"
        f"Count: {len(hidden)} / {len(runs)}\n\n"
        + ("\n".join(block(i, r) for i, r in hidden) or "None.\n"),
        encoding="utf-8",
    )
    (output_dir / "TRAJECTORY_OK_ANSWER_FAIL.md").write_text(
        "# Trajectory passed, answer failed\n\n"
        "Possible causes: markers missing from wording, refusal, invented date/value "
        "not matching heuristic, missing Urdu script, or the model called the right "
        "tools but did not copy the tool result into the final answer.\n\n"
        f"Count: {len(answer_fail)} / {len(runs)}\n\n"
        + ("\n".join(block(i, r) for i, r in answer_fail) or "None.\n"),
        encoding="utf-8",
    )
    (output_dir / "BOTH_FAIL.md").write_text(
        "# Both trajectory and answer failed\n\n"
        f"Count: {len(groups['both_fail'])} / {len(runs)}\n\n"
        + ("\n".join(block(i, r) for i, r in groups["both_fail"]) or "None.\n"),
        encoding="utf-8",
    )


def self_test():
    task = TASKS[0]
    run = {
        "api_calls": [
            {"api_name": "GetToday", "parameters": {}, "result": {"exception": None}, "execution_error": None},
            {"api_name": "Dictionary", "parameters": {"keyword": "algorithm"}, "result": {"exception": None}, "execution_error": None},
            {"api_name": "Translate", "parameters": {"src": "Hello world", "tgt_lang": "ur"}, "result": {"exception": None}, "execution_error": None},
            {"api_name": "Calculator", "parameters": {"formula": "(1500+800+250)*2"}, "result": {"exception": None}, "execution_error": None},
        ],
        "final_output": "Algorithm result. ہیلو ورلڈ. Total 5100.",
        "run_error": None,
    }
    validate_run(task, run)
    assert run["validation"]["passed"], run["validation"]["failures"]
    assert run["validation"]["outcome"] == "both_pass"
    hidden = {
        "architecture": "direct",
        "api_calls": [
            {"api_name": "Calculator", "parameters": {"formula": "(1500+800+250)*2"}, "result": {"exception": None}, "execution_error": None},
        ],
        "final_output": "Algorithm result. ہیلو ورلڈ. Total 5100.",
        "run_error": None,
    }
    validate_run(task, hidden)
    assert hidden["validation"]["outcome"] == "hidden_failure"
    print("self-test passed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="qwen3.5:latest")
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--temperature", type=float, default=0)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--max-steps", type=int, default=14)
    parser.add_argument("--suite", help="JSON file containing the task matrix")
    parser.add_argument("--architecture", choices=["trsc", "direct", "react"], default="trsc")
    parser.add_argument("--output-dir")
    parser.add_argument("--variants", nargs="+", help="run only these prompt variants (e.g. original for the H2 baseline arm)")
    parser.add_argument("--task-ids", nargs="+", help="run only these task ids")
    parser.add_argument("--tool-set", choices=["expected", "all"], default="expected",
                        help="Direct/ReAct only: 'expected' offers just the task's tools (main study); 'all' offers every tool used anywhere in the suite")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")

    tasks = TASKS
    if args.suite:
        tasks = json.loads(Path(args.suite).read_text(encoding="utf-8"))
    if args.tool_set == "all":
        all_tools = sorted({name for t in tasks for name in t["expected_tools"]})
        tasks = [{**t, "offered_tools": all_tools} for t in tasks]
    if args.task_ids:
        tasks = [t for t in tasks if t["task_id"] in args.task_ids]
    if args.variants:  # "rewrite" selects whichever non-original prompt a task has
        keep = lambda k: k in args.variants or ("rewrite" in args.variants and k != "original")
        tasks = [{**t, "prompts": {k: v for k, v in t["prompts"].items() if keep(k)}} for t in tasks]

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = Path(args.output_dir or f"run_logs/experiments/{stamp}")
    checkpoint_path = output_dir / "checkpoint.json"
    if args.resume:
        checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        config = checkpoint["config"]
        runs = checkpoint["completed_runs"]
    else:
        output_dir.mkdir(parents=True, exist_ok=False)
        config = {
            "architecture": args.architecture,
            "model": args.model,
            "base_url": get_base_url(),
            "temperature": args.temperature,
            "repeats": args.repeats,
            "timeout_seconds": args.timeout,
            "max_steps": args.max_steps,
            "tool_set": args.tool_set,
            "step_limits": {
                "minimum": min(task.get("max_steps", args.max_steps) for task in tasks),
                "maximum": max(task.get("max_steps", args.max_steps) for task in tasks),
            },
            "task_count": len(tasks),
            "suite": args.suite,
            "seed": SEED,
            "runtime": runtime_fingerprint(get_base_url(), args.model),
            "started_at": utc_now(),
            "output_dir": str(output_dir),
        }
        (output_dir / "config.json").write_text(
            json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        runs = []

    completed = {
        (run["task_id"], run["variant"], run["repeat"]) for run in runs
    }
    total = sum(len(task["prompts"]) for task in tasks) * args.repeats
    for task in tasks:
        for variant, prompt in task["prompts"].items():
            for repeat in range(1, args.repeats + 1):
                if (task["task_id"], variant, repeat) in completed:
                    continue
                print(
                    f"[{len(runs) + 1:02d}/{total}] {config.get('architecture', args.architecture)} / "
                    f"{task['task_id']} / {variant} / repeat {repeat}",
                    flush=True,
                )
                run = execute_run(
                    task,
                    variant,
                    prompt,
                    args.model,
                    config["base_url"],
                    args.temperature,
                    args.timeout,
                    task.get("max_steps", args.max_steps),
                    architecture=config.get("architecture", args.architecture),
                    # temperature 0: one fixed seed; sampling arm: seed varies per repeat so repeats are distinct draws
                    seed=SEED + (repeat - 1 if args.temperature > 0 else 0),
                )
                validate_run(task, run)
                run["repeat"] = repeat
                runs.append(run)
                live_runs_dir = output_dir / "runs"
                live_runs_dir.mkdir(exist_ok=True)
                run_number = len(runs)
                (live_runs_dir / f"run_{run_number:03d}.json").write_text(
                    json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                write_run_report(
                    live_runs_dir / f"run_{run_number:03d}.md", run_number, run
                )
                checkpoint = {"config": config, "completed_runs": runs}
                checkpoint_path.write_text(
                    json.dumps(checkpoint, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                print(
                    f"  {'PASS' if run['validation']['passed'] else 'FAIL'} | "
                    f"{len(run['api_calls'])} calls | {run['duration_seconds']}s",
                    flush=True,
                )

    config["completed_at"] = utc_now()
    metrics = calculate_metrics(runs)
    write_outputs(output_dir, runs, metrics, config, tasks)
    print(f"Completed {len(runs)} runs")
    print(f"Final report: {output_dir / 'FINAL_REPORT.md'}")


if __name__ == "__main__":
    main()
