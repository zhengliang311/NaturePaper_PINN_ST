# SUMO native result adapter v0.1

## Scope

This adapter is a fail-closed, exact-byte, **bounded in-memory diagnostic**
parser boundary for one future SUMO campaign result bundle. It does not import
TraCI, start SUMO, trust
runner-computed scalar metrics, or make a formal scientific-admission decision.
Its output is diagnostic only:

- diagnostic_native_result_derivation_pass=true may be emitted after every
  parser and cross-source replay succeeds;
- formal_admission=false and scientific_inference_supported=false are
  invariant;
- the contract's reason codes remain present in every successful receipt.

A successful receipt establishes only bounded self-consistency among the bytes
supplied to this parser. It does not establish trusted collection chronology,
city-scale operability, formal eligibility, or scientific validity.

The authoritative contract is
configs/physics/sumo_native_result_adapter_contract_v0.1.json. Its exact raw
SHA-256 is pinned in
src/cascade_pinn/sumo/native_result_adapter.py.

The same implementation now also accepts the separately pinned paired-event
contract
`configs/physics/sumo_native_result_adapter_paired_event_contract_v0.2.json`
with raw SHA-256
`426bae0ab51ba82803560d9af986e74465d27c6ec2629f5c80b88375cb72f981`.
The legacy contract still requires a nonempty extreme-event universe. The
paired-event contract permits an exactly empty event ledger for a `NO_EVENT`
control; an upstream scientific-input protocol must bind the arm identity and
the expected event records. A caller boolean cannot switch this behavior.

## Independently pinned run authority

The adapter now requires canonical `SUMO-NATIVE-RUN-AUTHORITY-v0.1` bytes and a
SHA-256 supplied separately from the source-output manifest. The authority
freezes the run id, exact source commit, scientific-input-manifest identity,
runtime-receipt identity, SUMO binary identity, canonical SUMO CLI argv and its
hash, logical output namespace and namespace identity, time grid, SUMO version,
the exact raw SHA-256 values of the planned-route and extreme-event ledgers, and
the prelaunch execution-trace head.

The source-output manifest repeats the relevant fields, including both ledger
hashes, and binds the raw authority hash. The execution trace starts from the
authority's prelaunch head, not from a genesis value selected by that manifest.
Consequently, under one externally fixed authority, an overall run relabel, a
changed input/runtime/CLI or output namespace, a post-hoc planned departure, an
altered extreme-event record, and a ledger from another run are rejected.

This is hash binding, not trusted chronology. A caller could present a different
authority together with its own newly calculated expected hash unless an
upstream preregistration/launcher supplies the fixed hash. Therefore
`trusted_external_chronology_established=false` remains invariant and
`TRUSTED_OUTPUT_CHRONOLOGY_UNIMPLEMENTED` remains a blocker.

## Required exact-byte output evidence

The source-output manifest binds byte length and SHA-256 for all ten sources:

1. the bounded mixed `adapter_execution_trace.jsonl` output;
2. native summary-output.xml;
3. native FCD output;
4. native tripinfo-output.xml;
5. native statistic-output.xml;
6. a canonical vehicle lifecycle ledger;
7. a canonical planned-route ledger;
8. a canonical extreme-event ledger;
9. a canonical traffic-signal state ledger;
10. a canonical simulation-quality ledger.

The five SUMO-*-LEDGER-v0.1 JSON schemas define a new collector boundary.
They are not aliases for, and cannot be reconstructed from, the repository's
older declaration-only CSV files.

The manifest also freezes the SUMO semantic version, source commit, start and
terminal times, step length, native output periods, execution-trace head/count,
run-authority hash, FCD attributes, device probabilities, and
tripinfo-output.write-unfinished=true. JSON ledger floats are forbidden;
finite JSON floats remain accepted only inside the already-established
execution-trace payload schema.

Every JSON field declared as an integer is validated with exact Python type
`int` before any equality or ordering comparison. JSON booleans are therefore
never accepted as numeric zero or one, despite Python's ordinary
`False == 0` and `True == 1` behavior.

## Bounded execution-trace replay

