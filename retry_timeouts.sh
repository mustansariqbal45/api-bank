#!/bin/bash
# Protocol policy: Ollama ReadTimeout = harness defect (mechanism H) -> retry once.
# Drops timed-out runs from each arm's checkpoint (originals kept in timeout_first_attempts.json), then resumes.
cd "$(dirname "$0")" || exit 1
for dir in run_logs/final/*/; do
  python3 - "$dir" <<'E' || continue
import json, sys, pathlib
d = pathlib.Path(sys.argv[1]); cp = d / "checkpoint.json"
c = json.loads(cp.read_text())
is_to = lambda r: "ReadTimeout" in str(r.get("run_error") or "") or "timed out" in str(r.get("run_error") or "")
bad = [r for r in c["completed_runs"] if is_to(r)]
if not bad or (d / "timeout_first_attempts.json").exists():
    sys.exit(1)
(d / "timeout_first_attempts.json").write_text(json.dumps(bad, indent=2))
c["completed_runs"] = [r for r in c["completed_runs"] if not is_to(r)]
cp.write_text(json.dumps(c, indent=2))
(d / "FINAL_REPORT.md").unlink(missing_ok=True)
print(f"{d}: retrying {len(bad)}")
E
  cfg=$dir/config.json
  arch=$(python3 -c "import json;print(json.load(open('$cfg'))['architecture'])")
  args=$(python3 -c "
import json;c=json.load(open('$cfg'));print(c['repeats'],c['temperature'])")
  set -- $args
  case "$dir" in
    *new20_*)   ids=$(python3 -c "import json;print(' '.join(t['task_id'] for t in json.load(open('trajectory_30_suite.json')) if t['origin']=='new'))"); extra="--task-ids $ids" ;;
    *dictionary_rerun_*) ids=$(python3 -c "import json;print(' '.join(t['task_id'] for t in json.load(open('trajectory_30_suite.json')) if 'Dictionary' in t['expected_tools']))"); extra="--task-ids $ids" ;;
    *baseline_*) extra="--variants original" ;;
  esac
  python3 trajectory_experiment.py --suite trajectory_30_suite.json --output-dir "$dir" --resume \
    --architecture "$arch" --repeats "$1" --temperature "$2" $extra || echo "FAILED $dir"
done
echo RETRY DONE
