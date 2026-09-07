# F-H1 RFC 3161 dedicated-R45 provider-material structural pilot — 2026-09-08

> **Internal audit record — not submission material.** Schema versions,
> qualification states, checks, authorization predicates, and implementation
> sequencing in this record belong only to the reproducibility archive. They
> must not enter the manuscript, Methods, figures, tables, or Supplementary
> Information.

## Decision

The exact public-material fixture and its offline v0.1 validator pass this
bounded structural pilot. The accepted conclusion is limited to the following:

> The retained certificate and CRL bytes form an internally consistent
> candidate snapshot for a separately designed dedicated-R45 RFC 3161 validator.

The observation does **not** configure or authorize a timestamp provider, create
a project trust anchor, authorize network submission, show that an RFC 3161
request or response exists, validate a token, determine an unseen dynamic
signer's revocation status, establish current CRL freshness, issue a validation
report, authorize road-traffic data acquisition or experimentation, advance
project-wide P0 readiness, or support a Nature-family scientific claim.

The reviewed implementation is:

```text
src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_r45_provider_material_v01.py
```

Its formatted pre-commit SHA-256 at this review point is:

```text
adfbdb68e2dcbb768a4ff841fe65b8643d3047d227b4f3ee42862718f31766b4
```

The repository checksum manifest remains the final complete-file identity source
after commit. This value identifies the working-tree content reviewed here.

## Acquisition and custody boundary

Four public files were downloaded from exact GlobalSign certificate or CRL URLs.
The direct responses had status 200 and zero redirects:

| Role | Media type | Bytes | SHA-256 |
|---|---|---:|---|
| Dedicated self-signed Timestamping Root R45 | `application/x-x509-ca-cert` | 1,398 | `2bcbbfd66282c680491c8cd7735fdbbab7a8079b127bec60c535976834399af7` |
| Offline R45 Timestamping CA 2025 | `application/x-x509-ca-cert` | 1,700 | `52373a21b95b5e6de12a2bcf0ffb7d6a633b4caad725f64f6236fbe989dbc29e` |
| Dynamic-signer issuer CRL | `application/pkix-crl` | 732 | `c858579bb6fcab679b5689f813bdcc3a484cf099b17eec2c004f91c2f91b41d4` |
| Offline-CA issuer CRL | `application/pkix-crl` | 822 | `acb50e48be77b7a2f6491622b0630236ede51dce85f3a71a47c65919391b1a69` |

The exact request URLs, diagnostics, sizes, and digests are retained in the
canonical `retrieval_record.json`. Its complete-file SHA-256 is:

```text
9de1f2b3c1600e1e50b37f6baed58d0597dc3b9129c0e1dfdc1e0ee2c86d4179
```

The recorded collector time is `2026-09-07T21:08:33.000000Z`. It is explicitly
non-authoritative and does not establish publication time, RFC 3161 request or
generation time, CRL freshness, or legal time. The two CRL URLs use HTTP, so
transport adds no authenticity. Signature verification under the retained exact
issuers is the relevant structural check.

The provider pages' displayed SHA-1 fingerprints for the root and Offline CA
were reproduced as secondary publication diagnostics:

```text
139b1c712fd17c3ca5da6e5701afba0158f9d45d
3af6cf0a9ac921545092785abce9e715fb53a248
```

SHA-1 is not used as a security or authority predicate. The validator pins the
complete certificate DER through SHA-256 and verifies the actual signatures and
certificate semantics.

## Reviewed hierarchy and path-confusion boundary

The retained primary certificate order is exactly:

```text
Offline R45 Timestamping CA 2025
  -> dedicated self-signed Timestamping Root R45
```

A future leaf remains dynamic transaction evidence and is absent here. The
validator checks exact complete-DER identities, strict DER round trips, exact
X.501 issuer/subject-name DER, SKI/AKI relationships, 4,096-bit RSA keys with
exponent 65,537, SHA-384-with-RSA signatures, exact extension sets and
criticality, CA constraints, key usage, timestamping-only EKU, AIA, CRL
distribution points, and certificate policy.

The fixture also includes the exact R6-issued R45 cross-certificate and
self-signed R6 root from the earlier non-project canary. The cross-certificate
and dedicated root have the same subject-name DER, SKI, and SPKI, but different
complete DER and issuers. The validator verifies that diagnostic and the
auxiliary signatures while requiring all system-trust, AIA, alternate-path,
cross-path, and auxiliary-pair path-building flags to remain false. The pair is
therefore inert comparison material, not a fallback route or independent anchor.

## CRL semantics

The observation admits exactly two primary CRL roles:

1. an Offline-CA-issued CRL for a future selected dynamic signer; and
2. a dedicated-root-issued CRL for the fixed Offline R45 CA.

