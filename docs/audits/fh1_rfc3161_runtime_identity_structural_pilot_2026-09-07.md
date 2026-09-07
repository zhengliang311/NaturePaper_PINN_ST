# F-H1 RFC 3161 runtime-identity structural pilot — 2026-09-07

## Decision

The bounded runtime-identity receipt is structurally admissible for continued
implementation as a non-authorizing diagnostic. It measures a fixed release and
runtime layout, compares every declared validator-profile field, and preserves
machine provenance. It cannot validate a timestamp token, issue `VALID`, produce
an anchor report, authorize a road-traffic simulation or PINN experiment, or
support a scientific inclusion decision.

The current portable-runtime lock remains the immutable
`DRAFT_BYTES_FROZEN_NOT_STAGED`/`HOLD` artifact. Consequently every receipt has
`production_qualified=false`, `authorization_issued=false`,
`cryptographic_validation_performed=false`, and
`research_execution_allowed=false`, irrespective of matching static bytes.

## Implemented controls

- The release layout has six module-owned members and the runtime layout fixes
  Python, `cryptography`, OpenSSL, configuration, shared-library, and provider
  paths. Callers cannot supply member lists, expected digests, subprocess
  arguments, or environments.
- The exact portable-lock byte count and SHA-256 are pinned, and an in-place
  status or admission change is rejected.
- Complete canonical release- and runtime-manifest files must equal fresh
  recomputation byte for byte and end in one LF. Profile comparisons use their
  complete-file SHA-256 values rather than internal component digests.
- Every file undergoes bounded no-follow path inspection, path-to-opened-handle
  identity comparison, two exact reads from the same descriptor, and pre/mid/post
  metadata comparison. A platform without descriptor-level `O_NOFOLLOW` retains
  an explicit blocker.
- Runtime-tree enumeration applies entry, file, depth, per-file, and aggregate
  byte limits before excess work. Aggregate accounting uses opened-file bytes,
  not stale directory metadata.
- Queued directories retain their identity and are checked immediately before
  and after scanning. Symlinks, reparse points, non-regular members, unsafe
  Unicode names, path drift, descriptor drift, and directory replacement fail
  closed.
- The running Python executable comes from `GetModuleFileNameW(NULL, ...)` on
  Windows or `/proc/self/exe` on Linux; mutable `sys.executable` is only a
  consistency diagnostic.
- The collector does not import or execute `cryptography`. It observes only
  already registered `sys.modules` object metadata. Exact object type, module
  name, `ModuleSpec`, absolute origin, and exact package/Rust relative roles are
  checked, while both execution establishment and loaded-memory attestation
  remain explicitly false.
- POSIX path decomposition preserves a literal backslash as part of a component;
  only Windows treats both slash forms as separators.
- Machine identifiers are hashed, machine equivalence is not established, and
  cross-machine result pooling is always false.
- The release/runtime capture and validator-profile seal are replayed twice. The
  issued receipt recomputes its complete payload whenever its bytes or bindings
  are accessed.

## Independent review findings closed before this record

No P0 path to `VALID`, report issuance, or execution authorization was found.
The following P1 classes were reproduced and corrected:

1. tree entries were initially materialized before the entry cap, file-count
   rejection occurred after one excess read, and aggregate bytes could be
   understated from stale directory metadata;
2. mutable `sys.executable` could be mislabeled as the running process image;
3. a package file could satisfy the Rust-origin check because only membership in
   the same tree was required;
4. selected file-stat, path-resolution, and machine-query exceptions escaped the
   domain-error surface;
5. a directory queued during parent enumeration was not revalidated before child
   scanning;
6. active importing would have executed candidate package code before static
   identity comparison;
7. exact `ModuleType` and `ModuleSpec` metadata could be fabricated without code
   execution, so “active” or “preloaded” terminology overstated the observation;
   and
8. Windows does not expose `os.O_NOFOLLOW`, while an earlier description implied
   unconditional descriptor-level no-follow behavior; and
