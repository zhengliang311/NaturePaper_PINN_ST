# T1 urban-junction falsification protocol v1

Status: `LOCKED_FOR_EXPLORATORY_SOFTWARE_VERIFICATION / NOT A GATE DECISION`

This protocol targets one of the largest construct-validity risks in the T1
reference physics and defines a falsification path for it. A full-FIFO node can
turn congestion in one exclusive turn lane into complete blocking of an
approach. A model that omits movement conflicts can also grant incompatible
movements capacity at the same time. Either shortcut can manufacture, erase,
or reverse a claimed network cascade. The v8 integrated software model now
connects topology-bound signals, incidents, mutual-restriction partial FIFO,
and directed cycles for development falsification. At the source-commit freeze
timepoint it remains `IMPLEMENTED_DEVELOPMENT_AWAITING_FORMAL_REPLAY`;
a formal result can be identified only by the outer v8 evidence report and
two-commit protocol. That evidence identity is separate from the blocked
calibrated physical/empirical campaign.

The machine-readable contract is
`configs/physics/t1_urban_junction_contract.yaml`. Its semantics are locked for
this exploratory implementation slice. No PI, PHY, MATH, STAT, or safety
approval is inferred by this lock.

Current checks mechanically bind only their declared required scalar subsets;
the report records `complete_yaml_validation=false`. A lock therefore must
not be described as complete executable validation of every YAML statement.
The registries and digests are frozen in the same source commit as the
implementation. That gives a reviewable version-control anchor, not external
preregistration, temporal priority over the implementation, or independent
confirmation.

## Falsifiable questions

1. Does replacing full FIFO with predeclared mutual-restriction intervals
   change whether a localized supply loss crosses the operational cascade
   endpoint?
2. Does enforcing a conflict-safe GREEN-YELLOW-ALL_RED state machine reverse
   any apparent control benefit obtained with simultaneous conflicting flow?
3. Does a directed feedback cycle reverse a conclusion obtained from a DAG or
   a local junction approximation under the same boundary forcing?

All direction reversals and null results are retained. The endpoint and shock
definition must be supplied by the independent endpoint/event contracts; T1
software is not allowed to label its own trajectory as an empirical collapse.

## Partial-FIFO semantics

For input `i`, output `j`, and fixed turning fraction `beta[i,j]`, oriented
demand and priority are `S[i,j] = demand[i] * beta[i,j]` and
`p[i,j] = priority[i] * beta[i,j]`. The service horizon is
`T[i] = demand[i] / priority[i]`.

Each input has an `N x N` matrix of lateral intervals. Entry
`eta[i][j_prime][j] = [a,b]` states which normalized lateral portion of
movement `j` is obstructed while output `j_prime` is supply-saturated and its
oriented demand remains unsatisfied. Multiple blockers use the length of the
interval union, never the sum of lengths. Diagonal entries are `[0,1]`.
All off-diagonal entries `[0,1]` reproduce full FIFO; all off-diagonal entries
`[0,0]` give no cross-movement FIFO.

The implementation is an event-triggered hybrid execution. Candidate event
ratios are compared as the exact rational values represented by their binary64
numerator/denominator pairs, using integer cross-products rather than rounded
float division. A float quotient is used only as a safe state-advance value.
The solver advances to the earliest output-saturation or input-horizon event
and activates only exactly equal represented-rational ties atomically. Array
order and symmetric time tolerances may not manufacture physical concurrency.

## Signal semantics

A green phase must be an independent set of an undirected movement-conflict
graph. Requests are sampled only at CTM step boundaries. A phase change waits
for minimum green, serves a fixed yellow interval for the current phase, then
an all-red interval, and activates the target green on the first eligible step
boundary. The first valid pending request is held; subsequent requests cannot
rewrite it before transition. Requests presented during YELLOW or ALL_RED are
rejected fail-closed rather than silently discarded or queued.

Signal and incident factors multiply. They may reduce but never create
capacity, and invalid values fail closed rather than being clipped. The
current standalone golden trajectory exactly covers one frozen six-interval
timing/configuration instance and a static signal-times-incident composition.
Eight frozen adversarial cases additionally reject a large fractional duration
that an unbounded relative tolerance would accept, unreachable or
unauthorized states, distorted next-state time bounds, and tampered result
factors, mode, phase, or configuration. Duration conversion uses two binary64
ULPs capped at `0.125` step; state construction is controlled and step results
require an exact predecessor/request transition witness. The combined frozen
signal contract SHA256 is
`f0a1f87f6a038125f21b202129db07247fbbd96130e9e2f8c04fedb103884b6c`.
This is not exhaustive controller validation. Movement identifiers in this
legacy standalone golden trajectory remain opaque strings. In the separate v8
development implementation, every positive-turning movement is instead bound
by `node_id` plus a `SignalMovement(incoming_link_id, outgoing_link_id)` ordered
pair, and signal and incident factors are applied in the same network run.
That integrated implementation does not make the one standalone golden
trajectory exhaustive and does not establish a real city's phase plan,
detector logic, permissive turns, or lost time.

