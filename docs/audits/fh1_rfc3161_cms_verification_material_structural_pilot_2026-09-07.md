# F-H1 RFC 3161 CMS verification-material structural pilot — 2026-09-07

## Decision

The CMS verification-material companion is structurally admissible for continued
implementation as a sealed, non-authorizing diagnostic. It creates one unique
derivation path from an exact factory-issued anchor-evidence bundle to the exact
byte inputs needed by a later independent signature cross-check. It neither
performs that cross-check nor changes any validation, report, execution, or
scientific-inclusion state.

All cryptographic-verification, signature-authenticity, certificate-path,
revocation, temporal-validity, report-eligibility, authorization, production,
research-execution, and cross-machine-pooling fields are fixed to `false`. No
report-producing capability is present.

## Implemented controls

- The sole public factory accepts one exact
  `FH1RFC3161UnvalidatedAnchorEvidenceBundleV01`; raw response, CMS, signature,
  signedAttrs, TSTInfo, certificate, expected-value, backend, argument, and
  environment injection are absent.
- Evidence provenance and its canonical byte string are captured once. The one
  captured string is seal-replayed and supplies the response, certificate chain,
  validator profile, and all source identities, preventing mixed-source
  derivation across different observed bundle states.
- The existing bounded response-semantic parser is replayed before extraction.
  The companion retains the exact original BER CMS `ContentInfo`, the one
  signature `OCTET STRING` content, the strict-DER TSTInfo, the exact signedAttrs
  signature-input DER, and the fixed `TIMESTAMP_TOKEN_SIGNER` certificate.
- The CMS `ContentInfo` is sliced from the original response encoding rather
  than re-encoded. Admitted indefinite BER therefore remains byte-exact.
- Exact per-part and aggregate size caps are enforced before an artifact is
  issued or replayed.
- The selected signer certificate must match its evidence role and digest, the
  registered signer fingerprint, the CMS embedded certificate set, and the
  ESSCertIDv2 fingerprint.
- The signer's actual strict-DER certificate issuer Name and serial number are
  measured and cross-bound with both the SignerInfo SID and ESS issuerSerial;
  SID and ESS values must also match one another.
- Every artifact access replays evidence and response semantics, rederives all
  bytes and bindings, and checks retained exact types, values, and its internal
  consistency seal. Public access returns only a local immutable copy of
  lengths, digests, source identities, and fixed-false fields.
- Raw verification inputs are available only through the private sibling
  `_material_parts` path, which performs the same full replay and returns fresh
  bytes. This private path does not itself verify or authorize anything.
- The module does not import or call either planned CMS-signature backend,
  execute a subprocess, verify a signature, construct trust, use a network, or
  issue a validation or anchor report. The replayed evidence layer retains its
  existing `cryptography` X.509/CRL structural parsing, without signature or path
  verification.

## Fixed canary

The registered historical response yields exact part lengths of 7,651, 384,
219, 325, and 1,678 octets for CMS `ContentInfo`, signature contents, TSTInfo,
signedAttrs signature input, and signer certificate, respectively. Their
SHA-256 values are:

```text
f2e0ef98d44fc2d81bb6388777d9b135998188e6c2cc3315180f2dcba4ff423d
3706fa4047679431b9a63959068b2bee74e6fc40494fa0a6c97fc8c242fef48e
d623e66dfb564463a386f30bb169ab9c32ca6e54bc88132755da011e9964aa51
45ddd0849f1ad77f8f84ca94c41a449f9d5a5bcac5167e762e50b849b9174aba
832ad72e523fdeac83fa4694bce7c6cc261764882866566588c8adca3a838551
```

The derived material identity is
`e5cf3c6b201576dab301f153ce211f668aa7b65d383b1f507dd03ee1c10812ba`.
This canary demonstrates deterministic extraction and binding only. It does not
establish mathematical signature validity or project-anchor eligibility.

## Local Windows verification

On 2026-09-07, the final main-agent seven-file RFC 3161 selection used Windows
11 build 26200 x86-64, Python 3.13.12, NumPy 2.5.2, SciPy 1.18.1, pytest 9.1.1,
and `cryptography` 46.0.7. It completed in 23.84 seconds with:

