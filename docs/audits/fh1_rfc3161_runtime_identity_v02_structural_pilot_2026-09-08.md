# F-H1 RFC 3161 runtime observation bracket v0.2 structural pilot — 2026-09-08

## Record boundary

This is an internal reproducibility and audit record. It is not manuscript or
Supplementary Information material and must not be used as scientific-paper
narrative.

The reviewed module records a bounded local observation around one fixed
diagnostic SHA-256 operation. It is permanently non-authorizing. A successful
artifact is not a complete runtime identity, an executing-code identity, an
attestation, an RFC 3161 or PKI validation result, a road-traffic simulation or
PINN result, or authority for any scientific claim.

## Decision

The final candidate is structurally admissible for its declared role as a
seven-file, reported-executable and local-runtime observation. Independent
review reproduced three weaknesses in earlier candidate iterations and
confirmed that all three were closed before this record. The final severity
count within the declared non-authorizing scope is:

```text
P0 = 0
P1 = 0
P2 = 0
```

This decision does not promote `runtime_identity_bracket_closed`, complete
source/runtime identity, machine equivalence, cross-machine pooling, validation,
report issuance, authorization, research execution, production qualification
or scientific-claim eligibility. Every such state remains exactly false.

## Exact candidate identity

| Candidate | Octets | SHA-256 |
| --- | ---: | --- |
| `src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_runtime_identity_v02.py` | 41,234 | `f2c02b415021aec1ecf1da8ec508ee824126430cf2af33247283ac479cda0a05` |

The digest identifies the source file reviewed here. It does not identify the
code already loaded in an interpreter, the actual process image, a complete
dependency closure or a machine-equivalent execution environment.

## Implemented observation boundary

The public executor accepts zero arguments. Callers cannot select a root,
member list, expected digest, profile, environment, command line, callback,
operation or receipt. Its module-owned registry contains exactly seven source
files: the v0.2 bracket itself, v0.2 plan, v0.1 R45 provider-material observer,
v0.3 and v0.4 configured-provider profiles, v0.1 bounded response reader and
v0.3 R45 response-semantic observer.

PRE and POST each observe, sequentially:

- SHA-256 and byte count for those seven listed files;
- the regular file reached after resolving the path reported by
  `sys.executable`, with path-hash and basename diagnostics;
- selected Python implementation and version values; and
- selected operating-system and platform strings.

The fixed intermediate operation computes SHA-256 over a module-owned domain
separator and the PRE observation-identity digest. It has no caller payload and
does not perform timestamp submission, response acquisition, CMS verification,
certificate-path evaluation, CRL evaluation, traffic simulation or model
training.

A successful state requires successful PRE, exactly one registered operation,
successful POST and equal PRE/POST observation-identity digests. PRE failure
marks the operation `NOT_RUN` and still attempts POST. An ordinary operation or
POST exception produces a replayable fail-closed in-memory attempt when final
artifact construction and return also succeed.

Four exact machine-readable scope fields prevent broader interpretation:

```text
source_observation_scope = SEVEN_LISTED_FILES_SEQUENTIAL_NOT_COMPLETE_OR_ATOMIC
network_activity_scope = NO_EXPLICIT_SOCKET_OR_HTTP_NETWORK_BACKED_STORAGE_AND_PROCESS_ACTIVITY_NOT_MONITORED
wall_clock_scope = LOCAL_DIAGNOSTIC_STRINGS_ONLY_NOT_ORDERING_OR_AUTHORITY
artifact_persistence_scope = IN_MEMORY_RETURN_ONLY_NO_DURABLE_WRITE
```

Forty-six additional state fields are fixed to false, including all validation,
authorization, completeness, execution-identity, time-authority, process-image,
machine-equivalence, pooling and scientific-use states.

## Independent findings and closure

### 1. Non-string phase status leaked a native exception

The initial replay predicate tested set membership before checking the exact
type. A bounded, self-resealed artifact with a list or mapping in a phase
`status` field therefore raised native `TypeError: unhashable type` rather than
the module's structural error.

The predicates now check exact string type before set membership. Adversarial
PRE and operation mutations reach the defined `SCHEMA` error. A systematic
probe of approximately 1,374 bounded structural type mutations found no other
native exception escaping the replay surface.

