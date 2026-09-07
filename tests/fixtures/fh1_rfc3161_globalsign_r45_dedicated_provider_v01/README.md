# GlobalSign dedicated-R45 non-project provider-material fixture

This directory retains public PKI material for a bounded, non-authorizing
dedicated-R45 trust-material pilot. It contains no road-traffic data, source
query, access credential, project cadence plan, unpublished scientific result,
or personal data. None of these files is an F-H1 external timestamp anchor.

## Primary-path candidate files

| File | Role | SHA-256 |
|---|---|---|
| `timestamping_root_r45_self_signed.der` | offline trust-anchor candidate | `2bcbbfd66282c680491c8cd7735fdbbab7a8079b127bec60c535976834399af7` |
| `offline_r45_timestamping_ca_2025.der` | fixed issuing-CA candidate | `52373a21b95b5e6de12a2bcf0ffb7d6a633b4caad725f64f6236fbe989dbc29e` |
| `dynamic_signer_issuer.crl` | rotating CA-issued CRL for a future selected leaf | `c858579bb6fcab679b5689f813bdcc3a484cf099b17eec2c004f91c2f91b41d4` |
| `offline_ca_issuer.crl` | rotating dedicated-root-issued CRL for the fixed Offline R45 CA | `acb50e48be77b7a2f6491622b0630236ede51dce85f3a71a47c65919391b1a69` |

The two certificates were retrieved from the binary links published on the
official GlobalSign root- and timestamping-intermediate-certificate pages. The
two CRLs were retrieved from their certificate distribution-point URLs. The
exact request URIs, status, content type, byte counts, redirect counts, hashes,
and non-authoritative collector time are retained in `retrieval_record.json`.

The CRL URLs use HTTP. Transport therefore contributes no authenticity. Only a
strict-DER parse, exact issuer/AKI role, and signature under the retained fixed
certificate can establish internal consistency. CRL complete-file hashes belong
to this observation and must not become permanent provider identity; later CRLs
may rotate while retaining a valid signature, role, and nondecreasing number.

At acquisition, the Offline R45 CA and both CRLs were byte-identical to their
counterparts already retained in
`tests/fixtures/fh1_rfc3161_globalsign_canary_v01`. This is a byte-lineage check,
not independent corroboration.

## Inert auxiliary comparison files

| File | Role | SHA-256 |
|---|---|---|
| `timestamping_root_r45_by_r6.der` | R6-issued R45 cross-certificate; inert comparison only | `6afbc07c724c6f75c7743392f32bf5780bd5dd39268544d4882e7aec1add0282` |
| `globalsign_root_r6.der` | R6 self-signed certificate; inert comparison only | `2cabeafe37d06ca22aba7391c0033d25982952c453647349763a3ab5ad6ccf69` |

These two files are exact copies from the historical non-project canary fixture.
They are retained together only to demonstrate that the R6-issued R45
cross-certificate and the dedicated self-signed R45 root have the same subject,
SKI, and public key while remaining different complete DER certificate objects.
They must not enter the primary trust store, path construction, fallback, or CRL
decision. The pair is not an independent timestamp authority or corroborating
external anchor.

## Acquisition diagnostics

The four direct acquisitions returned HTTP status 200 with zero redirects:

```text
root:     application/x-x509-ca-cert; 1398 bytes
CA:       application/x-x509-ca-cert; 1700 bytes
leaf CRL: application/pkix-crl;         732 bytes
CA CRL:   application/pkix-crl;         822 bytes
```

The local collector timestamp is custody metadata only. It does not establish
publication time, request time, token generation time, CRL freshness, or legal
time. The current fixture is appropriate for deterministic parser, signature,
role, and mutation tests only.

## Prohibited interpretations

This fixture does not:

- authorize a provider URI or certificate fingerprint for a project plan;
- show that a timestamp request was sent or a response received;
- validate a dynamic timestamp-token signer;
- prove current or historical revocation status for an unseen signer;
- qualify a complete certificate path or RFC 3161 response;
- authorize a road-traffic acquisition, simulation, PINN run, traffic-signal
  control action, or scientific claim; or
- permit pooling results across machine environments.

Any configured successor profile must be a new prospectively reviewed schema.
It may pin the complete dedicated-root and Offline-CA DER identities, but it must
treat CRLs as rotating transaction evidence and a selected leaf as dynamic
transaction evidence. The cross+R6 pair remains all-or-none inert material unless
a separately named R6-path profile is explicitly designed and reviewed.
