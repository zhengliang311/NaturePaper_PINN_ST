# M-Core v0.2 matched network, queue and coordinate implementation audit

## Scope and decision

This is a non-submission reproducibility and software-assurance record for the
synthetic urban road traffic network study. It contains internal version,
hold, gate, pipeline and review language and must not be copied into the
manuscript or Supplementary Information.

Status: `MATCHED_NETWORK_QUEUE_BASE_AND_COORDINATE_CONTRACTS_IMPLEMENTED_EXECUTION_HELD`.

The matched fixed-union road network, its union signal-projection primitive,
the step-coupled external-source queue runner, the result-neutral base-state
and initial-direction contract, and the paired output-coordinate contract are
implemented. No M-Core v0.2 road-traffic research simulation was run locally
or on a server for this milestone, and no M-Core v0.2 outcome was generated or
inspected to select these contracts. The matched-network redesign nevertheless
remains explicitly result-informed development because earlier development
evidence motivated it. This milestone is software construction and
falsification only; it does not establish a scientific result or authorize a
research campaign.

## Byte-bound identities

The implementation binds the following configuration bytes:

| Contract | Configuration | SHA-256 |
| --- | --- | --- |
| Matched fixed-union road network | `configs/mechanisms/m_core_matched_union_network_development_v0.2.json` | `0a15fe59be1f7626ff6322ef8cc5b6cb262fd67c986d0034f043cf92d79ac957` |
| Base states and initial directions | `configs/mechanisms/m_core_v02_base_states.json` | `83483d552ea0cfdd44d9ac0542e820e77ffe9541bc6bae1b18a2c6725ec5db02` |
| Phase 1 prospective roster | `configs/mechanisms/m_core_phase1_roster_development_v0.2.json` | `b3a43a0ef778c9d7c90d738a5e2df5808097b850e8b04817f9ec64b8aaa25d23` |
| Output coordinates and paired responses | `configs/mechanisms/m_core_v02_output_coordinates.json` | `de394e244abd2aa480bda4feb1a2900e7f8f27b061f8decc288a17e46502aed0` |

The output-coordinate loader verifies the actual matched-network and Phase 1
roster files against their declared digests. A digest detects byte drift; it
is not an authenticity certificate, an execution receipt or scientific
evidence.

## Matched fixed-union road network

The construction fixes one ordered five-link urban road network:
`SOURCE`, `TRUNK`, `FEEDBACK_RETURN`, `MATCHED_BYPASS` and `PRIMARY_EXIT`.
Junction A is an equal-priority normalized merge from `SOURCE` and
`FEEDBACK_RETURN` into `TRUNK`. Junction B is a three-channel partial-FIFO
diverge from `TRUNK`. Its identity-only mutual-restriction intervals are an
uncalibrated modeling abstraction, not a statement about observed lane-use or
cross-channel blocking.

The OFF and ON arms retain the same union identity. In OFF, the feedback-return
branch is dormant and the matched bypass is active; in ON, the matched bypass
is dormant and the feedback-return branch is active. The branch turning
fraction and nominal branch capacity are moved together, while the primary
exit and all non-branch parameters remain fixed. Junction B uses a static
three-movement membership and a shared branch-action coordinate, so the
dormant return or bypass movement remains exact positive zero and cannot
inherit another movement's action grant by broadcasting.

The nominal positive-capacity road graph is separated from the time-varying
effective graph. A full event loss on an active return movement may therefore
remove the effective feedback cycle without changing the nominal union
identity. Construction probes use fixed grants only to validate identity. The
conflict graph, phase timing, request stream and per-step grants are not yet an
executable traffic-signal plan, and the execution factors fail closed.

The geometry, triangular fundamental diagram and G0--G3 solver-grid identities
are normalized and uncalibrated. The ON nominal trunk load is exactly its
normalized capacity, not a strictly subcritical operating point. The partial-
FIFO restriction abstraction and this critical ON operating point each require
a separately frozen sensitivity companion before mechanism-level
interpretation.

## Step-coupled queued network runner

