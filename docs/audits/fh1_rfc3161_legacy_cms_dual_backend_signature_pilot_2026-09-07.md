# F-H1 RFC 3161 legacy CMS dual-backend signature pilot — 2026-09-07

> **Internal non-submission audit record.** This document must not be included
> in the manuscript or supplementary information. Transferable method details
> require an independent rewrite in domain-scientific language.

## Decision

The legacy CMS-signature pilot is structurally admissible as a permanently
non-authorizing diagnostic and as evidence for designing a new, coherent RFC
3161 validator contract. It is not an external-timestamp validation result and
cannot be promoted in place. It creates no certificate-path, revocation,
temporal-validity, plan-anchor, report, production, authorization,
research-execution, machine-equivalence, or cross-machine-pooling state.

The historical GlobalSign response is useful only as a fixed backend canary.
Its message imprint and nonce do not match the current F-H1 project request,
and its legacy validator profile names different OpenSSL semantics. No result
in this audit authorizes an urban-road-traffic-network simulation or inclusion
of a result in the scientific corpus.

## Candidate source identity

The final candidate module and test were copied byte-for-byte to GPU2. Their
SHA-256 values were:

```text
module  9e68b8df3a11fe272897c511e46432021e4d62e69db8d20d576eead456569135
test    e3de8a17e24b22d4d1e623daec5128dfb476404e425cb1e8dd224c5cd6589fcf
```

The fixed canonical OpenSSL argv- and environment-template SHA-256 values were:

```text
argv template         3d60d8c8ba40c06f68f154504025e3a521f9482e8a973f6869f96f8e7278660b
environment template  7fed4487995708b0d45ae28efd54b4a8fda543fc922761bcc4962fb408a70200
```

## Implemented controls

- The only public operation accepts one exact factory-issued legacy evidence
  bundle and one exact factory-issued runtime locator. It accepts no raw CMS
  input, expected digest, executable, argv, environment, timeout, output cap,
  working directory, temporary root, callback, or caller-supplied result.
- Material is replayed from one captured evidence byte string. The exact
  original BER CMS `ContentInfo`, strict-DER `TSTInfo`, signed-attribute
  signature bytes, CMS signature, and evidence-selected signer certificate are
  bound internally and are not exposed in public output.
- The cryptography path fixes RSA-PKCS1v1.5/SHA-384, prohibits prehashing,
  checks the `TSTInfo`/`messageDigest` binding, and distinguishes only an
  `InvalidSignature` exception as determinate rejection.
- The OpenSSL path fixes CMS verification of encapsulated content with the
  evidence-selected signer and prohibits all signature-, attribute-, or
  content-bypass options. A zero return code is accepted only when complete
  stdout equals the exact `TSTInfo` byte string and parsed stderr contains no
  OpenSSL error code.
- OpenSSL execution is restricted to Linux, uses `shell=False`, a closed and
  allowlisted environment, a private fixed-`/tmp` working directory, binary
  mode-0600 inputs, a new process group, a 10-second timeout, bounded concurrent
  stdout/stderr drains, verified cleanup, and one source of truth for actual
  and recorded argv/environment templates.
- Pre-operation capture precedes replay and both backends; post-operation
  capture is attempted in `finally`. Runtime, locator, or evidence drift and
  every missing or failed post-capture force the overall state to
  `INDETERMINATE`.
- Backend observations now have exact, backend-specific field sets. A sealed
  result is rejected if an accepted or rejected state contradicts its reason,
  algorithm, digest-binding flag, return code, stdout identity, timeout or
  overflow state, parsed error-code set, execution error, or cleanup result.
- All qualification fields are fixed to false and all legacy incompatibility
  and incompleteness blockers are mandatory. Additional keys cannot create
  authority after recomputing the non-secret body digest.

## Local Windows verification

The final local environment was:

```text
OS             Windows 11 build 26200 x86-64
Python         3.13.12, Anaconda build, MSC v.1942 64 bit
NumPy          2.5.2
SciPy          1.18.1
pytest         9.1.1
cryptography   46.0.7
OpenSSL CLI    3.5.5, VC-WIN64A
```

Ruff and Python compilation were clean. The final focused suite completed in
12.38 seconds with:

```text
52 passed, 10 skipped
```

The final eight-file RFC 3161 integration selection completed in 28.11 seconds
with:

