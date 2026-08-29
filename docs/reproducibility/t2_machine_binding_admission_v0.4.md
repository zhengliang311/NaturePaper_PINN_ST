# T2 machine-binding admission protocol v0.4 (schema patch v0.4.2)

This document belongs only to the non-submission reproducibility archive for
urban road traffic simulation, traffic-signal control resilience experiments
and physics-informed neural-network computation. It is not manuscript or
Supplementary Information narrative. Here, "network" means a road
transportation network only; computer networks and computer-security activity
are outside scope.

## Decision and boundary

Version 0.4, with the v0.4.2 schema patch, specifies a role-neutral,
exact-raw-byte machine-binding layer. The patch retains the acyclic
report/release-pin design while closing the schema-registry trust bootstrap,
artifact-count, exact-raw self-hash and general factor-sensitivity rules. It
does not promote implementation or evidence status. The layer answers a
deliberately narrow question: do the complete
evidence bytes show
that the `REFERENCE` and `TARGET` execution records came from the exact frozen
execution instances, allocations and seven-axis compute environments required
by one preregistered contrast?

It does not answer whether an urban traffic result is scientifically valid,
whether a road-traffic simulation should be launched, whether two machines are
interchangeable replicates, or whether a wall-clock comparison is controlled.
Even a future report with `formal_machine_binding_admission=true` must retain:

- `formal_scientific_run_admission=false`;
- `authorizes_sumo_execution=false`;
- `authorizes_traci_connection=false`;
- `authorizes_pinn_training=false`; and
- `authorizes_scientific_inference=false`.

The authoritative specification is
`configs/environments/t2_machine_binding_admission_contract_v0.4.json`.
There is no implementation, frozen wire-schema registry or production output
at this milestone. The
default and current value of `formal_machine_binding_admission` is therefore
`false`.

## Role neutrality

`REFERENCE` and `TARGET` are positional analysis roles. They confer no trust,
quality, priority, hardware, site or scientific meaning. Both pass through the
same parser, signature checks, raw replay, time-window checks, physical-
instance checks, allocation checks and seven-axis derivation. The role labels,
hostnames, account names, endpoints, GPU or CPU model strings and availability
at dispatch time cannot establish an identity or alter a frozen assignment.

One role maps to one exact physical-instance registry record. A set of
apparently similar nodes is not one environment role. In particular, a pool of
CPU nodes cannot be used interchangeably under a single role merely because
the nodes advertise the same model and core count. Moving a role to another
physical or virtual execution instance requires a new frozen pair specification
and a newly classified contrast before result access.

## Required exact raw bytes

The verifier design consumes exact bytes, never a caller-provided parsed
object or an unaccompanied digest. Every byte string is bounded and hashed
before parsing. Canonical JSON artifacts must re-encode to exactly the input
bytes; native non-JSON artifacts are retained without normalization. Expected
hashes and verification keys must come from an external write-once trust root,
not from the evidence catalog being checked. The expected SHA-256 and signing-
key fingerprint for that root must themselves be installed out of band. The
bootstrap also fixes the expected raw SHA-256 and bootstrap schema for the
wire-schema freeze registry. A root or schema registry cannot authenticate its
own replacement by carrying its own expected digest.

Resource limits are part of the protocol, not implementation advice. Compressed
or archive evidence is rejected. The contract fixes per-artifact, per-role and
whole-bundle byte limits, as well as JSON depth, per-object member count,
per-array item count, aggregate node count, string and integer limits. Oversize
evidence fails before parsing; it is never partially accepted.

The core-replay global input set is:

1. the external machine-binding trust-root bytes;
2. the externally pinned wire-schema freeze-registry bytes;
3. the trusted evidence-issuer registry bytes;
4. a frozen role-neutral pair specification;
5. a frozen physical-instance registry;
6. the compute-environment identity v0.3 contract;
7. an externally frozen T2 server-runtime lock registry;
8. an externally frozen portable-runtime lock registry indexed by platform,
   architecture, Python ABI, SUMO version and accelerator-runtime class;
9. an externally signed machine-binding event journal;
10. the locked-result identity manifest; and
11. a manifest of the exact verifier source bytes.

