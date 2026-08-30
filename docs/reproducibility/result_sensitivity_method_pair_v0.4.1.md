# Result-sensitivity method-pair aggregation fence v0.4.1

This is an internal reproducibility record, not manuscript or Supplementary
Information language. The immutable v0.4 method-pair contract and verifier
source are retained and their exact hashes are pinned. v0.4.1 is a successor
layer that narrows one aggregation gap without upgrading any scientific claim.

## Scope

The v0.4 common-environment comparison did not include
`allocation_identity_sha256`. Consequently, two candidate/baseline executions
could agree on the declared environment, factor axes, physical instance,
visible accelerators, runtime-equivalence identity, and workload-exposed
resource classes while having different replayed allocation identities.

The v0.4.1 verifier first runs the complete production v0.4 verifier. It then
reruns both production v0.3 raw-evidence bundles and checks every corresponding
candidate/baseline execution in every four-run block. The common-environment
binding also requires equality of the allocation identity reconstructed from
those fresh v0.3 replay reports. There is no separate caller projection of
allocation identity and no caller-supplied v0.3/v0.4 report input. The PRE/POST
receipts themselves are nevertheless submitted, self-recorded evidence. Their
internal replay consistency is not external placement attestation and cannot
prove which machine actually executed the workload.

The successor accepts only the exact pinned v0.4 report shape. Unknown upstream
fields, including newly introduced authority-like fields, fail closed. The
misleading legacy positive field containing the word `authorized` is not
carried forward; it is renamed as a diagnostic byte-replay field.

The repository source hashes for the v0.4 wrapper, v0.3 sensitivity verifier,
v0.3 compute verifier, v0.3/v0.1 environment collectors, and common audit
helpers form one pinned replay-source closure. This detects local source drift,
but does not attest which imported modules or source tree a remote process
actually executed; that external runtime-source claim remains false.

## Fixed interpretation

Passing v0.4.1 produces these invariant outputs:

- `aggregation_disposition = STRATIFIED_DIAGNOSTIC_ONLY`
- `naive_pooling_allowed = false`
- `cross_environment_pooling_authorized = false`
- `pooled_scientific_inference_supported = false`
- `allocation_identity_external_attestation_established = false`
- `legacy_v04_report_accepted_for_aggregation = false`
- `runtime_import_source_closure_external_attestation_established = false`
- all inherited formal-admission and scientific-inference fields remain false

The unbound v0.4 `paired_method_effects` and cross-environment interaction rows
are not emitted. Each successor effect row embeds its allocation identity and a
hash of the complete common-environment stratum. Multiple traffic-system
metrics may share one execution binding; effect-row uniqueness therefore also
includes `metric_id`. The public selector reruns the complete raw-evidence path,
requires byte-identical regeneration of the supplied v0.4.1 report, then
returns only one stratum. Results therefore remain allocation-bound descriptive
diagnostics only. The fence does not establish
real allocation identity, equivalence between machines, scientific-unit
independence, formal engineering QC, or admissible scientific inference.

## Version and evidence compatibility

The v0.4.1 contract binds the exact historical v0.4 contract hash, verifier
source-closure hashes, and report schema. Existing v0.4 raw evidence and plans
remain valid inputs; no historical contract bytes or plan commitments are rewritten.
A legacy v0.4 report is not an admissible aggregation input. A v0.4.1 report
adds hashes of the upstream report, removed unstratified effect structures,
derived allocation bindings, and allocation-bound effect rows.

The machine-readable contract is
`configs/environments/result_sensitivity_method_pair_aggregation_fence_contract_v0.4.1.json`.
The implementation is
`scripts/remote/verify_result_sensitivity_method_pair_v041.py`.

The deployable command surface is the v0.4.1 CLI; use
`python scripts/remote/verify_result_sensitivity_method_pair_v041.py --help`.
The historical v0.4 CLI can still reproduce a legacy non-authorizing report,
but `select_single_stratum_effect_rows` rejects that schema and no current
aggregation consumer should accept it.

## Synthetic verification boundary

Local tests cover a passing raw-evidence method pair, reject a pair whose fresh
v0.3 allocation identity differs for one corresponding method/environment
cell, reject synchronized report-shape/authority injection, reject mixed-
allocation effect aggregation, reject legacy v0.4 reports at the successor
consumer, exercise the v0.4.1 CLI, and reject any mutation of the pinned
contract or upstream verifier source. These tests do not constitute external
allocation attestation, server execution, native SUMO/PINN adapter validation,
or scientific result admission.
