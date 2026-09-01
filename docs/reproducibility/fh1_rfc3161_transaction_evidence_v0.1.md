# F-H1 RFC 3161 transaction-evidence contract v0.1

## Purpose and qualification boundary

This contract retains one prospective plan-anchor transaction as a bounded,
canonical, self-contained evidence object. It covers three modules:

- `fh1_external_anchor_rfc3161_plan_v01.py`: validator profile, registered policy,
  and plan-envelope preimage;
- `fh1_external_anchor_rfc3161_request_v01.py`: strict `TimeStampReq` DER; and
- `fh1_external_anchor_rfc3161_evidence_v01.py`: response, certificate, CRL, and
  transaction-evidence packaging.

The evidence bundle is not a validation result. Its replay loader checks canonical
framing, resource limits, exact project context, registered certificate identity,
and CRL issuer structure, but does not validate the response CMS signature, signed
attributes, TSTInfo, certificate signatures, certificate validity, CRL signatures,
revocation state, or time interval. The only bundle type is
`FH1RFC3161UnvalidatedAnchorEvidenceBundleV01`; construction and replay use
`build_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01` and
`load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01`. It contains no
`validation_result` or `anchored_at` field and exposes no report factory. A malformed
or cryptographically false response can therefore be retained for diagnosis, but
it cannot be promoted to `VALIDATED_EXTERNAL_ANCHOR`.

## Canonical validator profile

`FH1-RFC3161-VALIDATOR-PROFILE-v0.1` is a canonical JSON complete-file artifact with
an exact key set and body self-hash. It fixes:

- the validator implementation and semantic-parser identifiers;
- strict CMS verification plus an independent content cross-check;
- strict offline X.509 and CRL processing;
- evidence-bundle-only pinned trust material, with no operating-system trust store,
  AIA, online CRL retrieval, or validation-time network access;
- exact SHA-256 `AlgorithmIdentifier` parameters;
- PKI status `granted(0)` as the only acceptable status;
- mandatory TSTInfo accuracy and at most six fractional decimal digits in genTime;
- exact response-byte retention while allowing a CMS BER envelope and requiring
  strict DER for the signed TSTInfo, certificates, and CRLs;
- the fixed four-certificate path and embedded-certificate subset rule;
- no-shell, fixed-argument, timeout- and output-bounded backend execution; and
- profile-bound results that cannot be pooled across different machine/runtime
  identities.

Variable identity fields declare the complete validator source, portable runtime
lock, OpenSSL executable, OpenSSL configuration, and their reported versions. The
policy builder accepts the structurally replayed profile object, not an arbitrary
digest, and computes the profile complete-file SHA-256 itself.

The profile is a declaration of intended identity, not a runtime attestation. On
every validation run, the validator entry point must regenerate the validator
release manifest and the OpenSSL runtime manifest from the actual executing
release/runtime, recompute the complete manifest-file SHA-256 values, and compare
them exactly with `validator_release_manifest_file_sha256` and
`openssl_runtime_manifest_file_sha256`. It must also recompute every direct
file/runtime identity and version observation in the profile. Missing, stale, or
mismatched material must fail closed before report issuance; cached manifests and a
profile body self-hash are not proof that the declared runtime executed.

## Strict TimeStampReq DER

`generate_fh1_rfc3161_timestamp_request_v01` does not accept a caller nonce and
returns only `FH1RFC3161UnvalidatedTimestampRequestV01`. It uses the operating-system
cryptographic random source to draw exactly 16 octets and resamples a zero leading
octet, yielding a positive ASN.1 INTEGER with an unsigned magnitude of exactly 16
octets. The replay entry point,
`load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01`, enforces the same
exact 16-octet magnitude; it does not accept a 16-to-32-octet range. DER may add one
leading `00` sign-protection content octet when the magnitude's high bit is set, but
that octet is not part of the unsigned nonce magnitude.

The complete accepted ASN.1 profile is:

```text
TimeStampReq SEQUENCE
  version INTEGER = 1
  messageImprint SEQUENCE
    hashAlgorithm SEQUENCE
      algorithm OBJECT IDENTIFIER = SHA-256
      parameters NULL
    hashedMessage OCTET STRING = SHA256(complete plan-envelope file)
  reqPolicy OBJECT IDENTIFIER = registered GlobalSign TSA policy
  nonce INTEGER = positive, minimal, unsigned magnitude exactly 16 octets
  certReq BOOLEAN = DER TRUE (0xff)
  extensions absent
```

All tags, definite lengths, integer encodings, parameters, fields, and end positions
are exact. BER indefinite length, non-minimal long length, negative or padded
INTEGERs, omitted NULL, false/non-DER booleans, extensions, missing fields, extra
fields, truncation, and trailing bytes fail. The parser first applies the 16 KiB
request limit and consumes the complete object.

Generation snapshots the envelope and policy before and after nonce acquisition. A
replacement of either exact artifact fails. Loading additionally proves the request
imprint is SHA-256 over the supplied complete envelope and that the envelope binds
the supplied complete policy.

## Canonical evidence bundle

`FH1-RFC3161-ANCHOR-EVIDENCE-BUNDLE-v0.1` contains exactly:

```text
schema_version
request_envelope_file_sha256
anchor_validation_policy_sha256
validator_profile_sha256
validator_profile_base64
timestamp_request_der_base64
timestamp_request_der_sha256
timestamp_response_bytes_base64
timestamp_response_bytes_sha256
certificate_chain
crls
evidence_collected_at
evidence_bundle_body_sha256
```

