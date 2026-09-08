# F-H1 RFC 3161 non-authorizing runtime observation bracket v0.2

> Internal reproducibility record only; not submission material. Version,
> contract, state, replay and audit terminology in this document must not enter
> a Nature-family manuscript or Supplementary Information.

## Decision and scope

The implementation is
`src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_runtime_identity_v02.py`.
It records a bounded, enumerated local observation before and after one fixed
diagnostic SHA-256 operation. It is permanently non-authorizing. In particular,
it is not a complete execution-identity mechanism, an attestation, a timestamp
authority, an RFC 3161 validator, a PKI result, or evidence for a road-traffic
simulation, PINN result, or scientific claim.

The public executor accepts no arguments. A caller cannot use its API to choose
a source root, runtime root, member list, expected digest, operation, callback,
command line, environment, validation instant, profile, receipt or output path.
The only registered operation and the only listed source members are declared
in the module. The byte loader and the two accessors are replay-only APIs; they
do not recapture the machine or execute the registered operation.

Every artifact, including a structurally successful one, keeps validation,
report issuance, authorization, research execution, scientific use and
cross-machine pooling false. It also keeps complete source closure, complete
Python import closure, complete native-library closure, loaded-memory
attestation, process-image correspondence and combined executing identity
false. Therefore, this version does not satisfy the future positive runtime
precondition described by the configured-provider profile.

## Fixed observation and operation

The module-owned source registry contains exactly these seven relative files:

1. the v0.2 runtime-observation module itself;
2. the v0.2 dual-role plan;
3. the v0.1 R45 provider-material observer;
4. the v0.3 configured-provider profile;
5. the v0.4 configured-provider profile;
6. the v0.1 bounded RFC 3161 DER reader; and
7. the v0.3 R45 response-semantic observer.

This registry is an enumerated subset, not a declaration of source
completeness. No fixed golden digest is embedded for any member. A locally
modified but stable set can therefore produce a successful observation; its
measured digests are diagnostics, not admission criteria.

Each capture also records:

- the regular file reached after resolving the path reported by
  `sys.executable`, including its SHA-256 and byte count;
- hashed reported and resolved executable paths, their equality diagnostic and
  the resolved basename;
- selected values from `sys.implementation`, `sys.version_info`,
  `sys.hexversion`, `sys.byteorder` and `sys.maxsize`; and
- selected `platform` and operating-system strings.

Hashing the file reached through `sys.executable` does not identify the actual
process image. `sys.executable` is mutable process state, and this version does
not query an operating-system process-image handle. The corresponding
process-image-match field is unconditionally false.

The registered operation computes SHA-256 over a fixed domain separator and the
PRE observation-identity digest. It consumes no caller payload and performs no
RFC 3161, CMS, X.509, CRL, network, model-training or simulation operation. Its
purpose is only to exercise a fixed PRE/operation/POST control shape.

## File-read boundary

For each listed file and the resolved executable, the collector:

1. obtains no-follow metadata for the final path entry;
2. rejects a final symbolic link, Windows reparse point, non-regular file or
   file above its byte cap;
3. opens the file read-only, adding `O_NOFOLLOW` only when the platform exposes
   it;
4. requires path and descriptor signatures to agree before reading;
5. hashes a bounded stream from that descriptor; and
6. requires the descriptor and final path signature to remain unchanged after
   the read.

The compared signature includes device, inode/file identifier, file type,
size, modification time and available Windows file attributes/reparse tag. It
does not establish an immutable mount, parent-directory identity, access-control
state, ownership, hard-link uniqueness or absence of a same-privilege
modify-and-restore adversary. Parent path components are not opened and pinned
with directory descriptors. The seven files are read sequentially, so their
records are not an atomic filesystem snapshot and transient changes between
reads or between the endpoint captures can be missed. The checks detect a
useful class of ordinary replacement and drift, not adversarial TOCTOU safety.

## PRE, operation and POST semantics

The executor first attempts PRE. If PRE fails with an ordinary Python
`Exception`, the operation is marked `NOT_RUN`; POST is still attempted. If PRE
succeeds, the fixed registered operation is invoked once. An ordinary operation
exception is retained as a failed operation, and POST is still attempted. An
ordinary POST exception is retained as a failed POST phase.

A successful artifact requires successful PRE, operation and POST phases and
equality of the PRE and POST observation-identity digests. That identity digest
covers the listed source records, reported-executable observation, Python
runtime diagnostics and platform diagnostics. Capture and operation wall-clock
strings are deliberately excluded from endpoint equality, although they remain
inside the final artifact body.

