# SUMO internal-links witness design

## Prospective question

The r2 context probe observed `source_0006` 0.830 m before junction A at 164.2 s. Its reported leader, `source_0010`, was already on `UPSTREAM_0`, travelling at the 5 m/s free-flow speed with a 68 m forward leader gap. This does not support a downstream queue. The target-to-leader TraCI gap was −6.0699 m; adding the unchanged 7 m minimum gap gives approximately 0.9301 m physical net spacing.

SUMO documents that, without internal links, a vehicle appears instantly on the far side of an intersection after crossing the stop line rather than driving on an explicit within-junction lane. The netconvert default is to retain internal links: [SUMO intersection model documentation](https://eclipse.dev/sumo/docs/Simulation/Intersections.html#internal-links).

The prospective question is therefore whether restoring explicit within-junction motion removes the physical warning under the otherwise frozen witness. This is a representation test, not a parameter fit.

## Single factor and frozen traffic contract

The runner uses the exact phi=0.5 plain XML assets and 75-source/75-return vehicle roster from the reviewed physical witness. Junction A remains a zipper, both incoming connections retain 50 m visibility, the vehicle model and minimum gap remain unchanged, and junction C retains the 1 s green, 2 s yellow and 7 s red cycle for 200 s/1,000 steps.

The only command difference is that netconvert no longer receives `--no-internal-links true`; its default `false` value creates internal junction lanes. This affects within-junction representation across the frozen network, not only A. A successful result therefore cannot be attributed to an A-only change.

## Verification and compact observation

Before traffic, the compiled network must show A as a zipper, preserve both 50 m visibility values and `Z` connection states, and map both external inputs through A-internal lanes named by the junction's `intLanes`. At runtime, both via lanes must exist, belong to the compiled internal edges, exceed the 1 m maximum per-step free-flow travel distance, and appear as the immediate `SOURCE_0` and `RETURN_IN_0` links to `UPSTREAM_0`.

During the run, an external-to-internal lane transition is required from both SOURCE and RETURN_IN. The summary retains counts, vehicle IDs and the first transition event from each input. The same inclusive 158–168 s window records `source_0006`, all A-internal vehicles and nearby external vehicles, including motion, leader, immediate-link and A-related junction-foe fields. `getJunctionFoes` response flags describe right-of-way relations; they are not treated as proof that a vehicle executed a braking response.

## Decision boundary

Technical success requires both A input transitions, exactly 1,000 steps and 51 diagnostic samples, zero road-traffic warnings/errors/fatals, zero collisions/teleports, a closed vehicle ledger, exact signal readback and GG/Gy/Gr counts of 100/200/700. Success authorizes only the design of a new post-internal-links service calibration. It does not execute or reuse a 21-point calibration and does not establish causal validity. Any failure stops without a retry, parameter change or sweep.
