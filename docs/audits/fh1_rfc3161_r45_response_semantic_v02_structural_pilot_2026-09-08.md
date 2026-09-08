# F-H1 RFC 3161 dedicated-R45 response semantic v0.2 structural pilot — 2026-09-08

## Decision

The v0.2 semantic snapshot is structurally admissible as the exact-byte source
for a later, separately bracketed CMS signature observation. It closes the
known v0.1 fixed-leaf and arbitrary-certificate-subset defects while retaining
a strict non-authorizing boundary. It does not establish timestamp validity.

## Golden replay

The permanently non-project R45 observation replayed with the following exact
identities:

| Material | Octets | SHA-256 |
| --- | ---: | --- |
| TimeStampResp | 7,668 | `2eee1c60f21f3b40b6195b23807375d38f1b6ec1232a32d399c8fb534e2c8371` |
| CMS ContentInfo | 7,659 | `435c8ea154edadfd577961564fd152450bdf9e11582923b509d13c9d6a1d307b` |
| TSTInfo | 227 | `d5b44d5fad0253ef8eb3f0ba7db062f5e2809d6191018d24c54f74af9cee6c06` |
| signedAttrs signature input | 325 | `4246bfbc67c6637c721eb3887f74300a1de3f48b2ddd42312beec7b54c327659` |
| CMS signature value | 384 | `befea7c5eac647d792337275335fa83200447b04203919db4324d380e42bacda` |
| selected dynamic leaf | 1,678 | `832ad72e523fdeac83fa4694bce7c6cc261764882866566588c8adca3a838551` |

The four-certificate shape contains the dynamic leaf, exact Offline R45 CA,
exact inert R45-by-R6 cross-certificate, and exact inert R6 root. The selected
leaf is `Globalsign R45 TSA for CodeSign 202510`, RSA-3072/e=65537, and matches
the complete registered extension and Name profile. These are observations of
untrusted bytes, not certificate-validity findings.

The deterministic canonical snapshot for the fixed test profile has SHA-256
`679796b1fd4e4b20b14c8e99c1cf24be3d1960eb7f72af5cde14683ec4c577ec`.

## Independent adversarial review

The independent red-team suite covered:

- the configured two-certificate minimum set;
- all 24 permutations of the four-certificate set;
- both three-certificate half-auxiliary-pair cases;
- missing roles, duplicates, unknown extras, and an embedded dedicated root;
- joint SID and ESS selection rather than hash-only selection;
- exact TSA Name to selected-leaf-subject binding;
- complete response, CMS, `TSTInfo`, signedAttrs, signature, and certificate
  retention;
- exact configured 16-octet nonce shape without claiming request matching;
- normalized duplicate-extension rejection before lazy X.509 decoding;
- strict-DER replay of the embedded PKCS#1 public key and every registered
  extension value;
- snapshot, profile, response, derived-material, seal, constructor, subclass,
  replay, and authority-field tampering; and
- every declared validation, time, report, authorization, scientific, and
  cross-machine-pooling denial state.

Four boundary mutation groups are particularly important:

1. Changing only the leaf certificate signatureValue and updating ESSCertIDv2
   produced a new strict-DER leaf with unchanged configured semantic fields.
   The v0.2 semantic layer accepted it as unvalidated bytes, while independent
   cryptographic checks rejected both the changed certificate signature and the
   now-stale CMS signature. This demonstrates that the semantic layer neither
   pins the rotating leaf nor performs hidden signature verification.
2. Changing the `TSTInfo` TSA common name and updating the signed-attribute
   messageDigest was rejected because the complete TSA Name no longer equalled
   the selected leaf subject. The legacy parser had admitted this mismatch.
3. Reducing the response nonce from 16 octets to one octet while updating the
   signed-attribute messageDigest was rejected as a configured-profile mismatch.
4. A redundant leading zero in the embedded RSA modulus, a trailing DER object
   inside BasicConstraints, and a duplicate BasicConstraints extension were
   each rejected with stable component error codes. These checks do not depend
   on whether a particular `cryptography` release happens to reject the same
   malformed bytes.

Focused local verification completed with:

```text
30 passed
```