Endpoint equality means only that the two sequential bounded observations have
the same digest. It does not prove that the observations were atomic, that no
state changed between them, or that the bytes on disk correspond to code or
native libraries already loaded in memory. It also does not prove that the
registered operation ran in the measured executable file or from the measured
source files.

The local UTC strings come from `datetime.now(UTC)`. They are not trusted time,
are not compared with an external authority, and are not used to establish
chronological ordering or elapsed duration. Clock adjustment can make them
repeat or move backwards without changing the endpoint identity result.

## Failure-artifact limit

Ordinary capture and operation exceptions are converted to bounded phase-coded
states, and ordinary PRE/operation/POST failure paths return a canonical
fail-closed in-memory attempt artifact when final serialization and return also
succeed. The function does not durably persist that artifact.

No artifact is guaranteed after process kill, power loss, interpreter crash,
resource exhaustion, a `BaseException` outside the caught `Exception` class, a
failure while constructing or serializing the final artifact, or caller failure
to save returned bytes. Python `finally` provides a POST attempt on ordinary
control-flow exits; it is not a crash-consistent transaction journal. The
artifact therefore keeps `process_termination_artifact_guaranteed=false`.

## Canonical replay and self-hash

The artifact is one bounded, LF-terminated canonical JSON object. Replay
rejects duplicate keys, non-finite values, non-canonical encodings, unknown or
missing keys, wrong exact scalar/container types, out-of-range sizes, source
registry drift, inconsistent phase combinations, an unreplayable operation
result, inconsistent endpoint equality, inconsistent failure ordering and an
incorrect body digest. Accessors replay the retained bytes and return either
the exact bytes or a recursively immutable view; they perform no filesystem,
clock or registered-operation observation.

The observation digests and final SHA-256 body seal detect accidental changes
under the replay rules. They are unkeyed and can be recomputed by anyone who can
rewrite the artifact. Loading structurally valid bytes creates a valid typed
carrier but does not authenticate who produced those bytes or where and when
they were produced. In-process provenance markers likewise do not exclude a
same-privilege process. The artifact accordingly keeps
`artifact_self_hash_authenticates_origin=false`.

## Network and concurrency boundary

The module-owned capture and registered-operation code contains no socket,
HTTP, RFC 3161 submission or CRL-acquisition operation. Its
`network_activity=false` value must be read only in that narrow module-path
sense. This version does not monitor the whole process, other threads, imported
code, operating-system services or concurrent programs, and it does not prove
that observed paths are on non-network-backed storage. It therefore cannot
establish absence of all transport I/O or process-wide network quiescence.

Likewise, the zero-argument executor removes direct caller injection through
its public call signature, but it does not protect module globals, imported
functions, `sys` state, filesystem state or interpreter memory from mutation by
code with the same process privilege.

## Cross-machine interpretation

The observed executable bytes, Python values and platform strings can differ
across CPU1, CPU2, GPU1, GPU2 and supercomputer nodes. Independent successful
artifacts mean only that the fixed diagnostic completed between equal bounded
endpoint observations on each machine. Equality of selected fields would still
not establish equivalent numerical behavior, equivalent dependency closures,
equivalent process images or a basis for pooling scientific results. Machine
equivalence and cross-machine pooling remain unconditionally false and require
a separate, prospectively specified comparison and sensitivity analysis.

## Residual exclusions

This version does not enumerate or attest:

- the complete Python import graph, bytecode, dynamically generated code,
  `sys.path`, environment variables, command-line arguments or working
  directory;
- Python extension dependencies, OpenSSL/providers, shared-library loader
  state, GPU drivers, firmware, microcode, containers, mounts or scheduler
  allocation;
- the actual operating-system process image or already loaded Python/native
  memory;
- file owners, permissions, ACLs, parent directories, hard-link aliases or
  durable read-only media;
- process-wide or host-wide concurrent filesystem and network activity;
- an authoritative validation instant or current CRL freshness;
- RFC 3161 request/response correspondence, CMS signature validity, certificate
  path validity or revocation state; or
- road-traffic inputs, urban signal-control simulation execution, PINN
  training, numerical determinism, endpoint outcomes or scientific validity.

These exclusions are permanent semantics of v0.2. A future positive execution
identity contract must be separately versioned and must not reinterpret a v0.2
successful observation as authorization.

## Verification record status

Focused ordinary and adversarial tests, exact source hashes, platform/runtime
details and any cross-machine replays belong in a dated audit after the
candidate bytes are frozen. They must report machine results separately and
must not convert structural success into machine equivalence, project
eligibility or scientific evidence.
