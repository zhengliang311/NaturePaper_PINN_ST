# M-Core v0.2 G3 reference closure, bound execution and raw-response audit

## Scope and non-submission boundary

This is an internal reproducibility and scientific-software assurance record
for the synthetic urban road traffic network study. In this document,
"network" means a road transportation network only. Internal version, hold,
workflow, review and digest language in this record must not be copied into a
manuscript or Supplementary Information.

Status: `RAW_RESPONSE_SOFTWARE_CONTRACT_BOUND_FORMAL_EXECUTION_HELD`.

This milestone implements a deterministic local software fixture. It does not
run an authorized road-traffic research experiment and establishes no
empirical effect, causal mechanism, field-control effectiveness, resilience
benefit or Nature-family submission readiness. The controlling scientific
scope is the v2.2 research plan and SOP, especially the requirement to freeze
the augmented input, finite-amplitude response, active sets, solver grids,
norms and paired context before a research run.

## G3 same-grid reference closure

The earlier 95-member G3 hash selection did not contain every canonical
same-grid reference needed by its selected positive perturbations. Sixteen
additional G3 execution rows are now included solely as reference support.
They are selected deterministically by the required-reference closure of the
unchanged 95-member hash-selected set; they do not change the selection and
are not new logical measurements or scientific samples.

The current roster contains:

- 1,272 logical design rows and 954 canonical scenarios;
- 2,862 standard-grid execution rows across G0--G2;
- 95 hash-selected G3 rows plus 16 G3 reference-support rows;
- 26 explicitly excluded legacy execution rows; and
- 2,999 total execution rows in the retained development roster.

The 16 support rows have G3 candidate ranks
`241, 242, 283, 473, 548, 566, 569, 599, 657, 695, 768, 808, 853, 890, 947,
949`. Their role is `REFERENCE_ONLY`: they may serve as a same-grid reference
for an otherwise eligible positive G3 perturbation, but may never serve as a
perturbed member or logical-measurement anchor.

The complete strict-subcritical execution axis crosses U60, U80 and U90 with
PF0, PF1 and PF2. It therefore contains 26,757 semantic executions: 26,613
measurement-scheduled executions and 144 G3 reference-support executions.
U80 remains the primary operating-point sensitivity; U60 and U90 are
supporting sensitivities. U100 remains analytical-only and is not executable
under this contract. These are planned computations, not independent
statistical observations.

## Bound two-segment traffic execution

The bound-execution layer joins one current roster row to the matched fixed
union road network, queued source boundary, signal plan, partial-FIFO
restriction, base/perturbed initial state and operating-point arrival. It
enforces the following traffic semantics before returning any outcome:

- the PRE_EVENT segment ends at the exact state used to initialize ANALYSIS;
- the capacity-event family shares its paired pre-event traffic state, while
  the initial-state family applies its frozen state perturbation only at the
  analysis boundary;
- source arrival, admitted flow, external queue and sink discharge retain one
  augmented conservation ledger;
- movement demand `D`, exogenous signal/event capacity `K` and realized flow
  `F` are retained on N+1 boundaries with `F <= D` and `F <= K`;
- the terminal N+1 diagnostic is a dry run and does not advance traffic state,
  source queue or cumulative flow; and
- dormant movements retain exact positive zero, including signed-zero checks.

The host-neutral scientific outcome digest excludes run-attempt identity. The
attempt artifact retains host/runtime identity separately. The public
validator reconstructs the bound relationships instead of trusting a supplied
self-consistent digest.

## Failure-preserving attempt records

One attempt has exactly eight ordered stages, from bound-execution validation
through outcome validation. `SUCCESS` and `FAILED` are mutually exclusive. A
failed attempt retains its exact completed-stage prefix, typed stage evidence,
failure class, error-payload digest and traceback digest, and it never receives
a scientific-result digest.

Completed-stage evidence is revalidated against the current bound execution
and the preceding retained stage. A successful record is also cross-bound to
the components of its fully validated outcome. This closes the earlier path in
which arbitrary stage digests could be replaced and consistently re-signed.

A retry is a child record and never overwrites its parent. It binds the parent
attempt identity, record artifact, failure evidence, exact `FAILED` status and
retry index. Public validation of a retry requires the complete ordered parent
chain from index zero to the direct parent, so a child cannot independently
assert an ambiguous or successful parent.

## Logical-anchor-preserving raw responses

