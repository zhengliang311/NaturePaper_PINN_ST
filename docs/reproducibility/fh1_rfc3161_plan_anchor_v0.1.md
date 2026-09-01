# F-H1 RFC 3161 plan-anchor request contract v0.1

## Scope

This contract defines the prospective external time-anchor request domain for an
F-H1 v0.2 urban road-traffic acquisition cadence plan. It freezes one public RFC
3161 profile and derives the SHA-256 message imprint that may be submitted before
the first scheduled acquisition slot. The implementation is
`src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_plan_v01.py`.

The contract is deliberately pre-validation infrastructure. It does not contact a
timestamp authority, assert that a request was sent, parse a response, validate a
CMS signature or certificate path, evaluate revocation, or issue an external-anchor
validation report. Consequently, neither this artifact nor a structurally valid
request envelope can produce `VALIDATED_EXTERNAL_ANCHOR`.

The purpose is narrower: an independently retained token can later establish that
one exact, already-frozen cadence-plan file existed before prospective traffic-data
acquisition began. It does not establish source authorization, traffic-event
coverage, data quality, urban traffic-signal-control resilience, causal validity,
PINN performance, or a scientific result.

## Registered provider profile

Version v0.1 admits exactly one registered provider profile:

| Binding | Frozen value |
|---|---|
| Provider profile | `GLOBALSIGN-PUBLIC-RFC3161-R45-CODESIGN-2025` |
| Service | GlobalSign public RFC 3161 code-signing timestamp service |
| Protocol | RFC 3161 with RFC 5816 updates |
| TSA policy OID | `1.3.6.1.4.1.4146.2.3.2.2` |
| Message imprint | SHA-256, OID `2.16.840.1.101.3.4.2.1` |
| CMS digest | SHA-384, OID `2.16.840.1.101.3.4.2.2` |
| CMS signature | SHA-384 with RSA, OID `1.2.840.113549.1.1.12` |
| Token accuracy ceiling | 1 second |
| Request certificate flag | required |
| Nonce | required, at least 16 octets under the frozen CSPRNG profile |
| ESS signing-certificate attribute | ESSCertIDv2 required |
| Signer EKU | timestamping only, critical and exclusive |
| Revocation | offline full-chain CRL evidence evaluated at token generation time |

The signer, two timestamping intermediates, and self-signed root are pinned by the
SHA-256 digest of each complete DER certificate. The two intermediate fingerprints
are ordered from the signer issuer toward the trust anchor. The three CRL
distribution locations are likewise ordered by the certificate whose issuer status
they support. The exact values live in the implementation and the canonical policy
artifact; they are not caller-selectable.

Certificate replacement is not treated as transparent continuity. A provider
rotation requires a new reviewed policy artifact and a newly frozen plan. CRL URLs
are acquisition hints, not roots of trust. HTTP transport cannot confer authenticity;
the future validator must verify the signed CRL objects and their issuer, validity
interval, and relationship to the token generation time.

Profile selection was checked against the primary protocol and provider materials:

- RFC 3161, *Internet X.509 Public Key Infrastructure Time-Stamp Protocol*:
  <https://www.rfc-editor.org/rfc/rfc3161.html>
- RFC 5816, *ESSCertIDv2 Update for RFC 3161*:
  <https://www.rfc-editor.org/rfc/rfc5816.html>
- OpenSSL `ts` verification interface:
  <https://docs.openssl.org/master/man1/openssl-ts/>
- GlobalSign timestamping intermediate certificates:
  <https://support.globalsign.com/ca-certificates/intermediate-certificates/timestamping-intermediate-certificates>

The registered hierarchy and one-second accuracy were also observed in a fixed,
non-project canary response on 2026-09-02. That observation selects the frozen
profile; it is not evidence that any F-H1 plan was anchored.

## Canonical policy artifact

`FH1-RFC3161-ANCHOR-VALIDATION-POLICY-v0.1` is a single, UTF-8, LF-terminated,
canonical JSON object. It has an exact key set and contains:

- the fixed provider, algorithms, TSA policy, signer and trust-chain fingerprints;
- the fixed nonce, certificate-request, ESSCertIDv2, EKU, accuracy, and revocation
  predicates;
- the exact request-envelope, evidence-bundle, validation-report, and validator
  profile schema versions;
- the complete-file SHA-256 digest of the future canonical validator profile; and
- fixed request, response, certificate, CRL, and complete evidence-bundle resource
  limits.

`anchor_policy_body_sha256` is SHA-256 over the canonical object after removing that
field. The plan stores the SHA-256 digest of the complete policy file, including its
terminal LF and body self-hash. Loading a policy validates both hashes' domains and
every registered value; recomputing the body self-hash cannot authorize a different
provider, trust anchor, signer, algorithm, resource limit, or validator schema.

