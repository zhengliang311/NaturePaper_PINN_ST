# SUMO native method-pair bridge v0.1

> Internal reproducibility and audit record only. This document is not manuscript or
> Supplementary Information text. Version labels, contract and roster terminology,
> hashes, replay and admission fields, blocker codes, locks, gates, approvals,
> certificates and pipeline language must remain in the non-submission audit archive.

## Status and scope

The bridge is a diagnostic, non-integrated boundary between independently derived native
SUMO result receipts and a future candidate-versus-strongest-baseline compute-environment
sensitivity analysis. Its implementation is
`src/cascade_pinn/sumo/method_pair_bridge.py`, and its exact policy is pinned by
`configs/environments/sumo_method_pair_bridge_contract_v0.1.json`.

The bridge:

- does not import TraCI, start SUMO, submit a server job or authorize any SUMO execution;
- re-derives each native SUMO receipt from the complete supplied
  `SumoNativeResultEvidence` rather than accepting a caller-reported scalar;
- can report diagnostic byte and cross-source consistency only;
- is not consumed by the v0.4 method-pair verifier;
- cannot grant model-selection eligibility, formal admission or scientific inference; and
- does not implement a PINN-native result or work-count adapter.

Accordingly, `diagnostic_bridge_replay_passed=true` or
`diagnostic_bridge_bundle_replay_passed=true` means only that the supplied bounded evidence
is internally consistent under this diagnostic contract. Every execution and bundle keeps
`authorizes_sumo_execution=false`, `selection_eligible=false`,
`formal_admission=false` and `scientific_inference_supported=false`. Native feasibility or
selection eligibility is retained in explicitly named diagnostic fields, but it cannot
promote any bridge-level status.

## Road-traffic meaning of network

In this work, *network* means an urban road-transportation network: road nodes, links,
lanes, movements, intersections, traffic signals, vehicles, routes, traffic demand and
extreme traffic events. It does not mean a computer network. This bridge has no role in
computer-network security, cyberattack analysis, vulnerability exploitation or penetration
testing.

The bridge audits numerical sensitivity of urban traffic-signal-control simulation results
to compute environments. A compute-environment contrast is not a real-world traffic
intervention and is not a causal difference-in-differences design.

## Raw evidence and trust boundary

One `SumoMethodPairExecutionEvidence` contains exact bytes for:

1. one canonical execution-binding record;
2. one canonical compute-environment projection record;
3. one retained v0.3 workload receipt;
4. one canonical v0.3 work-count receipt; and
5. one complete `SumoNativeResultEvidence` bundle.

The execution binding fixes the analysis, family, contrast, traffic scientific cell,
scientific unit, parent event cluster, city, seed, method role, method identity, environment
role, logical environment, source commit, finite simulation grid, fixed-work count, primary
metric, scientific-design identity, scientific-unit raw identity and the raw identities of
the road network, demand, extreme-event scenario and simulation protocol. It also fixes the
expected run authority, scientific-input manifest, SUMO binary, SUMO semantic version,
canonical SUMO command line and output namespace.

The native run authority and source-output manifest must repeat the bound run, source,
input, runtime, SUMO, namespace and time-grid identities. The bridge invokes the native
result adapter again, checks the complete native artifact hash map and retains every atomic
cross-source replay flag.

This is not a production v0.3 raw replay. The bridge parses and cross-checks the supplied
compute projection and work-count receipt, but it does not invoke the production v0.3
compute-environment verifier, replay the complete v0.3 workload evidence, or replay the raw
v0.3 work-count trace. It therefore always reports
`upstream_v03_compute_raw_replay_performed_by_bridge=false`. The upstream environment-report
identity and upstream reason codes are retained rather than upgraded. Because current v0.3
evidence is not formally admitted and the bridge does not replay it, the projected upstream
formal-admission field must remain false.

## Four-run traffic comparison block

For each declared scientific cell, the supplied roster must contain exactly the Cartesian
product:

| Compute-environment role | Candidate | Strongest baseline |
| --- | --- | --- |
| Reference | one distinct retained run | one distinct retained run |
| Target | one distinct retained run | one distinct retained run |

The composite evidence key is `(method_role, execution_id)`. Run-authority hashes, output
namespace identities, process identities, process-nonce commitments and run ids must be
globally unique; retained v0.3 workload-receipt byte identities must also be unique. The
complete evidence set must equal the supplied roster, whose canonical
order is family, contrast, scientific cell, environment role, method role and execution id.
The diagnostic implementation bounds the supplied roster at 4,096 execution records.
It caps the aggregate in-memory native artifacts for one execution at 512 MiB and the
complete bundle's supplied raw evidence at 1 GiB.

All four runs in one block must have identical values for the bound traffic design and
analysis fields, including:

