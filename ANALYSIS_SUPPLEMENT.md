# Supplementary controls S1 and S2 (exploratory)

Runs loaded: {'s1': 180, 's2': 600}

## S1: rewrites at temperature 0.7 vs original-prompt baseline at 0.7

Cells with a prompt-original pass: 90 (all three designs). Yield = cell fails in either of 2 draws.

| design | cells_orig_pass | rewrite07_fail | baseline07_fail |
|---|---|---|---|
| direct | 26 | 2 | 2 |
| react | 28 | 4 | 1 |
| trsc | 15 | 8 | 4 |

Per-task mean yield: rewrite@0.7 0.156, baseline@0.7 0.078.

Paired difference (rewrite - baseline): {'n': 30, 'diff': '+0.078 [-0.000, +0.167], p = 0.1465', 'sign_p': 0.2265625, 'up': 8, 'down': 3}

Share of cells whose verdict differs between the 2 draws: rewrite@0.7 0.178, baseline@0.7 0.078.

## S2: Direct/ReAct offered all 28 tools

| arm | runs | trajectory_fail | hidden_failures | wrong_tool_runs | timeouts |
|---|---|---|---|---|---|
| direct expected tools | 300 | 40 | 20 | 0 | 10 |
| direct all 28 tools | 300 | 45 | 45 | 10 | 0 |
| react expected tools | 300 | 15 | 10 | 0 | 0 |
| react all 28 tools | 300 | 25 | 15 | 5 | 0 |


- **direct**: per-task trajectory pass 0.867 (task tools only) vs 0.850 (all tools); change {'n': 30, 'diff': '-0.017 [-0.117, +0.083], p = 1.0000', 'sign_p': 1.0, 'up': 3, 'down': 3}. Gap to TRSC: {'n': 30, 'diff': '+0.447 [+0.300, +0.593], p = 0.0000', 'sign_p': 2.09808349609375e-05, 'up': 20, 'down': 1} (task tools) -> {'n': 30, 'diff': '+0.430 [+0.267, +0.583], p = 0.0001', 'sign_p': 0.00012111663818359375, 'up': 20, 'down': 2} (all tools).
- **react**: per-task trajectory pass 0.950 (task tools only) vs 0.917 (all tools); change {'n': 30, 'diff': '-0.033 [-0.117, +0.033], p = 0.7500', 'sign_p': 1.0, 'up': 1, 'down': 2}. Gap to TRSC: {'n': 30, 'diff': '+0.530 [+0.383, +0.677], p = 0.0000', 'sign_p': 9.5367431640625e-07, 'up': 21, 'down': 0} (task tools) -> {'n': 30, 'diff': '+0.497 [+0.333, +0.650], p = 0.0000', 'sign_p': 2.09808349609375e-05, 'up': 20, 'down': 1} (all tools).