The schema name is retained for wire compatibility, but its in-memory type is
explicitly `FH1RFC3161UnvalidatedAnchorEvidenceBundleV01`. Both construction and
loading replay structure and context only; neither operation is a cryptographic
validation boundary. `evidence_collected_at` is non-authoritative audit metadata
supplied by the collector. It cannot establish when the request was transmitted,
when the response was received, the token's `genTime`, certificate validity, CRL
freshness, or temporal precedence, and a validator must not use it in any validity
decision.

Binary evidence uses strict RFC 4648 padded Base64. Encoded length is checked before
decoding; decoded non-emptiness, per-object and aggregate limits are then checked;
re-encoding must reproduce the exact text. Explicit member digests must reproduce
decoded bytes, and the body self-hash covers the canonical object without its hash
field. The complete-file SHA-256 covers the body hash and terminal LF.

The three required identity equalities are:

```text
bundle.request_envelope_file_sha256
  = SHA256(complete envelope bytes)
  = TimeStampReq.hashedMessage

bundle.anchor_validation_policy_sha256
  = envelope.anchor_validation_policy_sha256
  = SHA256(complete policy bytes)

bundle.validator_profile_sha256
  = policy.validator_profile_sha256
  = SHA256(complete embedded validator-profile bytes)
```

The bundle loader also re-derives the exact envelope from the supplied factory-issued
F-H1 v0.2 plan. A structurally plausible envelope for another plan cannot replay.

After, and only after, the future high-level validator has successfully completed
all cryptographic, runtime-identity, revocation, and temporal checks, its report
field has one unambiguous definition:

```text
anchor_token_sha256 = SHA256(complete canonical evidence-bundle file)
```

It is not the response-only, CMS-only, or request-only digest. Consequently any
change to the nonce, request, response, certificate, CRL, policy, profile, or
envelope changes the eventual report binding. Computing this digest, or successfully
replaying the unvalidated bundle, does not by itself authorize a report or establish
`VALID`.

## Certificate and CRL order

The certificate array has exactly four records in semantic path order:

```text
0  TIMESTAMP_TOKEN_SIGNER
1  SIGNER_ISSUER
2  TIMESTAMPING_ROOT
3  TRUST_ANCHOR
```

Each complete DER SHA-256 must equal the corresponding registered fingerprint.
Duplicates, reordering, omissions, additions, and byte replacement fail. This order
is evidence semantics; it does not infer meaning from the unordered CMS
`CertificateSet` encoding.

The CRL array has exactly three records:

```text
0  SIGNER_ISSUER_CRL
1  INTERMEDIATE_ISSUER_CRL
2  TIMESTAMP_ROOT_ISSUER_CRL
```

Each record carries its registered acquisition URI, exact DER bytes, and digest.
Strict X.509 replay requires each target certificate issuer and CRL issuer to equal
the next certificate's subject, and CRL authority-key identity to equal that
issuer's subject-key identity. Each CRL must have `nextUpdate`; delta and indirect
CRLs are rejected. These are structural mapping predicates only. Signature validity,
time coverage, and absence of the target serial remain mandatory future
cryptographic checks.

## Resource and parser policy

The plan-frozen maxima remain:

- 4 MiB for the complete canonical evidence bundle;
- 16 KiB for request DER and validator-profile JSON;
- 256 KiB for response bytes;
- exactly four certificates, 64 KiB each and 256 KiB aggregate; and
- exactly three CRLs, 512 KiB each and 1.5 MiB aggregate.

Whole-file JSON framing, member counts, encoded lengths, decoded lengths, individual
limits, aggregates, digest checks, and X.509 mapping precede any future expensive CMS
validation. Resource exhaustion such as `MemoryError` is not converted into a
successful or semantically classified result.

## Offline fixture policy

The fixture plan retains one historical request, its public GlobalSign R45 canary
response (which already contains the CMS token), the strict DER certificate chain,
and three CRLs captured for a fixed non-project digest. No separately extracted
CMS-token file is part of the planned fixture set. The fixture contains no
traffic data, source query, access credential, project plan, unpublished result, or
personal data.

That retained `historical_request.tsq` has no `reqPolicy` field and has an eight-byte
nonce. It therefore does not satisfy the project's exact 16-octet, explicit-policy
request profile. Tests may use its public response and trust evidence only to
exercise structural parsing and retention. The historical request itself and any
separately generated strict request are permanent negative cases for project-anchor
validation: neither may ever be used with this response to issue `VALID`, even if an
`evidence_collected_at` value is present.

## Remaining validation predicates

Before a plan anchor can be accepted, one fail-closed high-level validator must
replay the complete bundle and additionally establish all of the following:

1. PKI status is exactly 0 and a single TimeStampToken is present;
2. CMS content type, one SignerInfo, digest and signature algorithms, signature,
   signer SID, signed attributes, and ESSCertIDv2 are exact;
3. TSTInfo is strict DER and its imprint, policy, nonce, genTime, accuracy, ordering,
   TSA identity, and extension set match the request and policy;
4. the signer certificate is embedded; no unregistered or duplicate embedded
   certificate exists;
5. the fixed certificate path signatures, validity at genTime, basic constraints,
   key usage, and the signer's critical exclusive timestamping EKU hold;
6. every CRL signature, scope, time interval, authority identity, and target serial
   predicate holds at genTime; and
7. using `lower = genTime - accuracy` and `upper = genTime + accuracy`, the plan
   satisfies `lower >= declared_frozen_at` and
   `upper < first_slot_earliest_start`.

Only that entry point may construct a `VALID` validation report. Structural loaders,
callers, and reconciliation code must have no alternate path.
