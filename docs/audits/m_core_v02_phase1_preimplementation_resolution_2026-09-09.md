# M-Core v0.2 Phase 1 preimplementation resolution

## Authority and scope

This internal document resolves contradictions and open implementation choices
in the result-informed M-Core v0.2 development design before any v0.2 traffic
simulation is dispatched. It concerns an urban **road traffic network** only.
It is a non-submission reproducibility record and does not authorize empirical,
causal, field-control or publication claims.

Status: `DESIGN_RESOLUTION_COMPLETE_EXECUTION_HELD`.

The v0.1 dual-CPU outcome was read before this resolution. Consequently, v0.2
is development, not prospective confirmation. A later confirmatory study must
use a new outcome-unread scenario partition frozen before results are accessed.

## Resolved scientific contradictions

### Nominal topology versus an event-induced effective graph

The matched topology label is defined by the nominal alpha-conditioned
positive-capacity movement graph:

- `MATCHED_RETURN_OFF` uses `alpha=0`; its nominal positive-capacity graph is
  acyclic and its paired bypass movement is active.
- `MATCHED_RETURN_ON` uses `alpha=1`; its nominal positive-capacity graph
  contains the declared return cycle and its paired return movement is active.

The validator must separately reconstruct the time-varying effective movement
graph after event and signal factors are applied. A full loss on the return
movement may temporarily remove the effective cycle. That is a retained event
consequence, not a topology-identity failure. A report may describe nominal
feedback availability and effective feedback availability separately, but may
not claim that the effective graph remains cyclic at every step.

### External queue timing

The explicit external-source queue is moved into Phase 1. It is required before
the first v0.2 simulation because the output cube already includes an external
queue/cumulative-flow coordinate and because admitted flow alone cannot measure
unserved arrivals.

For each source and conserved class, the implementation must retain arrivals,
step-start availability, admissions and queue state, and an audit independent
of the principal solver ledger must verify

`Delta(network mass + external queue) = dt * (external arrivals - external sink discharge)`.

No total-delay label is allowed without the separately defined clearance and
censoring conditions.

### Union graph, signal support and acyclicity

Both matched arms use the synchronous road-network CTM. The existing
link-endpoint `require_acyclic` switch is not used to classify the union graph,
because the union graph contains the dormant return structure in both arms.
Topology is instead validated on the nominal positive-capacity movement graph.

Before execution, the signal adapter must support a fixed union conflict graph
and phase identity while projecting grants only to active positive-turning,
positive-capacity movements. It must reject:

- positive turning flow to a zero-capacity movement;
- a dormant movement factor broadcast onto another movement;
- different phase-membership signatures for the return and bypass pair; and
- any change in the shared branch action-budget coordinate between arms.

Until this union-to-active projection is implemented and tested, execution is
held.

### Spatial mass weights

Every synthetic matched-network road link has a frozen effective
`lane_count=1`. The value must be explicit in the machine contract even though
it is numerically neutral in this development network. All cell mass and
density-space quadrature use `cell_length * lane_count`. A later calibrated
network must use its separately frozen lane counts and cannot inherit this
synthetic convention silently.

## Result-neutral roster resolution

The Phase 1 roster is stored in normalized relational form rather than
pre-expanding more than half a million result rows. Its manifest binds ordered
files for logical rows, canonical scenarios, execution rows, all 192
measurement definitions and the empty primary-result template. The validator
must independently reconstruct every table and the declared Cartesian-product
key count.

### Logical and canonical counts

The capacity-event matrix contains exactly 936 logical rows:

- 216 `NOT_APPLICABLE` rows: a positive loss assigned to the alpha-endpoint
  movement with zero nominal baseline capacity;
- 72 `DEGENERATE` zero-dose aliases; and
- 648 `UNRESOLVED` positive-dose executable rows.

The zero-dose rule takes precedence over the dormant-movement rule. Thus a
zero-dose row labelled with a dormant location remains a degenerate no-event
alias, not `NOT_APPLICABLE`. Twelve location/recovery zero rows within each
topology/base-state stratum alias one separate canonical no-event parent. The
capacity matrix therefore has 654 canonical scenarios: 6 no-event parents and
648 positive-dose scenarios.

The initial-state matrix contains exactly 336 logical rows:

- 48 `DEGENERATE` zero-amplitude aliases; and
- 288 `UNRESOLVED` positive-amplitude rows.

Four zero-amplitude direction rows within each
topology/base-state/event-context stratum alias one separate canonical parent.
The matrix therefore has 300 canonical scenarios: 12 zero parents and 288
positive-amplitude scenarios. Canonical parents are never deduplicated across
perturbation families merely because two model inputs might be numerically
equal.

The combined normalized roster has 1,272 logical rows and 954 canonical
scenarios. Its logical states are exactly 216 `NOT_APPLICABLE`, 120
`DEGENERATE`, 936 `UNRESOLVED`, zero `PASS` and zero `ERROR` before execution.

### Solver-grid and sentinel counts

All 954 canonical scenarios are scheduled on G0, G1 and G2, giving 2,862
matched-network execution rows. G3 selection uses the complete SHA-256 digest
of the ASCII string

`MCORE02|PHASE1|G3|<canonical_scenario_id>`.

Rows are ordered by digest bytes and then by canonical scenario ID to resolve
the theoretical hash-collision case. The first `floor(954 / 10) = 95` IDs are
selected. This rule is result-blind but does not make G3 rows scientific
replicates. The 26 legacy-context rows use G0 and remain
`DESCRIPTIVE_CONFOUNDED_CONTEXT`.

The exact pre-execution count is therefore 2,983 rows:

- 2,862 matched-network G0--G2 rows;
- 95 matched-network G3 sentinels; and
- 26 legacy G0 rows.

Every executable row begins as `UNRESOLVED`. Source snapshot, source archive,
host, admitted runtime and attempt fields remain explicitly null in the design
bundle. A null dispatch field is a hard execution hold, not permission to infer
or fill a value. A later dispatch materialization must bind all of them without
changing scientific axes or overwriting the design bundle.

## Measurement definitions

The 192 definitions are the exact cross-product of:

- state coordinates: `normalized_density`, `remaining_storage`,
  `movement_demand_capacity_flow`, and
  `external_queue_cumulative_flow`;
- norms: `L1`, `L2`, and `Linf`;
- active sets: `upstream_causal_cone_excluding_direct_event_movement`,
  `direct_event_road`, `feedback_loop`, and `all_road_cells`; and
- horizons: H1, H2, H4 and H8 free-flow link-travel-time units after onset.

The development primary definition is frozen as normalized density, L2,
upstream causal cone excluding the directly perturbed movement, and H4. It is
one finite-library directional-response definition, not a universal stability
criterion.

The exact empty result-key count is `2,983 * 192 = 572,736`; those keys are
represented by a manifest-bound Cartesian-product rule. The materialized empty
primary template has 2,983 rows and contains no outcome values.

The exact internal vector layout for the three supporting composite state
coordinates remains an execution blocker. It must be frozen with movement
order, capacity scale, cumulative-flow order, units and active-set projection
before simulation. It may not be chosen after reading v0.2 outcomes.

## Event timing used for implementation development

The roster freezes event onset at 2 free-flow link-travel-time units and the
full-loss plateau through time 4. Recovery profiles are:

- `abrupt`: full restoration at time 4;
- `short_linear`: linear restoration over `[4,5]`; and
- `long_linear`: linear restoration over `[4,8]`.

H1, H2, H4 and H8 end at times 3, 4, 6 and 10 respectively. All grids must
place these boundaries exactly. The fixed capacity-event context used in the
initial-state matrix is a primary-exit loss of 0.50 with `short_linear`
recovery. This timing remains in model travel-time units until a physical
calibration is independently established.

## Remaining execution holds

No v0.2 traffic simulation may be dispatched until all of the following are
machine-defined and tested:

1. the matched union road network and union-to-active signal projection;
2. base-state density vectors and every feasible initial-state direction,
   including the exact mass-preserving construction;
3. all four output-coordinate layouts and their unit/normalization rules;
4. the explicit external queue and independent augmented ledger;
5. result-blind balanced shard and 5% cross-runtime sentinel materialization;
6. complete source/archive/runtime/thread/host binding; and
7. an execution receiver that retains every error and retry as a new attempt.

Closing these holds authorizes only result-informed software-model development.
It does not by itself authorize confirmatory inference or a Nature-family
submission-readiness claim.