The 11 core-global leaf instances plus 11 leaf instances for each of the two
roles give 33 leaf-evidence instances for core replay (`11 + 2 x 11 = 33`).
These leaves are distinct from the derived `CORE_REPLAY_REPORT` and external
release pin that are ancestors of the final envelope, and from the final
envelope itself. The final-envelope graph therefore has 33 leaf-evidence
instances, two derived ancestor intermediates and one final-envelope instance,
for 36 artifact instances in all (`33 + 2 + 1 = 36`). Leaf, ancestor-
intermediate and final-envelope counts remain separate; no instance count is a
claim about the number of distinct schema classes.

Across the 11 global kinds, 11 reused per-role kinds and three derived DAG
kinds, 25 artifact kinds require exact schema resolution. The wire-schema
freeze registry must resolve all 36 instances, including its own core-leaf
instance under the out-of-band bootstrap schema and expected raw hash. Those
schemas and the registry remain unavailable. Production parsing is therefore
forbidden and fails closed.

The pre-run static trust root fixes the contract, verifier, wire-schema,
issuer and physical-instance registries, both runtime-lock registries and the pair
specification before execution. It does not pretend to know the bytes of future
runtime receipts, journal entries or results. Those dynamic artifacts are
authenticated under pre-trusted issuer keys, a gapless signed event chain and
cross-artifact bindings. After execution, a separately signed write-once
release pin fixes the core-replay report, final journal and locked-result
manifest, while also binding the pre-run root; it cannot replace any pre-run
key, registry or pair specification.

The output dependency is a three-stage directed acyclic graph:

```text
CORE_REPLAY_REPORT
  -> EXTERNAL_MACHINE_BINDING_RELEASE_PIN
  -> FINAL_ADMISSION_ENVELOPE
CORE_REPLAY_REPORT -> FINAL_ADMISSION_ENVELOPE
```

`CORE_REPLAY_REPORT` binds only the 33 core leaf inputs. It contains neither release-
pin bytes nor a release-pin hash nor `formal_machine_binding_admission`.
`EXTERNAL_MACHINE_BINDING_RELEASE_PIN` binds the core-report hash, pre-run-root
hash, final-journal hash and locked-result-manifest hash. It cannot bind or
derive the later final envelope. `FINAL_ADMISSION_ENVELOPE` replays and binds
the exact core-report and release-pin bytes and is the only artifact permitted
to derive `formal_machine_binding_admission`. In particular, the same release
pin never reverse-binds the final-envelope hash; adding that reverse edge would
recreate the forbidden cycle.

None of the three DAG artifacts embeds its own exact-raw SHA-256. Such a field
would recursively depend on the bytes that contain it and therefore cannot
define an exact-raw self digest. Every consumer instead obtains the complete
exact bytes out of band and computes SHA-256 over those bytes. The release pin
may bind the already complete core-report digest, and the final envelope may
bind the already complete core-report and release-pin digests; neither pattern
is a self hash.

The pair specification itself fixes the two registry-record ids, contrast
type, expected same/different-instance relation, complete expected changed-
axis set, de-instantiated allocation classes, and the expected raw hashes for
each role's workload, input, command and selected runtime-lock registry records.
Its freeze event and
the later locked-result release boundary require independently authenticated
chronology. A caller-provided `frozen=true`, timestamp or prose declaration is
not chronology evidence.

For each of `REFERENCE` and `TARGET`, the required input set is:

1. the exact compute-environment v0.3 `ENV_PRE`, workload-receipt and
   `ENV_POST` bytes;
2. the exact scientific-workload specification, scientific-input manifest and
   canonical command manifest;
3. a same-window T2 server runtime-attestation receipt;
4. a portable-runtime host-completion receipt;
5. an independently signed launcher observation; and
6. a trusted continuous process-lifecycle event stream; and
7. a trusted scheduler-allocation proof or an equivalently authenticated
   dedicated-host allocation proof.

The machine-binding layer reruns the production v0.3 triplet verifier from the
three raw environment artifacts. A standalone v0.3 pair report is insufficient
unless it is byte-for-byte equal to a fresh derivation. Likewise, a server
runtime receipt or portable-runtime receipt cannot be replaced by a status
word, digest list or inventory table.