```text
287 passed, 12 skipped
```

Ten focused skips are the Linux-only OpenSSL execution tests. The other two
integration skips are inherited runtime-identity platform cases. Windows still
exercises the exact classifier, cryptography verification and bit-flip
rejection, result sealing, all non-authorization constraints, binary private-
file writing, and mocked process semantics.

During development, an actual Windows byte-preservation test exposed that
`os.open` without `O_BINARY` could transform line-feed octets. The private
writer was changed to include `O_BINARY` when the platform defines it, and the
byte-for-byte regression now passes. This was a software defect and fix, not a
scientific or external-anchor result.

Independent QA found no remaining P0 or P1 issue after the working-directory,
process-group, cleanup, argv/environment, exact qualification, backend-schema,
and state-matrix fixes. The state-matrix hardening added 25 re-signed
contradiction cases covering extra and missing keys, determinate reasons on
indeterminate records, unchecked digest binding, return-code drift, output-
identity drift, timeout, execution error, cleanup failure, and unregistered
rejection codes. A separate regression proves that return code zero and exact
content accompanied by an OpenSSL error-code stack is produced as
`INDETERMINATE`, consistent with the validator's indeterminate-state schema.

The exact integration selection was:

```text
tests/evaluation/test_fh1_external_anchor_rfc3161_plan_v01.py
tests/evaluation/test_fh1_external_anchor_rfc3161_request_v01.py
tests/evaluation/test_fh1_external_anchor_rfc3161_evidence_v01.py
tests/evaluation/test_fh1_external_anchor_rfc3161_response_v01.py
tests/evaluation/test_fh1_external_anchor_rfc3161_response_redteam_v01.py
tests/evaluation/test_fh1_external_anchor_rfc3161_runtime_identity_v01.py
tests/evaluation/test_fh1_external_anchor_rfc3161_cms_material_v01.py
tests/evaluation/test_fh1_external_anchor_rfc3161_cms_signature_legacy_pilot_v01.py
```

## GPU2 Linux verification

At `2026-09-07T15:55:06Z`, the final GPU2 environment was:

```text
OS             Linux 6.17.0-40-generic x86_64, glibc 2.39
Python         3.13.12, Anaconda build, GCC 14.3.0
NumPy          2.4.3
SciPy          1.18.1
pytest         9.0.3
cryptography   46.0.5
system OpenSSL 3.0.13, debian-amd64
```

Remote SHA-256 recomputation matched both candidate files exactly. The focused
suite, including all ten Linux-only tests, completed in 42.12 seconds with:

```text
62 passed
```

The same eight-file RFC 3161 integration selection completed in 235.86 seconds
with:

```text
299 passed
```

An earlier pre-final remote invocation omitted `PYTHONPATH=src` and stopped
during test collection. It executed no test and is not counted as verification
evidence. The corrected and final commands fixed `PYTHONPATH`, used the
dedicated Python environment, disabled the pytest cache provider, and used
unique basetemp directories.

## Direct GPU2 OpenSSL probe

The direct probe was intentionally separate from the high-level factory. A
private mode-0700 runtime-shaped directory under `/tmp` received regular-file
copies of the system OpenSSL binary, configuration, `libcrypto.so.3`,
`libssl.so.3`, and provider module. No symlink was admitted. These copied
components had SHA-256 values:

```text
openssl       30cc7c491903d6d8bca54406889c0334a167777397458214b5bd498c51b6fd97
openssl.cnf   529815b0dd4bd6608bafeeb3d410b0683374e61aef792b3e3f38b3767d26f747
libcrypto     6a66c3ba6b3749aacc9497973fff00f6ba61c703ba7015d0d7ab3fd9510974b6
libssl        8e49cebd373d90b55f3626da71dd97fe8e95c68dc4c064d8962b27907690736e
legacy.so     440032d41006f69e223c44146846f1f9c8ae9b7b2148cd247ea663da243b22da
```

For the unchanged historical canary, the actual OpenSSL path returned code
zero, produced 219 stdout octets with SHA-256
`d623e66dfb564463a386f30bb169ab9c32ca6e54bc88132755da011e9964aa51`,
matched the exact `TSTInfo`, and reported `ACCEPTED`. Stderr was 130 octets with
SHA-256
`2c71eef1841c5ebc700ff8de5d830290133f6bbf2bc816a3e0cabafd1a9a85293`.
There was no timeout, overflow, execution error, or cleanup failure.

