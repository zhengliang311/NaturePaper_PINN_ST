# External SUMO execution authority and complete retention v0.2

> Internal reproducibility and audit record only. This document is not manuscript or
> Supplementary Information text. Version labels, authority records, rosters, seals,
> hash chains, trust flags, blocker codes and execution-stage language must remain in
> the non-submission audit archive.

## Decision and present status

The machine-readable policy is
`configs/environments/sumo_external_execution_authority_contract_v0.2.json`.
It defines the external evidence that would be required to freeze, issue, retain and
close a server-only SUMO execution campaign without allowing failed or unattempted runs
to disappear after outcomes become visible.

The present decision is
`DESIGN_IMPLEMENTED_EXTERNAL_ARTIFACTS_ABSENT_NON_AUTHORIZING`. No external frozen
eight-slot roster, production issuer key, signed authority journal, pre-execution seal,
complete terminal union or campaign-close seal exists. No implementation in this
milestone reads the production authority paths, verifies an issuer signature, launches
SUMO, imports TraCI, advances traffic time or trains a PINN. The contract therefore keeps
all execution, selection, formal-admission and scientific-inference flags false.

A syntactically valid local fixture, a self-consistent hash chain, a signature produced by
a test key, or a journal assembled after results are known cannot authorize an execution.
The contract is a design boundary, not an authorization capability.

## Road-traffic scope

In this project, *network* means an urban road-transportation network: links, lanes,
movements, intersections, traffic signals, vehicles, routes, traffic demand and extreme
traffic events. It does not mean a computer network. This policy concerns reproducible
urban traffic-signal-control simulation and compute-environment sensitivity; it has no
computer-network-security, vulnerability or penetration-testing role.

Machine configuration can change a traffic-simulation result through the SUMO/TraCI
runtime, interpreter, scientific libraries, operating-system scheduling, hardware,
firmware or numerical policy. Configuration equality also does not prove bytewise or
scientific equivalence. The authority design therefore preserves machine identity and
requires later within-unit method-by-environment analysis; it never treats machines,
seeds or execution slots as new independent traffic-science samples.

## Exact eight-slot traffic cell

One externally frozen traffic scientific cell is anchored to one exact T2 v0.5
`roster_pair_id` before expanding the within-unit axes. It has exactly the Cartesian
product

```text
2 traffic-event arms x 2 traffic-control methods x 2 compute environments = 8 slots
```

The canonical slot order is T2 pair order, then EVENT before NO_EVENT, CANDIDATE before
STRONGEST_BASELINE, and REFERENCE before TARGET:

| Slot within cell | Traffic-event arm | Method role | Compute-environment role |
| ---: | --- | --- | --- |
| 1 | EVENT | CANDIDATE | REFERENCE |
| 2 | EVENT | CANDIDATE | TARGET |
| 3 | EVENT | STRONGEST_BASELINE | REFERENCE |
| 4 | EVENT | STRONGEST_BASELINE | TARGET |
| 5 | NO_EVENT | CANDIDATE | REFERENCE |
| 6 | NO_EVENT | CANDIDATE | TARGET |
| 7 | NO_EVENT | STRONGEST_BASELINE | REFERENCE |
| 8 | NO_EVENT | STRONGEST_BASELINE | TARGET |

Every slot is a repeated observation of the same frozen road-traffic unit under a declared
arm, method and compute environment. The scientific-unit raw identity must be identical
across all eight slots. A slot, a machine, or a random seed is not an independent
scientific unit. The contract deliberately reports
`scientific_sample_size_established=false` because parent-cluster and domain-semantic
independence are not yet established.

The pinned T2 v0.5 manifest contains 12 smoke pairs and 120 frozen-campaign pairs. The
eight-slot expansion therefore requires exactly:

| Campaign | T2 pairs | T2 arm records | External slots |
| --- | ---: | ---: | ---: |
| `T2_V05_SMOKE_75_MINUTE` | 12 | 24 | 96 |
| `T2_V05_FROZEN_STRUCTURAL_CAMPAIGN` | 120 | 240 | 960 |
| Combined | 132 | 264 | 1,056 |

No implementation may infer a smaller roster from the runs that happened to succeed.
The complete 1,056-slot design is a descriptive execution count, not a claim of 1,056
independent road-traffic samples.

Within one cell and one environment role, the verified stable compute-environment identity
must be byte-identical across both traffic-event arms and both methods. This includes the
logical environment, seven-axis identity, runtime-equivalence identity, physical instance,
CPU set, visible and selected device, v0.3 environment contract, and workload-exposed
resource and firmware classes. Execution-specific process, allocation and nonce identities
remain distinct but are not causal machine axes.

REFERENCE and TARGET must obey the exact preregistered contrast type. Same-host contrasts
retain the physical-instance identity; cross-host contrasts change it. Runtime axes may be
equal or changed only as declared by the frozen contrast and bridge policy. CPU, GPU, HPC
and other machine observations cannot be pooled opportunistically. The future companion and
roster must freeze the host-to-role mapping, contrast family, blocked randomization and
execution order before outcomes exist. Machines remain technical repeats, not scientific
units.

## T2 run-identity boundary

The T2 manifest freezes one planned `run_id` for each EVENT or NO_EVENT arm and explicitly
requires the launch manifest to reuse that value verbatim. The existing field is a planned
run identity. It is not a template, a family label or a parent identity. Authority v0.2 may
not privately rename, reinterpret or supersede that meaning.

The eight-slot product would require four method-by-environment executions for each current
T2 arm record. That cardinality cannot be reconciled with one launch-reused T2 planned
`run_id` merely by inventing four v0.2 execution ids. Before an external roster can be
frozen, a later versioned companion manifest or a superseding campaign manifest must
explicitly define and refreeze the eight-slot identities, their relationship to every
original T2 planned `run_id`, their canonical order and their launch-manifest semantics.
That new artifact must itself be externally pinned and independently reviewed.

Authority v0.2 fixes the future companion location at
`/var/lib/cascade-pinn/external-authority-v0.2/companion/t2_v05_eight_slot_companion.json`.
The local pure v0.6.1 generator and isolated writer now deterministically preserve each T2
planned-run id as the parent reference of exactly four method-by-environment descendants,
produce 96 plus 960 structural slots, freeze a result-independent block permutation and
recompute every declared machine-factor difference from closed per-axis component hashes.
This closes only the structural generation problem. No project binding plan currently has
trusted strongest-baseline chronology or admitted REFERENCE/TARGET machine evidence, and no
generated project companion has been externally reviewed.

