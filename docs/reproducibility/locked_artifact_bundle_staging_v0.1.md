# Locked artifact bundle staging v0.1

This is a non-submission reproducibility record for the urban road traffic
simulation and physics-informed neural-network project. It contains no remote
endpoint, account, credential, private path, or host identifier.

## Purpose and boundary

`scripts/remote/stage_locked_artifact_bundle_v01.py` bootstraps an exact
runtime-artifact bundle before the locked CPython interpreter exists. It uses
only the Python standard library and parses under CPython 3.6 and 3.12. The
bootstrap may download bytes, but it cannot authorize or perform any of the
following operations:

- unpacking an archive or wheel;
- importing code from a downloaded artifact;
- opening a TraCI connection or starting a SUMO traffic process;
- calling `simulationStep`;
- initializing, training, or evaluating a PINN.

A successful bundle receipt proves only that every retained artifact matched
the externally pinned filename, byte count, and SHA-256. It is not publisher
authentication, a reproducible-build result, an installed-tree receipt, a
runtime admission decision, or scientific evidence.

## Input contract

The input is canonical JSON with one terminal LF. The caller must independently
supply its SHA-256. The manifest freezes a sorted, unique artifact list and an
exact no-execution policy. Each artifact record contains:

- a safe logical identifier and one-component filename;
- positive byte count and lowercase SHA-256;
- source class and exact HTTPS URL.

The source URL may use only a fixed public-host allowlist, cannot embed a user,
password, port, or query string, and may carry only a matching SHA-256
fragment. Every redirect hop must remain on the allowlist. Environment proxy
discovery is disabled, so an undeclared proxy cannot silently become part of
the download path. Release-CDN redirects may use ephemeral query parameters,
but those values are never retained in the receipt.

## Publication semantics

The output parent must already exist, and its absolute path cannot traverse a
symbolic-link component. The bundle directory must not exist. The bootstrap
creates it with mode `0700` on Linux, fsyncs the parent directory, and writes
the exact manifest with exclusive-create semantics and mode `0600`. Manifests
are read through a bounded regular-file descriptor and limited to 4 MiB before
parsing. A manifest can declare at most 512 artifacts and 16 GiB in total;
filenames also reserve enough `NAME_MAX` space for the partial-file suffix and
cannot collide with bundle control filenames.
Each artifact is streamed to a new partial file, bounded by the locked byte
count, hashed while written, changed to mode `0400` on its held-open descriptor,
and fsynced. Only a verified partial file is published through a
same-filesystem hard link; an already existing target is never replaced. The
published inode is compared with the held download descriptor and its complete
bytes are independently rehashed both before and after removal of the partial
name. Immediately before receipt creation, the stager checks the exact
pre-receipt tree and rehashes the complete artifact set once more. Directory
state is fsynced on Linux.

Before creating an output directory, the bootstrap requires free space for the
declared bundle plus a reserve equal to the larger of one GiB or another full
bundle. This bounds autonomous retry accumulation before the filesystem is
exhausted. Per-operation timeouts are subordinate to a fixed total wall-clock
deadline, which cannot exceed 24 hours. Failed directories remain evidence and
are never resumed; an operator must inspect them before any new uniquely named
attempt.

If any request, byte count, hash, redirect, or publication check fails, no
bundle receipt is written. A partial file may remain deliberately as failure
evidence, and the failed directory is not resumed or silently repaired. A new
attempt uses a new empty directory.

After every artifact succeeds, the bootstrap writes a deterministic canonical
receipt containing the manifest hash, artifact identities, artifact-set hash,
and explicit false execution claims. The receipt records no timestamp or
ephemeral redirect token. Before compiling or executing the adjacent stager
source, the verifier requires its SHA-256 to equal the verifier's embedded
expected value. The verifier then rehashes every declared artifact, rejects
missing or extra entries, symbolic links, external hard-link aliases, writable
artifact bytes, non-private control-file or directory modes, and tree changes
observed during verification. These are moment-in-time byte observations. A
deterministic receipt can be constructed manually, so the verification report
exposes the expected and observed helper hashes and a true pre-execution match
flag while explicitly leaving receipt-origin authentication, external staging-
code provenance, publisher authentication, absence of execution and formal
runtime admission false. It reports only that helper execution was constrained
to embedded hash-matched bytes and that deterministic receipt bytes matched the
independently recomputed tree.

## Interface

```text
python scripts/remote/stage_locked_artifact_bundle_v01.py \
  --manifest <canonical-artifact-manifest.json> \
  --expected-manifest-sha256 <externally-frozen-sha256> \
  --output-dir <new-empty-bundle-directory>

python scripts/remote/verify_locked_artifact_bundle_v01.py \
  --manifest <canonical-artifact-manifest.json> \
  --expected-manifest-sha256 <externally-frozen-sha256> \
  --bundle-dir <completed-bundle-directory>
```

An absent, nonregular, changed or hash-mismatched adjacent stager is rejected
before compilation or execution. The standalone verifier reports this as a
sanitized failure with exit status two rather than emitting a traceback.

The artifact manifest must come from a separately versioned runtime lock.
Preparing or downloading the manifest is not delegated to this bootstrap.
Installation, full wheel `RECORD` replay, ELF closure, import-origin checks,
loaded-library checks, GPU binding, deterministic canaries, and scientific
workload execution require later, independently verified stages.
