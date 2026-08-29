# Locked-artifact POSIX smoke audit: GPU1 (2026-08-28)

This is an internal, non-submission reproducibility record. `GPU1`, `GPU2`,
`CPU1` and `CPU2` are abstract compute roles; this record contains no endpoint,
account, credential or private filesystem path. It is not manuscript or
Supplementary Information text.

## Frozen authority

- Git commit: `e0842c8cf03136dacf3ed6feb7db504308218172`
- committed checksum manifest SHA-256:
  `becc958f8d207ae78bc038f6d495beab450fe652f50a7239f65bc9334c418861`
- committed checksum replay: 351 files passed under `tracked_policy=head`
- POSIX smoke source SHA-256:
  `76cc12ff7bd645e0199a9c64b5c00abd310038c266a5dd5e4d580707890ecb46`
  (21,799 bytes)
- production stager source SHA-256:
  `639eba0bea5b6771b014e278a6b0c18935f5ba612f51e204f3fe61309dc34e8d`
  (24,078 bytes)
- production bundle verifier source SHA-256:
  `296c83564fcaf82c39b8ee3b549e9dc517f25f3bd6a36efcf95df6db804ad45d`
  (13,323 bytes)
- Phase A0 inspector source SHA-256:
  `aed3e1efc2644d341d3751a60194b8cde7c522a44af355c88228edf8f7ebbd05`
  (82,283 bytes)

Before Python execution, the remote copy of the checksum manifest matched the
externally retained expected SHA-256. Exactly the four declared scripts were
present under the private bootstrap source directory; each was a unique regular
file, and all four bytes matched the committed checksum manifest.

The separately materialized 39-artifact stage manifest was also validated
locally but was not uploaded or executed during this smoke milestone. Its
canonical properties are 39 artifacts, 3,209,354,100 declared bytes, 16,573
manifest bytes and SHA-256
`e8e5ae119a049d0b6e8112ba278da5472b07cc3efc76c246c3960193cb610462`.

## Retained attempts

`GPU1-POSIX-A01` stopped during the pre-execution wrapper. All five uploaded
files had already passed their byte, type, uniqueness and permission checks,
but the wrapper counted only the English suffix `: OK` while the host locale
rendered the successful `sha256sum` status in Chinese. No Python process or
artifact operation had started. The directory was retained without repair or
reuse. This is classified as a locale-sensitive audit-wrapper false negative,
not a source-byte or filesystem failure.

`GPU1-POSIX-A02` used a new private directory and fixed `LC_ALL=C` before the
same checks. No tracked project byte changed. The manifest and all four scripts
passed, after which the smoke ran under the host system CPython 3.6.9 and exited
zero. Standard error was empty, standard output was byte-identical to the
retained canonical receipt, and independent local replay of the pulled-back
evidence passed.

`GPU2-POSIX-A01` remains `NOT_RUN`: its TCP listener accepted connections, but
the SSH service repeatedly closed the session before a remote state could be
confirmed. This is an infrastructure availability observation, not a failed
POSIX smoke. It cannot be replaced by the GPU1 result.

Read-only probes classified CPU1 and CPU2 as Windows hosts rather than Linux
POSIX roles. CPU1 exposed no command-line Python; CPU2 exposed CPython 3.12.7.
They are therefore excluded from this Linux bootstrap milestone and cannot
substitute for GPU2.

## GPU1 successful evidence

| Evidence object | Bytes | SHA-256 |
|---|---:|---|
| checksum-manifest authentication output | 21 | `1dc631270602c841872bc9e5f130d168333049f252bcd87479dd8562f61ca558` |
| four-file checksum replay output | 226 | `fd287c76ddef1bdaaee443fadd85caf7fbbd7d9656d158b2367918f04f151657` |
| smoke standard output | 2,226 | `00ebf0e06d5a243e5e6bb72d9962ad56c0a7ce86991bce52bb92eed9660eeaee` |
| smoke standard error | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| smoke exit-code record (`0` plus LF) | 2 | `9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa` |
| smoke evidence checksum file | 359 | `d9b0e7759b89995b3cc906c9b6a7a8deae49ebf2e4b0608623270897a160efab` |
| retained canonical smoke receipt | 2,226 | `00ebf0e06d5a243e5e6bb72d9962ad56c0a7ce86991bce52bb92eed9660eeaee` |

The canonical receipt records eight successful filesystem checks: the Phase A0
reader rejected directory, FIFO, final symbolic-link, hard-link, mode-mismatch
and symbolic-link-parent fixtures before content read, and the production
stager/verifier readers each rejected a FIFO before content read. The synthetic
bundle verifier rejected the expected artifact, manifest, receipt, directory
and symbolic-link mode/path negatives for their bound reason, then reproduced
the unchanged positive verification report. Remote shell replay additionally
observed `0700` work and bundle directories, `0600` control/receipt files and a
`0400` synthetic artifact.

## Claim boundary and next action

This milestone used one in-memory synthetic byte string. It made no publisher
request, downloaded no runtime artifact, unpacked no archive, imported or
executed no artifact, started no SUMO/TraCI process, initialized no CUDA context
and ran no PINN operation. The receipt correctly keeps
`formal_runtime_admission`, `research_execution_authorized`,
`configuration_independence_proven` and independent network-absence attestation
false.

GPU1 success is not evidence of GPU2 success and is not evidence that the two
machines are numerically equivalent. Real 39-artifact staging remains withheld
until GPU2 completes the same committed-byte POSIX smoke or a new versioned
execution decision explicitly changes that ordering. Subsequent extraction,
installation, traffic simulation, PINN computation and scientific inference
remain unauthorized by this record.
