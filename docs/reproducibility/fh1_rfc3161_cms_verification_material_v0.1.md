# F-H1 RFC 3161 non-authorizing CMS verification material v0.1

## Decision and scope

This contract derives the exact byte material that a later independent CMS
signature cross-check will consume. It is an internal reproducibility artifact,
not a verifier or a validation result. It does not invoke either OpenSSL or
`cryptography` for CMS-signature verification, validate an X.509 path or CRL
signature, establish revocation or temporal validity, issue an external-anchor
report, authorize a road-traffic simulation or PINN experiment, or support a
scientific inclusion decision. Replaying the pre-existing evidence contract does
use `cryptography` to parse X.509 certificates and CRLs structurally; that parse
does not verify their signatures or establish trust.

The implementation is
`src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_cms_material_v01.py`.
Its sole public derivation factory accepts exactly one factory-issued
`FH1RFC3161UnvalidatedAnchorEvidenceBundleV01`. The caller cannot inject response
bytes, a CMS token, signature bytes, signed attributes, TSTInfo, certificates,
expected digests, command-line arguments, subprocess environments, or backend
results. This preserves one mechanical source of truth for all later verifier
inputs.

## Exact derivation boundary

The factory captures the evidence bundle's one canonical byte string and factory
provenance once, replays the evidence seal from those captured bytes, and derives
all material from that same replay. It rejects a changed provenance or canonical
byte string before and after derivation. This single-capture rule prevents source
identity from one bundle state from being combined with payload bytes from
another bundle state during the bounded derivation.

The timestamp response is passed through the registered bounded response parser.
The companion then mechanically retains five exact byte sequences:

1. the complete CMS `ContentInfo` encoding exactly as embedded in the
   `TimeStampResp`, including an admitted original BER indefinite-length form
   rather than a DER re-encoding;
2. the one SignerInfo signature `OCTET STRING` content;
3. the flattened, independently strict-DER TSTInfo;
4. the exact signedAttrs signature-input DER obtained by replacing the implicit
   context tag with the DER `SET OF` tag; and
5. the fixed evidence-chain certificate whose role is exactly
   `TIMESTAMP_TOKEN_SIGNER`.

Each part must be a non-empty exact `bytes` value and remain within its fixed
individual and aggregate limits. Retaining these bytes establishes only that the
same parser-admitted response and evidence bundle reproduced the same candidate
inputs. It does not establish that the signature is mathematically correct or
that the signer is trusted.

## Signer-certificate cross-binding

Exactly one evidence-chain entry may carry the `TIMESTAMP_TOKEN_SIGNER` role. Its
fresh SHA-256 must equal both its evidence record and the registered signer
fingerprint. The selected certificate must also occur in the CMS embedded
certificate fingerprint set and equal the ESSCertIDv2 signer fingerprint.

The certificate is independently parsed as strict DER to measure its actual
issuer Name DER and serial number. Those measured values must equal both the
SignerInfo issuer-and-serial SID and the SigningCertificateV2 ESS issuerSerial;
the SID and ESS values must also equal one another. These are deterministic
identity cross-checks only. They do not verify a certificate signature, path,
validity interval, key usage, extended key usage, revocation state, or trust
anchor.

## Replay, seal, and exposure

The issued artifact retains the exact source bundle, five private byte parts, an
immutable public binding map, and an internal consistency seal. Every public
`bindings` access replays the original evidence and response semantics, derives
all five parts again, rechecks every certificate binding, and compares exact
types and values with the retained state. The returned binding map is a fresh,
local `MappingProxyType` copy. The private `_material_parts` sibling interface
performs the same complete replay before returning fresh byte values for a future
versioned verifier.

The public API exposes only source digests, per-part lengths and SHA-256 digests,
the derived material identity, and fixed-false qualification fields. It exposes
none of the five raw byte sequences. Python-level same-privilege mutation is not
treated as an adversary defeated by this seal; any detected retained-state or
source mismatch fails closed, while stronger execution identity remains the
responsibility of a future runtime boundary.

Every artifact fixes all of the following to `false`:

- `cryptographic_verification_performed`;
- `cms_signature_authenticity_established`;
- `certificate_path_trust_established`;
- `revocation_status_established`;
- `temporal_validity_established`;
- `eligible_for_external_anchor_report`;
- `authorizes_research_execution`;
- `production_qualified`;
- `authorization_issued`;
- `research_execution_allowed`; and
- `cross_machine_pooling_allowed`.

No public API can issue a validation or anchor report.

## Fixed public canary

The historical diagnostic response produces the following exact public
identities:

| Item | Octets | SHA-256 |
|---|---:|---|
| source evidence bundle | -- | `477ebb27a3074bc0947b287488c7223c413f2d00df558a8f42bf15cbb2e57717` |
| source validator profile | -- | `14beb5b11a2bcfba76382755983c319871c58f1e726129e0277b0cea2a80393c` |
| source timestamp response | -- | `41a7824ecad0e34cc3d0d34913e164250db0bcd0491f8bbac48ce85fccd2c1d4` |
| CMS ContentInfo, original BER | 7,651 | `f2e0ef98d44fc2d81bb6388777d9b135998188e6c2cc3315180f2dcba4ff423d` |
| SignerInfo signature contents | 384 | `3706fa4047679431b9a63959068b2bee74e6fc40494fa0a6c97fc8c242fef48e` |
| TSTInfo DER | 219 | `d623e66dfb564463a386f30bb169ab9c32ca6e54bc88132755da011e9964aa51` |
| signedAttrs signature-input DER | 325 | `45ddd0849f1ad77f8f84ca94c41a449f9d5a5bcac5167e762e50b849b9174aba` |
| fixed timestamp-token signer certificate DER | 1,678 | `832ad72e523fdeac83fa4694bce7c6cc261764882866566588c8adca3a838551` |

The resulting `cms_verification_material_sha256` is
`e5cf3c6b201576dab301f153ce211f668aa7b65d383b1f507dd03ee1c10812ba`.
This identifier binds the canonical public measurements under a domain separator;
it is not a signature, authentication token, or validation result. The historical
response remains a parser canary and a project-anchor negative, not a
cryptographic positive control.

## Structural test record

On 2026-09-07, the final main-agent seven-file RFC 3161 Windows selection
used Windows 11 build 26200 x86-64, Python 3.13.12, NumPy 2.5.2, SciPy 1.18.1,
pytest 9.1.1, and `cryptography` 46.0.7. It completed in 23.84 seconds with:

```text
235 passed, 2 skipped
```

The skips remain the Windows-permission-controlled symlink case and the
Linux-only literal-backslash filename case in the runtime-identity selection.
The exact candidate source and test SHA-256 values were, respectively,
`453449248e6d049d679a911680b85d778b673550818c09266dc09ed75ae32a85`
and `68922d7a83187cb68e1033f6daa92404994f63046bec82137715f24315c01ca5`.

The same two files were copied byte-for-byte to the isolated GPU2 checkout. A
dedicated environment at
`/home/erzhu419/fh1_runtime_identity_20260902_r1_stage/cms-material-py313-env`
used Linux 6.17.0-40 x86-64, Python 3.13.12, NumPy 2.4.3, SciPy 1.18.1,
pytest 9.0.3, and the server's existing `cryptography` 46.0.5. The focused
selection completed in 4.68 seconds with 28 passed; the same seven-file selection
completed in 40.42 seconds with:

```text
237 passed
```

The two Linux-only runtime-identity cases account exactly for the two Windows
skips. These are still two separately recorded machine-bound diagnostics, not one
pooled result.

An earlier GPU2 attempt deliberately reused an existing Python 3.12.3 environment
with NumPy 2.4.3, pytest 9.0.3, and `cryptography` 41.0.7. Three parser-only tests
passed, while 25 tests stopped in the older evidence layer because that release
lacks `CertificateRevocationList.next_update_utc`. Further incomplete mixed-ABI
environment probes stopped during collection. They are environment-compatibility
negatives, not candidate-code failures, and are not merged with the clean isolated
run.

## Activation boundary

The current runtime-identity v0.1 source closure fixes six release members and
does not include this CMS-material companion. It therefore cannot attest the
companion source used to produce these bytes. In addition, the current validator
profile declares `OPENSSL-TS-VERIFY`, which is not an admitted declaration of the
fixed CMS signature-only backend semantics required by the planned independent
cross-check. Neither contract may be promoted in place.

Before a dual-backend CMS operation can be enabled, a new immutable contract set
must version at least the validator profile, policy, transaction-evidence
binding, and runtime/release source closure. The operation must derive its inputs
only through this evidence-bound path and place fresh runtime captures before
and after both fixed backends, including a post-capture on every failure path.
Backend agreement would still establish only a bounded CMS signature diagnostic;
X.509 path, revocation, accuracy-aware time, plan-boundary, and report eligibility
remain separate fail-closed stages.

Until those versioned contracts and stages are independently implemented and
reviewed, release, production qualification, external-anchor report issuance,
and research authorization are prohibited.