Both CRLs have only AKI and CRLNumber extensions. The absence of
DeltaCRLIndicator and IssuingDistributionPoint, together with exact extension
sets, excludes delta and indirect/scoped forms in this fixture. For each CRL the
validator checks issuer-name DER, AKI-to-issuer-SKI equality, SHA-384-with-RSA
signature, a strictly increasing update interval, and the role-specific minimum
CRL number.

| Role | CRLNumber | Floor | `thisUpdate` | `nextUpdate` | Entries |
|---|---:|---:|---|---|---:|
| Dynamic signer status | 3 | 3 | `2026-07-07T00:00:00.000000Z` | `2027-01-15T00:00:00.000000Z` | 0 |
| Offline CA status | 28 | 28 | `2026-07-07T00:00:00.000000Z` | `2026-10-15T00:00:00.000000Z` | 2 |

The fixed Offline CA serial
`83da8637b79f0c840c947b840a52781f` is absent from the retained root-issued CRL.
No dynamic leaf is present, so its serial status is not evaluated. No collector-
time currentness decision is made. Complete CRL hashes identify this observation
only; they are not permanent provider identity because CRLs rotate. A future
higher CRLNumber may satisfy a separately configured profile, while a lower
number must fail its frozen floor.

## Canonical closure and authority denial

The observation captures detached exact immutable bytes for the retrieval
record, two primary certificates, two CRLs, and two inert certificates. It
generates one compact, key-sorted, ASCII-escaped, LF-terminated JSON manifest.
The positive fixture produces 5,755 bytes and complete-file SHA-256:

```text
9347a962a78c7dba78448cdc2940b5b41f08eddf28894993b7767fce8de4347f
```

The body self-hash detects accidental corruption but is not treated as an
independent commitment. Retained replay reconstructs the manifest from all seven
exact source files and requires complete byte equality. Re-self-hashing an
altered field, changing nested diagnostic records, swapping roles, or replacing
a source file therefore fails.

The public object is factory-issued, validates its provenance and complete
source reconstruction on every access, rejects mutable-but-equal stored bytes,
and returns recursively immutable binding views. Every one of these predicates
must remain exact `false` in both the manifest and public API:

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

`network_activity=false` refers to execution of the offline validator. The
retrieval record separately reports its earlier public computer-network
acquisition as true. In the research itself, “network” means an urban road-
traffic network; these software-transport fields do not describe that scientific
system.

## Adversarial finding and resolution

The first independent mutation review found a P1 exception-boundary defect in a
superseded working-tree revision. `cryptography` performs some CRL decoding
lazily: one changed byte raised `x509.InvalidVersion` during initial loading and
another passed initial loading but raised a raw `ValueError` when extensions
were accessed. Those library exceptions escaped the module's deterministic
error contract.

The final implementation now normalizes supported DER-loading and lazy
certificate/CRL property failures across the complete material-derivation
boundary. It preserves already normalized module errors and explicitly does not
swallow `MemoryError`, `KeyboardInterrupt`, or `SystemExit`.

A final test review found that `RecursionError` from a DER decoder was not yet
included in that boundary. It is now normalized both at initial loading and at
the lazy-property boundary, with a directed regression preserving the separate
`MemoryError` behaviour. The same review noted that the earlier 2 MiB aggregate
cap exceeded the sum of all individual maxima and was therefore unreachable.
The aggregate cap is now 1 MiB and is exercised using inputs that remain below
every individual file cap.

The same review identified a non-blocking shallow-immutability risk: the outer
`bindings` mapping was protected, but nested lists and dictionaries could be
modified by a caller. Although those detached changes could not modify sealed
state, they were easy to misinterpret. The final accessor recursively converts
nested mappings to read-only mapping proxies and arrays to tuples.

After both changes, the independent reviewer found no remaining P0 or P1 defect
within the bounded material-observation scope.

## Verification performed

The focused deterministic suite was:

```text
PYTHONPATH=src;.
python -B -m pytest \
  tests/evaluation/test_fh1_external_anchor_rfc3161_r45_provider_material_v01.py \
  tests/evaluation/test_fh1_external_anchor_rfc3161_r45_provider_material_v01_adversarial.py \
  -q -p no:cacheprovider --basetemp <unique-workspace-directory>
```

Result:

```text
84 passed in 1.21s
```