### 2. Aggregate source-read budget was initially post-read

The first collector iteration read each member under only the 16 MiB per-file
cap and checked the 64 MiB aggregate after completing that read. It could
therefore read one additional bounded member before reporting aggregate
exhaustion.

The final collector passes the smaller of the per-file cap and the remaining
aggregate allowance into every file observation. The focused test confirms that
the first member can consume the remaining budget and that the next
over-budget member is rejected before its path is opened or read.

### 3. Network-backed storage was absent from the scope statement

An earlier scope string excluded process-wide network monitoring but did not
state that ordinary file observation can traverse network-backed storage. The
final machine-readable value now says only that there is no explicit socket or
HTTP operation and explicitly leaves both network-backed storage and wider
process activity unmonitored. The corresponding reproducibility note makes the
same limitation explicit.

## Directed verification

The independent focused selection was:

```text
tests/evaluation/test_fh1_external_anchor_rfc3161_runtime_identity_v02.py
```

Its final result was:

```text
16 passed
```

The suite covers the zero-argument public surface; PRE/one-operation/POST order;
ordinary PRE, operation and POST failure artifacts; pure loader/accessors;
test-owned source, denial-state and scope oracles; non-hashable status values;
aggregate-budget pre-read rejection; file drift; canonical/duplicate/oversized
JSON; stale and recomputed seals; authority and scope widening; self-reseal
non-authentication; immutable views; and exact carrier/provenance replay.

Independent compilation and Ruff checking of the final production module also
passed. The bounded structural-mutation probe reported no additional native
exception class after the status correction.

## Same-repository regression

The valid non-sandboxed same-repository evaluation selection
`rfc3161 or r45` completed in 127.61 seconds with:

```text
825 passed, 12 skipped, 1,473 deselected
```

Under the same repository state, the two non-project probe-script modules
separately completed with 69 passed and 21 skipped. The combined recorded
regression is therefore:

```text
894 passed, 33 skipped, 0 failed
```

The probe-script results exercise adjacent retained non-project capability
behavior and its harness. They are not direct test coverage of the runtime v0.2
module and must not be counted as 69 additional runtime-bracket tests. The
direct focused runtime evidence remains the 16-test selection recorded above.

## Explicit residual limitations

The seven source files are a fixed enumerated subset, not a complete validator
or dependency closure. They are read sequentially rather than atomically, no
golden content digests are admission criteria, and a stable locally modified
set can produce a successful observation. Final-path metadata and descriptor
checks detect ordinary replacement and drift but do not pin every parent path,
prove a read-only mount, exclude hard-link aliases, or defeat a same-privilege
modify-and-restore actor.

The executable observation begins with mutable `sys.executable`. Resolving and
hashing the reported file does not identify the operating-system process image,
the interpreter already executing, loaded Python bytecode, native-library
memory or the complete loader graph. No environment, command line, `sys.path`,
working directory, container, scheduler allocation, driver, firmware or
microcode closure is established.

The body seal and observation digests are unkeyed SHA-256 values. A party able
to rewrite an artifact can recompute them; structural replay and in-process
provenance do not authenticate origin or defeat a same-privilege actor. Local
wall-clock strings come from the host clock, establish neither ordering nor
external time authority, and do not support a validation instant.

The function returns an in-memory artifact and performs no durable journal
write. Process kill, power loss, interpreter crash, resource exhaustion,
uncaught `BaseException`, final serialization failure or caller failure to save
the bytes can leave no artifact. Python `finally` is not a crash-consistent
persistence guarantee.

Nothing in this pilot verifies an RFC 3161 request or response, CMS signature,
certificate signature or path, CRL, revocation state, generation time, project
request preimage, external anchor or scientific result. Independent success on
different machines would remain separate diagnostic observations and would not
establish machine equivalence or permit pooling of urban road-traffic signal-
control simulation or PINN results.

## Pending evidence

Exact checksum-bound cross-machine replay of runtime v0.2 was not part of this
pilot and remains pending. It must be recorded separately before any
cross-machine compatibility statement. Even if it later passes, it cannot
convert this bounded observation into complete execution identity, validation,
machine equivalence, permission to pool scientific results or submission
readiness.
