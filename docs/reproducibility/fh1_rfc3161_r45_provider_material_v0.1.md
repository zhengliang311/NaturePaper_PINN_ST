# F-H1 RFC 3161 dedicated-R45 provider-material observation v0.1

## Status and scope

This is an internal reproducibility record for a bounded, offline observation of
public GlobalSign timestamping certificate and certificate-revocation-list
(CRL) material. The implementation is
`src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_r45_provider_material_v01.py`
and the exact input fixture is
`tests/fixtures/fh1_rfc3161_globalsign_r45_dedicated_provider_v01`.

The observation establishes only that a retained set of exact public bytes is
internally consistent with a narrowly specified dedicated-R45 certificate
hierarchy. It performs no RFC 3161 request, provider submission, response or CMS
processing, dynamic signer selection, present-time or token-time revocation
decision, system-trust lookup, AIA download, alternate-path construction,
validation-report issuance, research authorization, road-traffic data
acquisition, traffic simulation, or PINN experiment.

This record is deliberately outside the manuscript and Supplementary
Information. Its schema names, qualification states, checks, and authorization
language are reproducibility-archive terminology only.

## Exact public inputs

Four files were acquired directly from provider-published binary or CRL URLs;
the retrieval record binds the exact URL, HTTP status, redirect count, response
content type, byte count, complete-file SHA-256 digest, and a non-authoritative
collector timestamp.

| Role | Exact source | Bytes | SHA-256 |
|---|---|---:|---|
| Dedicated self-signed Timestamping Root R45 | `https://secure.globalsign.com/cacert/timestamprootr45.crt` | 1,398 | `2bcbbfd66282c680491c8cd7735fdbbab7a8079b127bec60c535976834399af7` |
| Offline R45 Timestamping CA 2025 | `https://secure.globalsign.com/cacert/gsoffliner45timestampca2025.crt` | 1,700 | `52373a21b95b5e6de12a2bcf0ffb7d6a633b4caad725f64f6236fbe989dbc29e` |
| Dynamic-signer issuer CRL | `http://crl.globalsign.com/gsoffliner45timestampca2025.crl` | 732 | `c858579bb6fcab679b5689f813bdcc3a484cf099b17eec2c004f91c2f91b41d4` |
| Offline-CA issuer CRL | `http://crl.globalsign.com/timestamprootr45.crl` | 822 | `acb50e48be77b7a2f6491622b0630236ede51dce85f3a71a47c65919391b1a69` |

The provider's root-certificate and timestamping-intermediate-certificate pages
were used to identify the two certificate links. The listed SHA-1 fingerprints
were checked as secondary publication diagnostics:

```text
Timestamping Root R45:              139b1c712fd17c3ca5da6e5701afba0158f9d45d
Offline R45 Timestamping CA 2025:   3af6cf0a9ac921545092785abce9e715fb53a248
```

SHA-1 is not used as an authorization or cryptographic-security predicate. The
implementation pins the full certificate DER with SHA-256 and verifies the
actual signatures and constrained certificate semantics.

The CRL URLs use unauthenticated HTTP. URL transport therefore supplies no
authenticity. Each retained CRL is admitted only after strict DER parsing,
issuer-name and authority-key-identifier matching, and signature verification
under the exact retained issuer certificate.

## Candidate primary path and inert comparison pair

The only primary certificate order recorded by this observation is:

```text
future dynamic timestamp-token signer (not present)
  -> exact Offline R45 Timestamping CA 2025
  -> exact dedicated self-signed Timestamping Root R45
```

The fixture also retains exact copies of two historical-canary files:

| Inert role | SHA-256 |
|---|---|
| R6-issued R45 cross-certificate | `6afbc07c724c6f75c7743392f32bf5780bd5dd39268544d4882e7aec1add0282` |
| Self-signed GlobalSign Root R6 | `2cabeafe37d06ca22aba7391c0033d25982952c453647349763a3ab5ad6ccf69` |

The pair is not admitted to the primary path. The validator confirms only that
the cross-certificate is signed by the retained R6 root and that it shares the
dedicated root's exact subject-name DER, subject-key identifier, and subject
public-key information while remaining a different complete DER certificate.
This diagnoses a path-confusion hazard; it does not enable R6 fallback,
corroborate an independent timestamp, or create a second trust anchor.

## Deterministic validation closure

Every certificate and CRL must parse as DER and reproduce the exact original
bytes. The two fixed primary certificates and two inert certificates are
validated with these structural constraints:

- exact complete-certificate SHA-256 identities;
- exact SHA-384-with-RSA signature algorithm and 4,096-bit RSA issuer keys with
  exponent 65,537;
- exact issuer/subject relationships using DER-encoded X.501 names;
- verified root self-signatures and issuer signatures;
- exact extension OID sets and criticality;
- exact basic constraints, key usage, timestamping-only extended key usage,
  subject/authority key identifiers, AIA entries, CRL distribution points, and
  certificate-policy OIDs where applicable; and
