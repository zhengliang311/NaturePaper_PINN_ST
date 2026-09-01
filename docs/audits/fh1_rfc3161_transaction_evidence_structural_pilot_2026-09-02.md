# F-H1 RFC 3161 transaction-evidence structural pilot — 2026-09-02

## Decision

The canonical validator-profile, strict request-DER, and self-contained
transaction-evidence layers are structurally admissible for continued implementation.
The request and bundle artifacts are explicitly
`FH1RFC3161UnvalidatedTimestampRequestV01` and
`FH1RFC3161UnvalidatedAnchorEvidenceBundleV01`; their loaders are replay APIs, not
validation APIs. They do not validate an RFC 3161 response and do not alter any F-H1
anchor status, cadence-conformance state, source inclusion decision, or scientific
conclusion.

## Closed findings

- The policy builder no longer accepts a free validator digest. It accepts only a
  factory-issued profile and derives the complete-file identity.
- The profile fixes offline trust, no validation-time network retrieval, strict
  semantic and cryptographic backend behavior, allowed PKI status, genTime precision,
  response-encoding policy, runtime identities, and cross-machine non-pooling.
- `generate_fh1_rfc3161_timestamp_request_v01` owns nonce generation and returns an
  unvalidated request artifact. Its strict replay API,
  `load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01`, binds the exact
  envelope imprint, registered SHA-256 parameters, TSA policy, an exactly 16-octet
  positive unsigned nonce magnitude, `certReq = TRUE`, and absence of extensions.
- Request generation detects an envelope or policy replacement during nonce
  acquisition.
- `build_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01` constructs one
  canonical unvalidated bundle binding the request, response, exact four-certificate
  path, exact three-CRL mapping, profile, policy, and plan envelope.
- Strict Base64, individual and aggregate byte limits, exact role order, pinned
  certificate fingerprints, CRL issuer/AKI mapping, complete CRLs, and body
  self-hash are replayed.
- The intended report token digest is the complete bundle-file SHA-256, preventing a
  response-only digest from leaving certificate, CRL, request, or profile evidence
  replaceable.
- `load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01` has no
  validation field and no report-producing capability. A deliberately changed
  response can be retained only as a new structural bundle with a different digest.
- `evidence_collected_at` is non-authoritative collector metadata. It is not evidence
  of request transmission, response receipt, token `genTime`, certificate validity,
  CRL freshness, or temporal precedence and cannot participate in a validity
  decision.

## Offline evidence qualification

One already captured GlobalSign public canary supplies its historical request,
response containing CMS, registered certificate-chain, and CRL bytes. The canary
digest is unrelated to project data. Its retained `historical_request.tsq` omits
`reqPolicy` and contains an eight-byte nonce, so it is intentionally incompatible
with the exact 16-octet, explicit-policy project request. The fixture is accepted
only as bounded structural input and a permanent negative validation case. It is
not a cryptographic positive control and must always fail the future project
request-response validator; no `evidence_collected_at` label can change that result.

No new project plan, query, traffic datum, credential, unpublished result, or
project-derived digest was sent to an external timestamp service in this pilot.

## Test result

The integrated profile, policy, plan envelope, request DER, evidence bundle, and
F-H1 v0.2 cadence-plan test selection completed with:

```text
171 passed
```

The three-module RFC 3161 profile/request/evidence selection completed with 116
passed; the evidence-bundle file itself completed with 20 passed. The fixture now
retains the historical request plus the four public certificates as strict DER, and
Ruff formatting and lint checks passed.

A broader F-H1 regression candidate completed with 1,400 passed in 1,840.44 seconds.
That run began before the final fail-closed exception normalization and fixed
response-digest assertion were applied; those two deltas are covered by the final
171-test integrated selection and the final 20-test evidence-bundle selection above.

Attacks cover fixed-profile semantic changes, arbitrary runtime identities, policy
replacement, noncanonical DER and Base64, negative/nonminimal/short/oversized nonce,
wrong algorithms and policy, false/non-DER `certReq`, extensions and trailing bytes,
wrong envelope imprint, request mutation with recomputed hashes, certificate
replacement/reorder, CRL reorder, profile/policy/plan substitution, object mutation,
unknown or duplicate JSON, member and whole-file size limits, and the explicit
distinction between structural response retention and validation.

## Machine-effect assessment

Plan envelope and request semantics are deterministic apart from the transaction
nonce. The exact nonce and request bytes are retained, so replay does not depend on
regenerating randomness. The validator profile declares OpenSSL executable,
configuration, portable runtime, source, Python, and cryptography identities; it
does not attest the running process. Every validation run must regenerate the
validator release manifest and OpenSSL runtime manifest, recompute their
complete-file digests and all direct runtime identities, and compare them with the
profile before report issuance. Different profiles yield different policy and
evidence identities and remain separate. The future cross-platform validation test
must require the same cryptographic conclusion over identical evidence while
preserving distinct runtime provenance.

## Residual blockers

No P0 structural capability leak is presently known because no object in this layer
can issue or represent `VALID`. Activation remains blocked on:

- strict TimeStampResp/CMS/TSTInfo semantic parsing;
- OpenSSL CMS signature verification plus independent semantic cross-check;
- ESSCertIDv2, signer SID, embedded-certificate, exclusive critical EKU, and fixed
  certificate-path validation at genTime;
- full CRL signature, time-coverage, scope, and target-serial checks;
- accuracy-interval comparison with the plan freeze and first-slot boundary;
- per-run regeneration of the validator release and OpenSSL runtime manifests and
  exact runtime/profile identity verification;
- fail-closed validation-report issuance; and
- corpus-cut request role plus v0.2 reconciliation integration.

Until every blocker is closed and independently red-teamed, anchor status remains
`NOT_SUPPLIED` or `SUPPLIED_NOT_VALIDATED`.
