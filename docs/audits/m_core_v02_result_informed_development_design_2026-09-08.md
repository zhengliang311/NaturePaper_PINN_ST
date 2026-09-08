# M-Core v0.2 result-informed development design audit

## Document authority and non-submission boundary

This document is an internal, non-submission scientific-design audit for the
urban **road traffic network** project. In this document, "network" always
means a road transportation network; it never means a computer or
communications network.

Status: `RESULT_INFORMED_DEVELOPMENT`.

Implementation note (2026-09-09): the preimplementation resolution in
`m_core_v02_phase1_preimplementation_resolution_2026-09-09.md` is controlling
where it narrows or corrects this design. In particular, it distinguishes the
nominal alpha-conditioned movement graph from the time-varying effective graph,
moves the explicit external-source queue into Phase 1, freezes unit effective
lane counts for the synthetic development network, and corrects the later
independent-replay denominator. Execution remains held until the union-to-active
signal projection and the remaining machine definitions pass validation.

This design was written after inspection and execution of the M-Core v0.1
development implementation. It is therefore not preregistered and must never
be described retrospectively as preregistered, prospective, externally
registered, or independent of v0.1 results. It is not a G5F freeze, a gate
decision, empirical evidence, a causal result, a field-safety assessment, or a
publication-ready method. Internal version, lock, hash, approval and gate
language in this file belongs only to the non-submission audit archive and
must not be copied into a manuscript as if it were scientific evidence.

Any later confirmatory M-Core exercise requires a new version, a complete
result-neutral roster, an independent locked scenario partition not inspected
during v0.1/v0.2 development, and a freeze before those outcomes are read.

## Sources reviewed

The design follows the scientific constraints in:

- section 5 of
  `极端扰动下城市路网级联_机制-物理智能测量双核心科学研究方案_v2.2.md`;
- SOP v2.2 G5;
- `configs/mechanisms/amplification_viability_contract.yaml`;
- the frozen T1 v8 specification and implementation; and
- the uncommitted M-Core v0.1 configuration, implementation, tests and runner
  present on 2026-09-08.

The machine contract remains `DRAFT_NOT_FROZEN` with material `TBD` fields.
This audit does not fill those fields by authority and does not authorize G5F.

## What v0.1 does and does not establish

M-Core v0.1 is an uncalibrated, deterministic software-model falsification
exercise. It has no physical mapping from one model-time unit to seconds or
minutes. Its scheduled simulation matrix contains two T1 topology contexts and
five capacity-loss levels, for 10 simulations. Its measurement cube combines
three active sets, three norms, two observation strides and four time windows,
for 720 scheduled measurements.

The useful properties of v0.1 are narrow but real:

- the event and reference schedules are paired;
- the perturbation is mechanically reconstructed from the schedules;
- zero dose and failures are retained;
- state scaling, norm, active set, horizon and observation-grid choices are
  visible rather than hidden; and
- the report explicitly rejects empirical, causal, field-control,
  cycle-effect and publication-readiness claims.

The limits are decisive:

1. Only one perturbation direction is exercised: capacity loss on the
   `trunk -> primary_sink` movement. Event position, recovery family and
   initial-state directions are not searched as components of the augmented
   input.
2. For a scheduled direction the implementation computes a finite ratio. It
   does not optimize over the frozen feasible perturbation family. The result
   is therefore a scheduled directional gain, denoted in this audit by
   `A_grid`, and at most a lower bound on the mathematical supremum
   \(A^{on}_{H,\epsilon}\).
3. The positive epsilon set `[0.125, 0.25, 0.5, 1.0]` is too sparse to locate
   activity-set switches, a narrow nonlinear response or a dose threshold.
4. Observation strides 1 and 2 resample one numerical solution. They do not
   refine `dx` or `dt` and are not solver-grid convergence evidence.
5. The reported boundary burden is based on source admission. No explicit
   external source queue is accumulated, so the quantity is not total delay
   and is not a complete unserved-demand endpoint.
6. Feedback viability is not implemented. The existing viability helper
   classifies supplied bounds but does not construct a policy, uncertainty
   set, information filtration, safe set, lower certificate or upper
   certificate.
