# FH1 RFC 3161 R45 non-project observation structural pilot — 2026-09-08

## Decision

Retain the response as a permanently non-project, unvalidated parser fixture.
Do not treat it as an external anchor, validated provider response, project
artifact, scientific result, or publication material.

The observation removes one implementation uncertainty: the current endpoint
returned a response whose visible dynamic-signer and auxiliary-certificate
shape is compatible with the configured R45 candidate profile. Compatibility
of untrusted structure is not cryptographic or temporal validity.

## Controls exercised

- CPU2 was selected because GPU1 and GPU2 remained reserved for another task.
- The remote script target and output directory were checked absent.
- The uploaded collector SHA-256 matched the locally reviewed source before
  execution.
- The source has one fixed HTTP POST path and no application redirect, proxy,
  credential, cache, or retry path.
- The response reader retained at most the 256 KiB cap plus one detection byte.
- The six generated acquisition members and executed source were retrieved by
  exact names. Local sizes and hashes match the acquisition manifest.
- Offline tests rebuild the exact request and parse the retained response
  without network access.

## Post-observation adversarial review

Independent review found three limitations in the exact executed collector:

1. its 30-second deadline was cooperative rather than a process wall-clock hard
   limit;
2. its header JSON represented parsed fields rather than raw HTTP header bytes;
3. direct exclusive writes could leave a partial final-name file if storage
   failed after creation.

No limitation changes the exact response bytes already retained. Each prevents
stronger acquisition or custody claims. The fixture README and reproducibility
record disclose all three.

The maintained collector was then advanced to v0.2 and hardened as follows:

- timing keys now say `connect_socket_timeout` and `cooperative_deadline`, while
  process hard-limit and DNS hard-bound claims are explicitly false;
- header schema and manifest say
  `HTTP_CLIENT_PARSED_FIELDS_NOT_WIRE_BYTES` and wire-octet retention is false;
- publication uses binary temporary-file writes, short-write loops, file
  synchronization, exclusive same-directory hard linking, byte reread, and
  cleanup;
- failure manifests include a bounded inventory of retained members;
- success and failure manifest bodies carry self-hashes;
- denial states now also cover request validation, generic cryptographic
  verification, report issuance, authorization, research execution, production
  qualification, and promotion.

Windows testing exposed and fixed a binary-mode defect in the first hard-link
implementation before it could be used: an `os.open` descriptor without
`O_BINARY` transformed line-feed octets. The final maintained implementation
sets `O_BINARY` when available and passed exact readback tests.

## Offline findings

The exact request replay matches its retained challenge, domain separator,
SHA-256 imprint, policy, nonce, and `certReq`. The unvalidated response semantic
snapshot reports the requested imprint and nonce, a granted status, the R45
policy, one-second accuracy, one SignerInfo, four expected signed attributes,
and the allowed four-certificate auxiliary set.

The embedded fixed-certificate SHA-256 values match the provider-material
snapshot:

- offline R45 Timestamping CA 2025:
  `52373a21b95b5e6de12a2bcf0ffb7d6a633b4caad725f64f6236fbe989dbc29e`;
- inert R45-by-R6 cross certificate:
  `6afbc07c724c6f75c7743392f32bf5780bd5dd39268544d4882e7aec1add0282`;
- inert R6 root:
  `2cabeafe37d06ca22aba7391c0033d25982952c453647349763a3ab5ad6ccf69`.

The unvalidated dynamic signer hash is
`832ad72e523fdeac83fa4694bce7c6cc261764882866566588c8adca3a838551`.
The dedicated self-signed R45 root is not embedded, consistent with the
configured primary-path design.

The dynamic certificate bytes also have the configured candidate shape:
RSA-3072/e=65537, a 16-octet positive serial, SHA384-with-RSA, the expected
issuer and authority-key identifier, the configured subject-CN pattern, exactly
eight extension OIDs with the configured three critical OIDs,
digital-signature-only key usage, timestamping-only EKU, `CA=FALSE`, two policy
OIDs, and the configured AIA and CRL-distribution URI forms. This is an
untrusted-byte description, not a certificate or path validation.

The request's message imprint has a permanent non-project
domain-plus-challenge preimage. The configured project profile instead requires
the complete configured request-envelope canonical file. The semantic binding
therefore intentionally differs, which independently prevents promotion of this
observation into a configured transaction.

## States that remain false

Response authenticity, CMS signature validity, ESS signer selection,
certificate-path validity, dedicated-root trust, CRL acquisition and signature,
revocation, full-time-interval coverage, authoritative time, runtime identity,
profile authorization, prospective-plan binding, transaction-schema binding,
report issuance, external-anchor validity, research execution, production
qualification, scientific-claim authorization, and cross-machine pooling all
remain false.

No manuscript or supplementary-science file was changed. This audit language is
restricted to the non-submission reproducibility archive.

## Verification performed

- maintained collector unit tests: 50 passed;
- fixture exact-byte and unvalidated semantic replay tests: 9 passed;
- combined maintained-collector and fixture run: 59 passed;
- RFC 3161/R45 related offline integration regression: 757 passed, 33 skipped,
  1,473 deselected;
- Ruff checks were run on the maintained collector and its test module;
- OpenSSL `ts -reply -text` and certificate listing were used only as secondary
  offline diagnostics and did not confer validation.

The next implementation step is a fresh dedicated-R45 semantic/CMS observation
layer that dynamically selects the signer by SID and ESSCertIDv2 and treats the
cross/R6 pair as inert. It must still issue no production validation report until
the policy, plan, evidence/report schemas, two CRLs, and runtime bracket are
bound and authorized.