The current adapter accepts exactly three trace record types:
`BOUNDARY_RECEIPT`, `CALL_INTENT`, and `CALL_RECEIPT`. Unknown record types are
rejected. It requires exactly two non-call records: a first
`CAMPAIGN_START` boundary and a last `CAMPAIGN_END` boundary. Both boundary
payloads exactly repeat the run-authority hash, prelaunch trace head, output
namespace identity, and expected boundary time. Trace time may not decrease.

Within that explicitly bounded record vocabulary, the adapter validates every
outer record's exact keys,
canonical line, sequence, predecessor, self-hash, normalized time, and embedded
canonical payload. A re-chained call-only projection, a caller-selected genesis,
missing/reordered boundaries, malformed boundary payloads, and an unknown
non-call type are rejected. Richer event-adapter trace record types are not
silently accepted; a future versioned adapter must define their payload and
ordering semantics before use.

The accepted call sequence is also closed. For each step, the only admissible
operation identifiers are the exact pre-time getter, simulation step, and
post-time getter identifiers for that step, in that order. Their only
admissible methods are no-argument `traci.simulation.getTime()`, no-argument
`traci.simulationStep()`, and no-argument `traci.simulation.getTime()`.
Arbitrary getters, lane setters, vehicle setters, traffic-signal setters, and
all other TraCI calls are hard failures. This narrow diagnostic trace therefore
does not pretend to validate the actual incident-control action sequence.

Every call must retain an adjacent successful CALL_INTENT /
CALL_RECEIPT pair with matching operation and normalized time. For each
campaign interval the admissible sequence is:

1. no-argument traci.simulation.getTime() at the interval start;
2. no-argument traci.simulationStep() returning JSON null (Python None);
3. no-argument traci.simulation.getTime() at the interval end.

Both getter returns must map exactly to integer milliseconds. Target-time
simulationStep(targetTime) calls, list returns such as [], method aliases,
missing calls, extra calls, time gaps, and any step at or after the terminal
time are rejected. Consequently, target-time database micro-gate calls cannot
be substituted for campaign work.

## Bounded native-output and cross-source replay

Time semantics are explicit. A ledger step records both
time_before_ms and time_after_ms. Summary and FCD samples are required at
every interval start, with period equal to the simulation step and FCD device
probability equal to one.

The adapter replays:

- planned, pending, active, arrived, and removed vehicle conservation;
- collision and emergency-stop identities against the on-network active
  vehicle universe for the same step;
- teleport START/END as an active-to-buffer and buffer-to-active state machine,
  rejecting END-before-START, duplicate transitions, and an unclosed terminal
  buffer. A START cannot coincide with arrival or removal; a vehicle already in
  the teleport buffer may arrive or be removed only after an END in that same
  step. The buffer update is exactly `B' = (B - END) union START`, so a terminal
  event cannot silently erase a START or an unmatched buffered vehicle;
- exact same-time equality between the FCD vehicle universe and the vehicle
  ledger's declared FCD universe;
- complete FCD vehicle-space-time coverage, edge/lane coverage, coordinate
  bounds, and observation counts;
- traffic-signal state coverage at every interval start;
- under the legacy contract, a non-empty extreme-event universe; under the
  paired-event contract, either an exact empty `NO_EVENT` ledger or a nonempty
  universe; every nonempty universe still requires paired START/END records,
  identical affected road-element sets for each pair, and canonical order;
- final summary counts against the replayed vehicle partition;
- tripinfo coverage for every departed vehicle, including unfinished and
  vaporized vehicles;
- duration and departure-delay identities in integer milliseconds;
- collision and teleport counters against the quality ledger.

The exact native statistic-output.xml is parsed separately. The zero/nonzero
status of its final collision counter must agree with summary and the
quality-ledger observations; the zero/nonzero status of its emergency-stop
counter must agree with the quality ledger. This avoids equating event counters
with vehicle-observation counts. Malformed or cross-source-inconsistent safety
evidence is a hard failure. A coherent nonzero collision, emergency-stop, or
emergency-braking outcome is **not discarded**: the full result is retained with
`CONSTRAINT_VIOLATION_RETAINED`, explicit violation codes, and
`SAFETY_PENALTY_FLAG_REQUIRED_NO_NUMERIC_MAGNITUDE`. This freezes feasibility
handling without inventing a post-hoc numerical penalty.
Joint violation codes are emitted as a sorted unique list. A coherent
teleport START/END pair is therefore retained as an auditable infeasible
outcome rather than being mistaken for malformed evidence by downstream
method-pair or baseline-selection replay.

