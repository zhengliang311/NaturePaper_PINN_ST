# F-H1 RFC 3161 v0.2 dedicated-R45 path threat model — 2026-09-08

> **Internal reproducibility design audit — not submission material.** The
> profile names, version identifiers, implementation controls, decision states,
> and audit language in this file belong only to the non-submission
> reproducibility archive. They must not be copied into the scientific narrative,
> Methods, figures, tables, or Supplementary Information of a Nature-family
> submission.

## Decision

The v0.2 production validator should admit one deterministic certificate path:

```text
dynamic RFC 3161 timestamp-token signer
  -> pinned GlobalSign Offline R45 Timestamping CA 2025
  -> pinned dedicated GlobalSign R45 self-signed timestamping root
```

The GlobalSign R45 certificate cross-certified by the R6 root and the R6
self-signed root must not be candidate certificates in this primary path. If the
current token carries those two certificates, they may be retained only as an
exact, all-or-none, inert auxiliary pair. They must never enter the primary trust
store, influence path construction, or provide fallback after any primary-path
failure.

This is a fail-closed engineering decision for one prospective urban road-traffic
research reproducibility mechanism. It is not a timestamp validation result. The
non-project capability probes and historical public canary used to select the
profile do not anchor a project plan, a road-traffic observation corpus, a traffic
signal control experiment, an extreme-event resilience analysis, a PINN model, or
any scientific conclusion.

## Evidence boundary and observed topology

An operator-side manual non-project capability observation on 2026-09-08 used
random, non-business message imprints and reported the R45 CodeSign policy at the
`r45standard` endpoint and a timestamp-token signer labelled in the `202510`
generation. No request, response, or certificate bytes from that observation are
treated here as retained project evidence. The committed request-only probe
performs no RFC 3161 transport and therefore cannot observe a provider, response,
policy, signer, or certificate hierarchy. In either case the endpoint and signer
labels are routing or display metadata only: the hierarchy and token policy must
be proven from a retained signed response and sealed offline trust material, not
inferred from a URL or name.

The retained v0.1 canary material follows the alternative path:

```text
timestamp-token signer
  -> GlobalSign Offline R45 Timestamping CA 2025
  -> GlobalSign Timestamping Root R45 cross-certificate issued by R6
  -> GlobalSign Root R6
```

Its three CRLs correspond, respectively, to the signer, the Offline R45 CA, and
the R45 cross-certificate. The third CRL is not needed by the dedicated-R45
primary path. A dedicated R45 self-signed root and an R6-issued R45 cross-
certificate remain distinct certificate objects even if their subject, SKI, and
SPKI are equal. Equality of identifiers or public keys must not collapse their
different trust-anchor and intermediate roles.

No DER fingerprint is authorized merely by this threat model. A future production
profile must obtain every fixed digest through a separately bounded non-project
provider-artifact acquisition and validation exercise that retains the exact
strict-DER objects. Neither the committed request-only probe nor the manual
topology observation authorizes those fingerprints.

## Threats in scope

The validator must fail closed against:

- substitution of a certificate having the same display name, issuer name, SKI,
  or AKI as a registered CA or root;
- automatic use of a host trust store, cached AIA certificate, or unregistered
  alternate path;
- downgrade from the dedicated R45 path to the longer R6 cross path;
- replay of a token for a different request, subject role, plan, corpus cut,
  nonce, policy, or message imprint;
- use of a signer certificate with widened EKU or KU, CA capability, an
  unregistered certificate-policy profile, an unsupported algorithm, or an
  invalid generation-time interval;
- silent intermediate-CA or root rotation;
- missing, stale, wrongly scoped, indirectly issued, delta, signature-invalid,
  or lower-numbered CRLs;
- HTTP AIA/CDP substitution, redirect, unbounded response, and expired-CRL
  replay;
- path-selection differences between cryptographic libraries or machines; and
- conversion of missing evidence, provider rotation, or unsupported material
  into a positive result.

The model treats same-privilege mutation of the executing Python process as a
separate runtime-identity problem. A later validator must still bind and replay
its exact source, dependency, executable, configuration, argument, environment,
and machine profile before it may issue an authoritative result.

## Minimum fail-closed provider profile

The provider profile should carry, or derive from one sealed trust-material
manifest, at least the following fixed values.

### Protocol and acquisition identity

- exact provider-profile and schema identifiers;
- exact request URI for acquisition, with redirects disabled;
- exact R45 CodeSign TSTInfo policy OID;
- message-imprint, CMS digest, CMS signature, certificate-signature, and
  algorithm-parameter profiles;
- nonce length and generation requirements, `certReq = TRUE`, ESSCertIDv2
  requirements, and the maximum declared timestamp accuracy;
