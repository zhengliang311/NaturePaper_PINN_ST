# M-Core v0.2 nonzero PRE_EVENT source-queue software-fixture audit

Date: 2026-09-11

Scope: urban road traffic network signal-control software evidence only

Status: `SOFTWARE_VERIFICATION_ONLY_NONZERO_PRE_EVENT_SOURCE_QUEUE`

> Version, qualification, hold, digest and execution-boundary language in this
> record belongs to the non-submission reproducibility archive. It must not be
> copied into the scientific narrative, figures, tables, Methods or
> Supplementary Information.

## Outcome

The queued two-segment M-Core adapter now exercises a source queue that becomes
strictly positive during PRE_EVENT and is transferred without reset to
ANALYSIS. This closes a software-path omission: the earlier formal wrapper
always supplied a zero initial queue and did not independently demonstrate the
nonzero handoff path.

The fixture is not a formal research execution, attempt, raw-response pair or
scientific sample. It claims no causal effect, empirical evidence, traffic
control effectiveness or publication readiness.

## Frozen traffic construction

The fixture uses the matched return-OFF five-road union network on G0, the FREE
base state, the no-cross-FIFO endpoint, pass-through signal control and no
capacity event. The time step is 0.1 model time units. The SOURCE triangular
fundamental diagram has free-flow speed 1, congestion-wave speed 1, jam density
1 and capacity 0.5.

PRE_EVENT contains 20 intervals over `[0, 2]`. Its external arrival rate is
0.75, or 1.5 times SOURCE capacity. Since admitted SOURCE flow cannot exceed
0.5, the external queue is at least 0.025 after the first interval and at least
0.5 at the PRE_EVENT terminal boundary. The canonical fixture attains exactly
0.025 and 0.5 at those boundaries. ANALYSIS contains 80 intervals over
`[2, 10]`, begins with the complete PRE_EVENT terminal density and the exact
binary64 queue value 0.5, and uses arrival rate 0.2.

Both segments retain N interval rates and N+1 density, queue and time
boundaries. External availability is reconstructed as `Q/dt + arrival` at
every step, realized admission is returned to the queue recurrence, and the
augmented road-network-plus-external-queue mass ledger is validated at every
step and cumulatively.

## Shared adapter semantics

The formal software-verification wrappers and this isolated fixture now call
the same low-level queued-segment adapter. They also share:

- extraction of terminal road densities and the external source queue;
- prefix accumulation of admitted and discharged flows using `math.fsum`;
- the exact PRE_EVENT-to-ANALYSIS state handoff; and
- terminal-boundary flow evaluation without advancing road density, queue or
  cumulative ledgers.

The formal PRE_EVENT wrapper now passes the queue stored in its bound execution
object rather than constructing a zero array. This refactor changes no formal
execution permission: the bound object remains a local software-verification
fixture.

## Replay and dependency binding

Every admitted segment is compared with the canonical queued road network. The
validator binds the complete replay specification, time step, lane counts,
mass tolerance, acyclicity flag, SOURCE demand history and both sink-supply
histories. SOURCE free-flow speed, congestion-wave speed, jam density and
derived capacity are compared by binary64 representation. PRE_EVENT and
ANALYSIS must carry the same replay specification.

The fixture configuration byte-binds its numerical mechanism dependencies,
the traffic-physics execution and transfer modules, and the two Python package
initializers executed before those submodules are imported. This is a software
fixture dependency closure, not the immutable source archive required for a
formal server execution.

## Failure-closed checks

The validator rejects a fully self-consistent two-segment result regenerated
from an otherwise identical network whose SOURCE capacity is 0.4. It also
rejects a reset analysis queue, altered cumulative-flow origin, dependency
drift, different segment replay specifications, negative-zero dormant movement
factors, string subclasses in scope/status fields, changed terminal flow,
state-advancing terminal flags and any attempt to acquire research or
scientific-sample authority.

## Verification

The focused fixture, bound-execution and queued-road-network suites pass 99
tests with warnings treated as errors. Ruff lint and format checks, Python
bytecode compilation and diff checks pass. Independent read-only red-team
review reports P0 = 0 and P1 = 0 after replay, arithmetic and dependency-
closure counterexamples were resolved. No server or formal road-traffic
research simulation was run.

Final identities after independent review:

- fixture configuration:
  `f053f7d51fe1223cce23ce0ebce5a50250587f2e5f1c96975cb7077e0aea8ad2`;
- fixture implementation:
  `e9a21a774adad7ca0e39b0e8d5e0e0831bee8bdf71532c674645485084aedb58`;
- fixture tests:
  `2154803fbf9f4209c497842abf72a31d5684ce0249d0a0c226e3f20c9215323d`;
- bound-execution implementation:
  `d25e84eb776503d5fcf42659b9669c577859e7be70053988d25cc1cc7d428728`;
- bound-execution tests:
  `43ef61c6149a22a072048497f73e5bb959b578d8f368c270c97d4f6d9337efde`;
- dependency closure:
  `e0a1dd1ee807de44a9669c6f2348b33645aff04f01bf270527f1eec2917562c5`;
- canonical fixture evidence:
  `7ee4a97959ca3ed85563cb5a123a46924331adef160786fe5a005aa6c1f1be35`.

## Remaining work before server research execution

Formal execution remains held. The next relevant closures are the result-blind
dispatch correction, authentic host/runtime completion receipts, an immutable
source archive, a completion-last no-overwrite receiver, durable lossless raw
trajectory serialization, failure-preserving retry semantics and separately
labelled cross-runtime numerical calibration. Only after independent review of
those boundaries may exploratory server runs be considered.
