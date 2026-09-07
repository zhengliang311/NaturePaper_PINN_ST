# F-H1 RFC 3161 dual-role request contract v0.2

## Status and scope

This is an internal reproducibility contract for the prospective F-H1 urban
road-traffic evidence-acquisition cadence. The implementation is
`src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_plan_v02.py`.

The contract deterministically identifies two different scientific records:

1. the exact cadence-plan manifest that must exist before the first permissible
   acquisition time; and
2. the exact receipt-corpus-cut manifest that must be formed no earlier than the
   final planned completion deadline.

It produces only provider-unconfigured, unvalidated request transcripts. It does
not construct DER, generate a nonce, contact a timestamp authority, perform HTTP,
accept a response, parse CMS or TSTInfo, validate a certificate path or
revocation evidence, issue a validation report, authorize data acquisition, or
authorize any road-traffic experiment. Every public artifact exposes the same
nine exact negative predicates:

```text
provider_configured = false
network_submission_allowed = false
network_activity = false
validation_performed = false
report_issuance_allowed = false
report_issued = false
authorization_issued = false
research_execution_allowed = false
production_qualified = false
```

The word “network” in the negative transport predicates refers to computer
transport performed by this utility. The scientific network studied by the
project is an urban road-traffic network.

This document is part of the non-submission reproducibility archive. Internal
contract names and qualification language are not manuscript or Supplementary
Information terminology.

## Public construction and replay surface

The public builders are:

```text
build_validator_source_closure_v02
build_validator_runtime_closure_v02
build_validator_profile_v02
build_anchor_validation_policy_v02
derive_plan_manifest_request_envelope_v02
derive_receipt_corpus_cut_request_envelope_v02
build_dual_role_unvalidated_request_bundle_v02
```

Retained envelope bytes are checked by:

```text
load_and_replay_plan_manifest_request_envelope_v02
load_and_replay_receipt_corpus_cut_request_envelope_v02
load_and_replay_dual_role_unvalidated_request_bundle_v02
```

Replay reconstructs the artifact from the complete current sources and requires
byte-for-byte equality with the retained file. It is not cryptographic response
validation. All returned types remain explicitly `Unvalidated`.

No generic-role builder, provider URI, network client, submission function,
response validator, or legacy v0.1 RFC 3161 import is exposed by this module.

## Exact identity chain

Let:

- `S` be the caller-designated validator source-closure file;
- `R` be the caller-designated validator runtime-closure file;
- `P` be the canonical validator-profile file;
- `V` be the canonical anchor-validation-policy file;
- `M` be the complete original v0.2 cadence-plan manifest file;
- `L` be the complete planned-slots JSONL file;
- `C` be the complete receipt-corpus-cut manifest file;
- `I` be the complete segment-manifest-index JSONL file;
- `E_plan` and `E_cut` be the two canonical request-envelope files; and
- `B = E_plan || E_cut` be the exact two-record canonical JSONL bundle.

The implementation replays the following relationships:

```text
SHA256(S) = P.source_closure_file_sha256
SHA256(R) = P.runtime_closure_file_sha256
SHA256(P) = V.validator_profile_file_sha256
SHA256(V) = M.anchor_validation_policy_sha256
SHA256(L) = M.slots_jsonl_sha256
SHA256(I) = C.segment_manifest_index_jsonl_sha256

SHA256(M) = E_plan.subject_sha256
SHA256(M) = E_cut.parent_plan_manifest_file_sha256
SHA256(C) = E_cut.subject_sha256
SHA256(V) = E_plan.anchor_validation_policy_file_sha256
SHA256(V) = E_cut.anchor_validation_policy_file_sha256

B = exact_bytes(E_plan) || exact_bytes(E_cut)
SHA256(B) = bundle.canonical_file_sha256
```

All digests above cover complete files, including each canonical artifact's body
self-hash and terminal LF. A body self-hash, projection digest, or digest of an
in-memory surrogate is not interchangeable with a complete-file digest.

The source and runtime closures are opaque byte strings, not claims that the
bytes are sufficient, correct, or currently executing. They use distinct private
factory roles so equal byte content cannot erase the semantic source/runtime
distinction. A later configured validator profile must define and verify the
required contents of those closures; this provider-unconfigured schema cannot be
mutated into that profile.

## Canonical artifacts

Every JSON artifact is UTF-8, ASCII-escaped, key-sorted, compact, and terminated
by exactly one LF. Duplicate keys, carriage returns, extra records, non-finite
numbers, non-canonical encodings, wrong exact types, unbounded content, and schema
or key-set drift fail closed. Decoder `ValueError`, overflow, and recursion errors
are normalized to `FH1ExternalAnchorRFC3161PlanV02Error`; process-control and
memory-exhaustion exceptions are not swallowed.

### Provider-unconfigured validator profile

`FH1-RFC3161-VALIDATOR-PROFILE-v0.2` contains only:

```text
schema_version
source_closure_file_sha256
runtime_closure_file_sha256
the nine negative predicates
validator_profile_body_sha256
```

It contains no provider URI, trust anchor, intermediate or signer certificate,
policy OID, algorithm suite, revocation policy, or report schema. Therefore it is
not the dedicated-R45 production profile and cannot be used to submit or validate
a timestamp transaction. Adding any such authority requires a new schema and a
new prospective cadence plan.

### Non-authorizing policy