9. POSIX path decomposition incorrectly treated a literal backslash as a
   separator and could therefore inspect a different intermediate path.

The final implementation streams enumeration to its caps, binds fresh path
metadata to the descriptor, uses an operating-system process-image query, binds
package and Rust origins to exact roles, revalidates directories, normalizes the
reviewed exception paths, never imports the candidate package, uses only
`sys.modules`-metadata terminology, fixes execution/memory claims to false, and
records the missing descriptor flag as a blocker. Platform-specific path
decomposition now treats a backslash as a separator only on Windows.

## Local Windows verification

Exact environment:

- Windows 11 build family `10.0.26200`, AMD64;
- Python `3.13.12` (Anaconda build), pytest `9.1.1`, NumPy `2.5.2`, and
  `cryptography` `46.0.7`; and
- hostname SHA-256
  `f6208483b393f2445b20259db5eb867f3b1e28c8e4b0e85df1e3402f34cff5a4`
  over the UTF-8 hostname without a terminal LF.

The focused test file completed in 6.53 seconds with:

```text
47 passed, 2 skipped
```

The skips are the operating-system-permission-controlled symlink-creation case
and the Linux-only literal-backslash path-component case. One intermediate
invocation did not enter its fixtures because Windows denied creation of the
selected `C:\tmp` base directory; it is not counted. The final run used a unique,
gitignored project-local base directory.

The final six-file RFC 3161 plan/request/evidence/response/response-red-team/
runtime-identity selection completed in 14.25 seconds with:

```text
207 passed, 2 skipped
```

Ruff formatting/lint and `git diff --check` pass for the final candidate.

## GPU2 Linux verification

The exact three candidate files were copied into the unique isolated checkout
`/home/erzhu419/fh1_runtime_identity_20260902_r1_stage/repo`, based on committed
revision `595ddef`. The first invocation stopped during collection because that
Python search path lacked NumPy; no test ran. A second invocation reused existing
server packages without installing or modifying dependencies:

- Linux `6.17.0-40-generic`, x86_64;
- `/usr/bin/python3` `3.12.3`, pytest `9.0.3`, NumPy `2.4.3`, and
  `cryptography` `41.0.7`; and
- hostname-output SHA-256
  `ea0f8d420eb582b5a43a515a567416ea7e602ae81da1c68c99227c2710b0b82f`
  including the terminal LF emitted by `hostname`.

The focused Linux run completed in 8.55 seconds with:

```text
49 passed
```

This includes the symlink rejection that Windows could not create. Candidate
file identity was equal across machines:

| Candidate | SHA-256 |
|---|---|
| runtime-identity implementation | `1dab51694286e39715f1412df9922df7e5fbb85309bb7ea252cb51f60a8f42fd` |
| primary test | `9761639dc925f7c9d44209155e6bf596c43d3005a676273673a32eb446ec5358` |
| reproducibility note | `9d9e401556bca34cb0f0b0ff5796f1edbf10cb55de231354065f665c49f29804` |

These are two separate, machine-bound software results. Their pass counts are
not pooled, and neither is a road-traffic-network experiment or an external
RFC 3161 validation result.

## Residual blockers

The receipt itself retains deterministic failure codes for the DRAFT/HOLD lock,
missing complete validator, absent OpenSSL probe, Python loader closure,
unreplayed `cryptography` RECORD, unverified OpenSSL dynamic closure/configuration
semantics/provider activation, registered-module memory, nested mounts, hard-link
aliases, executing release-code memory, the collector import graph preceding
capture, non-bracketed validation, same-privilege modify-and-restore, CMS
authenticity, and X.509 path/revocation/time semantics. Windows additionally
retains the missing descriptor-level no-follow code.

A later CMS cross-check must use a new versioned profile if its fixed backend
semantics differ from the current `OPENSSL-TS-VERIFY` declaration. It must derive
verification material from a sealed response rather than accept caller-selected
CMS/signature bytes, bracket the operation with runtime captures, remain offline,
and still issue only a non-authorizing artifact until the complete validation and
report path is independently qualified.