The two committed test files contribute 73 main contract cases and 11 directed
adversarial cases. They cover exact file digests and canary lineage, provider-
listed fingerprint diagnostics, canonical manifest and self-hash, exact retained
replay, all negative authority fields, factory-only provenance, recursive
immutability, exact input types, per-file and aggregate limits, duplicate and
non-canonical JSON, retrieval-record schema/time/authority/binding drift,
certificate and CRL truncation/tampering/swaps, base/direct CRL shape, re-self-
hashed manifest changes, stored-state replacement, long-integer decoder failure,
`RecursionError` normalization, `MemoryError` propagation, and absence of
transport/process/legacy-validator dependencies.

An additional independent deterministic mutation pass changed each of the first
500 byte positions in all four certificates and both CRLs, rebinding the
retrieval-record hash where necessary. It also repeated the two initially
problematic CRL offsets. Across 3,000 single-bit trials, no library exception
escaped, no changed artifact was accepted, and `MemoryError` remained
unintercepted. This is a bounded mutation check, not a proof over all possible
DER encodings.

Static verification at this review point:

```text
ruff check: passed
ruff format --check: 3 files already formatted
py_compile: passed
AST transport/process dependency audit: passed
```

The final broader regression selection included every existing RFC 3161
request, response, response-red-team, evidence, CMS-material, legacy-CMS-pilot,
runtime-identity, v0.1/v0.2 plan, cadence-plan-v0.2, and discovery-corpus-cut
test together with the new material tests. On the final code it reported:

```text
740 passed, 12 skipped in 66.90s
```

The skips are pre-existing conditional cases rather than unexpected failures.
An earlier sandboxed invocation was not counted because Windows denied pytest
access to its temporary directory during setup and cleanup. Re-running the same
selection with an isolated permitted temporary directory produced the result
above.

The four acquisition-workspace files were independently hash-compared with
their fixture copies and all four comparisons were exact. The acquisition and
pytest temporary directories were then deleted; the exact fixture files and
retrieval record remain in the repository.

The tests ran locally under Python 3.13.12, `cryptography` 46.0.7, OpenSSL 3.5.5,
Windows 11 AMD64, on an Intel64 Family 6 Model 189 processor. They are
deterministic software checks and did not use GPU1, GPU2, CPU1, CPU2, the
supercomputer, a timestamp service, a study endpoint, road-traffic data, SUMO,
or a PINN workload.

## Machine-configuration assessment

For identical retained input bytes and a compatible verified dependency stack,
the canonical JSON, exact role ordering, and complete-file SHA-256 results are
independent of CPU/GPU placement. Library/runtime identity still belongs in a
future validator runtime closure because parser behaviour may differ across
versions.

This bounded conclusion does not transfer to urban traffic simulation, PINN
training, stochastic calibration, wall-clock performance, or floating-point
scientific outcomes. Those remain subject to the project's machine-specific
provenance, paired candidate/comparator execution, numerical equivalence and
environment-sensitivity analysis, and prohibition against treating machines or
seeds as independent scientific samples.

## Post-test governance state

The fail-closed governance validators remained internally consistent:

```text
pipeline DAG: valid; 20 stages; 25 gates; 0 errors
governance links: valid structural semantics; 25 draft gates; 0 passed gates
P0 scientific semantics: valid internal consistency; all authorization false
P0_READY=false
FILES_WITH_TBD=15
MACHINE_READ_ERRORS=0
SENSITIVE_ASSIGNMENTS=0
G0_GP0_READY=false
```

The readiness command's non-positive result is required while the scientific,
data, statistical, freeze, and independent-sign-off fields remain unresolved.
It was not converted into a pass because this software slice passed. The dirty-
tree flag at this point reflected the reviewed uncommitted slice and is resolved
only by the repository commit/checksum procedure.

## Remaining blockers and next slice

The following work remains mandatory before any timestamp validation can be
positive:

1. define a new provider-configured schema with an exact provider endpoint,
   TSTInfo request policy, algorithm suite, complete fixed CA/root identities,
   dynamic-signer admissibility rules, CRL roles/floors, validity and uncertainty
   semantics, resource limits, and report schema;
2. bind that new policy prospectively into a new cadence plan rather than
   mutating the provider-unconfigured v0.2 plan;
3. construct and retain exact role-separated RFC 3161 request DER with fresh
   nonce and a message imprint over each complete domain-separated envelope;
4. acquire and retain exact response, CMS, dynamic signer, transaction-specific
   CRLs, and acquisition diagnostics;
5. verify request/response imprint, nonce and policy equality, CMS signature,
   ESSCertIDv2, dynamic certificate shape, the dedicated path, token-time
   validity and revocation, and runtime closure entirely offline;
6. issue a separately typed validation report and reconcile it to the cadence
   plan and receipt-corpus-cut records; and
7. independently complete all scientific, data, statistical, and review
   prerequisites before any confirmatory urban road-traffic experiment.

Until then, the defensible result is only a structurally replayable,
non-authorizing provider-material observation.
