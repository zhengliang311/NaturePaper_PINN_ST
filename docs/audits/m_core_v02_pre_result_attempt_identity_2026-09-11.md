# M-Core v0.2 pre-result attempt-identity correction audit

## Scope and non-submission boundary

This is an internal reproducibility and scientific-software assurance record
for the synthetic urban road traffic network study. In this document,
"network" means a road transportation network only. Internal version, hold,
workflow, review and digest language in this record must not be copied into a
manuscript or Supplementary Information.

Status: `PRE_RESULT_ATTEMPT_IDENTITY_BOUND_FORMAL_EXECUTION_HELD`.

This correction does not run a road-traffic experiment and establishes no
empirical effect, causal mechanism, resilience benefit, field-control
effectiveness or Nature-family submission readiness. It supersedes the
attempt-identity and within-pair receipt statements in
`m_core_v02_g3_bound_attempt_raw_pairing_2026-09-11.md`; the earlier audit is
retained as a historical record rather than rewritten.

## Defect and scientific risk

The earlier `ExecutionAttemptIdentity` admitted
`host_completion_receipt_sha256` and `runtime_receipt_sha256`. Both are
post-result evidence: they can be produced only after a worker has completed
or failed. Requiring them while constructing a pre-run identity creates an
impossible placeholder or digest-cycle pressure. It also weakens the
separation between result-neutral placement and result-bearing completion
evidence.

If left unresolved, that ordering defect could allow a completed result to
influence the identifier presented as having been fixed before execution. It
would therefore undermine failure preservation, no-overwrite receipt handling
and interpretable comparisons across processor and software environments.

## Corrected pre-result identity

`ExecutionAttemptIdentity` is now explicitly a `PRE_RESULT` identity. Its
digest contains, in fixed order:

1. execution scope and host-neutral traffic-execution semantic digest;
2. implementation and immutable source snapshot/archive identities;
3. host role, runtime-stack identity and digest, and dependency-closure
   manifest digest;
4. the pre-admission host-identity receipt and the admission receipt; and
5. thread environment, shard, scheduled repeat and unique attempt identities.

The dataclass layout, canonical payload and configuration field list are
checked against one shared ordered schema. The two post-result receipt names
are rejected as constructor keywords and are forbidden at any depth of the
pre-result identity configuration. `execution_scope` is now explicitly
included in the attempt digest and explicitly excluded from the scientific
semantic identity.

`admission_receipt_sha256` is required because scheduler admission is known
before worker execution but is specific to the admitted attempt. Changing the
admission receipt changes the pre-result attempt digest and the attempt-record
artifact digest. It does not change the host-neutral traffic semantic digest
or a successfully reconstructed scientific-result payload digest.

## Result and completion separation

Worker outcome or failure evidence is not allowed to backfill the pre-result
identity. A later durable artifact layer must instead bind an acyclic evidence
sequence:

`source and host intent -> admission -> pre-result attempt identity -> worker
record -> host/runtime completion evidence -> receiver completion`.

Host/runtime completion receipts therefore remain required for formal server
evidence, but they must be sibling post-result artifacts bound to the fixed
pre-result identity and worker record. They are not fields of that identity.
The receiver completion record must be written last and must never convert a
partial transaction into a successful one.

## Raw-response pairing consequence

The reference and perturbed members of one finite-amplitude traffic response
must now have the same admission receipt in addition to the same source,
implementation, host, runtime, dependency closure, thread environment and
scheduled repeat. Only semantic identity, shard, attempt identifier and record
content digest may differ as execution-instance fields. The previous allowance
for completion/runtime receipts to differ inside the pre-result identity is
removed because those receipts no longer belong to that identity.

This rule preserves same-environment pairing. Cross-processor or cross-runtime
replays remain separate numerical-compatibility observations; they are not
scientific replicates and cannot replace either member of a paired traffic
response.

## Byte-bound configuration identities

The corrected configuration identities are:

- bound execution:
  `6b30d14ba1abed49b486cf329f25334238ba96de1158b48fae52d80094a56bf2`;
- failure-preserving execution attempt:
  `23a0cbf9c18469cc156776013a1848418a5c93be5a192e8f948baada9154fc43`;
- raw-response pairing:
  `2b14ff549238b893105fc4f8f150d13ecde11ca4279abd910877ce0205e2677e`;
- finite-amplitude input norms:
  `8bd1e6cb9676aee855507922921e8cceb85f41b7208262b722e5cb5d81e996a7`;
  and
- nonzero pre-event queue software fixture:
  `01c5a76c2f041d9c6572ca59bda11fa9c1360b3fc5d185dcf9be179c8e36c8bd`.

The last two configurations changed only because their transitive dependency
bindings now point to the corrected upstream configuration bytes.

## Verification boundary and remaining blockers

The validation suite includes adversarial old-keyword rejection, recursively
nested forbidden-field rejection, exact dataclass/payload layout checks,
admission-receipt sensitivity and admission-mismatch raw-pair rejection. It
also verifies that an admission change leaves the reconstructed traffic
scientific-result digest invariant while changing attempt-specific artifacts.

The five non-overlapping related suites pass 215 of 215 tests. Their first
joint run passed 214 tests and exposed one stale frozen expectation for the
finite-input inventory and session-receipt digests after the upstream identity
bytes changed. Only those two expected literals were updated; the finite-input
suite then passed 94 tests and the pre-event queue suite passed 21 tests. The
independently rerun complete raw-pairing suite passes 28 tests with warnings
treated as errors. An additional independent adversarial selection passes
eight tests, and two downstream canonical-lock tests pass. Ruff lint and
format checks, Python bytecode compilation and Git whitespace checks pass.

Independent review reports P0/P1/P2 = 0. It recomputed 57 declared path--SHA
bindings across the bound execution, attempt, raw pairing, finite-input and
pre-event queue configurations; every binding matches the current bytes and
the dependency graph contains no result-to-preidentity back edge. These are
local software and rejection tests, not traffic research observations.

Formal server execution remains held. This correction closes the pre-result
identity cycle only. It does not yet provide the required lossless durable
artifact codec, completion-last crash-preserving receiver, outer unresolved
lifecycle, infrastructure-only retry limiter, authenticated source bundle,
host/runtime receipt producers or frozen cross-runtime equivalence threshold.
Those layers must close and receive independent review before any formal
road-traffic research run is dispatched.