The contract-level companion raw SHA-256 pin therefore remains null. A slot or caller cannot
supply an arbitrary companion hash. A later contract refreeze must replace null with the
exact reviewed raw hash before any production roster is valid. The prospective roster fields
`t2_v05_planned_run_id` and `execution_run_id` only state what that future explicit
crosswalk would have to bind; they do not establish it. No such companion or superseding
project manifest exists, so
`VERSIONED_T2_EIGHT_SLOT_PROJECT_BINDING_PLAN_AND_CONTRACT_PIN_ABSENT` is a hard blocker and
authority v0.2 cannot authorize any execution. A structurally valid local generator output
cannot substitute for the absent externally frozen and contract-pinned artifact.

Under that future companion, `execution_slot_id`, `execution_run_id`, authority nonce and
output namespace must be unique across one fixed deployment namespace and every campaign
recorded in its central registry. Slot, execution-run and output-namespace ids are rederived
from a domain-separated canonical preimage; the 256-bit CSPRNG nonce is atomically registered.
One fixed deployment-global operating-system lock, shared by every campaign and issuer-service
instance, encloses replay, collision check, signature, append, file/parent fsync, reopen,
exact readback and durable head update as one transaction. A per-campaign lock or in-memory
mutex cannot substitute, because it leaves a cross-campaign race. The registry and lock paths
and schema are fixed, but the schema pin and implementation are absent, so uniqueness is not
currently established. The original T2 v0.5 planned `run_id`
is not globally unique across the expanded slots: each arm value is referenced exactly four
times by its two-method by two-environment descendants. That exact 1-to-4 multiplicity is
frozen by the companion while the original field and launch-reuse semantics remain unchanged.

The T2 manifest's `roster_pair_id` also remains distinct from the runtime
`scenario_pair_id`, which depends on server-side prelaunch initial-state evidence. The
external roster binds the former. The trusted launcher would have to bind the latter before
the first traffic step without replacing either identity.

## Pinned upstream and downstream crosswalk

The contract pins exact raw hashes rather than accepting caller-selected policy files.

### T2 v0.5

The crosswalk retains the deterministic T2 campaign manifest at source commit
`b525fd115148f97c69dcdeb48354046c076df192`, its raw SHA-256
`0d4616e1e1749bbcd08d8caa9a0ddd8485d8f51f7729713ab0000dd4a1c16197`, and its payload
SHA-256 `8eb57bc157deca71838ac475592f5987b715b68c98aefa52e33ff657dcab52d5`.
It also pins the v0.5 demand-authority projection. These bytes freeze the 132 ordered T2
pairs, but the generated T2 manifest itself states
`authorizes_sumo_execution=false`. Referencing it cannot upgrade that status.

### Result-sensitivity v0.3

Every eventual external execution must retain and replay the complete production v0.3
evidence: raw ENV_PRE, workload, ENV_POST, work-count receipt and raw work-count trace,
plus the launcher and result-copy evidence. A reported v0.3 summary or a hash supplied by
the workload is not a substitute. Upstream formal status is retained exactly; an external
authority signature cannot turn a failed or unavailable v0.3 replay into a pass.

The current v0.3 trusted launcher still lacks descendant-process operating-system closure
and actual scientific-input-consumption binding. It also does not consume the signed v0.2
slot authority described here. Those limitations remain blockers.

### Method-pair v0.4

Within each traffic-event arm, the four slots form the v0.4 method-by-environment product:
CANDIDATE and STRONGEST_BASELINE in REFERENCE and TARGET. Method configuration and fixed
work remain constant under the applicable v0.4 budget mode, and candidate and baseline are
compared on the same frozen traffic input within an environment.

The strongest-baseline identity must come from an independently frozen, outcome-blind
calibration chronology. The external roster cannot self-declare that an arbitrary
comparator was the strongest baseline, and its signature cannot close the current v0.4
baseline-selection blocker.

### Native SUMO method-pair bridge v0.1

The native bridge accepts one four-run method-by-environment block whose traffic-event
scenario identity is fixed. EVENT and NO_EVENT therefore form two separate four-run bridge
blocks. The external cell joins their identities and retention status; it does not ask the
bridge to treat unlike event-scenario bytes as one four-run block.

The bridge remains diagnostic and is not consumed by the v0.4 verifier. It also does not
perform the production v0.3 raw replay or calculate event-arm contrasts, method effects,
method-by-environment interactions or equivalence intervals. External authority proves
neither those effects nor their statistical validity.

For every terminal success, the complete native SUMO evidence must still be re-derived
under the pinned native adapter. A success label or a caller-reported metric is
insufficient.

## External frozen roster

The production roster is a canonical JSON artifact outside the repository. For the two
pinned T2 campaigns, the only recognized locations are the exact paths in the contract:

```text
/var/lib/cascade-pinn/external-authority-v0.2/campaigns/T2_V05_SMOKE_75_MINUTE/frozen_roster.json
/var/lib/cascade-pinn/external-authority-v0.2/campaigns/T2_V05_FROZEN_STRUCTURAL_CAMPAIGN/frozen_roster.json
```

The path is obtained from the contract, never from an evidence record or command-line
override. The roster binds the source commit, pinned contract artifacts, ordered T2 pair,
scientific-unit identity, original T2 v0.5 planned run id, exact versioned companion or
superseding-manifest identity, arm, method, environment, unique execution slot, unique
execution run, method configuration, fixed-work budget, scientific input,
compute-environment identity, output namespace, fixed output-root identity and canonical
slot-relative terminal artifact path. Because the companion identity does not yet exist,
no production roster can currently satisfy this schema.

The single external issuer service must append and sign a `ROSTER_FREEZE` record containing
the exact authority-contract raw hash, record-schema hash, roster-schema hash, fixed
companion hash, roster raw hash, counts and frozen-slot-union hash before it issues any slot
authority. Regenerating self-hashes after deleting, changing or reordering a slot does not
match the signed external freeze.

For each slot, `slot_record_raw_sha256` is exactly SHA-256 of the complete exact-key
canonical slot object followed by one LF. The frozen-slot union binds those per-slot hashes.

The independent record and roster schema artifacts do not currently exist; their fixed
paths and raw hashes are null and null is never a wildcard. Every record outer object and
the roster root must bind the exact authority-contract raw SHA-256 from a separately trusted
deployment pin. The contract cannot self-pin its own raw hash. A semantic change requires
new contract and schema identifiers plus refrozen deployment hashes. Unknown, extra,
missing or caller-selected schema fields fail closed.

The roster artifacts named above do not currently exist. Their expected hashes cannot be
filled from local fixtures or from an outcome-bearing results directory.

## Canonical signed JSONL journal

Each campaign has one contract-fixed central issuer live journal and one separate closed
offline-verifier export:

```text
/var/lib/cascade-pinn/external-authority-v0.2/campaigns/T2_V05_SMOKE_75_MINUTE/live/authority.jsonl
/var/lib/cascade-pinn/external-authority-v0.2/campaigns/T2_V05_SMOKE_75_MINUTE/exports/authority.closed.jsonl
/var/lib/cascade-pinn/external-authority-v0.2/campaigns/T2_V05_FROZEN_STRUCTURAL_CAMPAIGN/live/authority.jsonl
/var/lib/cascade-pinn/external-authority-v0.2/campaigns/T2_V05_FROZEN_STRUCTURAL_CAMPAIGN/exports/authority.closed.jsonl
```

These paths exist only in the central issuer environment. They are not shared mounts and
must never be opened locally by a remote launcher. After close, the issuer creates the
export as an exclusive, fsynced, reopened exact-byte copy of the closed live journal. The
offline verifier obtains the export path from the contract rather than a caller.

The journal uses BOM-free UTF-8 canonical JSON, one record per line and exactly one LF per
line. Duplicate keys, every floating-point lexical form, Boolean substitution for integers,
noncanonical integer lexemes, integers outside signed 64-bit bounds, non-NFC strings, blank
lines, tabs and trailing whitespace are rejected. Non-NFC input is rejected without
normalization. String escaping, object-member ordering, arrays, Booleans and null use the
RFC 8785/JCS serialization subset; object keys sort by UTF-16 code units. Lone surrogates
and non-scalar values are forbidden, required control escapes follow JCS, and valid Unicode
scalars otherwise remain UTF-8. Signed integers use exact canonical base-10 serialization;
all decimal and exponent forms remain forbidden. The implementation must enforce exact
outer and per-record payload keys,
the record, line, nesting, path and total-journal limits before allocating or parsing
unbounded evidence.

Each record contains the exact authority-contract and record-schema hashes, zero-based
index, type, campaign, previous signed-record hash, payload, payload hash, issuer identity,
issuer mode, signature algorithm and signature. Record indices start at zero, equal their
physical JSONL line indices and increase without gaps. The outer campaign, payload campaign
and contract-selected path campaign must agree.

The payload hash is SHA-256 of its canonical payload JSON plus one LF. The signature covers
the canonical unsigned record with only the signature value omitted, under the exact
domain separator stated in the contract. The chain state for the next record is SHA-256 of
the complete signed canonical record line including its LF. The first record uses the
all-zero predecessor.

This construction avoids a self-hash cycle: a record never contains its own complete signed
line hash. That hash is computed by the verifier and appears only as the next record's
predecessor or in a later aggregate seal.

Frozen-slot, pre-execution-authority, hard-stop-snapshot and terminal unions have distinct
domain separators. Each union is an exact canonical JSON array in frozen-slot order. Its
hash preimage is the UTF-8 domain, NUL, an unsigned 64-bit big-endian length, then the exact
canonical array bytes including their one terminal LF. The array rows bind slot ids to the
corresponding record hashes. A hard-stop row separately binds the replay-derived live state
immediately before the stop, its four-state hard-stop projection, the latest lease sequence
and any closed completion cause. The live state and projection are different fields and
cannot substitute for one another. Distinct domains, explicit length framing and exact row
keys prevent one union or cross-slot record from being substituted for another.

A hash chain alone proves only internal byte continuity. Production durability additionally
requires one issuer-service process to hold an operating-system-backed single-writer lock,
perform every signature and exclusive append, fsync the file and parent directory, reopen
and read back the exact record, and return a signed durable acknowledgement containing the
complete record hash and reopened journal head. Concurrent launchers submit observations to
that service; they never append to the journal. A caller-supplied JSONL snapshot is not
evidence that these operations occurred.

## Central issuer transport and offline verification

Remote launchers do not open the live journal or closed export path. They submit bounded,
idempotent requests to one contract-fixed authenticated issuer endpoint. A request binds a
unique request id and nonce, campaign, slot, run, authority, expected head, last verified
record/head/tree size, last verified checkpoint/hash/tree size, last verified lease sequence
and observation hash. Returning the journal from zero genesis on every dynamic response is
forbidden. Instead, the signed application response echoes those anchors exactly, binds the
complete canonical request hash, returns its response checkpoint/tree size and acknowledgement
head/tree size, same-slot live state and lease sequence, the new signed record or denial,
at most 128 canonical suffix records, an append-only consistency proof and same-slot
inclusion/state proof. TLS does not replace this application-layer signature. Before hard
stop, a byte-identical retry of a non-action append with a non-null acknowledged record may
return that same signed record and response without another append or anchor. A state query
always has a null acknowledged record and may reuse or recompute only its signed response at
the current head. Action-authorizing responses are deliberately
fail-safe: start-clearance, start-confirmation and lease-renewal responses are marked not
reissuable before their first network-release attempt. A retry never receives another
executable permit; it receives
`INDETERMINATE_PRIOR_ACTION_RESPONSE_NOT_REISSUED`, current proof and an audit-only reference
to the prior record. The launcher then enters the closed prelaunch/stop/infrastructure-
failure path. Hard stop has priority over both rules and returns a newly signed
`DENIED_HARD_STOP` at the current head; any prior record reference remains audit-only.

Checkpoints cover every fixed interval of 128 complete journal records; the pre-execution
seal additionally forces an early signed bootstrap checkpoint, even when the tree has fewer
than 128 records or is off interval. This closes the 96-slot bootstrap case before the first
clearance ACK. Their left-balanced binary Merkle trees use the exact leaf, node and empty-root
domains, length framing and bottom-up proof order in the contract; odd nodes are not
duplicated. A separate fixed-order slot-state root covers an eight-value closed live-state
machine: `FROZEN`, `AUTHORITY_ISSUED`, `START_CLEARED`,
`PRELAUNCH_FAILURE_OBSERVED`, `START_CONFIRMED_LEASE_ACTIVE`,
`PROCESS_COMPLETION_OBSERVED`, `STOP_OBSERVED` or absorbing `TERMINAL`. Its hashes, null
patterns and gapless lease sequence are recomputed iff from the raw covered prefix; an issuer-
supplied state label is never trusted. The signed checkpoint also carries the campaign hard-
stop record hash or null. The launcher derives the acknowledgement-head slot and hard-stop
state by applying every suffix record. Every post-stop response or denial carries the hard-
stop hash and its bounded inclusion proof.

Before permitting process start or another SUMO step, the launcher fsyncs and reopens a
persistent monotonic state containing the accepted request id, record head/tree size,
checkpoint sequence/hash/tree size, live state, lease sequence and hard-stop hash. It also
atomically records one-time local consumption before using an action response; a crash after
that commit but before the action is a safe failure, not permission to retry the action. The
issuer independently keeps a gapless per-client/slot committed-plus-single-pending anchor.
Each request supplies the launcher-state sequence/hash, and the signed response supplies the
exact next sequence/hash. Whole-volume rollback, an older checkpoint or response, a request
mismatch, a head fork, or a tree-size/lease regression is rejected. The launcher state lives
on the role-frozen persistent host bind, never a container overlay.