7. The T1 DAG/CYCLE contrast is structurally confounded. In the DAG arm the
   branch becomes an external sink and node `a` is a one-to-one junction. In
   the CYCLE arm the branch returns to node `a`, which becomes a priority
   merge. Boundary structure, junction structure and feedback change together.

### Interpretation of the currently observed `A < 1`

The local working-tree software-validation trace inspected for this design
produced values below one for every scheduled nondegenerate measurement. It was
generated while exercising the deterministic report validator, not as an
authorized scientific experiment; a server execution from a committed source
archive remains required. Under the single predeclared primary definition, the
trace range was approximately `0.0122--0.0412`; the maximum anywhere in the
scheduled sensitivity cube was approximately `0.1259`. These values are
recorded only to disclose why this document is result-informed. They are not
confirmatory results and are not a submission claim.

The honest interpretation is:

> No gain at or above one was detected among the v0.1 scheduled directions,
> under the v0.1 scaling, state coordinate, active sets, norms and finite
> horizons in the uncalibrated T1 software model.

It is impermissible to infer that road traffic networks do not amplify, that a
cascade has been disproved, or that the model is stable in a general sense.
The candidate set is not the full feasible set, a certified upper bound on the
supremum is absent, the topology contrast is confounded, and `A=1` has no
universal phase-transition meaning.

It is also impermissible to change the input scale, output scale, state
coordinate, active set, norm or horizon after seeing v0.1 merely to obtain a
value above one. The magnitude and the threshold comparison depend on those
choices. A new scale or measurement definition is a new estimand and must
retain the old result beside it. If the future frozen primary definition
continues to give `A<1`, the study must report attenuation or finite response,
not tune its way to amplification.

## Choice of the joint boundary

For v0.2 development, the recommended joint object is the two-dimensional
frontier `(A, m)`, where `A` is finite-amplitude response and `m` is the
non-anticipating feedback-viability margin.

This choice is preferable to the other currently allowed candidates because:

- a calibrated collapse-risk object would require independent empirical
  outcomes, calibration partitions and a probability model that do not yet
  exist;
- Brier or log scores cannot validate a deterministic synthetic frontier;
- a single critical dose presupposes a stable one-dimensional dose path and a
  crossing that v0.1 has not shown; and
- the `(A,m)` plane preserves amplification and controllability as separate
  quantities, including high-response/viable, high-response/nonviable,
  low-response/viable, low-response/nonviable and unresolved cases.

Before a later G5F, a machine-readable contract must state whether each `A` is
a finite-library maximum, an optimization lower bound or a certified interval;
must define frontier distance and dominance; and must retain uncertainty when
either `A` or `m` is unresolved. v0.2 may develop those rules but cannot claim
that they were chosen independently of v0.1.

## Common non-selective reporting rules

Before each phase runs, generate a complete roster with at least:

`scenario_id`, `parent_pair_id`, `topology_id`, `base_state_id`,
`perturbation_family`, `direction_id`, `epsilon`, `event_location_id`,
`recovery_id`, `behaviour_id`, `solver_grid_id`, `horizon_id`, `active_set_id`,
`state_coordinate_id`, `norm_id`, `counterexample_role`, `seed`,
`implementation_id`, `source_snapshot_id`, `source_archive_sha256`,
`host_role`, `runtime_stack_id`, `thread_environment_id`, `shard_id`,
`scheduled_repeat_id`, and `attempt_id`.

The result-blind roster generator must assign complete matched blocks, not
individual scientific-axis levels, to hosts. No host may receive only one
topology, perturbation family, dose range, recovery profile, initial-state
class, event position or counterexample role. Each shard must contain a
balanced representation of every crossed design axis that it estimates. A
fixed hash-selected sentinel set is duplicated across every admitted runtime
stack; those duplicated executions are machine-compatibility observations,
not additional scientific samples. Host, runtime stack and shard remain
explicit nuisance coordinates in every retained row.