`src/cascade_pinn/physics/queued_network.py` closes the earlier post-hoc queue
gap for exactly one source and one aggregate conserved vehicle class. At every
network step it computes

`available[t] = Q[t] / dt + arrival[t]`,

passes that rate to the source link as demand, retains the realized source-link
inflow as admitted flow, advances the synchronous road-network CTM, and then
updates

`Q[t+1] = dt * (available[t] - admitted[t])`.

Backlog can therefore be released in later steps and cannot be reconstructed
only after the network run. The result retains the road-density history,
source availability and admission histories, external queues, sink discharge,
node-flow evidence, solver mass ledger and an independently reconstructed
network-plus-queue augmented mass ledger. Ordered road/source/class/sink
identities and retained numerical evidence enter the binding digest.

Network construction and nested evidence are detached into immutable exact
binary64 observations. Mapping keys and values are observed once, duplicate or
reordered identities fail closed, and the topology is recomputed rather than
trusted from a supplied flag. This guards the software record against mutable
mapping aliases and forged cached topology. It does not make a Python callable
source authentic: signal and boundary-source identities still require an
immutable experiment configuration and execution receipt.

The current runner keeps one node-flow record for each of the N step intervals.
The output contract requires movement demand, effective capacity and realized
flow at all N+1 boundaries. That boundary diagnostic and its exact
effective-capacity definition remain an execution hold.

## Result-neutral base states and directions

The base-state contract fixes three G0 states: `FREE`, `NEAR_CRITICAL` and
`QUEUED_BUT_FEASIBLE`. It also fixes four direction templates:
`UPSTREAM_BUMP`, `DOWNSTREAM_BUMP`, `MASS_PRESERVING_UPSTREAM_SHIFT` and
`NEAR_SPILLBACK_WAVE_PACKET`. The Phase 1 positive epsilon labels and the
G0--G3 refinement identities are bound to construction.

Base states and directions are expanded directly from their exact immutable
configuration observations. Feasibility, support, shape, road order, density
bounds and direction semantics are reconstructed whenever an object is
validated. The alpha-conditioned dormant return or bypass road remains at
exact zero density. Direct dataclass construction, mapping substitution and
array recovery cannot bypass those checks.

These arrays are prospective numerical inputs. Their labels are not empirical
traffic regimes, independent samples or evidence that a perturbation is
physically representative of a city.

## Output-coordinate and paired-response contract

The output contract fixes four heterogeneous coordinate families and never
mixes their physical quantities before within-block normalization:

1. normalized road density;
2. remaining road storage, with native-cell mass aggregated to G0 and total
   network storage retained separately;
3. movement demand, effective capacity and realized flow in the fixed union
   movement order; and
4. external queue, cumulative admitted flow and cumulative discharged flow.

The conserved class identity is uniformly
`AGGREGATE_VEHICLE_CLASS`; the shorter label `AGGREGATE` is not used as a
machine identity.

The contract fixes G0 aggregation, active-road projections, receiving-road
movement projections, G0--G3 boundary grids, H1/H2/H4/H8 windows and boundary
trapezoidal quadrature. Dormant road density, dormant movement demand/capacity/
flow, and ON-arm matched-bypass discharge must remain exact zero. Dormant-road
remaining storage must equal jam storage. Cumulative admitted and discharged
flows are reset to exact positive zero at event onset `t = 2`.

Movement demand, effective capacity and realized flow cannot exceed their
positive union reference scales; realized flow cannot exceed either demand or
effective capacity. All movement trajectories require N+1 boundary records.
The absolute binary64 comparison tolerance is byte-frozen at `1e-14`, with no
relative tolerance, and is restricted to the declared movement inequalities
and remaining-storage realizability envelopes. It is not a scientific
acceptance threshold.
The exact runner-side meaning of effective capacity is deliberately held until
the signal and event factors are bound.

A response is not the norm of one raw trajectory. The only public paired path
retains the exact reference and perturbed coordinate extractions and
reconstructs the signed response as

