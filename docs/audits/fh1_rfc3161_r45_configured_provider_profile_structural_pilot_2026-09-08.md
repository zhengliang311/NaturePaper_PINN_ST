# F-H1 RFC 3161 dedicated-R45 configured-provider structural pilot — 2026-09-08

> **Internal audit record — not submission material.** Version markers,
> configuration states, validation controls, test counts, and qualification
> language in this record belong only to the reproducibility archive. They must
> not enter the manuscript, Methods, figures, tables, or Supplementary
> Information of a Nature-family submission.

## Decision

The v0.3 static configured-provider profile passes this bounded structural pilot.
The accepted conclusion is limited to:

> One exact, non-authorizing dedicated-R45 provider configuration can be
> deterministically reconstructed from an exact provider-unconfigured validator
> identity and the complete retained R45 material observation.

This conclusion does not show that the provider currently implements the selected
dynamic response profile. It does not authorize CRL acquisition or timestamp
submission, construct a request, observe or validate a response, issue a report,
bind a cadence plan, establish an external time anchor, authorize road-traffic
research execution, or support a scientific claim.

The reviewed implementation is:

```text
src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_r45_configured_profile_v03.py
```

Its formatted pre-commit complete-file SHA-256 at this review point is:

```text
a74de8b040d6d43ae60642aaaf8600dfe2d47572e9a6a618748d03b0dc12aa8a
```

The repository checksum manifest becomes the final complete-file identity after
commit. The value above identifies the working-tree source used for this pilot.

## Why this slice stops at configuration

Three integration facts rule out an immediate configured transaction:

1. the existing RFC 3161 v0.2 request factories accept the exact old
   provider-unconfigured policy type and permanently require
   `provider_configured=false`;
2. cadence/reconciliation v0.2 currently rejects every non-null anchor report
   until a validator exists; and
3. the currently frozen report vocabulary and fields do not directly expose the
   proposed dedicated-R45 internal outcomes, dynamic signer, two CRLs, closed time
   uncertainty interval, runtime identity, and complete transaction-evidence
   bindings.

Cadence v0.2 treats a policy as opaque complete bytes, and its lineage rules allow
a successor epoch to change that digest. This is not sufficient to make an old
request or report compatible. Binding a new policy before the transaction and
report contracts exist would create a hash-linked but non-executable artifact.
This pilot therefore keeps `prospective_plan_bound=false` and
`transaction_artifact_schemas_bound=false`.

## Exact dependency replay

The factory accepts only:

```text
exact factory-issued ValidatorProfileV02
exact complete ValidatorProfileV02 canonical file bytes
exact factory-issued R45 provider-material observation v0.1
exact complete provider-material observation canonical file bytes
```

No endpoint, OID, algorithm, certificate identity, CRL floor, transport behavior,
resource limit, state, or authority field is caller-selectable. Derivation and
every public property replay:

- the complete base validator-profile file;
- the complete material-observation file;
- the exact retrieval record;
- four exact certificate DER files; and
- two exact CRL DER files.

The object retains exact immutable snapshots, rechecks dependencies before and
after construction, and reconstructs its full canonical JSON file on every access.
A retained loader rebuilds from all dependency domains and requires byte-for-byte
equality. Exact type checks reject `bytearray` even when content compares equal.
Equal-byte, factory-issued dependency replacement remains replay-equivalent;
changed-byte replacement fails closed.

The golden test profile uses deterministic synthetic source/runtime closure labels
and the committed real public-material fixture. Its 16,114-byte canonical file is
within the 64 KiB cap and has complete-file SHA-256:

```text
dde780ff3bdebb286cf06f0cec1a98be8c0ae735cb3aa7dcad2ff634af1a5361
```

This golden digest is a deterministic software test vector, not a production
validator identity or external timestamp.

## Configuration closed by this pilot

The profile freezes:

- exact `r45standard` URI, POST method, request/reply media types, status 200,
  no redirects, no content coding, no ambient proxy, one attempt, fixed timeouts,
  and explicit non-trust of all HTTP metadata;
- strict-DER RFC 3161 request version 1, SHA-256 with explicit NULL, exact R45
  CodeSign policy, caller-inaccessible 16-octet positive CSPRNG nonce, `certReq`,
  no nonce reuse, and no extensions;
- bounded-BER response and strict-DER TSTInfo, exact status shape, policy/imprint/
  nonce equality, one-second maximum accuracy, six fractional digits, absent
  default `ordering=false`, TSA-name binding, and no extensions;
- SignedData version 3, one SHA-384 digest algorithm, one version-1 SignerInfo,
  SHA384-with-RSA, exact four-attribute set semantics, content/message-digest/
  CMSAlgorithmProtection bindings, ESSCertIDv2 four-way signer selection, exact
  signed-attribute signature input, and mandatory CMS signature verification;
- a dynamic, non-DER-pinned signer with exact strict-DER extension set and required
  SKI, AKI, AIA, CDP, subject, RSA, KU, EKU, BasicConstraints, policy, issuer,
  signature, validity, retention, and content-selection predicates;
- the unique dynamic-leaf → exact Offline R45 CA → exact dedicated self-signed R45
  root primary path, with no system trust, AIA path building, alternate path,
  cross-path fallback, or auxiliary path building;
