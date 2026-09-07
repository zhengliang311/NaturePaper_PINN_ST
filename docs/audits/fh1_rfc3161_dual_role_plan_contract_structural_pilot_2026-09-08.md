# F-H1 RFC 3161 dual-role plan-contract structural pilot — 2026-09-08

> **Internal audit record — not submission material.** Version identifiers,
> qualification states, implementation gates, checks, and approval language in
> this record belong only to the reproducibility archive. They must not enter the
> scientific narrative, Methods, figures, tables, or Supplementary Information.

## Decision

The deterministic v0.2 dual-role request-transcript layer passes this bounded
structural pilot. It is suitable as non-authorizing infrastructure for separately
retaining:

1. a prospective cadence-plan request envelope; and
2. a receipt-corpus-cut request envelope formed at or after the final cadence
   deadline.

This decision does **not** qualify a timestamp provider, authorize network
submission, establish that a timestamp request or response exists, validate an
RFC 3161 token, or authorize road-traffic data acquisition or scientific
experiments. It does not advance the project-wide P0 state and does not support a
Nature-family scientific claim.

The implementation is:

```text
src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_plan_v02.py
```

Final pre-commit file SHA-256 at this review point:

```text
CC180B794D3875D2B3F9F3A894B89AA2A8E9EB1F7A9CD19DAEF3756480810FA6
```

The directed test file and its pre-commit SHA-256 are:

```text
tests/evaluation/test_fh1_external_anchor_rfc3161_plan_v02.py
99B24BE2EA6D9659DDABCA467AEB385B1A9F87159F78858D3DC166E2422E85B1
```

The repository checksum manifest remains the final complete-file identity source
after commit; these pre-commit values are recorded only to identify the reviewed
working-tree content.

## Motivation

The legacy request/evidence modules contain useful fixtures and parsers, but the
current F-H1 cadence design needs a narrower prospective contract with two
semantically different records. Reusing a generic subject-digest request would
leave role, policy, parent-plan, and temporal meaning outside the RFC 3161 message
imprint. Reusing the earlier provider profile would also risk implying that a
provider and trust path had already been qualified.

The v0.2 layer therefore begins with no provider authority, places all semantic
bindings inside the exact request-envelope bytes, and exports the SHA-256 digest
of those complete bytes as the only future message imprint.

## Reviewed invariant graph

The review traced the complete-file closure:

```text
source bytes ─┐
              ├─> provider-unconfigured profile ─> non-authorizing policy
runtime bytes ┘                                      │
                                                    v
planned slots ─> cadence-plan manifest ─────────> PLAN envelope
                         │                          │
segment index ─> corpus-cut manifest ──────────> CUT envelope
                         │                          │
                         └── parent/deadline ──────┘

retained pair = exact PLAN envelope bytes || exact CUT envelope bytes
future imprint for each role = SHA256(exact canonical envelope bytes)
```

Every arrow above is recomputed from complete canonical file bytes. The review
explicitly rejected use of plan or cut body self-hashes, a projected plan digest,
an in-memory surrogate digest, or the bare request subject digest as a substitute.

## Fail-closed authority state

The profile, policy, both envelopes, and bundle each require all of the following
to be the exact Boolean `false`:

```text
provider_configured
network_submission_allowed
network_activity
validation_performed
report_issuance_allowed
report_issued
authorization_issued
research_execution_allowed
production_qualified
```

All public artifact properties replay sealed state before returning. A changed
field, including a changed field followed by a correctly recomputed body
self-hash, fails source reconstruction or exact-file comparison.

The provider-unconfigured v0.2 profile intentionally contains no URI, provider
identifier, timestamp policy OID, certificate fingerprint, trust anchor,
algorithm suite, revocation rule, or validation-report schema. It must not be
described as the dedicated-R45 production profile. Adding those fields requires a
new schema and a new prospective cadence plan rather than mutation of a retained
v0.2 artifact.

## Role and temporal checks

The only admitted role order is:

```text
PLAN_MANIFEST
CORPUS_CUT_MANIFEST
```

