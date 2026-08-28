# T2 demand-bundle independent oracle protocol v0.1

Status: **AVAILABLE_SOFTWARE_CROSSCHECK_NOT_EXTERNAL**
Scope: T2 demand bundle v0.5, pure-Python deterministic construction only
Independent implementation: `scripts/sumo/independent_demand_v05.py`
Verification suite: `tests/sumo/test_independent_demand_v05.py`

## 1. Purpose and claim boundary

This protocol defines a second implementation of the frozen T2 v0.5 demand-bundle
construction. It is an oracle for software falsification: the two implementations
must produce identical canonical preimages and identical final artifact bytes for
every frozen profile/seed pair. `AVAILABLE_SOFTWARE_CROSSCHECK_NOT_EXTERNAL`
means this repository-local check is available to run; it is not external
validation and grants no traffic-run authority.

According to the collaboration task assignment, the oracle was authored by a
different agent from the production generator and shared only the written
demand/behaviour contract, structural contract, frozen hash roots, and golden
table. That authorship and no-copy statement is a process declaration: repository
content and tests cannot prove agent identity, cognitive independence, or the
absence of off-repository influence.

The **oracle implementation file** has no production dependency. It does not
import or call `cascade_pinn.sumo.demand_v05`; its counter, departure, OD
allocation, route-variant allocation, full preimage assembly, validation, and
canonical JSON routines are local. A defensive AST test also rejects dynamic
loading primitives and prohibited module references in that implementation.

The **comparison test harness intentionally imports and calls the production
generator** to require byte-for-byte agreement. The harness is therefore not
production-independent. Its deliberate production dependency must not be
misreported as a dependency of the oracle implementation or as external
replication.

Agreement is useful evidence against implementation mistakes, but it is not
independent empirical evidence and does not prove that the common specification
is scientifically correct. A specification or shared-known-answer error can be
reproduced by both implementations. This protocol performs no SUMO/TraCI call
and makes no traffic, causal, safety, readiness, publication, or deployment claim.

## 2. Frozen authority roots

The oracle fails closed unless both repository authorities match these exact
raw-byte identities:

| Authority | Exact bytes | SHA-256 |
|---|---:|---|
| Demand/behaviour contract artifact | 39,302 | `e53b81fe2d5ad0558066e86febae50a0e332d834ec310379a2656237541d36b6` |
| Demand contract canonical payload | n/a | `a5b029ce03c99e9978d3085a945c06d8df431b41f33bfaf8abc6be28272e15e6` |
| Structural contract artifact | 66,238 | `e717f076bada5bd79095ee0b63cdc6c41eadcc5e415dbcc98391e91ee73c0ca0` |

The artifact identities bind exact bytes. The payload identity is recomputed by
removing `contract_payload_sha256`, canonicalizing the remaining parsed object,
and hashing those canonical bytes. The demand contract must also retain the
structural artifact cross-binding.

## 3. Input and parser controls

The oracle accepts only exact `bytes` for supplied authority artifacts. Each file
must be nonempty, at most 100,000 bytes, strict UTF-8 without BOM, contain no CR
or tab bytes, and end in exactly one LF. The locked exact byte sizes and SHA-256
values are then checked before the parsed data can influence generation.

YAML is loaded in safe mode with duplicate mapping keys rejected. PyYAML is used
when present; otherwise the installed `ruamel.yaml` safe loader is used with
`allow_duplicate_keys = False`. Both paths normalize duplicate-key failures to a
closed oracle error. Parsed authority is restricted to the JSON value domain:
string keys and values composed only of mappings, lists, strings, exact integers,
booleans, and null. Floats and arbitrary YAML/Python objects are forbidden.
Additional limits are depth 40, 250,000 traversed nodes, and 65,536 UTF-8 bytes
per string. Strings must be NFC and contain no Unicode control characters.

The oracle accepts only exact integer seeds in `[0, 2^63 - 1]`; booleans are not
integers for this check. It emits only the twelve frozen profile/seed cases.
Identifiers are nonempty strict ASCII and exclude `|`, whitespace, and control
characters where they enter the counter message.

## 4. Independent deterministic algorithm

### 4.1 Counter

For purpose `P`, seed `S`, profile `R`, source `Q`, and zero-based source ordinal
`I`, the oracle independently constructs the exact ASCII message

```text
T2DB05|P|S|R|Q|I
```

and evaluates SHA-256. Allowed purposes are `DEPART_SLOT`, `OD_RANK`, and
`ROUTE_RANK`. `counter_u64` is the unsigned big-endian integer represented by the
first eight digest bytes.

### 4.2 Departures

For each source ordinal, departure offset is

```text
counter_u64(DEPART_SLOT, seed, profile, source, ordinal)
mod departure_stratum_width_slots
```

and departure step is `600 + ordinal * width + offset`. Time in milliseconds is
computed with the frozen step length. The decimal-second field is formatted from
integer arithmetic; no floating-point calculation is used.

### 4.3 OD balance

