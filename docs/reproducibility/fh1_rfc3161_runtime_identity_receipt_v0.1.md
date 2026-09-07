# F-H1 RFC 3161 non-authorizing runtime identity receipt v0.1

## Decision and scope

This contract records a bounded local software identity for later F-H1 RFC 3161
validation work. It is a reproducibility artifact, not a validation result. It
does not verify a CMS signature, X.509 path, revocation state, or timestamp time
semantics; it does not authorize a road-traffic simulation, PINN experiment, or
scientific claim; and it has no API that can issue `VALID` or a submission
report.

The implementation is
`src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_runtime_identity_v01.py`.
Its public construction path has two factory-issued inputs:

1. `FH1RFC3161RuntimeLocatorV01`, built from exactly one absolute release root
   and one absolute runtime root; and
2. the existing factory-issued `FH1RFC3161ValidatorProfileV01`.

The caller cannot supply expected digests, versions, member lists, command-line
arguments, or subprocess environments to the receipt factory. The validator
profile is the only declaration object, and every identity declaration in that
profile is compared with newly measured bytes.

## Fixed layout

The release manifest has six module-owned members: the portable runtime lock,
the plan, request, transaction-evidence, response-semantic, and runtime-identity
contracts. The response-semantic contract is recorded only as a provisional
source candidate. It is not represented as a complete RFC 3161 validator, and
`REGISTERED_COMPLETE_VALIDATOR_SOURCE_NOT_PRESENT` is unconditional in v0.1.

The runtime layout has fixed locations for:

- the exact non-symlink executable `python/bin/python3.11`;
- the CPython 3.11 `cryptography` package tree,
  `cryptography-46.0.7.dist-info/METADATA`, `RECORD`, and exactly one Rust
  extension;
- the OpenSSL executable;
- the OpenSSL configuration entry and complete bounded configuration tree;
- `libcrypto.so.3` and `libssl.so.3`; and
- the complete bounded provider-module tree.

Two canonical manifest files are also fixed prerequisites:

- `manifests/fh1_rfc3161_validator_release_manifest_v0.1.json` under the release
  root; and
- `manifests/fh1_rfc3161_openssl_runtime_manifest_v0.1.json` under the runtime
  root.

Each file must equal the manifest regenerated from the actual layout byte for
byte, use sorted compact JSON, and end in exactly one LF. The receipt records
the SHA-256 of each complete manifest file. Internal record/component digests
are retained for diagnostics but are not substituted for profile file hashes.

## Frozen portable-lock boundary

This version recognizes exactly
`configs/environments/common_linux_portable_runtime_lock_v0.2.json` with byte
count `46993` and SHA-256
`164f6ccbe231ae82a56ee37a3ae0ac1d19536b5d94ea462913aa4b6cb59f5786`.
The file must also retain schema
`COMMON_LINUX_PORTABLE_RUNTIME_LOCK-v0.2.1`, status
`DRAFT_BYTES_FROZEN_NOT_STAGED`, `formal_eligible=false`,
`research_execution_authorized=false`, and fail-closed admission `HOLD`.
Changing those bytes or promoting the file in place is rejected before a
receipt can be issued.

Consequently, every v0.1 receipt has `production_qualified=false`,
`authorization_issued=false`, and `research_execution_allowed=false`. A future
positive qualification requires a new immutable admitted lock and a new
versioned contract; it cannot be obtained by changing a profile or local
configuration.

## Recalculation and seal

For every regular file, the collector first obtains no-follow path metadata,
rejects links/reparse points and non-regular types, conditionally adds
`O_NOFOLLOW` where the operating system exposes it, and binds the opened
descriptor back to the measured path identity. It reads the bytes twice through
that descriptor and requires unchanged device/inode/mode/size/mtime/ctime and
identical bytes. The Windows path-to-descriptor comparison omits the
platform-inconsistent creation/change-time and permission-bit fields but retains
device, file identity, file type, size, mtime, file attributes, and reparse tag.
When descriptor-level `O_NOFOLLOW` is unavailable, the receipt records an
explicit blocker; it never upgrades the pre-open/post-open binding to a stronger
claim. Every registered tree is scanned without following links,
deterministically sorted, and bounded by depth, total entries, regular-file
count, per-file size, and aggregate bytes. Entry and file-count limits are
enforced while iterating and before file reads. The remaining aggregate-byte
allowance is passed into each descriptor read, and only the bytes actually read
are accumulated. Symlinks and Windows reparse points are rejected in roots,
path components, tree entries, and observed Python-package origins. Control,
format, surrogate, line-separator, and non-NFC entry names are rejected.

The complete release identity, lock identity, runtime identity, and canonical
manifest files are then recomputed a second time. Any pre/post difference fails
with `PRE_POST_IDENTITY_DRIFT`. The supplied validator profile is replayed from
its factory seal before and after capture. The issued receipt stores the locator
and profile and repeats the full computation whenever its bytes or bindings are
accessed. The locator and receipt consistency digests detect accidental slot
replacement, but they are deliberately not described as authentication against
a same-privilege process; that limitation remains an explicit blocker.

