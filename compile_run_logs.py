import argparse
import csv
import json
import os


def load_jsonl(path):
    if not os.path.exists(path):
        return []
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def summarize_run(run):
    api_calls = run.get("api_calls", [])
    api_names = [call.get("api_name", "") for call in api_calls]
    exceptions = [
        call.get("display_result", "")
        for call in api_calls
        if "Exception:" in call.get("display_result", "")
    ]
    payload = run.get("payload", {})
    return {
        "run_id": run.get("run_id", ""),
        "started_at": run.get("started_at", ""),
        "completed_at": run.get("completed_at", ""),
        "model_type": run.get("model_type", ""),
        "temperature": payload.get("temperature", ""),
        "top_p": payload.get("top_p", ""),
        "user_input": run.get("user_input", ""),
        "api_call_count": len(api_calls),
        "api_names": " | ".join(api_names),
        "exception_count": len(exceptions),
        "exceptions": " | ".join(exceptions),
        "final_model_output": run.get("final_model_output", ""),
    }


def main():
    parser = argparse.ArgumentParser(description="Compile API-Bank structured run logs.")
    parser.add_argument("--input", default="run_logs/api_bank_runs.jsonl")
    parser.add_argument("--json-output", default="run_logs/compiled_results.json")
    parser.add_argument("--csv-output", default="run_logs/compiled_results.csv")
    args = parser.parse_args()

    runs = load_jsonl(args.input)
    summaries = [summarize_run(run) for run in runs]

    os.makedirs(os.path.dirname(args.json_output), exist_ok=True)
    with open(args.json_output, "w", encoding="utf-8") as f:
        json.dump({"runs": runs, "summaries": summaries}, f, ensure_ascii=False, indent=2)

    os.makedirs(os.path.dirname(args.csv_output), exist_ok=True)
    fieldnames = [
        "run_id",
        "started_at",
        "completed_at",
        "model_type",
        "temperature",
        "top_p",
        "user_input",
        "api_call_count",
        "api_names",
        "exception_count",
        "exceptions",
        "final_model_output",
    ]
    with open(args.csv_output, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summaries)

    print(f"Compiled {len(runs)} runs")
    print(f"JSON: {args.json_output}")
    print(f"CSV: {args.csv_output}")


if __name__ == "__main__":
    main()