Structural derivation and scientific feasibility are separate. The efficiency
quantity remains derivable for a retained nonzero-safety or teleport result,
but `joint_feasibility_for_primary_comparison`,
`primary_efficiency_metric_comparison_eligible`, and `selection_eligible` are
true only when collisions, emergency stops, emergency braking, teleport STARTs,
and teleport ENDs are all zero. Thus an unsafe result remains auditable but
cannot silently enter feasible ranking or selection.

Metrics are derived only after these checks. The primary efficiency quantity is
`planned_demand_finite_horizon_system_time_lower_bound_sum_ms`, covering every
planned vehicle. A successfully arrived vehicle contributes arrival time minus
planned departure; an active, pending, or removed/non-successful vehicle
contributes terminal time minus planned departure. Thus leaving demand pending,
unfinished, or removed cannot reduce the primary total. It is a lower bound on
successful-service system time under finite-horizon censoring, not a claim that
failed demand completed at the horizon.

The planned identifiers and departure times used by this calculation come from
the planned-route ledger whose exact raw hash is fixed in the pre-run authority.
Updating only the post-run source-output manifest cannot move a pending
vehicle's planned departure or reduce this quantity.

Tripinfo duration, time-loss, waiting and depart-delay sums cover departed
vehicles only and are explicitly `comparison_eligible=false`; they remain
descriptive diagnostics. Completion, failed/unfinished/pending counts, FCD
coverage and the all-arrived indicator remain visible. All reported ratios
retain integer numerator and denominator rather than a binary floating-point
result.

## Current limitation and formal status

The present repository campaign configuration and collector do not yet produce
the bound diagnostic bundle: summary, FCD, tripinfo, and statistic native outputs
are not all configured in the campaign path, and the new ledgers are not
collected with trusted external chronology and durable closure. Constructing
synthetic bytes in unit tests validates parser behavior only; it is not a SUMO
experiment, a real-server closure, or scientific evidence.

The frozen T2 design additionally requires the complete four-stage recovery at
six exact event boundaries, ordered control calls, lane-state readbacks, and
bindings to the event-adapter plan. Those semantics are not implemented by this
narrow native-result adapter. Every receipt therefore keeps
`FOUR_STAGE_SIX_BOUNDARY_CONTROL_READBACK_UNIMPLEMENTED`; the absence of an
unexpected call in this diagnostic trace is not evidence that the real control
actions occurred correctly.

All XML inputs are supplied as complete `bytes`, and FCD is parsed with
`xml.etree.ElementTree`. This is intentionally restricted by the 256 MiB
per-artifact diagnostic bound and is not a city-scale streaming implementation.
Every receipt therefore reports
`city_scale_streaming_fcd_adapter_implemented=false` and
`city_scale_result_derivation_supported=false`, with
`CITY_SCALE_STREAMING_FCD_ADAPTER_UNIMPLEMENTED` retained as a blocker.

Until a trusted launcher creates and durably closes the full bundle on an
authorized experiment server, the adapter cannot remove any formal blocker.
No result from this module alone is eligible for manuscript inference.

## Verification

Focused parser-quality checks are in
tests/sumo/test_native_result_adapter.py. They cover a valid synthetic bundle
and fail-closed mutations for target-time stepping, non-None returns,
missing/extra calls, call-only trace projection, unknown record types, authority
relabeling, cross-run ledger splicing, manifest input/namespace drift, caller
genesis substitution, trace hash damage, time gaps, raw binding drift, numeric
non-finiteness, identifier strings containing `nan`, FCD coverage, lifecycle
conservation, externally bound planned-demand/event ledgers, pending-demand
metric gaming, unexpected TraCI setters, event-universe and START/END scope
drift, pending-vehicle safety events, teleport state order and closure, coherent
nonzero safety retention with joint ineligibility, START/terminal overlap,
buffered terminal events without END, END followed by same-step terminal
completion, JSON bool-as-integer substitutions, summary/tripinfo drift,
event/signal gaps, output closure, DTD injection, and noncanonical ledgers.