`perturbed coordinate trajectory - paired reference coordinate trajectory`.

Coordinate identity, active-set identity, active-road projection, boundary
times, block order, scales and spatial weights must match. Pairing identifiers
are retained, but parent-pair, base-state, grid, runtime, source-archive,
repeat and attempt authenticity still require runner binding. The directional
ratio API derives zero-dose and structural-not-applicable classifications from
the contract and computes an applicable numerator only from a validated paired
response. An arbitrary numeric norm cannot be injected as an output response.

## Adversarial counterexamples closed

Independent adversarial review initially identified high-priority software
counterexamples. The implementation and regression tests now close each of the
following paths:

- treating a norm of a raw coordinate as a paired response;
- beginning cumulative admission or discharge from a nonzero value at the
  event origin;
- carrying nonzero demand, capacity or flow in a dormant union movement;
- forging coordinate disposition or extraction objects by direct construction;
- applying structural-not-applicable classification before the zero-dose
  degeneracy;
- allowing realized flow above demand or capacity, or any movement block above
  its frozen nominal reference scale;
- accepting nonzero dormant-link density/storage or dormant-sink discharge;
- invoking hostile equality or hash behavior before validating exact runtime
  types and ordered identities; and
- accepting an arbitrary numeric output norm in a scheduled-capacity ratio;
- accepting a zero-dose response whose boundary times disagree with its
  declared output horizon;
- accepting an impossible retained full-network storage total outside the
  selected-road plus unselected-road realizability envelope, including the
  known jam-storage contribution of an unselected dormant road;
- skipping norm-identifier validation for structurally absent responses or
  accepting a non-exact `H4` denominator identity in a directly constructed
  directional-ratio object; and
- treating a subnormal but nonzero response as an exact zero-dose response
  after its L1 or L2 norm underflows to zero. Zero-dose response evidence is
  now checked elementwise for exact positive zero.

These closures establish only that the tested counterexamples fail closed.
They do not validate the traffic model against observations and do not convert
software tests into scientific evidence.

## Verification completed

The focused matched-union and signal-projection validation passed 125 tests.
The queued-network review passed 39 focused tests and 279 related traffic-
physics tests. The base-state review passed 408 relevant tests. The current
output-coordinate suite passed 38 tests with warnings treated as errors. Ruff,
format and bytecode-compilation checks passed for the reviewed implementation
files at their respective review points.

After integration, the five-file batch-focused selection passed 610 tests,
the complete `tests/mechanisms` directory passed 610 tests, and the complete
`tests/physics` directory passed 470 tests, all with warnings treated as
errors. These selections overlap substantially.

The test sets can overlap and their counts must not be summed as independent
observations. They are software verification cases, not traffic experiments,
scientific samples, stochastic repeats or evidence of a mechanism effect.
No cross-machine numerical validation was run for this milestone.

## Remaining blockers before research execution

Research execution, including server dispatch, remains held until all of the
following are implemented, byte-bound and independently revalidated:

1. an executable union-aware traffic-signal conflict/phase/timing plan,
   request stream and per-step action grants, plus its matched-union runner
   binding;
2. N+1 movement boundary diagnostics and a frozen mathematical definition of
   effective movement capacity consistent with signal and event factors;
3. raw reference/perturbation pairing bound to the prospective parent pair,
   base state, initial direction and epsilon, solver grid, runtime, source
   archive, repeat and attempt;
4. a frozen partial-FIFO restriction sensitivity companion;
5. a strictly subcritical ON operating-point sensitivity companion;
6. result-blind balanced shards, cross-runtime sentinels, immutable source
   archive, failure-preserving receiver and complete host/runtime bindings; and
7. proportionate cross-machine replay establishing whether platform or
   numerical-stack differences affect retained traffic trajectories and
   diagnostics.

Until these holds close, the implemented objects are construction and local
software-verification artifacts only. Nothing in this record establishes an
empirical effect, causal feedback-cycle effect, traffic-signal-control
resilience effect, operational safety, field effectiveness or Nature-family
publication readiness.
