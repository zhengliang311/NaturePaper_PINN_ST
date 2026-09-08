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

## Exact cross-machine compatibility replay

Commit `56aa4ebb9994ab06b8fc54a19aa9ffdb5160b571` was exported as a
5,719,417-byte Git archive with SHA-256
`859924b06f4de29d54521c2d697d4ad512ae4e13e92198fa3cb2740d0e730e7c`.
CPU1 and CPU2 independently reproduced that archive identity, verified all 649
listed checksum entries, executed a fresh bracket observation, and ran the same
16 focused tests.

| Host | Software environment | Processor identity | Result |
| --- | --- | --- | --- |
| local `TrafficS` | Windows 11; Python 3.13.12; pytest 9.1.1 | Intel64 Family 6 Model 189 Stepping 1 | 16 passed |
| CPU1 `DESKTOP-Q963DSF` | Windows 10; Python 3.13.13; pytest 9.1.1 | AMD64 Family 25 Model 1 Stepping 1 | 16 passed |
| CPU2 `DESKTOP-HVSQKOI` | Windows 10; Python 3.12.7; pytest 7.4.4 | AMD64 Family 25 Model 1 Stepping 1 | 16 passed |

Every host produced the same seven-member source-list digest:

```text
bd1cbdf4ca4ca22063119b71ba306fb848805c8bfb1b4272d183ffd040301d02
```

The runtime observations were deliberately machine-specific:

| Host | Artifact octets | Artifact SHA-256 | Reported-Python file SHA-256 | PRE=POST observation SHA-256 |
| --- | ---: | --- | --- | --- |
| local `TrafficS` | 9,711 | `85e6985ffe223f0f296fd4bf155137d0b2d484b023f7b0938442a505177ae2cf` | `debc57af9cb2524048f63e9fea5ec66570153cfe2a407b80801955f73b07c3e3` | `4f01829ac546d09cf13b51d62d61a53996af38ad9e1578a7da0b3d078884ea1f` |
| CPU1 `DESKTOP-Q963DSF` | 9,705 | `d0bc99c23c78e8a9fb06df280ed721b9ec02e86f2e95fb3ab10d4b11d69e0c08` | `f41eab92fc06cb8c57e0a4563f747daeacf10f2393e53c2a8da1fb4552a7eb05` | `bfdd6a5fc667024b57fe007df86f640bfce6472606607e1d1ce0dd344655dd85` |
| CPU2 `DESKTOP-HVSQKOI` | 9,703 | `03c0ea4b55cd935df7aef58a29e3d15016baf59246922661bddf58ddca3fafa6` | `6965927a96b81d1717c1d2186de7feb9b29ebf8775464020ebc2f25de6ef8ee0` | `841a064f462b71a4b556d930b58b6d70b3786ddad9f5ce179cc35b0e7aba2fa2` |

Within each host, PRE and POST observation hashes were equal, the operation
completed, the failure list was empty and all 46 denial states remained false.
Across hosts, the reported-Python file and complete observation hashes differed,
as expected from the different interpreter and platform profiles. Artifact
sizes and hashes also include volatile local clock strings and identify only
these individual in-memory observations.

The harness emitted these diagnostic fields to its captured standard output but
did not durably retain the three raw runtime-artifact byte strings. Their hashes
therefore document this bounded run but are not independently replayable
artifact evidence. This is consistent with the module's permanent
`IN_MEMORY_RETURN_ONLY_NO_DURABLE_WRITE` scope, but it leaves the cross-machine
artifact-identity evidence weaker than a retained raw-byte archive. A future
persistence contract must be separately designed.

CPU2's pytest release is below the declared development-test range. Its passing
result is an adverse compatibility observation rather than qualification of
that environment. Agreement on the fixed source list and bounded tests does not
establish complete dependency or process-image identity, machine equivalence,
permission to pool road-traffic simulation results, scientific evidence, or
submission readiness.
