# T2 fixed-time signal offset development probe — preparation (2026-09-27)

An isolated four-cell runner is prepared for the original two-corridor road network:
`NO_EVENT/EVENT × OFFSET_0/OFFSET_STAGGERED`, with the same frozen NOMINAL/B0
vehicle demand (seed 26082701), partial one-lane event, 0–4500 s horizon and
0.5 s simulation step. It uses SUMO 1.25.0, freshly compiled single-plan
networks, and fresh processes. The first `NO_EVENT/OFFSET_0` run is a canary;
failure retains its outputs and stops the remaining traffic runs.

The primary descriptive quantity is the finite-horizon planned-demand system
time lower bound: every planned vehicle contributes time from planned departure
to arrival, or to 4500 s if still pending or unfinished. Per-run partitions,
upstream lane occupancy/halting, TraCI collision/teleport/emergency-stop
observations, and native SUMO safety counts remain visible. An unsafe run is
retained but excluded from the four-cell descriptive contrast.

This is **not** the v0.5 smoke campaign, a control-strategy comparison, or a
scientific effect estimate. In particular, its direct boundary implementation
does not provide the formal grandfather, full prelaunch trace, native-result
adapter, or cross-environment evidence required by the held v0.5 contract.
No SUMO traffic run has been made for this probe. Eight no-SUMO tests pass.