For the negative probe, the unique embedded 384-octet CMS signature began at
offset 7,267 in the original `ContentInfo`; its first byte was flipped in both
the OpenSSL input and the matching diagnostic part. OpenSSL returned code 32,
zero stdout octets, and 606 stderr octets with SHA-256
`c46752e9a801606b4434af7e4c4f17d1e68528fd08cc99a0b462b1878415c3232`.
The parsed error-code set was exactly:

```text
02000072
0200008A
1700009E
1C880004
```

Because this set includes RSA/provider-layer codes outside the deliberately
narrow CMS-only whitelist, the recorded state was
`OPENSSL_FAILURE_NOT_UNAMBIGUOUS` / `INDETERMINATE`, not `REJECTED`. This
independently reproduces the error-code shape observed by QA with OpenSSL 3.5.5
and demonstrates why a nonzero return code cannot be treated as a determinate
cryptographic rejection without a prospective, version-bound negative-case
contract. The whitelist was not widened after observing the result.

The earlier OpenSSL 3.5.5 QA probe was likewise unsealed and unbracketed. Its
timestamp, binary hash, and raw stdout/stderr were not retained, so it remains
an exploratory observation rather than independently replayable repository
evidence.

The copied GPU2 OpenSSL layout was not the sealed v0.1 runtime and differed
from it in Python, cryptography, and OpenSSL identities. The direct probe is
therefore backend diagnostic evidence only. It is not a bracketed pilot
artifact, a cross-machine equivalence result, or an external-anchor report.

## Cleanup and machine interpretation

The module left no `fh1-rfc3161-cms-pilot-*` private verifier directory after
either direct probe. After validating their exact resolved `/tmp` paths, the
final pytest basetemp directories and the copied probe layout were removed.
Those temporary files are not recoverable. Their hashes and parsed code set are
retained as reported observations; the deleted raw remote probe artifacts are
not independently recomputable from this repository. OpenSSL stderr also
contains invocation-specific configuration paths and process-address prefixes,
so its per-run hash is an observation rather than a cross-run invariant.

Windows and GPU2 results remain separate machine-bound records. Differences in
operating system, OpenSSL, cryptography, NumPy, SciPy, pytest, process control,
and test duration are disclosed rather than pooled. Their agreement on the
shared deterministic cases supports portability diagnostics only and does not
establish statistical, cryptographic, or scientific machine equivalence.

## Residual blockers and successor requirement

The real negative probe did not produce a determinate OpenSSL rejection under
the conservative v0.1 mapping. `BOTH_REJECTED_SIGNATURE_ONLY` remains a closed
classifier state tested with synthetic observations, not an observed
end-to-end outcome. The runtime v0.1 release closure also omits the material and
pilot sources, retains a DRAFT/HOLD portable lock, and does not exclude
same-privilege modify/restore or temporary-input replacement. No complete
X.509 path, critical timestamping EKU, CRL signature/scope/time/serial,
accuracy-aware timing, project request/response, or report validation exists.

The validator closes every determinate backend state but does not reverse-bind
every individual `INDETERMINATE` reason to all diagnostic fields. A re-signed
payload could therefore misstate why a conservative downgrade occurred, but it
cannot create acceptance, rejection, report eligibility, or authorization.
The formal successor must use an exact reason-to-field matrix for every state.

A formal successor must be a new, mutually coherent contract family rather
than a reinterpretation of this pilot. Before freezing a new prospective F-H1
plan, it must define both `PLAN_MANIFEST` and `RECEIPT_CORPUS_CUT` roles; bind a
new profile, policy, request, evidence, response, CMS material, full validator,
complete source/runtime closure, and report issuer; and complete a new TSA
transaction for each role. Only dual-backend acceptance plus path, revocation,
time, role, subject, runtime, and pre/post identity closure may ever support a
validated report.

Internal version, profile, closure, state-machine, and verification-record
language in this audit belongs only to the non-submission reproducibility
archive. It must not enter the scientific manuscript or supplementary
materials, which use the professional vocabulary of urban traffic signal
control, traffic-system resilience, simulation, extreme-event response, and
physics-informed neural networks.
