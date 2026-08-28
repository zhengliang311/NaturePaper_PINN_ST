# T2 pure behaviour controller protocol v0.1

Decision date: 2026-08-28

Status: `SOFTWARE_LOGIC_ONLY_SERVER_GATES_NOT_RUN`

This is an internal reproducibility protocol. Its status labels, validation
stages, record hashes, gates, and workflow language are not manuscript-facing
text and must not be copied into the main article or electronic supplement.

This protocol covers only route-choice logic for the frozen road transportation
network. It does not cover any other kind of network, and it contains no live
simulator executor or external-communication capability.

## 1. Claim boundary

The implementation closes a software-level interpretation of the frozen B0,
B1, and B2 rules. It does not establish that either frozen simulator version
accepts the intended calls, that a traffic run has occurred, or that any causal
or scientific claim is supported. `DB-SV02` through `DB-SV13` remain `NOT_RUN`.
`DB-SV01` belongs to the separate route-XML gate and is outside this module.

No function in this module advances a traffic clock. The local test suite is a
pure reference calculation. All micro-gates and all smoke and campaign runs
remain server-only under the project execution policy.

## 2. Frozen input boundary

Every controller entry point takes the exact raw bytes of:

1. `configs/physics/t2_demand_behaviour_contract_v0.5.yaml`; and
2. one frozen v0.5 demand-route bundle.

There are no contract-path or structural-path arguments. The controller:

1. checks the contract raw-byte SHA-256 against
   `7eef4f885a6374941a1c0ee1900419a97b4d1c4f393ed0cb9b7635b439cb954e`;
2. resolves and reads the repository-fixed contract path;
3. requires caller bytes to equal those onsite bytes exactly;
4. invokes the production demand authority loader at its fixed paths;
5. regenerates and verifies the complete demand bundle from its frozen
   profile/seed golden; and
6. cross-checks the complete behaviour, road-edge, movement-binding, and route
   records embedded in the bundle against the contract authority; and
7. reads the repository-fixed `mapping_bundle.py` and
   `netconvert_validation.py` authorities at their module-relative paths,
   verifies their frozen source hashes, and cross-checks the complete twelve
   movement-via rows against the demand bundle.

The exact movement-via preimage digest is
`ed2c0ff19c5943fca80012835ba6b8ad14cd03e3dbb49077e4a500f35126a393`.
It covers movement ID, TLS ID, from lane, to lane, exact internal via lane, and
link index for all twelve rows. The controller has no mapping path, compiled
network path, mapping hash, or movement-table argument; a caller assertion
cannot select this authority. This binds the pure classifier to the fixed
mapping and compiled-network validator used by the project. Runtime equality
to the concrete server-compiled network remains separate execution evidence.

A parsed object, digest string, receipt class, or caller-selected re-root is not
accepted in place of either raw artifact. All controller evidence inputs use
strict canonical JSON: UTF-8, LF, no BOM, one terminal LF, sorted object keys,
no duplicate keys, no floating JSON numbers, and bounded depth, node count,
collection count, string size, integer size, and raw-byte size.

`verify_behaviour_inputs` emits a non-execution summary that binds the contract,
bundle digest, both fixed mapping/validator source hashes, the complete
movement-via authority digest, software-only status, and the twelve unchanged
gate states.

## 3. Canonical records

All outputs are `CanonicalRecord` values containing immutable bytes. Each
payload includes the frozen demand-route bundle SHA-256, fixed movement-via
authority SHA-256, and software-only status. Downstream execution code must
consume and independently re-verify raw
record bytes; a Python object is not an execution capability.

The module emits these record families:

- `T2-BEHAVIOUR-DECISION-v0.1` for per-vehicle B0/B1/B2 decisions;
- `T2-BEHAVIOUR-DECISION-LEDGER-v0.1` for the sorted set of vehicles that have
  consumed their one route decision;
