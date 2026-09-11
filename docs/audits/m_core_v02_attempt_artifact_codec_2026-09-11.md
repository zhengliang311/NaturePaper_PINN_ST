# M-Core v0.2 lossless attempt-artifact codec audit

## Scope and non-submission boundary

This is an internal reproducibility and scientific-software assurance record
for the synthetic urban road traffic network study. In this document,
"network" means a road transportation network only. Internal version, hold,
workflow, review and digest language in this record must not be copied into a
manuscript or Supplementary Information.

Status: `LOSSLESS_ATTEMPT_ARTIFACT_CODEC_SOFTWARE_FIXTURE_FORMAL_EXECUTION_HELD`.

This milestone serializes and reconstructs already completed M-Core v0.2
`SUCCESS` and `FAILED` software-fixture attempt records. It does not launch a
worker, contact a server, execute a road-traffic model, authenticate a host,
publish a receiver-completion marker or authorize formal research execution.
It establishes no empirical effect, causal mechanism, resilience benefit,
field-control effectiveness or Nature-family submission readiness.

## Exact artifact set and worker manifest

Each artifact has a closed file set. A successful attempt contains
`attempt.meta.json`, `attempt.arrays.f64le`, `stdout.bin`, `stderr.bin` and
`worker.manifest.json`. A failed attempt additionally requires
`failure.traceback.utf8`. Unknown, duplicate, path-shaped, missing and
status-inapplicable members fail closed.

The worker manifest binds the codec configuration, pre-result attempt identity,
semantic identity, attempt-record artifact digest, status, completed-stage
prefix and the byte length and SHA-256 digest of every payload. It deliberately
contains no host, runtime or receiver completion receipt. The manifest is a
worker-side integrity envelope, not evidence that a receiver durably completed
the attempt.

## Closed typed graph and binary64 payload

Attempt records are encoded as a closed, explicitly tagged object graph. Only
the dataclasses and string-valued enumerations listed in the contract are
accepted. Mappings, lists and tuples preserve their order, repeated object
references preserve aliasing, cyclic graphs are rejected, and every node and
array descriptor must be reachable exactly as declared. Pickle, dynamic import,
embedded object arrays and unlisted Python types are forbidden.

Python binary64 scalars use canonical hexadecimal strings. Numerical arrays use
one gapless, nonoverlapping C-order little-endian binary64 blob. Descriptors
bind rank, shape, element count, offset, byte length and the complete blob
digest. Offset/product overflow, gaps, overlap, truncation, undeclared tail
bytes, non-finite values and negative zero fail closed. No JSON floating token,
non-finite token, null, duplicate key, byte-order mark, unknown key or
noncanonical byte representation is accepted.

All six wire-level integer locations use exact built-in integers: descriptor
rank, each shape dimension, element count, byte offset and byte length, plus
each worker-manifest file length. This closes Python's boolean--integer equality
edge case: re-signed `false`/`true` substitutions for zero/one counts and
lengths are rejected. Configuration limits and the required terminal-LF count
also require exact built-in integers. Input arrays must have exact `<f8` dtype;
big-endian arrays are rejected rather than silently converted. A formally
qualified future host must consequently be little-endian unless a separately
validated cross-endian codec is introduced.

The decoder reconstructs the canonical bound execution, the complete typed
attempt record and its retry-parent record chain, then calls the existing
public upstream validators. A self-consistently re-signed but semantically
altered graph therefore must satisfy both the codec and the original execution
and attempt contracts; a file-level digest alone is not treated as sufficient.

## Success, failure and stream semantics

`SUCCESS` requires the complete stage sequence, a present scientific-result
payload digest, no traceback file and the explicit traceback state
`NOT_APPLICABLE: ATTEMPT_STATUS_SUCCESS`. `FAILED` requires the exact completed
stage prefix, no scientific-result payload, a nonempty strict-UTF-8 NFC
traceback file and byte agreement with the traceback digest already bound by
the failure record. This preserves the distinction between an absent result
and a model failure.

Standard output and error are retained as arbitrary bytes rather than decoded
text. Their file digests and size limits are verified, so invalid UTF-8 logs
remain reproducible without relaxing traceback semantics.

## Local persistence boundary

The optional writer is an explicitly non-authoritative software fixture. It
uses exclusive directory and file creation, never overwrites an existing
target, retains a partial directory after failure for forensic inspection and
emits no completion marker. The local reader rejects known symbolic-link or
reparse components and requires regular single-link members.

This path is not a formal durable receiver. It does not prove race-free
directory-relative lookup, bounded streaming under hostile files, filesystem
and parent-directory durability, Linux crash recovery or Windows reparse-point
safety. The Windows symlink-parent test was skipped because the current process
lacked directory-symlink creation privilege. The contract consequently labels
the local persistence boundary `SOFTWARE_FIXTURE_NONAUTHORITATIVE` and keeps the
Windows authoritative backend false.

## Byte identities and author-side verification

The frozen author-side file identities are:

- artifact configuration:
  `0bc345f3ab250552ed8a1c6f6ca327cea0a50e28898461d4579178b23bb28419`;
- codec module:
  `eac9f8ae36dc2f93055a83df280e563715f35d59f9eb502edf99d118ab8c4f30`;
  and
- codec tests:
  `5142d4b02a353fe5dd30b43131379a51b1afcfced73325917515168d01c959fb`.

The complete author-side functional suite passes 35 tests with warnings treated
as errors; one platform-capability test is skipped for the Windows privilege
reason above. On the final formatted bytes, 12 focused exact-type/endian tests
pass and 24 unrelated tests are deselected. The related bound-execution and
attempt-record upstream suites pass 72 tests. Ruff lint and format checks,
Python bytecode compilation, AST equivalence across the mechanical formatting
change and Git whitespace checks pass.

An independent read-only review of these exact final bytes reran the complete
suite: 35 tests passed and the same one Windows directory-symlink capability
test was skipped in 122.27 seconds. The reviewer independently rejected all 33
exact-integer/boolean-substitution and byte-order mutations, reconstructed an
allowed 24-byte `<f8` payload without changing its bits, and confirmed readonly
array reconstruction and object-alias preservation. Ruff lint and format
checks, bytecode compilation and Git whitespace checks also passed. The review
reported no unresolved P0, P1 or P2 defect. Big-endian hosts remain an explicit
deployment-qualification boundary, not a silent conversion path or an
authorization to execute.

## Remaining blockers before formal server use

Formal research execution remains held. At minimum, the project still needs:

1. a trusted failure-authentication and outer lifecycle boundary;
2. an authenticated immutable source archive and dependency closure;
3. a Linux completion-last, crash-preserving, no-overwrite receiver with
   directory-relative race resistance and durable parent synchronization;
4. authenticated host/runtime and admission/completion receipts; and
5. result-neutral cross-runtime calibration with frozen numerical-equivalence
   bounds.

Only a successor receiver may turn a validated worker artifact into durable
completion evidence. A worker manifest, local fixture directory or successful
round trip alone is never a completed research attempt or scientific result.
