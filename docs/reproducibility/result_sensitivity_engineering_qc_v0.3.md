# Result-sensitivity engineering QC v0.3

This protocol belongs to the non-submission reproducibility archive for urban
road traffic simulation and physics-informed neural-network experiments.  It
does not belong in the manuscript or Supplementary Information, and it
contains no server address, account, credential, or private machine label.

## Decision and scope

Version 0.3 is a new, fail-closed evidence model.  It does not modify v0.1 or
v0.2.  It can replay the declared seed-by-scientific-unit design, exact raw
scientific payload bytes, raw scientific-result bytes, a PRE/workload/POST
compute-environment triple, execution ordering, factor-axis classifications,
and scalar equivalence calculations.  It cannot yet establish scientific-unit
independence, trusted chronology, source-object closure for every result,
workload-specific work-count semantics, candidate-versus-strongest-baseline
difference-in-differences, or authoritative operating-system exclusivity and
performance-control closure.  It therefore always reports
`formal_engineering_qc_pass=false` and
`formal_result_sensitivity_admission=false`.

Even a structurally complete replay is labelled
`DESIGN_ENVIRONMENT_AND_RESULT_BYTE_REPLAY`, not a completed scientific
result-sensitivity analysis.  The current result artifact binds metric bytes
and replays a preregistered scalar calculation, but it does not independently
derive each estimand from native SUMO trajectories or PINN training traces.
`SCIENTIFIC_RESULT_ESTIMAND_SEMANTIC_REPLAY_UNIMPLEMENTED` remains a formal
blocker until workload-specific derivation adapters are implemented and
validated.

The current scalar contrast compares environment members for one frozen
method payload.  It does not yet form matched candidate/baseline method pairs
or replay `[(candidate-baseline)_environment2 -
(candidate-baseline)_environment1]`.  Both method-pair blocking and this
difference-in-differences estimand remain explicitly unimplemented, so the
report never interprets a scalar environment shift as closed scientific
machine-robustness evidence.

The plan currently carries only the SHA-256 of the separate preregistration
report.  V0.3 does not yet consume and replay those report bytes in the same
call, so `PREREGISTRATION_REPORT_RAW_REPLAY_NOT_CONSUMED` remains explicit;
the hash field alone is not treated as preregistration proof.

## Environment evidence interface

The sensitivity verifier accepts only the intended compute-environment v0.3
triple interface:

```text
verify_run(
    pre_raw=<exact ENV_PRE bytes>,
    workload_raw=<exact workload-receipt bytes>,
    post_raw=<exact ENV_POST bytes>,
    expected_workload_spec_raw_sha256=<preregistered specification hash>,
    expected_scientific_input_manifest_sha256=
        SHA256(<exact SCIENTIFIC_WORKLOAD-v0.3 bytes>),
    contract=<parsed compute contract>,
    contract_raw=<exact compute-contract bytes>,
)
```

A PRE/POST-only compatibility verifier is never authoritative.  The returned
`COMPUTE_ENVIRONMENT_PAIR-v0.3` report must bind all three raw hashes, the
scientific result manifest, workload specification, physical instance,
scientific-input manifest, allocation, process, selected device and CPU set.
The expected scientific-input digest is computed directly from the
`ExecutionEvidence.scientific_workload_raw` bytes; it is not copied from the
analysis plan or workload receipt.  PRE, workload and POST evidence must bind
that same digest.  A self-consistent replacement workload receipt that binds
different scientific-input bytes is rejected.  The adapter deliberately
fails if this exact API or its required fields are unavailable.  This strict
adapter is the current coordination boundary with the compute-environment
v0.3 implementation; field changes in that authority require a new sensitivity
contract hash and corresponding tests rather than a permissive fallback.

The adapter does not invent launcher evidence.  It maps the verified pair's
schema, receipt hashes and workload-specification hash to the sensitivity
names; obtains the result-manifest hash and UTC collection times by replaying
the same raw workload and PRE/POST receipts; and derives CPU-set,
selected-device and visible-device-set subidentity hashes only from the
verified allocation object.  The compute process nonce is raw 256-bit
hexadecimal randomness, so `process_nonce_sha256` is explicitly
`SHA256(ASCII(process_nonce))`, not the nonce relabelled as a digest.  These
self-observed allocation data are not a trusted scheduler receipt, and the
compute contract's scheduler-attestation blocker is preserved.