For each source, all ordinals are sorted by the tuple
`(SHA256 counter bytes for OD_RANK, ordinal)`. The first half receive the
same-corridor destination and the second half the cross-corridor destination.
This produces an exact half/half allocation for both frozen profiles.

### 4.4 Route variants

Within every source/destination group, ordinals are independently sorted by
`(SHA256 counter bytes for ROUTE_RANK, ordinal)`. Frozen variant 0 and variant 1
are assigned by alternating rank parity. The oracle audits that variant counts
differ by at most one and that every assigned route preserves source,
destination, sink edge, and exact edge sequence.

### 4.5 Vehicle table and full preimage

Every vehicle record contains the exact frozen field set, vehicle attributes,
source and destination identities, selected route identity and edge sequence,
integer timing fields, and deterministic vehicle ID. The final table is ordered
by `(depart_step, source_order, source_ordinal)`.

Before serialization, the oracle audits total and per-source counts, unique
vehicle IDs, within-source departure uniqueness, departure-stratum and release
interval membership, exact OD balance, route/OD preservation, and route-variant
balance.

The complete preimage is assembled locally with exactly these keys:

1. `bundle_schema_version`
2. `contract_document_id`
3. `generator_algorithm_ids`
4. `seed`
5. `profile_id`
6. `vehicle_type_record`
7. `source_records`
8. `road_edge_records`
9. `movement_lane_binding_records`
10. `route_records`
11. `planned_vehicle_records`
12. `behaviour_records`

Source, edge, and route records use the frozen prescribed order. No production
preimage builder is invoked.

## 5. Canonical bytes and the two digest meanings

Canonical JSON is encoded as strict UTF-8, with lexicographically sorted object
keys, no insignificant whitespace, non-ASCII characters retained, no NaN or
float values, and exactly one terminal LF.

`demand_route_bundle_sha256` is SHA-256 of the **complete preimage bytes before
that field is inserted**. The final artifact is the same object plus
`demand_route_bundle_sha256`, canonicalized again. `artifact_sha256` is SHA-256
of those **final artifact bytes**. These digests are intentionally different and
must not be substituted for one another.

## 6. Exact frozen 12-case oracle table

| Profile | Seed | Preimage / embedded bundle SHA-256 | Final artifact SHA-256 | Final bytes |
|---|---:|---|---|---:|
| NOMINAL | 26082701 | `019d14803670d62f8c505a34705b610539338763adb78d4c40c4e58fb15d00ee` | `2e2b428aae02c4e8d5c20f73e2436f5ac32ec18dc3770d0b4146ebb6b7b5118d` | 806,240 |
| NOMINAL | 26082702 | `a2b72058877d35219b9d97edac2db2667bcf4cad722b2f8345f101740b4f4551` | `5c99b0edf32dba20b65ec7b6f591fa135e0b2c95f46835beb973b99fd54c9c3c` | 806,240 |
| NOMINAL | 26082811 | `9973bae4be7650cf88ea36283a0f22226a552e7535d0a057f782bbe06337f5ba` | `ff599402e5d928f1363ab3448942ba341d03b4d828556225dfbcc934d7c3cd84` | 806,240 |
| NOMINAL | 26082812 | `56d2e1bad2b818f44333f7719f1a5bc6761365ee56a7af68cbc7d0bae1e1abbc` | `a8f079096189c74bac828765437ede294cfe3d39e8128c7ac9426cb77c6e6c33` | 806,240 |
| NOMINAL | 26082813 | `94c844478216795241a76ae9e09406c37287f30ca2044a6dfe91f59ccae1b70c` | `b029058088fa1341be48b778c9ccc5c27ff7c01202fc003937ef0201aa8644ed` | 806,240 |
| NOMINAL | 26082814 | `3bbf98066803eb988ad1f9de1757ea3df401e721c48f5fbaa9b69da0b5e8abbf` | `600bed4bce83a8159d599f3b3da6914b832273998f7f062f598ae18c4d343506` | 806,240 |
| NOMINAL | 26082815 | `85372948984bd930fcd2e9bbe80a209b2b44a91c7f60e196c7ea3f1d28acfedc` | `9b2a9b735c8f897fa80f527e1d26d8997711660ec13534cfaeb858c7e5b97860` | 806,240 |
| HIGH | 26082811 | `ca78f8563fa7505056d919b121f399833f203022a8dc14c0cc2ec8e53513e79d` | `d92d3626805db72d35cf18d85b4a93e5b97ecfb533a68207e8971ce03ac57709` | 1,069,368 |
| HIGH | 26082812 | `867b19548fd5f8a53f9e0c0353e868f33fcf9a4aff4becb96fb030b4e0b02c53` | `66206ba1fb379501cd3dda493fc5d008fddfa65de476c42d10f096ff69411667` | 1,069,366 |
| HIGH | 26082813 | `330df40be6a0e7d9e805a129782881c2ce3a47f18766a699b5357bb55ef74eb3` | `b4594c7731f3345daeeabe74664c33007adf6300bdaaa7ed7c15f9968854224c` | 1,069,363 |
| HIGH | 26082814 | `b7167d4712b4112f963f4268e843af2cca7899727a156fd03ab90276320b4419` | `df37a1ff494cd357a9b9ec25e2cb5782cd8664f83444ac1986b47871f60fc231` | 1,069,368 |
| HIGH | 26082815 | `8941ef3b3305a3192bc33a5ff7229da0c8c21cf06019c5b66475ff9efc3f5cae` | `cdedfb219c2001260a96ba317426a2074c2b8c5de5a5686f0aea379d9358a9fb` | 1,069,365 |