- `T2-B1-ISSUE-RECORD-v0.1` for the complete 1,560,000 ms B1 classification;
- `T2-B1-DEFERRED-DECISION-v0.1` for one actual B1 deferred departure;
- `T2-B2-EPOCH-v0.1` for a replayable integer weight state and complete
  four-OD route table; and
- `T2-B2-DEFERRED-DECISION-v0.1` for one exact planned departure using the
  greatest complete epoch prefix strictly before that departure.

A decision record binds old and new route IDs, both complete edge sequences,
vehicle ID, behaviour ID, exact decision time, reason, mutator-needed Boolean,
and whether the maximum-one decision was consumed. Both routes are required to
be frozen routes with the planned source, destination, and sink edge.

## 4. B0

`build_b0_record` verifies both raw authorities and one planned vehicle ID. It
emits the exact reason `B0_FIXED_INITIAL_ROUTE`, identical old and new routes,
`mutator_required=false`, and `decision_consumed=false`. It performs no event,
edge-state, or route-mutation operation.

## 5. B1 registered incident response

### 5.1 Raw issue inputs

`build_b1_issue_record` consumes:

- a canonical signal receipt observed at exactly 1,500,000 ms;
- a canonical integer vehicle ledger at exactly 1,560,000 ms; and
- a canonical maximum-one-decision ledger.

The signal receipt binds arm, selected severity, signal, and exact disallowed
lanes. The only accepted combinations are:

- `EVENT` / `INCIDENT_REGISTERED` / the exact selected-severity lane set; or
- `NO_EVENT` / `NO_INCIDENT` / an empty lane set.

The vehicle ledger contains sorted unique active vehicle records and sorted
unique cumulative-departed IDs. Active IDs must be a subset of cumulative
departed IDs, every ID must be planned, and an ID may not appear before its
planned departure time. Each active record binds the exact current frozen route,
road ID, lane ID, route index, and integer lane position. An undecided vehicle
must still carry its frozen initial route. An already-decided vehicle may carry
a changed frozen route only when source, destination, and sink remain its exact
planned OD.

For an external road, `road_id` must equal `route[route_index]`; `lane_id` must
be one of the fourteen frozen external lanes and belong to that exact road. For
an internal road, `(road_id, lane_id)` must equal one of the twelve fixed
compiled movement-via pairs. Its movement from/to external edges must equal
`route[route_index]` and `route[route_index+1]`, so the index must be smaller
than the final route index. A forged internal identifier, mixed road/lane pair,
or wrong route adjacency is a hard failure.

### 5.2 Active and deferred classification

At issue time:

```text
deferred = all planned IDs - cumulative departed IDs
terminal = cumulative departed IDs - active IDs
```

An active vehicle is eligible only if all of the following hold:

1. it has not consumed a prior route decision;
2. its current road equals its planned source edge;
3. its route index is zero; and
4. its integer lane position is in `[0, source_edge_length_um)`.

An already-decided vehicle is labelled `ALREADY_DECIDED`. A vehicle downstream
of the source is permanently ineligible. A vehicle on a verified internal via
is still active and is classified permanently downstream-ineligible; it is
never moved into terminal or deferred merely because its `road_id` is internal.
A vehicle that departed in the step to 1,560,000 ms is active, not deferred,
whenever the flushed ledger contains it in both cumulative-departed and active
evidence.

Accordingly, `DB-SV06` must verify the runtime getter tuple
`(getRoadID, getLaneID, getRouteIndex, getLanePosition)` together with the
complete `getRoute` readback for external and all twelve internal movement-via
states on both frozen server environments.

For eligible vehicles, B1 uses only the exact severity table embedded in the
verified bundle. The partial table has three replacements and the full table
has four. A no-incident signal and an unmapped route retain the original route
without requesting mutation. An eligible classification consumes the one
route decision even when the selected route is unchanged.

### 5.3 Deferred departure