The policy currently binds a validator-profile digest before the validator-profile
codec exists. This is an explicit construction seam, not an authorization shortcut.
A later `VALID` report must supply canonical profile bytes, validate their schema and
semantics, and reproduce this digest. Until that layer exists, the policy and request
remain incapable of issuing a validation report.

## Plan request envelope

`FH1-RFC3161-ANCHOR-REQUEST-ENVELOPE-v0.1` contains exactly:

```text
schema_version
request_domain_separator
anchor_role
subject_schema_version
subject_file_sha256
anchor_validation_policy_sha256
corpus_cut_at
request_envelope_body_sha256
```

The fixed role is `PLAN_MANIFEST`; the fixed subject schema is the F-H1 v0.2 cadence
plan manifest; `corpus_cut_at` is null. `subject_file_sha256` is the SHA-256 digest
of the exact original v0.2 plan-manifest file. It is intentionally neither the
manifest body self-hash nor the digest of the v0.1 projection used for shared-core
replay. `anchor_validation_policy_sha256` is the digest of the exact policy bytes
sealed in that plan.

`request_envelope_body_sha256` covers the canonical object without that field. The
RFC 3161 message imprint is SHA-256 over the complete canonical request-envelope
file, including the body hash and terminal LF. Thus the TSA never receives the plan
or any traffic data, only a 32-byte digest derived from the envelope.

The envelope deliberately does not contain a nonce. A nonce identifies one network
transaction, whereas the envelope identifies the scientific precommitment. The
next evidence layer must retain the exact DER `TimeStampReq` and prove that it embeds
this envelope imprint, the registered policy OID, `certReq = TRUE`, and a compliant
nonce. It must then prove that the returned `TimeStampResp` repeats the same imprint,
policy, and nonce. The canonical evidence-bundle digest, not the response alone, is
the value intended for the validation report's `anchor_token_sha256` field.

## Derivation and temporal preflight

Only an exact factory-issued `FH1CadencePlanBundleV02` is accepted. Derivation:

1. replays the plan bundle and its v0.1 shared-plan projection;
2. takes the complete original v0.2 manifest bytes and the exact plan-frozen policy
   bytes;
3. requires the policy bytes to reproduce the manifest's policy digest and the
   report schema to agree;
4. mechanically derives the first slot's earliest allowed start as
   `plan_start_at - early_start_tolerance_microseconds`;
5. requires at least the one-second accuracy ceiling plus 60 seconds between
   `declared_frozen_at` and that earliest start;
6. builds and self-hashes the canonical request envelope; and
7. repeats plan and policy replay and rejects a changed snapshot.

The first-slot time is derived from the already-validated manifest rather than by
materializing the public full-slot view. This avoids an additional expansion of the
bounded, potentially very large planned-slot JSONL. The preflight only proves that a
timely anchor was feasible when the plan was declared frozen. A future validation
report must still prove the returned token's generation time and accuracy bound
strictly precede the first permissible acquisition start.

## Resource bounds

The registered policy fixes the following ceilings:

| Object | Ceiling |
|---|---:|
| Policy canonical JSON | 16 KiB |
| Request-envelope canonical JSON | 4 KiB |
| RFC 3161 request DER | 16 KiB |
| RFC 3161 response DER | 256 KiB |
| Certificates | exactly the registered four; maximum 4 |
| One certificate DER | 64 KiB |
| Certificate-chain DER aggregate | 256 KiB |
| CRLs | exactly one per registered chain position; maximum 3 |
| One CRL DER | 512 KiB |
| CRL DER aggregate | 1.5 MiB |
| Complete canonical evidence bundle | 4 MiB |

These are parser and retained-evidence limits, not scientific sample limits. The
future evidence codec must enforce encoded, decoded, per-object, aggregate, count,
and whole-bundle bounds before expensive parsing.

## Machine and implementation identity

The request envelope is deterministic for one exact plan and policy and should not
vary across CPU, GPU, operating system, or server. Cryptographic validation must be
machine-independent in conclusion but machine-bound in provenance: the canonical
validator profile will bind the exact validator source, cryptographic engines,
configuration, and versions used for a report. Reports from different machine
profiles remain distinct evidence and are not pooled as interchangeable runs.

## Present qualification state

The v0.1 implementation qualifies only the policy and plan-request domains. It has
directed tests for canonical framing, self-hashes, exact registered bindings,
resource-limit tampering, plan/policy replacement during derivation, original-v0.2
file identity, the exact temporal boundary and its minus-one-microsecond failure,
and avoidance of public full-slot materialization.

Outstanding work before any external anchor can be called validated is:

1. canonical validator-profile bytes and runtime identity verification;
2. exact DER request generation and strict request replay;
3. canonical response/certificate/CRL evidence packaging;
4. CMS, ESSCertIDv2, certificate-path, EKU, policy, nonce, accuracy, and offline CRL
   verification;
5. fail-closed plan and corpus-cut validation-report issuance; and
6. integration into the F-H1 v0.2 reconciliation manifest.