Every logical roster row receives exactly one retained state:
`PASS`, `ERROR`, `DEGENERATE`, `NOT_APPLICABLE` or `UNRESOLVED`.
`NOT_APPLICABLE` is assigned before execution only from a frozen structural
rule, never from an observed outcome. A retry creates a child attempt
and never overwrites or replaces the original row. Null effects,
non-monotonicity, non-reversals, opposite reversals, failed thresholds and
execution errors remain in the complete report. Primary tables must be
generated as empty, result-neutral templates before execution.

Heterogeneous measurement definitions are never pooled into one pseudo-sample.
The primary definition is fixed before a phase runs; all other definitions are
labelled sensitivities. An exploratory change creates a new version and keeps
the preceding outcome.

## Phase 1: augmented input, topology matching and numerical convergence

### 1.1 Matched topology replacement

Construct one union supergraph for `MATCHED_RETURN_OFF` and
`MATCHED_RETURN_ON`. Both arms must have identical road-link and node identities,
lengths, cells, fundamental diagrams, external-source and sink definitions,
total storage, junction classes, priority parameters and non-branch demand.
Both the return movement and a matched bypass-to-external-sink movement are represented
in the canonical union graph. The executable difference is one predeclared
routing-allocation scalar `alpha`; it is not a capacity-only edit.

Let `beta_branch` be the frozen total turning fraction assigned to the paired
return/bypass choice and let `C` be its frozen total nominal movement capacity.
The machine contract must implement exactly
`beta_return=alpha*beta_branch`,
`beta_bypass=(1-alpha)*beta_branch`,
`C_return=alpha*C`, and `C_bypass=(1-alpha)*C`. All other turning-ratio entries
are identical, every row retains its frozen sum, and no residual demand may be
assigned to a zero-capacity movement. The complete numerical turning matrices,
movement-capacity vectors, partial-FIFO mutual-restriction sets and
coefficients, priority vectors and receiving-supply parameters for both
endpoint values of `alpha` must be stored in and digest-bound by the machine
contract.

The union conflict graph, phase order, minimum-green/yellow/all-red parameters,
request stream and per-step branch green factor are identical. Return and
bypass have the same phase-membership signature and consume one shared branch
action-budget coordinate; the zero-turning endpoint movement is dormant with a
fixed zero executable factor. Because the current T1 adapter projects signal
identity onto strictly positive turning-ratio support, v0.2 must explicitly
validate the union-to-active projection. It must never retain a positive
turning ratio into a zero-capacity partial-FIFO movement or broadcast the
dormant movement's factor to another movement.

At the start of every matched simulation, return and bypass links contain zero
mass in both arms. All other link-cell densities are identical, and initial-
state perturbation directions have zero support on return and bypass. An audit
must reconstruct both the nominal alpha-conditioned positive-capacity movement
graph and the time-varying effective movement graph at every step. The nominal
graph must verify that OFF is acyclic and ON contains the declared directed
cycle. A full-capacity-loss event on the return movement may remove the
effective cycle temporarily; that state must be retained and must not be
misreported as a violation of nominal topology identity. Thus no paired branch
service capacity is created or removed after results are seen:

- `MATCHED_RETURN_ON`: `alpha=1`, so positive return capacity produces a
  directed feedback cycle and bypass capacity is zero;
- `MATCHED_RETURN_OFF`: `alpha=0`, so return capacity is zero and the matched
  bypass has capacity `C`, leaving the positive-capacity movement graph
  acyclic.

This is a one-degree-of-freedom, model-internal routing-and-feedback
intervention. It does not by itself identify a field causal effect, and any
interpretation must state that feedback activation necessarily redirects flow
from the matched external outlet to the return path. It is not a pure graph-topology effect independent
of routing.

The legacy T1 DAG/CYCLE cases remain as
`DESCRIPTIVE_CONFOUNDED_CONTEXT`. They may expose a useful counterexample but
must not estimate a cycle effect. If a matched supergraph cannot hold boundary,
storage, node and action structures fixed, all cycle-specific causal language
remains prohibited.

### 1.2 Capacity, position and recovery matrix

The primary Phase 1 event matrix is:

| Axis | Frozen development levels | Count |
| --- | --- | ---: |
| Matched topology | return OFF, return ON | 2 |
| Base initial state | free, near-critical, queued-but-feasible | 3 |
| Event position | upstream, primary exit, feedback return, matched bypass | 4 |
| Recovery | abrupt, short linear, long linear | 3 |
| Epsilon | 0, .01, .02, .04, .08, .125, .18, .25, .35, .50, .65, .80, 1.0 | 13 |

The complete logical roster has `2 * 3 * 4 * 3 * 13 = 936` rows, but it does
not imply 936 unique solver executions. At `alpha=0`, return has zero baseline
capacity; at `alpha=1`, bypass has zero baseline capacity. A positive fractional
loss on either zero-baseline movement is `NOT_APPLICABLE`, not a positive-dose
experiment. Exactly `2 * 3 * 1 * 3 * 12 = 216` rows have that status and are
retained without execution.

All epsilon-zero location/recovery rows are `DEGENERATE` aliases of one
canonical no-event parent per matched-topology/base-state pair. The roster
contains `2 * 3 * 4 * 3 = 72` zero-dose rows but requires only `2 * 3 = 6`
canonical executions. The positive-dose active-location portion requires
`2 * 3 * 3 * 3 * 12 = 648` executions. Thus this matrix has exactly 654 unique
standard-grid executions. Alias rows retain their canonical parent and are
never counted as independent runs or scientific samples.

Represent a capacity event as a movement-by-time fractional capacity-loss field
`ell_m(t)=(C_ref_m(t)-C_event_m(t))/C_scale_m`, with exact zero outside the
target movement. `C_scale_m` is that movement's positive frozen baseline
capacity, so a zero-baseline target is structurally `NOT_APPLICABLE`. The
primary input norm is the dimensionless weighted RMS over the fixed primary
horizon, using frozen movement weights and trapezoidal time weights, each
normalized to sum one on selected support. Retain the raw peak loss,
capacity-loss integral in model-mass units and mechanically reconstructed RMS
norm. Epsilon remains the peak fractional-loss label and must not replace the
reconstructed norm when recovery duration or shape varies. Location is the
movement coordinate of the same field; its encoding, capacity scale and graph
distance are fixed before execution.

### 1.3 Feasible initial-state perturbations

Initial state must also appear as an actual perturbation coordinate rather
than only a stratification variable:

| Axis | Levels | Count |
| --- | --- | ---: |
| Matched topology | OFF, ON | 2 |
| Base initial state | free, near-critical, queued-but-feasible | 3 |
| Direction | upstream bump, downstream bump, mass-preserving upstream shift, near-spillback wave packet | 4 |
| Amplitude | 0, .01, .02, .04, .08, .12, .20 | 7 |
| Event context | no event, fixed capacity event at epsilon .50 | 2 |

The logical roster has `2 * 3 * 4 * 7 * 2 = 336` rows per solver grid. The four
zero-amplitude directions in each topology/base-state/event-context stratum are
`DEGENERATE` aliases of one canonical parent: 48 logical zero rows require only
`2 * 3 * 2 = 12` executions. The 288 positive-amplitude rows are all executed.
This matrix therefore has exactly 300 unique executions per solver grid.
Every proposed `x0 + delta_x0` must satisfy `0 <= rho <= jam`. The
mass-preserving direction must conserve mass exactly. At a feasibility
boundary, only feasible one-sided directions are allowed; an unavailable
negative direction cannot be invented to obtain a central difference.

### 1.4 Real solver grids

Run all `654 + 300 = 954` unique scenarios on:

- `G0`: 4 cells/link, `dt=.1`;
- `G1`: 8 cells/link, `dt=.05`;
- `G2`: 16 cells/link, `dt=.025`.

All three retain CFL 0.4 and identical event times in model-time units. Select
10% of the 954 canonical scenario IDs by a result-blind hash rule before
execution for:

- `G3`: 32 cells/link, `dt=.0125`.

Run the two legacy contexts over the 13-dose ladder as 26 additional audit
runs. Let `N_G3` be the exact count produced by the frozen hash rule and written
to the result-blind roster. The expected Phase 1 size is therefore:

- `954 * 3 = 2862` main solver runs;
- exactly `N_G3` fourth-grid sentinel runs, expected to be approximately 95;
- 26 legacy-context runs;
- exactly `2888 + N_G3` runs in total, expected to be approximately 2983.

Fine-grid trajectories must be conservatively aggregated to the coarse cells
before comparison. Density-like coordinates use cell length times lane count
as spatial quadrature weight; movement coordinates use frozen movement-
capacity weights. Trapezoidal time weights are normalized over each declared
window. Output subsampling is reported separately and never called solver
convergence.

Phase 1 is held if any hard numerical constraint fails. Every metric retains
both its raw model unit and a frozen dimensionless normalization. Normalized
density is dimensionless; storage, queue and cumulative-flow mass are divided
by frozen total internal jam-storage mass; instantaneous movement flow, demand
and capacity are divided by their frozen movement-capacity scale; and time-
integrated mass is additionally divided by the frozen primary-horizon duration.
A metric without a positive frozen scale is `NOT_APPLICABLE`.

Convergence is evaluated on the normalized metric using
`abs(fine-medium) <= atol_metric + rtol_metric*max(abs(fine),scale_floor_metric)`.
For development, `rtol_metric=.02`, `atol_metric=1e-3` and
`scale_floor_metric=1e-3` for every normalized primary metric. Raw-unit
equivalents are derived from and stored with the frozen normalization rather
than applying `1e-3` to unlike units. Acceptance also requires decreasing
coarse-to-medium versus medium-to-fine change and no sign/frontier-quadrant
reversal.
If more than 10% of scheduled scenarios fail this rule, the whole phase is
held; nonconvergent rows cannot be discarded selectively.

For every execution, retain per-step external-source arrivals and admissions,
every signal-movement flow, every external-sink discharge, link-cell density
and independently reconstructed network mass `sum(rho*dx*lane_count)`. An
audit routine separate from the CTM ledger recomputes every step and cumulative
conservation residual from those histories. Solver-reported ledger residual
alone is not conservation evidence; any disagreement is a hard stop.

### 1.5 Output sensitivity cube

The explicit external-source queue and augmented conservation ledger defined
in section 3.1 are prerequisites of Phase 1, not deferred additions. Phase 1
cannot execute until they are implemented and independently recomputable from
retained arrivals, admissions, sink discharges and cell-density histories.

For every successful simulation, derive the full cross-product:

- state coordinates: normalized density, remaining storage, movement
  demand/capacity and flow, explicit external queue plus cumulative flow;
- norms: `L1`, `L2`, `L-infinity`;
- active sets: upstream causal cone excluding the directly perturbed movement,
  direct event road, feedback loop, all road cells;
- horizons: 1, 2, 4 and 8 frozen free-flow link-travel-time units after onset.

The cube contains `4 * 3 * 4 * 4 = 192` definitions per simulation. Store it
as partitioned tabular artifacts with a complete key and count manifest, not as
a selectively reduced table. Freeze one primary row before Phase 1; all 191
others are sensitivities.

## Phase 2: behaviour and falsification controls

Do not emulate B1 or B2 inside T1 and call it the frozen behaviour. Use the T2
road-traffic definitions:

- B0: fixed initial route;
- B1: registered incident response using only evidence available at its frozen
  issue-time cutoff;
- B2: lagged, destination-preserving dynamic path choice with the frozen update
  and observation lags.

The minimum Phase 2 base matrix is:

| Axis | Count |
| --- | ---: |
| Matched topology | 2 |
| Behaviour B0/B1/B2 | 3 |
| Demand level | 2 |
| Capacity-loss severity | 2 |
| Registered seed | 8 |

This gives 192 base cells. Four position-by-recovery combinations are assigned
to the eight seeds by a precomputed balanced rule, with each combination
appearing twice in every other base stratum.

Each base cell retains all seven roles:

1. `EVENT`;
2. `NO_EVENT`;
3. `DEMAND_SHOCK`;
4. `SIGNAL_FAULT`;
5. `TIME_PERMUTATION`;
6. `LOCATION_PERMUTATION`;
7. `WRONG_TOPOLOGY_REPLAY`.