- analysis, family, contrast and environment-contrast type;
- scientific cell, scientific unit, parent event cluster, city and seed;
- scientific-design record and scientific-unit raw identity;
- road-traffic network, traffic demand, extreme-event scenario and simulation protocol;
- source commit, primary metric definition, fixed-work unit and full finite time grid; and
- the preregistered changed compute-factor axes.

Across the complete bundle, the analysis, scientific-design record, simulation protocol,
source commit, v0.3 environment contract, primary metric, fixed work and full time grid are
also invariant. A scientific unit cannot change its road-network, traffic-demand,
extreme-event, parent-cluster or city identity between repeats or environment families.

Within each method role, the method id, method-configuration identity, budget-specification
identity and expected scientific-input-manifest identity must remain constant across the
complete bundle. The
candidate and strongest-baseline method ids and method-configuration identities must differ.

Within one environment role, candidate and baseline must have the same stable
compute-environment comparability projection and the same SUMO binary and semantic version.
That environment projection must remain constant across all scientific cells in the same
family and contrast. A logical environment id cannot change its identity between cells.

The hashes of the road network, demand, event scenario, protocol and scientific unit are
exact-byte identity bindings. They are not proof that two differently represented traffic
inputs are semantically independent or different. The bridge detects reuse of one exact raw
scientific-unit identity under two unit ids, but it does not establish domain-semantic unit
independence.

The bridge does not yet compute candidate-minus-baseline method effects, method-by-compute-
environment interactions, same-host stability statistics or equivalence intervals. These
remain downstream analyses after the evidence and sampling prerequisites are closed.

## Fixed simulation horizon and work count

The scientific work unit for this SUMO bridge is exactly `simulation_steps`. Wall-clock
duration is telemetry and cannot replace fixed simulation work.

Every execution binding must satisfy

```text
terminal_time_ms > start_time_ms
(terminal_time_ms - start_time_ms) mod step_length_ms = 0
expected_simulation_step_count
  = (terminal_time_ms - start_time_ms) / step_length_ms
```

The same `start_time_ms`, `terminal_time_ms`, `step_length_ms` and expected step count are
required across all four runs. This equality is necessary because the primary quantity uses
terminal-time censoring; equal step counts with different start times, terminal times or
step lengths would define different traffic estimands.

For each run, the bridge also requires exact equality among:

```text
binding expected simulation-step count
= native manifest expected successful simulation-step count
= native replayed successful no-argument simulationStep count
= retained v0.3 declared simulation-step count
```

The native adapter independently replays the bounded sequence of no-argument
`traci.simulationStep()` calls and the corresponding time getters. Target-time stepping,
missing or extra steps, time gaps and a step after the terminal boundary are not valid
substitutes.

## Exact primary traffic metric

The only primary efficiency crosswalk is
`planned_demand_finite_horizon_system_time_lower_bound_sum_ms`, with
`LOWER_IS_BETTER` direction, integer-millisecond unit, denominator one and the identity
transformation `IDENTITY_EXACT_INTEGER_RATIONAL`.

It covers every planned vehicle. A successfully arrived vehicle contributes arrival time
minus planned departure time. A vehicle that remains active or pending, or is removed
without successful arrival, contributes terminal time minus planned departure time. The
quantity is therefore a lower bound on successful-service system time under a fixed finite
horizon; it must not be described as completed-demand system time.

The bridge preserves the exact integer numerator and does not convert it to binary64,
seconds, a completed-vehicle average or a per-vehicle normalization. All other native metric
records remain visible. Departed-only tripinfo duration, time-loss, waiting and depart-delay
sums remain descriptive and are not substitutes for the primary metric.

Native feasibility is kept separate from metric derivation. Collision, emergency-stop,
emergency-braking and teleport evidence is retained. A coherent nonzero constraint outcome
is not deleted, but the corresponding native primary comparison eligibility is false. At
the four-run level, all four native outcomes must be feasible for the diagnostic joint-
feasibility flag to be true; constraint violations are aggregated by run. Regardless of
native feasibility, bridge-level and four-run selection eligibility remain false.

## Seven-axis compute-environment audit

Every canonical compute-environment projection carries these seven factor identities:

1. physical hardware;
2. firmware and driver stack;
3. operating-system kernel;
4. interpreter runtime;
5. SUMO and TraCI runtime;
6. scientific libraries; and
7. numerical policy.

The runtime-equivalence identity is recomputed from the complete ordered seven-axis map.
The stable candidate/baseline comparability projection also includes the logical environment
id, physical-instance identity, CPU-set identity, visible-device-set identity,
selected-device identity, v0.3 environment-contract identity and workload-exposed resource
and firmware classes.