The authority journal and issuer anchor are separate durable files, so the design does not
pretend their writes are atomically coupled. A signed four-phase write-ahead transaction
records request intent, journal-or-no-journal durability, anchor durability and response
commit. Recovery reconciles each transaction id and request hash without a duplicate journal
append; no response is released before the response-commit phase is fsynced and reopened.
The launcher-state, issuer-anchor and WAL schemas/hashes are null, so this entire protocol is
currently fail-closed.

A launcher with an older verified head uses a bounded checkpoint consistency proof; a new
launcher uses the fixed deployment/zero-genesis/roster-freeze/pre-execution-seal bootstrap
anchor. One response is limited to 192 proof objects, 32 MiB and 20 s. Exceeding any bound
forbids scientific-workload process start or the next traffic-simulation step. The
checkpoint schema and hash are null, so this protocol is presently fail-closed.

The intended transport is TLS 1.3 with mutual authentication, a pinned issuer server SPKI,
a fixed launcher-client identity registry and fixed message schemas. The endpoint, SPKI,
client registry, checkpoint and message-schema hashes are currently null or absent. No RPC
transport, shared mount, secure cross-machine output transfer or offline export verifier is
implemented. Consequently all cross-machine execution remains blocked and a launcher-local
journal mirror can never substitute for the central issuer record.

Only after a close seal is durable does the offline verifier read the contract-fixed closed
export and replay every record from zero genesis, matching its terminal hash to the signed
close head and rechecking the checkpoint roots. It never accepts a caller-selected export
path. These export and replay operations are also currently unimplemented.

## Trusted issuer boundary

The sole production issuer id is
`SUMO-EXTERNAL-EXECUTION-AUTHORITY-PRODUCTION-v0.2`. The sole production public-key path is

```text
/etc/cascade-pinn/trust/sumo_external_execution_authority_v0.2.ed25519.raw
```

Records use Ed25519. A production trust flag may become true only when all of the following
are jointly true:

1. the record mode and issuer id equal the production constants;
2. the verifier opens the public key only at the fixed contract path;
3. the 32-byte key's raw SHA-256 equals a non-null digest pinned in the contract;
4. the pinned offline revocation-root key and lifecycle schema verify the latest gapless,
   hash-chained, anti-rollback key statement as active and unexpired;
5. every record signature verifies over the exact canonical preimage;
6. only the issuer service opened the contract-fixed central live path;
7. the endpoint, server SPKI, launcher registry, transport and checkpoint schemas equal
   non-null pins, and the launcher verifies the bounded checkpoint, suffix, consistency,
   inclusion and state proof;
8. the deployment namespace, persistent binds, global identity registry, launcher
   credential isolation and signed client-revocation state all replay exactly;
9. the full chain, roster freeze, slot-authority union, pre-execution seal, terminal union
   and campaign-close seal replay exactly;
10. the offline verifier replays the contract-fixed closed export and terminal output
    artifacts; and
11. the launcher consumed the exact signed single-use authority, but never held the issuer
    private key or signed, appended or locally opened a journal.

The current contract intentionally leaves the issuer key, offline revocation-root key,
lifecycle schema, endpoint, transport/checkpoint pins, companion, record/roster schemas,
deployment manifest, client credential-revocation root/schema, global identity registry
schema and trusted deployment pin null or absent. Null is never a wildcard. No production
trust flag can become true under this revision.

The production issuer key is immutable from the first campaign record through close. A
mutable file is not byte-pinned as its status registry. Instead, a contract-pinned offline
root signs a gapless monotonic lifecycle log whose persistent head cannot roll back.
Revocation or expiry immediately refuses new signatures, starts and renewals and invalidates
the campaign; the revoked key cannot sign its own replacement closure. A replacement key
requires a new contract, deployment pin and campaign freeze.

`TEST_ONLY` is a disjoint issuer mode with a fixed loopback endpoint, separate `/etc` key,
separate `/var/lib/cascade-pinn-test-only` root and separate journal/lock namespace. It may
neither read nor write production endpoints, keys, roots, journals, outputs or credentials.
Test signatures may exercise canonicalization and tamper detection, but every production
trust, execution-authorized, formal-admission and scientific-inference flag remains false.

## Pre-execution issuance and chronology

After `ROSTER_FREEZE`, the issuer service signs and durably appends exactly one
`PREEXECUTION_AUTHORITY` record for every frozen slot in exact roster order. Each record
binds the complete traffic input, method, fixed work, compute environment, source commit,
output namespace and a fresh single-use nonce with at least 256 bits. Slot ids, execution
run ids and output namespaces are domain-separated deterministic identities; nonces are
atomically registered 256-bit CSPRNG values. All are checked against the fixed deployment
namespace's cross-campaign registry before authority issue.

The issuer service then signs and durably appends one `PREEXECUTION_SEAL` that binds the
roster hash, exact expected slot count, ordered union of all authority-record hashes and
the final authority record. No slot can be added, deleted, changed or reauthorized after
this seal. The payload's final-authority hash must equal the seal outer record's
`previous_record_raw_sha256`.

Journal order and a wall-clock timestamp are not sufficient proof that simulation did not
start early. The start protocol is two-phase:

1. the trusted launcher submits a prestart-readiness observation and exact signed slot
   authority through the fixed authenticated endpoint, without opening a journal path;
2. under the campaign lock, the issuer service verifies the request, signs and durably
   appends `EXECUTION_START_CLEARANCE`, reopens the journal and returns a signed durable
   acknowledgement plus the bounded checkpoint/suffix/consistency/inclusion/state proof;
3. only after verifying the endpoint/SPKI, deployment pin, message schema, acknowledgement
   and bounded proof may the launcher start the scientific workload process;
4. the launcher observes the started scientific workload process and runtime scenario-pair
   binding, then
   submits that observation to the issuer service;
5. the issuer service signs and durably appends `EXECUTION_START_CONFIRMATION` and returns
   its signed durable acknowledgement and bounded proof; and
6. only after verifying the confirmation response may the launcher permit the first
   no-argument SUMO traffic simulation step.

Those action responses are one-shot. If their first delivery is uncertain, a retry is not a
second opportunity to start a process, activate the initial lease or extend a renewal. The
non-executable indeterminate response forces either
`INDETERMINATE_PROCESS_START_RESPONSE_NOT_REISSUED` prelaunch closure or an
`INDETERMINATE_CONFIRMATION_OR_RENEWAL_RESPONSE_NOT_REISSUED` safe stop, each mapping to
`INFRASTRUCTURE_FAILURE`. Once the launcher persists that indeterminate state, any late or
reordered original action response is rejected without permit effect.

