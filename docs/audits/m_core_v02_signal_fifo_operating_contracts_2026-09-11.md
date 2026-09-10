# M-Core v0.2 signal, partial-FIFO and operating-point contract audit

## Scope and decision

This is a non-submission reproducibility and software-assurance record for the
synthetic urban road traffic network study. It contains internal version,
hold, pipeline and review language and must not be copied into the manuscript
or Supplementary Information.

Status: `SIGNAL_FIFO_OPERATING_CONTRACTS_IMPLEMENTED_EXECUTION_HELD`.

This milestone closes the result-neutral definitions needed before building
the executable M-Core v0.2 reference/perturbation runner: a common union signal
plan and topology projections, the movement-level exogenous capacity
coordinate, three predeclared partial-FIFO restriction structures, and four
analytical operating-point sensitivity levels. No road-traffic research
simulation was run. These contracts are software construction and
falsification artifacts; they establish no empirical, causal, resilience,
safety or publication claim.

## Byte-bound configuration identities

| Contract | Configuration | SHA-256 |
| --- | --- | --- |
| Output coordinates | `configs/mechanisms/m_core_v02_output_coordinates.json` | `95c7497c8e9e6098be2c0382437d9f7521f74c6aa29f1a57b91c846062f5f76b` |
| Signal execution | `configs/mechanisms/m_core_v02_signal_execution.json` | `a6eb680b74a58c4213e174556be38eacc52e345e5c5eb166fa9d7538de18336c` |
| Partial-FIFO sensitivity | `configs/mechanisms/m_core_v02_partial_fifo_sensitivity.json` | `a68759de417ab0acb220fcb82c508057117292f2e980f9a2f29d693df9a08b50` |
| Operating-point sensitivity | `configs/mechanisms/m_core_v02_operating_point_sensitivity.json` | `0af6b35af5b99ee327084b5a4eaa4685077ec293a6a4a458fc6211915459c77c` |

Each loader revalidates its canonical repository path, exact canonical bytes,
runtime digest identity and bound upstream files. These digests detect byte
drift. They are not authenticity certificates, server execution receipts or
scientific evidence.

## Movement demand, capacity and realized flow

The movement-coordinate block order is now unambiguous:

`DEMAND / EXOGENOUS_EFFECTIVE_MOVEMENT_CAPACITY / REALIZED_FLOW`.

At movement boundary `n`, the middle block is defined as

`K[n] = nominal movement capacity * signal factor[n] * event factor[n]`.

It excludes traffic demand and endogenous receiving supply. Those quantities
can restrict realized flow but cannot be folded into `K`. The executable
runner must emit all three blocks on the same N+1 absolute-time boundary grid,
retain exact positive zero for dormant movements, and enforce `F <= D` and
`F <= K` within the frozen comparison tolerance. Separate regressions cover
the demand and capacity branches of the upper bound.

## Common union signal execution

The signal contract fixes one topology-independent, pass-through union
controller. Its controller digest excludes the full signal-contract digest,
the OFF/ON topology identity and every topology-projection field. Consequently
OFF and ON share the exact controller identity, while their outer plans and
boundary records retain distinct topology/projection identities.

The active union grant is projected as `(0, 1, 1)` for
`MATCHED_RETURN_OFF` and `(1, 0, 1)` for `MATCHED_RETURN_ON`. The dormant return
or bypass movement remains exact positive zero and cannot be activated by an
event. PRE_EVENT is `[0, 2]`; ANALYSIS is `[2, 10]`; every G0--G3 plan contains
N+1 absolute-time boundaries. Capacity-event evaluation at `t = 2` is right
continuous.

The constant single-phase controller is a mechanism-isolation diagnostic. It
does not evaluate adaptive traffic-signal-control effectiveness, phase-switch
performance or operational safety. The signal contract deliberately leaves
reference/perturbation traffic-state pairing to the executable runner because
capacity-event and initial-state perturbation families require different
pre-event state treatment.

## Partial-FIFO robustness structures

The sensitivity companion predeclares all three restriction structures and
forbids result-based selection or aggregation across them:

| Structure | branch -> primary blocked fraction | primary -> branch blocked fraction |
| --- | ---: | ---: |
| `PF0_CROSS_FIFO_NONE` | 0 | 0 |
| `PF1_NESTED_TWO_STRIP` | 0.5 | 1 |
| `PF2_ACTIVE_PAIR_FULL_FIFO` | 1 | 1 |