The raw-response layer maps retained logical design rows to same-grid
reference/perturbed executions. It preserves the logical event-location,
recovery, direction and zero-dose anchor even when a zero-dose alias reuses one
physical no-perturbation outcome. A positive perturbation cannot self-pair;
only a declared zero alias may self-pair, and then both sides must use the same
successful outcome.

The catalog contains exactly 29,394 raw response pairs:

- each of G0--G2 contains 936 positive logical pairs and 120 zero aliases per
  partial-FIFO/operating-point context;
- G3 contains 94 selected positive anchors and four logical aliases of its one
  selected zero parent per context; and
- the complete catalog crosses three partial-FIFO structures and U60/U80/U90.

Each pair materializes 64 raw coordinate responses from four traffic
coordinates, four active sets and four horizons. This gives 1,881,216 raw
coordinate objects. Applying the three separately retained output norms gives
5,643,648 raw numerator measurement rows. A further 5,832 structurally
inapplicable contexts remain explicit and have no execution attempts. Counting
their 192 measurement definitions yields 6,763,392 logical-context rows in the
complete design view.

Every retained coordinate is re-extracted from the two fully validated traffic
outcomes through the existing output-coordinate API, and the
perturbed-minus-reference numerator is reconstructed before validation. A
self-consistent replacement that is not equal to those reconstructed values is
rejected. The layer does not define an input denominator and does not compute a
directional gain.

The catalog is fully rebuilt and checked once at the receive boundary. That
boundary emits an immutable validated session with indexed, constant-time plan
lookups for a batch. Per-pair operations retain full execution, attempt,
outcome and coordinate validation without rebuilding the 29,394-member catalog
for every response.

## Within-pair implementation and runtime equality

Reference and perturbed outcomes in one raw pair must share the implementation,
source snapshot and archive, host role and host identity, runtime-stack identity
and digest, dependency closure, thread environment and scheduled repeat. Only
fields that identify distinct execution instances, including completion/runtime
receipts, shard and attempt identity, may differ. Cross-host or cross-runtime
replays are separate compatibility observations and cannot be substituted for
one member of a raw finite-difference pair.

This rule prevents a difference in processor, numerical library, dependency
stack or source snapshot from being absorbed into a small traffic-perturbation
response. A later cross-machine contract must quantify numerical sensitivity
and freeze a comparison threshold before any compatibility evidence is pooled
or used to support scientific robustness.

## Verification evidence

The independently rerun focused suites pass 38 bound-execution tests, 28
failure-preserving attempt tests and 27 raw-response pairing tests with
warnings treated as errors. The complete `tests/mechanisms` directory passes
904 tests and the complete `tests/physics` directory passes 470 tests, also
with warnings treated as errors. Ruff lint and formatting, Python bytecode
compilation, package-export smoke checks and Git whitespace checks pass for the
current milestone files.

The byte-bound configuration identities are:

- bound execution:
  `3bdd8d557b5af015cad0b54ce188a87a46589bd759627771512c27954ad92063`;
- failure-preserving execution attempt:
  `eca399f2148ecb64492c7e13866b0fe4c261001b8eb0be00f63888371a22afd4`;
  and
- raw-response pairing:
  `3f8f341e13827816c6dd36595a1cd00cbf7423e55a70a8cfab6cfda30dba92c0`.

These digests detect byte drift inside the checked repository. They are not
external authenticity receipts or scientific evidence. All tests above use
local software fixtures and stated rejection cases only.

## Remaining blockers before a research run

Formal server execution remains held. The next required closures are:

1. freeze family-specific physical input coordinates, units, scale operator
   and L1/L2/L-infinity norms without using outcomes to choose a scale;
2. distinguish capacity-field, initial-state, event-position, recovery and
   behaviour perturbations rather than treating scenario labels as a common
   input radius;
3. implement an authenticating no-overwrite archive/receiver and failure-aware
   shard protocol that binds source, dependency, host and returned artifacts;
4. freeze cross-runtime numerical-equivalence tolerances using an explicitly
   non-scientific calibration exercise;
5. add a nonzero PRE_EVENT source-queue fixture and independent replay of the
   complete raw-response path; and
6. only after these software and evidence boundaries pass, create committed
   server archives and begin the predeclared exploratory traffic experiments.

Even after those steps, calibration to observations, external cities,
prospective prediction, independent endpoints and safe intervention evidence
remain necessary for any Nature-family claim.
