# F-H1 RFC 3161 dedicated-R45 response semantic v0.3 structural pilot — 2026-09-08

## Record boundary

This is an internal reproducibility and audit record. It is not manuscript or
Supplementary Information material and must not be used as scientific-paper
narrative.

The v0.3 factory performs only bounded semantic parsing of an untrusted dynamic
RFC 3161 response under the exact configured-provider profile v0.4. Its output
state is permanently `UNVALIDATED`. The factory retains the response and the
verification-input bytes needed by later stages, but it does not verify or
authorize any of them.

## Decision

The implementation is structurally admissible as an unvalidated response-
semantic snapshot for the next, separately bracketed stage. It closes the two
P1 findings raised during independent review and passes the expanded focused
adversarial suite. This decision does not promote the snapshot to a timestamp,
certificate, project, runtime, or scientific result.

No CMS signature, dynamic-leaf certificate signature, certificate path, CRL,
revocation state, temporal validity, external time, project request/response
match, runtime identity, report, authorization, production qualification, or
scientific claim is established. Every corresponding state remains false.

## Construction-specific canonical identities

For the `_profile()` test construction used by this focused suite, the exact
canonical identities are:

| Artifact | Octets | SHA-256 |
| --- | ---: | --- |
| configured-provider profile v0.4 | 19,647 | `7b026c4c6d17618d03c83eb64217c74377dba7f3c8db90be889cb71dd0a3c650` |
| response-semantic snapshot v0.3 | 8,206 | `d6af5464431b7668bd149dcdfdfe305683aad92cd1123943869fa3149e777d88` |

These digests identify only that exact test construction. They are not general
provider identities, executing-source identities, executing-runtime identities,
or proof that a response is authentic.

## Independent review and closure chronology

The first focused v0.3 suite completed with 39 passed tests. Independent
red-team review then found two P1 issues:

1. A surrogate pair encoded inside a certificate-policy `BMPString` UserNotice
   was not rejected by the direct policy decoder. The decoder was tightened to
   reject surrogate code units in this string domain, and a synchronized-leaf
   response mutation now exercises the exact rejection path.
2. Nine mandatory denial states were absent from the initial snapshot schema.
   All nine were added as exact booleans fixed to false, included in the exact
   key set, exposed only through checked immutable access, and covered by
   authority-forgery tests.

After those corrections, the focused suite increased to 41 passed tests. A
second adversarial expansion added the following high-value boundaries:

- nonce `INTEGER` cases for zero, negative, non-minimal encoding, and 1-, 15-,
  and 17-octet positive magnitudes, with an exact 16-octet positive control;
  every mutation also synchronizes the CMS messageDigest before the target
  parser decision;
- coordinated SID and ESS issuer/serial mutations in both identity dimensions,
  plus complete leaf/ESS/SID synchronization; the fully synchronized issuer
  vector reaches the precise `DYNAMIC_SIGNER_ISSUER` comparison, while the
  fully synchronized serial vector remains structurally admissible only as
  unvalidated bytes;
- a DER-valid KeyUsage bit vector that is not digitalSignature-only, with a
  path probe confirming that rejection occurs at the typed semantic check and
  not at generic DER framing; and
- a non-authority snapshot-field mutation whose body digest is correctly
  recomputed and whose schema is still accepted before exact replay rejects it
  with `SNAPSHOT_REPLAY`.

The final focused ordinary-plus-adversarial selection completed with:

```text
53 passed
```

Ruff formatting and checking passed for the production module and both focused
test modules. No production code was changed by the second adversarial
expansion.

## Same-repository regression

The same-repository evaluation selection `rfc3161 or r45` completed with 809
passed, 12 intentionally skipped and 1,473 deselected tests. The two
non-project probe-script modules separately completed with 69 passed and 21
intentionally skipped tests. The combined recorded regression is therefore 878
passed and 33 skipped, with no failure.

The first sandboxed evaluation attempt was discarded because pytest could not
access its temporary directory and failed during fixture setup and session
cleanup. The exact controlled non-sandbox rerun above is the recorded result;
the discarded infrastructure run is not counted as a code failure.

## Decoder and dependency boundary

The v0.3 implementation directly parses the response-controlled dynamic leaf,
including its certificate structure, Name fields, public key, and registered
extensions, with module-owned strict-DER logic. That direct dynamic-leaf path
does not directly import or call `cryptography`.

This is not an end-to-end dependency-independence result. The upstream v0.4
configured profile and provider-material observation still use
`cryptography`, and v0.3 also consumes already-derived facts and bytes from
those layers. The present evidence therefore cannot establish that the full
construction is independent of the installed `cryptography` release or that
different machines are equivalent.

## Residual P2 items and evidence gaps

- The focused corpus remains anchored to one retained non-project response and
  synthetic byte mutations. Additional naturally observed dynamic-leaf
  rotations and independently generated conforming/nonconforming responses
  remain desirable.
- The outer response, CMS, and TSTInfo framing continues to reuse the existing
  low-level response parser. This is an explicit code dependency and has not
  been established as an independently complete parser implementation.
- The artifact body digest and in-memory seal detect accidental or same-process
  drift; they are not signatures and do not exclude a same-privilege actor that
  can modify and restore all inputs and code.
- Cross-machine replay and a differential malformed-input corpus have not yet
  been attached to this v0.3 audit. Their environments, exact archives,
  manifests, counts, and outcomes are pending audit supplementation. No
  machine-equivalence or pooling statement is permitted in the meantime.

These P2 items do not change the fail-closed, non-authorizing status, but they
prevent any broader parser-completeness or portability claim.

## Required next order

1. Attach an exact checksum-bound cross-machine differential replay to this
   audit; record actual results only after it completes.
2. Complete and adversarially test a module-owned, non-injectable PRE/POST
   runtime-identity bracket. The present snapshot cannot establish executing
   source or runtime identity.
3. Consume only the exact v0.3-retained CMS verification inputs in a separately
   sealed signature-observation stage, while retaining the distinction between
   signature observation and timestamp validity.
4. Only after signature evidence is bracketed, implement certificate-signature,
   path, CRL, revocation, and temporal evaluation under the v0.4 policy.
5. Bind the exact configured project request preimage and project evidence
   before any project-level outcome can be evaluated.
6. Keep report issuance, authorization, research execution, production
   qualification, and scientific claims false until every preceding dependency
   is closed by its own exact evidence.

The retained response remains a non-project capability fixture. Nothing in this
structural pilot authorizes road-traffic simulation, result pooling, manuscript
claims, or submission readiness.