`FH1-RFC3161-ANCHOR-VALIDATION-POLICY-v0.2` binds the complete validator-profile
file and repeats all nine negative predicates. The cadence plan binds the exact
complete policy bytes. A re-self-hashed replacement policy is rejected because
its rebuilt complete file differs from the plan's semantic closure.

### Request envelopes

Both `FH1-RFC3161-ANCHOR-REQUEST-ENVELOPE-v0.2` roles use this exact key set:

```text
schema_version
role
request_domain_separator
subject_sha256
anchor_validation_policy_file_sha256
parent_plan_manifest_file_sha256
corpus_cut_at
required_plan_anchor_at_or_before
required_corpus_cut_at_or_after
the nine negative predicates
validation_result
request_envelope_body_sha256
```

The role-specific forms are fixed:

| Property | `PLAN_MANIFEST` | `CORPUS_CUT_MANIFEST` |
|---|---|---|
| Domain separator | `FH1-RFC3161-ANCHOR-REQUEST-v0.2:PLAN_MANIFEST` | `FH1-RFC3161-ANCHOR-REQUEST-v0.2:CORPUS_CUT_MANIFEST` |
| Subject | complete `M` | complete `C` |
| Parent-plan digest | null | `SHA256(M)` |
| Cut time | null | exact `C.corpus_cut_at` |
| Plan boundary | `plan_start_at - early_start_tolerance_microseconds` | null |
| Required cut boundary | null | final planned slot's `completion_deadline_at` |

For the cut role, `corpus_cut_at >= required_corpus_cut_at_or_after` is inclusive:
exact equality passes and one microsecond early fails. The established cadence
plan/corpus-cut bridge is replayed, must return the identical corpus-cut source
object, and the final-deadline predicate must return the exact Boolean `True`.

`validation_result` is always `UNVALIDATED`.

## RFC 3161 message-imprint boundary

The only digest exported for a future timestamp request is:

```text
message_imprint_sha256 = SHA256(exact canonical envelope file bytes)
```

It is never the bare subject digest. Consequently, the imprint commits together
to the role, domain separator, exact subject-file digest, policy-file digest,
parent-plan relationship, temporal constraint, negative authority state, body
self-hash, and terminal LF.

A future request layer must separately generate and retain exact DER, a fresh
nonce, the request policy OID, imprint algorithm, and certificate-request flag.
A future response validator must require exact request/response imprint, nonce,
and policy equality before evaluating CMS, certificate-path, ESSCertIDv2, EKU,
accuracy, or revocation predicates. None of that authority exists here.

## Dual-role retained bundle

`UnvalidatedRequestBundleV02.canonical_jsonl_bytes()` is exactly two records in
this order:

```text
E_plan
E_cut
```

There is no third record and no caller-selected role. The bundle retains exact
copies of both envelope files and replays them against the independently captured
plan, slots, policy, cut, and segment-index snapshots. Its exposed pair of
envelope-file digests and its whole-file digest are recomputed only after that
replay succeeds.

The retained-bundle replay entry point strictly parses the two canonical records,
rebuilds the complete bundle from its supplied sources, and then requires exact
byte equality. Reordering, adding a record, altering a field and recomputing the
body self-hash, replacing one envelope from another build, or changing a live
source is rejected.

## Snapshot and mutation defence

Construction captures detached exact `bytes` for all direct transitive inputs.
It computes envelopes only from those snapshots, invokes the established live
cadence/cut validators, and recaptures every source after each live check. This
detects ordinary mutation, time-of-check/time-of-use replacement, and A→B→A getter
behaviour. Stored snapshots changed to a `bytearray` are rejected even when their
content compares equal.

Factory-only exact public types and role-specific private provenance prevent
duck-typed objects, subclasses, constructor bypasses, and role swapping from
creating a valid artifact. Equivalent factory-issued closures with identical role
and bytes remain semantically equivalent; Python object identity itself is not a
scientific provenance claim.

Object immutability is a defensive programming property, not a trust boundary.
The replay rules deliberately detect `object.__setattr__` test mutations rather
than assuming they are impossible.

## Resource and machine boundaries

Opaque source and runtime closures are independently capped at 16 MiB. One
canonical JSON artifact is capped at 512 KiB; the two-record retained bundle is
capped at twice that value. Upstream cadence-plan, slot, corpus-cut, and index
files retain their own stricter limits.

For identical exact input bytes, canonical artifacts and SHA-256 identities are
independent of CPU, GPU, operating system, and server. This structural property
does not make numerical road-traffic results machine-independent. Scientific
results produced on different environments remain subject to the project's
environment-specific provenance, paired-comparison, equivalence, and heterogeneity
rules; machines and random seeds are not scientific samples.

## Qualification evidence and remaining boundary

The directed test suite covers canonical framing, complete-file binding, exact
roles and types, all nine negative predicates, temporal equality and one-
microsecond failure, parent/policy relations, complete-envelope imprints,
self-rehashed field attacks, cross-build replacement, retained byte replay,
record reordering/cardinality, mutable-snapshot substitution, A→B→A getters,
exact-Boolean deadline semantics, decoder error normalization, and absence of
network or legacy RFC 3161 imports.

Passing these tests qualifies only the deterministic, provider-unconfigured
request-transcript layer. Before an F-H1 external anchor can be reported as
cryptographically validated, separate prospective work must freeze and implement
a provider-specific schema; acquire and retain exact request/response and
certificate/revocation evidence; validate it using a runtime-bound, fail-closed
implementation; and issue a non-ambiguous report linked into the cadence
reconciliation. Until then, all external-anchor and research authorization claims
remain false.
