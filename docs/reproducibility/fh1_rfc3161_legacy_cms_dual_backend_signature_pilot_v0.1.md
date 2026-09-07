# F-H1 legacy RFC 3161 CMS dual-backend signature pilot v0.1

> **Internal non-submission reproducibility record.** This document must not be
> incorporated into the manuscript or supplementary information. Any
> transferable method detail must be independently rewritten in scientific
> language appropriate to urban traffic signal control and resilience.

## Decision and scope

`fh1_external_anchor_rfc3161_cms_signature_legacy_pilot_v01.py` implements a
bounded diagnostic for the CMS signature layer of an already sealed F-H1 RFC
3161 v0.1 evidence bundle. It does not validate an external timestamp anchor.
The diagnostic asks only whether two separately invoked verification paths
agree about the signature over the exact CMS signed-attribute bytes and, for
OpenSSL, the digest binding to the exact encapsulated `TSTInfo` bytes.

The artifact is permanently non-authorizing. It does not establish an X.509
path, revocation status, timestamp validity, a match to the F-H1 project
request, eligibility for an external-anchor report, production qualification,
or permission to execute any urban-road-traffic research workload.

## Closed input boundary

The sole public factory is:

```python
diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
    *,
    evidence_bundle: FH1RFC3161UnvalidatedAnchorEvidenceBundleV01,
    runtime_locator: FH1RFC3161RuntimeLocatorV01,
) -> FH1RFC3161NonAuthorizingLegacyCMSSignaturePilotV01
```

Both inputs must have their exact factory-issued types. The entry point accepts
no CMS bytes, signature, signed attributes, `TSTInfo`, certificate, expected
digest, command line, environment, timeout, output cap, backend callback, or
result label. CMS verification material is mechanically derived inside the
bracketed operation from one captured evidence byte string. This prevents the
caller from selecting verifier inputs separately or tuning execution controls
to obtain a preferred outcome.

The private material consists of the exact original BER `ContentInfo`, the
signature OCTET STRING content, strict-DER `TSTInfo`, the strict-DER SET OF
signed attributes used as the signature input, and the registered timestamp
signer certificate. Public output contains only lengths and SHA-256 identities,
never those raw bytes.

## Fixed cryptography semantics

The first backend uses the signer certificate mechanically selected and
cross-checked by the CMS-material contract. It requires an RSA public key with
3,072 bits and exponent 65,537, a 384-octet signature, and exact equality
between `SHA384(TSTInfo)` and the parser-replayed CMS `messageDigest` value. It
then invokes:

```text
RSA public key verify(
  signature,
  exact signedAttrs SET OF DER,
  PKCS1v1.5,
  SHA-384
)
```

The operation is not prehashed. `InvalidSignature` is the only exception
classified as a determinate rejection. Parsing, algorithm, runtime, or other
exceptions are `INDETERMINATE`.

## Fixed OpenSSL semantics

The second backend uses the exact executable, configuration entry, provider
directory, and library directory derived from the sealed v0.1 runtime locator.
Its fixed command template is:

```text
<pinned-openssl> cms
  -config <pinned-openssl.cnf>
  -provider-path <pinned-provider-directory>
  -provider default
  -propquery provider=default
  -verify -binary -inform DER
  -in <internal-exact-content-info>
  -certfile <internal-exact-signer-certificate>
  -nointern -noverify
  -no-CAfile -no-CApath -no-CAstore
  -verify_retcode
```

`-nointern` prevents OpenSSL from silently substituting the signer embedded in
the CMS object for the evidence-selected certificate. `-noverify` deliberately
keeps this operation at the signature layer instead of entering certificate-
path validation. `-nosigs`, `-no_attr_verify`, `-no_content_verify`, `-content`,
and `-cades` are absent and forbidden. In particular, supplying detached
content would permit a caller-selected byte string to replace the encapsulated
`TSTInfo` and is outside this contract.

The subprocess is deliberately restricted to POSIX/Linux, where a fresh
session permits process-group termination. Other platforms produce an
indeterminate backend observation and cannot execute this pilot's OpenSSL
operation. On Linux the subprocess uses `shell=False`, a closed standard
input, a blank-then-allowlisted environment, no inherited `PATH`, `HOME`,
`OPENSSL_*`, or `SSL_CERT_*` values, a 10-second deadline, a 16-KiB standard-
output cap, and a 64-KiB standard-error cap. Output streams are drained
concurrently. Timeout or overflow kills the isolated process group.
The platform predicate is exactly Python `os.name == "posix"` with
`sys.platform` beginning `"linux"`; other POSIX systems are out of contract.
Process-group termination covers only the launched group and is not a cgroup,
PID-namespace, or host-failure containment guarantee.

The actual argv and environment are instantiated from one module-owned
template and normalized back to that template before execution. Their
canonical template digests are recorded. `LD_LIBRARY_PATH` is the fixed
runtime library directory, and `cwd` is the private verifier directory rather
than the caller's working directory. Inputs are written in binary mode with
mode `0600` under a newly created, owner-bound mode-`0700` directory below the
fixed POSIX `/tmp` root. Cleanup is attempted in `finally`, verified by path
absence, and any cleanup failure forces `INDETERMINATE`.

OpenSSL acceptance requires return code zero, byte-for-byte equality between
complete standard output and the exact `TSTInfo`, and an empty parsed OpenSSL
error-code set. Return code zero with exact output but any parsed error code is
`OPENSSL_SUCCESS_WITH_ERROR_STACK` / `INDETERMINATE`; zero with different
output is also indeterminate. A non-zero return code is not by itself a
cryptographic rejection: only the fixed return code and a stderr error set
consisting solely of registered CMS verification/content-verification reasons
can produce `REJECTED`; every other backend failure is indeterminate.