- exact response, certificate, CRL, nesting, count, and aggregate byte limits;
  and
- an explicit statement that the request URI and HTTP transport are not roots of
  trust.

### Unique primary certificate path

- a primary path identifier naming the dedicated R45 self-signed-root path;
- the complete strict-DER SHA-256 digest of the Offline R45 issuing CA;
- the complete strict-DER SHA-256 digest of the dedicated R45 self-signed root;
- exact path length and certificate-role order;
- `system_trust_store_allowed = false`;
- `aia_path_building_allowed = false`;
- `alternate_path_building_allowed = false`; and
- `cross_path_fallback_allowed = false`.

Full DER, rather than subject names or public-key identifiers alone, is the
authorization boundary for the CA and trust anchor. The validator should still
parse and enforce their BasicConstraints, path-length, KU, EKU, validity,
SKI/AKI, supported signature algorithm, and critical-extension semantics. A
self-signature check on the dedicated root is an integrity diagnostic; trust
comes from the exact offline DER pin.

### Dynamic leaf-signer profile

The current leaf signer must not be pinned by complete DER. Normal leaf rotation
under the same pinned Offline R45 CA is admissible only when every following
predicate succeeds:

1. SignerInfo SID, ESSCertIDv2 certificate hash, ESS issuer/serial, and the exact
   selected leaf certificate all identify one certificate.
2. The selected leaf is embedded exactly once and its certificate signature
   verifies directly under the pinned Offline R45 CA.
3. Its issuer Name DER equals the pinned CA subject Name DER and its AKI equals
   the pinned CA SKI. SKI and AKI are linkage checks, not independent trust.
4. BasicConstraints is critical with `CA = false`.
5. ExtendedKeyUsage is critical and contains exactly `id-kp-timeStamping`.
6. KeyUsage is critical and equals the registered timestamp-signing use; CA and
   CRL-signing capabilities are forbidden.
7. The registered certificate-policy OID set is present, while the TSTInfo policy
   is independently equal to the requested R45 CodeSign TSA policy.
8. The subject-name profile remains within the registered GlobalSign R45
   CodeSign TSA family. This is a narrowing check, not a source of trust.
9. The leaf public-key type, minimum size, exponent, certificate-signature
   algorithm, CMS digest, and CMS signature algorithm equal the registered
   profile.
10. No unknown critical extension is present. Any new extension semantics outside
    the reviewed allowlist produce profile drift rather than silent acceptance.
11. The complete uncertainty interval
    `G = [genTime - accuracy, genTime + accuracy]` lies within the leaf and both
    primary-path CA/root validity intervals.

The issued evidence and report must nevertheless retain the exact selected leaf
DER, SHA-256 digest, serial, SKI, AKI, validity interval, extension profile, and
path identifier. A new leaf that changes issuer, algorithm, EKU, KU, policy, or
extension semantics is not an admissible rotation and yields an indeterminate
profile-drift result.

### Embedded-certificate shape

CMS CertificateSet is an unordered set. Physical encoding order must not select
roles. After unique signer selection by ESSCertIDv2 and SID, only these two
fingerprint-set shapes are admissible:

```text
{dynamic selected leaf, pinned Offline R45 CA}
```

or:

```text
{dynamic selected leaf, pinned Offline R45 CA,
 exact R45-by-R6 cross-certificate, exact R6 self-signed root}
```

For the second shape:

- the cross-certificate and R6 root must both be present or both absent;
- both must match their complete DER allowlist entries;
- both must be labelled inert auxiliary evidence;
- neither may be inserted into a trust store or supplied to path building; and
- their presence or absence must not change the primary-path result.

Unknown extras, duplicates, one member of the pair without the other, or a
changed auxiliary DER object yield `INDETERMINATE/PROFILE_DRIFT`, never `VALID`.
This strict shape deliberately trades availability for reproducible least
authority. A normal future replacement of an otherwise unused auxiliary
cross-certificate therefore requires a reviewed provider-profile revision. The
auxiliary pair adds no independent authenticity: CMS certificates are supporting
material, and the two paths share the same timestamp service and lower hierarchy.

## Primary-path revocation predicates

The dedicated-R45 primary path requires exactly two authoritative CRL roles:

1. an Offline R45 CA-issued CRL for the dynamic leaf; and
2. a dedicated R45 root-issued CRL for the pinned Offline R45 CA.

The R6-root-issued CRL belongs only to a separately defined R6 cross-path profile.
It should remain in the non-project capability-probe archive and must not become a
third condition for the primary result.

Current complete CRL DER must be retained and hashed in transaction evidence, but
must not be permanently pinned as provider identity because CRLs rotate. For each
primary CRL, the profile should freeze its role, exact issuer certificate or key
identity, registered CDP acquisition URI, and the minimum observed CRLNumber. A
higher future CRLNumber may pass the same profile; a lower number may not.