Production replay always resolves this verifier from the pinned compute
module.  Supplying an arbitrary verifier is rejected.  Unit tests may opt in
to an injected verifier only with an explicit test-only flag; the resulting
report is labelled `TEST_ONLY_INJECTED`, carries a blocker, and forces every
diagnostic pass field to false.

Each production execution also retains the compute pair hash and the pair's
exact sorted `reason_codes`.  The result report publishes a separate sorted
union as `upstream_compute_reason_codes`; these upstream evidence limitations
are not silently collapsed into the result-sensitivity classifier's own
`reason_codes`.  In particular,
`GPU_IDENTIFIER_PREIMAGE_FORMAT_ATTESTATION_UNIMPLEMENTED` and
`WALL_CLOCK_RESOURCE_POLICY_INCOMPLETE` are mandatory global upstream
limitations.  The former keeps formal admission and scientific inference
false because a hashed identifier is not proof of the identifier preimage's
format or provenance.  It does not erase a separately successful fixed-work
raw-byte replay.

Compute reasons that are neither fixed formal blockers nor the wall-clock-only
resource-policy limitation are also published separately as
`upstream_compute_evidence_reason_codes`.  Their presence leaves exact raw-byte
replay visible but forces the aggregate preregistered-equivalence diagnostic
to false.  Thus `FIRMWARE_IDENTITY_INCOMPLETE`, for example, cannot be hidden
behind equal null BIOS or microcode fields and cannot support a common-runtime
interpretation.

Physical instance, runtime-equivalence identity, and allocation identity have
different meanings:

- `physical_instance_identity_sha256` determines whether two executions ran
  on the same physical host instance.  It is a relationship, not a causal
  hardware-effect label.
- `runtime_equivalence_identity_sha256` is a composite of all seven
  factor-axis identities.
- `allocation_identity_sha256` identifies an allocation.  It may be shared by
  the two executions in one preregistered block, provided its CPU set,
  visible-device set and selected device remain identical.  Cross-block reuse
  is forbidden in v0.3.  Run id, process nonce commitment and process identity
  remain unique per execution.

## Factor-axis classification

The observed factor axes are derived from raw-replayed environment reports:

1. `PHYSICAL_HARDWARE`;
2. `FIRMWARE_DRIVER`;
3. `OS_KERNEL`;
4. `INTERPRETER_RUNTIME`;
5. `SUMO_TRACI_RUNTIME`;
6. `SCIENTIFIC_LIBRARIES`;
7. `NUMERICAL_POLICY`.

The physical-instance identity is not an eighth causal axis.  The verifier
requires the composite runtime-equivalence identity to be equal exactly when
all seven factor-axis identities are equal.  A contrast that changes two or
more factor axes receives a canonical `JOINT__...` label; it can never be
reported as a single hardware, driver, SUMO, library, or numerical-policy
effect.

The compute authority embeds a de-instantiated workload-exposed resource
hardware class in `PHYSICAL_HARDWARE` and a selected-resource firmware class
in `FIRMWARE_DRIVER`.  The hardware class records selected CPU topology as
logical/physical-core and SMT multisets, socket/NUMA logical-and-core
multisets, allowed-memory capacity, cgroup memory high/max/swap policy, and
selected GPU model/compute-capability/memory class.  It excludes exact logical
CPU identifiers, socket and NUMA identifiers, GPU UUIDs and PCI addresses.
Thus a different selected CPU topology, allowed-memory class, cgroup memory
policy or selected GPU class must change `PHYSICAL_HARDWARE`; a different
selected GPU driver/vBIOS class must change `FIRMWARE_DRIVER`.  The
sensitivity adapter derives and reports both class hashes from verified raw
receipts and rejects any class change hidden outside its corresponding factor
axis.

The preregistered contrast types are:

- `SAME_HOST_REPEAT`: same physical instance and no factor-axis change;
- `SAME_HOST_SUMO_VERSION`: same physical instance and only
  `SUMO_TRACI_RUNTIME` changes;
- `CROSS_HOST_COMMON_RUNTIME`: different physical instances while all seven
  factor axes remain equal;
- `CROSS_HOST_HARDWARE_STACK_BUNDLE`: different physical instances,
  `PHYSICAL_HARDWARE` must change, `FIRMWARE_DRIVER` may change with it, and
  the remaining five axes remain equal;
- `MULTI_AXIS_ROBUSTNESS`: at least two explicitly listed factor axes change.

