# F-H1 RFC 3161 plan-anchor policy structural pilot — 2026-09-02

## Decision

The policy and request-envelope layer is structurally admissible for continued
development, but it is not an external-anchor validator and supplies no validated
anchor evidence. No scientific claim, cadence-conformance claim, or F-H1 inclusion
decision changes in this pilot.

## Scope reviewed

The review covered the new registered-policy and plan-request module, its directed
tests, the F-H1 v0.2 cadence-plan replay contract, and the existing external-anchor
report predicate in the reconciliation specification. Primary RFC, OpenSSL, and
GlobalSign materials were compared with a non-project canary response. No project
plan, source query, access credential, traffic datum, or unpublished result was sent
to a timestamp service.

## Findings closed in this layer

- The request binds the complete original v0.2 manifest file rather than its body
  hash or v0.1 projection.
- Provider, policy OID, algorithms, signer, intermediate order, root, CRL locations,
  nonce requirement, `certReq`, ESSCertIDv2, exclusive timestamping EKU, accuracy,
  resource limits, and downstream schemas are exact registered values.
- A re-signed JSON policy cannot select alternate trust, algorithms, or limits.
- The plan's exact frozen policy bytes reproduce the manifest digest before an
  envelope is derived.
- The request's domain separator, role, null cut, full-file subject digest, policy
  digest, and complete-file message imprint are unambiguous.
- Exact temporal headroom succeeds; one microsecond less fails.
- A valid plan or policy replacement during derivation is detected.
- Request derivation no longer obtains the public full-slot bytes or parsed-slot
  views merely to identify the first start boundary. It uses the mechanically
  equivalent, already-validated manifest relation.
- The nonce floor was raised from 8 to 16 octets and a fixed CSPRNG positive-integer
  generation profile was added.
- Explicit request, response, certificate, CRL, and whole-bundle limits were frozen
  into the policy and attacked individually in tests.

## Independent red-team findings

No P0 finding was identified because the implementation cannot emit `VALID` or an
anchor-validation report. Three P1 seams were identified:

1. redundant retention and re-expansion of the potentially large planned-slot
   corpus;
2. absence of transaction nonce and exact `TimeStampReq` DER from the plan envelope;
3. a validator-profile digest without a canonical profile codec.

The first was reduced in this layer by eliminating the request module's unnecessary
full-slot views. The remaining unavoidable replay cost belongs to the upstream plan
bundle implementation and will be addressed separately if maximum-size plans are
admitted. The second is intentionally assigned to the evidence bundle: the plan
envelope is the stable scientific precommitment, while the exact DER request and its
nonce are transaction evidence. The third remains open and blocks validation-report
issuance.

The red team also required exact four-certificate ordering, exact three-CRL issuer
mapping, encoded and decoded byte budgets, and a single canonical evidence-bundle
digest for `anchor_token_sha256`. These are acceptance conditions for the next
layer.

## Tests

After the policy-resource, nonce, and memory-path changes:

```text
pytest tests/evaluation/test_fh1_external_anchor_rfc3161_plan_v01.py
       tests/evaluation/test_fh1_cadence_plan_v02.py
103 passed
```

Ruff formatting and lint checks passed, and `git diff --check` reported no whitespace
errors. This is software-contract evidence only; no remote scientific experiment was
required or run.

## Machine-effect assessment

Policy and request bytes use canonical JSON, integer microsecond arithmetic,
complete-file SHA-256 digests, and fixed UTC text. Their outputs are intended to be
identical across machines. Future CMS and X.509 validation can depend on library,
configuration, and trust-store behavior unless those are frozen. Therefore the next
validator profile must bind exact implementation and cryptographic runtime identities,
and reports produced under different profiles must remain separately identified.

## Residual blockers

The following remain hard blockers for `VALIDATED_EXTERNAL_ANCHOR`:

- no canonical validator-profile artifact or exact runtime replay;
- no strict DER request generator/parser and nonce-response match;
- no bounded canonical response, certificate, and CRL evidence bundle;
- no CMS signature, ESSCertIDv2, timestamp-only EKU, certificate path, token policy,
  accuracy, or generation-time revocation verification;
- no fail-closed report factory; and
- no corpus-cut role or reconciliation integration.

The next implementation step is the canonical validator profile plus request/evidence
bundle. Until all blockers close, anchor fields in the F-H1 reconciliation remain
`NOT_SUPPLIED` or `SUPPLIED_NOT_VALIDATED`; they must never be promoted by assertion.