### 6.1 Known-answer-test provenance

The known-answer tests (KATs) are repository-local, not externally supplied:

- The task hardpins and frozen raw repository artifacts supply the two artifact
  hashes and byte counts; the demand contract supplies its payload hash,
  profile/seed scope, and twelve preimage golden digests.
- The three counter answers are local calculations of the disclosed ASCII
  messages and SHA-256 rule made during this agent task.
- Boundary-record canonical digests, final-artifact digests, and final byte counts
  were fixed during this task from deterministic repository-local generation and
  reconciliation with the production comparison. They were not supplied by an
  external laboratory, reviewer, separately controlled implementation, or
  independent dataset.

Once hardcoded, these KATs detect later drift and many implementation errors. They
do not remove common-specification, shared-fixture, transcription, or same-task
provenance risk. The different-agent authorship statement above is likewise a
workflow declaration that cannot be established from repository artifacts alone.
The AST guard is a defensive regression control for the enumerated fallback
routes, not a sandbox or a formal proof against arbitrary obfuscation. Therefore
the correct evidence status is
`AVAILABLE_SOFTWARE_CROSSCHECK_NOT_EXTERNAL`, not external independent evidence.

## 7. Verification procedure

The harness runs these software checks without starting SUMO or TraCI. It
intentionally imports production only for the explicit comparison in item 5; the
no-production-dependency AST guard is scoped to the oracle implementation source.

1. Hardcode and verify both authority artifact hashes, the demand payload hash,
   exact authority byte lengths, and the software-crosscheck evidence status.
2. Parse the oracle implementation AST and reject direct or dynamic fallback via
   `__import__`, `importlib`, `exec`, `eval`, or `getattr`; reject imports, names,
   attributes, calls, and module/path strings referencing production,
   random/NumPy, SUMO/TraCI, `libsumo`, or `sumolib`. Synthetic regression
   snippets demonstrate that each prohibited route is detected.
3. Verify three hardcoded counter known answers, including the full counter
   digest and first-eight-byte unsigned integer interpretation.
4. Verify hardcoded first/last source boundary vehicle records for NOMINAL and
   HIGH. These runtime assertions fix departure step, destination, route variant,
   full edge sequence, and canonical per-record digest without consulting the
   production result during each boundary assertion.
5. For every one of the twelve cases, generate the complete oracle preimage and
   artifact; verify hardcoded digest and byte-length known answers; then
   intentionally call production and require byte-for-byte equality of both
   preimage and artifact.
6. Verify embedded-preimage digest and final-artifact digest semantics.
7. Mutate raw authority bytes and insert duplicate YAML keys. Separately exercise
   the bytes-only and byte-count, depth, traversed-node, per-string, and forbidden
   value-type limits, plus encoding/line-ending and invalid profile/seed failures.
8. Reassert DRAFT/HOLD, TLS gate NOT_RUN, the DB-SV01--DB-SV13 gate identities
   and NOT_RUN state, and `research_authorized is False`.

A pass means exactly the scoped software checks passed for the locked repository
state. Any authority drift, new profile/seed, changed golden, changed byte count,
or parser/canonicalization deviation requires explicit protocol revision; it must
not be silently accepted.

## 8. Execution and reporting boundary

The oracle implementation is deliberately pure Python and does not import or
invoke production, SUMO, TraCI, network services, shell execution, or server
APIs. The comparison harness has the single deliberate production dependency
described above, but performs no traffic simulation.

`AVAILABLE_SOFTWARE_CROSSCHECK_NOT_EXTERNAL` records only that this local
software comparison is available. It does not change the authoritative contract,
which remains `0.5.0-DRAFT-NOT-RUN`, `DRAFT_NOT_RUN`, and
`HOLD_BEFORE_ANY_SUMO_TRAFFIC_RUN`. The TLS active-program gate is server-only and
NOT_RUN. The DB-SV group and DB-SV01 through DB-SV13 remain NOT_RUN. The campaign
generator remains NOT_IMPLEMENTED with a null source hash.

Accordingly, successful oracle verification does not lift HOLD, authorize a
simulation, mark a micro-gate complete, establish paired-arm identity, validate a
traffic model, or support a Nature-level claim by itself. Later server-side
scientific validation must be separately authorized by the governing contracts,
executed, captured, and audited.
