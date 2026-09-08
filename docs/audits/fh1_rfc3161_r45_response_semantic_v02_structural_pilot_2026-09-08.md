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