Queued directories retain a path identity and are revalidated with
`follow_symlinks=false` metadata immediately before and after each scan. This detects replacement
between parent enumeration and child traversal; same-privilege replace-and-
restore during the bounded scan remains outside the guarantee stated below.

The running Python process image is located by the operating system rather than
trusted from mutable `sys.executable`: `GetModuleFileNameW(NULL, ...)` is used on
Windows and `/proc/self/exe` on Linux. The `sys.executable` path is retained only
as a Boolean consistency diagnostic. Python version and ABI are then observed
from the current process; the ABI is derived as `cp<major><minor>`. Production
equality would require both the OS-reported process-image path and exact bytes to
equal the fixed layout member. The collector never imports `cryptography` or
executes a candidate package. It only observes an exact module object if the
package or Rust extension was already present in `sys.modules`; otherwise the
origin is unresolved and a fixed blocker is retained. An observed object must
be the exact `ModuleType` registered under the expected name, have a matching
module specification and absolute file origin, avoid links/reparse points, and
match, respectively, exact `__init__.py` and the single selected
`_rust*.so`/`.pyd` manifest record. Matching an arbitrary file in the same
package tree is insufficient, as is version-only equality. This remains
file-origin evidence, not attestation of already loaded machine-code or
Python-code memory.

The machine profile hashes the hostname and processor text instead of recording
raw identifiers. Operating system, release, architecture, and the resulting
profile digest remain machine-bound. The receipt always states that machine
equivalence and cross-machine pooling are not established. Results from CPU1,
CPU2, GPU1, GPU2, or a supercomputer node therefore remain separate until a
future comparison contract establishes the required equality axes.

## Profile comparison

The receipt compares all nine variable identity fields in the existing
validator profile:

- provisional validator-source file SHA-256;
- complete release-manifest file SHA-256;
- frozen portable-lock file SHA-256;
- complete runtime-manifest file SHA-256;
- OpenSSL executable and configuration-entry SHA-256 values; and
- OpenSSL, `cryptography`, and Python version declarations.

No profile value is treated as an expected value for file collection. A
mismatch is retained as a deterministic `PROFILE_<FIELD>_MISMATCH` failure
code. Because v0.1 deliberately performs no OpenSSL subprocess probe, the
observed OpenSSL executable version is `null`, its profile comparison cannot
pass, and the receipt remains non-authorizing even when every static digest
matches.

## Residual blockers

The static layout is not a dynamic dependency or execution proof. The following
fixed blockers remain, in addition to the DRAFT/HOLD lock and missing complete
validator:

- Python ELF/loader closure is not verified;
- the `cryptography` installation `RECORD` is hashed but not replayed;
- the collector does not load `cryptography`; absent `sys.modules` registration
  remains unresolved, while registration does not establish execution or attest
  loaded module memory;
- the collector and its project import graph necessarily execute before this
  Python-level capture, and executing release-code memory is not attested;
- OpenSSL dynamic-library closure is not verified;
- OpenSSL configuration include semantics are not replayed;
- provider activation is not verified;
- nested mount/bind-mount boundaries are not verified;
- hard-link aliases to content outside the runtime tree are not excluded;
- a fixed read-only OpenSSL version/provider probe is not executed;
- the two public diagnostic captures are adjacent and do not yet bracket a CMS
  validation operation;
- a same-privilege modify-and-restore adversary is not excluded;
- CMS signature authenticity is not verified; and
- X.509 path, CRL/revocation, and generation-time validity are not verified.

Pre/post equality means only that this bounded collector observed no change. A
read-only mount, immutable image, trusted launcher, and admitted scheduler/runtime
attestation are required before a stronger execution identity claim can be
considered.

## Local structural test record

The primary test file is
`tests/evaluation/test_fh1_external_anchor_rfc3161_runtime_identity_v01.py`.
On 2026-09-07, the focused local Windows diagnostic run completed with
`47 passed, 2 skipped`. One skip was the operating-system-permission-controlled
symlink creation case; the other was the Linux-only rule that a literal
backslash remains part of a POSIX filename. The tests cover fixed members,
complete canonical manifest replay, factory-only/profile inputs, profile
mismatch retention, sealed receipt tampering, absolute and non-overlapping
roots, frozen-lock mutation, pre/post drift, same-handle byte drift, streamed
entry and pre-read file/aggregate limits, stale and final path metadata,
path/descriptor exception normalization, OS process-image identity under a
mutated `sys.executable`, queued-directory replacement, exact
observed-component roles, passive no-import/no-module-`__getattr__` observation,
wrong-type module rejection, exact `ModuleType` metadata without
execution/memory overclaim, unsafe origin and Unicode entry names,
root-resolution and Python/machine-profile exception normalization, absence of
an SSL import and validation/report issuer, exact string path types, and raw
hostname exclusion. The same candidate completed all `49` focused tests on
GPU2 Linux. These are separate machine-bound software-structure results, not a
road-traffic experiment or an external RFC 3161 validation result.
