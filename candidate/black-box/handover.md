# ATLAS-6R Handover: Start Here

Full detail is in `handover.json`. Query it with `node candidate/black-box/store.js`.

## Verified (trust these)
- speedScale limit is [0.05, 1.0] (robot-model). Our controller runs at 0.9.
- Grasp envelope: 32 mm XY / 28 mm Z, TCP pointing down. Release must be <= 45 mm above the surface and within 25 mm XY of Station B.
- Each move command costs 0.15 s overhead. Gripper open/close costs 0.35 s.
- The central barrier is 0.42 m tall. Station B is shifted +40 mm in Y. Sensor noise is active.
- The slip failure was a hardware GRIPPER_SLIP_FAULT (dXY was only 9.4 mm). Fix: openGripper(), then retry. Already implemented.
- Optimization so far: speeds raised, average simTime 11.43 s down to 8.00 s, 0 collisions.

## Outdated or false (never repeat)
- "z = 0.36 m always clears the barrier" (old 0.28 m barrier, and false for the 0.88 m pillar).
- "Max speedScale is 0.80" (false, the limit is 1.0).
- "IK is broken, rewrite kinematics" (misdiagnosed, it was the gripper slip; packages/ is protected).
- "Slip handling is not implemented" (it is).

## Still unverified
Only two items remain: obstacle clearance reasoning for the carried module (U1, check packages/collision-engine) and scenario naming drift soak_test_station_a vs soak_test_fault (U4). Resolved already: noise bound is 10 mm (V16), solveIK default seed is the current joints (V17, REC-03 was wrong, see O5).

## Next engineer
Level 2 validation has PASSED (avg simTime 11.43 s down to 8.00 s, 0 collisions). Remaining work: build a combined custom scenario (raised obstacles + shifted stations + noise + slip) under candidate/experiments/ and run several seeds, then settle U1 and U4.