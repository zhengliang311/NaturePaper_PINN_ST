# T1 urban-junction falsification protocol v1

Status: `LOCKED_FOR_EXPLORATORY_SOFTWARE_VERIFICATION / NOT A GATE DECISION`

This protocol targets one of the largest remaining construct-validity gaps in
the T1 reference physics and defines a falsification path for it. The current
standalone software slice only partially reduces that gap. A full-FIFO node can
turn congestion in one exclusive turn lane into complete blocking of an
approach. A model that omits movement conflicts can also grant incompatible
movements capacity at the same time. Either shortcut can manufacture, erase,
or reverse a claimed network cascade.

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
This is not exhaustive controller validation. Signal movements remain opaque
string identifiers, not topology-bound
`(incoming_link_id, outgoing_link_id)` objects. That topology binding, and a
temporally overlapping incident across GREEN--YELLOW--ALL_RED, remain part of
the blocked integrated falsification campaign.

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

The registered integrated campaign requires at least 100 fixed-seed,
60--90 minute small-network runs. The current implemented cyclic check is
only a 60--90-step, 12--18-model-time-unit mass-conservation smoke/stress
suite. Its frozen network-specification SHA256 is
`c9ab3d91312ce17cb2848e6a707a16e281f79917415b07863c779dcd9bff690e`,
and its 100-scenario input-manifest SHA256 is
`ba3bb289807c9d60bf6a21751afa824ab399bc595e48f14305d6343923fae7b3`.
The specification includes ordered link endpoints, fundamental diagrams,
lengths and cells; ordered node incidence, priorities and turning ratios;
`dt`; and the shock movement/factor placement. Verifier-side cycle,
topology-fingerprint, positive target-support, and exact factor-propagation
checks pass in 100/100 scenarios. Maximum relative ledger error is
`2.32885764384602e-15` and maximum absolute step residual is
`3.712308238590367e-16`.

These checks establish topology, schedule, control-factor propagation, and
mass accounting only. The feedback movement is positive in 100/100 scenarios,
but this is descriptive and not a causal criterion. The checks do not establish
that the capacity constraint binds, changes a trajectory, or causes an
outcome: no paired no-shock response or outcome reversal is yet bound into the
report. This is not the registered minute-calibrated campaign.
All interfaces use the same pre-step state. The required future
counterexamples are:

- an exclusive blocked turn for which full FIFO creates a false cascade;
- conflicting green movements that create a false improvement;
- cyclic feedback that reverses a DAG/local conclusion.

For the registered integrated campaign, closed-network relative mass error
must not exceed `1e-6`; the open-boundary ledger error must not exceed
`0.1%`; shock arrival may differ from the frozen reference by no more than one
output interval or one cell. The current smoke/stress check is not an outcome
or direction-reversal test.

## Interpretation boundary

Passing the currently implemented standalone checks supports only narrow T1
software semantics and candidate G3 technical evidence. The complete protocol
cannot pass until the integrated partial-FIFO plus SPaT cyclic-network campaign,
the calibrated scenarios, and all registered counterexamples have been
executed. Formal G3 remains downstream of G2 and requires genuine
PHY/MATH/STAT/PI review with content hashes. Neither the current checks nor a
future protocol pass alone establishes an empirical cascade, a causal control
effect, GP2 success, publication level, or Nature-level readiness.

Primary formulation sources are Wright et al., *Transportation Research Part
B* 105 (2017), DOI `10.1016/j.trb.2017.09.001`, and Wright et al.,
*IFAC-PapersOnLine* 49(18) (2016), DOI `10.1016/j.ifacol.2016.10.307`.