At v0.1, determinate OpenSSL rejection requires return code `32` and a
non-empty parsed error-code set contained in `{1700006D, 1700009E}`. This
mapping is deliberately conservative and is not version-locked by the legacy
runtime contract. In an OpenSSL 3.5.5 corrupted-signature probe, the observed
stack also contained RSA/provider-layer codes `0200008A`, `02000072`, and
`1C880004`, together with `1700009E`; the OpenSSL result was therefore
`INDETERMINATE`, not `REJECTED`. The cryptography backend's determinate
bit-flip rejection and synthetic classifier tests do not constitute an
observed end-to-end `BOTH_REJECTED_SIGNATURE_ONLY` result. No such result is
admissible as empirical rejection evidence until the executable, provider,
configuration, and negative-case error mapping are prospectively locked and
replayed.

The command-line semantics were reviewed against the OpenSSL 3.5
[`openssl cms`](https://docs.openssl.org/3.5/man1/openssl-cms/) and
[`CMS_verify`](https://docs.openssl.org/3.5/man3/CMS_verify/) documentation.
That review does not establish equivalence of loaded runtime components and
does not stabilize version-dependent diagnostic error stacks.

## Four-state result

| Overall state | Exact interpretation |
|---|---|
| `BOTH_ACCEPTED_SIGNATURE_ONLY` | both backends determinately accepted the bounded signature check |
| `BOTH_REJECTED_SIGNATURE_ONLY` | both backends determinately rejected it |
| `BACKEND_DISAGREEMENT` | one backend accepted and the other rejected |
| `INDETERMINATE` | either backend was indeterminate or operation identity was not closed |

No state is named `VALID`. Backend agreement is not an external-anchor result.
`BOTH_REJECTED_SIGNATURE_ONLY` is part of the closed classifier state space;
its presence does not assert that a real end-to-end negative case reached it.

## Operation bracketing

The high-level factory captures the registered v0.1 release and runtime before
material replay or backend execution. After that capture succeeds, material
failure, backend acceptance, rejection, timeout, output overflow, ordinary
exceptions, and disagreement all pass through a `finally` block that attempts
a fresh post-operation capture. Missing post-capture, capture failure,
pre/post inequality, evidence drift, or locator drift forces the overall state
to `INDETERMINATE`.

Python `finally` cannot cover loss of the process, kernel, or host power. The
pilot therefore does not claim that every physical failure produces a post-
capture. The v0.1 runtime receipt also does not close executing-code memory,
same-privilege modify/restore, dynamic-library loading, configuration
includes, provider activation, temporary-input replacement, or the complete
validator source. Those limitations remain explicit blockers.

## Historical GlobalSign canary

The registered positive parser canary has these identities:

| Component | Octets | SHA-256 |
|---|---:|---|
| v0.1 evidence bundle | — | `477ebb27a3074bc0947b287488c7223c413f2d00df558a8f42bf15cbb2e57717` |
| v0.1 validator profile | — | `14beb5b11a2bcfba76382755983c319871c58f1e726129e0277b0cea2a80393c` |
| timestamp response | 7,660 | `41a7824ecad0e34cc3d0d34913e164250db0bcd0491f8bbac48ce85fccd2c1d4` |
| CMS material identity | — | `e5cf3c6b201576dab301f153ce211f668aa7b65d383b1f507dd03ee1c10812ba` |
| original CMS `ContentInfo` | 7,651 | `f2e0ef98d44fc2d81bb6388777d9b135998188e6c2cc3315180f2dcba4ff423d` |
| signature | 384 | `3706fa4047679431b9a63959068b2bee74e6fc40494fa0a6c97fc8c242fef48e` |
| `TSTInfo` | 219 | `d623e66dfb564463a386f30bb169ab9c32ca6e54bc88132755da011e9964aa51` |
| signed attributes | 325 | `45ddd0849f1ad77f8f84ca94c41a449f9d5a5bcac5167e762e50b849b9174aba` |
| signer certificate | 1,678 | `832ad72e523fdeac83fa4694bce7c6cc261764882866566588c8adca3a838551` |

The historical request omits the presently required policy field and uses a
shorter nonce. More importantly, its response message imprint and nonce are
not those of the current F-H1 plan-envelope request. It is a backend canary and
a permanent negative example for project-anchor qualification.

## Machine-bound interpretation

Each artifact binds the pre/post release-manifest, runtime-manifest, machine-
profile, Python, cryptography, OpenSSL executable, and configuration identities
available from the legacy capture. Windows can exercise the structural,
sealing, classifier, binary-file, and cryptography tests, but the legacy
OpenSSL subprocess is intentionally not executable there. The dated audit
records the separate GPU2/Linux execution of the POSIX-only process tests.
Records from different machines are reported descriptively and are never
pooled as one statistically or cryptographically equivalent result.

## Permanent non-qualification and replacement

Every result fixes all authenticity, trust-path, revocation, time, plan-anchor,
report, production, authorization, research-execution, machine-equivalence,
and cross-machine-pooling fields to `false`. It also fixes
`v01_profile_conformance=false` and `v01_policy_satisfied=false` because the
legacy profile names `OPENSSL-TS-VERIFY`, not this CMS/cryptography dual-backend
operation.

The pilot cannot be promoted in place. A formal successor requires a new
complete source/runtime identity contract, an admitted runtime lock, a new
dual-backend profile and policy, version-matched request/evidence/material
types, a newly frozen prospective F-H1 plan, and a new TSA transaction whose
response exactly echoes the new plan-envelope imprint, policy, and nonce.