This narrow layer does not rewrite v0.3 `formal_admission` or remove any v0.3
reason code. A v0.3 triplet must have `internal_consistency=true`, no internal-
consistency reasons and no evidence-completeness reasons. Six named v0.3 hard
blockers concerning namespace, descendants, dynamic loading, GPU identity,
scheduler allocation and workload execution can be supplemented only by the
specific externally signed v0.4 evidence named in the contract. An unknown or
unclassified reason blocks machine binding. Checkpoint, compiled-graph, RNG and
scientific-input-consumption blockers remain visible and continue to block
formal scientific-run admission even if the narrower machine identity is later
established.

The same-window requirement is substantive. The allocation proof must enclose
the runtime observation, `ENV_PRE`, the workload interval and `ENV_POST`. The
launcher observation must bind that exact allocation, complete Python/SUMO
process tree, TraCI endpoint, workload, command and input manifest. On one host,
monotonic ordering is valid only inside the same boot identity and clock id.
Monotonic values from different machines are never compared directly. Cross-
authority ordering uses signed UTC or TAI, clock-source and synchronization
evidence, a maximum error bound and non-overlapping uncertainty intervals. The
allocation interval is closed at its start and open at its end. A historical
version inventory collected outside the execution allocation is useful
diagnostic context, but it does not bind a scientific execution to a machine.

Process-tree completeness is established by a signed lifecycle stream, not a
point-in-time snapshot. Continuous observation begins before launcher execution
and ends after workload closure. It records every exec, exit, parent-child edge,
cgroup/namespace membership and executable identity with gapless sequence
numbers and explicit loss/overflow counters. A gap, loss, unknown descendant or
unbound SUMO process fails closed.

The signed journal orders physical-registry freeze, pair-specification freeze,
allocation issuance, launcher observation, workload start, workload closure,
locked-result byte finalization, identity commitment and result-access release.
Pair-specification entry must precede both launchers and both workload starts.
Every entry binds a gapless sequence number, previous-entry hash, pair,
role/execution/allocation identifiers, signed time domain and uncertainty,
payload hash and issuer. A gap, duplicate, fork or nonzero loss counter fails
closed. The locked-result manifest is bound by finalization, commitment and
access-release events; a timestamp field alone is not chronology evidence.

The portable-runtime host-completion receipt is more than a portable lock or a
staged bundle hash. Each role selects one externally frozen lock-registry record
by platform family, architecture, Python ABI, SUMO semantic version,
accelerator-runtime class and a preregistered runtime-variant id. The record
also fixes exact Python and SUMO build/executable identities, source commit or
an explicit unavailable marker, TraCI/sumolib trees and accelerator artifacts.
One active tuple and variant resolves to exactly one record. The two roles may
legitimately select different records for a version or platform contrast. An
unregistered or ambiguous tuple fails closed; a Linux/x86-64 lock cannot attest
Windows or a different SUMO version. The
receipt replays the installed tree, CPython and SUMO loader identities, dynamic
loaded mappings, TraCI/sumolib import origins, scientific-library closure and
selected CUDA driver/runtime where applicable, and binds them to the same
instance, allocation, launcher and collection interval. No such registry or
per-role completion receipts currently exist.

The server-runtime registry follows the same exact-record discipline. Each role
preselects a record id and raw hash in the pair specification. A semantic
version label alone cannot identify a build; distinct executable, dependency or
source-tree builds require distinct runtime-variant ids.

## Physical-instance identity

Physical-instance equality is derived only from a frozen registry record. The
registry maps one opaque instance id to authenticated commitments for at least
two independent anchor groups, including an OS-installation anchor and an
SMBIOS or equivalent platform anchor. It also binds the scheduler or allocation
controller's node-identity commitment, the approved collector/signing key,
validity interval, and replacement history. Raw serials are not published.
Active records must be globally injective over their authenticated anchor
combinations. The same instance cannot have two overlapping active record ids;
aliases or duplicates fail closed. Reinstallation, key rotation and hardware
replacement require an explicit predecessor-successor lineage so a record-id
change cannot manufacture a different physical instance.