The Phase 2 size is `192 * 7 = 1344` execution or replay units. Demand and
signal controls use a result-blind input-dose matching rule, never an
output-matching rule. Time controls retain both horizon-overlapping and
non-overlapping placements. Location controls use a frozen non-primary road
movement. Wrong-topology replay applies the OFF model to ON observations and
vice versa and retains fit or execution failures.

If a demand shock or signal fault reproduces an equal or stronger primary
pattern, the interpretation turns to generic congestion sensitivity rather
than a local-supply-loss mechanism. If B0/B1/B2 disagree in direction, results
remain behaviour-stratified and no pooled behaviour-robust claim is permitted.
If only B0 supports the pattern, the scope is fixed-route behaviour only.

## Phase 3: external queue, feedback viability and independent replication

### 3.1 Boundary state and delay accounting used from Phase 1 onward

Use an explicit nonnegative external queue for every source and, when route or
destination choice is modeled, every conserved vehicle/OD class. With arrivals
`a[s,k,t]` during interval `t`, the frozen step-start availability and update
are

`available[s,k,t] = Q_ext[s,k,t]/dt + a[s,k,t]`,

`0 <= admitted[s,k,t] <= available[s,k,t]`, and

`Q_ext[s,k,t+1] = Q_ext[s,k,t] + dt*(a[s,k,t]-admitted[s,k,t]) >= 0`.

Thus admission may exceed contemporaneous arrivals while a backlog is being
released; the v0.1 diagnostic `admitted > configured_demand` must not be reused
as a hard violation once an external queue exists. Initial queue by source and
class and the tail-period arrival schedule are frozen in the roster.

The independent augmented ledger must close at every step as
`Delta(network_mass + sum(Q_ext)) = dt*(sum(external_arrivals) -
sum(external_sink_discharges))`. Network mass is reconstructed from cell
density, cell length and lane count, not copied from the principal solver's
ledger. Store class-resolved arrivals, admissions, movement flows and sink
discharges so this identity can be recomputed without the principal solver.
Every run reports terminal queue, trapezoidal external-queue area, trapezoidal
total time spent in internal network plus external queue, cumulative admitted
mass and cumulative discharged mass, each paired with the no-event arm and in
both raw and frozen normalized units.

These quantities are not automatically total delay. A total-delay label is
allowed only when completed-trip/OD information and a frozen free-flow
counterfactual exist, the run continues by a predeclared tail rule until at
least 99% clearance or a fixed cap, and unfinished trips receive explicit
censoring bounds. If a fixed horizon ends with queue, the report gives queue,
time-spent and delay bounds rather than an uncensored total-delay point value.

### 3.2 Non-anticipating policy class

`Pi_adm` encodes action feasibility, not successful safety. It includes a
do-nothing policy and causal signal policies whose actions obey phase
conflicts, minimum green, yellow, all-red, emergency access and action-budget
constraints. At each decision time, a policy may read only the observed
queue/density bin, current signal state and event information already issued.

In the uncertainty scenario tree, nodes with the same observation history must
share the same action variable. Any policy that reads future demand, true
unobserved state, future recovery or future signal state is anticipatory and is
rejected before scoring.

The within-step filtration is frozen as follows. At boundary `t`, the policy
receives only delayed/noisy observations and event messages whose issue time is
at most `t`; observations are functions of the boundary state before interval
`[t,t+1)`. It then commits request `u[t]`. The deterministic signal guard maps
the current signal state and `u[t]` to the grant applied on `[t,t+1)`. Only
after commitment are that interval's demand, true capacity loss/recovery,
missingness and signal-failure realization selected from the scenario record;
flows and the CTM/external-queue update then produce boundary state `t+1`.
The policy learns no realized quantity until its frozen observation or message
delay expires. Scenario-tree nodes share both action and controller memory
whenever their complete observable histories are equal. The machine validator
must reject a policy or feature whose timestamp violates this ordering.

### 3.3 Uncertainty and safe sets