`build_b1_deferred_departure_record` re-verifies the same raw signal, the B1
issue raw bytes, an exact departure receipt, and the latest decision ledger. The
vehicle must occur in the issue-time deferred set. Its receipt time must equal
its frozen planned 500 ms departure time exactly. Source-edge eligibility is
re-evaluated from the departure receipt. A previously consumed vehicle is a
hard failure. The latest decision ledger must contain the complete issue-time
post-decision ledger, so rollback is rejected. The processed ID and any prior
consumed deferred IDs are removed from the remaining deferred set.

The module emits intent records only. Whether a just-departed vehicle is
accessible, whether a route change is accepted, and whether readback is exact
remain server micro-gates.

## 6. B2 integer observations and EWMA

### 6.1 Half-even arithmetic

All calculations use exact integers and canonical decimal strings. No binary
floating arithmetic or stochastic library is used.

For an occupied sample:

```text
speed_um_per_s = round_half_even(mean_speed_mps * 1,000,000)
effective_speed = max(speed_um_per_s, 100,000)
sample_time_us = round_half_even(
    edge_length_um * 1,000,000 / effective_speed
)
```

For an empty sample, the speed field must be null and the sample time is exact
free flow:

```text
free_flow_us = round_half_even(
    edge_length_um * 1,000,000 / 13,890,000
)
```

A window contains exactly 12 samples. If total count is positive:

```text
observation_us = round_half_even(
    sum(count * sample_time_us) / sum(count)
)
```

If all counts are zero, observation equals free flow. Sequential edge state is:

```text
W[e,0] = free_flow_us[e]
W[e,k] = round_half_even((W[e,k-1] + observation[e,k]) / 2)
```

All weights must be positive exact integers.

### 6.2 Exact lag windows

`build_b2_epoch` accepts only the next member of the frozen schedule:
1,560,000; 1,620,000; 1,680,000; 1,740,000; and 1,800,000 ms.
For update time `t`, the raw sample receipt must contain every combination of:

- all ten edge IDs in lexicographic order; and
- sample times `t-120,000, ..., t-65,000` in 5,000 ms increments.

This is exactly 120 rows and 12 samples per edge. Missing, duplicate, reordered,
invalid, or cutoff-crossing samples fail the calculation.

### 6.3 Delayed availability

The lane-state evidence list must be time-sorted, unique, nonempty, and contain
no receipt later than `t-60,000`. The selected receipt is the greatest observed
time not beyond that cutoff. Accepted lane states are the three states frozen by
the pair design: no disallowed event lane, `u_c_1`, or both `u_c_0` and `u_c_1`.

Unavailable movements are derived in the original movement-record order. A
movement is removed only when its exact from-lane or to-lane is disallowed. The
result is:

| Lane state | Unavailable movements |
|---|---|
| none | none |
| `u_c_1` | `U1_ST`, `U2_ST` |
| `u_c_0`, `u_c_1` | `U1_ST`, `U1_MERGE`, `U2_ST`, `U2_DIV` |

The controller never treats the complete `u_c` road edge as unavailable.

## 7. Movement-resolved Dijkstra

States are the ten external road edges and arcs are the twelve frozen movement
bindings. The start and target edge weights are both included in path cost.
Unavailable movement arcs are removed. Every weight must be a positive integer.
The queue key is exactly:

```text
(total_integer_microseconds, full_edge_id_sequence, current_edge_id)
```

Settled states are not revisited and looped candidate paths are not inserted.
Consequently equal costs are resolved by the complete edge-ID sequence, not a
local predecessor or route ID. The returned sequence must equal exactly one of
the eight frozen loop-free routes. Failure to reach a frozen OD is a hard
failure.

Each B2 epoch updates all ten weights in edge-ID order and computes the four OD
routes in OD-ID order. The complete epoch retains the canonical sample and
lane-state receipt payloads for every epoch from one through the current epoch.
Every parse starts from free flow and replays that complete prefix, including
all half-even conversions, twelve-sample windows, delayed availability,
sequential EWMA updates, four Dijkstra queries, and prior-epoch hashes. A
caller-edited positive weight or frozen route therefore cannot be accepted as
an epoch merely because its JSON is canonical.