```text
235 passed, 2 skipped
```

The two skips are inherited runtime-identity platform cases: Windows did not
permit creation of the selected symlink test object, and a literal backslash as
a POSIX filename character is Linux-only. The selection verifies the exact
historical canary; BER preservation; evidence-only public construction; private
byte exposure boundaries; signer role, embedded-set, ESS, SID, issuer, and serial
binding; source single-capture behavior; evidence, response, part, map, and seal
tampering; bounded sizes; exception normalization; and absence of any public
verification, report, or authorization issuer.

The exact module and test SHA-256 values were:

```text
453449248e6d049d679a911680b85d778b673550818c09266dc09ed75ae32a85
68922d7a83187cb68e1033f6daa92404994f63046bec82137715f24315c01ca5
```

Independent local QA reproduced 28 focused passes and 79
evidence/response/material passes, with Ruff clean and no remaining P0/P1. Its
test-only RSA-PKCS1v1.5/SHA-384 check of the public historical canary also
succeeded against the extracted signer certificate, signature, and signedAttrs
bytes. That check confirms the three byte roles for this fixed canary only; it is
not performed by the material module and establishes no path, revocation, time,
anchor, or research-execution state.

## GPU2 Linux verification and machine effect

The same two candidate files were copied byte-for-byte to the isolated GPU2
checkout. The final dedicated environment was created below the existing staging
root and used:

```text
OS             Linux 6.17.0-40-generic x86_64, glibc 2.39
Python         3.13.12, Anaconda build, GCC 14.3.0
NumPy          2.4.3
SciPy          1.18.1
pytest         9.0.3
cryptography   46.0.5
```

The focused selection completed in 4.68 seconds with 28 passed. The complete
seven-file selection completed in 40.42 seconds with:

```text
237 passed
```

The Linux run exercises the symlink and literal-backslash filename cases skipped
on Windows, accounting exactly for its two additional passes. The Windows and
Linux records remain separate; `cross_machine_pooling_allowed` remains false.

The first GPU2 diagnostic used an already available Python 3.12.3 environment
with NumPy 2.4.3, pytest 9.0.3, and `cryptography` 41.0.7. It produced three
parser-only passes and 25 failures before entering the new material layer because
that older library has `next_update` but not the evidence contract's required
`next_update_utc` property. Attempts to combine Python 3.13 or 3.11 interpreters
with packages built for a different Python ABI stopped during collection. No such
incomplete result was treated as a reproduction. A clean Python 3.13 environment
with internally compatible wheels was therefore used for the final Linux record.

## Residual blockers and next version

The runtime-identity v0.1 release closure contains six fixed module-owned members
and omits this new companion source. Its receipt therefore cannot identify the
executing CMS-material implementation. The v0.1 validator profile also declares
`OPENSSL-TS-VERIFY`; those semantics are not interchangeable with the fixed CMS
signature-only operation planned for an OpenSSL/`cryptography` dual-backend
cross-check. Direct activation or in-place reinterpretation would be unsound.

The next implementation stage must introduce a new immutable, mutually coherent
validator profile, policy, transaction-evidence binding, and runtime/release
source closure. The unique high-level operation must accept only sealed evidence
and a fixed runtime locator, derive all byte material internally, and bracket both
backend attempts with pre- and post-runtime captures. The post-capture must occur
on success, backend rejection, timeout, malformed output, and exception paths.

Even exact agreement between two signature backends would remain a
signature-only diagnostic. It cannot establish certificate-path trust, CRL
signature/scope/time coverage, target-serial revocation state, signer validity or
exclusive timestamping use at genTime, accuracy-aware plan timing, complete
runtime execution identity, external-anchor report eligibility, or permission to
run or include a road-traffic-network experiment.

Accordingly, the pilot prohibits release, production qualification, report
issuance, validation-state promotion, and research authorization. Internal
version, closure, and admission language in this record belongs only to the
non-submission audit archive and must not enter the scientific manuscript or
supplementary material.
