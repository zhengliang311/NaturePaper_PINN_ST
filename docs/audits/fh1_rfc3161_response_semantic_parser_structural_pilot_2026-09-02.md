# F-H1 RFC 3161 response semantic-parser structural pilot — 2026-09-02

## Decision

The bounded TimeStampResp/CMS/TSTInfo semantic layer is structurally admissible for
continued implementation. It closes the response-shape and deterministic
request-comparison item identified by the transaction-evidence pilot, but it does
not close cryptographic, revocation, runtime-identity, or temporal validation.

No report-producing API was added. The v0.2 reconciliation implementation still
rejects all non-null anchor-report inputs, so the new parser cannot change an anchor
status or a scientific inclusion decision.

## Implemented controls

- Complete-response, TSTInfo, certificate, signature, depth, node, and signedAttrs
  limits are applied before any future expensive validation backend.
- The outer response and CMS accept only a bounded BER subset; TSTInfo,
  signedAttrs, and embedded certificates are strict DER.
- Constructed definite and indefinite OCTET STRING eContent is flattened and then
  independently reparsed as complete TSTInfo DER.
- PKI status, token cardinality, CMS versions/types/algorithms, one SignerInfo,
  exact signed-attribute set, fixed embedded-certificate membership, absent CMS
  CRLs, TSTInfo fields, and optional-field order are fail closed.
- PKIStatusInfo is parsed before token cardinality: an RFC 3161 rejection without a
  token is classified as `PKI_STATUS_NOT_GRANTED`, whereas only a granted response
  without a token is classified as `TIMESTAMP_TOKEN_MISSING`.
- The TSTInfo TSA name, ESS issuer name, and SignerInfo SID issuer name must each
  match the fixed strict-DER GlobalSign C/O/CN profile: three ordered,
  single-valued RDNs; the exact X.520 OIDs; valid non-empty PrintableString values;
  a two-uppercase-letter countryName; and organization/common names of at most 64
  characters.
- `messageDigest = SHA384(TSTInfo)`, ESS signer hash, and ESS/SID issuer-and-serial
  identities are cross-checked without claiming signature authenticity.
- The exact DER bytes needed by a later signature verifier are retained, but no
  verification result is represented.
- Snapshot and comparison seals reparse their original inputs on every access and
  reject mapping replacement, type confusion, or derived-byte substitution.
- The public historical request remains an exact negative because it lacks the
  project policy and uses an eight-octet nonce.
- A signature-only mutation remains parseable solely as an unvalidated snapshot,
  demonstrating the qualification boundary.

## Independent verification

After Ruff formatting and lint correction, the combined registered-profile,
request, transaction-evidence, response-parser, and independent response red-team
selection completed in 4.39 seconds with:

```text
160 passed
```

The response parser's primary selection contributes 31 tests and the independently
authored adversarial selection contributes 13 tests. The tests cover the fixed
canary, primitive and constructed eContent, outer indefinite BER, EOC handling,
non-minimal lengths, truncation, depth and node exhaustion, field mutation,
strict-DER signedAttrs, certificate whitelist/duplicates/signer presence, embedded
CRL and SignerInfo cardinality, rejection-status precedence, malformed X.501 names
on all three name-bearing paths, signature-only mutation, strict input types,
factory construction, tampered seals, 500 deterministic random byte strings, and
500 deterministic one-to-four-bit canary mutations. Any structurally admissible
mutation remains an explicitly unvalidated snapshot; every rejected mutation stays
within the parser's declared domain-error surface.

The final coverage also pins the complete signedAttrs signature-input SHA-256,
exercises the nonce-only and no-semantic-mismatch comparison branches while
requiring `cryptographic_validation_performed = false`, and directly exercises
wrong C/O/CN order, invalid country values, and overlong names. A test-only
independent `cryptography` RSA/SHA-384 verification of the fixed canary succeeds
against the 325-byte reconstructed signature input whose SHA-256 is
`45ddd0849f1ad77f8f84ca94c41a449f9d5a5bcac5167e762e50b849b9174aba`.
This confirms byte reconstruction for the canary; it does not add signature
verification to the parser or constitute project-anchor validation.

Independent review reproduced two pre-merge P1 defect classes: malformed Name
sequences and then malformed Name string values were previously admitted, while a
rejection response without a token was misclassified as a granted response missing
its token. The fixed profile now rejects empty/malformed RDN or ATV structures,
wrong OIDs, wrong string tags, illegal PrintableString characters, invalid UTF-8
substitutions, invalid country codes, and overlong organization/common names. All
findings were corrected before this recorded integrated selection; none could
create a validation result or bypass the deliberately absent report capability.

Ruff formatting, Ruff lint, and `git diff --check` pass for the implementation and
both test files.

An overlapping full F-H1 regression completed with:

```text
1429 passed in 1873.41s (0:31:13)
```

That process collected and imported its test set before the review-driven Name,
status-order, and final coverage changes. It is therefore recorded only as evidence
that the pre-review parser did not regress the existing F-H1 suite, not as a
post-fix full-suite claim. The post-fix 44-test focused selection and 160-test
integrated selection above directly cover the final implementation and every added
adversarial case.

## Machine-effect assessment

The parser is pure Python and its accepted semantics are byte-deterministic. The
same exact response must yield the same mapping and derived DER on every supported
runtime. This does not license pooling of later cryptographic results across
machines: the future validation result remains bound to the exact Python,
cryptography, OpenSSL executable, OpenSSL configuration, release manifest, and
runtime manifest declared in the validator profile and recomputed during each run.

## Residual blockers

Activation remains blocked on:

- executing-runtime identity recomputation with pre/post snapshots;
- fixed-argument OpenSSL CMS verification plus an independent output cross-check;
- fixed X.509 path, validity, constraints, key use, exclusive critical timestamping
  EKU, signer identity, and TSA name verification;
- complete offline CRL signature, interval, scope, and target-serial verification;
- accuracy-aware temporal comparison against the frozen plan; and
- a single private-capability path to the canonical external-anchor report followed
  by explicit v0.2 reconciliation integration.

Until all blockers are closed and red-teamed together, the only admissible states
remain `NOT_SUPPLIED` and `SUPPLIED_NOT_VALIDATED`.