Anchor commitments use SHA-256 over the fixed domain
`T2-PHYSICAL-INSTANCE-ANCHOR-COMMITMENT-v0.4`, platform family, anchor kind
and a kind-specific canonical, placeholder-free preimage. A repeated stable
platform anchor under the same controller node with a new OS anchor requires a
reinstallation lineage; overlapping reuse, null anchors and unexplained stable-
anchor disagreement fail closed.

A SHA-256 value supplied by the workload is not proof of an anchor's preimage
or provenance. The launcher-side observation must be signed by an issuer whose
key and validity state are already frozen in the external issuer registry. The
workload process cannot act as its own launcher, scheduler or machine-identity
authority. Equality of host labels, hardware models or null anchor fields is
never instance equality. An unregistered instance, a registry validity gap or
a mid-campaign substitution fails closed.

The allocation controller, launcher and physical-instance registry use
pairwise-distinct signing keys and declared authority roles; the workload
process holds none of them. The event-journal and result-access-controller keys
are also distinct from workload and launcher keys. A common external trust root
may certify those distinct keys, but one self-issued bundle cannot impersonate
all observations.

The registry establishes an execution-instance identity within the stated
trust model. It does not, by itself, prove that two chassis are owned by
independent organizations, failure domains or power domains. Such provenance
would require a separate claim and evidence contract.

## Scheduler and allocation binding

The accepted authority classes are a trusted scheduler controller or a
trusted dedicated-host allocation controller. An environment variable that
contains a job id is not authenticated scheduler evidence. The controller
proof and node-side observation must agree on the opaque allocation id,
physical-instance registry record, validity window, complete parent-child
process tree, executable/loader identities, TraCI endpoint ownership, cgroup or
equivalent resource boundary, CPU affinity/cpuset, memory-node set and limits,
and selected accelerator binding. The signed lifecycle stream supplies
continuous exec/exit and membership coverage; a snapshot cannot substitute for
it. Unknown descendants, gaps, nonzero loss counters or an unbound SUMO child
process fail closed.

On Linux, the replay includes the process identity and start ticks, boot and
PID namespace, cgroup membership, effective cpuset and memory set, topology
mapping, and GPU visibility/current-device binding when present. GPU UUID and
PCI values remain commitments in public evidence, but the authenticated
collector must validate their raw formats before hashing. On Windows with more
than 64 logical processors, complete processor-group and CPU-Set evidence is
required; a single affinity mask cannot describe the allocation.

The allocation identity is not an eighth factor axis. It records where the
process ran. The de-instantiated resource class exposed by the allocation--CPU
topology, NUMA/memory class and selected GPU class--does participate in the
`physical_hardware` axis, while selected driver and vBIOS class participate in
`firmware_driver`. A changed de-instantiated class cannot be hidden as an
instance-only allocation change.

Same-host repeat and same-host SUMO-version comparisons require the exact
CPU-set, memory-set, normalized resource-control limits and accelerator
placement to agree. Transient cgroup paths or scheduler job ids need not be
identical across independent jobs; exact cgroup identity is required only
inside one persistent allocation. A cross-host
common-runtime comparison may have different CPU ids, GPU UUIDs and PCI
addresses, but its de-instantiated resource classes must agree. No machine-
binding report implies resource exclusivity, frequency/power/thermal control,
co-tenancy closure or wall-clock comparability unless separate evidence proves
those properties.

## Seven-axis derivation

For each role, the verifier derives these seven hashes by freshly replaying the
v0.3 `ENV_PRE`/workload/`ENV_POST` triplet:

1. `physical_hardware`;
2. `firmware_driver`;
3. `os_kernel`;
4. `interpreter_runtime`;
5. `sumo_traci_runtime`;
6. `scientific_libraries`; and
7. `numerical_policy`.

No axis value is copied from the pair specification, companion binding plan or
machine-binding evidence catalog. The v0.3 runtime composite must be
consistent with the replayed components. The machine-binding verifier also
recomputes the v0.6.1 companion identities from the same closed seven-field
object using the distinct domain separators
`T2-COMPUTE-FACTOR-AXIS-IDENTITY-v0.6.1` and
`T2-COMPUTE-RUNTIME-EQUIVALENCE-v0.6.1`. Thus a supplied composite cannot hide
an axis change. Runtime-equivalence identities are equal if and only if all
seven component identities are equal.

