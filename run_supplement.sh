#!/bin/bash
# Supplementary controls requested in the 20 Nov review (design limitations). Sequential and resumable.
# S1: rewritten prompts at temperature 0.7, 2 draws per task and design, same seeds as baseline_* -> matched decoding for H2.
# S2: Direct and ReAct offered every tool in the suite (not just the task's tools), 5 repeats, temperature 0, both prompts.
cd "$(dirname "$0")" || exit 1
SUITE=trajectory_30_suite.json
run() {  # run <dir-name> <args...>
  name=$1; shift
  dir=run_logs/supplement/$name
  [ -f "$dir/checkpoint.json" ] && resume=--resume || resume=
  [ -f "$dir/FINAL_REPORT.md" ] && { echo "skip $name (complete)"; return; }
  python3 trajectory_experiment.py --suite $SUITE --output-dir "$dir" $resume "$@" || echo "FAILED $name"
}
python3 verify_suite.py | tail -1 | grep -q "ALL CHECKS PASSED" || { echo "suite verification failed"; exit 1; }
for d in trsc direct react; do run s1_rewrite07_$d --architecture $d --repeats 2 --variants rewrite --temperature 0.7; done
for d in direct react; do run s2_alltools_$d --architecture $d --repeats 5 --tool-set all; done
echo ALL DONE