- no library-driven path search.

The CRL closure requires exactly two roles in this order:

```text
DYNAMIC_SIGNER_STATUS_CRL
OFFLINE_CA_STATUS_CRL
```

For each CRL the implementation verifies strict DER, the exact extension set,
issuer-name DER, AKI-to-issuer-SKI equality, SHA-384-with-RSA signature, a
strictly increasing `thisUpdate`/`nextUpdate` interval, and a nondecreasing
role-specific CRL-number floor. The retained numbers are 3 and 28. The exact
Offline R45 CA serial must be absent from the retained root-issued CRL.

No dynamic signer certificate exists in this observation, so dynamic-signer
status is not evaluated. No comparison is made between the collector clock and
CRL validity windows. The manifest records the CRL times and hashes as historical
snapshot data; it does not turn them into a fresh current-revocation claim.

## Canonical artifact and replay

The public entry points are:

```text
derive_fh1_rfc3161_r45_provider_material_observation_v01
load_and_replay_fh1_rfc3161_r45_provider_material_observation_v01
```

Construction captures seven detached exact `bytes` objects: the retrieval
record, two primary certificates, two primary CRLs, and the two inert auxiliary
certificates. A canonical, ASCII-escaped, key-sorted, LF-terminated JSON manifest
records all exact identities and structural observations. Duplicate keys,
non-canonical JSON, carriage returns, extra records, non-finite values, wrong
exact types, malformed DER, signature failures, role substitutions, extension
drift, resource excess, or schema/key-set drift fail closed.

The manifest contains a body self-hash for corruption detection. That self-hash
is not an independent commitment: retained replay reconstructs the complete
manifest from all seven exact source files and requires byte-for-byte equality.
Changing a field and recomputing its body self-hash therefore cannot make an
altered retained manifest pass replay.

The returned object is factory-issued and immutable through its public surface.
Each property and file-byte accessor revalidates provenance, exact immutable
snapshot types, the manifest, all source files, and exact reconstruction. A
`bytearray` replacement is rejected even when its content is equal.

## Fail-closed authority boundary

The observation requires every following predicate to be the exact Boolean
`false`:

```text
provider_profile_authorized
provider_configured
network_submission_allowed
network_activity
rfc3161_transaction_observed
timestamp_token_validated
validation_performed
report_issuance_allowed
report_issued
authorization_issued
research_execution_allowed
production_qualified
```

Here `network_activity=false` describes the offline validator execution. The
separate retrieval record truthfully records that its four public source files
were acquired over a computer network. In the scientific study, “network” means
an urban road-traffic network; this PKI transport predicate has no scientific
road-network meaning.

Neither successful derivation nor replay makes the material a project anchor.
The observation contains no provider endpoint, TSTInfo policy authorization,
message imprint, nonce, request DER, response DER, dynamic signer, ESSCertIDv2
binding, token generation time, token-time CRL evidence, or external validation
report.

## Resource and machine boundary

The retrieval record and each certificate are capped at 64 KiB, each CRL at
512 KiB, the canonical manifest at 256 KiB, and all seven input files together
at 1 MiB. Decoder, DER, signature, and extension failures are normalized to the
module's deterministic error type without swallowing process-control or
memory-exhaustion exceptions.

For identical input bytes and a compatible validated dependency stack, this
structural derivation is independent of CPU, GPU, and server choice. That does
not imply machine independence for urban traffic simulation, PINN training, or
numerical scientific results. Those remain governed by environment provenance,
paired comparisons, numerical-tolerance rules, and heterogeneity checks.

## Required successor work

This observation may inform, but cannot itself become, a configured validator.
A successor must use a new prospective schema and cadence plan that explicitly
binds the provider endpoint and request policy, the complete fixed primary
certificate identities, strict dynamic-signer admissibility rules, algorithm
and CMS/TSTInfo constraints, transaction-specific CRLs, clock and validity
semantics, exact request/response bytes, and a report schema. It must keep the
R6 pair inert unless a separately named and independently reviewed path profile
is created.

Only after a real request and response are retained and independently replayed
can an external-timestamp observation be considered. Even then, timestamp
evidence supports provenance and temporal custody only; it does not establish
the validity of an urban traffic-signal-control hypothesis or qualify a
Nature-family submission.

## Provider references checked

- GlobalSign, “Root Certificates,” including the separate Timestamping Root R45
  entry: `https://support.globalsign.com/ca-certificates/root-certificates/globalsign-root-certificates`.
- GlobalSign, “Timestamping Intermediate Certificates,” including Offline R45
  Timestamping CA 2025:
  `https://support.globalsign.com/ca-certificates/intermediate-certificates/timestamping-intermediate-certificates`.

These pages and their linked binary files are external evidence sources, not
project-controlled authority. The retained exact bytes and deterministic local
checks are necessary for reproducibility but remain insufficient for a complete
transaction validation.
