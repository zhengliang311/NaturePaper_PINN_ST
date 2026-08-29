# T2 eight-slot one-way release pin v0.1

## Purpose and evidence boundary

This internal reproducibility protocol removes a hash dependency cycle between
the fail-closed external execution-authority contract and the T2 v0.6.1
eight-slot companion. It applies only to urban road-traffic signal-control
simulation under extreme events. It does not start SUMO, import TraCI, advance
simulation time, train a PINN, admit a compute environment, or authorize a
scientific workload.

The implementation is:

- `configs/environments/sumo_external_execution_release_contract_v0.1.json`,
  a narrow overlay that inherits the complete v0.2 authority semantics and
  moves only the artifact-instance pin to a terminal release envelope;
- `configs/environments/t2_eight_slot_release_pin_contract_v0.1.json`, the
  exact dependency and release-envelope contract;
- `src/cascade_pinn/sumo/eight_slot_release_pin_v01.py`, a pure generator and
  complete-regeneration verifier; and
- `tests/sumo/test_eight_slot_release_pin_v01.py`, software-only positive and
  fail-closed tests.

No project release pin exists at present. Production generation is deliberately
blocked. The repository still lacks the real
trusted baseline-selection chronology, formal reference/target machine
admission, and exact candidate/baseline method evidence needed to construct a
ready project binding plan.

## Acyclic dependency order

The frozen order is:

1. base external authority contract and T2 v0.5 manifest;
2. raw binding-evidence report;
3. project binding plan;
4. T2 v0.6.1 structural companion;
5. release-semantics overlay; and
6. terminal release-pin envelope.

The binding-evidence report may bind the exact base contract, T2 manifest,
baseline-selection report, environment-admission report, method bindings, and
environment bindings. It is forbidden to contain the project binding-plan,
companion, or release-pin hash. The plan uses the evidence-derived values. The
companion binds the base contract, T2 manifest, and plan. Only the terminal
release pin binds every upstream exact raw SHA-256. No upstream artifact may
bind the release-pin raw hash.

This direction eliminates a fixed-point requirement. Replacing any upstream
artifact creates a different terminal release pin, while the upstream bytes
remain unchanged.

## Exact replay performed by v0.1

Before constructing a test-only candidate pin, the generator:

1. verifies the fail-closed v0.2 base authority contract;
2. verifies that the release overlay pins the exact base and release-contract
   bytes and changes only the artifact pin root;
3. verifies that every release-contract edge follows the frozen topological
   order and that the release pin is a leaf;
4. completely regenerates the 1,056-slot v0.6.1 companion from the exact T2
   manifest, project binding plan, base contract, and expected generator source
   commit;
5. requires the plan and companion to declare all binding prerequisites
   complete;
6. verifies a canonical binding-evidence report with exact PASS fields and
   cross-checks its baseline-selection hash, environment-admission hash, method
   binding payload, environment binding payload, base-contract hash, and T2
   manifest hash against the plan and retained bytes; and
7. rederives the ordered 1,056-slot union digest from every companion slot ID
   and slot raw-identity digest; and
8. binds the exact byte count and SHA-256 of the release generator and both
   imported structural-verification modules as one ordered source set.

The base authority contract, release-pin contract and release-semantics overlay
are additionally pinned to exact v0.1 hashes in the implementation. A caller
cannot substitute a self-consistent alternative contract bundle under the same
schema identifiers. Until a separately pinned raw-evidence replay verifier is
implemented, the default generation path fails closed. Unit tests must opt in
through an explicit test-only control, and every resulting object permanently
records `test_only_synthetic_evidence=true`,
`binding_evidence_independently_replayed=false`, and
`production_release_pin=false`.

The output is canonical UTF-8 JSON with one terminal LF. Its payload digest
excludes only the `release_pin_payload_sha256` field. Verification regenerates
the complete output and compares every byte, so changing a field and merely
recomputing the internal payload digest still fails.

## Trust root and non-authority

The verifier requires an expected complete raw SHA-256 for every candidate pin
and rejects the object before parsing when its bytes differ. In production that
expected value must come from fixed
trusted deployment. It may not come from the release envelope, execution
record, roster, launcher, or command line. v0.1 uses that external exact-byte
root and does not treat an envelope-embedded key as a trust root. A later
signature layer, if added, must obtain its verification key from the same
fixed trusted boundary rather than from the signed object.

Every test-only candidate pin records all admission and authorization fields as false. It
is an immutable artifact-binding leaf, not a compute-environment admission,
scientific inference result, pre-execution clearance, lease, or permission to
launch SUMO/PINN. Synthetic PASS-shaped evidence used by unit tests proves only
software behavior and can never substitute for retained project evidence.

The release-pin contract schema is v0.1.1 and requires the v0.6.1 binding-
evidence schema. This patch-level change prevents evidence produced under the
uncorrected v0.6 compute-identity semantics from being reused as if it had
replayed the v0.6.1 seven-axis runtime composite.