The launcher has no issuer private-key access and cannot sign or append either record. A
failure after authority issue or start clearance but before confirmation is first retained
as a separate issuer-signed `EXECUTION_PRELAUNCH_FAILURE_OBSERVATION`. It binds the same
slot, run, host role and authority; optional clearance; either the mTLS client identity or
issuer-created central evidence; a closed failure code and raw evidence hash; whether a
process was created and its exact preconfirmation evidence; and
`traffic_work_authorized=false`.
It is mutually exclusive with confirmation, renewal and completion, although a created
preconfirmation process may require one later stop observation.

The failure observation must precede a hard-stop record if its `FAILED_PRELAUNCH` or
pre-start `INFRASTRUCTURE_FAILURE` terminal is appended after that hard stop. It cannot be
synthesized later or relabelled as lost, cancelled or not started. This record, its schema,
issuer path and verifier are unimplemented, so pre-execution chronology remains fail-closed.

## Short leases, heartbeat and process observations

Start confirmation contains the exact inline initial lease-token object and its independently
recomputed canonical hash; a hash-only reference is insufficient. Every token has an exact
five-minute interval: `not_after - not_before = 300,000 ms`. The launcher submits a process-
and work-count-bound heartbeat at least once per minute and may receive at most 64 gapless
renewals. Each renewal is issued while its predecessor remains valid, starts exactly at the
predecessor's expiry, strictly extends the horizon and cannot overlap, be bulk-preissued or
authorize beyond the frozen expected work count. Initial plus 64 renewals cap one slot at
19,500,000 ms; readiness must conservatively predict at most 19,200,000 ms, retaining one
lease for safe stop and closure. This wall-time check is operational only and never replaces
fixed traffic-simulation work.

The issuer uses authenticated UTC and a monotonic issuance ordinal with at most 2,000 ms
uncertainty. The launcher uses a non-discontinuous `CLOCK_BOOTTIME`, applies the 2,000 ms
early-expiry margin and cannot extend a lease using wall time. Any rollback, discontinuity,
reboot, process restart, suspend or resume invalidates the lease and forbids the next step.

The issuer refuses renewal after hard stop, terminal closure, credential revocation, closure-
reserve pressure or the renewal limit. Hard stop blocks every new process-start,
confirmation and renewal response, but it cannot retroactively erase bytes already released
to another host. A released clearance can at most create a process because confirmation is
then refused and no first SUMO step is authorized. A released confirmation or renewal remains
bounded by its original signed lease: the launcher stops when it verifies the hard-stop proof
or, under partition, at local effective lease expiry. It must prevent another step, terminate
the scientific workload and durably retain the proof-receipt time, original expiry, last work
count and any delivery-window or protocol-violating post-stop step evidence. Work performed
after hard-stop append but before proof receipt is not hidden and never extends the lease;
work after proof receipt or effective expiry is a protocol violation. A slot lacking a
completion observation before hard stop cannot later be upgraded to success from such work.
A permanently unreachable host closes only by the central tombstone branch with its exact
unreachable reason.

Journal confirmation means only that confirmation was recorded; it does not prove the
scientific workload remains physically active. Trusted completion and stop observations bind the
same mTLS-mapped host role and process, process exit, empty cgroup state, lease and causal
order. Completion has exactly one closed process-level outcome: `NORMAL_SUCCESS`,
`SCIENTIFIC_WORKLOAD_FAILURE` or `POSTSTART_INFRASTRUCTURE_FAILURE`. It is not by itself a
final-status selector. The terminal combines that outcome with one closed post-completion
disposition: all host validations passed, a specific host native/v0.3/cross-binding/failure-
evidence validation failed, or secure transfer/persistent storage made the artifact
unavailable. With all validations passed, the three outcomes map respectively to
`SUCCEEDED`, `SCIENTIFIC_WORKLOAD_FAILURE_AFTER_CONFIRMATION` and
`INFRASTRUCTURE_FAILURE`. A normal process completion plus host validation failure maps to
`POST_COMPLETION_VALIDATION_FAILURE`; any retained completion plus transfer/storage loss
maps to non-success `INFRASTRUCTURE_FAILURE` while preserving the original process outcome.

`NORMAL_SUCCESS` is accepted only when the trusted terminal count, completion count, native
trace and manifest counts, and v0.3 replay count all equal the same positive frozen expected
work count and all completion markers pass. Zero or partial work cannot use that outcome.
Every completion- or stop-based terminal repeats exactly the observation's work count and raw
count evidence, including the zero/positive classification. The completion observation may
bind a previously computable
failure-manifest hash, but that manifest binds only causal-evidence/payload material and
must not reverse-reference the complete signed completion-record hash. This one-way binding
avoids a SHA-256 self-reference. For a completion-based failure, the manifest's
`completion_causal_evidence_raw_sha256_or_null` equals the observation payload's
`completion_evidence_raw_sha256` byte for byte and both bind the same process, exit, empty-
cgroup and work-count causal tuple. Any completion cause repeated in a checkpoint, hard-stop
snapshot, tombstone, failure manifest or terminal must match exactly. Unknown, extra,
missing or multiply valued causes fail closed. A completion before hard stop may support a
terminal appended later only when its signed completion observation already precedes the
hard-stop record. The lease, heartbeat, completion and stop protocols are unimplemented and
therefore cannot currently authorize execution.

## Per-slot transition closure

Only a slot in the externally frozen roster may appear in a record. Every slot has exactly
one authority and exactly one terminal record, with zero or one clearance and zero or one
confirmation or prelaunch-failure observation. Clearance binds the same slot, execution
run, authority and pre-execution seal. Confirmation binds the same slot, run and clearance.
Terminal references resolve only to that slot's authority and optional clearance,
prelaunch-failure observation and confirmation. Cross-slot,
cross-run, cross-campaign, duplicate, unknown and extra references are hard failures.

The execution branch may close after confirmation with bounded lease renewals and at most
one mutually exclusive completion or stop observation. The branch-exclusive prelaunch path
contains one failure observation and, only when a preconfirmation process existed, at most
one subsequent stop observation. It can start from authority-issued or start-cleared state.
For every journal prefix, raw same-slot records deterministically select exactly one of the
eight live states listed above. Each state has an exact null/non-null reference pattern:
renewal retains `START_CONFIRMED_LEASE_ACTIVE` while updating only its latest hash and
gapless sequence; completion and stop select their respective states; terminal preserves
the valid predecessor references and is absorbing. Campaign-level records do not mutate
this live state. Any unlisted transition, invented state string or non-replayed reference is
a hard failure.
Without a hard stop, AUTHORITY_ISSUED cannot jump directly to terminal; a genuine failure
must first enter the prelaunch-failure branch. After hard stop, an authority-only or
clearance-only slot with no created process closes as `NOT_STARTED_AFTER_GLOBAL_HARD_STOP`.
Terminal is absorbing. A campaign hard stop is absorbing for start and renewal operations
across every nonterminal slot: neither it nor a slot's terminal record may be followed by a
new clearance, prelaunch-failure observation, confirmation or lease renewal. Stop
observations and terminal closure remain allowed. An idempotent retry may return the same
signed record but cannot append another one.

