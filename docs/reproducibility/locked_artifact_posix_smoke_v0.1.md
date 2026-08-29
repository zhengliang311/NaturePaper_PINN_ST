# Locked-artifact Linux POSIX synthetic smoke v0.1

This is an internal, non-submission reproducibility record for the urban road
traffic simulation and PINN study. It is not manuscript or Supplementary
Information text and does not authorize a scientific run.

## Purpose

`scripts/remote/smoke_locked_artifact_posix_v01.py` closes the local Windows
coverage gap before a real bundle is staged. It runs under system CPython 3.6
or newer on Linux and uses only the standard library. The smoke executes exact
hash-pinned project bootstrap sources against one small in-memory synthetic
payload; it does not access a publisher or use any of the 39 runtime artifacts.

The retained checks establish that:

- the Phase A0 stable reader rejects a final symbolic link, a symbolic-link
  parent, a FIFO, a directory, a hard-link alias and a mode mismatch before
  the first content read;
- the production stager manifest reader and bundle verifier entry reader reject
  a FIFO before the first content read;
- the production stager publishes a synthetic artifact as `0400`, its two
  control files as `0600` and its directory as `0700`;
- the bundle verifier independently recalculates the synthetic tree and
  deterministic receipt, confirms the observed adjacent stager source hash,
  and rejects writable artifact bytes, public manifest and receipt control
  files separately, public bundle directories and a symbolic-link bundle
  path for their expected reason; and
- every output retains false admission, execution-provenance, publisher-
  authentication and configuration-independence claims.

Before the verifier compiles or executes the adjacent stager source, it checks
those bytes against an expected SHA-256 embedded in the hash-pinned verifier.
The in-memory response replaces the stager's network-open function in the same
module namespace used by `stage_bundle`; a platform-independent regression
test checks that identity before any Linux run. That is a test injection, not
an independent attestation that the operating system made no network call. The
verifier dynamically loads the hash-matched adjacent stager source;
its replay is not an independent implementation or proof of stager identity.
The smoke reuses only the Phase A0 safe-reader primitive and does not inspect a
tar or wheel archive.

## Interface and retention

The parent of the selected path must already be a physical, private directory
owned by the current Linux user. The work root must not exist. The smoke
creates it as `0700`, never overwrites an earlier attempt, retains all fixtures
and writes `posix_smoke_receipt.canonical.json` as `0600`.

```text
python3 scripts/remote/smoke_locked_artifact_posix_v01.py \
  --work-root <new-absolute-work-root>
```

Success returns canonical JSON and exit status zero. A bounded, sanitized
failure receipt goes to stderr with exit status two. A successful smoke does
not authorize archive extraction, installation, artifact execution, SUMO,
TraCI, CUDA, PINN training, scientific inference or cross-machine pooling.
