# glibc host-diagnostic pre-staging correction record (2026-08-29)

> Internal reproducibility/audit record only. This file is not a manuscript or
> supplementary-material artifact.

## Scope

This record corrects a historical diagnostic transcription before staging the
portable v0.2 candidate. Host labels are intentionally abstract. The
cross-check was read-only and did not start SUMO, open a TraCI connection,
compile or execute a traffic scenario, import the candidate scientific runtime,
initialize CUDA, or run PINN training or inference.

## Three-source observations

| Abstract role | Runtime query | Loader/package identity | Resolved libc identity |
|---|---|---|---|
| GPU1 | `getconf`: glibc 2.27 | `ldd`: Ubuntu GLIBC 2.27-3ubuntu1.6 | `libc-2.27.so`; SHA-256 `acf8ac6d219b657af09328abde95a6a52a3ce7019c6717cade77db5634498866` |
| GPU2 | `getconf`: glibc 2.39 | `ldd`: Ubuntu GLIBC 2.39-0ubuntu8.8 | resolved libc; SHA-256 `8db37cf3f2169f59a0f07ef1fea308c35656668c64c8ff294e1860f4121eb161` |

The command categories were limited to a runtime-version query, loader-tool
version/package identity, resolved-library path identification, and SHA-256 of
the resolved libc bytes. No mutating command or scientific workload was part of
the cross-check.

## Correction and preservation rule

The earlier GPU1 value 2.25 was a transcription/diagnostic-reading error. The
three distinct command categories agree on 2.27, so the portable v0.2
candidate and current diagnostic documentation use 2.27. The immutable v0.1
lock and its historical test assertions remain byte-for-byte unchanged. Their
literal 2.25 field is retained solely to preserve the audit history and must not
be interpreted as the current GPU1 host value.

The corrected portable v0.2 contract is 43,465 bytes with raw SHA-256
`d45fc02329c8f05b6174a79372ed2aa8885eeca7b77bf0393949d796405fa238`.
The successor binding in the 2,285-byte supersession record produces record
SHA-256 `890638ec5a07b484522d50ba38ee35899b5d15da6dce1636b7cd32ded5b26132`.

## Evidence boundary

These observations were obtained through a read-only cross-check, but this record
does not contain a signed raw transcript, trusted process attestation, external
timestamp authority, or independently authenticated host identity. It is not a
formal runtime-attestation receipt, does not establish cross-host equivalence,
and grants neither runtime admission nor scientific-execution authority.