`SAME_HOST_REPEAT` and `SAME_HOST_SUMO_VERSION` additionally require exact
CPU-set, visible-device-set and selected-device placement identities.  Their
single-factor interpretation cannot survive a placement change.
`CROSS_HOST_COMMON_RUNTIME` instead requires equal de-instantiated resource
classes while allowing exact CPU identifiers, GPU UUIDs and PCI addresses to
differ across hosts; these instance identifiers are allocation evidence, not
a hardware causal axis.  A hardware-stack contrast may change only
`PHYSICAL_HARDWARE` and optionally `FIRMWARE_DRIVER`; all other axes remain
equal.

Every contrast also preregisters whether its members must share one physical
instance or use different instances.  This is replayed independently of the
factor-axis label; `MULTI_AXIS_ROBUSTNESS` cannot silently switch its host
relationship after results are observed.

Consequently, a GPU-driver change combined with a scientific-library change
is a joint robustness contrast, not evidence of a GPU hardware effect.  A
cross-host contrast with equal hardware class and equal numerical runtime is
reported as `HOST_INSTANCE_CHANGE_WITH_COMMON_RUNTIME`; the host-instance
relationship itself is not interpreted as a causal factor.
The hardware-stack contrast is explicitly a bundle-level association, not a
pure causal hardware effect, because microcode, vBIOS and compatible drivers
can be hardware-dependent.

## Scientific workload and launcher placement

Each member supplies a canonical `SCIENTIFIC_WORKLOAD-v0.3` artifact and a
canonical semantic-payload manifest.  The manifest replays every payload's
raw byte length and SHA-256, including at least the urban road network, signal
control or method configuration, seed assignment, and budget specification.
Both contrast members must supply byte-identical scientific workload,
manifest, and payload artifacts.

Launcher placement is a separate canonical artifact.  It may carry a
machine-specific selected device, CPU set, output-location token or allocation
token, but it must bind the same scientific-workload hash.  Whether placement
may differ is determined by the contrast type: same-host single-factor
contrasts require exact compute placement, while cross-host common-runtime
contrasts may vary instance identifiers only when the de-instantiated resource
class remains equal.  Separating these bytes prevents a necessary
machine-specific path from masquerading as a scientific-method or hardware
class change.

## Raw scientific results and preregistered estimands

Every execution supplies both a raw `SCIENTIFIC_RESULT_ARTIFACT-v0.3` and a
`SCIENTIFIC_RESULT_MANIFEST-v0.3`.  The compute workload receipt binds the
exact manifest hash, and the manifest binds the exact result bytes.  This
one-way chain avoids a circular workload-receipt/result-manifest hash
construction.  The analysis plan preregisters, for each metric:

- metric id and estimand id;
- identity transformation (the only v0.3 implementation);
- higher-is-better or lower-is-better direction;
- fail-closed missing-value policy;
- absolute and relative equivalence tolerances in canonical binary64 hex.

Tolerance text is non-negative canonical hexadecimal binary64; negative zero
is rejected by both the schema and verifier.

For contrast values `a` and `b`, v0.3 uses

```text
abs(a - b) <= absolute_tolerance
              + relative_tolerance * max(abs(a), abs(b)).
```

The report retains both values, absolute difference, derived tolerance,
directional shift and one of `EQUIVALENT`, `FIRST_MEMBER_FAVORED`, or
`SECOND_MEMBER_FAVORED`.  Exceeding a tolerance is reported, never silently
pooled.  Because native SUMO/PINN estimand derivation is not yet independently
replayed, this remains byte-level diagnostic sensitivity evidence.

## Seed by declared-scientific-unit design

The plan contains a full Cartesian product of seed ids and declared scientific
unit ids.  At least three distinct declared units and two seeds per unit are
required.  Each declared contrast family must cover every unit-by-seed cell
exactly once, with two environment members per cell: at least 12 environment
executions per family.  One family cannot be represented by a single
convenient cell.  The method-pair dimension is not implemented in v0.3;
therefore the protocol does not yet satisfy 12 executions per method and
keeps the matched candidate/baseline diagnostic false.
`METHOD_PAIR_CONTRAST_FAMILY_CROSSING_UNIMPLEMENTED` remains explicit.

The report uses `distinct_declared_scientific_unit_count`; it does not call
these units independent.  Every unit carries
`DECLARED_NOT_PROVEN_INDEPENDENT`, and seeds are explicitly not counted as
scientific replicates.  Scientific independence and statistical inference
remain false until the urban-network/event sampling hierarchy is justified.

## Ordering, work count and wall-clock evidence