During v0.2, `Omega_t` is explicitly
`FINITE_ENUMERATED_STRESS_SET_NO_COVERAGE_CLAIM`. Before outcomes are read, the
machine contract enumerates and digest-binds every complete admissible stress
trajectory for initial-state error, future demand, event
severity/location/recovery, observation delay/missingness and an optional
single signal failure. The robust infimum in this development design is only
over that finite list. Its rows are neither probability samples nor empirical
coverage evidence, and endpoints or vertices are not claimed to cover a
continuous interval. Any future claim over continuous intervals requires a new
version with a separately validated full-domain enclosure, monotonicity proof
or certified global branch-and-bound; evaluating interval vertices alone is
not such a certificate.

The development primary safe set is:

- normalized density no greater than .90 in spillback-critical cells;
- external queue divided by the frozen jam-storage mass
  `S_jam=sum(jam_density*dx*lane_count)` no greater than .10; and
- zero occurrence of every frozen signal hard violation.

The normalized positive classification margin is `.01`. Nested density limits
`.80` and `.95` are reported as sensitivity sets but do not replace the `.90`
primary. Signed distance is the minimum of the frozen scaled safety slacks,
positive inside, zero on the boundary and negative outside.

### 3.4 Viability matrix and certification

| Axis | Levels | Count |
| --- | --- | ---: |
| Matched topology | OFF, ON | 2 |
| Initial state | free, near-critical, queued | 3 |
| Event location | four frozen movements | 4 |
| Severity | moderate, severe | 2 |
| Horizon | 2, 4, 8 travel-time units | 3 |
| Uncertainty radius | nominal, moderate, severe | 3 |

The matrix has `2 * 3 * 4 * 2 * 3 * 3 = 432` certification problems.

For each problem:

- a fully executable non-anticipating policy supplies a lower bound on
  `sup_pi inf_omega min_h sdist`;
- a separately validated dynamic-programming, MIP or branch-and-bound
  relaxation supplies an upper bound over the complete frozen policy class;
- `VIABLE` requires lower bound strictly greater than `.01`;
- `NONVIABLE` requires upper bound strictly below zero; and
- equality, a zero-crossing interval, timeout or an unclosed gap is
  `UNRESOLVED`.

Retain lower/upper bounds, interval width, numerical gap, solver status,
failure rate and p95/p99 latency. If more than 25% of scheduled problems are
unresolved because of solver gap, improve the certificate method before
expanding the matrix. A midpoint or best incumbent cannot replace a missing
certificate.

### 3.5 Independent implementation

The independent implementation must not import or call the principal
integrated road-network solver, event bridge, trajectory projection,
amplification function or viability classifier. It should independently parse
canonical scenario records and implement a scalar-loop Godunov/CTM update and
an independently derived node solver or LP oracle. A separate language or
independently authored package is preferred.

Before principal outcomes are inspected, choose by a documented hash rule:

- 10% of the actually scheduled matched-network Phase 1 scenario-grid pairs
  (excluding the 26 descriptive legacy-context runs); and
- 48 fixed edge cases covering zero dose, full closure, activity-set switches,
  near-jam states, and time/location negative controls.

With the Phase 1 roster resolved on 2026-09-09, there are 2,957 scheduled
matched-network scenario-grid pairs (`2,862` G0--G2 units plus `95` G3
sentinels). The frozen floor rule therefore selects 295 hash-ranked units, and
the 48 edge cases must be additional, non-overlapping units, for exactly 343
independent replays. Acceptance
requires matching mass/constraint audits, trajectory differences no larger
than the principal solver's discretization-error envelope, and agreement in
primary gain/frontier quadrant, queue-burden sign and viability classification.
Every disagreement is retained and holds G5F. SUMO provides useful
model-class triangulation but does not replace an independent implementation of
the same CTM equations.

## Scientific sampling unit and forbidden inference

For numerical development, one frozen base-scenario/perturbation pair is an
audit unit. It is not a random scientific sample. Epsilon levels, cells, time
steps, norms, horizons, sensors and repeated algorithm runs are not independent
replicates. The 720 v0.1 measurements and the much larger v0.2 measurement cube
must not be used as an inferential sample size.