## Algorithmic independence and numerical evidence

The general full-FIFO production solver is compared with a separately written
weighted-leximin LP oracle using SciPy/HiGHS. The mechanically enforced claim is
narrow: runtime callable origins are audited, and direct static imports or calls
between the production junction solver and oracle are rejected in both
directions. The paths still share the project, numerical environment, input
schema, and mathematical formulation. This is a direct-dependency-guarded
executable comparison, not proof of semantic independence, independent-human
replication, or review.

At least 1,000 frozen-seed node states cover dense and sparse turning matrices,
zero demand/supply, complete closure, simultaneous events, and common flow
scales from `1e-14` through `1e14`. The current frozen input-manifest SHA256 is
`75ac32d935d3c58b487d2902287d19e8fe1ba42511bb83493d92e5b7d2cafce5`.
The latest development run recorded maximum normalized flow difference
`1.513397740373464e-08` at trial 991, oracle primal residual
`2.220446049250313e-16`, and production conservation residual
`6.055260824536048e-16`. The report also records solver versions, method,
options, seed, and all declared feasibility criteria. A
dual/complementarity/optimality certificate is not claimed by this standalone
software slice.

The frozen registry also contains nine deterministic strict-event-ordering
cases at `-65, -63, -8, -1, 0, +1, +8, +63, +65` binary64 ULPs around the
receiving-event/input-horizon boundary. The zero-offset case is true
concurrency. A strictly later event may not activate a supply constraint or
create a FIFO blocker; a strictly earlier event must remain earlier even when
it is one ULP away. Symmetric time tolerances are forbidden because the active
set is discontinuous at this boundary. A tenth constructed case places the
later receiving event beyond the output's total possible demand and freezes
the original order-one false-tie/false-blocker counterexample.

Partial FIFO is also compared with a standard-library exact `Fraction`
reference over 240 frozen rational cases; the current registry verifies
240/240 are unique. The families include MIMO, zero demand and supply,
full-FIFO degeneration, realized non-diagonal blocking, active interval
overlap, successive output saturation, and atomic ties, plus the same nine
ULP-ordering branches represented as exact fractions of their binary64 inputs.
The frozen exact-reference input-manifest SHA256 is
`853ac4afbc19e55823b59b50b7cde800602b5acb3e40903ab8616fb826113a12`.
This removes arithmetic ambiguity after input representation in small node
cases but remains a same-project executable path, not independent-human
replication.

## Numerical representation and result integrity

Supporting T0/T1 software checks reject non-finite state, flow, time, and mass
values before they can be clipped or hidden in a ledger. Time histories must
be finite and strictly increasing; result arrays are finite, shape- and
horizon-consistent, and read-only; mass records must satisfy their per-step and
cumulative identities and recursions. These fail-closed contracts protect the
software evidence path only. They are not physical validation, calibration, or
evidence that a real controller or city follows the reference model.

## Network tests and counterexamples

### Historical v7 cyclic smoke/stress evidence

The v7 cyclic check remains a separate 100-scenario, 60--90-step,
12--18-model-time-unit numerical smoke/stress suite. Its frozen
network-specification SHA256 is
`c9ab3d91312ce17cb2848e6a707a16e281f79917415b07863c779dcd9bff690e`,
and its input-manifest SHA256 is
`ba3bb289807c9d60bf6a21751afa824ab399bc595e48f14305d6343923fae7b3`.
It established synchronous topology, scheduled-factor propagation, positive
feedback support, and mass accounting on the frozen cycle. Its maximum
relative ledger error was `2.32885764384602e-15` and maximum absolute step
residual was `3.712308238590367e-16`. Those historical results remain valid
within their declared software scope, but their 12--18 dimensionless
model-time units are not 60--90 physical minutes and the suite did not test a
paired outcome reversal.

### Integrated software-model falsification v8

