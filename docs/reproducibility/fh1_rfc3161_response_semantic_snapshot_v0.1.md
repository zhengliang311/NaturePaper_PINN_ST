# F-H1 RFC 3161 response semantic snapshot v0.1

## Scope

`fh1_external_anchor_rfc3161_response_v01.py` is a bounded, offline semantic
parser for the `TimeStampResp` retained in an
`FH1RFC3161UnvalidatedAnchorEvidenceBundleV01`. It separates three questions that
must not be conflated:

1. whether response bytes have the registered RFC 3161/CMS/TSTInfo structure;
2. whether selected byte-level identities and message digests agree; and
3. whether the response is cryptographically and temporally valid.

This module answers only the first two. It never verifies signature authenticity,
certificate-path validity, certificate or CRL signatures, revocation state, or the
relation between the token time and an F-H1 cadence plan. It exposes no validation
report factory and cannot represent `VALID` or `VALIDATED_EXTERNAL_ANCHOR`.

The public outputs are deliberately named:

- `FH1RFC3161UnvalidatedResponseSemanticSnapshotV01`; and
- `FH1RFC3161UnvalidatedRequestResponseSemanticComparisonV01`.

`NO_REQUEST_SEMANTIC_MISMATCH_DETECTED` means only that the parsed imprint and
nonce equal those in one strict request. It is not a positive validation state.

## Encoding boundary

The complete response is capped by the policy's 256 KiB response limit. The outer
`TimeStampResp` and CMS containers admit a deliberately small BER subset:

- definite lengths must be minimal and use at most four length octets;
- indefinite lengths are limited to constructed `SEQUENCE`, `SET`, `OCTET STRING`,
  and the required context-specific wrappers;
- primitive indefinite encoding, misplaced or missing end-of-contents markers,
  non-minimal high tags, truncation, and trailing bytes fail;
- nesting depth is at most 32 and the complete parse tree at most 4,096 nodes; and
- constructed CMS eContent may consist only of recursively nested OCTET STRING
  segments and is flattened under the 16 KiB TSTInfo cap.

The flattened TSTInfo is then reparsed independently as one complete strict-DER
object. Signed attributes and each embedded X.509 certificate are also required to
be strict DER even when their CMS ancestors use the allowed BER subset. The
signature input retained for a later independent verifier is the exact signedAttrs
encoding with its implicit context tag replaced by the DER `SET OF` tag, as required
by CMS. Retaining these bytes is not signature verification.

## Exact response profile

The structural profile requires:

- PKI status exactly `granted(0)` and exactly one TimeStampToken;
- CMS `signedData` version 3 and eContent type `id-ct-TSTInfo`;
- one SHA-384 digest algorithm with absent parameters;
- one SignerInfo, issuer-and-serial SID, SHA-384 digest, and
  `sha384WithRSAEncryption` with NULL parameters;
- no unsigned attributes and no embedded CRLs;
- one to four non-duplicate embedded certificates, all members of the registered
  four-certificate fingerprint set, including the registered signer;
- exactly four signed attributes: contentType, CMSAlgorithmProtection,
  messageDigest, and SigningCertificateV2;
- DER-sorted signed attributes, a SHA-384 messageDigest equal to
  `SHA384(TSTInfo)`, and exact CMSAlgorithmProtection algorithms;
- a default-SHA-256 ESSCertIDv2 for the registered signer, with mandatory
  issuerSerial exactly equal to the SignerInfo SID; the ESS and SID issuer names
  must both match the fixed strict-DER GlobalSign C/O/CN Name profile; and
- a non-empty bounded signature OCTET STRING. Its mathematical validity is not
  assessed here.

The strict TSTInfo profile requires:

- version 1 and the registered GlobalSign policy OID;
- a SHA-256 message imprint with explicit NULL parameters and 32-byte value;
- a positive, minimal serial number of at most 32 octets;
- UTC GeneralizedTime with at most six fractional digits and no trailing fractional
  zero;