For target certificate `T`, fixed issuer `I`, CRL `C`, and generation-time
uncertainty interval `G`, the minimum predicate is:

```text
strict_DER(C)
and verify_crl_signature(C, I)
and C.issuer_name_der == I.subject_name_der
and C.AKI == I.SKI
and C.crl_number is present
and C.crl_number >= registered_minimum
and C is a complete direct base CRL
and C has no unsupported critical extension or incomplete reason scope
and C.thisUpdate <= G.lower
and G.upper <= C.nextUpdate
and initial_validation_at <= C.nextUpdate
and T.serial_number is absent from C
```

Delta CRLs, indirect CRLs, missing `nextUpdate`, ambiguous IssuingDistributionPoint
scope, unknown critical extensions, signature failure, issuer/AKI mismatch, absent
roles, and stale or regressed CRL numbers all block a positive result. Missing,
stale, unavailable, or unsupported revocation evidence is `INDETERMINATE` rather
than proof of revocation. An explicit target-serial entry is conservatively
`REJECTED` regardless of reason code or a favorable interpretation of its
revocation date.

An initial report should be issued while the retained CRLs are current. Later
replay can reproduce the historical evidence and predicates, but must not silently
claim a fresh present-day revocation check after `nextUpdate`.

## HTTP AIA/CDP replay boundary

AIA and CDP network access belongs to a bounded evidence-acquisition phase, not
to certificate validation. The validation phase must use only the sealed response,
fixed trust artifacts, and retained CRL bytes. It must not follow AIA, redirect,
consult a host cache, or use a host trust store.

For CDP acquisition:

- use the exact registered URI, disable redirects and content transformation,
  and enforce status, media-type, timeout, and byte limits;
- retain the exact raw response body, request URI, retrieval diagnostics, and
  SHA-256 digest;
- treat HTTP headers, `Date`, `ETag`, cache status, and collector wall-clock text
  as non-authoritative metadata; and
- establish CRL origin only by the pinned issuer's signature and role checks.

An on-path party can replay an older signed CRL. The minimum CRLNumber floor
rejects material older than the profile baseline, and `nextUpdate` rejects an
expired replay. These checks cannot prove that no emergency CRL with a higher
number was published during the still-valid interval. Without an authenticated
freshness service or independently evidenced latest-publication mechanism, the
result may claim only consistency with the retained, signature-valid,
profile-current CRLs—not absolute global CRL freshness.

## Rotation policy

### Leaf signer

A conforming new leaf under the same pinned Offline R45 CA may be accepted without
changing the provider profile. The exact new DER is transaction evidence, not a
new trust anchor. A test must demonstrate this property with a controlled test PKI
because the real GlobalSign CA private key is unavailable.

### Intermediate CA

An intermediate-CA replacement is never accepted from AIA, an embedded chain,
matching names, or matching SKI/AKI alone. It requires a new reviewed provider
profile. A planned rollover may be admitted before plan freeze only as a finite
allowlist of individually complete-DER-pinned CA entries, each with its own exact
path and CRL mapping. Wildcard CA rotation is forbidden.

### Trust anchor and auxiliary pair

A dedicated-root replacement requires a new profile and new prospective anchor;
it cannot modify an already frozen plan in place. A changed inert cross+R6 pair
also requires profile revision under the strict embedded-shape policy. An
emergency local denylist may retire an unsafe profile and turn a potential
positive result into `INDETERMINATE` or `REJECTED`, but it must never widen the
accepted authority set.

## R6 cross-path policy

If compatibility testing later requires the R6 path, it must have a different
profile identifier and exact path:

```text
dynamic leaf
  -> exact Offline R45 CA
  -> exact R45-by-R6 cross-certificate
  -> exact R6 self-signed root
```

That profile needs all three certificate-status CRLs. A primary dedicated-path
failure followed by cross-path success must remain a primary-profile failure; the
validator may not “try another path” and promote the result. Even when both paths
validate independently, they are alternate certification paths for the same TSA
and shared R45 key hierarchy, not independent timestamps or independent external
corroboration.

## Required test matrix