`build_b2_active_decisions` applies a nonzero epoch table to the exact active
ledger. It uses the same source-edge predicate as B1 and the same decision
ledger, so an ID cannot consume a second decision. Vehicles absent from the
cumulative-departed ledger are reported as deferred.

`build_b2_deferred_departure_decision` implements the frozen deferred rule
without advancing traffic. It requires the exact planned departure receipt and
the complete contiguous prefix of all B2 epochs strictly earlier than that
departure. Because a vehicle departing at an update time belongs to that
flushed active snapshot, the deferred API rejects equality. For any later
departure it selects the final member of the required prefix, which is exactly
the greatest flushed route-table epoch not later than the departure while the
vehicle was still deferred. Missing, reordered, forged, or discontinuous epoch
prefixes fail closed. Both active and deferred functions emit route intents
only.

## 8. Verification completed

Pure local test command:

```text
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
python -m pytest tests/sumo/test_behaviour_controller_v05.py \
  -q -p no:cacheprovider
```

Result on 2026-08-28 after the second independent red-team correction: `60 passed`.

The joint pure software/compiler regression command also included
`test_mapping_bundle.py` and `test_netconvert_validation.py`. It completed with
`104 passed`; this total includes the 60 controller tests. No traffic clock was
advanced by either command.

The tests cover raw-byte and resource-bound failures, immutable output bytes,
caller-object rejection, all half-even tie classes, speed floor, empty
fallback, 12-sample aggregation, B0 no-op, B1 partial and no-incident tables,
arrived/removed classification, changed-route handling after a prior decision,
exact deferred departure time, ledger rollback, maximum-one decisions, signal
contradiction, exact movement availability, positive-weight and unreachable
graphs, full-sequence Dijkstra ties, lagged sample and lane receipts, complete
five-epoch replay, forged epoch weights and routes, B2 active and deferred
decisions, complete-prefix selection, all twelve internal movement-via states
in B1 and B2, forged internal identifiers, external and internal road/lane
mismatch, route-index adjacency mismatch, active-partition contradiction,
fixed-authority drift, unpaired-surrogate normalization, and a static
forbidden-import/call scan.

No traffic step was executed by this verification.

## 9. Independent red-team decision and residual P1 execution work

The independent review found and corrected four software P0 classes. The first
round corrected changed same-OD routes on already-decided active vehicles,
caller-asserted nonzero epochs without sequential replay, and deferred B1
planned-time/ledger rollback defects; it also implemented bounded B2 deferred
epoch selection. A second review withdrew the initial P0-zero decision after
showing that a legal SUMO internal-edge `road_id` failed the external-edge
identity check and could abort a complete batch. The corrected classifier now
uses `lane_id` and the exact fixed twelve movement-via authority. No known
software P0 remains in this three-file unit after the 60-test suite.

The following P1 execution evidence is intentionally still absent:

1. raw vehicle ledgers, signal receipts, sample receipts, lane-state receipts,
   and departure receipts must be bound to the durable server run evidence
   chain; self-consistent caller-fabricated external evidence is not made
   authentic by this pure calculator;
2. actual getter, route-intent, and exact readback assumptions require
   `DB-SV02` through `DB-SV12` on both frozen server environments; `DB-SV06`
   specifically requires the four getter values plus full-route readback on
   external edges and all twelve internal movement-via states;
3. coexistence of upstream movement blocking and grandfathered event-lane exit
   requires `DB-SV13`;
4. the runner must durably carry the decision and processed-deferred state
   across receipts and prove that its complete epoch prefix is the one emitted
   by the active server run; and
5. paired smoke and campaign evidence remain absent.

Until those items pass, the correct decision is
`SOFTWARE_LOGIC_ONLY_SERVER_GATES_NOT_RUN`, not execution-ready and not a
scientific result.