## Slot-to-host and workload cross-binding

The fixed launcher-client registry must map the exact mTLS client certificate to the
`host_role_id` frozen for the slot. Raw process and v0.3 PRE/workload/POST evidence must
independently rederive the process identity, physical instance, CPU set, visible GPU set,
selected device, compute-environment identity and verified environment identity. Every
rederived value must equal the roster and pre-execution authority.

The actual consumed road-traffic network, demand, event scenario and simulation protocol;
method id and configuration; fixed budget and work count; SUMO binary, semantic version and
command; and output namespace must also match the same slot byte for byte. A valid bundle
from another machine, host role, process, slot or run is rejected. Any mismatch forbids a
trusted success, production trust and formal admission. The client registry, raw
consumption proof and cross-binding report schema are not implemented, so this boundary
currently remains fail-closed.

## Complete terminal union and failed-run retention

A campaign may contain zero or one `CAMPAIGN_HARD_STOP` record. It may appear only after
the pre-execution seal and before campaign close. A launcher submits the triggering
observation to the issuer service; only that service may sign and append the record under
the campaign lock. Its payload binds the reason, optional triggering slot and triggering
record, the immediately preceding journal head, the ordered snapshot hash and four state
counts. Its reason comes from the contract's closed hard-stop enum. Each snapshot row first
records the replay-derived eight-value live state immediately before the stop, then separately
projects it and its durable record-presence pattern exactly once to
`JOURNAL_OBSERVED_TERMINAL`, `JOURNAL_OBSERVED_CONFIRMED_OPEN`,
`JOURNAL_OBSERVED_CLEARED_UNCONFIRMED` or `JOURNAL_OBSERVED_NEVER_CLEARED`. These states
describe only durable records before the hard stop; they do not assert that a process is
still running, stopped or completed. The four recomputed counts must sum to the frozen slot
count. The issuer's projection label is not trusted; it is recomputed from the bound
clearance, confirmation and terminal hashes. Each exact-key row also binds the applicable
prelaunch-failure, lease sequence, completion cause or stop observation that precedes the
hard stop.

After a hard-stop record is durable, the issuer refuses later clearance, prelaunch-failure
observation, confirmation and lease renewal. It still accepts stop observations and one
terminal per open journal slot.
The short-lease rule prevents an unreachable launcher from advancing indefinitely. A
clearance without confirmation cannot permit the first traffic step; a confirmed process
must stop at revocation or lease expiry and submit evidence when reachable.

Every frozen slot must have exactly one `EXECUTION_TERMINAL` record from the closed status
set:

- `SUCCEEDED`;
- `FAILED_PRELAUNCH`;
- `SCIENTIFIC_WORKLOAD_FAILURE_AFTER_CONFIRMATION`;
- `POST_COMPLETION_VALIDATION_FAILURE`;
- `TIMED_OUT`;
- `INFRASTRUCTURE_FAILURE`;
- `LOST_BEFORE_CONFIRMATION`;
- `LOST_AFTER_CONFIRMATION`;
- `CANCELLED_BY_HARD_STOP`; or
- `NOT_STARTED_AFTER_GLOBAL_HARD_STOP`.

The launcher submits each terminal observation to the issuer service and waits for its
signed durable acknowledgement; it neither signs nor appends the terminal record. Success
records bind the trusted-launcher receipt, native SUMO result bundle and complete v0.3
replay bundle. Failure records bind the available launcher, error, timeout or recovery
evidence. A missing result is never represented as success.

Every terminal payload contains `hard_stop_record_raw_sha256_or_null` as context, not cause.
A terminal appended after hard stop binds its exact hash; one recorded before it, or without
one, uses null. The payload separately records `traffic_work_authorized`, a closed start
status, last verified successful SUMO-step count or null and its raw evidence hash. Start
confirmation proves authorization only. Actual traffic-time advancement may be claimed only
for `VERIFIED_ONE_OR_MORE_STEPS`; `VERIFIED_ZERO_STEPS` and
`UNKNOWN_AFTER_CONFIRMATION` prevent confirmation from being misreported as executed work.

The global status/evidence truth table is mutually exclusive:

- `SUCCEEDED` requires confirmation, `VERIFIED_ONE_OR_MORE_STEPS`, a non-null raw count
  proof, exact equality to the positive frozen expected work count across the terminal,
  completion observation, native trace/manifest and v0.3 replay, a `NORMAL_SUCCESS`
  completion, and all host validations passed. `POST_COMPLETION_VALIDATION_FAILURE` has the
  same complete-work and raw-count requirements but one closed host validation disposition
  failed and `scientific_result_available=false`.
- `SCIENTIFIC_WORKLOAD_FAILURE_AFTER_CONFIRMATION` requires a
  `SCIENTIFIC_WORKLOAD_FAILURE` completion and permits either verified zero steps or one or
  more steps: a method, model or input-consumption failure can occur after confirmation but
  before the first successful SUMO step. Only the one-or-more branch can claim actual traffic-
  simulation advancement. These completion-based statuses require stop and prelaunch
  references to be null.
- `TIMED_OUT` requires confirmation and one stop observation with reason
  `EXECUTION_TIMEOUT`; completion and prelaunch references are null. The stop binds the last
  lease, process exit, step count, elapsed time and timeout limit.
- pre-start `INFRASTRUCTURE_FAILURE` requires the uniquely mapped prelaunch-failure code,
  no confirmation and no completion. Post-confirmation infrastructure failure uses exactly
  one post-start-infrastructure completion, any retained completion whose artifact became
  unavailable, or a qualifying non-timeout/non-hard-stop infrastructure stop, including an
  indeterminate confirmation/renewal response that was not reissued. It binds the same raw
  work count and evidence as that observation. A transfer/storage-loss tombstone preserves
  the completion outcome but sets scientific-result availability false and deterministically
  selects non-success infrastructure failure.
- `LOST_BEFORE_CONFIRMATION` requires clearance and process evidence but no confirmation;
  `LOST_AFTER_CONFIRMATION` requires confirmation. Both require completion, stop and
  prelaunch references to be null, so an execution with trusted stop evidence cannot be
  relabelled lost.