| Case | Required outcome |
|---|---|
| Current conforming signer, pinned primary CA/root, four-certificate embedded shape, two current primary CRLs | `VALID` only after all non-PKI predicates also pass |
| Same token with only selected leaf and pinned Offline R45 CA embedded | Same primary result |
| New leaf DER/SKI/serial, directly issued by the pinned CA and satisfying every leaf predicate | Positive rotation case |
| ESSCertIDv2, SID, issuer, serial, AKI, EKU, KU, policy, algorithm, BasicConstraints, or validity mismatch | No `VALID` |
| New CA with the same display name, SKI, or key but different DER | `INDETERMINATE/PROFILE_DRIFT` |
| Exact cross+R6 auxiliary pair added or removed together | Primary-path result unchanged |
| Only one auxiliary certificate, changed auxiliary DER, duplicate, or unknown extra | `INDETERMINATE/PROFILE_DRIFT` |
| Dedicated path fails while an R6 cross path succeeds | No primary `VALID`; no fallback |
| System trust store or AIA contains a usable alternate issuer | It is never called or selected |
| Primary CRL missing, reordered, wrong-role, wrong-issuer, AKI-mismatched, signature-tampered, lower-numbered, future-dated, expired, delta, indirect, or scope-incomplete | No `VALID` |
| Leaf or Offline R45 CA serial appears in its valid CRL | `REJECTED` |
| `G.lower` or `G.upper` crosses a certificate or CRL boundary by one microsecond | No `VALID` |
| Initial validation occurs after a required CRL `nextUpdate` | `INDETERMINATE` |
| R6 compatibility profile lacks its third CRL | No R6-profile `VALID` |
| CertificateSet encodings permute certificate order | Same deterministic role selection and path result |
| Profile, trust material, CRL-number floor, or path identifier is changed after plan freeze | Replay failure |
| HTTP serves a correctly signed but expired or below-floor CRL | `INDETERMINATE`, never non-revoked |

The current public fixture should cover exact-byte positive and corruption cases.
A separate, factory-controlled test PKI should contain two conforming leaf
generations under one synthetic pinned CA to prove rotation behavior. Test-only
keys and generalized helpers must not become caller-selectable production trust.

## Claims explicitly prohibited

Neither this threat model nor a future successful validator may claim that:

- the `r45standard` endpoint name itself establishes an R45 certificate path;
- the dedicated and R6 cross paths are two independent TSAs or independent
  corroborating anchors;
- a DN, SKI, AKI, AIA URI, CDP URI, or HTTP header establishes trust;
- a signature-valid HTTP-fetched CRL is necessarily the newest CRL published
  anywhere;
- absence of a serial from one CRL proves permanent non-revocation;
- the `202510` signer name guarantees a provider rotation schedule;
- a locally pinned dedicated root has universal operating-system, browser, legal,
  audit, or WebPKI acceptance;
- a capability probe or historical canary is a project external anchor;
- a valid timestamp proves authenticity, completeness, representativeness, or
  correctness of urban road-traffic observations;
- a valid timestamp supports causal, traffic-signal-control resilience, extreme-
  event, simulation, or PINN performance claims; or
- results produced under different runtime or machine profiles may be pooled.

At most, after all protocol, signature, path, revocation, runtime, request/response,
role, and temporal predicates pass, the validator may state that one exact sealed
subject digest was covered by one exact RFC 3161 token under the frozen dedicated-
R45 provider profile and the retained CRL evidence. Scientific validity remains a
separate research question.

## Reference boundary

Protocol and provider behavior should be checked against primary sources when the
production profile is frozen:

- [RFC 3161](https://www.rfc-editor.org/rfc/rfc3161.html)
- [RFC 5816](https://www.rfc-editor.org/rfc/rfc5816.html)
- [RFC 5280](https://www.rfc-editor.org/rfc/rfc5280.html)
- [GlobalSign current RFC 3161 code-signing guidance](https://support.globalsign.com/code-signing/code-signing/code-signing-windows-7-8-and-10)
- [GlobalSign Timestamping Practice Statement v1.1](https://www.globalsign.com/en/repository/GlobalSign-TPS-v1.1.pdf)
- [GlobalSign timestamping intermediate certificates](https://support.globalsign.com/ca-certificates/intermediate-certificates/timestamping-intermediate-certificates)
- [GlobalSign root certificates](https://support.globalsign.com/ca-certificates/root-certificates/globalsign-root-certificates)
- [GlobalSign example timestamp certificates](https://support.globalsign.com/ca-certificates/troubleshooting/example-timestamp-certificates)
- [GlobalSign repository](https://www.globalsign.com/en/repository)

Those references and the separate manual capability observation select a
bounded engineering profile; they do not convert this internal audit into
submission evidence.

The official support pages were rechecked on 2026-09-08. At that access time,
GlobalSign listed `GlobalSign Offline R45 Timestamping CA 2025`, published a
separate `GlobalSign Timestamping Root R45`, and documented the
`r45standard` RFC 3161 URL for code signing. These mutable web listings support
candidate selection only. They do not freeze an endpoint, authorize a DER
fingerprint, establish current revocation status, or replace retention and
strict replay of the exact provider artifacts used by a future prospective
profile.
