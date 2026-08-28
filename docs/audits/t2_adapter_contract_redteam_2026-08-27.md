# T2 adapter contract red-team decision (2026-08-27)

## Decision

T2 contract schema 0.3.0 is rejected before execution. It passed its local
software tests, but its run-level adapter-plan clause is internally
unsatisfiable. No SUMO traffic simulation, campaign run, scientific outcome,
or external road-network asset was accessed to reach this decision.

The replacement must use schema 0.4.0 and separate a pre-step static plan
template from an append-only runtime execution trace. T2 remains
development-only structural falsification with gate decision `NOT_ASSESSED`.

## Domain boundary

Every use of “network” in this audit means a road transportation network:
roads, lanes, movements, vehicles, and traffic signals. Computer networks,
cyber attacks, vulnerability exploitation, and penetration testing are out of
scope.

## Rejected bytes and tests

- Contract document: `T2-SUMO-STRUCTURAL-CONTRACT-v1`
- Rejected schema: `0.3.0`
- Contract content SHA-256:
  `3a36b824249ea98399f0011ec57a1016e5b81145b0ea6990ddca6a428a38a092`
- Protocol SHA-256:
  `5397c03ec7d876fdbaa29c9b4b96e74b833baa091daa350cea70e7fc74c86ead`
- Last complete local software regression before rejection: `249 passed`
- Local scientific simulation runs: `0`
- Remote scientific simulation runs: `0`

Passing tests did not override the semantic contradiction below. The failed
contract version and its red-team diagnosis are retained rather than hidden.

## Primary P0 contradiction

Schema 0.3.0 simultaneously required the adapter plan to be frozen before the
first `simulationStep`, required a concrete `vehicle_id` on every planned
operation, required every `updateBestLanes` call to be listed, and prohibited
runtime outcome values in that plan.

The active passenger vehicle IDs at 1,500 s and 2,400 s are runtime
observations. They cannot be known truthfully before the first step. Listing
all planned IDs would call vehicles that are not active; omitting IDs would
violate the required fields. Therefore no implementation can satisfy all four
requirements.

## Additional P0 findings

1. The implemented digest covered one boundary, not the complete run template.
2. Runtime-option readback was not a mandatory adapter-execution prerequisite.
3. Boundary time, order, exactly-once execution, and indeterminate side effects
   were not closed by a run-level coordinator.
4. The 1,500 s exact-via grandfather capture and no-reentry tracker were absent.
5. The 4,500 s getter-only terminal audit had no execution entry point.
6. A failed first-lane verification could prevent collection of the second
   event lane, leaving an incomplete failure-state snapshot.
7. Durable receipt failure did not distinguish “effect did not occur” from
   “effect may have occurred”; blind retry could duplicate a setter.
8. The baseline digest did not bind the verified compiled road mapping and
   exact via-to-affected-lane relation.

## Required 0.4.0 correction

The new contract must freeze a static plan template before the first step. It
may contain exact lane targets and deterministic `FOREACH_SELECTOR_RESULT`
call sites, but no concrete runtime vehicle IDs or observed values. The runtime
trace must contain the realized selector snapshot and concrete calls in one
hash-chained append order.

The launch manifest is frozen before execution. A separate completion manifest
must bind the final trace hash, chain tip, terminal-audit status, and any
failure record. Failed runs retain their partial trace and must never be
selectively deleted.

Before the 1,500 s closure setter, an exact-time observation must bind the
complete active road-vehicle position set, the integer ledger, the verified
compiled mapping, and exact via-lane classifications. The raw record and
derived authorization trace must both be durably flushed.

## Development-only compiler compatibility observation

The original toy road network was compiled repeatedly with local SUMO
`netconvert` 1.25.0. Two canonical reports were byte-identical. This is a
software compatibility observation, not a traffic experiment or scientific
result.

- Compiled-network SHA-256:
  `03c6fbcc609bae77fc4edc736960f4a154022c0da3d91a10552da78109c4d76a`
- Movement-binding SHA-256:
  `c0e96f7eec8c2c407337a17779de631a3a2346235eb736187434e49b8de9b354`
- Compiled-structure SHA-256:
  `4481e5b7cfd6b20c9cc4e21359cf1c2622883375db77e04e36c14a0a37bfe8c1`
- Exact incoming committed via lanes:
  partial `:U1_2_0`; full `:U1_0_0` and `:U1_2_0`

No empirical cascade, intervention benefit, external validity, or publication
readiness claim follows from these hashes or tests.
## 0.4.0 implementation red-team hold

The first 0.4.0 coordinator implementation reached 457 passing local SUMO-
module software tests, including real `netconvert` compatibility checks but no
traffic simulation. An independent code-level review nevertheless placed the
implementation on `HOLD_NOT_RUN` for the following contract violations:

1. coordinator authority still used the legacy exact-via mapping digest and a
   lane-only baseline instead of the complete mapping/baseline bundle and
   prelaunch trace authority;
2. the per-step grandfather authorization, expiry, and no-reentry bridge was
   not connected to the outer 0.5 s simulation loop;
3. `VERIFICATION_RECEIPT` was emitted although it is not an allowed 0.4.0
   execution-trace record type;
4. the 1,500 s active-passenger selector was captured twice rather than once
   and reused after the onset setters;
5. a repeated call after the completed 4,500 s audit appended six extra lane
   getters and changed the coordinator from complete to indeterminate;
6. failure snapshots could precede their failure trigger, lacked required
   trigger/method/status bindings, and discarded invalid raw returns;
7. dynamic vehicle IDs were embedded in `template_operation_id` rather than
   confined to the runtime call payload; and
8. pre-step time calls were labelled with the future boundary time, producing
   a non-monotone trace clock.

The static-plan, prelaunch, coordinator, and grandfather bridges must be
reworked and re-reviewed before SV01--SV13 or any smoke/campaign run. Passing
tests do not waive this hold.

## 0.4.0 implementation correction and second review

The rejected implementation was corrected without running SUMO traffic. The
replacement now binds the complete compiled-road mapping bundle, lane
baselines, validated runtime options, the exact 30-record prelaunch trace, and
the full static operation template before any event operation is eligible.

The event coordinator now has all of the following software-level properties:

1. one onset selector snapshot is reused rather than recaptured after setters;
2. onset and per-step grandfather decisions require an independent durable
   integer-ledger receipt, including exact active, teleport, and terminal sets;
3. runtime vehicle IDs occur only in call payloads, never in static operation
   IDs;
4. the per-step bridge evaluates every active vehicle at 0.5 s resolution and
   rejects class drift, ledger mismatch, teleport, re-entry, and skipped steps;
5. failure triggers precede complete lane snapshots, retain invalid raw
   returns, and use the last observed simulation time rather than a future
   boundary label;
6. a completed terminal audit is idempotent with zero additional calls or
   trace records; and
7. emitted record types are exactly the schema 0.4.0 allow-list.

An exact targeted regression of the event coordinator, prelaunch authority,
static plan, mapping, mapping bundle, and runtime-option evidence produced
`174 passed`. The event-coordinator file alone produced `65 passed`. These are
pure software tests with protocol fakes; no traffic simulation was executed.

The code-level P0 findings above are therefore closed for the current source
bytes. The execution decision remains `HOLD_NOT_RUN`: local and frozen-remote
SV01--SV13, the demand/behaviour DB-SV gates, and end-to-end durable runner
evidence have not yet passed. No empirical or publication claim is authorized.