- `CANCELLED_BY_HARD_STOP` requires a prior hard stop, a created process and same-slot stop
  reason `CAMPAIGN_HARD_STOP_REVOKED`. `NOT_STARTED_AFTER_GLOBAL_HARD_STOP` requires a prior
  hard stop, no created process, no confirmation/prelaunch/completion/stop, and permits either
  no clearance or a same-slot clearance recorded before process creation. Thus both
  journal-observed NEVER_CLEARED and CLEARED_UNCONFIRMED slots can close without relabelling.
- `FAILED_PRELAUNCH` and pre-start infrastructure failure require the signed prelaunch
  observation; its closed failure code maps to exactly one of those statuses. They cannot be
  relabelled lost, cancelled or not started.

For a terminal appended after hard stop, success, post-confirmation scientific-workload
failure or post-completion validation failure needs its completion observation to precede
hard stop; timeout needs its timeout stop; post-confirmation infrastructure needs its chosen
completion or qualifying stop, while any transfer/storage-loss tombstone retains that
observation, process outcome and pre-stop last-known state; and prelaunch statuses need their
prelaunch observation. A slot without pre-hard-stop completion cannot use delivery-window
work to become success. Hard-stop context alone never determines the outcome.

Terminal evidence has exactly one mode. Success and failures on a reachable host use
`HOST_DESCRIPTOR_REOPEN_REPLAY`, preserving the roster-frozen host artifact, exact
descriptor-readback hash and non-null slot cross-binding report; reachable non-success also
retains its failure manifest. If the host or allocation is permanently unreachable before
secure transfer, a slot was not started after hard stop, or a signed prelaunch failure has
no host artifact—with or without a created preconfirmation process and without requiring a
hard stop—the issuer uses `CENTRAL_ISSUER_FAILURE_TOMBSTONE`. In that branch the cross-
binding report and host failure manifest are null, and the tombstone itself binds their
closed-enum unavailability or nonexecution reason. The fixed central root is
`/var/lib/cascade-pinn/external-authority-v0.2/failure-evidence`, with the path derived from
campaign and slot.

The issuer-generated signed tombstone binds the last signed journal head and slot state,
last launcher observation and lease, artifact-transfer failure when applicable, host role,
reason and terminal status. It is exclusively created, fsynced, reopened and hashed by the
issuer. The slot-state hash is the exact checkpoint slot-state leaf for that frozen ordinal
at the bound journal head, rederived from checkpoint plus suffix. The tombstone has its own
signature domain and exact unsigned canonical preimage. Its completion and stop hashes must
equal the same-slot last-known state and terminal. Thus transfer or storage loss preserves
an existing completion/qualifying-stop branch, whereas only genuine LOST status has both
null. Closed tombstone and prelaunch/stop reason maps select one terminal status. A tombstone
preserves loss or not-started evidence; it can never support
`SUCCEEDED` or substitute for a missing native result. Its schema and verifier are not
implemented.

At hard stop, journal-observed terminal slots remain closed. Every other snapshot slot later
receives exactly one terminal carrying the hard-stop context, but its outcome is determined
from trusted completion, stop, timeout, loss, transfer and raw-result evidence. A
journal-observed confirmed-open slot can therefore close as success, post-confirmation
scientific-workload failure,
timeout, loss or cancellation; the snapshot label itself determines none of those causes.

Parallel server execution may produce starts and finishes in different real-time orders,
but journal appends remain serialized. At close, the verifier constructs the terminal union
in the original frozen-slot order, not completion order. Missing, duplicate, extra or
unknown slots fail close. The terminal status counts must sum exactly to the frozen slot
count.

The final issuer-signed `CAMPAIGN_CLOSE_SEAL` binds the roster, pre-execution seal, complete
ordered terminal union, status counts, last pre-close record and either the unique hard-stop
record hash or null when no hard stop exists. It is the final append; late result replacement
is forbidden. A close seal demonstrates bounded completeness relative to the externally
frozen roster. It does not make failed executions scientifically ignorable, prove the
estimand for missing outcomes, or establish scientific inference.
The close payload's last-preclose hash must equal the close outer record's
`previous_record_raw_sha256`.

## Fixed work, resources and server-only execution

Each slot authority freezes a positive integer work count and exact work-count unit. For
SUMO, the current bridge requires `simulation_steps`, the identical complete finite time
grid and native replay of every successful no-argument simulation step. Wall-clock duration
is telemetry and cannot replace fixed traffic-simulation work.

The authority journal contains hashes and fixed external artifact references, not native
trajectory, XML or model bytes. Embedding native SUMO or PINN artifacts in JSONL is
forbidden.

Every roster slot freezes a canonical terminal artifact path derived as
`campaign_id/execution_slot_id/terminal_result_bundle.json` beneath the fixed launcher-local
root `/var/lib/cascade-pinn/execution-output-v0.2` inside the pinned execution namespace.
The root is local to each execution host, not a shared mount. Descriptor-relative creation
and readback must stay beneath that root;
symlinks, reparse points, magic links, special files, mount crossing and hardlinks are
forbidden. The implementation must use exclusive no-follow creation, pre/post descriptor
metadata equality, file and directory fsync, descriptor-relative reopen and exact hash
readback. In host-evidence mode, the terminal path must equal the same slot's roster and
authority path and its hash must equal the reopened bytes. Central tombstone mode instead
uses its separately fixed issuer root and leaves the host path and bundle null. Secure
cross-machine transfer and offline raw replay are unimplemented.

All fixed `/etc` and `/var/lib` paths are paths inside one contract-pinned execution
namespace. A non-root or HPC launcher must first, in the host namespace, open a persistent
absolute bootstrap-manifest path frozen for its `host_role_id` by the contract or refrozen
companion. Before creating a namespace it verifies that file's raw hash, owner, mode, mount
and persistent-volume identity with no-follow descriptor checks. The path cannot come from a
caller, environment variable, scheduler, temporary home or scratch directory. The manifest
contains only the runtime plus image/SIF digest and ordered persistent-bind map; it never
embeds the image/SIF bytes it identifies. The launcher then creates the rootless OCI or
Apptainer namespace from those values. Inside it, the fixed
`/etc/cascade-pinn/deployment/execution_namespace_deployment_manifest_v0.2.json` is a read-
only byte-identical copy with the same raw hash. An absent, inaccessible or mismatched host-
side pin makes the host ineligible. The signed manifest cannot carry two internally
inconsistent descriptions of the environment: its top-level container-runtime binary hash,
runtime version and image/SIF digest must exactly equal the corresponding fields in its
inline normalized environment; its top-level namespace, inline common-profile namespace and
the contract's global namespace must all match; and its top-level deployment mode must map
one-to-one to the inline mode class through the contract's closed map. The launcher must also
rederive those values from the process it actually creates. A mismatch is a hard failure even
when every individual hash and signature verifies. The per-role map and its schema/hash are
currently null, so this deployment remains fail-closed. Temporary home, scratch or caller-
selected fallback binds are forbidden.