The exact randomized order receipt is hashed in the analysis plan before the
first declared environment PRE boundary.  The receipt must cover each
execution once.  Every block assignment binds its block label, contrast id,
scientific-cell id and execution id.  A block contains exactly the two
contiguous members of one contrast in one scientific cell; one label cannot
alias multiple contrasts to evade the cross-block allocation-reuse rule.
Allocation reuse is checked against the semantic `(contrast, scientific
cell)` key, not the free-form block label.

The declared execution sequence must also agree with strict, non-overlapping
verified PRE/POST UTC intervals: the next PRE must be later than the preceding
POST, and equal timestamps are rejected.  This is declared chronology, not an
independently trusted timestamp.  V0.3 binds only a commitment to the
randomization seed: it does not accept a seed reveal or reconstruct the order
from a frozen algorithm.  It therefore reports
`RANDOMIZATION_SEED_REVEAL_AND_ORDER_REPLAY_UNIMPLEMENTED` and never describes
the declared blocked order as independently replayed randomization.

Every execution includes a workload-specific work-count receipt and its raw
trace.  The receipt is bound to the environment run, process, allocation and
workload receipt.  The analysis plan freezes the expected positive count and
unit, and both members of a contrast must use the same values.  A receipt that
changes 100 simulation steps to 1 while updating only its own raw hash is
rejected.  No formal SUMO-step or PINN-optimizer-step semantic adapter exists
yet, so raw-byte binding may pass while
`work_count_semantic_replay_passed=false`.

The scientific work budget is always `FIXED_WORK`.  Wall-clock observation is
separate optional telemetry, so the schema does not compare a fixed-work run
against a wall-clock-budget run and call that an equal-work performance
contrast.  Telemetry requires at least 30 strictly monotonic samples whose
first and last endpoints equal the verified compute workload receipt's
monotonic bounds.  The sampler also binds the exact workload-receipt raw hash.
The fixed sampling interval, maximum interval-deviation fraction and exact
maximum gap are preregistered and replayed with integer arithmetic.

The sampler receipt binds the raw sampler source and executable, selected
device, CPU set, allocation and process.  An observed exclusive allocation and
maximum concurrent scientific-workload count of one are required.  However,
v0.3 does not close cgroup memory max/high/swap, host RAM class, SMT,
CPU governor/turbo state, GPU ECC, MIG, compute mode, power/clock limits or
PCIe link state.  It also lacks co-tenancy closure and thermal/warm-up
telemetry.  Thirty well-spaced samples do not repair those missing controls.
Wall-clock telemetry therefore sets
`diagnostic_wall_clock_performance_comparability_pass=false` and adds
`WALL_CLOCK_PERFORMANCE_CONTROLS_UNCLOSED`, in addition to
`WALL_CLOCK_OS_EXCLUSIVITY_AUTHORITY_UNIMPLEMENTED`.  Equal-work scientific
performance and candidate/baseline difference-in-differences diagnostics
remain false until their semantic adapters and controls are implemented.
The upstream compute pair independently reports
`WALL_CLOCK_RESOURCE_POLICY_INCOMPLETE`; its presence directly prevents any
wall-clock comparability claim, even when fixed-work raw-count binding passes.
The aggregate preregistered-equivalence diagnostic also remains false for any
analysis containing wall-clock telemetry, even though fixed-work raw-count
bindings and scalar result-byte calculations are reported separately.

## Files and invocation

The authority files are:

- `configs/environments/result_sensitivity_contract_v0.3.json`;
- `configs/environments/result_sensitivity_schema_v0.3.json`;
- `configs/environments/result_sensitivity_plan_example_v0.3.json`;
- `scripts/remote/verify_result_sensitivity_v03.py`.

The example is a draft with zero hashes and must not be executed.  A real plan
must be canonical JSON, carry `FROZEN_FOR_EXECUTION`, bind the exact compute
contract, preregistration report, order receipt and every raw execution
artifact, and be committed before evidence collection.

```text
python scripts/remote/verify_result_sensitivity_v03.py \
  --analysis-plan <frozen-plan.json> \
  --evidence-catalog <canonical-path-catalog.json> \
  --execution-order-receipt <frozen-order.json> \
  --environment-contract <compute-environment-v0.3.json> \
  --output <new-report.json>
```

The CLI creates the output exclusively.  Exit code `3` is expected for a
structurally valid v0.3 replay because formal admission is intentionally
false.  Tests use synthetic raw bytes only; they do not run SUMO, call TraCI,
or train a PINN.