The exact SUMO command hash, SUMO binary hash and semantic version are also
cross-checked across the pair specification, workload and command manifests,
v0.3 triplet, same-window runtime attestation, portable-runtime host-completion
receipt and signed launcher observation, wherever each source is authoritative
for that field. A disagreement is a hard failure rather than a downgraded
machine-sensitivity label.

Machine contrast is meaningful only for a paired scientific workload. Across
roles, the road network, demand, extreme event, signal-control method and
configuration, random-seed/RNG roster, scientific-input manifest, fixed-work
budget, time grid, route/vehicle-type inputs and measurement configuration are
exactly equal. The command manifest is parsed into a structured projection.
The schema is `T2-STRUCTURED-SUMO-COMMAND-MANIFEST-v0.4`; the verifier derives
the projection from the exact argv vector and bound environment rather than
accepting caller classifications or a shell command string. Non-executable
arguments and non-runtime environment bindings remain equal. Only the exact
axis-specific selector for each changed factor is required to differ; the set
of differing axis-exclusive selectors must equal the derived changed-axis
projection. A composite portable-runtime selector may differ only when at least
one axis bound by that selector changes. SUMO executable/home and
TraCI/sumolib selectors may differ only when `sumo_traci_runtime` changes.
Thus an OS selector cannot explain a PyTorch/library change, and a numerical-
policy selector cannot drift under an OS-only contrast. The exact manifests,
not caller labels, derive all selector relations. An ambiguous or unclassified
token, selector drift outside the changed-axis projection, unlisted environment
drift or other workload difference fails closed and forbids a single-factor
interpretation.

The component mapping is explicit: OS distribution/kernel identity belongs to
`os_kernel`; CPython build, ABI and loaded runtime closure belong to
`interpreter_runtime`; PyTorch build, ABI, compiler flags and loaded scientific
dependency closure belong to `scientific_libraries`; precision, determinism,
threading, backend and reduction settings belong to `numerical_policy`; and
accelerator driver/firmware identity belongs to `firmware_driver`.

## Six contrast classes

The changed-axis set is derived by component-wise comparison and must equal the
set frozen before result access.

- `SAME_HOST_REPEAT`: the registry record and exact placement are equal; all
  seven axes, both recomputed composites and explicit SUMO identities are
  equal.
- `SAME_HOST_SUMO_VERSION`: the registry record and exact placement are equal;
  exactly `sumo_traci_runtime` changes. The command hash, binary hash and
  semantic version must all differ, and the runtime composite must differ.
  This identifies a SUMO/TraCI runtime-bundle sensitivity, not a semantic-
  version-only causal effect.
- `CROSS_HOST_COMMON_RUNTIME`: the registry records differ; all seven axes,
  both composites and explicit SUMO identities are equal. Instance-specific
  allocation identifiers may differ, but de-instantiated resource classes do
  not.
- `CROSS_HOST_HARDWARE_STACK_BUNDLE`: the registry records differ;
  `physical_hardware` must change, `firmware_driver` may also change, and the
  other five axes and explicit SUMO identities remain equal. The runtime
  composite must differ.
- `SINGLE_AXIS_FACTOR_SENSITIVITY`: exactly one of the seven replayed factor
  axes changes and the other six remain equal, unless one of the more specific
  SUMO or cross-host hardware classes already matches. This includes OS/kernel,
  interpreter, PyTorch/scientific-library, numerical-policy and firmware/driver
  sensitivity. Interpretation is limited to the preregistered axis bundle, not
  an individual package or an uncontrolled causal effect.
- `MULTI_AXIS_ROBUSTNESS`: at least two derived axes change. The same/different
  registry relationship and every expected changed axis are frozen in advance.
  It is used only when none of the preceding specialized classes matches. This
  contrast supports a robustness sensitivity description, not attribution to
  one hardware or software factor.

