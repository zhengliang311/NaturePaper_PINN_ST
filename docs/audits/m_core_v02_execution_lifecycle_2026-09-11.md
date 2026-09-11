# M-Core v0.2 outer execution-lifecycle and retry audit

## Scope and non-submission boundary

This is an internal reproducibility and scientific-software assurance record
for the synthetic urban road traffic network study. In this document,
"network" means a road transportation network only. Internal version, hold,
workflow, review and digest language in this record must not be copied into a
manuscript or Supplementary Information.

Status: `RESULT_NEUTRAL_EXECUTION_LIFECYCLE_CONTRACT_FORMAL_EXECUTION_HELD`.

This milestone defines immutable lifecycle evidence and retry eligibility. It
does not launch a process, contact a host, execute a road-traffic model,
authenticate a reported failure, persist a receiver artifact or authorize
formal research execution. It establishes no empirical effect, causal
mechanism, resilience benefit, field-control effectiveness or Nature-family
submission readiness.

## Strict lifecycle and result boundary

One attempt may advance only through the exact prefix

`PLANNED -> ADMITTED -> DISPATCHED -> WORKER_STARTED ->`
`MODEL_RECORD_READY -> RECEIVER_COMPLETE`.

Each event binds the fixed pre-result attempt identity, its exact ordinal, its
predecessor digest and state-specific evidence. A public standalone event
validator requires the complete predecessor chain; an isolated later-state
event cannot authenticate its own history. State skipping, repetition,
rollback, cross-attempt predecessors and a re-signed broken chain fail closed.

The completion-evidence and outer-unresolved-evidence constructors likewise
require the complete predecessor chain for their target event and invoke the
public chain validator. They cannot mint a valid-looking evidence object from
an isolated self-consistent later event. Exact runtime field-name schemas are
also checked for the lifecycle event, outer unresolved evidence, retry ancestor
binding and complete lifecycle record.

Only the worker boundary may produce `MODEL_RECORD_READY`, and its model status
is exactly `SUCCESS` or `FAILED`. Launcher, bootstrap, transport and receiver
failures are outer failures whose terminal disposition is `UNRESOLVED`. They
cannot be rewritten as model `FAILED` records. Conversely, a numerical model
failure requires an actual failed model record and quarantine; it cannot be
converted into an outer infrastructure absence.

## Admission and PRE_RESULT ordering

The admission receipt is constructed before the pre-result attempt identity.
It binds execution scope, traffic semantic, implementation, source snapshot
and archive, host role, runtime stack, dependency closure, host-identity
receipt, thread environment, shard, scheduled repeat, admission identifier and
request digest. It excludes the attempt identifier and every result or
completion receipt. The later `PRE_RESULT` identity binds the admission digest
without feeding the attempt identity back into admission, so the graph is
acyclic.

Changing an admission or attempt creates a distinct attempt identity but does
not change the scientific semantic. Retry ancestors, when a future trusted
successor permits them, must retain the same traffic semantic and scheduled
repeat, use unique pre-result identities and bind the complete immutable parent
record chain.

## Receiver persistence states

Receiver persistence is explicit: `NOT_STARTED`, `PENDING`, `PARTIAL` or
`COMPLETE`. A model record alone remains `PENDING`. A partial artifact requires
partial evidence and can never claim completion. `COMPLETE` requires both the
strict terminal lifecycle event and separate post-result completion evidence;
the contract also requires a successor receiver to write its completion marker
last. This module validates records only and does not implement that receiver.

The completion evidence now binds a `receiver_validation_receipt_sha256`, not
the final completion marker. The frozen acyclic order is receiver validation
receipt -> post-result completion evidence -> `RECEIVER_COMPLETE` event ->
complete lifecycle record -> final marker. The final marker may bind all prior
objects, but its digest is absent from the lifecycle record. The legacy
`receiver_completion_receipt_sha256` argument is rejected. This prevents a
would-be final marker from being required to hash a record that recursively
requires that same marker.

## Retry policy and red-team correction

The intended upper bound remains one original attempt plus at most two retries.
Only an `UNRESOLVED` attempt that stopped before any model record and was
classified as `TRANSIENT_INFRASTRUCTURE` can even be a structural retry
candidate. Numerical, configuration, validation, internal and scientific
failures cannot be automatically retried to obtain a passing result.

Initial review found that a caller-selected 64-hex value named as an
authentication receipt could unlock retry. That was a P1 defect: a self-hashed
report is integrity metadata, not authentication. The corrected contract calls
it a reported-failure receipt, states explicitly that it is not authentication,
and byte-binds the existing environment-admission document that makes the same
trust limitation explicit.

No fixed external trust anchor or trusted failure-receipt schema exists in this
version. Therefore `automatic_retry_is_eligible` always fails closed and retry
children cannot be constructed. A separate predicate may identify a structural
candidate, but it grants no execution authority. The configured maximum of two
retries is a bound for a future successor with independently verified trust;
it is not active authorization in this contract.

This closure is enforced in local record validation as well as the public
constructor and full validator. Directly instantiating and re-signing a record
with a nonempty retry chain or positive retry index cannot create a dormant
exception to the closed authorization state.

## Byte identities and author-side verification

The corrected file identities are:

- lifecycle configuration:
  `8d1f562d43c723a032b0122c4a4d7b4454b3303ba1bdb7c61aff3207551ccd6c`;
- lifecycle module:
  `e16f1c0e211213439c47def9793fdbd2f88500cf89d07abffc678e1e6045f137`;
  and
- lifecycle tests:
  `eb573366dbbeed5d61167b086bc03a3ba7277fb187a3be7224509a2c8a75e756`.

The final author-side focused suite passes 46 tests and the combined
bound-execution, attempt-record and lifecycle regression passes 118 tests. Ruff
lint and format checks, Python bytecode compilation and tracked/untracked
whitespace checks pass.

Independent read-only review of these exact final bytes reran all 46 focused
tests, exercised 29 independently constructed lifecycle and attack cases, and
passed a second 36-case mutation review. It confirmed complete predecessor-chain
requirements for completion and outer evidence, constructor-level rejection of
every nonempty retry chain while authorization is closed, exact field schemas,
and the one-way receiver-validation-to-final-marker order. Ruff lint and format
checks, bytecode compilation and Git whitespace checks also passed. The review
reported no unresolved P0, P1 or P2 defect. Object-level evidence validators
check their closed fields and digests; provenance completeness remains the
responsibility of the full-chain constructors and complete lifecycle-record
validator, as the contract requires.

## Remaining blockers before formal server execution

Formal research execution remains held. At minimum, the project still needs:

1. a fixed trust anchor and independently verifiable infrastructure-failure
   receipt schema before any automatic retry can be enabled;
2. an authenticated immutable source archive and dependency closure;
3. a Linux completion-last, crash-preserving, no-overwrite receiver;
4. authenticated host/runtime admission and completion evidence; and
5. result-neutral cross-runtime calibration with frozen numerical-equivalence
   bounds.

Until those boundaries close, an absent or partial computation remains
`UNRESOLVED`; it cannot be silently retried, discarded, imputed or counted as a
model failure or scientific sample.