Allocation identity, launcher-placement receipt, PRE/POST receipt identities, process
identity, process-nonce commitment and run id are retained for execution audit but are not
treated as causal compute-factor axes. Candidate and baseline may be distinct processes and
runs; their stable environment and placement projection must nevertheless match within an
environment role.

Equality of configuration records does not prove bitwise or scientific numerical
equivalence. Different-machine results are not pooled before a downstream paired
method-by-environment interaction and equivalence analysis. A seed fixes a stochastic input
but does not prove compute-environment invariance.

The current bridge covers `SUMO_TRAFFIC_SIMULATION` only. PINN training and prediction need
their own native optimizer, checkpoint, prediction and metric-derivation replay. Until that
adapter exists, this SUMO bridge cannot support a claim about PINN reproducibility across
machines.

## Allowed environment contrasts

The observed seven-axis changes must equal the preregistered changes, and the host and
placement relationship must satisfy the declared contrast:

- `SAME_HOST_REPEAT`: the same physical instance, no factor-axis change and identical CPU,
  visible-device and selected-device placement;
- `SAME_HOST_SUMO_VERSION`: the same physical instance and placement, with only the SUMO/
  TraCI axis changed; the SUMO semantic version must actually differ;
- `CROSS_HOST_COMMON_RUNTIME`: different physical instances with no seven-axis change;
- `CROSS_HOST_HARDWARE_STACK_BUNDLE`: different physical instances, with physical hardware
  changed and firmware/driver optionally changed; and
- `MULTI_AXIS_ROBUSTNESS`: at least two preregistered and observed factor-axis changes.

Reference and target must use different logical environment ids. Resource-class drift may
not be hidden outside the physical-hardware axis, firmware-class drift may not be hidden
outside the firmware/driver axis, and SUMO binary/version drift may not be hidden outside
the SUMO/TraCI axis.

These are compute-environment sensitivity categories, not independent samples of cities,
traffic events or road networks.

## Sampling hierarchy and scientific sample size

The scientific unit is the declared road-traffic unit, nested in one parent event cluster
and one city. A parent event cluster must remain nested in one city. The bundle must bind one
scientific-design record, one stable raw identity per scientific unit and one unambiguous
scientific-cell mapping. The same exact raw scientific-unit identity cannot be relabelled as
two units.

Seeds are algorithmic repeats within a traffic scientific unit. The bridge reports their
per-unit roster, but seeds are not scientific replicates. Compute environments, physical
machines, candidate/baseline roles, executions, vehicles, routes, lanes, time steps and
native output records are also not scientific replicates.

Consequently:

- `raw_execution_count` counts retained executions, not scientific sample size;
- `environment_count` counts audited compute conditions, not scientific units;
- `descriptive_roster_counts.environment_interaction_cell_count` and
  `descriptive_roster_counts.scientific_cell_count` count paired diagnostic
  cells, not independent road-traffic samples; and
- `scientific_unit_count` cannot by itself support formal inference because parent-cluster
  independence and domain-semantic unit independence remain unestablished.

Adding another machine or environment comparison must not increase the number of traffic
scientific units. Cross-machine observations stay stratified by environment and family;
they cannot be concatenated with seeds or pooled as additional observations.

## Remaining blockers

The bridge deliberately retains the following limitations:

- it does not perform the production v0.3 compute-environment raw replay;
- it does not perform the complete v0.3 workload and work-count-trace raw replay;
- the supplied expected roster is not an externally immutable, pre-execution roster;
- trusted launcher issuance and failed-run omission prevention are not established;
- external pre-execution authority chronology is not established;
- shared traffic-input hashes bind bytes but do not establish semantic equality or
  independence;
- the v0.4 method-pair verifier does not consume the diagnostic projection;
- a PINN-native adapter is not implemented;
- parent-cluster sampling independence is not established; and
- scientific inference is not implemented.

An internally consistent authority, binding and roster supplied together after outcomes are
known cannot substitute for an externally frozen execution roster. Likewise, the bridge's
complete-set comparison proves completeness only relative to the supplied roster; it cannot
prove that a failed run or traffic cell was omitted before that roster was presented.

No bridge output is eligible for manuscript inference until these prerequisites are closed
by independent upstream evidence and the versioned downstream integration.

## Publication-language separation

This file and its machine-readable companions are non-submission audit material. Internal
terms such as version, contract, blocker, hash, binding, roster, replay, admission, lock,
gate, approval, certificate and pipeline must not enter the manuscript or Supplementary
Information.

Any future submission text must instead use the scientific vocabulary of urban road-network
traffic-signal control, traffic-system simulation, compute-environment sensitivity,
finite-horizon system time, extreme-event traffic-system resilience and PINN modelling. It
may describe only methods, evidence and conclusions actually supported after the remaining
prerequisites are closed.