The same-host SUMO-version rule deliberately requires different runtime
composites. Requiring equal composites while changing an included SUMO axis is
logically impossible. The cross-host common-runtime class, conversely, permits
different instance identities only when every factor axis is equal.
The classification order is fixed. Zero-, one- and multi-axis comparisons are
closed under the priority/exclusion rules: each resolves to exactly one class,
and no evidence pair can simultaneously pass a more-specific class, the
general single-axis class and `MULTI_AXIS_ROBUSTNESS`.

## Output and fail-closed semantics

A future `T2-MACHINE-BINDING-CORE-REPLAY-REPORT-v0.4.2` must retain every core
input's byte count and raw SHA-256, signature and issuer results, chronology
results, the signed journal-chain and clock result, per-role v0.3 consistency/
completeness and hard-blocker disposition, instance/allocation/process
bindings, runtime-lock selection, all seven derived axes, both recomputed
composites, exact SUMO cross-source comparisons, the cross-role scientific-
binding and structured-command comparison, the derived contrast and a sorted
reason-code set. It cannot contain release-pin bytes, a release-pin hash, its
own exact-raw SHA-256 or a formal-admission field. The later
`T2-EXTERNAL-MACHINE-BINDING-RELEASE-PIN-v0.4.2` authenticates the externally
computed expected
core-report raw hash after independently validating the pre-run root and
release-pin signature. The release pin likewise contains no exact-raw self
hash.

The `T2-MACHINE-BINDING-FINAL-ADMISSION-ENVELOPE-v0.4.2` then consumes the exact
core-report and release-pin bytes, recomputes both hashes, replays their
bindings and derives the narrow formal boolean. It contains no exact-raw self
hash and is not reverse-bound by the
same release pin. A consumer that requires an expected final-envelope hash must
obtain it out of band, never by inserting that hash into the already issued
release pin.

Upstream v0.3 reason codes remain visible in a separate namespace. Any v0.3
internal-consistency or evidence-completeness reason blocks v0.4. A named hard
blocker is supplementable only by its exact mapped v0.4 evidence; unknown
reasons block. Non-machine scientific blockers do not redefine the narrow
machine-identity boolean, but they still prohibit formal scientific-run
admission.

`formal_machine_binding_admission` may become true only in the final admission
envelope, after all 33 leaf-evidence instances and both derived ancestor
intermediates are present and unique, every schema needed for all 36 graph
instances is externally frozen, every independent
signature and time boundary replays, both roles map to their single frozen
registry records, all allocation and cross-source bindings agree, exactly one
contrast rule is satisfied, and no reason remains. Caller fields such as
`admitted`, `same_machine`,
`selected_before_results`, a timestamp string or a precomputed axis digest have
no evidentiary effect.

Any future result-sensitivity analysis must consume the exact formal final-
admission-envelope bytes and recompute their SHA-256 externally. Passing that
machine-binding envelope is only a prerequisite for a separately frozen
estimand, analysis and inference authority. The envelope itself authorizes no
SUMO or TraCI execution, PINN training, result-sensitivity inference or other
scientific inference.

## Current real-evidence status

The project does not currently possess the complete v0.4 evidence set. In
particular, it lacks an externally pinned trusted issuer registry and verifier
source set, a frozen role-neutral pair specification, a frozen physical-
instance registry, runtime-lock registries, signed event journal, locked-result
identity/access-release evidence, a post-run external release pin, project-bound
v0.3 PRE/workload/POST triplets, same-window runtime receipts, portable-runtime
host-completion receipts, independently signed launcher observations, trusted
continuous process-lifecycle streams and authenticated scheduler/dedicated-
allocation proofs for both roles. The wire-schema freeze registry needed to
resolve the 33 leaf and three derived artifact instances is not frozen or
available. The
core-replay, release-pin and final-envelope verifier described here is also not
implemented.

Existing narrow runtime-attestation receipts and observed machine inventories
remain useful diagnostics. They do not authenticate a physical-instance
registry, bind a scientific process to a scheduler allocation, or supply the
missing portable-runtime and launcher evidence. Consequently the only valid
current decision is:

```text
formal_machine_binding_admission = false
formal_scientific_run_admission = false
authorizes_sumo_execution = false
```

No machine pair may be pooled, labelled common-runtime, or used as a pure
hardware/SUMO sensitivity contrast from this specification alone.
