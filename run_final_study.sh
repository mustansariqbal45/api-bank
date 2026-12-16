#!/bin/bash
# Sequential, resumable data collection for the confirmatory study (see RULES_AND_DATA_DICTIONARY.md section 3).
# Order: (1) 20 new tasks x 2 prompts x 5 repeats x 3 designs at temperature 0, (2) re-run of the 2 Dictionary pilot tasks
# (offline fixture now), (3) H2 budget-matched baseline: original prompts, temperature 0.7, 2 repeats, all 30 tasks.
cd "$(dirname "$0")" || exit 1
SUITE=trajectory_30_suite.json
NEW=$(python3 -c "import json;print(' '.join(t['task_id'] for t in json.load(open('$SUITE')) if t['origin']=='new'))")
DICT=$(python3 -c "import json;print(' '.join(t['task_id'] for t in json.load(open('$SUITE')) if 'Dictionary' in t['expected_tools']))")
run() {  # run <dir-name> <args...>
  name=$1; shift
  dir=run_logs/final/$name
  [ -f "$dir/checkpoint.json" ] && resume=--resume || resume=
  [ -f "$dir/FINAL_REPORT.md" ] && { echo "skip $name (complete)"; return; }
  python3 trajectory_experiment.py --suite $SUITE --output-dir "$dir" $resume "$@" || echo "FAILED $name"
}
python3 verify_suite.py | tail -1 | grep -q "ALL CHECKS PASSED" || { echo "suite verification failed"; exit 1; }
for d in trsc direct react; do run new20_$d --architecture $d --repeats 5 --task-ids $NEW; done
for d in trsc direct react; do run dictionary_rerun_$d --architecture $d --repeats 5 --task-ids $DICT; done
for d in trsc direct react; do run baseline_$d --architecture $d --repeats 2 --variants original --temperature 0.7; done
echo ALL DONE