Each role has a different fixed domain separator and factory provenance. There is
no generic role-selecting public builder. The cut envelope binds the complete
plan-manifest digest as its parent and uses the same complete policy-file digest
as the plan envelope.

The plan boundary is mechanically reconstructed as:

```text
plan_start_at - early_start_tolerance_microseconds
```

The cut boundary is the final planned slot's exact completion deadline. The
envelope and detached-snapshot replay require:

```text
corpus_cut_at >= final_completion_deadline
```

Equality is admitted; one microsecond early is rejected. The established cadence
plan/corpus-cut bridge is independently invoked and the deadline predicate must
return the exact Boolean `True`, not merely a truthy value.

## Snapshot and retained-file checks

Plan manifest, planned slots, plan-bound policy bytes, current policy bytes,
corpus-cut manifest, and segment-index bytes are captured as exact immutable
`bytes`. Construction derives canonical output only from those detached
snapshots, invokes live upstream validators, and recaptures sources after each
call. The directed tests exercise ordinary mutation, cross-build substitution,
mutable-but-equal replacement, time-of-check/time-of-use changes, and A→B→A
getters.

The bundle retains both exact envelope files, exposes their two complete-file
digests and a digest of their exact two-line JSONL concatenation, and uses the
fixed PLAN-then-CUT order. The retained replay API:

1. requires exact `bytes`;
2. strictly parses bounded canonical JSON or JSONL;
3. requires exactly two bundle records;
4. rebuilds the complete artifact from the supplied plan, cut, policy, source,
   and runtime closure;
5. requires byte-for-byte equality with the retained input; and
6. returns only an explicitly unvalidated type.

Thus recomputing an internal self-hash is insufficient to make altered retained
bytes pass replay.

## Independent review findings and resolutions

An earlier adversarial review identified the following material risks in a
superseded implementation snapshot:

- use of a bare subject digest rather than the complete envelope as the future
  message imprint;
- potential conflation of the provider-unconfigured schema with a production
  R45 profile;
- missing inclusive deadline replay inside the envelope;
- incomplete segment-index snapshotting and truthy rather than exact-Boolean
  deadline acceptance;
- mutable snapshot types and inconsistent error normalization;
- no exact retained dual-envelope serialization or byte replay; and
- bundle checks that did not independently commit to both exact envelope files.

The reviewed implementation resolves each item. The complete canonical envelope
digest is now the imprint; every authority predicate is negative; deadline and
bridge checks are repeated; source and index bytes are immutable exact snapshots;
the bundle is canonical two-line JSONL with per-envelope and whole-file digests;
and retained loaders reconstruct then compare exact bytes.

A second independent review found one additional P1 error-normalization defect:
Python 3.11+ can raise a bare `ValueError` when `json.loads` encounters an integer
longer than its configured conversion limit. Public replay could therefore fail
with a built-in exception instead of the module's deterministic error type. The
parser now preserves already-normalized module errors and wraps decoder
`ValueError`, `OverflowError`, and `RecursionError`. The reviewer reproduced the
real 5,000-digit integer case after the fix and confirmed the module error.

The final independent read-only review found no remaining P0 or P1 defect in the
bounded request-transcript scope. It separately checked complete-byte closure,
A/B/A and time-of-check/time-of-use handling, exact roles, inclusive deadline,
all nine negative predicates, bundle serialization and loaders, absence of
network/process/legacy-module dependencies, and the full-envelope imprint.

## Verification performed

The final local integrated selection was:

```text
PYTHONPATH=src;.
python -B -m pytest \
  tests/evaluation/test_fh1_external_anchor_rfc3161_plan_v02.py \
  tests/evaluation/test_fh1_cadence_plan_v02.py \
  tests/evaluation/test_fh1_discovery_poll_corpus_cut_v01.py \
  -q -p no:cacheprovider --basetemp <unique-workspace-directory>
```

Result:

```text
369 passed in 37.72s
```

The v0.2 directed subset contributes 267 tests. Coverage includes:

- exact canonical JSON/JSONL and self-hashes;
- exact source/runtime role and byte identity;
- complete-file policy, plan/slot, cut/index, and parent binding;
- all nine negative state fields across all public artifact classes;
- full-envelope message imprints distinct from bare subject digests;
- exact temporal equality and minus-one-microsecond rejection;
- re-self-hashed plan/cut field attacks;
- cross-build envelope substitution and role reordering;
- exact retained envelope and bundle replay;
- extra bundle records, record reordering, and wrong mutable input types;
- mutable or altered retained envelope storage;
- source mutation, A→B→A getter behaviour, and exact-Boolean predicates;
- normalized parser failure across profile, policy, envelope, and bundle access;
  and
- absence of network, subprocess, generic-role, and legacy v0.1 RFC 3161
  dependencies.

Static verification:

```text
ruff check: passed
ruff format --check: 2 files already formatted
py_compile: passed
```

All commands were local deterministic software tests. They did not run a
road-traffic simulation, train or evaluate a PINN, access a real study endpoint,
contact a timestamp authority, or use GPU1/GPU2. Therefore no scientific sample,
machine equivalence result, or external timestamp evidence was produced.

The post-test governance checks remained deliberately fail closed:

```text
pipeline DAG: valid; 20 stages; 25 gates; 0 errors
P0 scientific semantics: valid internal consistency; all authorization false
P0_READY=false
FILES_WITH_TBD=15
MACHINE_READ_ERRORS=0
SENSITIVE_ASSIGNMENTS=0
G0_GP0_READY=false
```

The readiness command's non-zero exit was the required result for unresolved
science, data, statistical, and independent-sign-off fields. It was not converted
into a pass merely because this software slice passed its own structural tests.

## Machine-configuration assessment

Canonical JSON, complete-file SHA-256, exact role ordering, and detached-byte
replay are deterministic for identical inputs and should not vary by CPU/GPU or
server. The structural tests are therefore appropriately local.

This conclusion is limited to the request-transcript software. Different machine
configurations can affect road-traffic simulation, numerical solvers, PINN
training, stochastic calibration, wall-clock performance, and even floating-
point branch behaviour. The project SOP therefore continues to require paired
candidate/comparator runs within one recorded environment, per-node/device
provenance, explicit environment-sensitivity and equivalence analysis, and no
pooling of machines or seeds as scientific samples.

## Provider-source boundary

The separate dedicated-R45 threat model was rechecked against primary protocol
and current official provider pages on 2026-09-08. At that access time the pages
listed an Offline R45 Timestamping CA 2025, a separate Timestamping Root R45, and
the `r45standard` timestamp-service URL. These mutable listings are sufficient
only to guide a future non-project provider-artifact acquisition. They do not
freeze a URI or DER fingerprint, prove current revocation state, qualify a trust
path, or validate a project anchor.

The committed non-project request capability probe performs no transport. A
separate operator-side manual observation reported an R45 policy and signer
label, but its request/response/certificate bytes are not treated as retained
project evidence. No fingerprint from either observation is authorized by this
pilot.

## Remaining blockers

This structural pass leaves the following necessary work outside its scope:

1. define a new provider-configured schema with exact URI, policy, algorithms,
   dedicated certificate path, resource bounds, and revocation roles;
2. prospectively bind that policy into a new cadence plan;
3. acquire and retain exact non-project provider certificates and CRLs before
   admitting their fingerprints;
4. generate and retain exact RFC 3161 request DER, nonce, response, CMS,
   certificates, CRLs, and acquisition diagnostics;
5. implement runtime-bound, offline, fail-closed response/path/revocation and
   temporal validation;
6. require exact request/response imprint, nonce, and policy replay;
7. issue a separately typed validation report and integrate it into cadence
   reconciliation; and
8. complete the project-wide P0 scientific, data, statistical, and independent
   sign-off requirements before any confirmatory road-traffic experiment.

Until those conditions are satisfied, the only defensible result is that the
dual-role request transcript is structurally reproducible and non-authorizing.