The inline normalized environment contains `environment_role`, so its complete raw hash is
a role-specific deployment binding and is not a REFERENCE-versus-TARGET equivalence
identity. Cross-role scientific-environment equivalence is established from the retained
`scientific_environment_identity_raw_sha256` projection and the independently replayed
seven compute-factor axes. The complete normalized hash remains equal only within repeated
records for the same frozen environment role.

The launcher mTLS certificate and nonexportable hardware/key-agent handle have fixed paths.
Their certificate, SPKI, handle and isolation hashes are frozen in the static host-role
registry. The launcher and scientific workload have distinct pinned UIDs and namespaces;
launcher credentials, registry, agent and journal are not mounted or readable by the
workload. A separately pinned offline root signs a monotonic anti-rollback client-revocation
log checked on every request and renewal and at least once per heartbeat. Expiry or verified
revocation refuses renewal and forces safe workload termination. Rotation requires a new
static registry hash, contract refreeze and new campaign; active campaigns cannot hot-rotate.

The journal, lock, roster, companion, issuer and client revocation roots/logs, schemas,
global identity registry, signed checkpoints, deployment manifest, launcher credentials,
output root, terminal bundle, export and tombstones all require their exact role-specific
owner and mode, no untrusted-writable ancestor, descriptor-relative no-follow `openat2`,
pre/post UID, GID, mode, device, inode, mount id, link-count, size and modification-time
replay, and durable storage. Missing capability makes the host role ineligible; it may not
switch to a fallback path.

One campaign journal is capped at 12 GiB and 300,000 records. Complete signed JSONL-line
caps are fixed by record type from 32 KiB through 128 KiB; 128 KiB is the absolute record
cap. The execution branch has `R+5` records per slot, while the mutually exclusive
prelaunch-failure branch has at most five. Thus the exact maximum is
`MAX(R+5,5)S+4`. With `R=64`, 4,096 slots require 282,628 records; 960 require 66,244 and 96
require 6,628. Adding a prelaunch-failure type does not increase those maxima because it
cannot coexist with confirmation, renewals or completion.

The type-specific byte calculation is 294,912 campaign-overhead bytes plus at most 2,457,600
bytes per R64 execution slot, yielding 10,066,624,512 bytes for 4,096 slots, 2,359,590,912
for 960 and 236,224,512 for 96; all fit the 12-GiB cap. Before every append the issuer
reserves worst-case bytes for every still-applicable prelaunch-failure or stop observation,
all remaining terminals, an optional hard stop and close. The maximum initial reserve is
1,073,938,432 bytes. Renewals may be refused early but may never consume this closure reserve.

Roster and companion artifacts are each capped at 64 MiB, each schema at 8 MiB, each signed
checkpoint at 64 KiB with a 256-MiB campaign aggregate, the client registry at 16 MiB, the
global identity registry at 32,768 records/1 GiB, one host terminal artifact at 512 MiB, one
failure or native manifest at 64 MiB and one tombstone at 8 MiB. Other enumerated hashed
evidence has a 256-MiB per-object cap. Every artifact is streamed, byte-capped and hashed
before JSON parsing. Missing length, overflow, truncation or compressed expansion is a hard
failure. The design remains capped at 512 cells and 4,096 slots; the pinned 132-cell,
1,056-slot expansion is within those descriptive limits.

All urban road-traffic simulations and PINN training remain server-only. Local operations
are limited to contract parsing, canonicalization tests, synthetic `TEST_ONLY` signature
tests and roster-structure diagnostics that do not start SUMO or TraCI. No local scientific
workload was run while preparing this design.

## Fail-closed interpretation and next implementation boundary

The following independent evidence must exist before this design can support production
execution:

1. independent record, roster, checkpoint, launcher anti-rollback state, lifecycle,
   revocation, host-side/bootstrap and namespace deployment-manifest, and identity-registry
   schemas, plus a trusted deployment pin for this contract's exact bytes;
2. external canonical eight-slot rosters and a contract-pinned non-null companion manifest;
3. a provisioned Ed25519 production key, offline revocation roots, monotonic anti-rollback
   lifecycle logs, fixed endpoint/SPKI and static launcher-client registry pins;
4. a bounded verifier for exact JSON, signatures, aggregate framing, per-slot transitions,
   cross-references, slot-to-host/workload cross-binding and fixed paths;
5. one issuer service that exclusively holds the private key and performs every locked,
   signed, fsynced, reopened and acknowledged append;
6. bounded signed-checkpoint/suffix/consistency/inclusion/state transport with signed request-
   response anchor echo and persistent monotonic launcher state, two-phase launcher clearance/
   confirmation, signed prelaunch-failure observations, short leases, bounded heartbeats and
   uniquely cause-mapped trusted completion-or-stop observations, with no launcher journal or
   key;
7. fixed closed-export replay, secure terminal-output transfer and raw readback, plus the
   exact central tombstone branches for loss, transfer failure, not-started and signed
   prelaunch-failure evidence;
8. a versioned T2 companion or superseding manifest that refreezes all eight-slot run and
   machine-role identities without reinterpreting the existing planned `run_id`;
9. production v0.3 PRE/workload/POST/work-count raw replay for every execution;
10. v0.4 and native-bridge integration for both traffic-event arms;
11. trusted-filesystem ownership, mode, descriptor, inode, mount, fsync and lock replay,
    together with a deployment-global registry lock and pinned host-side pre-namespace plus
    rootless OCI/Apptainer namespace manifests, isolated launcher credentials, pre-provisioned
    host qualification and safe transfer before allocation exit;
12. a closed journal-observed four-state hard-stop machine, mutually exclusive terminal
    evidence truth table, exactly one terminal per frozen slot, orthogonal hard-stop context,
    process observation and host/tombstone evidence semantics, and a signed close seal; and
13. independent review of baseline chronology, traffic-unit independence, failed-outcome
    estimands and scientific effect/equivalence inference.

None of these requirements can be closed by editing a status field in a fixture. Until the
external artifacts and implementations exist, the correct state is fail-closed and no
server traffic run is authorized by v0.2.

## Publication-language separation

This document and its JSON companion are internal, non-submission reproducibility records.
Their version, authority, roster, seal, hash-chain, trust, blocker and execution-stage
terminology must not enter a manuscript or Supplementary Information.

Any eventual submission should instead describe only scientifically supported methods and
results using the professional language of urban road-network traffic-signal control,
extreme-event traffic-system resilience, finite-horizon traffic-system performance,
compute-environment sensitivity, urban traffic simulation and physics-informed neural
networks. No publication claim is supported by the present authority design alone.
