# Level 2 Optimization Notes

## Baseline (saved before any change: candidate/experiments/baseline_metrics.json)
Average over 6 scenarios x 2 runs: simTime 11.43 s, joint 10.86 rad, path 2.34 m, cmds 13.42.

## Diagnosis
For baseline (8.41 s, 8 commands), about 1.9 s is fixed cost (8 x 0.15 s command overhead plus 2 x 0.35 s gripper actuation). The remaining ~6.5 s is motion time. The controller was conservative: vertical approach moves ran at speedScale 0.3-0.4 and route moves at 0.7, against a limit of 1.0.

## Hypothesis 1
Raising speedScale shortens motion time. Collision checks are geometric and do not depend on speed, so collisions should stay at 0. Joint movement, path length and command count should not change.

## Change
moveLinear default 0.4 to 0.9; placement descent 0.3 to 0.9; route moves (moveJoints) 0.7 to 0.9.

## Result (--compare-baseline)
| Scenario | Before | After |
|---|---|---|
| baseline | 8.41 s | 5.34 s |
| obstacle_barrier | 11.02 s | 7.77 s |
| obstacle_pillar_shifted | 12.96 s | 9.58 s |
| obstacle_inner_block | 10.70 s | 7.45 s |
| efficiency_corridor | 11.51 s | 8.28 s |
| soak_test_fault | 14.01 s | 9.61 s |
| Average | 11.43 s | 8.00 s (about 30% faster) |

Pass rate 12/12, collisions 0. Joint movement, path length and command count unchanged, as predicted.

## Trade-off accepted
Faster motion means more mechanical wear and less stopping margin on real hardware. I stopped at 0.9 instead of 1.0 to keep headroom below the limit. Reliability and fault recovery are unchanged.

## Not done (ideas)
Skip the final retract after release when collision-safe, and merge route waypoints to cut command count (each command costs 0.15 s).