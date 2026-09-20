# SUMO witness-context probe design

## Purpose

The probe is a single result-informed technical diagnostic for the emergency-braking warning previously observed for `source_0006` on `RETURN_IN_0` at 164.2 s. It does not constitute a replicate and cannot establish microscopic physical validity or a causal root cause.

## Frozen traffic evolution

The runner imports the existing physical-recalibration design and reuses its phi=0.5 assets and vehicle plans unchanged: junction A is a zipper; both incoming connections have 50 m visibility; internal links are disabled; the 75-source/75-return roster is unchanged; and junction C is commanded with the same 1.0 s green, 2.0 s yellow and 7.0 s red cycle for 200 s (1,000 steps). The only state-setting call is the same per-step traffic-light command and readback used by the r3 witness.

The maximum budget is one SUMO run and 1,000 steps. The only persistent files are `run.log`, `run-summary.json`, and `traffic-errors.log`.

## Observation window and fields

After each simulation step from 158.0 through 168.0 s inclusive, the compact JSON summary retains `source_0006` while active and vehicles in the last 50 m of `SOURCE_0` or `RETURN_IN_0`, or the first 50 m of `UPSTREAM_0`. Each row contains edge/lane position, signed distance to A, speed, acceleration, leader ID/gap/lane/speed, and the immediate A connection state returned by `vehicle.getNextLinks`.

SUMO 1.25 actually returns next-link tuples as `(approachedLane, hasPrio, isOpen, hasFoe, approachedInternal, state, direction, length)`. Only the immediate `UPSTREAM_0` link is retained. `getJunctionFoes` is not used: its SUMO 1.25 implementation enumerates upcoming internal lanes, whereas this network deliberately has none. An empty result would therefore be non-informative.

## Interpretation fixed before execution

- A RETURN_IN following/queue context requires `source_0006` and its finite-gap leader to be on `RETURN_IN_0` at exactly 164.2 s. A negative TraCI gap is retained as valid sub-minimum-spacing evidence.
- An A zipper-conflict context requires its immediate link to point to `UPSTREAM_0`, have state `Z`, report an approaching foe, and be closed at that sample.
- Both observations produce a mixed context; neither produces an unresolved context.
- A finite-gap leader already on `UPSTREAM_0` is an across-A downstream-storage context; it prevents a pure zipper interpretation and remains unresolved for a later discriminator.

The next investigation is routed respectively to RETURN_IN storage/entry geometry, A merge semantics, a discriminating diagnostic, or no physical change. The link observation is contemporaneous conflict context, not a direct record of SUMO's internal zipper-speed response and not causal proof.

## Review state

Code and local mock/formula/budget tests are required before deployment. This design file records no server run.