- unordered CertificateSet role assignment and only the two allowed fingerprint-
  set shapes, with the exact cross+R6 pair all-or-none and inert;
- exactly two direct, complete, strict base-CRL roles, fixed issuer/URI mappings,
  signature verification, number floors 3 and 28, scope and time requirements,
  and non-pinning of rotating complete CRL hashes;
- a separate bounded CRL acquisition profile requiring one GET per role, exact
  response retention and digest, fixed media/status/timeouts, no redirects,
  transformations, proxy, credentials, or cache, and cryptographic origin only
  through the fixed issuer signature;
- closed integer-microsecond `genTime ± accuracy` comparisons against certificate,
  CRL, plan, and corpus-cut boundaries; and
- maximum response, ASN.1, signature, serial, RSA key, certificate, CRL, and future
  evidence sizes.

The profile contains acquisition and submission configuration but no acquisition
or submission capability. `network_acquisition_allowed=false`,
`crl_acquisition_allowed=false`, `network_submission_allowed=false`, and
`network_activity=false` are distinct exact state predicates.

## Positive and negative state audit

Exactly one top-level state is true:

```text
provider_configured = true
```

Every operational, authority, evidence, validation, and scientific state is false,
including provider-profile authorization, prospective plan binding, transaction
schema binding, network acquisition/submission/activity, request generation,
response/transaction observation, current dynamic-response empirical confirmation,
dynamic-signer and CRL evaluation, token validation, report issuance, external
anchor validation, research execution, production qualification, scientific-claim
authorization, and cross-machine pooling.

Nested booleans such as `nonce_required`, `crl_signature_verification_required`,
or `ess_cert_id_v2_required` are future validator requirements. They are not
positive evidence or authority states.

## Directed and adversarial tests

The focused suite contains 41 tests. It covers:

- golden complete-file and body-hash identities;
- all dependency complete-file and seven source-file bindings;
- exact provider, transport, request, response, CMS, signer, path, auxiliary,
  CRL-acquisition, revocation, temporal, resource, and outcome profiles;
- exact positive/negative state values and recursively immutable public views;
- factory-only construction, exact types, provenance, and dependency role checks;
- retained full reconstruction and semantically equivalent equal-byte replacement;
- dependency and private-snapshot mutation after sealing;
- dependency mutation between pre- and post-construction views;
- changed fields followed by recomputed public self-hashes;
- nested trust widening, CRL-count changes, and Boolean/integer substitution;
- missing LF, extra LF, CRLF, UTF-8 BOM, duplicate keys, and oversized retained
  input; and
- a static capability audit excluding transport, subprocess, filesystem-write,
  random, and clock operations as well as reuse of legacy request/response modules.

Focused result:

```text
41 passed
```

The integrated RFC 3161 and cadence regression suite then passed outside the
restricted pytest temporary-directory sandbox:

```text
1105 passed, 12 skipped
```

The initial sandboxed integrated run was non-evidentiary because pytest encountered
a Windows `PermissionError` while accessing its temporary directory. The
unrestricted rerun used a fresh temporary directory and completed without test
failures.

Ruff, format checking, and Python byte compilation also pass. These tests establish
the bounded software contract only. They do not test live provider behavior or
cryptographic validation of a new response.

Repository governance checks remained internally consistent:

```text
pipeline DAG:       20 stages, 25 gates, 0 errors
governance links:   25 draft gates, 0 passed gates, 0 errors
governance tests:   122 passed
P0 semantics:       internally valid, all authorization fields false
P0_READY:           false
FILES_WITH_TBD:     15
MACHINE_READ_ERRORS: 0
SENSITIVE_ASSIGNMENTS: 0
G0_GP0_READY:       false
```

The non-ready values are preserved findings, not failed software assertions and
not permissions to fill scientific decisions with guessed values.

## Machine-configuration assessment

The profile is derived only from exact bytes, canonical JSON, SHA-256, and bounded
pure-Python structure. For compatible dependencies, identical inputs must produce
identical bytes on CPU1, CPU2, GPU1, GPU2, or a supercomputer node. No scientific
experiment or remote compute resource was needed for this pilot.

Future cryptographic validation must record and recompute its exact source/runtime
identity, and results from different machine profiles must remain distinct until
explicitly reconciled. This is separate from machine sensitivity in SUMO or PINN
numerics, which requires paired scientific comparisons and tolerance analysis.

## Remaining blockers

Before a real project anchor can be called validated, the project still needs:

1. a fresh, bounded, retained non-project `r45standard` request/response observation
   to test the configured current dynamic response shape;
2. transaction-evidence and report schemas that retain the exact request/response,
   selected leaf, both CRLs, closed uncertainty interval, validation time, and
   runtime identity;
3. a configured policy and dual-role request-envelope implementation whose imprint
   covers the complete canonical envelope;
4. an offline validator implementing every registered CMS, path, revocation,
   runtime, role, and temporal predicate with directed and independent negative
   tests; and
5. compatible cadence/reconciliation integration and a new prospective plan.

No result from this pilot advances project-wide P0 readiness or the scientific
publication claim. It removes one reproducibility-engineering ambiguity while
preserving every evidence and authority boundary.