All structures share one fixed three-movement union tensor across OFF and ON;
only the active topology projection differs. Return-to-bypass and
bypass-to-return cross-restrictions are zero, and PF2 reproduces the current
full-FIFO active-pair endpoint.

The roster expands 954 base canonical scenarios to 2,862 canonical scenarios
and 1,272 logical rows to 3,816 logical rows. The planned execution counts are
G0/G1/G2/G3 = 2,888/2,862/2,862/285, including 26 unexpanded legacy G0 rows,
for 8,897 rows and at most 1,708,224 measurement keys. These rows are planned
computations, not independent scientific samples.

The endpoint solver-response equivalence is restricted to exact alpha
endpoints, exact positive-zero dormant flow, one incoming link and the current
single-blocker node-solver response. It does not identify physical lateral
lane geometry and cannot be extrapolated to interior alpha, simultaneous
multiple blockers or field traffic. The configuration vocabulary avoids the
statistical term “identifiability” for this numerical equivalence.

## Strictly subcritical operating-point sensitivity

The analytical common-arrival axis contains:

| Level | Common source arrival | ON utilization | Role |
| --- | ---: | ---: | --- |
| U60 | 0.150 | 0.600 | lower strict-subcritical support |
| U80 | 0.200 | 0.800 | primary strict-subcritical level |
| U90 | 0.225 | 0.900 | near-critical strict-subcritical support |
| U100 | 0.250 | 1.000 | analytical critical boundary only |

U100 is never eligible for a strict-subcritical interpretation. The static
quantity `1 - u_ON` is a pre-event movement-service threshold, not a cascade
threshold or phase transition. The FREE, NEAR_CRITICAL and
QUEUED_BUT_FEASIBLE base states remain transient initial-condition strata;
they are not relabelled as analytical steady states.

At the construction level, only the common external SOURCE arrival changes
across U60--U100 and is equal between OFF and ON. The executable runner has not
yet proved an arrival-only overlay whitelist. Until that binding exists, this
contract does not claim that a server run changes no other model field.

## Adversarial review closed

Independent review and directed regressions close the following paths:

- the former ambiguous `EFFECTIVE_CAPACITY` movement-block identity;
- a controller digest that indirectly depended on topology projections;
- an invalid blanket claim that all reference/perturbation pairs share the
  `t = 2` traffic state;
- same-byte configuration copies at noncanonical paths, including all five
  operating-point upstream bindings;
- configuration and runtime-constant drift after module import;
- derived scalar types and hostile equality, hash or mapping behavior;
- duplicate or reordered keys hidden behind exact `MappingProxyType` objects;
- partial-FIFO endpoint language that could be mistaken for statistical
  identification; and
- classifying the U100 capacity boundary as strictly subcritical.

These closures mean only that the tested software counterexamples fail
closed. They do not validate the normalized traffic model against observations.

## Verification completed

The final four focused suites pass 233 tests with warnings treated as errors:
38 output-coordinate, 89 signal, 41 partial-FIFO and 65 operating-point tests.
The complete `tests/mechanisms` directory passes 805 tests and the complete
`tests/physics` directory passes 470 tests, both with warnings treated as
errors. Ruff lint, formatting and Python bytecode compilation pass for all
changed Python files.

Counts overlap with upstream and independently repeated selections and must
not be summed as scientific observations. No cross-machine numerical replay
or road-traffic research experiment was performed for this milestone.

## Remaining blockers before research execution

Formal server execution remains held until the following are implemented and
independently revalidated:

1. a controlled adapter from the fixed union road-network construction to the
   executable queued runner;
2. a bound N+1 movement diagnostic that emits D/K/F and performs the terminal
   boundary flux dry run without advancing traffic state, queue or ledger;
3. family-specific PRE_EVENT/ANALYSIS traffic-state semantics, including the
   distinct initial-state and capacity-event pair rules;
4. immutable raw reference/perturbation binding to roster parent, base state,
   perturbation direction and magnitude, grid, repeat and attempt;
5. runner enforcement of the operating-point arrival-only overlay and the
   selected partial-FIFO structure;
6. result-blind sharding, no-overwrite receiver, source/runtime/host identity
   and complete failure-preserving attempt receipts; and
7. proportionate cross-machine replay to quantify platform and numerical-stack
   sensitivity before scientific pooling.

Scientific and statistical effect thresholds, empirical validation and later
confirmatory evidence remain separate unresolved requirements. Nothing in
this audit establishes Nature-family submission readiness.