The distinct v8 slice has status
`IMPLEMENTED_DEVELOPMENT_AWAITING_FORMAL_REPLAY` specifically at the
source-commit freeze timepoint, before the outer evidence report can exist.
The frozen specification is
`configs/physics/t1_integrated_falsification_v8.yaml` with SHA256
`499de9e682fc337f7a4baa0a9677d3627605e460ba214e1c2b185f809513f126`.
Its frozen analysis-contract SHA256 is
`8a886752d8373579d6bb0f8a0b1311ba40983cb4504e7ab3dd253781f06d5269`,
and its frozen arm-definition-manifest SHA256 is
`b91d13520a3be025d9fe87531f83130d7d9d3bd03988195d38e31af12fb3e9a1`.
The freeze is development-derived, not external preregistration. Its domain is
road transportation networks only and its evidence scope is software-model
falsification only. Time is expressed only in model-time units;
`seconds_per_model_time_unit` and `duration_minutes` are both null.

One complete development run retained all 28 scheduled arms: 8 primary arms
and 20 CF3 robustness arms, with 2,814 external-boundary records. All 28 arms
passed their current development criteria. The three frozen within-model
counterexamples produced:

- CF1: full cross-FIFO discharged `0` model-mass units on the unblocked
  movement, lane-specific partial FIFO discharged `20`, and the contrast was
  `+20`;
- CF2: the canonical conflict-safe trajectory discharged `100` model-mass
  units, the exact-edge-omission unsafe negative control discharged `400`, and
  the contrast was `+300`; the canonical conflict audit counted `0` events for
  the safe arm and `40` for the deliberately unsafe negative control, which is
  ineligible as control evidence;
- CF3: the primary candidate-minus-baseline contrast was
  `+12.764321460730002` on the DAG and `-10.816666481762866` on the cycle. The
  five robustness pairs `(DAG, CYCLE)` were
  `beta_075_h40=(11.046817413241797, -11.01425778464801)`,
  `beta_085_h40=(14.550864204302457, -10.550552447441135)`,
  `beta_075_h45=(35.111575823479996, -11.5333807424621)`,
  `beta_080_h45=(39.08003063258769, -10.728962689030254)`, and
  `beta_085_h45=(43.15553019543188, -9.818269053490496)`.

Across that development run, the maximum hard-constraint violation count was
zero, maximum relative mass error was `3.6675925466382136e-16`, maximum
absolute step residual was `7.194245199571014e-14`, and maximum absolute
cumulative residual was `2.0605739337042905e-13`. The frozen
arm-definition-manifest SHA256 is
`b91d13520a3be025d9fe87531f83130d7d9d3bd03988195d38e31af12fb3e9a1`.
The current development-report content SHA256 is
`b3be14e13a7aa43162185296b71dee31f2ad053c988f1b5052be3d6f91438ed8`;
it is a development observation only, not a formal freeze or acceptance
anchor. Formal acceptance recomputes the content digest and compares the full
replay instead of pinning this development-result value.

These are source-commit development observations, not a completed formal
replay. They close
the obsolete software-connectivity statement and show the three prescribed
counterexamples within the frozen model, but they do not supply physical-time
calibration, real-data validation, empirical cascade evidence, or a causal
intervention estimate.

### Blocked calibrated campaign

`integrated_calibrated_campaign` remains `BLOCKED_NOT_IMPLEMENTED`.
Unblocking it requires real road topology, demand, signal-timing,
incident/event, and physical-time calibration data; at least 100 independent
frozen runs lasting 60--90 physical minutes; the registered endpoint/event
contracts; and independent PHY/MATH/STAT/PI content-hash signoff after G2.
Outer formal software evidence is a separate provenance requirement, not a
calibration unblock condition. Closed-network relative mass error must not
exceed `1e-6`, open-boundary ledger error must not exceed `0.1%`, and shock
arrival may differ from its frozen physical reference by no more than one
output interval or one cell. Development model-time arms cannot be counted as
those calibrated cases.

## Interpretation boundary

Passing the standalone checks and the v8 development run supports only narrow
T1 software semantics and within-model falsification. The integrated
software-connectivity and CF1--CF3 development gap is no longer accurately
described as unimplemented. The source-commit metadata necessarily records
formal replay as not yet run because the evidence report is created only
after that commit; formal identity, if accepted, comes only from the outer v8
evidence report/commit. The calibrated physical/empirical campaign remains a
separate open scope. Formal G3 remains
downstream of G2 and requires genuine independent PHY/MATH/STAT/PI review with
content hashes. Neither the current checks nor a future software-only replay
establishes an empirical cascade, a causal control effect, GP2 success,
publication level, or Nature-level readiness.

Primary formulation sources are Wright et al., *Transportation Research Part
B* 105 (2017), DOI `10.1016/j.trb.2017.09.001`, and Wright et al.,
*IFAC-PapersOnLine* 49(18) (2016), DOI `10.1016/j.ifacol.2016.10.307`.