Ruff and bytecode compilation passed for the implementation and both test
files. The final same-repository RFC 3161/R45 regression comprised 787 passed,
33 intentionally skipped, and 1,473 deselected tests. The evaluation subset
accounted for 718 passed and 12 skipped tests; the two non-project probe-script
modules accounted for 69 passed and 21 skipped tests. An earlier sandboxed run
was discarded because pytest could not create its temporary directories; the
reported counts are from the exact rerun without that filesystem restriction.

## Exact cross-machine replay

Commit `05832add4be86a973838b598efdf0dd38640ba4a` was exported as one Git
archive with SHA-256
`503e42e0adcb5cc80dc3532c70578ff5e2674cb31dec8a102219b2cd733482f7`.
Both remote copies reproduced that archive hash and verified all 635 manifest
entries before test collection. The same 30 focused tests then produced:

| Host | Software environment | Processor identity | Result |
| --- | --- | --- | --- |
| local `TrafficS` | Windows 11; Python 3.13.12; `cryptography` 46.0.7; pytest 9.1.1 | Intel64 Family 6 Model 189 Stepping 1 | 30 passed |
| CPU1 `DESKTOP-Q963DSF` | Windows 10; Python 3.13.13; `cryptography` 45.0.7; pytest 9.1.1 | AMD64 Family 25 Model 1 Stepping 1 | 30 passed |
| CPU2 `DESKTOP-HVSQKOI` | Windows 10; Python 3.12.7; `cryptography` 43.0.0; pytest 7.4.4 | AMD64 Family 25 Model 1 Stepping 1 | 30 passed |

CPU1's first collection attempt stopped before executing a test because its
base environment lacked SciPy, which is imported by the evaluation package.
An isolated virtual environment was therefore given pytest 9.1.1, NumPy 2.3.3,
and SciPy 1.16.2; the exact archive was not changed, and the rerun then passed.
This first attempt is an environment-readiness diagnostic, not a semantic-test
failure and not part of the passed count.

The remote `cryptography` versions are below the project's declared
`>=46.0,<47` production range. Their results are retained only as adverse
compatibility observations. Agreement across these three environments supports
the absence of an observed parser/backend-version dependency for this focused
sample; it does not prove general machine equivalence and does not authorize
pooling of numerical or scientific results. All machine-equivalence and
cross-machine-pooling fields therefore remain false.

## Post-replay diagnostic correction

A subsequent cross-version code review found one diagnostic-boundary defect.
The module error type is a `ValueError`, while the Name-decoder exception tuple
also includes `ValueError`. Issuer or subject byte disagreement raised inside
that decoder `try` block was therefore rejected safely but remapped to the
generic `DYNAMIC_SIGNER_NAME` code. Decoder calls are now isolated from the
component comparisons, so a decoder failure remains `DYNAMIC_SIGNER_NAME` and
a successfully decoded but unequal issuer or subject retains its precise
component code. An injected decoder-disagreement regression test demonstrates
the distinction. The focused semantic suite now comprises 31 passed tests, and
Ruff passes. This correction changes no accepted input, no retained bytes, and
no validation or authorization state.

The remaining typed X.509 extension interpretation still intentionally depends
on the declared `cryptography` runtime after module-owned strict-DER framing and
duplicate checks. The three-host observation does not establish identical
failure-code behavior for every malformed certificate; a differential malformed
corpus remains required before making such a claim.

## Separate signature-only diagnostic

Outside the semantic factory, a local diagnostic independently applied
RSA-PKCS1v1.5/SHA-384 with the selected leaf and obtained acceptance from both
`cryptography` and OpenSSL `cms -verify -noverify`. OpenSSL recovered exactly
the retained 227-byte `TSTInfo`. This is a useful next-stage golden, but it is
not an output or authority of the semantic parser and does not validate a
certificate path.

## Residual blockers and next order

The next implementation must derive all CMS inputs only from this factory-
issued snapshot and bracket both verification backends with a non-injectable
runtime PRE/POST identity mechanism. That runtime work is not yet production-
qualified because the current v0.2 source/runtime closures are opaque caller
labels rather than recomputable module-owned manifests.

Path and revocation work must follow CMS verification. Before that path layer
may return even a layer-local `VALID`, the configured profile must close the
provenance of `initial_validation_at`, prevent caller clock rollback, decide
whether `G.upper <= initial_validation_at` is required, and freeze the priority
of an authenticated revocation fact relative to an expired or below-floor CRL.

Until those dependencies close, the present fixture remains a non-project
regression sample and every external-anchor, execution, publication, and
scientific state remains false.