A simulation seed is an algorithmic repeat, not a new road incident, road
network or city. For later empirical F-H1 analysis, the scientific unit is the
mother road-incident cluster: multiple sensors, landmarks, horizons and
algorithm repeats are folded within that cluster. Generalization across cities
requires independent city/road-network clusters and a separately specified
sampling frame.

No phase in this document can establish real-world causal effects, incident
rates, operational violation probabilities, field-control effectiveness,
universal phase transitions, external validity or submission readiness.

## Stop and pivot rules

The following rules apply to the complete scheduled matrix, not a selected
subset:

- Any mass, density, flow, signal-hard-constraint or non-anticipation violation
  is a hard stop.
- Material solver nonconvergence holds mechanism interpretation until the grid
  is repaired.
- If legacy and matched topology contrasts disagree, legacy output remains a
  confounding demonstration and cycle-specific language is removed.
- If matched return ON/OFF has no stable fine-grid contrast, reject a
  feedback-cycle-specific interpretation in the frozen model domain.
- If demand or signal controls reproduce the pattern, pivot to generic
  congestion response.
- If behaviour changes direction, restrict the claim to the individual
  behaviour level.
- If terminal queue remains, do not report uncensored total delay.
- If viability bounds do not close, report `UNRESOLVED` without forced binary
  classification.
- If the independent implementation disagrees beyond the frozen numerical
  envelope, stop before G5F.

For amplification specifically:

- A scheduled maximum above one is evidence only for the predeclared candidate
  library and still requires grid stability, negative controls and independent
  replay.
- If all scheduled primary values remain below one without a certified global
  upper bound, report "amplification not detected" rather than "no
  amplification".
- Only a certified upper bound below `1 - delta` over the complete frozen
  feasible set can reject `A >= 1` for that set.
- If the converged, independently replayed primary remains below one, stop
  searching for a prettier scale and pivot to "finite-amplitude propagation or
  attenuation with possible burden growth". Feedback viability remains a
  separate scientific question.

## Resource recommendation

Phase 1 is CPU work. Approximately 3,000 small CTM runs fit a 32--64 core,
64 GiB host and should be treated as an hours-scale campaign. The partitioned
measurement and raw-trajectory archive should reserve 20--50 GiB.

Before dispatch, a result-blind hash of `parent_pair_id` assigns complete
matched blocks to shards. Shard counts are balanced across every scientific
axis and then distributed across admitted CPU runtimes; topology or dose must
never be used as the machine-partition key. At least the fixed hash-selected
10% solver-grid sentinel set and a separately hash-selected 5% all-axis
sentinel set are repeated on every admitted runtime. Cross-runtime differences
are reported as numerical compatibility/sensitivity, retained by runtime, and
never averaged away. A runtime outside the declared project dependency range
may run only the duplicated compatibility sentinels, not an exclusive portion
of the primary matrix.

Phase 2 comprises 1,344 server-only road-traffic execution/replay units. Use
64--128 CPU cores, approximately 128 GiB memory and the separately authorized
T2 server runtime; plan for one to three days depending on simulator speed and
evidence retention. Apply the same matched-block allocation and cross-runtime
sentinel rules; do not confound algorithm, incident, city, demand or behaviour
levels with a server identity.

Phase 3 contains 432 certificate problems plus exactly 343 independent
replays. Use CPU dynamic programming/MIP/branch-and-bound workers with explicit
per-problem limits. GPU acceleration may support an exploratory surrogate or
policy proposal, but a surrogate cannot replace independent forward
recomputation, robust bounds or the independent solver. No GPU is required for
the primary evidence in this design. Certificate and replay tasks must also be
balanced by scenario block across workers, with the same selected cases run on
more than one admitted runtime to expose machine-specific numerical behavior.

## Exit state of this audit

This file authorizes no execution by itself. The next legitimate artifact is a
machine-readable `M-Core v0.2 RESULT_INFORMED_DEVELOPMENT` roster and validator.
Only after the design stabilizes may a new, independent, outcome-unread
confirmation partition be frozen. Neither this audit nor any subsequent v0.2
development result may be backdated or relabelled as preregistration.