- explicit accuracy in `(0, 1 second]`;
- default `ordering = false` omitted;
- a positive nonce of at most 32 octets;
- a present TSA `directoryName` whose Name matches the same fixed GlobalSign
  profile: three ordered, single-valued countryName/organizationName/commonName
  RDNs, valid non-empty PrintableString values, a two-uppercase-letter country,
  and organization/common names no longer than 64 characters; and
- no extensions or unknown trailing fields.

The 32-octet semantic nonce ceiling permits diagnostic parsing of the public
historical response. The project request contract remains stricter: its unsigned
nonce magnitude is exactly 16 octets. Only request comparison can establish that
equality.

## Sealed snapshot semantics

The snapshot retains the complete response bytes, extracted TSTInfo DER, signedAttrs
signature-input DER, and an immutable semantic mapping. Every property access
reparses the complete bounded response and requires exact types and values to match
the retained fields. Mapping-proxy replacement, `bool`/`int` equality confusion,
response replacement with a malformed object, and derived-byte replacement fail
closed as `SNAPSHOT_SEAL`.

The comparison retains the exact snapshot and factory-issued strict request. Every
access replays both and recomputes the comparison mapping. Its deterministic order
is:

1. `MESSAGE_IMPRINT_MISMATCH`;
2. `NONCE_MISMATCH`; or
3. `NO_REQUEST_SEMANTIC_MISMATCH_DETECTED`.

The comparison mapping always contains
`cryptographic_validation_performed = false`. It has no policy-success field,
because the response parser itself admits only the registered TSTInfo policy.

## Fixed public canary

The fixed response has complete-file SHA-256
`41a7824ecad0e34cc3d0d34913e164250db0bcd0491f8bbac48ce85fccd2c1d4` and yields:

```text
status                         0
policy                         1.3.6.1.4.1.4146.2.3.2.2
message imprint               c94cf4dc8fc17227944a2715cbdb61ebf021dc8e173a7982c9090b568ebbbcdb
serial                         287a8f45c13b97ec7b811d76e38e7adc4fc1863b
genTime                        2026-09-01T20:59:55Z
accuracy                       1,000,000 microseconds
nonce magnitude               24a5ab4e2dc3ca3a (8 octets)
TSTInfo SHA-256                d623e66dfb564463a386f30bb169ab9c32ca6e54bc88132755da011e9964aa51
signedAttrs input SHA-256      45ddd0849f1ad77f8f84ca94c41a449f9d5a5bcac5167e762e50b849b9174aba
```

Its retained historical request has no reqPolicy and only an eight-octet nonce. It
therefore fails strict project-request replay. A separately generated project
request has a different plan-envelope imprint and a 16-octet nonce, so comparison
with this response deterministically returns `MESSAGE_IMPRINT_MISMATCH`. This
canary is a parser positive and project-anchor permanent negative; it is not a
cryptographic positive control.

A mutation confined to the signature OCTET STRING may still yield the same
unvalidated semantic fields with a different response digest. That behavior is
intentional evidence that this layer does not silently treat structural success as
signature validity.

## Next validation boundary

No caller may promote a semantic snapshot or comparison to an anchor report. A
future single high-level validator must begin from the complete canonical evidence
bundle, replay this parser, and additionally complete all of the following before
it can issue a report:

1. recompute the executing source, release-manifest, portable-runtime, OpenSSL
   executable/configuration/runtime-manifest identities before and after use;
2. verify the CMS signature independently with fixed OpenSSL arguments and with no
   default trust store, implicit configuration, network retrieval, or shell;
3. cross-check the OpenSSL result against the retained TSTInfo and signedAttrs bytes;
4. validate the fixed X.509 path, signer SID, TSA name, certificate validity,
   constraints, key usage, and critical exclusive timestamping EKU at genTime;
5. validate every pinned CRL signature, issuer, scope, time coverage, and target
   serial at genTime; and
6. compare `genTime ± accuracy` with the plan freeze and first-slot boundary.

Until that unique capability exists and is independently tested, reconciliation
continues to reject every non-null anchor report.
